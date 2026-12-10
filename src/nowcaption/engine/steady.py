"""Text that a beam search may still change, held steady once it has been on screen a while.

Greedy search never takes a token back, so the recognizer's text only grows, and the Captioner keeps
character offsets into it. Beam search keeps several guesses and gives the best one so far: a later
syllable can make another guess better, and words already shown change. For Chinese that is about 30
rewrites per 1,000 characters, 40% of them 6 characters or more, of text shown for a median 0.7 s
(and up to 10 s). Words that change after they have been read are hard to follow, so SteadyText
freezes the shown text from the start up to the last whole word that has been on screen HOLD_S
unchanged, and everything the Captioner has made into lines; only the newer tail may change. A rewrite
inside the frozen text is not shown: the recognizer's text after the point that matches the frozen
text's end is shown after it. On Chinese, freezing after 0.5 s keeps most of what the beam search
gains (YouTube test clips: 11.01% characters wrong with greedy search, 10.23% with beam search
unfrozen, 10.38% frozen after 0.5 s, simulated).

Time is the audio fed to the stream, in seconds: the app feeds it as it arrives, so it is time on
screen, and tests and benchmarks that feed faster than real time get the same result.

No threads. Depends on words.py only.
"""
from __future__ import annotations

import re
from bisect import bisect_right
from collections import deque

import numpy as np

from ..words import CJK_CLOSE, CJK_OPEN, has_cjk

HOLD_S = 0.5      # a word shown unchanged this long never changes again
TAIL_WORDS = 48   # the words at the end of the frozen text matched when the recognizer rewrites it
SLACK = 400       # characters either side of where they are looked for in the recognizer's text
WORD = re.compile(r'\S+')
MARKS = CJK_CLOSE + CJK_OPEN + '.,?!;:…"\'()[]¿¡«»“”‘’-'  # what may stand around a word


def whole_at_end(text: str) -> bool:
    """Whether text's last word is whole: a Chinese character (or kana) or a full-width closing mark.
    Nothing joins those (spaced() puts a space before the next character, and a mark after one stays
    a mark), but a Latin word may still grow ("pl" into "plus")."""
    c = text[-1:]
    return not c or c in CJK_CLOSE or has_cjk(c)


def whole_before(text: str, at: int) -> bool:
    """Whether the word before index at of text is whole there: a space follows it, or it is a Chinese
    character with a closing mark after it ("场" of "场，": the mark often comes later, and may still
    change, but the character is whole)."""
    return text[at] == ' ' or (text[at] in CJK_CLOSE and has_cjk(text[at - 1]))


def common_prefix(a: str, b: str) -> int:
    """The length of the start a and b share."""
    n = min(len(a), len(b))
    if a[:n] == b[:n]:
        return n
    lo, hi = 0, n  # a[:lo] == b[:lo], a[:hi] != b[:hi]
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if a[:mid] == b[:mid]:
            lo = mid
        else:
            hi = mid
    return lo


def bare(word: str) -> str:
    """A word without the marks around it, for matching ("啊，" is "啊", "Hallo," is "Hallo")."""
    return word.strip(MARKS) or word


def realigned(kept: str, raw: str) -> int:
    """Where the shown text goes on in raw after kept, when raw no longer starts with it (the recognizer
    rewrote frozen words): after the stretch of raw that is fewest word edits from kept's last
    TAIL_WORDS words (marks around words ignored), found near where kept ends; of those, the one whose
    last word is kept's last word, then the one ending nearest to where kept ends. Only kept's end is
    compared, so a guess that differs from kept somewhere long before (a mark, say) does not matter.
    The end comes before a space when kept ends inside a word or after one (or at the start of a word
    when kept ends with a space), so words never run together, and before the marks after the matching
    word that kept has without them."""
    tail = deque(WORD.finditer(kept), maxlen=TAIL_WORDS + 1)
    whole = len(tail) <= TAIL_WORDS  # kept's start must then be raw's start too
    if not whole:
        tail.popleft()
    pattern = [bare(m.group()) for m in tail]
    lo = 0 if whole else raw.rfind(' ', 0, max(0, tail[0].start() - SLACK)) + 1
    spans = [m.span() for m in WORD.finditer(raw, lo, len(kept) + SLACK)]
    ids = {}
    codes = np.array([ids.setdefault(bare(raw[a:b]), len(ids)) for a, b in spans], dtype=np.int64)
    # Edit distance of the pattern against every stretch of raw ending at each word (starting at the
    # first word if whole, anywhere otherwise): a row of the table per word of the pattern, with NumPy
    # (a run of insertions is a running minimum).
    ar = np.arange(len(spans) + 1)
    row = ar.copy() if whole else np.zeros(len(spans) + 1, dtype=ar.dtype)
    for w in pattern:
        diag = row[:-1] + (codes != ids.get(w, -1))
        nxt = np.empty_like(row)
        nxt[0] = row[0] + 1
        nxt[1:] = np.minimum(row[1:] + 1, diag)
        row = np.minimum.accumulate(nxt - ar) + ar
    last = ids.get(pattern[-1], -1) if pattern else -1
    ends = [spans[j - 1][1] if j else lo for j in range(len(spans) + 1)]
    j = min(range(len(spans) + 1),
            key=lambda j: (int(row[j]), not (j and codes[j - 1] == last), abs(ends[j] - len(kept)), j))
    if kept.endswith(' '):
        return spans[j][0] if j < len(spans) else len(raw)
    if not j:
        return lo - 1 if lo else 0
    end = spans[j - 1][1]
    if kept[-1:] not in MARKS:  # the marks after the matching word are shown after kept's
        word = raw[spans[j - 1][0]:end]
        end -= min(len(word) - len(word.rstrip(MARKS)), len(word) - 1)
    return end


class SteadyText:
    """The recognizer's text as shown while it may still be rewritten: shown = kept + raw[at:], where
    kept is the frozen start that never changes again and raw the recognizer's latest text."""

    def __init__(self, hold_s: float = HOLD_S) -> None:
        """hold_s: how long a word is on screen unchanged before it is frozen."""
        self.hold_s = hold_s
        self.reset()

    def reset(self) -> None:
        """A new or reset stream: nothing shown, nothing frozen."""
        self.raw, self.kept, self.at = '', '', 0
        self.since: list[float] = []  # when each character of raw[at:] was first shown as it is now
        self.short = False  # kept goes on past the end of raw (the recognizer took words out of it)
        self.open = False   # kept ends inside a word the Captioner made into a line (it may go on)

    @property
    def text(self) -> str:
        """The shown text."""
        return self.kept + self.raw[self.at:]

    def hold(self, n: int) -> None:
        """Freeze the first n characters of the shown text (the Captioner made them into lines)."""
        k = min(n - len(self.kept), len(self.raw) - self.at)
        if k > 0:
            self._keep(k)
            self.open = self.raw[self.at - 1:self.at + 1].isalnum()

    def update(self, raw: str, now: float) -> str:
        """The shown text for the recognizer's new text raw at time now (seconds of audio fed)."""
        self._freeze(now)
        old, kept, n = self.raw, self.kept, len(self.kept)
        if raw[:n] == kept and not self._grows(raw, n):
            at, self.short = n, False  # as nearly always: no frozen word changed
        elif not self.short and raw[:self.at] == old[:self.at] and not self._grows(raw, self.at):
            at = self.at  # a rewrite of frozen words, unchanged since the last update
        else:
            at = realigned(kept, raw)
            self.short = at >= len(raw)
        same = common_prefix(old[self.at:], raw[at:])
        self.since = self.since[:same] + [now] * (len(raw) - at - same)
        self.raw, self.at = raw, at
        return self.text

    def _grows(self, raw: str, at: int) -> bool:
        """Whether raw makes kept's last word longer ("cat" into "cats"; "cat," is a mark after it)."""
        return not self.open and at < len(raw) and raw[at].isalnum() and self.kept[-1:].isalnum()

    def _freeze(self, now: float) -> None:
        """Freeze the words that have been shown unchanged for hold_s by now."""
        k = bisect_right(self.since, now - self.hold_s)
        if not k:
            return
        tail = self.raw[self.at:]
        if not (k == len(tail) and whole_at_end(tail)):
            k = next((j for j in range(min(k, len(tail) - 1), 0, -1) if whole_before(tail, j)), 0)
        if k > 0:
            self._keep(k)
            self.open = False

    def _keep(self, k: int) -> None:
        self.kept += self.raw[self.at:self.at + k]
        self.at += k
        del self.since[:k]
