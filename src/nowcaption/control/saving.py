"""Copying and saving the transcript (every kept session and this one, see History.full_transcript),
and saving a session as subtitles (engine/subtitles.py). Save asks where, then writes in the
background, each destination's writes in order, and Quit waits for them (app.quitting). Uses the
app's window, history and recognition worker (app.listening); never imports the windows (ui), and
app.py only for annotations."""
from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING

import gi

gi.require_version('Gtk', '4.0')
from gi.repository import Gio, GLib, Gtk

from .. import engine

if TYPE_CHECKING:  # for annotations only
    from ..app import NowCaption

LOG = logging.getLogger(__name__)


class Saving:
    """Copy and Save (as text or subtitles), and the writes they have queued."""

    def __init__(self, app: NowCaption) -> None:
        self.app = app
        self.save_queues = {}  # destination URI -> accepted writes, in snapshot order

    def copy_transcript(self) -> None:
        """Copy every kept session and this one to the clipboard (the menu's Copy)."""
        def copy(text):
            text = self.app.history.full_transcript(text)
            self.app.window.get_clipboard().set(text)
            self.app.window.show_status('Transcript copied.' if text else 'Nothing to copy yet.', seconds=3)
        if self.app.listening.worker:
            try:
                self.app.listening.worker.snapshot(copy)
            except Exception as e:
                self.app.window.show_status(f'Could not copy the transcript: {e}', seconds=8)

    def save_transcript(self) -> None:
        """Ask where to save every kept session and this one, then write them there in the
        background (Save, Ctrl+S)."""
        if not self.app.listening.worker or self.app.closing or self.app.quitting.quit_requested:
            return

        def chosen(f):
            def failed_snapshot(error):
                self.app.window.show_status(f'Could not save the transcript: {error}', seconds=8)
                self.app.quitting.finish_save(False)

            try:
                self.app.listening.worker.snapshot(
                    lambda text: self.write_transcript(f, self.app.history.full_transcript(text), tracked=True),
                    on_error=failed_snapshot)
            except Exception as e:
                failed_snapshot(e)

        name = GLib.DateTime.new_now_local().format('Captions %Y-%m-%d %H.%M.txt')
        self.ask_where('Save transcript', name, 'transcript', chosen)

    def save_subtitles(self, kind: str, started: float | None = None) -> None:
        """Ask where to save a session as subtitles, SubRip (kind 'srt') or WebVTT ('vtt'), then
        write them there in the background. started: when the earlier session to save started, as
        the history keeps it; None for this one. This session's times are to the millisecond and
        count from when it started, or was last cleared; an earlier one's are to the second (see
        engine.kept_lines) and count from when it started. Its file does not say which lines are two
        apps' and which names are only words, so there the names stay in the text."""
        if self.app.closing or self.app.quitting.quit_requested or (started is None and not self.app.listening.worker):
            return
        origin = self.session_start()[0] if started is None else started

        def chosen(f):
            if started is not None:
                lines = engine.kept_lines(self.app.history.earlier_session(started), started)
                self.write_subtitles(f, kind, lines, started)
                return

            def failed_snapshot(error):
                self.app.window.show_status(f'Could not save the subtitles: {error}', seconds=8)
                self.app.quitting.finish_save(False)

            try:
                self.app.listening.worker.snapshot(
                    lambda lines: self.write_subtitles(f, kind, lines, *self.session_start(),
                                                       names=self.app.listening.named),
                    on_error=failed_snapshot, timed=True)
            except Exception as e:
                failed_snapshot(e)

        name = GLib.DateTime.new_from_unix_local(int(origin)).format(f'Captions %Y-%m-%d %H.%M.{kind}')
        self.ask_where('Save subtitles', name, 'subtitles', chosen)

    def session_start(self) -> tuple[float, bool]:
        """When this session's subtitles count from, and whether that is when it was cleared:
        the last Clear, or else when NowCaption started."""
        cleared = self.app.listening.cleared
        return (cleared, True) if cleared else (self.app.started, False)

    def ask_where(self, title: str, name: str, what: str, then: Callable[[Gio.File], None],
                  folder: Gio.File | None = None, parent: Gtk.Window | None = None) -> None:
        """Ask where to save, suggesting this file name. Once a file is chosen, Quit waits for
        the save (Quitting.begin_save) and then(file) starts it, unless NowCaption is closing by
        then. what: 'transcript' or 'subtitles', for the message if the dialog fails. folder: the
        one to offer first; parent: the window that asks (the caption box is too small to host a dialog)."""
        dialog = Gtk.FileDialog(title=title, initial_name=name)
        if folder:
            dialog.set_initial_folder(folder)

        def chosen(d, result):
            try:
                f = d.save_finish(result)
            except GLib.Error as e:
                if not e.matches(Gtk.DialogError.quark(), Gtk.DialogError.DISMISSED):
                    self.app.window.show_status(f'Could not save the {what}: {e.message}', seconds=8)
                return
            if self.app.closing or self.app.quitting.quit_requested:
                return
            self.app.quitting.begin_save()
            then(f)

        dialog.save(parent, None, chosen)

    def write_subtitles(self, f: Gio.File, kind: str, lines: list[tuple[float, str]], origin: float,
                        cleared: bool = False, names: Iterable[str] = ()) -> None:
        """Write lines ([(time, text)]) to f as subtitles timed from origin (when the session
        started, or with cleared, when it was cleared); Quit already waits for this save. names: what
        two apps captioned at once were called (engine.subtitle_file). With nothing to show, say so and
        write nothing."""
        try:
            text = engine.subtitle_file(kind, lines, origin, engine.times_note(origin, cleared), names)
        except Exception as e:  # Quit must not wait for a save that never comes
            LOG.exception('Could not make the subtitles')
            self.app.window.show_status(f'Could not save the subtitles: {e}', seconds=8)
            self.app.quitting.finish_save(False)
            return
        if not text:
            self.app.window.show_status('Nothing to save yet.', seconds=3)
            self.app.quitting.finish_save(True)
            return
        clock = GLib.DateTime.new_from_unix_local(int(origin)).format('%H:%M:%S')
        self.write_file(f, text.encode(), tracked=True, what='subtitles', note=f' Their times count from {clock}.')

    def write_transcript(self, f: Gio.File, text: str, tracked: bool = False) -> None:
        """Queue saves to each destination so an older write cannot replace newer text. tracked:
        Quit already waits for this save (Quitting.begin_save)."""
        self.write_file(f, (text + '\n').encode(), tracked)

    def write_file(self, f: Gio.File, data: bytes, tracked: bool = False, what: str = 'transcript',
                   note: str = '', done: Callable[[str], None] | None = None) -> None:
        """Queue data for f after the writes already queued for it, so an older write cannot
        replace a newer one. tracked: Quit already waits for this save (Quitting.begin_save).
        what and note, for the messages: "Transcript saved to <file>.<note>", or "Could not save
        the transcript: …". done(error) is called once it is written ('') or has failed."""
        if not tracked:
            self.app.quitting.begin_save()
        key = f.get_uri()
        queue = self.save_queues.setdefault(key, [])
        queue.append((f, data, what, note, done))
        if len(queue) == 1:
            self.start_save(key)

    def start_save(self, key: str) -> None:
        """Write one queued snapshot asynchronously; other destinations can proceed in parallel."""
        queue = self.save_queues[key]
        f, data, what, note, done = queue[0]

        def finished(success):
            queue.pop(0)
            if not queue:
                del self.save_queues[key]
            self.app.quitting.finish_save(success)
            if queue:
                self.start_save(key)

        def failed(error):
            LOG.warning('Saving the %s failed: %s', what, error)
            self.app.window.show_status(f'Could not save the {what}: {error}', seconds=8)
            finished(False)
            if done:
                done(str(error))

        def written(f, result):
            try:
                f.replace_contents_finish(result)
            except GLib.Error as e:
                failed(e.message)
                return
            self.app.window.show_status(f'{what.capitalize()} saved to {f.get_basename()}.{note}', seconds=4)
            finished(True)
            if done:
                done('')
        try:
            f.replace_contents_bytes_async(GLib.Bytes.new(data), None, False,
                                           Gio.FileCreateFlags.REPLACE_DESTINATION, None, written)
        except Exception as e:
            failed(e)
