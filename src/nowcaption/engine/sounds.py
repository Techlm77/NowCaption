"""Sound labels: the sounds that are not speech, in square brackets in the captions ("[Laughter]",
"[Doorbell]"), as subtitles that describe sounds show them.

A small sound model (CED-Tiny, see MODEL-LICENSES.md) hears the same audio as the speech model:
SoundTagger, a thread of its own at a lower priority, gives it the last WINDOW_S of sound about once
every EVERY_S, and SoundLabels decides from its probabilities which sounds to show. Only the sounds
in sounds.json are ever shown (never speech, or a vague class such as "Animal"), each once when it
starts: a sound shows when the model is sure enough of it (TUNING's `on`), and not again until it
has been gone for a while (`hold`), so music under speech shows once, not on every line.

The sounds' names, in each caption language that has them, are in sounds.json (NowCaption's own,
MIT); NowCaption's own tuning is here. The model's class_labels_indices.csv holds only placeholder
names (sherpa-onnx wants a label file; only the classes' numbers are read). The model is optional:
without its files (sound_model_dir) there are no sound labels, and nothing else changes.

sherpa-onnx is imported only when the model loads. Depends on models.py only.
"""
from __future__ import annotations

import functools
import json
import logging
import os
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .models import built_in_dirs, complete

LOG = logging.getLogger(__name__)

RATE = 16000
SOUND_DIR = 'nowcaption-sound-ced-tiny-v2'
SOUND_FILES = ('model.int8.onnx', 'class_labels_indices.csv')
CLASSES = 527  # the AudioSet classes the model gives a probability for
WINDOW_S = 3.0  # the sound the model hears each time: the last 3 s
EVERY_S = 1.0   # how often it hears it
# Quieter than this (RMS, of full scale; about -60 dBFS) the model is not asked: nothing playing
# (the desktop's monitor gives exact zeros) or a silent stretch has no sound worth a label.
QUIET = 0.001
NICE = 10  # the thread's niceness: below the speech model, which must never wait for it
MAX_AT_ONCE = 2  # sounds shown together at most; more at once would crowd the captions out
# full-width in Chinese and Japanese, as their own marks are; [ ] elsewhere
BRACKETS = {'zh': ('［', '］'), 'ja': ('［', '］')}


@dataclass(frozen=True)
class Tuning:
    """When a sound shows. on: the probability (of the most likely of its classes) it must reach;
    need: in this many windows in a row (about one a second); then it is shown once, and counts
    as going on while its probability stays at off or above, or drops below it for less than
    hold seconds. After that it can show again, but not within again seconds of when it was
    last heard. covers: sounds that do not show while this one goes on (a smoke alarm is an
    alarm too; singing is music)."""
    on: float = 0.5
    off: float = 0.25
    need: int = 1
    hold: float = 3.0
    again: float = 6.0
    covers: tuple[str, ...] = ()


# NowCaption's own choices, from the sound clips, mixtures and eight sets of speech alone in
# benchmark/sound-labels.py: what showed no label in clean speech and the most of the sounds.
TUNING = {
    # Music shows after 3 s of it (a jingle or a sound effect is not music), once, and again only
    # after 20 s without it: music under speech shows once, not on every line.
    'music': Tuning(on=0.5, off=0.2, need=3, hold=20.0, again=20.0),
    'singing': Tuning(on=0.6, off=0.3, need=2, hold=10.0, again=10.0, covers=('music',)),
    'laughter': Tuning(on=0.45, off=0.2),
    'applause': Tuning(on=0.45, off=0.2, hold=4.0),
    'crying': Tuning(on=0.6, need=2),  # a whining voice is not crying: its class Whimper is left out
    'baby_crying': Tuning(covers=('crying',)),
    'sneezing': Tuning(on=0.6),
    'footsteps': Tuning(on=0.6, need=2, hold=5.0),
    'doorbell': Tuning(on=0.3, off=0.15),  # a chime is often half "bell": doorbells reach 0.3 to 0.9
    'phone': Tuning(on=0.45, hold=6.0),
    'alarm': Tuning(on=0.35, off=0.2, hold=6.0),
    'smoke_alarm': Tuning(hold=6.0, covers=('alarm',)),
    'siren': Tuning(hold=6.0, again=10.0, covers=('alarm',)),
    'horn': Tuning(on=0.6),
    'cat': Tuning(on=0.6),
    'dog': Tuning(on=0.6),  # a word like "bow-wow" in speech reached 0.56
    'birds': Tuning(need=2, hold=10.0, again=20.0),
    'gunshots': Tuning(hold=6.0, again=10.0),
    'explosion': Tuning(on=0.6),
    'thunder': Tuning(hold=8.0, again=10.0),
    'glass': Tuning(on=0.6),
}


@dataclass(frozen=True)
class Sound:
    """A sound that can be labelled: its key, the model's classes it stands for, its name in each
    language that has one (English always), and when it shows."""
    key: str
    classes: tuple[int, ...]
    names: dict[str, str]
    tuning: Tuning


@functools.cache
def sounds() -> tuple[Sound, ...]:
    """The sounds labelled, from sounds.json, in its order."""
    data = json.loads((Path(__file__).with_name('sounds.json')).read_text(encoding='utf-8'))
    return tuple(Sound(s['key'], tuple(c['index'] for c in s['classes']), dict(s['names']),
                       TUNING.get(s['key'], Tuning())) for s in data['sounds'])


@functools.cache
def by_key() -> dict[str, Sound]:
    """The sounds labelled, by key."""
    return {s.key: s for s in sounds()}


def label(key: str, language: str = 'en') -> str:
    """The sound's label as captions show it, in the language ('[Laughter]', '［笑声］'); English
    if the language has no name for it. KeyError for a sound not in sounds.json."""
    names = by_key()[key].names
    left, right = BRACKETS.get(language, ('[', ']'))
    return f'{left}{names.get(language) or names["en"]}{right}'


def sound_model_dir() -> Path | None:
    """Where the sound model is: in $NOWCAPTION_MODELS, ./models in a checkout, or the Flatpak's
    or the system's install; None if it is in none of them (then there are no sound labels)."""
    places = [Path(os.environ['NOWCAPTION_MODELS'])] if os.environ.get('NOWCAPTION_MODELS') else []
    for folder in places + list(built_in_dirs()):
        if complete(folder / SOUND_DIR, SOUND_FILES):
            return folder / SOUND_DIR
    return None


class SoundModel:
    """The sound model (sherpa-onnx's AudioTagging with CED-Tiny) on one thread."""

    def __init__(self, folder: Path | None = None) -> None:
        """folder: the model's files (by default sound_model_dir). FileNotFoundError if missing."""
        folder = Path(folder) if folder else sound_model_dir()
        if folder is None or not complete(folder, SOUND_FILES):
            raise FileNotFoundError(f'the sound model ({SOUND_DIR}) is missing or incomplete')
        import sherpa_onnx as so  # here, so that the engine imports without it
        self.tagger = so.AudioTagging(so.AudioTaggingConfig(
            model=so.AudioTaggingModelConfig(ced=str(folder / 'model.int8.onnx'), num_threads=1),
            labels=str(folder / 'class_labels_indices.csv'), top_k=CLASSES))

    def probabilities(self, samples: np.ndarray) -> np.ndarray:
        """Each class's probability in this sound (float32 samples at 16 kHz). Only the events'
        numbers and probabilities are read: a name read from sherpa-onnx is a new string each time."""
        stream = self.tagger.create_stream()
        stream.accept_waveform(RATE, samples)
        out = np.zeros(CLASSES, np.float32)
        for event in self.tagger.compute(stream, CLASSES):
            out[event.index] = event.prob
        return out


class SoundLabels:
    """Which sounds to show, from the model's probabilities each time it hears the sound. Not
    thread-safe: SoundTagger's thread owns it."""

    def __init__(self, labelled: Sequence[Sound] | None = None) -> None:
        """labelled: the sounds that can show (by default all of sounds.json's)."""
        self.sounds = tuple(labelled if labelled is not None else sounds())
        self.covered = {k.key: tuple(s.key for s in self.sounds if k.key in s.tuning.covers) for k in self.sounds}
        self.reset()

    def reset(self) -> None:
        """Forget what was heard: a new sound source, or the captions cleared."""
        self.hits = {s.key: 0 for s in self.sounds}
        self.on = {s.key: False for s in self.sounds}  # going on (shown, or covered while it went on)
        self.heard = {s.key: -1e9 for s in self.sounds}  # when it was last at its `off` or above

    def update(self, probs: Sequence[float] | np.ndarray, now: float) -> list[str]:
        """The model's probabilities (one per class) for the sound heard up to now (seconds, any
        steady clock). Returns the keys of the sounds that start now, most likely first."""
        starting = []
        for s in self.sounds:
            t, p = s.tuning, max(float(probs[c]) for c in s.classes)
            self.hits[s.key] = self.hits[s.key] + 1 if p >= t.on else 0
            if self.on[s.key]:
                if p >= t.off:
                    self.heard[s.key] = now
                elif now - self.heard[s.key] >= t.hold:
                    self.on[s.key] = False
            elif self.hits[s.key] >= t.need and now - self.heard[s.key] >= t.again:
                self.on[s.key], self.heard[s.key] = True, now
                starting.append((p, s.key))
        shown = []
        for _, key in sorted(starting, reverse=True):
            if any(self.on[k] for k in self.covered[key]):
                continue  # it goes on unshown: no label when the sound that covers it ends
            shown.append(key)
        return shown[:MAX_AT_ONCE]


class SoundTagger(threading.Thread):
    """The thread that listens for sounds: feed() it the same 16 kHz audio the speech model gets,
    and every EVERY_S of it, the model hears the last WINDOW_S; on_sounds(keys) gets the sounds
    that start (see SoundLabels), on this thread. It runs one model thread at a lower priority
    (NICE), and when it falls behind it hears the newest sound only. The model loads on this thread;
    if it cannot, on_failed(message) says why, and the thread ends."""

    def __init__(self, on_sounds: Callable[[list[str]], None], load: Callable[[], object] | None = None,
                 on_failed: Callable[[str], None] | None = None, labels: SoundLabels | None = None) -> None:
        """load() returns the model, an object with probabilities(samples) (by default SoundModel)."""
        super().__init__(name='nowcaption-sounds', daemon=True)
        self.on_sounds, self.on_failed = on_sounds, on_failed
        self.load = load or SoundModel
        self.labels = labels or SoundLabels()
        self.size = int(WINDOW_S * RATE)
        self.ring = np.zeros(self.size, np.int16)  # the last WINDOW_S of sound, written round and round
        self.at = 0      # where the next sample goes in the ring
        self.filled = 0  # how much of the ring holds sound
        self.fresh = 0   # samples since the model last heard it
        self.clock = 0.0  # seconds of sound fed since the start or the last reset
        self.generation = 0  # reset() makes sounds heard before it stale
        self.lock = threading.Condition()
        self.stopping = False

    # --- called from any thread -------------------------------------------------------------

    def feed(self, pcm: bytes | bytearray | memoryview | np.ndarray) -> None:
        """More audio: 16 kHz mono PCM16, as bytes or an int16 array."""
        x = np.frombuffer(pcm, dtype=np.int16) if isinstance(pcm, (bytes, bytearray, memoryview)) else pcm
        n = len(x)
        if not n:
            return
        with self.lock:
            if n >= self.size:
                x, n = x[-self.size:], self.size
            first = min(n, self.size - self.at)
            self.ring[self.at:self.at + first] = x[:first]
            self.ring[:n - first] = x[first:]
            self.at = (self.at + n) % self.size
            self.filled = min(self.size, self.filled + n)
            self.fresh += n
            self.clock += n / RATE
            if self.fresh >= EVERY_S * RATE:
                self.lock.notify()

    def reset(self) -> None:
        """A new sound source, or the captions cleared: what was heard before no longer counts."""
        with self.lock:
            self.filled = self.fresh = self.at = 0
            self.clock = 0.0
            self.generation += 1
            self.lock.notify()

    def stop(self) -> None:
        """End the thread, without waiting for it; the model goes with it."""
        with self.lock:
            self.stopping = True
            self.lock.notify()

    def window(self) -> np.ndarray:
        """The sound in the ring, oldest first (a copy). Call with the lock held."""
        ordered = np.concatenate([self.ring[self.at:], self.ring[:self.at]])
        return ordered[self.size - self.filled:]

    # --- the thread ---------------------------------------------------------------------------

    def run(self) -> None:
        """Load the model, then hear the sound each time EVERY_S more of it has come."""
        lower_priority()
        try:
            model = self.load()
        except Exception as e:
            LOG.exception('Could not load the sound model')
            if self.on_failed:
                self.on_failed(f'Sound labels are off: {e}')
            return
        reset_at = -1
        while True:
            with self.lock:
                while not self.stopping and self.fresh < EVERY_S * RATE:
                    self.lock.wait()
                if self.stopping:
                    return
                window = self.window()
                self.fresh, now, generation = 0, self.clock, self.generation
            if generation != reset_at:
                self.labels.reset()
                reset_at = generation
            samples = window.astype(np.float32) / 32768
            if len(samples) < RATE // 2 or float(np.sqrt(np.mean(samples * samples))) < QUIET:
                self.labels.update(np.zeros(CLASSES, np.float32), now)  # quiet: sounds going on end in time
                continue
            try:
                probs = model.probabilities(samples)
            except Exception:
                LOG.exception('The sound model failed')
                continue
            found = self.labels.update(probs, now)
            with self.lock:
                stale = generation != self.generation or self.stopping
            if found and not stale:
                self.on_sounds(found)


def lower_priority() -> None:
    """Give the calling thread a niceness of NICE, unless it is nicer already (Linux: each thread
    has its own), so that the speech model never waits for the sound model."""
    try:
        tid = threading.get_native_id()
        if os.getpriority(os.PRIO_PROCESS, tid) < NICE:
            os.setpriority(os.PRIO_PROCESS, tid, NICE)
    except (AttributeError, OSError):  # not Linux, or not allowed: the default priority then
        pass
