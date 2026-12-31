"""Captioning one app's sound: which app a playback stream belongs to, the apps with sound now,
and following the chosen app (Follower). Each of its streams is recorded on its own
(pulse.Recording) and the streams are added together (Mixer). A stream that starts later, such
as a new call or a new video, is recorded as it starts. While the app is silent or gone, nothing
is heard: the captions never fall back to other sound.

Depends on pulse.py only. Follower is given its connection, so the tests use a fake one.
"""
from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable, Iterable
from typing import NamedTuple

import numpy as np

from .pulse import RATE, Connection, PlaybackStream, PulseError

LOG = logging.getLogger(__name__)

TICK = 0.1  # seconds between looks at the stop request and the streams while nothing arrives
# Digital silence sent when the app stops playing, so the captioner finishes the words being
# spoken (it flushes them after captioner.SILENCE_FLUSH_S of digital silence), as it does when
# the desktop goes quiet.
SILENCE = bytes(int(1.2 * RATE) * 2)


class App(NamedTuple):
    """An app with sound on the sound server."""
    key: str  # what NowCaption follows it by (app_key)
    title: str  # its name for people
    icons: tuple[str, ...]  # icon names to try, best first
    playing: bool  # at least one of its streams is not paused


def app_key(stream: PlaybackStream) -> str:
    """The app a stream belongs to: its program's name, which all its streams share (Discord's
    calls are named 'WEBRTC VoiceEngine', its other sounds 'Discord'); else its application
    name; '' when it has neither."""
    return (stream.binary or stream.name).strip()


def same_app(key: str, stream: PlaybackStream) -> bool:
    """Whether stream belongs to the app followed by key (capitals do not matter)."""
    return bool(key) and app_key(stream).casefold() == key.casefold()


def plain(name: str) -> str:
    """A name with only its letters and digits, in lower case, for comparing names."""
    return re.sub(r'\W|_', '', name.casefold())


def app_title(key: str, names: Iterable[str] = ()) -> str:
    """The app's name for people: the shortest of its streams' application names that says its
    program's name ('Firefox' for firefox, 'Google Chrome' for chrome), else the program's name
    with a capital ('Discord' for Discord's calls, named 'WEBRTC VoiceEngine')."""
    short = plain(key)
    for name in sorted({n.strip() for n in names if n.strip()}, key=len):
        if short and plain(name) and (short in plain(name) or plain(name) in short):
            return name
    return key[:1].upper() + key[1:]


def apps(streams: Iterable[PlaybackStream]) -> list[App]:
    """The apps the streams belong to, each once, by name."""
    found: dict[str, list[PlaybackStream]] = {}
    for stream in streams:
        key = app_key(stream)
        if key:
            found.setdefault(key.casefold(), []).append(stream)
    listed = []
    for mine in found.values():
        key = app_key(mine[0])
        icons = tuple(dict.fromkeys([s.icon for s in mine if s.icon] + [key.lower()]))
        listed.append(App(key, app_title(key, (s.name for s in mine)), icons, any(not s.corked for s in mine)))
    return sorted(listed, key=lambda a: a.title.casefold())


def playing_apps(timeout: float = 0.5) -> list[App]:
    """The apps with sound on the sound server now, playing or paused; PulseError if it cannot say."""
    connection = Connection()
    try:
        connection.connect(timeout)
        return apps(connection.list_streams(timeout))
    finally:
        connection.close()


class Mixer:
    """Adds the app's streams together. Each sends 16 kHz PCM16 at the sound server's pace, but
    not at the same moments, so the sum waits for the slowest stream still sending, for up to
    LAG: one that stops (paused or gone) never holds the others up for longer. One stream on
    its own passes straight through."""

    LAG = 0.2  # seconds

    def __init__(self) -> None:
        self.pending: dict[int, list] = {}  # stream -> [audio not yet sent, when it last sent, gone]

    def add(self, stream: int, pcm: bytes, now: float) -> None:
        """Audio that came from stream."""
        entry = self.pending.setdefault(stream, [bytearray(), float('-inf'), False])
        if pcm:
            entry[0] += pcm
            entry[1] = now

    def drop(self, stream: int) -> None:
        """stream has gone: what it sent still goes out, and the others no longer wait for it."""
        if stream in self.pending:
            self.pending[stream][2] = True

    def take(self, now: float) -> bytes:
        """The sum, as far as every stream still sending has sent."""
        if len(self.pending) == 1:
            data, _, gone = next(iter(self.pending.values()))
            out = bytes(data[:len(data) // 2 * 2])
            del data[:len(out)]
            if gone:
                self.pending.clear()
            return out
        n = self.ready(now)
        if n <= 0:
            return b''
        total = np.zeros(n // 2, np.int32)
        for data, _, _ in self.pending.values():
            chunk = np.frombuffer(bytes(data[:n]), np.int16)
            total[:len(chunk)] += chunk
            del data[:n]
        self.pending = {k: e for k, e in self.pending.items() if e[0] or not e[2]}
        return np.clip(total, -32768, 32767).astype(np.int16).tobytes()

    def ready(self, now: float) -> int:
        """How many bytes of each stream can be added up now: as many as the slowest stream still
        sending has, unless another is more than LAG ahead of it."""
        if not self.pending:
            return 0
        sending = [len(e[0]) for e in self.pending.values() if not e[2] and now - e[1] < self.LAG]
        longest = max(len(e[0]) for e in self.pending.values())
        n = max(min(sending, default=longest), longest - int(self.LAG * RATE) * 2)
        return n // 2 * 2


class Follower:
    """Follows one app on a sound server connection, from the thread that owns the connection:
    records each of its streams as it comes and stops recording each as it goes.
    on_audio(pcm) gets the app's sound (16 kHz mono PCM16); on_playing(playing, title) is told
    when it starts and stops playing, and once at the start."""

    def __init__(self, connection, key: str, on_audio: Callable[[bytes], None],
                 on_playing: Callable[[bool, str], None], clock: Callable[[], float] = time.monotonic) -> None:
        """connection: a pulse.Connection (the tests give a fake), already connected; key: the app
        (app_key)."""
        self.connection, self.key = connection, key
        self.on_audio, self.on_playing, self.clock = on_audio, on_playing, clock
        self.recordings = {}  # stream index -> (PlaybackStream, Recording)
        self.refused = set()  # (index, output) of streams that could not be recorded there
        self.mine: list[PlaybackStream] | None = None  # the app's streams, once listed
        self.named = ''  # the app's name from its streams, kept for while it has none
        self.mixer = Mixer()
        self.playing = None

    def run(self, stop) -> None:
        """Follow the app until stop (a threading.Event) is set. PulseError when the sound
        server goes away."""
        follow_apps(self.connection, [self], stop)

    def step(self) -> None:
        """Handle what the sound server sent: a new list of streams, and audio."""
        self.hear(new_streams(self.connection))

    def hear(self, streams: list[PlaybackStream] | None) -> None:
        """Handle a new list of the server's streams (None: no new one), then the audio that came."""
        connection = self.connection
        if streams is not None:
            self.follow(streams)
        now = self.clock()
        for index, (stream, recording) in list(self.recordings.items()):
            self.mixer.add(index, recording.read(), now)
            if recording.ended():  # its stream went or moved; the next list says which
                self.refused.add((index, stream.sink))
                self.forget(index)
                connection.changed = True
        pcm = self.mixer.take(now)
        if pcm:
            self.on_audio(pcm)
        self.tell()

    def follow(self, streams: list[PlaybackStream]) -> None:
        """A new list of the server's streams: record the app's new ones, let go of those gone."""
        self.mine = [s for s in streams if same_app(self.key, s)]
        if self.mine:
            self.named = app_title(self.key, (s.name for s in self.mine))
        here = {(s.index, s.sink) for s in self.mine}
        self.refused &= here  # a stream that moves to another output may be recorded there
        for index, (stream, _) in list(self.recordings.items()):
            if (index, stream.sink) not in here:
                self.forget(index)
        for stream in self.mine:
            if stream.index in self.recordings:  # the same recording, its stream as it is now (paused?)
                self.recordings[stream.index] = (stream, self.recordings[stream.index][1])
                continue
            if (stream.index, stream.sink) in self.refused:
                continue
            try:
                self.recordings[stream.index] = (stream, self.connection.record(stream))
            except PulseError as e:
                LOG.warning('Could not record %s stream %d: %s', self.key, stream.index, e)
                self.refused.add((stream.index, stream.sink))

    def forget(self, index: int) -> None:
        """Stop recording a stream, keeping what it sent."""
        _, recording = self.recordings.pop(index)
        self.mixer.add(index, recording.read(), self.clock())
        self.mixer.drop(index)
        recording.close()

    def tell(self) -> None:
        """Say when the app starts or stops playing; when it stops, send digital silence so the
        last words become a line."""
        playing = any(not stream.corked for stream, _ in self.recordings.values())
        if playing == self.playing or self.mine is None:  # not before the first list
            return
        if self.playing:
            self.on_audio(SILENCE)
        self.playing = playing
        self.on_playing(playing, self.title())

    def title(self) -> str:
        """The app's name for people, as its streams last gave it."""
        return self.named or app_title(self.key)


def new_streams(connection) -> list[PlaybackStream] | None:
    """The sound server's playback streams, when a new list has come; None otherwise. PulseError once
    the connection has ended."""
    connection.ready()
    if connection.changed:
        connection.refresh()  # nothing while the last answer is still on its way
    return connection.streams()


def follow_apps(connection, followers: list[Follower], stop) -> None:
    """Follow one app, or two at once, on one connection, until stop (a threading.Event) is set. Each
    records its own app's streams only, so no sound reaches both. PulseError when the sound server
    goes away."""
    connection.watch()
    connection.refresh()
    try:
        while not stop.is_set():
            connection.run(TICK)
            streams = new_streams(connection)
            for follower in followers:
                follower.hear(streams)
    finally:
        for follower in followers:
            for index in list(follower.recordings):
                follower.forget(index)
