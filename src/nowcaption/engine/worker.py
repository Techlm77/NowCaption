"""RecognitionWorker: the one thread that touches the speech models. Other threads send it
audio and commands; it answers through on_event, on its own thread (the app hands events on to
GTK). Its SoundTagger (sounds.py), while sound labels are on, hears the same audio on a thread of its
own and hands the sounds it hears back to this one, which adds them to the captions. Depends on
captioner.py, memory.py, models.py, profanity.py, sounds.py and words.py (a language pack is only named
in annotations).
"""
from __future__ import annotations

import logging
import threading
from collections import deque
from collections.abc import Callable
from typing import TYPE_CHECKING

from ..words import WordFixes, tight
from .captioner import RATE, Captioner
from .memory import release_free_memory
from .models import load_models
from .profanity import ProfanityFilter, profanity_filter
from .sounds import SoundTagger, label, sound_model_dir
from .transcript import NoTranscript

if TYPE_CHECKING:  # for annotations only
    from pathlib import Path

    import numpy as np

    from .packs import Pack

LOG = logging.getLogger(__name__)


def language_name(pack: Pack | None) -> str:
    """The name of a pack's language, or English for none."""
    return pack.name if pack is not None else 'English'


def duration(pcm: bytes | bytearray | memoryview | np.ndarray) -> float:
    """Seconds of 16 kHz mono audio, given PCM16 bytes or an array of samples."""
    samples = len(pcm) // 2 if isinstance(pcm, (bytes, bytearray, memoryview)) else len(pcm)
    return samples / RATE


class RecognitionWorker(threading.Thread):
    """The only thread that touches the speech models.

    Other threads talk to it with the methods below; it reports back through
      on_event(kind, value), called on this thread (overload comes from the thread feeding audio):
      ('ready', None)            models loaded
      ('caption', (gen, text))   new caption passage; gen is the clear() generation it belongs to
      ('snapshot', (fn, text))   reply to snapshot(fn); with timed, text is [(time, text)]
      ('snapshot-error', (fn, message)) reply to snapshot(..., on_error=fn) when export fails
      ('warning', message)       something degraded but captioning continues
      ('error', (source_gen, stream_gen, message)) recognition stopped; tagged to reject old errors
      ('load-error', message)    the models could not be loaded; a new source or restart() retries
      ('overload', seconds)      audio arrived faster than it could be recognised and was dropped
      ('recognition-ok', gen)    the new stream processed audio successfully
      ('language', pack)         set_language(pack) is done: that pack's model (None: English's)
                                 captions now
      ('language-error', (pack, message)) a pack's model could not be loaded: the language before it
                                 carries on (at start, English)
    Sound labels (set_sounds) come as captions too; if the sound model cannot load, a 'warning'.
    Audio is tagged with a source generation; blocks from an older source are ignored, so a
    capture thread that is still shutting down can never feed the new source's captions.
    Pending audio is bounded at enqueue time; commands are never dropped for lack of space.
    """

    MAX_BACKLOG = 50  # at most 2 s of pending 40 ms capture blocks, excluding one in-flight call

    def __init__(self, on_event: Callable[[str, object], None], load: Callable[[], tuple] | None = None,
                 on_trace: Callable[[str], None] | None = None, pack: Pack | None = None,
                 tagger: Callable[..., SoundTagger] | None = None, keep: bool = True) -> None:
        """load() returns (recognizer, punctuation or None) for the language in self.pack; by default
        models.load_models. on_trace(text), for benchmarks only, receives the complete raw text
        after each caption. pack: the language pack to caption with, None for English. tagger:
        makes the SoundTagger for sound labels (tests pass a fake), given on_sounds and on_failed.
        keep: whether what is said is kept as the session's transcript; if not, it is written nowhere."""
        super().__init__(name='nowcaption-recognition', daemon=True)
        self.on_event = on_event
        self.on_trace = on_trace  # optional complete-text trace, used only by benchmarks
        self.keep = keep
        self.pack = pack  # read by load(): the language whose model loads next
        self.load = load or (lambda: load_models(lambda m: self.on_event('warning', m), self.pack))
        self.inbox = deque()  # ordered commands and at most MAX_BACKLOG audio blocks
        self.lock = threading.Condition()
        self.backlog = 0
        self.discontinuity = self.stopping = False
        self.switching = False  # another language's model is loading: audio meanwhile is let go
        self.source_gen, self.ui_gen = 0, 0
        self.stream_gen = 0
        self._event_source_gen = 0  # the command/audio being processed, not a newer queued source
        self.models = None  # (recognizer, punctuation or None) once loaded
        self.captioner, self.broken = None, False
        self.history = None  # the session's history file, or None while history is off
        self.fixes = WordFixes()  # the user's word list
        self.profanity = 'off'  # the profanity filter's mode (see set_profanity)
        self.confirmed = False
        self.make_tagger = tagger or SoundTagger
        self.tagger = None  # the SoundTagger while sound labels are on (see set_sounds)

    # --- called from any thread -------------------------------------------------------------

    def feed(self, gen: int, pcm: bytes | bytearray | memoryview | np.ndarray) -> None:
        """Queue a block of audio from capture generation gen; older generations are ignored."""
        dropped = 0
        with self.lock:
            if self.stopping or gen != self.source_gen:
                return
            if self.tagger:  # it keeps its own copy of the last few seconds, so it never waits for this one
                self.tagger.feed(pcm)
            if self.switching:
                return
            if self.backlog >= self.MAX_BACKLOG:
                # Recognition is slower than real time. Skip all pending audio at once (commands
                # keep their order) and go on from live audio after this one gap. Dropping one
                # block at a time kept captions 2 s late and restarted the stream at every block.
                dropped = sum(duration(value[1]) for kind, value in self.inbox if kind == 'audio')
                self._discard_audio()
                self.discontinuity = True
            self.backlog += 1
            self.inbox.append(('audio', (gen, pcm)))
            self.lock.notify()
        if dropped:
            self.on_event('overload', dropped)  # visible even if the native worker is stalled

    def _discard_audio(self):
        """Called with lock held; preserve user commands and discard buffered audio."""
        self.inbox = deque(item for item in self.inbox if item[0] != 'audio')
        self.backlog = 0
        self.discontinuity = False

    def _put(self, kind, value=None):
        with self.lock:
            if not self.stopping:
                self.inbox.append((kind, value))
                self.lock.notify()

    def set_source(self, gen: int) -> None:
        """A new capture with this generation is starting; finish the old words first."""
        with self.lock:
            if self.stopping:
                return
            self.source_gen = gen
            self._discard_audio()
            if self.tagger:  # a new sound source: what was heard before no longer counts
                self.tagger.reset()
            self.inbox.append(('source', gen))
            self.lock.notify()

    def clear(self, ui_gen: int) -> None:
        """Clear the captions and the session's lines (queued audio too); captions sent after this
        carry ui_gen."""
        with self.lock:
            if self.stopping:
                return
            self._discard_audio()
            if self.tagger:
                self.tagger.reset()
            self.inbox.append(('clear', ui_gen))
            self.lock.notify()

    def snapshot(self, fn: Callable[..., None], on_error: Callable[[str], None] | None = None,
                 timed: bool = False) -> None:
        """Ask for the session's transcript. The answer is the 'snapshot' event, or 'snapshot-error'
        if it could not be prepared. With timed, the answer is its lines as (when each started, its
        text), for subtitles (Captioner.timed_lines). Raises RuntimeError if the worker is not running."""
        with self.lock:
            if self.stopping or not self.is_alive():
                raise RuntimeError('The recognition worker is not running')
            self.inbox.append(('snapshot', (fn, on_error, timed)))
            self.lock.notify()

    def set_history(self, path: str | Path | None) -> None:
        """Keep finished lines in this file as well (the session's history), or stop if None."""
        self._put('history', path)

    def set_words(self, fixes: WordFixes) -> None:
        """Use this word list (a WordFixes) from now on."""
        self._put('words', fixes)

    def set_profanity(self, mode: str) -> None:
        """Filter profanity this way from now on: 'off', 'mask', 'hide' or 'remove' (profanity.py),
        with the list for the language captioned, whichever that is."""
        self._put('profanity', mode)

    def set_sounds(self, on: bool) -> bool:
        """Label sounds in the captions from now on ("[Laughter]", see sounds.py), or stop. The
        sound model loads on a thread of its own, and goes when they stop. Returns whether sound
        labels are on: never without the sound model's files."""
        start, stop = None, None
        with self.lock:
            if on and not self.stopping and self.tagger is None and sound_model_dir() is not None:
                self.tagger = start = self.make_tagger(self._sounds_heard, on_failed=self._sounds_failed)
            elif not on and self.tagger is not None:
                stop, self.tagger = self.tagger, None
            running = self.tagger is not None
        if stop:
            stop.stop()
        if start:
            start.start()
        return running

    def _sounds_heard(self, keys: list[str]) -> None:
        """The SoundTagger's thread: these sounds start now. They join the captions in order, after
        the audio queued so far."""
        self._put('sound', keys)

    def _sounds_failed(self, message: str) -> None:
        """The SoundTagger's thread: the sound model could not load, so there are no sound labels."""
        with self.lock:
            self.tagger = None
        self.on_event('warning', message)

    def set_language(self, pack: Pack | None) -> None:
        """Caption with this language pack from now on (None: English). The words being spoken are
        finished in the old language first, and its lines are final as they were shown; then its
        model goes and the new one loads, on this thread, so only one is ever in memory, and the
        transcript carries on. Audio during the second or so that takes is let go: queued, it
        would only come out late. If the new model cannot load, the old one loads again."""
        with self.lock:
            if self.stopping:
                return
            self.switching = True  # audio already queued is still captioned in the old language
            self.inbox.append(('language', pack))
            self.lock.notify()

    def restart(self, recover_only: bool = False, source_gen: int | None = None) -> None:
        """Manual restart, or a guarded automatic retry for a failed source generation."""
        self._put('recover' if recover_only else 'restart', source_gen)

    def stop(self) -> None:
        """End the thread without waiting: queued audio and commands are dropped, and the words
        still being spoken are kept in the session's history before it exits."""
        with self.lock:
            self.stopping = True
            self.inbox.clear()
            self.backlog = 0
            self.lock.notify()
            tagger, self.tagger = self.tagger, None
        if tagger:
            tagger.stop()

    # --- the worker thread ------------------------------------------------------------------

    def run(self) -> None:
        """The thread: load the models, then handle commands and audio in order until stop()."""
        loaded = self._load()
        while True:
            item = self._next()
            if item is None:
                break
            kind, value, discontinuity = item
            if kind == 'audio':
                if loaded:
                    self._recognise(*value, discontinuity)
            elif kind == 'clear':
                self._safely(self._command, kind, value)  # generations apply even when loading failed
            elif kind == 'language':
                loaded = self._switch_language(value, loaded)
                with self.lock:
                    if not any(k == 'language' for k, _ in self.inbox):  # unless a newer choice is to come
                        self.switching = False
            elif kind in ('snapshot', 'history', 'words', 'profanity'):
                self._safely(self._command, kind, value)
            elif loaded:
                if kind != 'source' or value == self.source_gen:
                    self._safely(self._command, kind, value)
            elif kind in ('restart', 'source'):  # loading failed earlier: try again
                loaded = self._load()
            if self.captioner:
                self._safely(self.captioner.keep_waiting)  # a line that has just finished is in the history at once
        if loaded and self.captioner:  # finish() needs no native stream, so a failed one does not matter
            self._safely(self.captioner.finish)  # the last words reach the session's history
        self.captioner = self.models = None  # whoever still holds this thread holds no model
        release_free_memory()

    def _next(self):
        """Wait for the next command or audio block: (kind, value, discontinuity), or None once
        stopping. discontinuity: audio was dropped just before this block."""
        with self.lock:
            while not self.inbox and not self.stopping:
                self.lock.wait()
            if self.stopping:
                return None
            kind, value = self.inbox.popleft()
            self._event_source_gen = (value[0] if kind == 'audio' else
                                      value if kind == 'source' else self.source_gen)
            discontinuity = False
            if kind == 'audio':
                self.backlog -= 1
                discontinuity, self.discontinuity = self.discontinuity, False
        return kind, value, discontinuity

    def _recognise(self, gen, pcm, discontinuity):
        """Recognise a block of the current source's audio; after dropped audio, on a new stream."""
        if gen != self.source_gen or self.broken:
            return
        if discontinuity:
            self._safely(self._new_captioner)
        if self.broken:
            return
        if self._safely(self.captioner.feed, pcm) and self.captioner.decoded and not self.confirmed:
            self.confirmed = True
            self.on_event('recognition-ok', gen)

    def _load(self):
        try:
            rec, punct = self.load()
            self.models = (rec, punct)
            self._new_captioner()
        except Exception as e:
            if self.pack is not None:  # a language pack that will not load: English instead
                failed, self.pack = self.pack, None
                LOG.exception('Could not load the %s speech model', failed.name)
                self.on_event('language-error', (failed, f'Could not load the {failed.name} speech model: {e}.'))
                return self._load()
            LOG.exception('Could not load the speech model')
            self.on_event('load-error', f'Could not load the speech model: {e}.')
            return False
        self.on_event('ready', None)
        return True

    def _switch_language(self, pack, loaded):
        """Caption with pack's model in place of the current one; returns whether a model is loaded."""
        if loaded and pack == self.pack:
            self.on_event('language', pack)
            return True
        before, self.pack = self.pack, pack
        if not loaded:  # nothing loaded (an earlier load failed): an ordinary load, with its events
            loaded = self._load()
            if loaded and self.pack == pack:
                self.on_event('language', pack)
            return loaded
        old = self.captioner
        if old and not self.broken:
            self._safely(old.flush)  # the last words heard, in the old language
        if old:
            self._safely(old.finish)  # its lines are final, as they were shown
            old.release()
        self.models = None  # the old model goes before the new one loads
        release_free_memory()
        try:
            self.models = self.load()
        except Exception as e:
            LOG.exception('Could not load the %s speech model', language_name(pack))
            self.pack = before
            self.on_event('language-error', (pack, f'Could not load the {language_name(pack)} speech model: {e}.'))
            try:
                self.models = self.load()
            except Exception as e2:  # nor the one before: a restart or a new source tries again
                LOG.exception('Could not load the speech model again')
                self.on_event('load-error', f'Could not load the speech model: {e2}.')
                return False
            self._safely(self._new_captioner, False)
            return True
        self._safely(self._new_captioner, False, True)
        release_free_memory()
        self.on_event('language', pack)
        return True

    def _new_captioner(self, same_models=True, afresh=False):
        self.stream_gen += 1
        rec, punct = self.models
        old = self.captioner
        store = old.store if old else None if self.keep else NoTranscript()
        new = Captioner(rec, punct, on_update=self._caption,
                        on_warning=lambda m: self.on_event('warning', m),
                        store=store, keep_raw=self.on_trace is not None,
                        fixes=self.fixes, cased=self.pack is not None and self.pack.cased,
                        profanity=self.profanity_filter(),
                        tight=self.pack is not None and tight(self.pack.language))
        if old:  # keep the session transcript when recovering from an error or changing language
            new.continue_from(old, same_models)
            if afresh:
                new.start_afresh()
        else:
            new.store.set_history(self.history)
        self.captioner = new
        self.broken = False
        self.confirmed = False
        if old:
            self._caption(new.caption_text())

    def _command(self, kind, value):
        # Not _handle: Python 3.13's Thread keeps its own _handle, set in Thread.__init__ over a method of that name
        if kind == 'words':
            self.fixes = value
            if self.captioner:
                self.captioner.set_fixes(value)
        elif kind == 'profanity':
            self.profanity = value
            if self.captioner:
                self.captioner.set_profanity(self.profanity_filter())
        elif kind == 'history':
            self.history = value
            if self.captioner:
                self.captioner.store.set_history(value)
        elif kind == 'source':
            if self.broken:
                self._safely(self._new_captioner)
            else:
                self._safely(self.captioner.flush)
                if not self.broken:
                    self._safely(self._new_captioner)  # a new sound source is an acoustic boundary
        elif kind == 'clear':
            self.ui_gen = value
            if self.captioner:
                self.stream_gen += 1
                self._safely(self.captioner.clear)
        elif kind == 'snapshot':
            callback, on_error, timed = value
            try:
                if timed:
                    text = self.captioner.timed_lines() if self.captioner else []
                else:
                    text = self.captioner.transcript() if self.captioner else ''
            except Exception as e:
                LOG.exception('Could not prepare the transcript')
                self.on_event('snapshot-error', (on_error, str(e)))
            else:
                self.on_event('snapshot', (callback, text))
        elif kind == 'sound':
            if self.captioner and not self.broken and self.tagger:  # not if they were turned off meanwhile
                language = self.pack.language if self.pack is not None else 'en'
                for key in value:
                    self.captioner.add_sound(label(key, language))
        elif kind == 'restart':
            self._safely(self._new_captioner)
        elif kind == 'recover' and self.broken and (value is None or value == self.source_gen):
            # An automatic timer may already have queued its command when a user
            # recovers manually. Never replace a healthy or newer stream for it.
            self._safely(self._new_captioner)

    def profanity_filter(self) -> ProfanityFilter:
        """The profanity filter for the language captioned now, in the mode chosen."""
        return profanity_filter(self.pack.language if self.pack is not None else 'en', self.profanity)

    def _safely(self, fn, *args):
        try:
            fn(*args)
        except Exception as e:
            LOG.exception('Speech recognition failed')
            self.broken = True
            self.on_event('error', (self._event_source_gen, self.stream_gen,
                                    f'Speech recognition stopped: {e}'))
            return False
        return True

    def _caption(self, text):
        self.on_event('caption', (self.ui_gen, text))
        if self.on_trace:
            self.on_trace(self.captioner.raw_text())
