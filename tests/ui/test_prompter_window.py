#!/usr/bin/env python3
"""The teleprompter: its window (writing the script, then reading it), and the app behind it
(control/prompter.py): listening, pausing, a microphone that goes away, errors, hiding the captions
and keeping the script. On the test display, with stand-ins for the recognition worker and the
microphone; no models are loaded.

From the teleprompter (2026-12-20, issue #14).
"""
import gc
import os
import stat
import tempfile
import time
import unittest
import weakref
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from support.windows import SKIP, nc, shared_app

if nc:  # GTK and a display are there
    from gi.repository import Adw, Gdk, Gio

    from nowcaption import engine, settings
    from nowcaption.control import prompter
    from nowcaption.ui import prompter_window
    from support.input_method import watching_input

SCRIPT = ('Good evening, and welcome to the museum. Tonight I would like to tell you about three paintings. '
          'The first was found in an attic in Bristol, behind a broken wardrobe. ' * 3 +
          '\n\nThank you for listening, and please mind the step on your way out.')


def settle(seconds=0.0):
    context, end = nc.GLib.MainContext.default(), time.monotonic() + seconds
    for _ in range(50):
        while context.pending():
            context.iteration(False)
    while time.monotonic() < end:
        if not context.iteration(False):
            time.sleep(0.002)


class FakeWorker:
    """Records what it is told; the test sends its news."""
    made = []

    def __init__(self, on_event, load=None, pack=None, keep=True):
        self.on_event, self.load, self.pack, self.keep = on_event, load, pack, keep
        self.ui_gen, self.said = 0, ''
        self.sources, self.fed, self.words, self.restarts, self.alive = [], [], None, 0, False
        self.script = None
        FakeWorker.made.append(self)

    def start(self):
        self.alive = True

    def stop(self):
        self.alive = False

    def is_alive(self):
        return self.alive

    def join(self, timeout):
        pass

    def set_words(self, fixes):
        self.words = fixes

    def set_chinese_script(self, script):
        self.script = script

    def set_source(self, gen):
        """As the real one: the words being spoken are finished, and so come as a caption again."""
        self.sources.append(gen)
        self.on_event('caption', (self.ui_gen, self.said + ' '))

    def clear(self, ui_gen):
        """The words so far are gone; a caption already on its way still has them."""
        self.on_event('caption', (self.ui_gen, self.said + ' and'))
        self.ui_gen, self.said = ui_gen, ''

    def feed(self, gen, pcm):
        self.fed.append((gen, pcm))

    def restart(self, recover_only=False):
        self.restarts += 1


class FakeMicrophone:
    made = []

    def __init__(self, on_audio, on_started, on_ended):
        self.on_audio, self.on_started, self.on_ended = on_audio, on_started, on_ended
        self.starts, self.running = [], False
        FakeMicrophone.made.append(self)

    def start(self, device, gen):
        self.starts.append((device, gen))
        self.running = True

    def stop(self):
        self.running = False

    def wait_stopped(self, timeout):
        return True


@unittest.skipIf(nc is None, SKIP)
class PrompterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def setUp(self):
        FakeWorker.made.clear()
        FakeMicrophone.made.clear()
        app = self.app
        app.prompter.capture = None
        for name, fake in (('RecognitionWorker', FakeWorker), ('Capture', FakeMicrophone)):
            patcher = patch.object(prompter.engine, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        for key, value in (('prompter_size', 48), ('prompter_colour', 'white'), ('prompter_mirror', False),
                           ('prompter_hide', True), ('prompter_steady', False), ('prompter_speed', 140)):
            self.addCleanup(app.settings.set, key, value)
        self.addCleanup(app.prompter.keep, '')
        self.toggles = []
        had = app.window, app.hidden
        app.window, app.hidden = NS(box_height=lambda: 100), False

        def toggle():
            app.prompter.hid = False  # as app.toggle_captions
            app.hidden = not app.hidden
            self.toggles.append(app.hidden)
        patcher = patch.object(app, 'toggle_captions', toggle)
        patcher.start()
        self.addCleanup(patcher.stop)
        app.open_prompter()
        self.window = app.prompter_window
        self.addCleanup(lambda: (setattr(app, 'window', had[0]), setattr(app, 'hidden', had[1])))
        self.addCleanup(self.close)
        settle(0.1)

    def close(self):
        if self.app.prompter_window:
            self.app.prompter_window.close()
            settle()
        self.assertIsNone(self.app.prompter_window)

    def page(self):
        return self.window.stack.get_visible_child_name()

    def read(self, script=SCRIPT, ready=True):
        """Type the script and start reading it; returns the worker."""
        self.window.text.get_buffer().set_text(script)
        self.window.start.emit('clicked')
        worker = FakeWorker.made[-1]
        if ready:
            self.send(worker, 'ready')
        return worker

    def send(self, worker, kind, value=None):
        worker.on_event(kind, value)
        settle()

    def say(self, worker, text):
        worker.said = f'{worker.said} {text}'.strip()
        self.send(worker, 'caption', (worker.ui_gen, worker.said))

    def word(self):
        follower = self.app.prompter.follower
        start, end = follower.spans[follower.place]
        return SCRIPT[start:end]

    def key(self, key, state=0):
        return self.window.on_key(None, key, 0, Gdk.ModifierType(state))


class WritingTests(PrompterTests):
    def test_it_opens_on_an_empty_script_with_nothing_to_start(self):
        self.assertEqual(self.page(), 'script')
        self.assertFalse(self.window.start.get_sensitive())
        self.assertTrue(self.window.hint.get_visible())
        self.assertEqual(FakeWorker.made, [], 'nothing listens until Start reading')

    def test_the_length_of_the_reading_shows_as_the_script_is_typed(self):
        self.window.text.get_buffer().set_text('hello ' * 420)
        self.assertEqual(self.window.length.get_label(), '420 words · about 3 min')
        self.assertTrue(self.window.start.get_sensitive())
        self.assertFalse(self.window.hint.get_visible())
        self.assertEqual([prompter_window.duration_text(t) for t in ('', ' \n', 'Hello', '你好' * 280)],
                         ['', '', '1 word · about 1 min', '560 characters · about 2 min'])

    def test_the_script_is_kept_for_next_time_readable_by_the_user_alone(self):
        self.window.text.get_buffer().set_text(SCRIPT)
        self.close()
        path = self.app.prompter.script_file()
        path.chmod(0o644)
        self.app.prompter.keep(SCRIPT)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.app.open_prompter()
        self.window = self.app.prompter_window
        self.assertEqual(self.window.script(), SCRIPT)
        self.window.text.get_buffer().set_text('')
        self.close()
        self.assertFalse(path.exists(), 'an empty script leaves no file')

    def test_the_script_is_kept_while_it_is_written_and_when_nowcaption_quits(self):
        with patch.object(prompter_window, 'KEEP_S', 0):
            self.window.text.get_buffer().set_text('Half a speech')
            settle(0.1)
        self.assertEqual(self.app.prompter.script(), 'Half a speech')
        self.window.text.get_buffer().set_text('A whole speech')
        self.addCleanup(setattr, self.app, 'closing', False)
        with patch.object(self.app.listening, 'stop'), patch.object(self.app.languages, 'stop'):
            had, self.app.window = self.app.window, None
            self.app.on_shutdown(self.app)  # Quit, Ctrl+Q and SIGTERM end here, without closing windows
            self.app.window = had
        self.assertEqual(self.app.prompter.script(), 'A whole speech')

    def test_a_kept_file_that_is_damaged_or_unreadable_is_never_thrown_away(self):
        path = self.app.prompter.script_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'Caf\xe9 at nine')
        self.assertEqual(self.app.prompter.script(), 'Caf\ufffd at nine')
        path.unlink()
        path.mkdir()  # cannot be read as a file, whoever runs the tests
        self.addCleanup(path.rmdir)
        self.assertEqual(self.app.prompter.script(), '')
        self.app.prompter.keep('')
        self.assertTrue(path.exists())

    def test_a_text_file_opened_with_nowcaption_becomes_the_script(self):
        """Issue #18. The script that was there comes back with Ctrl+Z, also the one kept from last time."""
        said = []
        folder = tempfile.mkdtemp()
        for name, text in (('a.txt', 'First one.'), ('b.md', '# Second\n\n**Two** of them.')):
            Path(folder, name).write_text(text)
        files = [Gio.File.new_for_path(os.path.join(folder, name)) for name in ('a.txt', 'b.md', 'gone.txt')]
        with patch.object(self.window, 'say', said.append):
            self.app.open_files(files[:1])
            self.assertEqual((self.window.script(), said), ('First one.', []))
            self.app.open_files(files[1:2])
            self.assertEqual((self.window.script(), said.pop()),
                             ('Second\n\nTwo of them.', 'Ctrl+Z brings back the script that was here'))
            self.window.text.get_buffer().undo()
            self.assertEqual(self.window.script(), 'First one.')
            self.app.open_files(files[2:])
            self.assertIn('Could not open the file', said.pop())
            self.read()
            self.app.open_files(files[:1])
            self.assertEqual((said.pop(), self.window.script()),
                             ('Go back to the script first, then open the next file', SCRIPT))

    def test_the_script_kept_from_last_time_comes_back_too(self):
        self.window.text.get_buffer().set_text('Kept.')
        self.close()
        path = Path(tempfile.mkdtemp(), 'new.txt')
        path.write_text('New.')
        self.app.open_files([Gio.File.new_for_path(str(path))])
        self.window = self.app.prompter_window
        self.assertEqual(self.window.script(), 'New.')
        self.window.text.get_buffer().undo()
        self.assertEqual(self.window.script(), 'Kept.')

    def test_a_text_file_becomes_the_script_whatever_wrote_it(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'speech.txt'
            for data in ('Café at nine.\r\nBye.'.encode('utf-8-sig'), 'Café at nine.\nBye.'.encode('utf-16'),
                         'Café at nine.\r\nBye.'.encode('cp1252')):
                path.write_bytes(data)
                self.window.read_file(Gio.File.new_for_path(str(path)))
                self.assertEqual(self.window.script(), 'Café at nine.\nBye.')
            said = []
            path.write_bytes(b'PK\x03\x04\0\0\x81\x8d\0' * 9)
            with patch.object(self.window, 'say', said.append):
                self.window.read_file(Gio.File.new_for_path(str(path)))
            self.assertIn('not a text file', said[0])
            self.window.text.get_buffer().undo()  # Ctrl+Z takes a file back, and what it replaced returns
            self.window.text.get_buffer().redo()
            self.assertEqual(self.window.script(), 'Café at nine.\nBye.', 'the script stays')


class ReadingTests(PrompterTests):
    def test_it_listens_to_the_microphone_with_the_word_list_and_follows_the_voice(self):
        with patch.object(self.app, 'word_list', [('in video', 'NVIDIA')]), \
                patch.dict(os.environ, NOWCAPTION_SOURCE=''):
            worker = self.read(ready=False)
            self.assertEqual((self.page(), self.app.prompter.state), ('reading', 'loading'))
            self.assertEqual(FakeMicrophone.made, [], 'no microphone before the model is ready')
            self.send(worker, 'ready')
        [microphone] = FakeMicrophone.made
        self.assertEqual(microphone.starts, [(prompter.engine.MICROPHONE, worker.sources[-1])])
        self.assertEqual(worker.words.heard('in video'), 'nvidia')
        self.assertEqual(worker.script, 'simplified', 'Chinese heard as the captions write it')
        self.assertFalse(worker.keep, 'what is said is written nowhere')
        self.assertIn('Start reading', self.window.heading.get_subtitle())
        microphone.on_audio(worker.sources[-1], b'sound')
        self.assertEqual(worker.fed, [(worker.sources[-1], b'sound')])
        self.say(worker, 'good evening and welcome to the museum')
        self.assertEqual(self.word(), 'museum.')
        self.assertEqual(self.window.heading.get_subtitle(), '', 'nothing to distract from the script')

    def test_the_row_being_read_keeps_its_height_and_what_is_read_is_dimmed(self):
        worker = self.read()
        settle(0.3)
        view = self.window.view
        self.say(worker, SCRIPT.split('\n')[0].rsplit('Good', 1)[0])
        settle(0.7)
        rect = view.view.get_iter_location(view.buffer.get_iter_at_offset(view.said))
        self.assertGreater(rect.y, 100, 'far enough down that it had to scroll')
        self.assertAlmostEqual(view.scroller.get_vadjustment().get_value(), rect.y, delta=2)
        self.assertTrue(view.buffer.get_iter_at_offset(3).has_tag(view.dim))
        self.assertFalse(view.buffer.get_iter_at_offset(view.said + 1).has_tag(view.dim))

    def test_pausing_keeps_the_place_and_stops_listening(self):
        worker = self.read()
        self.say(worker, 'good evening and welcome')
        [microphone], before = FakeMicrophone.made, self.app.prompter.follower.place
        self.assertTrue(self.key(Gdk.KEY_space))
        self.assertEqual((self.app.prompter.state, microphone.running), ('paused', False))
        self.say(worker, 'to the museum')  # on its way when Space was pressed
        self.assertEqual(self.app.prompter.follower.place, before)
        self.key(Gdk.KEY_space)
        self.assertEqual((self.app.prompter.state, microphone.running), ('listening', True))
        self.assertEqual(microphone.starts[-1][1], worker.sources[-1])
        self.say(worker, 'tonight i would like')
        self.assertEqual(self.word(), 'like')

    def test_a_click_or_an_arrow_key_chooses_the_place(self):
        worker = self.read()
        settle(0.3)
        self.window.on_pick(SCRIPT.index('three paintings'))
        self.assertEqual(self.word(), 'about', 'the word clicked is the next one to read')
        self.say(worker, 'three paintings')
        self.assertEqual(self.word(), 'paintings.')
        here = self.app.prompter.follower.place
        self.assertTrue(self.key(Gdk.KEY_Down))
        self.assertGreater(self.app.prompter.follower.place, here)
        for _ in range(3):
            self.key(Gdk.KEY_Up)
        self.assertLess(self.app.prompter.follower.place, here)

    def test_a_place_chosen_holds_whatever_was_said_before_it(self):
        worker = self.read()
        self.say(worker, 'good evening and welcome to the museum tonight i would like to tell you')
        place = self.app.prompter.follower.at_offset(SCRIPT.index('Thank you')) - 1
        self.window.on_pick(SCRIPT.index('Thank you'))
        settle()
        self.assertEqual(self.app.prompter.follower.place, place)
        self.key(Gdk.KEY_space)
        self.window.on_pick(SCRIPT.index('three paintings'))
        self.key(Gdk.KEY_space)  # going on gives the worker's last caption once more
        settle()
        self.assertEqual(self.word(), 'about')
        self.say(worker, 'three paintings the first')
        self.assertEqual(self.word(), 'first')

    def test_the_arrows_cross_empty_lines_and_stop_at_the_ends(self):
        self.read('One two three.\n\n\nFour five six.\n\nSeven eight.')
        settle(0.3)
        follower, places = self.app.prompter.follower, []
        for key in [Gdk.KEY_Down] * 4 + [Gdk.KEY_Up] * 4:
            self.key(key)
            places.append(follower.place + 1)  # the next word to read
        self.assertEqual(places, [3, 6, 6, 6, 3, 0, 0, 0])

    def test_reading_again_starts_at_the_top(self):
        worker = self.read('word and another word. ' * 200)
        settle(0.2)
        self.window.on_pick(3000)
        settle(0.7)
        self.assertGreater(self.window.view.scroller.get_vadjustment().get_value(), 500)
        self.window.on_back()
        self.read('word and another word. ' * 200)
        settle(0.3)
        self.assertEqual(self.window.view.scroller.get_vadjustment().get_value(), 0)
        self.assertFalse(worker.alive)

    def test_the_screen_stays_on_while_reading_only(self):
        asked = []
        with patch.object(self.app, 'inhibit', lambda window, flags, why: asked.append(flags) or 7), \
                patch.object(self.app, 'uninhibit', asked.append):
            self.read()
            self.assertEqual(asked, [nc.Gtk.ApplicationInhibitFlags.IDLE])
            self.key(Gdk.KEY_space)
            self.assertEqual(asked[1:], [7])
            self.key(Gdk.KEY_space)
            self.window.on_back()
            self.assertEqual(asked[2:], [nc.Gtk.ApplicationInhibitFlags.IDLE, 7])

    def test_escape_goes_back_to_the_script_and_nothing_listens(self):
        worker = self.read()
        self.assertTrue(self.key(Gdk.KEY_Escape))
        self.assertEqual((self.page(), self.app.prompter.state), ('script', 'idle'))
        self.assertFalse(worker.alive or FakeMicrophone.made[0].running)
        self.assertEqual(self.window.script(), SCRIPT)
        self.send(worker, 'ready')  # late news
        self.assertEqual(self.app.prompter.state, 'idle')
        self.assertFalse(self.key(Gdk.KEY_space), 'Space types a space again')

    def test_the_captions_hide_for_the_reading_and_come_back(self):
        self.read()
        self.assertEqual(self.toggles, [True])
        self.window.on_back()
        self.assertEqual(self.toggles, [True, False])
        self.window.hide.set_active(False)
        self.read()
        self.window.on_back()
        self.assertEqual(self.toggles, [True, False], 'not if the user wants them')

    def test_captions_toggled_meanwhile_stay_as_the_user_left_them(self):
        self.read()
        self.app.toggle_captions()  # shown, by the user
        self.app.toggle_captions()  # and hidden again
        self.window.on_back()
        self.assertTrue(self.app.hidden)

    def test_captions_the_user_hid_stay_hidden(self):
        self.app.hidden = True
        self.read()
        self.window.on_back()
        self.assertEqual((self.toggles, self.app.hidden), ([], True))

    def test_a_language_pack_is_used_and_never_english_in_its_place(self):
        spanish = NS(name='Spanish', language='es', cased=True)
        self.app.prompter.stop()
        with patch.dict(self.app.languages.installed, es=spanish):
            self.app.start_prompter('Buenas noches a todos', 'es')
            self.assertIs(FakeWorker.made[-1].pack, spanish)
        count = len(FakeWorker.made)
        self.app.start_prompter('Buenas noches a todos', 'es')
        self.assertEqual((len(FakeWorker.made), self.app.prompter.state), (count, 'failed'))
        self.assertIn('is not installed any more', self.window.heading.get_subtitle())


class SteadyTests(PrompterTests):
    """At a steady speed: nothing listens."""

    def setUp(self):
        super().setUp()
        self.window.mode.set_selected(1)
        for patcher in (patch.dict(settings.LIMITS, prompter_speed=(40, 60000)), patch.object(prompter, 'LEAD_S', 0.2)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def start(self, speed=6000, script=SCRIPT):
        """Type the script and start it, at a hundred words a second."""
        self.app.settings.set('prompter_speed', speed)
        self.window.text.get_buffer().set_text(script)
        self.window.start.emit('clicked')
        return self.app.prompter

    def subtitle(self):
        return self.window.heading.get_subtitle()

    def test_the_choice_is_kept_and_shows_the_speed_instead_of_the_language(self):
        w = self.window
        self.assertTrue(self.app.settings.get('prompter_steady'))
        self.assertEqual([x.get_visible() for x in (w.language, w.speed, w.speed_row)], [False, True, True])
        w.mode.set_selected(0)
        self.assertFalse(self.app.settings.get('prompter_steady'))
        self.assertEqual([x.get_visible() for x in (w.language, w.speed, w.speed_row)], [True, False, False])

    def test_the_length_is_at_the_speed_chosen(self):
        self.window.text.get_buffer().set_text('hello ' * 420)
        self.assertEqual(self.window.length.get_label(), '420 words · about 3 min')
        for _ in range(7):
            self.window.on_slower(None)
        self.assertEqual({label.get_label() for label, _ in self.window.speed_labels}, {'70 words/min', '70'})
        self.assertEqual(self.window.length.get_label(), '420 words · about 6 min')
        self.window.mode.set_selected(0)
        self.assertEqual(self.window.length.get_label(), '420 words · about 3 min')

    def test_it_goes_through_the_script_by_itself_and_listens_to_nothing(self):
        reading = self.start()
        self.assertEqual((self.page(), reading.state, reading.follower.place), ('reading', 'rolling', -1))
        self.assertEqual(self.subtitle(), 'Space pauses, ← and → change the speed')
        self.assertEqual(self.toggles, [True], 'the captions hide')
        settle(0.35)
        here = reading.follower.place
        self.assertGreater(here, 3)
        self.assertEqual(self.subtitle(), '6000 words a minute')
        settle(0.1)
        self.assertGreater(reading.follower.place, here)
        settle(1)
        self.assertEqual((reading.state, reading.follower.place), ('paused', len(reading.follower) - 1))
        self.assertEqual(self.subtitle(), 'The end. Space starts again from the top')
        self.assertEqual((FakeWorker.made, FakeMicrophone.made), ([], []))
        self.assertTrue(self.key(Gdk.KEY_space))
        self.assertEqual((reading.state, reading.follower.place), ('rolling', -1))
        self.window.on_back()
        self.assertEqual((reading.state, reading.pace, reading.roll_id), ('idle', None, None))
        self.assertEqual(self.toggles, [True, False])

    def test_it_takes_the_time_it_says(self):
        reading, began = self.start(speed=3000), time.monotonic()
        while reading.state == 'rolling' and time.monotonic() - began < 5:
            settle(0.01)
        wanted = 0.2 + engine.SteadyPace(SCRIPT).total / 3000 * 60
        self.assertAlmostEqual(time.monotonic() - began, wanted, delta=0.25)

    def test_pausing_keeps_the_place_and_lets_the_screen_go_dark(self):
        for name, value in (('inhibit', lambda *_: 7), ('uninhibit', lambda cookie: None)):
            patcher = patch.object(self.app, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        reading = self.start()
        settle(0.35)
        self.assertEqual(reading.awake, 7)
        self.key(Gdk.KEY_space)
        place = reading.follower.place
        settle(0.15)
        self.assertEqual((reading.state, reading.follower.place, reading.awake), ('paused', place, 0))
        self.assertEqual(self.subtitle(), 'Paused · 6000 words a minute')
        self.key(Gdk.KEY_space)
        self.assertEqual((reading.state, reading.follower.place), ('rolling', place))
        settle(0.1)
        self.assertGreater(reading.follower.place, place)
        self.assertLess(reading.follower.place, place + 40, 'it went on from there')

    def test_left_and_right_change_the_speed_on_the_way(self):
        reading = self.start(speed=100)
        self.assertTrue(self.key(Gdk.KEY_Right))
        self.assertEqual((self.app.settings.get('prompter_speed'), reading.speed, reading.state), (110, 110, 'rolling'))
        for _ in range(12):
            self.key(Gdk.KEY_Left)
        self.assertEqual((self.app.settings.get('prompter_speed'), reading.speed), (40, 40), 'the slowest')
        self.app.settings.set('prompter_speed', 295)
        self.key(Gdk.KEY_Right)
        self.assertEqual(self.app.settings.get('prompter_speed'), 300, 'the fastest')
        self.app.pace_prompter(6000)
        settle(0.4)
        self.assertGreater(reading.follower.place, 3, 'the new speed holds at once')
        self.key(Gdk.KEY_space)
        self.app.pace_prompter(200)
        self.assertEqual((reading.state, self.subtitle()), ('paused', 'Paused · 200 words a minute'))

    def test_with_the_voice_left_and_right_do_nothing(self):
        self.window.mode.set_selected(0)
        self.read()
        self.assertFalse(self.key(Gdk.KEY_Right))
        self.assertEqual(self.app.settings.get('prompter_speed'), 140)

    def test_a_place_chosen_is_gone_on_from(self):
        reading = self.start(speed=100)
        self.window.on_pick(SCRIPT.index('attic'))
        place = reading.follower.place
        start, end = reading.follower.spans[place + 1]
        self.assertEqual(SCRIPT[start:end], 'attic')
        self.app.pace_prompter(6000)
        settle(0.05)
        self.assertGreater(reading.follower.place, place)
        self.assertLess(reading.follower.place, place + 15)
        self.key(Gdk.KEY_space)
        self.key(Gdk.KEY_Up)
        place = reading.follower.place
        self.key(Gdk.KEY_space)
        self.assertEqual((reading.state, reading.follower.place), ('rolling', place))

    def test_languages_nowcaption_does_not_know_scroll_too(self):
        reading = self.start(script='สวัสดีตอนเย็น และยินดีต้อนรับสู่พิพิธภัณฑ์')
        settle(0.5)
        self.assertEqual((reading.state, reading.follower.place), ('paused', len(reading.follower) - 1))

    def test_closing_the_window_stops_it(self):
        reading = self.start()
        self.close()
        self.assertEqual((reading.state, reading.roll_id), ('idle', None))


class TroubleTests(PrompterTests):
    def test_a_microphone_that_goes_away_is_tried_again_and_the_place_stays(self):
        worker = self.read()
        self.say(worker, 'good evening and welcome')
        [microphone], place = FakeMicrophone.made, self.app.prompter.follower.place
        timers = []
        with patch.object(prompter.GLib, 'timeout_add_seconds', lambda s, fn: timers.append((s, fn)) or 99), \
                patch.object(prompter.GLib, 'source_remove', lambda i: None):
            for expected in (1, 2, 4):
                microphone.on_ended(microphone.starts[-1][1], 'unplugged')
                settle()
                self.assertIn('No sound from the microphone', self.window.heading.get_subtitle())
                self.assertEqual(timers[-1][0], expected)
                timers[-1][1]()
            microphone.on_ended(1, 'an older one')
            settle()
            self.assertEqual(len(timers), 3)
            microphone.on_started(microphone.starts[-1][1])
            settle()
        self.assertEqual(self.window.heading.get_subtitle(), '')
        self.assertEqual((self.app.prompter.silences, self.app.prompter.follower.place), (0, place))

    def test_recognition_starts_again_after_an_error_but_not_for_ever(self):
        worker = self.read()
        for _ in range(prompter.TRIES):
            self.send(worker, 'error', (0, 0, 'Speech recognition stopped: odd'))
        self.assertEqual((worker.restarts, self.app.prompter.state), (prompter.TRIES, 'listening'))
        self.send(worker, 'error', (0, 0, 'Speech recognition stopped: odd'))
        self.assertEqual(self.app.prompter.state, 'failed')
        self.assertEqual(self.window.heading.get_subtitle(), 'Speech recognition stopped: odd.')
        self.assertFalse(FakeMicrophone.made[0].running)

    def test_a_model_that_cannot_load_is_said(self):
        worker = self.read(ready=False)
        self.send(worker, 'load-error', 'Could not load the speech model: gone.')
        self.assertEqual(self.window.heading.get_subtitle(), 'Could not load the speech model: gone.')
        self.assertFalse(self.window.pause.get_sensitive())

    def test_quitting_stops_it_and_waits_for_its_thread(self):
        worker = self.read()
        self.app.prompter.stop()
        self.assertTrue(self.app.prompter.threads_finished(0))
        worker.alive = True
        self.assertFalse(self.app.prompter.threads_finished(0))
        worker.alive = False


class LookTests(PrompterTests):
    def test_size_colour_and_mirroring_are_kept(self):
        self.window.on_larger(None)
        self.assertTrue(self.key(Gdk.KEY_plus, Gdk.ModifierType.CONTROL_MASK))
        self.assertEqual((self.app.settings.get('prompter_size'), self.window.size_label.get_label()), (64, '64'))
        for _ in range(20):
            self.window.on_smaller(None)
        self.assertEqual(self.app.settings.get('prompter_size'), 24)
        self.window.colour.set_selected(1)
        self.window.mirrored.set_active(True)
        self.assertEqual((self.app.settings.get('prompter_colour'), self.app.settings.get('prompter_mirror')),
                         ('yellow', True))
        self.assertTrue(self.window.view.mirror.mirrored)

    def test_the_text_fits_its_width_and_both_ends_reach_the_reading_height(self):
        self.read()
        settle(0.3)
        view = self.window.view
        height, width = view.scroller.get_height(), view.scroller.get_width()
        self.assertAlmostEqual(view.view.get_top_margin(), height * 0.32, delta=2)
        self.assertAlmostEqual(view.view.get_top_margin() + view.view.get_bottom_margin(), height, delta=2)
        self.assertLessEqual(width - 2 * view.view.get_left_margin(), 21 * view.size + 2)

    def test_in_full_screen_the_buttons_and_the_pointer_go_but_never_a_problem(self):
        self.read()
        pointers = []
        with patch.object(self.window, 'is_fullscreen', lambda: True), \
                patch.object(self.window.view, 'hide_pointer', pointers.append), \
                patch.object(prompter_window, 'BARS_S', 0.05):
            self.window.show_bars()
            self.assertTrue(self.window.page.get_reveal_top_bars())
            settle(0.2)
            self.assertFalse(self.window.page.get_reveal_top_bars())
            self.assertEqual(pointers[-1], True)
            self.window.on_motion(None, 5, 6)
            self.assertEqual((self.window.page.get_reveal_top_bars(), pointers[-1]), (True, False))
            settle(0.2)
            self.app.prompter.fail('Something went wrong.')
            settle(0.2)
            self.assertTrue(self.window.page.get_reveal_top_bars(), 'the message stays')

    def test_in_full_screen_the_buttons_have_a_background(self):
        """The text goes under them there, and the title could not be read."""
        for full, style in ((True, Adw.ToolbarStyle.RAISED), (False, Adw.ToolbarStyle.FLAT)):
            with patch.object(self.window, 'is_fullscreen', lambda full=full: full):
                self.window.on_fullscreened(self.window, None)
            self.assertEqual((self.window.page.get_extend_content_to_top_edge(),
                              self.window.page.get_top_bar_style()), (full, style))

    def test_persian_is_marked_on_the_right(self):
        self.window.view.set_script('سلام به همه', 'fa')
        self.assertEqual((self.window.view.mark.get_text(), self.window.view.mark.get_halign()),
                         ('◀', nc.Gtk.Align.END))
        self.window.view.set_script('Hello', 'en')
        self.assertEqual(self.window.view.mark.get_text(), '▶')
        self.assertEqual(self.window.view.mark.get_direction(), nc.Gtk.TextDirection.LTR, 'on any desktop')

    def test_opening_and_closing_it_again_and_again_is_safe(self):
        """On GTK 4.14 the mirrored view once freed its text in the wrong order, and the whole process
        crashed within a few of these."""
        for _ in range(10):
            self.close()
            settle(0.05)
            gc.collect()
            self.app.open_prompter()
            self.window = self.app.prompter_window
            settle(0.05)
        self.assertEqual(self.page(), 'script')

    def test_the_closed_window_is_freed(self):
        self.read()
        settle(0.2)
        gone = weakref.ref(self.window)
        self.window.close()
        self.window = None
        settle(0.5)
        gc.collect()
        settle()
        gc.collect()
        self.assertIsNone(gone(), 'something still holds the closed window')

    def test_no_input_method_hears_of_the_closed_window(self):
        """Were anything to hold the closed window a moment longer (this test does), IBus's input method would end
        the program: see the transcript's ClosingTests. The script is typed, so it has one until then."""
        w = self.window
        self.assertIsNone(w.text.get_property('im-module'), "the desktop's own")
        with watching_input() as watching:
            w.text.get_buffer().set_text(SCRIPT)
            w.text.grab_focus()
            settle(0.1)
            self.assertTrue(watching.told, 'it hears where the caret is while the window is open')
            watching.without_surface.clear()
            w.close()
            settle(0.2)
        self.assertEqual(watching.without_surface, [])
        self.assertEqual(w.text.get_property('im-module'), 'gtk-im-context-simple', 'on any GTK')

    def test_nor_does_one_while_a_script_is_read(self):
        """Choosing a place moves the caret of the script being read, in a view nothing is typed in."""
        self.read()
        w = self.window
        with watching_input() as watching:
            settle(0.1)
            w.on_pick(SCRIPT.index('three paintings'))
            self.key(Gdk.KEY_Down)
            self.key(Gdk.KEY_Up)
            w.close()
            settle(0.2)
        self.assertEqual(watching.without_surface, [])
        self.assertEqual(w.view.view.get_property('im-module'), 'gtk-im-context-simple', 'on any GTK')
        self.assertFalse(w.view.view.get_editable(), 'if it can be typed in, it needs one')


del PrompterTests  # only its subclasses have tests


if __name__ == '__main__':
    unittest.main(verbosity=2)
