"""Two apps captioned at once, each on a lane of its own, so their words never share a line: what the
worker's two Captioners (one per app) write to instead of straight to the transcript. Each finished
line gets its app's name in front ("Discord: Hang on."), and the lines of both go into the one
transcript, its history file included, in the order they were spoken.

No threads: RecognitionWorker (worker.py) owns it, and makes one only while two apps are captioned.
Depends on words.py, captioner.py and transcript.py only.
"""
from __future__ import annotations

import time
from collections.abc import Sequence
from pathlib import Path

from ..words import right_to_left
from .captioner import Captioner
from .transcript import TranscriptStore, stamp

RLM = '\u200f'  # in front of a right-to-left line, or the app's Latin name would turn it left to right


def lane_names(apps: Sequence[str], titles: Sequence[str]) -> tuple[str, ...]:
    """What the lanes are called: the apps' names for people, with the programs' names as well where
    those are the same (firefox and firefox-bin are both Firefox)."""
    if len({title.casefold() for title in titles}) == len(titles):
        return tuple(titles)
    return tuple(f'{title} ({app})' for app, title in zip(apps, titles))


def tagged(name: str, text: str) -> str:
    """A line of the app called name, as the transcript has it."""
    return f'{RLM if right_to_left(text) else ""}{name}: {text}'


class LaneStore:
    """What one lane's Captioner keeps its finished lines in, in a TranscriptStore's place."""

    def __init__(self, lanes: Lanes, lane: int) -> None:
        self.lanes, self.lane = lanes, lane

    def append(self, ts: float, text: str) -> None:
        """A finished line of this lane that started at ts: it waits for its turn (Lanes.write)."""
        if text:
            self.lanes.held.append((ts, self.lane, text))

    def clear(self) -> None:
        """Forget every line, of both lanes (Clear)."""
        self.lanes.held = []
        self.lanes.store.clear()

    def set_history(self, path: str | Path | None) -> None:
        """Keep the transcript's lines in this file too, or stop."""
        self.lanes.store.set_history(path)


class Lanes:
    """Both lanes' lines on their way into the transcript. A Captioner lets go of a line only once
    two more have followed it, so a line of one app can come while an older one of the other is still
    with its Captioner. Such a line waits here (held) for the older one, which is asked for, or, while
    it is still being spoken, waited for, up to WAIT_S."""

    WAIT_S = 30.0

    def __init__(self, store: TranscriptStore, names: tuple[str, ...]) -> None:
        """store: the session's transcript; names: what the lanes are called, in order."""
        self.store, self.names = store, names
        self.stores = LaneStore(self, 0), LaneStore(self, 1)
        self.captioners: tuple[Captioner, ...] = ()  # the two lanes', kept up to date by the worker
        self.held: list[tuple[float, int, str]] = []  # (when it started, lane, text)

    def write(self) -> None:
        """Put the lines whose turn it is into the transcript."""
        while self.held:
            self.held.sort(key=lambda line: line[0])
            ts, lane, text = self.held[0]
            other = self.captioners[1 - lane]
            start = other.oldest()
            if start is not None and start < ts:
                if other.count > other.settled:
                    other.settle_before(ts)
                    continue
                if time.time() - ts < self.WAIT_S:
                    return
            del self.held[0]
            self.store.append(ts, tagged(self.names[lane], text))

    def finish(self) -> None:
        """The lanes end (their Captioners have finished): every line left goes into the transcript."""
        self.held.sort(key=lambda line: line[0])
        for ts, lane, text in self.held:
            self.store.append(ts, tagged(self.names[lane], text))
        self.held = []

    def timed_lines(self) -> list[tuple[float, str]]:
        """Every line of both, oldest first, as (when it started, its text): Captioner.timed_lines."""
        pending = self.pending_lines()  # first: it may move lines into the store
        return self.store.timed_lines() + pending

    def transcript(self) -> str:
        """The transcript of both, as Captioner.transcript gives one app's."""
        pending = self.pending_lines()  # first: it may move lines into the store
        return '\n'.join(self.store.lines() + [stamp(ts) + text for ts, text in pending])

    def pending_lines(self) -> list[tuple[float, str]]:
        """The lines not in the transcript yet, the words being spoken included."""
        for captioner in self.captioners:
            captioner.caption_text()  # their punctuation, as last shown
        self.write()
        lines = self.held + [(ts, lane, text) for lane, captioner in enumerate(self.captioners)
                             for ts, text in captioner.pending_lines()]
        return [(ts, tagged(self.names[lane], text)) for ts, lane, text in sorted(lines, key=lambda line: line[0])
                if text]
