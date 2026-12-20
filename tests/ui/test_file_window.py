#!/usr/bin/env python3
"""Subtitles from a file: the window's page for each step, what it asks before letting work go, and
the app behind it (control/file_subtitles.py): starting, cancelling, saving beside the file and
quitting. On the test display, with a stand-in for the transcriber; no models are loaded.

From the subtitles from a file feature (2026-12-20).
"""
import gc
import os
import time
import unittest
import weakref
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from support.windows import SKIP, nc, shared_app

if nc:  # GTK and a display are there
    from gi.repository import Adw, Gio

    from nowcaption import engine
    from nowcaption.control import file_subtitles
    from nowcaption.engine.file_transcriber import START
    from nowcaption.ui import file_window

LINES = [(86400.0 + 2, 'Hello there.'), (86400.0 + 5, 'How are you?')]


def settle():
    context = nc.GLib.MainContext.default()
    for _ in range(50):
        while context.pending():
            context.iteration(False)


def until(true, seconds=5):
    """Run the main loop until true() (a dialog opens or closes with the screen's next frames: at once
    in newer libadwaita, a moment later in 1.5), or this long; returns whether it became true."""
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end:
        if not nc.GLib.MainContext.default().iteration(False):
            time.sleep(0.005)
    settle()
    return bool(true())


def moment():
    """As long as anyone takes to read a dialog and press a button: libadwaita 1.5 leaves a dialog open
    for good if it is answered before its first frames are drawn."""
    until(lambda: False, 0.4)


class FakeTranscriber:
    """Records what it was made with; the test sends its events."""
    made = []

    def __init__(self, audio, on_event, **kwargs):
        self.audio, self.on_event, self.kwargs = audio, on_event, kwargs
        self.started = self.cancelled = False
        FakeTranscriber.made.append(self)

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True

    def is_alive(self):
        return False


@unittest.skipIf(nc is None, SKIP)
class FileWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()
        assert LINES[0][0] == START + 2

    def setUp(self):
        FakeTranscriber.made.clear()
        patcher = patch.object(file_subtitles.engine, 'FileTranscriber', FakeTranscriber)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.app.settings.set, 'file_turbo', False)
        self.statuses = []
        had, self.app.window = self.app.window, NS(box_height=lambda: 100, refresh_menu=lambda: None,
            show_status=lambda text, seconds=None, sticky=False: self.statuses.append(text))
        self.addCleanup(setattr, self.app, 'window', had)
        self.app.open_file_window()
        self.window = self.app.file_window
        self.addCleanup(self.close)
        settle()

    def close(self):
        if self.app.file_window:
            self.app.file_window.sure = True
            if self.app.file_window.asking:
                moment()
                self.app.file_window.asking.force_close()
                until(lambda: not self.app.file_window.get_visible_dialog())
            self.app.file_window.close()
        self.assertTrue(until(lambda: self.app.file_window is None))

    def page(self):
        return self.window.stack.get_visible_child_name()

    def start(self, path='/films/My film.mp4'):
        self.window.start(Gio.File.new_for_path(path))
        return FakeTranscriber.made[-1]

    def send(self, transcriber, kind, value):
        transcriber.on_event(kind, value)
        settle()

    def finish(self, lines=None):
        transcriber = self.start()
        self.send(transcriber, 'done', LINES if lines is None else lines)
        return transcriber

    def answer(self, label):
        """Press this button of the dialog that asks; returns the dialog's heading."""
        def find(widget):
            if isinstance(widget, nc.Gtk.Button) and widget.get_label() == label:
                return widget
            child = widget.get_first_child()
            while child:
                found = find(child)
                if found:
                    return found
                child = child.get_next_sibling()
            return None
        self.assertTrue(until(lambda: self.window.get_visible_dialog() and find(self.window.get_visible_dialog())))
        moment()
        dialog = self.window.get_visible_dialog()
        find(dialog).emit('clicked')
        self.assertTrue(until(lambda: self.window.asking is None and self.window.get_visible_dialog() is None))
        return dialog.get_heading()

    # --- the steps ------------------------------------------------------------------------------

    def test_it_starts_by_asking_for_a_file_in_the_language_of_the_captions(self):
        self.assertEqual(self.page(), 'choose')
        self.assertEqual(self.window.chosen_language(), 'en')
        self.assertFalse(self.window.turbo.get_active())

    def test_a_file_starts_at_once_with_the_users_word_list_and_filter(self):
        self.app.settings.set('profanity', 'mask')
        self.addCleanup(self.app.settings.set, 'profanity', 'off')
        with patch.object(self.app, 'word_list', [('in video', 'NVIDIA')]):
            made = self.start()
        self.assertTrue(made.started)
        self.assertEqual(str(made.audio.path), '/films/My film.mp4')
        self.assertEqual((made.kwargs['pack'], made.kwargs['profanity'], made.kwargs['pieces']), (None, 'mask', 1))
        self.assertEqual(made.kwargs['fixes'].heard('in video'), 'nvidia')
        self.assertEqual(self.page(), 'running')
        self.assertEqual(self.window.running.get_title(), 'My film.mp4')

    def test_turbo_is_remembered_and_asks_for_pieces(self):
        self.window.turbo.set_active(True)
        with patch.object(file_subtitles.engine, 'turbo_pieces', lambda: 5):
            self.assertEqual(self.start().kwargs['pieces'], 5)
        self.assertTrue(self.app.settings.get('file_turbo'))

    def test_enter_presses_each_pages_main_button_but_never_cancel(self):
        def focused():
            return self.window.get_focus().get_label()
        self.window.present()
        settle()
        self.assertEqual(focused(), 'Choose a file…')
        made = self.start()
        settle()
        focus = self.window.get_focus()
        self.assertFalse(isinstance(focus, nc.Gtk.Button) and focus.get_label() == 'Cancel')
        self.send(made, 'done', LINES)
        self.assertEqual(focused(), 'Save as SRT…')
        self.app.file_job.saved = True
        self.window.on_again(None)
        settle()
        self.assertEqual(focused(), 'Choose a file…')
        self.send(self.start(), 'failed', 'This file has no sound.')
        self.assertEqual(focused(), 'Choose another file')

    def test_progress_shows_how_far_it_is_and_the_newest_line(self):
        made = self.start()
        self.send(made, 'progress', (0.0, None, ''))
        self.assertEqual(self.window.times.get_label(), 'Starting…')
        with patch.object(file_subtitles.GLib, 'get_monotonic_time', lambda: self.app.file_subtitles.started + 10e6):
            self.send(made, 'progress', (900.0, 3600.0, 'Nice to meet you.'))
        self.assertEqual(self.window.bar.get_fraction(), 0.25)
        self.assertEqual(self.window.times.get_label(), '15:00 of 1:00:00 · less than a minute left')
        self.assertEqual(self.window.line.get_label(), 'Nice to meet you.')

    def test_turbo_promises_what_this_processor_can_give(self):
        for pieces, gain in ((2, '1.5 times faster'), (3, 'twice as fast'), (4, '2.5 times faster'),
                             (6, '3 times faster')):
            with patch.object(file_window.engine, 'turbo_pieces', lambda n=pieces: n):
                self.window.choose_page()
            self.assertTrue(self.window.turbo.get_visible())
            self.assertIn(f'About {gain}, using up to {pieces} processor cores', self.window.turbo.get_subtitle())
        with patch.object(file_window.engine, 'turbo_pieces', lambda: 1):
            self.window.choose_page()
        self.assertFalse(self.window.turbo.get_visible(), 'no Turbo where it would gain nothing')

    def test_the_time_left_reads_well(self):
        self.assertEqual([file_window.left_text(s) for s in (5, 59, 61, 240, 3600, 5400)],
                         ['less than a minute left', 'less than a minute left', 'about 1 min left',
                          'about 4 min left', 'about 1 h 0 min left', 'about 1 h 30 min left'])
        self.assertEqual([file_window.clock(s) for s in (0, 207.4, 3725)], ['0:00', '3:27', '1:02:05'])

    def test_finished_subtitles_are_shown_before_they_are_saved(self):
        self.finish()
        self.assertEqual(self.page(), 'done')
        self.assertEqual(self.window.done.get_title(), 'Subtitles ready')
        self.assertIn('2 subtitles', self.window.done.get_description())
        buffer = self.window.text.get_buffer()
        self.assertTrue(buffer.get_text(*buffer.get_bounds(), False).startswith(
            '1\n00:00:01,500 --> 00:00:04,500\nHello there.'))

    def test_a_file_without_speech_says_so_and_offers_nothing_to_save(self):
        self.finish([])
        self.assertEqual(self.window.done.get_title(), 'No speech found')
        self.assertFalse(self.window.save_row.get_visible())
        self.assertFalse(self.window.unfinished())

    def test_a_failure_says_why_and_leads_back_to_choosing(self):
        self.send(self.start('/films/<b>odd.mp4'), 'failed', 'This file has no sound.')
        self.assertEqual(self.page(), 'failed')
        self.assertEqual(self.window.failed.get_description(),
                         '&lt;b&gt;odd.mp4\n\nThis file has no sound.')
        self.window.on_again(None)
        self.assertEqual(self.page(), 'choose')

    def test_a_file_that_is_not_on_this_computer_is_never_fetched(self):
        self.window.start(Gio.File.new_for_uri('https://example.org/film.mp4'))
        self.assertEqual(FakeTranscriber.made, [])
        self.assertEqual(self.page(), 'choose')

    def test_news_of_a_cancelled_file_is_ignored(self):
        first = self.start()
        self.window.on_again(None)
        self.assertTrue(first.cancelled)
        self.assertEqual(self.page(), 'choose')
        self.send(first, 'done', LINES)
        self.assertEqual(self.page(), 'choose')
        second = self.start('/films/other.mp4')
        self.send(first, 'failed', 'too late')
        self.assertEqual((self.page(), self.app.file_job.path.name), ('running', 'other.mp4'))
        self.assertFalse(second.cancelled)

    def test_a_name_that_is_not_utf_8_is_shown_all_the_same(self):
        path = os.fsdecode(b'/films/caf\xe9.mp3')
        with patch.object(self.window, 'app', self.app):
            self.app.start_file(path, 'en', False)
        self.assertEqual((self.page(), self.window.running.get_title()), ('running', 'caf\ufffd.mp3'))
        self.send(FakeTranscriber.made[-1], 'done', LINES)
        self.assertEqual(self.page(), 'done')
        self.assertEqual(self.save()[0]['initial_name'], 'caf\ufffd.srt')

    def test_a_language_downloaded_or_removed_meanwhile_is_noticed(self):
        spanish = NS(name='Spanish', language='es', cased=True)
        both = [('en', 'English', ''), ('es', 'Spanish (Español)', '')]
        with patch.object(self.app.languages, 'spoken', lambda: both), \
                patch.dict(self.app.languages.installed, es=spanish):
            self.app.languages.changed()
            self.assertEqual(self.window.codes, ['en', 'es'])
            self.window.language.set_selected(1)
            self.app.languages.changed()  # a download's progress, say
            self.assertEqual(self.window.chosen_language(), 'es')
            self.assertIs(self.start().kwargs['pack'], spanish)
            self.window.on_again(None)
        self.window.start(Gio.File.new_for_path('/films/a.mp4'))  # its pack has just gone
        self.assertEqual(len(FakeTranscriber.made), 1, 'never recognised as English instead')
        self.assertEqual(self.page(), 'failed')
        self.assertIn('is not installed any more', self.window.failed.get_description())

    # --- dropping and closing -------------------------------------------------------------------

    def test_a_dropped_file_starts_unless_work_would_be_lost(self):
        dropped = NS(get_files=lambda: [Gio.File.new_for_path('/films/dropped.mkv')])
        self.assertTrue(self.window.on_drop(None, dropped, 0, 0))
        self.assertEqual(len(FakeTranscriber.made), 1)
        self.assertFalse(self.window.on_drop(None, dropped, 0, 0), 'one is being worked on')
        self.send(FakeTranscriber.made[-1], 'done', LINES)
        self.assertFalse(self.window.on_drop(None, dropped, 0, 0), 'its subtitles are not saved')
        self.app.file_job.saved = True
        self.assertTrue(self.window.on_drop(None, dropped, 0, 0))

    def test_files_opened_with_nowcaption_start_unless_work_would_be_lost(self):
        """Issue #17. app.open_files opens the window, or brings it to the front, and hands them over."""
        toasts = []
        files = [Gio.File.new_for_path(f'/films/{n}.mkv') for n in 'ab']
        with patch.object(self.window.toasts, 'add_toast', lambda toast: toasts.append(toast.get_title())):
            self.app.open_files(files[:1])
            self.assertEqual((len(FakeTranscriber.made), toasts), (1, []))
            self.assertEqual(self.page(), 'running')
            self.app.open_files(files[1:])
            self.assertEqual(toasts.pop(), 'Still working on another file')
            self.send(FakeTranscriber.made[-1], 'done', LINES)
            self.app.open_files(files[1:])
            self.assertEqual(toasts.pop(), 'Save these subtitles first, then open the next')
            self.assertEqual(len(FakeTranscriber.made), 1)
            self.app.file_job.saved = True
            self.app.open_files(files)
            self.assertEqual(toasts.pop(), 'One file at a time: only the first was opened')
            self.assertEqual(len(FakeTranscriber.made), 2)

    def test_closing_asks_first_while_a_file_is_worked_on_or_unsaved(self):
        made = self.start()
        self.window.close()
        settle()
        self.assertIs(self.app.file_window, self.window)
        self.assertEqual(self.answer('Continue'), 'Stop making the subtitles?')
        self.assertIs(self.app.file_window, self.window)
        self.assertFalse(made.cancelled)
        self.send(made, 'done', LINES)
        self.window.close()
        settle()
        self.assertEqual(self.answer('Discard'), 'Discard the subtitles?')
        self.assertFalse(self.window.get_visible())
        self.assertIsNone(self.app.file_window)
        self.assertIsNone(self.app.file_job)

    def test_a_file_that_finishes_while_the_window_asks_is_not_thrown_away(self):
        made = self.start()
        self.window.close()
        settle()
        self.assertTrue(until(self.window.get_visible_dialog))
        self.send(made, 'done', LINES)
        self.assertTrue(until(lambda: self.window.asking is None and self.window.get_visible_dialog() is None))
        self.assertEqual((self.page(), self.app.file_job.lines), ('done', LINES))
        self.assertTrue(self.window.unfinished(), 'and closing asks about them afresh')

    def test_quit_asks_too_but_logging_out_does_not(self):
        quits = []
        with patch.object(self.app.quitting, 'quit', lambda: quits.append(1)):
            self.start()
            self.app.quitting.ask_quit()
            settle()
            self.assertEqual(self.answer('Continue'), 'Stop making the subtitles?')
            self.assertEqual(quits, [])
            self.app.quitting.ask_quit()
            settle()
            self.answer('Stop')
            self.assertEqual(quits, [1])
            self.app.quitting.request_quit()  # SIGTERM: nobody may be there to answer
            self.assertEqual(quits, [1, 1])
            self.app.file_subtitles.cancel()
            self.app.quitting.ask_quit()
            self.assertEqual(quits, [1, 1, 1])

    def test_closing_with_nothing_to_lose_asks_nothing_and_frees_the_window(self):
        gone = weakref.ref(self.window)
        self.window.close()
        self.assertTrue(until(lambda: self.app.file_window is None))
        self.window = None
        settle()
        gc.collect()
        settle()
        gc.collect()
        self.assertIsNone(gone(), 'something still holds the closed window')

    # --- saving ---------------------------------------------------------------------------------

    def save(self, kind='srt', fail=False):
        """Press Save as…, choosing a file in the dialog; returns what the dialog was given and what
        was written."""
        given, written = {}, []
        target = NS(get_uri=lambda: 'file:///films/out', get_basename=lambda: f'My film.{kind}')

        def write(data, *args):
            written.append(bytes(data.get_data()))
            args[-1](target, None)

        def finish(result):
            if fail:
                raise nc.GLib.Error('disk full')
        target.replace_contents_bytes_async, target.replace_contents_finish = write, finish
        dialog = NS(save_finish=lambda result: target)
        dialog.set_initial_folder = lambda f: given.update(folder=f.get_path())
        dialog.save = lambda parent, cancellable, chosen: (given.update(parent=parent), chosen(dialog, None))

        def make(**kwargs):
            given.update(kwargs)
            return dialog
        from nowcaption.control import saving
        with patch.object(saving.Gtk, 'FileDialog', make):
            button = self.window.save_row.get_first_child()
            self.window.on_save(button if kind == 'srt' else button.get_next_sibling())
        return given, written

    def test_subtitles_are_offered_beside_the_file_under_its_name(self):
        self.finish()
        given, written = self.save()
        self.assertEqual((given['initial_name'], given['folder']), ('My film.srt', '/films'))
        self.assertIs(given['parent'], self.window)
        self.assertEqual(written, [engine.file_subtitles('srt', LINES).encode()])
        self.assertTrue(self.app.file_job.saved)
        self.assertFalse(self.window.unfinished(), 'nothing to ask about any more')
        self.assertEqual(self.app.quitting.pending_saves, 0)
        given, written = self.save('vtt')
        self.assertEqual(given['initial_name'], 'My film.vtt')
        self.assertTrue(written[0].startswith(b'WEBVTT'))

    def test_a_save_that_fails_leaves_them_unsaved(self):
        self.finish()
        self.save(fail=True)
        self.assertFalse(self.app.file_job.saved)
        self.assertTrue(self.window.unfinished())
        self.assertIn('Could not save the subtitles: disk full', self.statuses[-1])

    def test_the_flatpaks_view_of_a_single_file_is_not_offered_as_a_folder(self):
        folder = file_subtitles.FileSubtitles.folder
        for path in (f'/run/user/{os.getuid()}/doc/1a2b/film.mp4', '/run/flatpak/doc/1a2b/film.mp4'):
            self.assertIsNone(folder(Path(path)))
        self.assertEqual(folder(Path('/run/media/me/disk/film.mp4')).get_path(), '/run/media/me/disk')

    # --- quitting -------------------------------------------------------------------------------

    def test_quitting_stops_the_file_and_waits_for_its_thread(self):
        made = self.start()
        self.app.file_subtitles.stop()
        self.assertTrue(made.cancelled)
        self.assertTrue(self.app.file_subtitles.threads_finished(0))
        made.is_alive, made.join = lambda: True, lambda timeout: None
        self.assertFalse(self.app.file_subtitles.threads_finished(0))
        made.is_alive = lambda: False

    def test_the_window_uses_no_icon_gtk_lacks(self):
        theme = nc.Gtk.IconTheme.get_for_display(self.window.get_display())
        for page in (self.window.running, self.window.failed):
            self.assertTrue(theme.has_icon(page.get_icon_name()), page.get_icon_name())
        self.assertIsInstance(self.window.running, Adw.StatusPage)


if __name__ == '__main__':
    unittest.main(verbosity=2)
