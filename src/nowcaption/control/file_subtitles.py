"""Subtitles from a file: the words of a video or sound file the user chose, as SubRip or WebVTT,
without playing it. Runs one engine.FileTranscriber at a time on the file's sound (media.py), and
keeps what the window about it (ui/file_window.py) shows. Live captions carry on meanwhile. Uses
the app's settings, word list, languages and saving; never imports the windows (ui), and app.py
only for annotations."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from gi.repository import Gio, GLib

from .. import engine, words
from .media import MediaAudio

if TYPE_CHECKING:  # for annotations only
    from ..app import NowCaption


@dataclass
class FileJob:
    """One file: how far it is, and then its lines."""
    path: Path
    state: str = 'running'  # then 'done' or 'failed'
    seconds: float = 0.0    # of the file's sound recognised so far
    duration: float | None = None  # the file's length, once known
    speed: float = 0.0      # seconds of the file a second, over the whole run
    line: str = ''          # the newest finished line
    lines: list = field(default_factory=list)  # (time, text), for engine.file_subtitles
    message: str = ''       # why it failed
    saved: bool = False

    @property
    def name(self) -> str:
        """The file's name as it can be shown: one that is not UTF-8 has its odd bytes replaced."""
        return os.fsencode(self.path.name).decode('utf-8', 'replace')

    @property
    def left(self) -> float | None:
        """About how many seconds are left, or None while that is a guess."""
        if not self.duration or self.speed <= 0 or self.seconds < 10:
            return None
        return max(0.0, self.duration - self.seconds) / self.speed


class FileSubtitles:
    """Owns the file being worked on. All methods run on the GTK thread; the transcriber reports
    back with GLib.idle_add."""

    def __init__(self, app: NowCaption) -> None:
        self.app = app
        self.job = None  # the FileJob shown, until the next or the window closes
        self.transcriber = None
        self.started = 0  # when the job started, on GLib's monotonic clock (µs)

    def start(self, path: str | Path, language: str, turbo: bool) -> None:
        """Recognise this file, spoken in this installed language, in place of any other."""
        if self.app.closing or self.app.quitting.quit_requested:
            return
        self.cancel()
        self.app.settings.set('file_turbo', turbo)
        job = self.job = FileJob(Path(path))
        pack = self.app.languages.installed.get(language)
        if pack is None and language != engine.ENGLISH:  # removed meanwhile: never English in its place
            job.state, job.message = 'failed', f'{self.app.languages.name(language)} is not installed any more.'
            return self.changed()
        self.started = GLib.get_monotonic_time()
        self.transcriber = engine.FileTranscriber(
            MediaAudio(path), lambda kind, value: GLib.idle_add(self.on_event, job, kind, value),
            pack=pack, fixes=words.WordFixes(self.app.word_list),
            profanity=self.app.settings.get('profanity'), pieces=engine.turbo_pieces() if turbo else 1,
            chinese_script=self.app.settings.get('chinese_script'))
        self.transcriber.start()
        self.changed()

    def cancel(self) -> None:
        """Stop without waiting, and forget the file."""
        if self.transcriber:
            self.transcriber.cancel()
        self.job = None
        self.changed()

    def on_event(self, job, kind, value):
        """The transcriber's news of job, passed to the GTK thread; nothing if it was cancelled."""
        if job is not self.job or self.app.closing:
            return False
        if kind == 'progress':
            job.seconds, duration, job.line = value
            job.duration = duration or job.duration
            job.speed = job.seconds / max(0.001, (GLib.get_monotonic_time() - self.started) / 1e6)
        elif kind == 'done':
            job.state, job.lines = 'done', value
        else:
            job.state, job.message = 'failed', value
        self.changed()
        return False

    def changed(self) -> None:
        """Show the file's news in its window, if that is open."""
        if self.app.file_window:
            self.app.file_window.show_job()

    def save(self, kind: str) -> None:
        """Ask where to save the file's subtitles, 'srt' or 'vtt', named after the file, so players
        find them beside it."""
        job = self.job
        if job is None or not job.lines:
            return

        def written(error):
            job.saved = job.saved or not error
            if self.app.file_window:
                self.app.file_window.saved(error)

        def chosen(f):
            self.app.saving.write_file(f, engine.file_subtitles(kind, job.lines).encode(), tracked=True,
                                       what='subtitles', done=written)
        self.app.saving.ask_where('Save subtitles', f'{Path(job.name).stem}.{kind}', 'subtitles', chosen,
                                  folder=self.folder(job.path), parent=self.app.file_window)

    @staticmethod
    def folder(path: Path) -> Gio.File | None:
        """The folder to offer first: the file's own, unless the Flatpak sees only the one file
        (the document portal's folder, …/doc/<id>/), where a new file would not reach the real folder."""
        if path.is_relative_to(f'/run/user/{os.getuid()}/doc') or path.is_relative_to('/run/flatpak/doc'):
            return None
        return Gio.File.new_for_path(str(path.parent))

    def stop(self) -> None:
        """The app is shutting down: stop without waiting (see threads_finished)."""
        if self.transcriber:
            self.transcriber.cancel()

    def threads_finished(self, timeout: float) -> bool:
        """After the main loop: whether the transcriber left native code in time (see
        Listening.threads_finished)."""
        if self.transcriber and self.transcriber.is_alive():
            self.transcriber.join(timeout)
        return not (self.transcriber and self.transcriber.is_alive())
