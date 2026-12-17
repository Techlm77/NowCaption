"""Wrapping the caption passage into rows that keep their breaks, so words do not hop between
rows as the passage grows or is punctuated anew. Pango layouts only: no widgets."""
from __future__ import annotations

import bisect
import re
from itertools import pairwise

import gi

gi.require_version('Pango', '1.0')
from gi.repository import Pango

from ..words import joined, word_starts

# Japanese: a small kana or ー never starts a row ("strict" line breaking, as the web version's CSS
# line-break: strict and the Japanese rules for line starts ask). Pango's own breaking allows it.
NON_STARTERS = re.compile('[ぁぃぅぇぉっゃゅょゎゕゖァィゥェォッャュョヮヵヶ\u31f0-\u31ffー]')


def keep_together(text: str) -> Pango.AttrList | None:
    """Attributes for text that stop Pango breaking a line just before a small kana or ー; None
    when text has none."""
    attrs, pos, prev = None, 0, 0  # pos: byte offset of the character at i; prev: of the one before
    for i, c in enumerate(text):
        size = len(c.encode())
        if i and NON_STARTERS.match(c):
            attr = Pango.attr_allow_breaks_new(False)
            attr.start_index, attr.end_index = prev, pos + size
            attrs = attrs or Pango.AttrList()
            attrs.insert(attr)
        prev, pos = pos, pos + size
    return attrs


def bare(word: str) -> str:
    """A word without the punctuation and capital the punctuation model may still change."""
    return word.strip('.,?!;:"\'').lower()


class Rows:
    """Wraps the caption passage into rows that stay put. Rows already shown keep their breaks
    while their words stay the same, even when the passage drops its oldest line (it holds the
    last Captioner.DISPLAY_LINES lines) or the punctuation model changes a comma or capital.
    Wrapping the whole passage afresh moved words between rows on screen at every finished
    line, once a long conversation filled the passage. New rows wrap a little short of the
    width, so that a comma or capital added later still fits."""

    def __init__(self, layout: Pango.Layout, row_height: int) -> None:
        """layout: the caption's layout, set to its width and the label's font; row_height: a
        row's height, px."""
        self.width = layout.get_width()  # Pango units
        self.wrap = layout.copy()
        self.wrap.set_width(self.width - max(4, row_height // 2) * Pango.SCALE)
        self.wrap.set_wrap(Pango.WrapMode.WORD_CHAR)
        self.fit = layout.copy()
        self.fit.set_width(-1)
        self.words, self.spans = [], []  # the passage's words and each row's [start, end) in them
        self.tight = False  # Japanese: no space around a Latin word (words.TIGHT)

    def __call__(self, words: list[str]) -> list[str]:
        """The rows for the passage's words, as text."""
        old, new = [bare(w) for w in self.words], [bare(w) for w in words]
        d = self.dropped(old, new)
        spans = []
        if d is not None and self.spans:
            same = d  # old words up to here are still the passage's, maybe punctuated anew
            while same < len(old) and same - d < len(new) and old[same] == new[same - d]:
                same += 1
            first = next((i for i, (start, _) in enumerate(self.spans) if start >= d), None)
            if first is not None:
                pos = self.spans[first][0] - d
                spans = self.greedy(words, 0, pos)  # what is left of a row cut by the drop
                for start, end in self.spans[first:-1]:  # the last row is still being written
                    row = words[start - d:end - d]
                    if end > same or (row != self.words[start:end] and not self.fits(row)):
                        break
                    spans.append((start - d, end - d))
                    pos = end - d
                spans += self.greedy(words, pos, len(words))
        if not spans:
            spans = self.greedy(words, 0, len(words))
        self.words, self.spans = list(words), spans
        return [joined(words[start:end], self.tight) for start, end in spans]

    @staticmethod
    def dropped(old: list[str], new: list[str]) -> int | None:
        """How many words the passage lost at its start, or None if the new passage does not
        continue the old one."""
        key = new[:min(8, len(old))]
        if not key:
            return None
        for d in range(len(old) - len(key) + 1):
            if old[d:d + len(key)] == key:
                return d
        return None

    def greedy(self, words: list[str], a: int, b: int) -> list[tuple[int, int]]:
        """Rows for words[a:b] as Pango wraps them: each row's [start, end) in words."""
        if a >= b:
            return []
        text = joined(words[a:b], self.tight)
        starts = word_starts(words[a:b], self.tight)  # in bytes, as Pango counts
        self.wrap.set_text(text, -1)
        self.wrap.set_attributes(keep_together(text))
        firsts = [bisect.bisect_left(starts, line.start_index) for line in self.wrap.get_lines_readonly()]
        bounds = sorted(set(firsts + [b - a]))
        return [(a + s, a + e) for s, e in pairwise(bounds) if s < e]

    def fits(self, row: list[str]) -> bool:
        """Whether the row's words fit the whole width on one line."""
        self.fit.set_text(joined(row, self.tight), -1)
        return self.fit.get_size()[0] <= self.width
