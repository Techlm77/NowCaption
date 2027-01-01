"""Chinese in Traditional characters, as Taiwan or Hong Kong write it, for the people who read those:
the Chinese pack's model writes Simplified, and script_converter('zh', 'taiwan') turns what it writes
into Taiwan's characters and words (软件 → 軟體, 信息 → 資訊, 头发 → 頭髮, 干净 → 乾淨 but 干什么 →
幹什麼), script_converter('zh', 'hong-kong') into Hong Kong's (软件 → 軟件, 鼠标 → 滑鼠).

The conversion is OpenCC's (https://github.com/BYVoid/OpenCC, version 1.4.2), its configurations s2twp
(Taiwan) and s2hkp (Hong Kong), with OpenCC's own tables in opencc/ beside this file (Apache-2.0: see
NOTICE.txt there; one of them, STPhrases.txt, has 30 of its 49,238 phrases left out). It is done here,
in Python, rather than by OpenCC's library, so every package has it with nothing more to install, and
it gives the same text as OpenCC's own converter given the same tables
(tests/engine/test_chinese_script.py). OpenCC's way: each CJK compatibility ideograph is first made
the character it stands for (the configurations' normalisation); then the text is cut into pieces at
its phrases, the longest one that starts at each place (characters where none starts run together into
one piece); then each piece goes through each step of the configuration in turn: at each place in it,
the first of the step's tables with a key starting there gives the first value of its longest such key,
and a place with no key keeps its character. Tables named together act as one, the longest key among
them winning (OpenCC's "union" groups).

A text is converted a clause at a time, cut after Chinese punctuation, spaces and line breaks that
none of the tables have in a key (the passage on screen, spaced, at a space after a closing mark),
which gives the same text, and the clauses converted lately are kept: the passage on screen is
converted again at each new word, and only its newest clause is new (text with no punctuation is one
long clause: the slowest case). The tables load the first time they are needed, so Simplified, the
default, costs nothing.

The Captioner converts last, after the word fixes and the profanity filter (whose lists are in
Simplified): the passage on screen, and each line as the transcript keeps it, so the captions, the
transcript and its history, Copy, Save and subtitle files all have the same text. The word list is
typed as the captions show it, so for_words() gives the Captioner a word heard in Traditional also as
the model writes it (OpenCC's tw2sp and hk2sp, back to Simplified: 軟體 is the model's 软件), and has
what the list writes instead marked where it writes it (words.KEEP_OPEN, KEEP_CLOSE), so apply() keeps
it there as it was typed (台灣 is not made 臺灣) and converts everything else, the same characters the
model wrote elsewhere included. The teleprompter reads its script through parts(), in the characters
it hears. Depends on words.py only.
"""
from __future__ import annotations

import functools
import logging
import re
import threading
from pathlib import Path

from ..words import CJK_CLOSE, KEEP_CLOSE, KEEP_OPEN, WordFixes, has_cjk, spaced, units, unspaced

LOG = logging.getLogger(__name__)

TABLES = Path(__file__).with_name('opencc')
SIMPLIFIED = 'simplified'
SCRIPTS = (SIMPLIFIED, 'taiwan', 'hong-kong')  # the choices, as settings.ini keeps them
# The only language converted: the Chinese pack writes Simplified. Japanese has Chinese characters too,
# written its own way, and every other language has none.
CHINESE = 'zh'
# Every configuration's normalisation: the CJK compatibility ideographs (豈, 說) as the characters they
# stand for, one character for one (Converter.normalise)
NORMAL = ('CJK_Compatibility_Ideographs',)
_PHRASES = ('STPhrases', 'STPhrases_GeneratedFromRegionalPhrases')
# Each script's OpenCC configuration (data/config/<name>.json in OpenCC): the tables the text is cut
# into phrases with, then each step's tables, in order. Several names together are one table.
CONFIGS = {
    'taiwan': ('s2twp', _PHRASES, ((_PHRASES, ('STCharacters',)),
                                   (('TWPhrases',), ('TWVariantsPhrases',), ('TWVariants',)))),
    'hong-kong': ('s2hkp', _PHRASES, ((_PHRASES, ('STCharacters',)),
                                      (('HKPhrases',), ('HKVariantsPhrases',), ('HKVariants',)))),
}
# And back to Simplified, for a word typed in the script chosen (the word list): OpenCC's tw2sp and
# hk2sp, without the table OpenCC marks as writing characters few fonts have (TSCharactersExt, left out
# as its option include_tofu_risk_dictionaries=False leaves it out), which the model never writes.
BACK = {
    'taiwan': ('tw2sp', ('TSPhrases',), ((('TWPhrasesRev',), ('TWVariantsRevPhrases',), ('TWVariantsRev',)),
                                         (('TSPhrases',), ('TSCharacters',)))),
    'hong-kong': ('hk2sp', ('TSPhrases',), ((('HKPhrasesRev',), ('HKVariantsRevPhrases',), ('HKVariantsRev',)),
                                            (('TSPhrases',), ('TSCharacters',)))),
}
# The tables of each script's own variants: the characters in their values are that script's writing,
# even where STCharacters gives another for the same character (群 is Taiwan's 群, Hong Kong's 群 and 羣)
OWN = {'taiwan': ('TWVariants', 'TWVariantsPhrases'), 'hong-kong': ('HKVariants', 'HKVariantsPhrases')}
CUTS = '，。？！、；：…“”‘’「」『』（）《》 \n,.?!;:'  # where a text may be cut into clauses (see Converter)
CLAUSES_KEPT = 1024  # the passage on screen has some hundreds at most
# The word list's writing, marked (for_words), and the spaces around the marks: in spaced text, they
# are words of their own; in a line as people read it, next to the Chinese character they mark
_MARKED = re.compile(f' *{KEEP_OPEN} *(.*?) *{KEEP_CLOSE} *', re.S)
_STRAY = re.compile(f' *[{KEEP_OPEN}{KEEP_CLOSE}] *')


class Table:
    """One of OpenCC's tables, or several taken as one: each key's first value, and for each first
    character the lengths of the keys that start with it, longest first."""

    def __init__(self, names: tuple[str, ...]) -> None:
        self.values: dict[str, str] = {}
        for name in names:  # a key in an earlier table wins, as in OpenCC
            for line in (TABLES / f'{name}.txt').read_text(encoding='utf-8').splitlines():
                if line and not line.startswith('#'):
                    key, _, values = line.partition('\t')
                    if key and values:
                        self.values.setdefault(key, values.split(' ', 1)[0])
        lengths: dict[str, set[int]] = {}
        for key in self.values:
            lengths.setdefault(key[0], set()).add(len(key))
        self.lengths = {c: tuple(sorted(n, reverse=True)) for c, n in lengths.items()}

    def match(self, text: str, at: int) -> int:
        """The length of the longest key at text[at:], 0 if none starts there."""
        for n in self.lengths.get(text[at], ()):
            if at + n <= len(text) and text[at:at + n] in self.values:
                return n
        return 0


class Converter:
    """Chinese from one script into another (one OpenCC configuration). Made once for a script, then
    shared: apply() changes nothing in it but the clauses it keeps, and can be called from any thread."""

    def __init__(self, name: str = '', phrases: Table | None = None, steps: tuple[tuple[Table, ...], ...] = (),
                 normal: Table | None = None, script: str = SIMPLIFIED) -> None:
        """name: OpenCC's name for the configuration ('s2twp'); phrases: the table the text is cut
        into phrases with; steps: each step's tables, the first one with a key at a place giving it;
        normal: the normalisation, one character for one; script: the choice it writes (SCRIPTS), for
        for_words. With no steps, nothing changes (Simplified)."""
        self.name, self.phrases, self.steps, self.script = name, phrases, steps, script
        if normal is not None and any(len(k) != 1 or len(v) != 1 for k, v in normal.values.items()):
            raise ValueError('the normalisation must give one character for one')
        self.normal = {ord(k): v for k, v in normal.values.items()} if normal is not None else {}
        tables = [phrases] + [table for step in steps for table in step] if steps else []
        in_keys = {c for table in tables for key in table.values for c in key} | {chr(c) for c in self.normal}
        marks = ''.join(c for c in CUTS if c not in in_keys)  # a cut inside a key could change the text
        self.cut = re.compile(f'(?<=[{re.escape(marks)}])') if marks else None
        # Spaced text is cut at a space after such a mark that is a closing one (，。、？！): no key spans
        # it, and spaced() puts a space after a closing mark whatever comes next, so the same space comes
        # back between the clauses, as no table's value starts with a space or a closing mark. Not after
        # “ or a line break: spaced() puts none between them and a Latin letter (丁肝 is D肝).
        after = ''.join(c for c in marks if c in CJK_CLOSE)
        self.spaced_cut = re.compile(f'(?<=[{re.escape(after)}]) ') if after and ' ' in marks else None
        self.clause = functools.lru_cache(maxsize=CLAUSES_KEPT)(self.convert)
        self.spaced_clause = functools.lru_cache(maxsize=CLAUSES_KEPT)(self._spaced_clause)

    @property
    def active(self) -> bool:
        """Whether apply() can change anything."""
        return bool(self.steps)

    def apply(self, text: str, spaced_form: bool = False) -> str:
        """text (a line or a passage) in this script; text without Chinese characters comes back as
        it was. spaced_form: text has Chinese spaced as the Captioner keeps it (words.spaced), and
        comes back so; else it is as people read it (words.unspaced). It is converted as the model
        wrote it, with no space between a Latin letter and a Chinese character either ("U盘" →
        "隨身碟"), the space words.unspaced() leaves there for reading. What the word list wrote,
        marked (for_words), stays as typed, and the marks go, whatever the script (Simplified too)."""
        if KEEP_OPEN in text or KEEP_CLOSE in text:
            return self._apply_marked(text, spaced_form)
        if not self.steps or not has_cjk(text):
            return text
        if spaced_form:  # the passage on screen: clauses kept as they are spaced, so most cost nothing
            clauses = self.spaced_cut.split(text) if self.spaced_cut else [text]
            return ' '.join(self.spaced_clause(c) for c in clauses)
        plain = unspaced(text, tight=True)
        out = self.plain(plain)
        return text if out == plain else unspaced(spaced(out))

    def _apply_marked(self, text: str, spaced_form: bool) -> str:
        """apply() of text with the word list's writing marked in it: each stretch between two marked
        ones converted on its own, as apply() converts it (the same characters as any other, so its
        clauses kept are shared), the marked ones as they are; a mark without its other half dropped."""
        parts = [_STRAY.sub(' ', part).strip(' ') for part in _MARKED.split(text)]  # heard, kept, heard...
        if spaced_form:  # spaced again where two meet as spaced() spaces them (none before 。)
            out = ''
            for part in (part if i % 2 else self.apply(part, True) for i, part in enumerate(parts) if part):
                if out and spaced(out[-1] + part[0]) != out[-1] + part[0]:
                    out += ' '
                out += part
            return out
        plain = ''.join(unspaced(part, tight=True) if i % 2 else self.plain(unspaced(part, tight=True))
                        for i, part in enumerate(parts))
        return unspaced(spaced(plain))

    def plain(self, text: str) -> str:
        """text, unspaced and tight (words.unspaced), converted a clause at a time."""
        if not self.steps:
            return text
        clauses = self.cut.split(text) if self.cut else [text]
        return ''.join(self.clause(c) for c in clauses if c)

    def _spaced_clause(self, text: str) -> str:
        """A clause of spaced text, converted and spaced again; as it was if nothing in it changes."""
        plain = unspaced(text, tight=True)
        out = self.plain(plain)
        return text if out == plain else spaced(out)

    def convert(self, text: str) -> str:
        """text, unspaced, converted as OpenCC converts it: normalised, cut into phrases, each through
        every step."""
        out = []
        for piece in self.pieces(self.normalise(text)):
            for step in self.steps:
                piece = self.step(step, piece)
            out.append(piece)
        return ''.join(out)

    def normalise(self, text: str) -> str:
        """text with its CJK compatibility ideographs as the characters they stand for: as long as it was."""
        return text.translate(self.normal) if self.normal else text

    def pieces(self, text: str) -> list[str]:
        """text cut at its phrases, the longest at each place; the characters between them in one piece."""
        found, run, at = [], 0, 0
        while at < len(text):
            n = self.phrases.match(text, at)
            if not n:
                at += 1
                continue
            if run < at:
                found.append(text[run:at])
            found.append(text[at:at + n])
            at = run = at + n
        if run < len(text):
            found.append(text[run:])
        return found

    @staticmethod
    def step(tables: tuple[Table, ...], text: str) -> str:
        """One step of a configuration through a piece: at each place, the first table with a key there."""
        out, at = [], 0
        while at < len(text):
            for table in tables:
                n = table.match(text, at)
                if n:
                    out.append(table.values[text[at:at + n]])
                    at += n
                    break
            else:
                out.append(text[at])
                at += 1
        return ''.join(out)

    def parts(self, text: str) -> list[tuple[int, int, str]]:
        """text converted as convert() converts it, as (start, end, converted): what each part of it
        became, in order. Each key the last step replaced is a part (视频 → 影片, U盘 → 隨身碟), and
        each character no key had; one that kept its length came character for character. The
        teleprompter (script_follower.py) reads a script so, in the characters it hears, and still
        knows where each word is in the script."""
        if not self.steps or not has_cjk(text):
            return [(i, i + 1, c) for i, c in enumerate(text)]
        out, at = [], 0
        for piece in self.pieces(self.normalise(text)):  # normalised one character for one, so at holds
            found = [(at + i, at + i + 1, c) for i, c in enumerate(piece)]
            for tables in self.steps:
                found = self.step_parts(tables, found)
            out += found
            at += len(piece)
        return out

    @staticmethod
    def step_parts(tables: tuple[Table, ...], found: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
        """step() through the parts found so far: what each key replaced came from."""
        text = ''.join(part for _, _, part in found)
        origin = []  # where each character of text came from: itself, if its part kept its length
        for start, end, part in found:
            one = len(part) == end - start
            origin += [(start + i, start + i + 1) if one else (start, end) for i in range(len(part))]
        out, at = [], 0
        while at < len(text):
            n, value = 1, text[at]
            for table in tables:
                m = table.match(text, at)
                if m:
                    n, value = m, table.values[text[at:at + m]]
                    break
            out.append((origin[at][0], origin[at + n - 1][1], value))
            at += n
        return out

    def for_words(self, fixes: WordFixes) -> WordFixes:
        """The word list for captions in this script: what the Captioner's heard() uses.

        The list is typed as the captions show it: a word heard written in this script (軟體) is also
        looked for as the model writes it (软件, OpenCC's way back: BACK), as well as typed. What it
        writes instead, where it writes it, is kept as typed: each run of Chinese words in it is marked
        (words.KEEP_OPEN, KEEP_CLOSE) for apply(), unless the run has a character only Simplified
        writes (学: written in Simplified, it is written in this script with the rest). Only there: the
        same characters the model writes itself, with the list or without, are converted as OpenCC
        converts them (以后 is 以後, 台北 臺北). An entry whose two sides the model writes the same is one
        too (臺北 to 台北: the model's 台北, kept). The list's spelling (a word without a word heard)
        changes no Chinese, so it keeps nothing. For Simplified, or a list without Chinese, the list
        as it is."""
        if not self.steps or not fixes or not any(has_cjk(h) or has_cjk(w) for h, w in fixes.fixes):
            return fixes
        back = back_converter(self.script)
        only = simplified_only(self.script)
        extra = []
        for heard, write in fixes.fixes:
            if heard and has_cjk(heard) and back.active:
                typed = unspaced(spaced(heard), tight=True)
                model = back.plain(typed)
                if model != typed:
                    extra.append((model, write))

        def marked(write: str) -> str:
            out, run = [], []
            for word in units(write) + ['']:  # '' ends the last run
                if word and has_cjk(word):
                    run.append(word)
                    continue
                if run:
                    out += run if only.intersection(''.join(run)) else [KEEP_OPEN, *run, KEEP_CLOSE]
                    run = []
                if word:
                    out.append(word)
            return ' '.join(out)

        return WordFixes(list(fixes.fixes) + extra, marked)


SAME = Converter()  # Simplified, as the model writes it
_LOCK = threading.Lock()  # the worker and a file's transcriber may both want a script at once


@functools.cache
def _table(names: tuple[str, ...]) -> Table:
    """A table, loaded once however many configurations use it."""
    return Table(names)


@functools.lru_cache(maxsize=4)
def _converter(script: str, back: bool = False) -> Converter:
    name, phrases, steps = (BACK if back else CONFIGS)[script]
    return Converter(name, _table(phrases), tuple(tuple(_table(names) for names in step) for step in steps),
                     _table(NORMAL), script)


def _get(script: str, back: bool) -> Converter:
    with _LOCK:
        try:
            return _converter(script, back)
        except (OSError, ValueError) as e:
            LOG.warning('Could not read the tables for Chinese in %s: %s', script, e)
            return SAME


def script_converter(language: str, script: str) -> Converter:
    """The converter for captions in language (a code such as 'zh') written in script (one of SCRIPTS):
    one that changes nothing for any language but Chinese, for Simplified, or if the tables cannot be
    read."""
    if language != CHINESE or script not in CONFIGS:
        return SAME
    return _get(script, False)


def back_converter(script: str) -> Converter:
    """The converter from script (one of SCRIPTS) back to Simplified as the model writes it (BACK);
    one that changes nothing for Simplified, or if the tables cannot be read."""
    return _get(script, True) if script in BACK else SAME


@functools.cache
def simplified_only(script: str) -> frozenset[str]:
    """The characters only Simplified writes, not script (one of SCRIPTS but Simplified): those that
    OpenCC's STCharacters gives another character for and not themselves (学, 发), but for those the
    script's own variants write (OWN: Taiwan's 群, 床, 秘; Hong Kong's 群, 峰, 床). Not 干, 台 or 后,
    which STCharacters gives as themselves too."""
    try:
        lines = (TABLES / 'STCharacters.txt').read_text(encoding='utf-8').splitlines()
        own = [line for name in OWN.get(script, ())
               for line in (TABLES / f'{name}.txt').read_text(encoding='utf-8').splitlines()]
    except OSError as e:
        LOG.warning('Could not read the tables for Chinese: %s', e)
        return frozenset()
    found, written = set(), set()
    for line in lines:
        key, _, values = line.partition('\t')
        if key and values and not line.startswith('#') and key not in values.split(' '):
            found.add(key)
    for line in own:  # every value, not only the first
        if line and not line.startswith('#'):
            written.update(line.partition('\t')[2].replace(' ', ''))
    return frozenset(found - written)
