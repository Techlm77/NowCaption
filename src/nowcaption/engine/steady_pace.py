"""SteadyPace: how long each word of a script takes to read, for a teleprompter that scrolls by itself
at a steady speed, with nobody listening.

Speeds are in words a minute, and a word is what typists count as one: five letters and a space. So a
long word takes longer than a short one, and languages with long words, or with no spaces, still
scroll as fast as they are read. Uses words.py only.
"""
from __future__ import annotations

import bisect
import unicodedata

from ..words import has_cjk, unit_spans

WORD = 6          # letters, with the space after them
DIGIT = 3         # letters that a digit takes to say
CHARACTER = 0.5   # of a word: each Chinese character or kana
SENTENCE, COMMA = 0.8, 0.3  # words that the pause takes, after a sentence or a line and after a comma
ENDS, COMMAS, CLOSING = '.!?…。！？؟।', ',;:،؛、，；：', '"\'”’»)]）」』'


def length(word: str) -> float:
    """How many words of five letters this one takes as long as. Marks (Arabic's, Thai's) are no letters."""
    if has_cjk(word):
        return CHARACTER * sum(map(has_cjk, word))
    kinds = [unicodedata.category(c)[0] for c in word]
    letters = kinds.count('L') + DIGIT * kinds.count('N')
    return (letters + 1) / WORD if letters else 0.0


class SteadyPace:
    """One script's. total is how many words of five letters it takes as long as, with its pauses."""

    def __init__(self, script: str, spans: list[tuple[int, int]] | None = None) -> None:
        """spans: where its words are (ScriptFollower.spans), in which one said as two is there twice."""
        spans = unit_spans(script) if spans is None else spans
        self.ends, self.total = [], 0.0  # when each word has been read
        for i, (start, end) in enumerate(spans):
            if i and spans[i - 1] == (start, end):
                self.ends.append(self.ends[-1])
                continue
            word = script[start:end]
            self.total += length(word)
            self.ends.append(self.total)
            later = next((s for s, _ in spans[i + 1:i + 9] if s >= end), None)
            last = word.rstrip(CLOSING)[-1:]
            if later is not None:  # the pause is before the next word, after this one
                if (last and last in ENDS) or '\n' in script[end:later]:
                    self.total += SENTENCE
                elif last and last in COMMAS:
                    self.total += COMMA

    def at(self, words: float) -> int:
        """The last word read (its index) once this much has been; -1 before the first is."""
        return bisect.bisect_right(self.ends, words) - 1

    def after(self, place: int) -> float:
        """How much has been read when the word at place has; 0 before the first."""
        return self.ends[place] if 0 <= place < len(self.ends) else 0.0
