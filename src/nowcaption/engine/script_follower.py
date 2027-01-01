"""ScriptFollower: where in a script the speaker is, from the words the speech model hears: what
scrolls the teleprompter.

The last words heard are aligned with the whole script at each change, as two lists of words that
may each have words the other lacks: the model mishears some, and people add and leave out some. The
place where they fit best is where the speaker is, if they fit well enough, and the further that is
from the last place, the better they must fit. So reading on needs little, a skipped or repeated
sentence is found within its first few words, and talk that is not in the script moves nothing.

No audio, models or threads, and nothing about any one language: Chinese and Japanese go character by
character. Chinese is heard in the characters the captions are written in (chinese_script.py), so the
script is read in them too, and one written in Simplified still follows while Traditional is chosen.
Depends on words.py, and on chinese_script.py's Converter for that.
"""
from __future__ import annotations

import bisect
import re
import unicodedata
from collections import Counter
from typing import TYPE_CHECKING

import numpy as np

from ..words import has_cjk, unit_spans, units

if TYPE_CHECKING:
    from .chinese_script import Converter

HEARD = 8           # how many of the last words heard are aligned
FADE = 0.88         # how much less each word counts than the one after it
CHARACTERS = 2.2    # in Chinese and Japanese a word is one character: this many times as many of everything
# What a pair of words adds to the fit, at most (by how alike they are), and what it costs when they
# differ, when a word heard is not in the script, and when one of the script's was not heard
UNLIKE, EXTRA, MISSED = 0.30, 0.40, 0.30
ALIKE = 0.55        # words less alike than this (0 to 1) are different words
COMMON = 0.45       # what the script's most common words count, next to 1 for one it has once
# How well the words must fit, out of a perfect fit, to move: to the NEXT few words (FIT_ON), and from
# there more and more, up to AHEAD words on; within NEAR words either way; and anywhere else. Up to
# BEHIND words back is never a move.
NEXT, AHEAD, BEHIND, NEAR = 3, 14, 4, 80
FIT_ON, FIT_NEAR, FIT_FAR = 0.34, 0.50, 0.70
LEAST_NEAR, LEAST_FAR = 2.0, 3.8  # and how much must fit at all (in words that count 1), to jump
STRIP = re.compile(r"[^\w\s]|_")
# The scripts whose vowel signs and viramas are marks: the Indic ones (Devanagari to Sinhala, and the
# Vedic signs), Thai and Lao, Tibetan, Myanmar, Khmer. There their marks are letters, not accents, and
# stay (Hindi's कैसे is not क स, Thai's ที่ is not ท)
LETTER_MARKS = re.compile('[\u0900-\u0dff\u0e00-\u0eff\u0f00-\u109f\u1780-\u17ff\u1cd0-\u1cff\ua8e0-\ua8ff]')
# Letters written in two ways, by code point: Arabic's yeh, kaf, teh marbuta and alefs as Persian has
# them; the joiners inside Persian words; German's sharp s, Russian's yo; Hindi's nukta, often left
# out (ज़रूर, जरूर), and its chandrabindu, often written as an anusvara; and apostrophes, left out
SAME = {0x064A: 0x06CC, 0x0649: 0x06CC, 0x0643: 0x06A9, 0x0629: 0x0647, 0x0623: 0x0627, 0x0625: 0x0627,
        0x0622: 0x0627, 0x0671: 0x0627, 0x0624: 0x0648, 0x0640: None, 0x200C: ' ', 0x200D: None,
        0x00DF: 'ss', 0x0451: 0x0435, 0x093C: None, 0x0901: 0x0902, 0x2019: None, 0x0027: None}


def kept(c: str) -> bool:
    """Whether a mark stays in plain text: a vowel sign or virama of a script that writes vowels so."""
    return unicodedata.category(c)[0] == 'M' and LETTER_MARKS.match(c) is not None


def plain(text: str) -> str:
    """Text as it sounds more than as it is written: lower case, without accents or other marks
    (but with the vowel signs of the scripts whose vowels are marks: LETTER_MARKS), and with the
    letters Persian keyboards write in two ways made one."""
    text = unicodedata.normalize('NFKC', text).lower().translate(SAME)
    text = ''.join(c for c in unicodedata.normalize('NFD', text)
                   if not unicodedata.combining(c) or c >= '\u3040' or LETTER_MARKS.match(c))
    return STRIP.sub(lambda m: m.group() if kept(m.group()) else ' ', unicodedata.normalize('NFC', text))


def pairs(word: str) -> list[str]:
    """The word's letter pairs, with its ends marked: what two spellings of it share."""
    marked = f'<{word}>'
    return [marked[i:i + 2] for i in range(len(marked) - 1)]


class ScriptFollower:
    """Follows one script. place is the index of the last word said (-1 before the first), in
    words, whose spans give each one's start and end in the script's text."""

    def __init__(self, script: str, convert: Converter | None = None) -> None:
        """convert: the characters the words heard are written in (chinese_script.script_converter);
        the script is read in them too (Converter.parts), its words still where the script has them."""
        self.spans, tokens = [], []
        text, origin = script, None
        if convert is not None and convert.active:
            parts = convert.parts(script)
            text, origin = ''.join(out for _, _, out in parts), []
            for start, end, out in parts:  # where each character of text is in the script
                one = len(out) == end - start
                origin += [(start + i, start + i + 1) if one else (start, end) for i in range(len(out))]
        for start, end in unit_spans(text):
            span = (start, end) if origin is None else (origin[start][0], origin[end - 1][1])
            for token in units(plain(text[start:end])):  # "well-known" is said as two words, "—" as none
                self.spans.append(span)
                tokens.append(token)
        self.place = -1
        self.heard: list[str] = []
        # how many times the numbers above count: see CHARACTERS
        self.scale = CHARACTERS if sum(map(has_cjk, tokens)) > len(tokens) / 2 else 1
        vocabulary = list(dict.fromkeys(tokens))
        ids = {word: i for i, word in enumerate(vocabulary)}
        self.tokens = np.array([ids[t] for t in tokens], int)
        self.ids, self.sizes = ids, np.array([len(w) + 1 for w in vocabulary] or [1], float)
        self.holders: dict[str, list[int]] = {}  # letter pair -> the words that have it, once for each time
        for i, word in enumerate(vocabulary):
            for pair in pairs(word):
                self.holders.setdefault(pair, []).append(i)
        count = Counter(tokens)
        most = np.log(max(count.values(), default=1) + 1)
        self.worth = np.array([1 - (1 - COMMON) * np.log(count[w]) / most for w in vocabulary] or [1.0])
        self.known: dict[str, np.ndarray] = {}  # word heard -> how alike each of the vocabulary is

    def __len__(self) -> int:
        return len(self.tokens)

    def alike(self, word: str) -> np.ndarray:
        """How alike the word is to each of the script's different words: 1 the same, 0 not at all."""
        found = self.known.get(word)
        if found is None:
            shared = np.zeros(len(self.sizes))
            for pair, times in Counter(pairs(word)).items():
                holders = self.holders.get(pair)
                if holders:
                    shared += np.minimum(np.bincount(holders, minlength=len(shared)), times)
            found = 2 * shared / (self.sizes + len(word) + 1)
            found[found < ALIKE] = 0
            if word in self.ids:
                found[self.ids[word]] = 1
            if len(self.known) > 4000:
                self.known.clear()
            self.known[word] = found
        return found

    def fits(self, heard: list[str]) -> tuple[np.ndarray, float]:
        """How well the words heard fit the script, ending at each of its words; and a perfect fit."""
        n = len(self.tokens)
        steps = MISSED * np.arange(n + 1)
        row, perfect = np.zeros(n + 1), 0.0
        for k, word in enumerate(heard):
            weight = FADE ** ((len(heard) - 1 - k) / self.scale)
            alike = self.alike(word)
            best = float((alike * self.worth).max(initial=0))
            here = alike[self.tokens]
            gain = np.where(here > 0, here * self.worth[self.tokens], -UNLIKE)
            perfect += weight * max(best, COMMON)
            new = np.empty(n + 1)
            new[0] = row[0] - EXTRA * weight
            new[1:] = np.maximum(row[:-1] + weight * gain, row[1:] - EXTRA * weight)
            new = np.maximum.accumulate(new + steps * weight) - steps * weight  # words of the script left out
            row = np.maximum(new, 0)  # what was said before may be anything
        return row[1:], perfect

    def hear(self, text: str) -> bool:
        """The text heard so far, or its end (at least HEARD words). Returns whether the place moved."""
        heard = units(plain(text))[-round(HEARD * self.scale):]
        if not heard or heard == self.heard or not len(self.tokens):
            return False
        self.heard = heard
        row, perfect = self.fits(heard)
        at = np.arange(len(row))
        away = at - self.place
        need = np.full(len(row), FIT_FAR * perfect)
        need = np.maximum(need, LEAST_FAR * self.scale)
        close = np.abs(away) <= NEAR * self.scale
        need[close] = max(FIT_NEAR * perfect, LEAST_NEAR * self.scale)
        on = (away >= -BEHIND * self.scale) & (away <= AHEAD * self.scale)
        further = np.clip((away[on] / self.scale - NEXT) / (AHEAD - NEXT), 0, 1)
        need[on] = (FIT_ON + (FIT_NEAR - FIT_ON) * further) * perfect
        over = row - need
        over[self.alike(heard[-1])[self.tokens] == 0] = -1  # the newest word must be there itself
        fits = over >= 0
        if not fits.any():
            return False
        over[on] += 0.15 * perfect  # between places that fit alike, the one being read
        over -= 1e-3 * np.abs(away)
        best = int(np.argmax(np.where(fits, over, -np.inf)))
        if best == self.place:
            return False
        if -BEHIND * self.scale <= best - self.place < 0:
            return False  # a word said again, or heard better: never a step back for that
        self.place = best
        return True

    def move(self, place: int) -> None:
        """The speaker chose this place: go on from there."""
        self.place = max(-1, min(place, len(self.tokens) - 1))
        self.heard = []

    def from_offset(self, offset: int) -> int:
        """The first word that starts at this character of the script's text or after it; past the last
        word, how many there are."""
        return bisect.bisect_left(self.spans, offset, key=lambda span: span[0])

    def at_offset(self, offset: int) -> int:
        """The word at this character of the script's text, or the last one before it; of a word said as
        several ("well-known"), the first."""
        place = bisect.bisect_right(self.spans, offset, key=lambda span: span[0]) - 1
        while place > 0 and self.spans[place - 1] == self.spans[place]:
            place -= 1
        return place
