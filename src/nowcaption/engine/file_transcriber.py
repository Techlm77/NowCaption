"""FileTranscriber: the words of a whole sound or video file, with their times, for its subtitles.

The file's sound goes through the Captioner that live captions use, as fast as the speech model
takes it, with the file's own time as the clock. So the words, the pauses that split lines and the
punctuation are what playing the file would have given: about 16 times faster than playing it, on
one processor core (Ryzen 7, English). Turbo cuts the sound at quiet moments and recognises several
pieces at once, which is about 3 times faster again for 40% more work in all; more threads on one
piece gained far less (4 threads: 1.4 times faster for 6 times the work).

It is a thread of its own with a speech model of its own, let go when it ends: live captions carry
on meanwhile, and it runs at a low priority so it slows neither them nor a game.

Reading the file is the caller's (control/media.py, through GStreamer): the engine never uses gi.
Depends on captioner.py, chinese_script.py, memory.py, models.py, profanity.py and subtitles.py (a
language pack is only named in annotations).
"""
from __future__ import annotations

import logging
import os
import re
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor, wait
from typing import TYPE_CHECKING, Protocol

import numpy as np

from ..words import WordFixes, tight
from .captioner import RATE, Captioner
from .chinese_script import SIMPLIFIED, script_converter
from .memory import release_free_memory
from .models import load_models
from .profanity import profanity_filter
from .subtitles import subtitle_file

if TYPE_CHECKING:  # for annotations only
    from .packs import Pack

LOG = logging.getLogger(__name__)

BLOCK = 1280  # 40 ms of 16 kHz PCM16: the blocks live captions are made from (capture.BLOCK)
START = 86400.0  # what the clock says at the file's start (0 would mean "not given" to subtitles.cues)
PROGRESS_S = 0.25  # how often progress is reported, at most
NICE = 10  # the threads' niceness: below the live captions and whatever else is running
TURBO_MOST = 6  # pieces at once at most: 8 were hardly faster (57 and 60 times real time)
# A piece is at least PIECE_S long, and ends at the quietest QUIET_S of the LOOK_S after that: a
# breath or a pause, so no word is cut. Each starts on a new stream, as live captions do after silence.
PIECE_S, LOOK_S, QUIET_S = 30, 15, 0.3
# A full stop that ends no sentence: "U.S.", "J.", "Mr."
SHORTENED = re.compile(r'(?:[a-z]\.)+|(?:mr|mrs|ms|dr|st|vs|etc|jr|sr)\.', re.IGNORECASE)


def turbo_pieces(cores: int | None = None) -> int:
    """How many pieces Turbo recognises at once: half the processor's threads, up to TURBO_MOST, so
    the computer stays usable; 1 (no Turbo) with fewer than four."""
    return max(1, min(TURBO_MOST, (cores or os.cpu_count() or 1) // 2))


def low_priority() -> None:
    """Run this thread at a low priority."""
    try:
        os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), NICE)
    except (AttributeError, OSError):  # not Linux, or not allowed: the default priority then
        pass


class OneAtATime:
    """The punctuation model, shared by Turbo's pieces: one uses it at a time (a few milliseconds a line)."""

    def __init__(self, punctuation) -> None:
        self.punctuation, self.lock = punctuation, threading.Lock()

    def add_punctuation_with_case(self, text: str) -> str:
        """The model's own method."""
        with self.lock:
            return self.punctuation.add_punctuation_with_case(text)


class FileAudio(Protocol):
    """A file's sound: iterating gives it in order as 16 kHz mono PCM16 bytes of any length (b''
    while there is none yet, so a cancel is noticed), raising an exception whose text says what is
    wrong with the file. duration: the file's length in seconds, or None while it is not known."""
    duration: float | None

    def __iter__(self) -> Iterable[bytes]: ...

    def close(self) -> None:
        """Let go of the file."""


class FileTranscriber(threading.Thread):
    """Recognises one file, then ends. It reports through on_event(kind, value), on this thread:
      ('progress', (seconds, duration, line))  how much is done, the file's length (None: not
                                 known) and the newest finished line
      ('done', lines)            every line as (time, text), for file_subtitles()
      ('failed', message)        why there are none
    After cancel() it ends without either of the last two."""

    def __init__(self, audio: FileAudio, on_event: Callable[[str, object], None], pack: Pack | None = None,
                 fixes: WordFixes | None = None, profanity: str = 'off', pieces: int = 1,
                 load: Callable[[], tuple] | None = None, chinese_script: str = SIMPLIFIED) -> None:
        """audio: the file's sound (closed at the end). pack: the language pack for the language
        spoken, None for English. fixes, profanity, chinese_script: the user's word list, the profanity
        filter's mode and the characters Chinese is written in, as for live captions. pieces: how
        many pieces to recognise at once (turbo_pieces()), 1 for the file as a whole. load() returns
        (recognizer, punctuation or None); by default models.load_models."""
        super().__init__(name='nowcaption-file', daemon=True)
        self.audio, self.on_event, self.pack = audio, on_event, pack
        self.fixes, self.profanity, self.pieces = fixes or WordFixes(), profanity, pieces
        self.chinese_script = chinese_script
        self.load = load or (lambda: load_models(pack=pack))
        self.cancelled = threading.Event()
        self.models = None  # (recognizer, punctuation or None) while it runs
        self.done = {}  # seconds recognised of each piece, by where it starts
        self.line, self.reported = '', 0.0

    def cancel(self) -> None:
        """Stop at the next block, without waiting."""
        self.cancelled.set()

    def run(self) -> None:
        """The thread: load the model, recognise the file, and report."""
        low_priority()
        try:
            event = ('done', self._recognise())
        except Exception as e:
            LOG.warning('Could not make subtitles from the file: %s', e, exc_info=True)
            event = ('failed', str(e))
        finally:
            self.audio.close()
            self.models = None
        release_free_memory()
        if not self.cancelled.is_set():
            self.on_event(*event)

    def _recognise(self) -> list[tuple[float, str]]:
        """Every line of the file as (time, text), in order; some of them, once cancelled."""
        try:
            recognizer, punctuation = self.load()
        except Exception as e:
            raise RuntimeError(f'Could not load the speech model: {e}.') from e
        self.models = (recognizer, OneAtATime(punctuation) if punctuation else None)
        lines = self._pieces() if self.pieces > 1 else self._caption(0.0, self._reported(self.audio))
        if self.pack is None or not self.pack.cased:  # the word list has the last say: it may want "systemd"
            lines = [(when, ' '.join(self.fixes.spelled(text.split()))) for when, text in sentence_case(lines)]
        self._report(last=True)
        return lines

    def _pieces(self) -> list[tuple[float, str]]:
        """The file's lines, from several pieces at once."""
        lines, waiting = [], deque()
        with ThreadPoolExecutor(self.pieces, 'nowcaption-file', low_priority) as pool:
            for start, piece in pieces_of(self._reported(self.audio)):
                waiting.append(pool.submit(self._caption, start, [piece]))
                if len(waiting) > self.pieces:  # one piece ready ahead, so memory stays bounded
                    lines += self._finished(waiting.popleft())
                if self.cancelled.is_set():
                    break
            while waiting:
                lines += self._finished(waiting.popleft())
        return lines

    def _finished(self, piece: Future) -> list[tuple[float, str]]:
        """A piece's lines, once it is done; progress is reported meanwhile."""
        while not wait([piece], PROGRESS_S).done:
            self._report()
        self._report()
        return piece.result()

    def _reported(self, audio: FileAudio) -> Iterator[bytes]:
        """The file's sound, until cancelled, with progress reported between its blocks."""
        for pcm in audio:
            if self.cancelled.is_set():
                return
            yield pcm
            self._report()

    def _report(self, last: bool = False) -> None:
        """Say how far it is, at most every PROGRESS_S but for the last time."""
        if (last or time.monotonic() - self.reported >= PROGRESS_S) and not self.cancelled.is_set():
            self.reported = time.monotonic()
            self.on_event('progress', (sum(list(self.done.values())), self.audio.duration, self.line))

    def _caption(self, start: float, sound: Iterable[bytes]) -> list[tuple[float, str]]:
        """The lines of the sound that begins start seconds into the file, on a stream of its own."""
        language = self.pack.language if self.pack is not None else 'en'
        self.done[start] = 0.0
        captioner = Captioner(*self.models, fixes=self.fixes,
                              cased=self.pack is not None and self.pack.cased,
                              profanity=profanity_filter(language, self.profanity),
                              tight=tight(language), now=lambda: START + start + self.done[start],
                              script=script_converter(language, self.chinese_script))
        pending, samples, count = b'', 0, 0
        for pcm in sound:
            pending = pending + pcm if pending else pcm
            whole = len(pending) - len(pending) % BLOCK
            for i in range(0, whole, BLOCK):
                if self.cancelled.is_set():
                    return []
                samples += BLOCK // 2
                self.done[start] = samples / RATE
                captioner.feed(pending[i:i + BLOCK])
                if captioner.count != count:  # a finished line: punctuate it as captions on screen would
                    count = captioner.count
                    captioner.caption_text()
                    self.line = captioner.pending_lines()[-1][1]
            pending = pending[whole:]
        if len(pending) >= 2:  # the last few milliseconds
            captioner.feed(pending[:len(pending) - len(pending) % 2])
        captioner.flush()
        return captioner.timed_lines()


def sentence_case(lines: list[tuple[float, str]]) -> list[tuple[float, str]]:
    """The lines with a capital at the start of each sentence. The punctuation model reads a few words
    at a time, and while more are coming it often leaves the word after a full stop in lower case."""
    out, start = [], True
    for when, text in lines:
        words = text.split(' ')
        for i, word in enumerate(words):
            if start and word.islower():
                words[i] = word[0].upper() + word[1:]
            if word:
                bare = word.rstrip('"\'”’)]')
                start = bare.endswith(('.', '?', '!', '…')) and not SHORTENED.fullmatch(bare)
        out.append((when, ' '.join(words)))
    return out


def pieces_of(sound: Iterable[bytes]) -> Iterator[tuple[float, bytes]]:
    """The sound cut at quiet moments, as (where the piece starts in seconds, its sound); see PIECE_S."""
    kept, size, start = [], 0, 0
    enough = (PIECE_S + LOOK_S) * RATE * 2
    for pcm in sound:
        kept.append(pcm)
        size += len(pcm)
        while size >= enough:
            whole = b''.join(kept)
            cut = quietest(whole[PIECE_S * RATE * 2:enough]) + PIECE_S * RATE * 2
            yield start / RATE, whole[:cut]
            start += cut // 2
            kept, size = [whole[cut:]], len(whole) - cut
    if size:
        yield start / RATE, b''.join(kept)


def quietest(pcm: bytes) -> int:
    """Where to cut PCM16 sound: the middle, in bytes, of its quietest QUIET_S."""
    step = int(QUIET_S * RATE / 3)
    sound = np.frombuffer(pcm, np.int16).astype(np.float32)
    energy = np.add.reduceat(sound * sound, np.arange(0, len(sound) - step + 1, step))
    around = energy[:-2] + energy[1:-1] + energy[2:]
    return (int(np.argmin(around)) * step + 3 * step // 2) * 2


def file_subtitles(kind: str, lines: list[tuple[float, str]]) -> str:
    """A FileTranscriber's lines as the text of a SubRip (kind 'srt') or WebVTT ('vtt') file, timed
    from the start of the file they are for; '' if there are none."""
    return subtitle_file(kind, lines, START, 'Made by NowCaption')
