#!/usr/bin/env python3
"""Two apps captioned at once, each on a lane of its own: whose words a line is from, the one
transcript both write to, its order, and the capture and worker that keep them apart. Fake models,
a fake sound server and no GTK.
"""
import os
import queue
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine
from nowcaption.engine import lanes
from nowcaption.engine.captioner import Captioner
from nowcaption.words import untagged
from support.fakes import SILENCE, SPEECH, Events, FakeConnection, FakeGst, FakeRecognizer, playback

APPS, NAMES = ('Discord', 'firefox'), ('Discord', 'Firefox')


class LaneRecognizer(FakeRecognizer):
    """Each stream hears its own words: the first number in its audio says which script it reads."""

    def __init__(self, **scripts):
        super().__init__()
        self.scripts = {ord(name): list(words) for name, words in scripts.items()}

    def create_stream(self):
        stream = super().create_stream()
        accept = stream.accept_waveform

        def accept_waveform(rate, samples):
            spoken = [v for v in samples if v]
            self.script = self.scripts.get(round(spoken[0] * 32768), []) if spoken else []
            accept(rate, samples)
        stream.accept_waveform = accept_waveform
        return stream


def block(name):
    """100 ms of the app that reads the script name (a or b)."""
    return ord(name).to_bytes(2, 'little') * 1600


class NameTests(unittest.TestCase):
    def test_lanes_are_called_by_the_apps_names(self):
        self.assertEqual(engine.lane_names(APPS, ['Discord', 'Firefox']), NAMES)

    def test_two_programs_with_one_name_are_told_apart(self):
        self.assertEqual(engine.lane_names(('firefox', 'firefox-bin'), ['Firefox', 'Firefox']),
                         ('Firefox (firefox)', 'Firefox (firefox-bin)'))

    def test_a_right_to_left_line_stays_one_with_its_name_in_front(self):
        self.assertEqual(lanes.tagged('Discord', 'Hang on.'), 'Discord: Hang on.')
        self.assertEqual(lanes.tagged('Discord', 'שלום לכולם'), '\u200fDiscord: שלום לכולם')

    def test_a_line_gives_back_its_name_and_its_words(self):
        for text in ('Hang on.', 'שלום לכולם', 'He said: Discord: no.'):
            self.assertEqual(untagged(lanes.tagged('Discord', text), {'Firefox', 'Discord'}), ('Discord', text))
        for line in ('Note: hang on.', 'He said Discord: no.', 'Discord.', ''):  # words, not a name
            self.assertEqual(untagged(line, {'Firefox', 'Discord'}), ('', line))
        self.assertEqual(untagged('Discord: Hang on.', ()), ('', 'Discord: Hang on.'))


class OrderTests(unittest.TestCase):
    """The lines of both go into the transcript in the order they were spoken, though a Captioner
    lets go of a line only once two more have followed it."""

    def setUp(self):
        self.now = 1000.0
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.history = Path(folder.name) / 'history.txt'
        self.store = engine.TranscriptStore()
        self.store.set_history(self.history)
        self.lanes = lanes.Lanes(self.store, NAMES)
        self.lanes.captioners = tuple(Captioner(FakeRecognizer(), store=store, now=lambda: self.now)
                                      for store in self.lanes.stores)
        patcher = patch.object(lanes.time, 'time', lambda: self.now)
        patcher.start()
        self.addCleanup(patcher.stop)

    def say(self, lane, words, at):
        """A finished line of a lane, that started at."""
        captioner = self.lanes.captioners[lane]
        self.now, captioner.partial_since = at, None
        captioner.add_line(words)
        captioner.caption_text()
        self.lanes.write()

    def kept(self):
        return [text.lower() for _, text in self.store.timed_lines()]

    def test_an_older_line_of_the_other_app_goes_first(self):
        self.say(1, 'the bridge is out', 1001)
        for i in range(4):
            self.say(0, f'line {i}', 1002 + i)
        self.assertEqual(self.kept(), ['firefox: the bridge is out', 'discord: line 0', 'discord: line 1'])

    def test_a_line_waits_for_the_older_words_still_being_spoken(self):
        other = self.lanes.captioners[1]
        other.partial, other.partial_since = 'you will have to', 1001
        for i in range(4):
            self.say(0, f'line {i}', 1002 + i)
        self.assertEqual(self.kept(), [])
        other.commit_partial()
        self.lanes.write()
        self.assertEqual(self.kept(), ['firefox: you will have to', 'discord: line 0', 'discord: line 1'])

    def test_it_does_not_wait_for_ever(self):
        other = self.lanes.captioners[1]
        other.partial, other.partial_since = 'stuck', 1001
        for i in range(3):
            self.say(0, f'line {i}', 1002 + i)
        self.now += self.lanes.WAIT_S
        self.lanes.write()
        self.assertEqual(self.kept(), ['discord: line 0'])

    def test_every_line_is_in_the_transcript_once_and_in_order_at_any_time(self):
        said = [(0, 'one'), (1, 'two'), (1, 'three'), (0, 'four'), (0, 'five'), (1, 'six'), (0, 'seven'), (0, 'eight')]
        for n, (lane, words) in enumerate(said, 1):
            self.say(lane, words, 1000 + n)
            expected = [f'{NAMES[i]}: {w}'.lower() for i, w in said[:n]]
            self.assertEqual([text.lower() for _, text in self.lanes.timed_lines()], expected)
            self.assertEqual([line[11:].lower() for line in self.lanes.transcript().splitlines()], expected)
        for captioner in self.lanes.captioners:
            captioner.finish()
        self.lanes.finish()
        self.assertEqual(self.kept(), expected)
        self.assertEqual([line[11:].lower() for line in self.history.read_text().splitlines()], expected)

    def held_up(self):
        """Four lines of the first app; the two that would be written wait for older words of the
        second, which is still speaking. Returns the second app's Captioner."""
        other = self.lanes.captioners[1]
        other.partial, other.partial_since = 'hold the door', 1001
        for i in range(4):
            self.say(0, f'line {i}', 1002 + i)
        self.assertEqual((self.kept(), len(self.lanes.held)), ([], 2))
        return other

    def saved(self):
        """What Save as subtitles has now, and what the transcript shows, without their times."""
        return ([text.lower() for _, text in self.lanes.timed_lines()],
                [line[11:].lower() for line in self.lanes.transcript().splitlines()])

    def test_saving_subtitles_straight_after_a_pause_has_every_line(self):
        """Pause ends the second app's words as a line, so those waiting for it are free to go, and
        saving is what moves them: none may be missed on the way."""
        self.held_up().commit_partial()  # what Pause does; nothing has written since
        expected = ['firefox: hold the door'] + [f'discord: line {i}' for i in range(4)]
        self.assertEqual(self.saved(), (expected, expected))
        self.assertEqual(self.kept(), expected[:3])

    def test_saving_subtitles_once_lines_have_waited_long_enough_has_every_line(self):
        """The same when the second app went quiet in the middle of a sentence more than WAIT_S ago,
        and no audio has come since."""
        self.held_up()
        self.now += self.lanes.WAIT_S + 1
        timed, plain = self.saved()
        self.assertEqual(sorted(timed), sorted(['firefox: hold the door'] + [f'discord: line {i}' for i in range(4)]))
        self.assertEqual(timed, plain)

    def in_history(self):
        return [line[11:].lower() for line in self.history.read_text().splitlines()] if self.history.exists() else []

    def test_every_finished_line_is_in_the_history_at_every_moment(self):
        """As with one app (test_history.py): a crash can come between any two writes to the file. Each
        time, every line that was finished is there, though an older line of the other app goes in front."""
        finished, seen = [], []

        def noting(name):
            real = getattr(os, name)

            def call(fd, *args):
                named = os.fstat(fd).st_nlink  # the history file: the transcript's own has no name
                before = list(finished)
                result = real(fd, *args)
                if named:
                    seen.append((name, before, self.in_history()))
                return result
            return patch.object(engine.transcript.os, name, call)

        def say(lane, words, at, started=None):
            self.now = at
            captioner = self.lanes.captioners[lane]
            captioner.partial, captioner.partial_since = '', started or at
            captioner.add_line(words)
            captioner.caption_text()
            self.lanes.write()  # as the worker does after each block
            self.lanes.keep_waiting()
            finished.append(f'{NAMES[lane]}: {words}'.lower())
            self.assertEqual(sorted(self.in_history()), sorted(finished))
        with noting('pwrite'), noting('ftruncate'):
            other = self.lanes.captioners[1]
            other.partial, other.partial_since = 'hold the door', 1001
            for i in range(4):  # the first two are held for the older words still being spoken
                say(0, f'line {i}', 1002 + i)
            self.assertEqual((self.kept(), len(self.lanes.held)), ([], 2))
            say(1, 'hold the door', 1006, started=1001)
            self.assertEqual(self.in_history(), ['firefox: hold the door'] + [f'discord: line {i}' for i in range(4)])
            self.assertEqual(self.kept(), self.in_history()[:3])
            for i in range(4):
                say(i % 2, f'more {i}', 1007 + i)
            other.partial, other.partial_since = 'last words', 1006.5  # they end with the lanes, and go first
            for captioner in self.lanes.captioners:
                captioner.finish()
            self.lanes.finish()
            finished.append('firefox: last words')
        self.assertEqual(self.in_history(), self.kept())
        self.assertEqual(sorted(self.kept()), sorted(finished))
        self.assertGreater(len(seen), 9)
        for name, before, after in seen:
            self.assertEqual([line for line in before if line not in after], [], name)

    def test_a_better_name_reaches_the_lines_waiting_in_the_history(self):
        self.say(0, 'hang on', 1001)
        self.lanes.keep_waiting()
        self.assertEqual(self.in_history(), ['discord: hang on'])
        self.lanes.names = ('Discord Canary', 'Firefox')
        self.lanes.keep_waiting()
        self.assertEqual(self.in_history(), ['discord canary: hang on'])

    def test_nothing_is_written_again_while_no_line_finishes(self):
        self.say(0, 'hang on', 1001)
        self.lanes.keep_waiting()
        with patch.object(self.store, 'keep_waiting', side_effect=AssertionError):
            self.lanes.captioners[1].partial = 'the bridge'
            self.lanes.keep_waiting()

    def test_subtitles_name_the_app_too(self):
        self.say(0, 'hang on', 1001)
        self.say(1, 'the bridge is out', 1003)
        lines = self.lanes.timed_lines()
        text = engine.subtitle_file('srt', lines, 1000, names=NAMES)
        self.assertIn('\r\nDiscord: Hang on\r\n', text)
        self.assertIn('\r\nFirefox: The bridge is out\r\n', text)
        text = engine.subtitle_file('vtt', lines, 1000, names=NAMES)
        self.assertIn('\n<v Discord>Discord: Hang on</v>\n', text)
        self.assertIn('\n<v Firefox>Firefox: The bridge is out</v>\n', text)

    def test_clear_forgets_both(self):
        self.say(0, 'one', 1001)
        self.say(1, 'two', 1002)
        for captioner in self.lanes.captioners:
            captioner.clear()
        self.assertEqual((self.lanes.timed_lines(), self.lanes.transcript()), ([], ''))


class WorkerLaneTests(unittest.TestCase):
    """The worker with two apps: a Captioner each, on the one model and the one thread."""

    def worker(self, tagger=None, **scripts):
        self.rec, self.events = LaneRecognizer(**scripts), Events()
        self.worker = engine.RecognitionWorker(self.events, load=lambda: (self.rec, None), tagger=tagger)
        self.worker.start()
        self.addCleanup(self.worker.stop)
        self.events.wait('ready')
        return self.worker

    def two(self, gen=1):
        self.worker.set_lanes(APPS, NAMES)
        self.worker.set_source(gen)

    def test_words_never_share_a_line_and_the_transcript_names_the_app(self):
        w = self.worker(a=['hang ', 'on '], b=['the ', 'bridge '])
        self.two()
        for _ in range(2):
            w.feed(1, block('a'))
            w.feed(1, block('b'), 1)
        gen, texts = self.events.wait('lanes', lambda v: 'bridge' in v[1][1])
        self.assertEqual((gen, texts), (0, ('Hang on', 'The bridge')))
        self.assertEqual(sorted(line[11:] for line in self.events.snapshot(w).splitlines()),
                         ['Discord: Hang on', 'Firefox: The bridge'])
        self.assertEqual(self.rec.max_active, 1)
        self.assertEqual(len(self.rec.threads), 1)

    def test_what_was_said_before_and_after_has_no_name(self):
        w = self.worker(a=['before ', 'during ', 'after '])
        w.set_source(1)
        w.feed(1, block('a'))
        self.events.wait('caption', lambda v: v[1] == 'Before')
        self.two(2)
        w.feed(2, block('a'))
        self.assertEqual(self.events.wait('lanes', lambda v: v[1][0])[1], ('During', ''))  # it starts afresh
        w.set_lanes(None)
        w.set_source(3)
        w.feed(3, block('a'))
        self.events.wait('caption', lambda v: v[1] == 'After')
        self.assertEqual([line[11:] for line in self.events.snapshot(w).splitlines()],
                         ['Before', 'Discord: During', 'After'])
        self.assertIsNone(w.second)

    def test_the_same_apps_again_keep_their_captions(self):
        """A pause, or Restart: the source starts again, and the captions carry on."""
        w = self.worker(a=['one ', 'two '], b=['three '])
        self.two()
        w.feed(1, block('a'))
        w.feed(1, block('b'), 1)
        self.events.wait('lanes', lambda v: all(v[1]))
        self.two(2)
        w.feed(2, block('a'))
        self.assertEqual(self.events.wait('lanes', lambda v: 'two' in v[1][0].lower())[1], ('One two', 'Three'))

    def test_quitting_keeps_the_last_words_of_both_in_the_history(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        w = self.worker(a=['hang ', 'on '], b=['go ', 'now '])
        w.set_history(Path(folder.name) / 'history.txt')
        self.two()
        for _ in range(2):
            w.feed(1, block('a'))
            w.feed(1, block('b'), 1)
        self.events.wait('lanes', lambda v: v[1] == ('Hang on', 'Go now'))
        w.stop()
        w.join(3)
        self.assertFalse(w.is_alive())
        self.assertEqual(sorted(line[11:] for line in (Path(folder.name) / 'history.txt').read_text().splitlines()),
                         ['Discord: Hang on', 'Firefox: Go now'])

    def test_each_line_of_either_app_is_in_the_history_as_soon_as_it_is_finished(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(lambda: w.join(3))
        history = Path(folder.name) / 'history.txt'
        w = self.worker(a=['one ', 'three '], b=['two ', 'four '])
        w.set_history(history)
        self.two()
        finished = []
        for name, lane, line in (('a', 0, 'discord: one'), ('b', 1, 'firefox: two'),
                                 ('a', 0, 'discord: three'), ('b', 1, 'firefox: four')):
            w.feed(1, block(name), lane)
            w.feed(1, SILENCE * 20, lane)  # long enough to end the line
            finished.append(line)
            self.events.snapshot(w)  # the worker has done with them
            self.assertEqual([line[11:].lower() for line in history.read_text().splitlines()], finished)

    def history_after(self, command, final, waiting=()):
        """Four lines of the first app wait for the second one, which is still speaking: they are in the
        history file at once all the same. Then the command, and no more audio or commands: the lines in
        final are the transcript's, and the history file has those waiting after them too."""
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(lambda: w.join(3))  # it writes the last lines there as it stops
        history = Path(folder.name) / 'history.txt'
        w = self.worker(a=['one ', 'two ', 'three ', 'four '], b=['hold '])
        w.set_history(history)
        self.two()
        w.feed(1, block('b'), 1)
        self.events.wait('lanes', lambda v: v[1][1])
        for word in ('one', 'two', 'three', 'four'):
            w.feed(1, block('a'))
            self.events.wait('lanes', lambda v, word=word: word in v[1][0].lower())
            w.feed(1, SILENCE * 20)  # long enough to end the line
        deadline = time.monotonic() + 3
        while len(w.lanes.held) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        store = w.lanes.store

        def kept():
            return ([line[11:].lower() for line in store.lines()],
                    [line[11:].lower() for line in history.read_text().splitlines()] if history.exists() else [])

        def becomes(expected):
            deadline = time.monotonic() + 3
            while kept() != expected and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(kept(), expected)
        becomes(([], ['discord: one', 'discord: two', 'discord: three', 'discord: four']))
        command(w)
        becomes((final, final + list(waiting)))
        self.assertFalse(w.broken)

    def test_a_pause_puts_the_lines_it_frees_in_the_history(self):
        """While paused, no audio comes that would move them there, and NowCaption may be killed."""
        self.history_after(lambda w: w.set_source(2),  # the first app's last two are not final yet, as for one app
                           ['firefox: hold', 'discord: one', 'discord: two'], ['discord: three', 'discord: four'])

    def test_another_language_puts_the_lines_so_far_in_the_history(self):
        french = engine.Pack('nowcaption-fr-v1', 'fr', 'French', 1, Path('/nowhere'), (),
                             writes='capitals and punctuation')
        self.history_after(lambda w: w.set_language(french),
                           ['firefox: hold', 'discord: one', 'discord: two', 'discord: three', 'discord: four'])

    def test_an_app_that_falls_silent_frees_the_lines_waiting_for_it(self):
        """The capture sends silence once when an app stops playing, and then nothing."""
        self.history_after(lambda w: w.feed(1, engine.app_audio.SILENCE, 1),
                           ['firefox: hold', 'discord: one', 'discord: two'], ['discord: three', 'discord: four'])

    def test_a_better_name_is_used_from_then_on(self):
        w = self.worker(a=['hello '])
        self.two()
        w.name_lanes(('Discord Canary', 'Firefox'))
        w.feed(1, block('a'))
        self.events.wait('lanes', lambda v: v[1][0])
        self.assertIn('Discord Canary: Hello', self.events.snapshot(w))

    def test_clear_the_word_list_and_the_profanity_filter_reach_both(self):
        w = self.worker(a=['damn ', 'in video '], b=['damn ', 'in video '])
        self.two()
        w.set_words(engine.captioner.WordFixes([('in video', 'NVIDIA')]))
        for name, lane in (('a', 0), ('b', 1)):
            w.feed(1, block(name), lane)
        self.events.wait('lanes', lambda v: all(v[1]))
        w.clear(1)
        for name, lane in (('a', 0), ('b', 1)):
            w.feed(1, block(name), lane)
        self.assertEqual(self.events.wait('lanes', lambda v: v[0] == 1 and all(v[1]))[1], ('NVIDIA', 'NVIDIA'))

    def test_chinese_in_traditional_characters_reaches_both_and_their_history(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(lambda: w.join(3))
        history = Path(folder.name) / 'history.txt'
        w = self.worker(a=['软件', '软件', '软件'], b=['鼠标', '鼠标', '鼠标'])
        w.set_chinese_script('taiwan')
        w.set_language(engine.Pack('nowcaption-zh-v1', 'zh', 'Chinese', 1, Path('/nowhere'), (),
                                   writes='capitals and punctuation'))
        self.events.wait('language')  # audio that comes while a model loads is let go
        w.set_history(history)
        self.two()
        for script, first, second in (('taiwan', '軟體', '滑鼠'), ('simplified', '软件', '鼠标'),
                                      ('hong-kong', '軟件', '滑鼠')):
            if script != 'taiwan':  # chosen already, before there were two
                w.set_chinese_script(script)
            w.clear(0)  # the lines before stay as they were written
            for name, lane in (('a', 0), ('b', 1)):
                w.feed(1, block(name), lane)
                w.feed(1, SILENCE * 20, lane)
            said = self.events.snapshot(w).splitlines()
            self.assertEqual([line[11:] for line in said], [f'Discord: {first}', f'Firefox: {second}'], script)
            self.assertEqual(history.read_text().splitlines(), said)
        self.assertFalse(w.broken)

    def test_a_failure_in_one_recovers_both_and_keeps_the_lines(self):
        w = self.worker(a=['one ', 'two '], b=['three ', 'four '])
        self.two()
        w.feed(1, block('a'))
        w.feed(1, block('b'), 1)
        self.events.wait('lanes', lambda v: all(v[1]))
        self.rec.fail = True
        w.feed(1, block('b'), 1)
        self.events.wait('error')
        self.rec.fail = False
        w.restart(recover_only=True, source_gen=1)
        w.feed(1, block('a'))
        w.feed(1, block('b'), 1)
        self.events.wait('lanes', lambda v: 'two' in v[1][0].lower() and 'four' in v[1][1].lower())

    def test_another_language_keeps_both_lanes(self):
        w = self.worker(a=['one ', 'two '], b=['three ', 'four '])
        french = engine.Pack('nowcaption-fr-v1', 'fr', 'French', 1, Path('/nowhere'), (),
                             writes='capitals and punctuation')
        self.two()
        for text in ('one', 'two'):
            w.feed(1, block('a'))
            w.feed(1, block('b'), 1)
            self.events.wait('lanes', lambda v, text=text: text in v[1][0].lower() and v[1][1])
            if text == 'one':
                w.set_language(french)
                self.events.wait('language')
        self.assertEqual(sorted(line[11:].lower() for line in self.events.snapshot(w).splitlines()),
                         ['discord: one', 'discord: two', 'firefox: four', 'firefox: three'])

    def test_twice_the_audio_is_not_falling_behind(self):
        w = engine.RecognitionWorker(lambda *a: self.fail(a), load=lambda: None)
        w.set_lanes(APPS, NAMES)
        w.set_source(1)
        for _ in range(w.MAX_BACKLOG):
            w.feed(1, SPEECH)
            w.feed(1, SPEECH, 1)
        self.assertEqual(w.backlog, 2 * w.MAX_BACKLOG)

    def test_each_lane_has_its_own_sound_labels(self):
        made = []

        class Tagger:
            def __init__(self, on_sounds, on_failed=None):
                self.on_sounds, self.heard, self.running = on_sounds, 0, False
                made.append(self)

            def start(self):
                self.running = True

            def stop(self):
                self.running = False

            def feed(self, pcm):
                self.heard += 1

            def reset(self):
                pass
        w = self.worker(tagger=Tagger)
        with patch.object(engine.worker, 'sound_model_dir', lambda: Path('/model')):
            w.set_sounds(True)
        self.assertEqual(len(made), 1)  # one source, one tagger
        self.two()
        first, second = made
        w.feed(1, SILENCE)
        w.feed(1, SILENCE, 1)
        self.assertEqual((first.heard, second.heard), (1, 1))
        second.on_sounds(['doorbell'])
        self.assertEqual(self.events.wait('lanes', lambda v: v[1][1])[1], ('', '[Doorbell]'))
        w.set_lanes(None)
        self.assertEqual((first.running, second.running), (True, False))
        self.two(2)
        self.assertTrue(made[2].running)
        w.set_sounds(False)
        self.assertEqual([t.running for t in made], [False] * 3)


class CaptureTwoAppsTests(unittest.TestCase):
    """Two apps' sound on one connection: each app's streams reach its own lane only."""

    def capture(self, connection):
        self.audio, self.told = queue.Queue(), queue.Queue()
        capture = engine.Capture(lambda *a: self.audio.put(a), on_app=lambda *a: self.told.put(a),
                                 gst=FakeGst('ok'), connect=lambda: connection)
        self.addCleanup(capture.stop)
        return capture

    def test_each_apps_sound_goes_to_its_own_lane(self):
        connection = FakeConnection([playback(1), playback(2, 'firefox', 'Firefox'), playback(3, 'mpv', 'mpv')])
        capture = self.capture(connection)
        capture.start(engine.app_device('Discord'), 5, engine.app_device('firefox'))
        self.assertEqual(self.told.get(timeout=2), (5, True, 'Discord', 0))
        self.assertEqual(self.told.get(timeout=2), (5, True, 'Firefox', 1))
        self.assertEqual(connection.records, [1, 2])  # and mpv is not heard at all
        size = engine.capture.BLOCK
        connection.recording(2).sound.append(b'b' * size)
        self.assertEqual(self.audio.get(timeout=2), (5, b'b' * size, 1))
        connection.recording(1).sound.append(b'a' * size)
        self.assertEqual(self.audio.get(timeout=2), (5, b'a' * size, 0))
        capture.stop()
        self.assertTrue(capture.wait_stopped(3))
        self.assertTrue(connection.closed)
        self.assertTrue(all(r.closed for r in connection.recordings))

    def test_an_app_that_makes_its_stream_again_stays_on_its_lane(self):
        connection = FakeConnection([playback(1), playback(2, 'firefox', 'Firefox')])
        capture = self.capture(connection)
        capture.start(engine.app_device('Discord'), 1, engine.app_device('firefox'))
        self.told.get(timeout=2), self.told.get(timeout=2)
        connection.set_streams(playback(1), playback(7, 'firefox', 'Firefox'))
        end = time.monotonic() + 2
        while 7 not in connection.records and time.monotonic() < end:
            time.sleep(0.01)
        connection.recording(7).sound.append(b'b' * engine.capture.BLOCK)
        self.assertEqual(self.audio.get(timeout=2)[2], 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
