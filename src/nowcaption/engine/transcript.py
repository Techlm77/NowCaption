"""The session's finished lines (TranscriptStore): an unnamed temporary file that Copy and Save
read, and the session's history file while history is on. Depends on nothing else in NowCaption.
"""
from __future__ import annotations

import logging
import os
import tempfile
import time
from array import array
from collections.abc import Callable
from pathlib import Path

LOG = logging.getLogger(__name__)


def stamp(ts: float) -> str:
    """The '[HH:MM:SS] ' in front of a transcript line, in local time."""
    return time.strftime('[%H:%M:%S] ', time.localtime(ts))


def cache_dir() -> Path:
    """$XDG_CACHE_HOME/nowcaption (in the Flatpak, ~/.var/app/<app id>/cache/nowcaption)."""
    base = os.environ.get('XDG_CACHE_HOME') or os.path.join(os.path.expanduser('~'), '.cache')
    return Path(base) / 'nowcaption'


class TranscriptStore:
    """The session's finished lines as Copy and Save export them, until Clear.

    They are appended to an unnamed temporary file in the cache folder instead of being
    kept in memory, so a long session does not make NowCaption grow. The file never has
    a name: other programs cannot open it, and the system deletes it when NowCaption
    exits, even after a crash. If it cannot be created or written, lines stay in memory.
    Each line's start time stays in memory beside it, to the millisecond (8 bytes a line), for
    subtitles: the '[HH:MM:SS] ' in front of the line has it only to the second.

    With history on (set_history), each line is also appended to the session's history file,
    which only the user can read and which is only created once something is said. If it cannot
    be written, on_warning(message) says so and the next line tries the file again. Lines that are
    not final yet can wait at its end meanwhile (keep_waiting), so that none is lost in a crash.
    """

    def __init__(self, folder: str | Path | None = None, on_warning: Callable[[str], None] | None = None) -> None:
        """folder: where the unnamed file is made (by default the cache folder, see cache_dir)."""
        self.count = self.size = 0
        self.file, self.memory = None, None
        self.times = array('d')  # when each line started, in the lines' order
        self.on_warning = on_warning
        self.history, self.history_fd = None, None
        self.history_written = None  # the file this session wrote to: Clear empties it even after history is off
        self.history_failed = False  # the last write failed, and on_warning said so
        self.waiting = []  # the lines at the end of the history file that are not final yet (keep_waiting), encoded
        self.unfinal = 0  # how many bytes at the end of history_written the next write goes over: those lines
        try:
            folder = Path(folder) if folder else cache_dir()
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            # O_TMPFILE where supported. It stays open while the store lives, so no with block.
            self.file = tempfile.TemporaryFile(dir=folder, buffering=0)  # noqa: SIM115
        except OSError as e:
            LOG.warning('Keeping the transcript in memory: %s', e)
            self.memory = []

    def append(self, ts: float, text: str) -> None:
        """A finished line that started at ts (seconds since the epoch). A line break in text
        becomes a space: each line is one line in the files, so each time stays with its line."""
        line = self._line(ts, text)
        if self.file is not None:
            data = (line + '\n').encode()
            try:
                written = 0
                while written < len(data):
                    written += os.pwrite(self.file.fileno(), data[written:], self.size + written)
            except OSError as e:
                self._keep_in_memory(e)
            else:
                self.size += len(data)
        if self.memory is not None:
            self.memory.append(line)
        self.times.append(ts)
        self.count += 1
        if self.history is not None:
            self._write_history((line + '\n').encode(), self.waiting[1:])  # it is the oldest of those waiting

    def keep_waiting(self, lines: list[tuple[float, str]]) -> None:
        """Have these lines at the end of the history file too, as (when it started, its text), though they are
        not final yet: should NowCaption crash, they are there. Each final line then takes the place of the oldest,
        and the next call replaces them all. Without history on, nothing is written."""
        if self.history is not None and (lines or self.waiting):
            self._write_history(b'', [(self._line(ts, text) + '\n').encode() for ts, text in lines])

    def set_history(self, path: str | Path | None) -> None:
        """Also keep finished lines in this file from now on, or stop when path is None."""
        if self.waiting:  # they become final after this, so they are not this file's
            self._cut_history()
        self._close_history()
        self.history = Path(path) if path else None
        self.history_failed = False  # turned on again: say so if it still cannot be written

    def lines(self) -> list[str]:
        """Every line kept so far, oldest first, each with its time in front."""
        if self.file is None:
            return list(self.memory)
        return self._read().splitlines()

    def timed_lines(self) -> list[tuple[float, str]]:
        """Every line kept so far, oldest first, as (when it started, its text without the time in
        front): what subtitles are made from."""
        return [(ts, line.partition('] ')[2]) for ts, line in zip(self.times, self.lines())]

    def clear(self) -> None:
        """Forget every line, and empty the history file this session wrote to (Clear)."""
        self.count = self.size = 0
        self.times = array('d')
        if self.file is not None:
            try:
                os.ftruncate(self.file.fileno(), 0)  # Clear frees the old text, not just hides it
            except OSError as e:
                self.memory = []
                self._keep_in_memory(e)
        if self.memory is not None:
            self.memory = []
        if self.history_written is not None:  # the session's history is cleared with it
            self.waiting = []
            try:
                if self.history_fd is not None:
                    os.ftruncate(self.history_fd, 0)
                else:  # history was turned off, or back on but not written to since
                    os.truncate(self.history_written, 0)
                self.unfinal = 0
            except FileNotFoundError:  # already deleted
                pass
            except OSError as e:
                LOG.warning('Could not clear the transcript history %s: %s', self.history_written, e)
                if self.on_warning:
                    self.on_warning(f'Could not clear the history: {e.strerror or e}')

    def __del__(self):
        if getattr(self, 'file', None) is not None:
            self.file.close()  # the system deletes the unnamed file with its last descriptor
        if getattr(self, 'history_fd', None) is not None:
            self._close_history()

    @staticmethod
    def _line(ts, text):
        return stamp(ts) + ' '.join(text.splitlines())

    def _write_history(self, final, waiting):
        """Put a final line (b'' for none), then the lines waiting, at the end of the history file, over those that
        waited there. They are written over before the rest is cut off, so a crash at any moment leaves the lines."""
        data = final + b''.join(waiting)
        start, written = None, 0
        try:
            if self.history_fd is None:
                self.history.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                # Not O_APPEND: with it, Linux's pwrite writes at the end wherever it is told to
                self.history_fd = os.open(self.history, os.O_WRONLY | os.O_CREAT | os.O_CLOEXEC, 0o600)
                if self.history != self.history_written:
                    self.history_written, self.unfinal = self.history, 0
            size = os.fstat(self.history_fd).st_size
            start = max(0, size - self.unfinal)
            while written < len(data):
                written += os.pwrite(self.history_fd, data[written:], start + written)
            if start + written < size:
                os.ftruncate(self.history_fd, start + written)
        except OSError as e:  # keep captioning; the next line opens the file again
            LOG.warning('Could not write the transcript history %s: %s', self.history, e)
            if start is not None:  # no half line stays, nor a line that was waiting
                self._cut_history(start)
            self._close_history()
            if not self.history_failed and self.on_warning:  # once, not for every line while it fails
                self.on_warning(f'Could not save the history: {e.strerror or e}')
            self.history_failed = True
        else:
            self.history_failed = False
            self.waiting, self.unfinal = waiting, len(data) - len(final)

    def _cut_history(self, end=None):
        """Take what follows end (by default the lines waiting) off the history file. If that fails, the next write
        goes over it."""
        self.waiting = []
        try:
            size = os.fstat(self.history_fd).st_size
            end = max(0, size - self.unfinal) if end is None else end
            self.unfinal = size - end
            os.ftruncate(self.history_fd, end)
            self.unfinal = 0
        except OSError as e:
            LOG.warning('Could not take the newest lines off the transcript history %s: %s', self.history_written, e)

    def _close_history(self):
        if self.history_fd is not None:
            try:
                os.close(self.history_fd)
            except OSError:
                pass
        self.history_fd, self.waiting = None, []

    def _read(self):
        data, fd = b'', self.file.fileno()
        while len(data) < self.size:
            chunk = os.pread(fd, self.size - len(data), len(data))
            if not chunk:
                break
            data += chunk
        return data.decode(errors='replace')

    def _keep_in_memory(self, error):
        LOG.warning('Keeping the transcript in memory from now on: %s', error)
        if self.memory is None:
            try:
                self.memory = self._read().splitlines()
            except OSError:
                LOG.exception('Earlier transcript lines could not be read back')
                self.memory = []
        self.file.close()
        self.file = None


class NoTranscript(TranscriptStore):
    """Keeps nothing, anywhere: for listening whose words are wanted only as they come (the
    teleprompter's)."""

    def __init__(self) -> None:
        self.count = self.size = 0
        self.file, self.memory, self.times = None, [], array('d')
        self.on_warning = self.history = self.history_fd = self.history_written = None
        self.history_failed, self.waiting = False, []

    def append(self, ts: float, text: str) -> None:
        """A finished line: let go."""

    def set_history(self, path: str | Path | None) -> None:
        """No history either."""
