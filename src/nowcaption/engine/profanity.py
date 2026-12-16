"""The profanity filter: words from a list for the caption language masked ("f***": the first letter
kept), hidden ("****") or removed, as the user chose; it is off unless they turn it on.

Words are matched whole (and a phrase of several words, word for word), after the word fixes, without
case but with accents: "año" is not "ano". The marks around a word and an 's stay; a word removed
gives its sentence end to the word before it. A language written without spaces (Chinese) has its
entries found as runs of characters inside the text. The Captioner applies it to the passage on
screen and to each line it keeps, so the captions, the transcript and its history, Copy, Save and
subtitle files all show the same.

The same filter as NowCaption for OBS's (outputs/profanity.cpp) and NowCaption Web's, rule for rule, so
the same text gives the same result in all three (tests/engine/profanity_cases.json). Its lists are in
profanity-lists/ (LDNOOBW's, CC-BY-4.0: see NOTICE.txt there), one for each language that has one; the
entries in left-out.txt, everyday words in speech, are never filtered. Depends on words.py only.
"""
from __future__ import annotations

import functools
import logging
import re
from pathlib import Path

from ..words import WordFixes, has_cjk, spaced, unspaced

LOG = logging.getLogger(__name__)

LISTS = Path(__file__).with_name('profanity-lists')
MODES = ('off', 'mask', 'hide', 'remove')  # the choices, as settings.ini keeps them
_CODE = re.compile(r'[a-z]{2,3}')
# A removed word's sentence end goes to the word before it, unless that word ends with a mark of its own.
SENTENCE_ENDS = '.?!…。？！؟'
MARKS = '.,?!;:…"\'»”’)。，？！：；、،؛؟'


def _lower_table() -> dict[int, int]:
    """Lower case as NowCaption for OBS writes it (engine/text.cpp, to_lower): Latin, Greek and Cyrillic,
    one character for one. str.lower() knows more of Unicode, and the filter must give the same
    result as the plugin's and NowCaption Web's for any text."""
    table = {}

    def put(c, to):
        table.setdefault(c, to)
    for c in range(0x41, 0x5B):
        put(c, c + 32)
    for c in range(0xC0, 0xDF):
        if c != 0xD7:
            put(c, c + 32)
    put(0x178, 0xFF)
    for lo, hi in ((0x100, 0x137), (0x14A, 0x177), (0x182, 0x185), (0x1A0, 0x1A5), (0x1DE, 0x1EF),
                   (0x1F8, 0x21F), (0x222, 0x233), (0x460, 0x481), (0x48A, 0x4BF), (0x4D0, 0x52F),
                   (0x1E00, 0x1E95), (0x1EA0, 0x1EFF)):
        for c in range(lo, hi + 1):
            put(c, c + 1 if c % 2 == 0 else c)
    for lo, hi in ((0x139, 0x148), (0x179, 0x17E), (0x1CD, 0x1DC), (0x4C1, 0x4CE)):
        for c in range(lo, hi + 1):
            put(c, c + 1 if c % 2 == 1 else c)
    for c in range(0x391, 0x3AC):
        if c != 0x3A2:
            put(c, c + 32)
    put(0x386, 0x3AC)
    for c in (0x388, 0x389, 0x38A):
        put(c, c + 37)
    put(0x38C, 0x3CC)
    for c in (0x38E, 0x38F):
        put(c, c + 63)
    for c in range(0x410, 0x430):
        put(c, c + 32)
    for c in range(0x400, 0x410):
        put(c, c + 80)
    return {c: to for c, to in table.items() if c != to}


_LOWER = _lower_table()


def lower(text: str) -> str:
    """text in lower case, as the filter compares words (see _lower_table)."""
    return text.translate(_LOWER)


def _entries(text: str) -> list[str]:
    """A list's entries: one a line, spaces tidied, lower case; blank lines and notes (#) left out."""
    out = []
    for line in text.split('\n'):
        line = ' '.join(lower(line).split())
        if line and line[0] != '#':
            out.append(line)
    return out


def left_out_for(text: str, language: str) -> str:
    """The entries a language leaves out, one a line, from left-out.txt's text: "code entry" lines,
    # for notes."""
    out = []
    for line in text.split('\n'):
        code, space, entry = line.partition(' ')
        if line and line[0] != '#' and space and code == language:
            out.append(entry + '\n')
    return ''.join(out)


class ProfanityFilter:
    """Filters the entries of one list, in one mode. Made once for a language and a mode, then shared:
    apply() changes nothing in it."""

    def __init__(self, entries: str = '', mode: str = 'off', left_out: str = '') -> None:
        """entries: a list's text, one entry a line (a line starting with # is a note); mode: 'mask',
        'hide' or 'remove' (anything else is off); left_out: entries not filtered, one a line."""
        self.mode = mode if mode in MODES else 'off'
        skip = set(_entries(left_out))
        self.phrases: dict[str, list[list[str]]] = {}  # first word -> the phrases starting with it, longest first
        self.runs: list[str] = []  # entries with Chinese characters, without spaces, longest first
        for entry in _entries(entries):
            if entry in skip:
                continue
            if has_cjk(entry):
                self.runs.append(''.join(c for c in entry if not c.isspace()))
                continue
            words = entry.split()
            self.phrases.setdefault(words[0], []).append(words)
        for phrases in self.phrases.values():
            phrases.sort(key=len, reverse=True)  # stable: entries of the same length keep the list's order
        self.runs.sort(key=len, reverse=True)

    @property
    def active(self) -> bool:
        """Whether apply() can change anything: a mode chosen, and entries to find."""
        return self.mode != 'off' and bool(self.phrases or self.runs)

    def apply(self, text: str) -> str:
        """text (a passage or a line) with the list's words filtered. Text with nothing to filter
        comes back as it was; text with something filtered has its spaces tidied, one between words."""
        if not self.active or not text:
            return text
        return self._words(self._runs(text))

    def _hidden(self, word: str) -> str:
        """word as the mode shows it: its first letter and stars, or all stars."""
        if self.mode == 'mask' and word:
            return word[0] + '*' * (len(word) - 1)
        return '*' * len(word)

    def _words(self, text: str) -> str:
        words = text.split()
        cores = [WordFixes.core(w) for w in words]
        lowered = [lower(core) for _, core, _ in cores]
        out, changed, i = [], False, 0
        while i < len(words):
            n = 0
            for phrase in self.phrases.get(lowered[i], ()):
                if i + len(phrase) <= len(words) and all(lowered[i + k] == phrase[k] for k in range(1, len(phrase))):
                    n = len(phrase)
                    break
            if not n:
                out.append(words[i])
                i += 1
                continue
            changed = True
            for before, core, after in cores[i:i + n]:
                if self.mode != 'remove':
                    out.append(before + self._hidden(core) + after)
                    continue
                # removed with its marks; a sentence's end stays, on the word before (if it has no mark of its own)
                for m in after:
                    if m in SENTENCE_ENDS and out and out[-1][-1] not in MARKS:
                        out[-1] += m
                        break
            i += n
        return ' '.join(out) if changed else text

    def _runs(self, text: str) -> str:
        if not self.runs or not has_cjk(text):
            return text
        plain = unspaced(text)
        out, changed, p = [], False, 0
        while p < len(plain):
            n = next((len(r) for r in self.runs if plain.startswith(r, p)), 0)
            if not n:
                out.append(plain[p])
                p += 1
                continue
            changed = True
            if self.mode != 'remove':
                out.append(self._hidden(plain[p:p + n]))
            p += n
        if not changed:
            return text
        return ''.join(out) if plain == text else spaced(''.join(out))


OFF = ProfanityFilter()


def has_profanity_list(language: str) -> bool:
    """Whether the filter has a list for this language (a code such as 'en')."""
    return bool(_CODE.fullmatch(language or '')) and (LISTS / f'{language}.txt').is_file()


@functools.lru_cache(maxsize=8)
def profanity_filter(language: str, mode: str) -> ProfanityFilter:
    """The filter for a language (a code such as 'en') in a mode: one that changes nothing when the
    mode is off, the language has no list, or its list cannot be read."""
    if mode not in MODES or mode == 'off' or not has_profanity_list(language):
        return OFF
    try:
        entries = (LISTS / f'{language}.txt').read_text(encoding='utf-8')
        left_out = (LISTS / 'left-out.txt').read_text(encoding='utf-8')
    except (OSError, ValueError) as e:
        LOG.warning('Could not read the profanity list for %s: %s', language, e)
        return OFF
    return ProfanityFilter(entries, mode, left_out_for(left_out, language))
