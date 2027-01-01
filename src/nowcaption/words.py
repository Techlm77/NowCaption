"""The user's word list: words the speech model mishears, and how to write them.

Kept apart from the speech engine: it only changes text. engine.Captioner applies it to the
model's words before punctuation (WordFixes.heard) and to the punctuated words (WordFixes.spelled);
the More options window edits the saved list (load_words, save_words).
"""
from __future__ import annotations

import json
import logging
import os
import re
import unicodedata
from collections.abc import Callable, Iterable
from itertools import pairwise
from pathlib import Path

LOG = logging.getLogger(__name__)

# Chinese (and Japanese) put no spaces between words. NowCaption handles text as words split at
# spaces (lines, the word list, wrapping, word effects), so inside it each Chinese character is a
# word of its own: spaced() puts a space wherever one such word ends and the next begins, and
# joined() takes those spaces out again for what people read. Full-width marks stay with the
# character next to them ("好。", "「你"), so a row never starts with a comma.
CJK = '぀-ヿ㐀-䶿一-鿿豈-﫿\U00020000-\U0003134f'  # kana and Han
CJK_OPEN = '（［｛〈《「『【〔〖〘〚〝'
CJK_CLOSE = '、。，．！？：；）］｝〉》」』】〕〗〙〛〞〟'
# Persian (and Arabic) comma, semicolon and question mark: they end a clause or sentence as , ; ? do.
ARABIC_MARKS = '،؛؟'
# Hindi's full stop (the danda) and the double danda: they end a sentence as . does.
DEVANAGARI_MARKS = '।॥'
_ASCII_OPEN, _ASCII_CLOSE = r'(\[{', r'.,!?;:)\]}%'
# Where a word ends inside text with no space: before a character or opening mark (not straight
# after an opening mark), and after a character or closing mark (not before a closing mark). It
# depends only on the two characters either side, so text that grows keeps its earlier spaces.
_BOUNDARY = re.compile(rf'(?<=[^\s{CJK_OPEN}{_ASCII_OPEN}])(?=[{CJK}{CJK_OPEN}])'
                       rf'|(?<=[{CJK}{CJK_CLOSE}])(?=[^\s{CJK_CLOSE}{_ASCII_CLOSE}])')
_CJK_CHAR = re.compile(f'[{CJK}]')
DEVANAGARI = '\u0900-\u097f\u1cd0-\u1cff\ua8e0-\ua8ff'  # Devanagari (Hindi), Vedic Extensions, Devanagari Extended
_DEVANAGARI_CHAR = re.compile(f'[{DEVANAGARI}]')
# Letters only Vietnamese writes: the precomposed letters with a tone mark (Latin Extended Additional, ầ ỗ ữ),
# and ơ ư. Not ă or đ, which Romanian and Croatian write too.
_VIETNAMESE_CHAR = re.compile('[\u1ea0-\u1ef9\u01a0\u01a1\u01af\u01b0]')
# Every letter Vietnamese writes that English does not, and the letters with tails: what a caption row
# must have room for (ui/caption_window).
VIETNAMESE = ('ÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝàáâãèéêìíòóôõùúýĂăĐđĨĩŨũƠơƯư' + ''.join(map(chr, range(0x1ea0, 0x1efa)))
              + 'Qgjpqy')
RLM = '\u200f'  # in front of a right-to-left line, or an app's Latin name there would turn it left to right
_LATIN = re.compile(r'[^\W_]', re.ASCII)  # letters and digits
# Languages written with no space either side of Latin letters and digits: Japanese runs them on with
# its own characters ("10月1日", "Tシャツ", "OKです"), where Chinese keeps one ("看 YouTube 视频").
TIGHT = frozenset({'ja'})
EDGE_MARKS = ('.,?!;:"\'()[]¿¡…“”‘’«»-' + CJK_OPEN + CJK_CLOSE + ARABIC_MARKS
              + DEVANAGARI_MARKS)  # what punctuation may put around a word
# Around words the word list wrote in place of what the model heard, where Chinese in Traditional
# characters keeps them as typed (chinese_script.Converter.for_words): each a word of its own, in the
# Captioner's text only, and taken out again with what they mark before anyone reads it (Converter.apply).
# Unicode noncharacters, never in what a model writes or a person types.
KEEP_OPEN, KEEP_CLOSE = '\ufdd0', '\ufdd1'
_KEPT = re.compile(f'{KEEP_OPEN}[^{KEEP_CLOSE}]*{KEEP_CLOSE}')


def spaced(text: str) -> str:
    """text with a space between each Chinese character (or kana) and the word next to it, so
    that text.split() gives one word per character. Text without them comes back unchanged."""
    return _BOUNDARY.sub(' ', text)


def has_cjk(text: str) -> bool:
    """Whether text has a Chinese character (or kana) in it."""
    return _CJK_CHAR.search(text) is not None


def has_devanagari(text: str) -> bool:
    """Whether text has a Devanagari letter or sign in it (Hindi's script)."""
    return _DEVANAGARI_CHAR.search(text) is not None


def has_vietnamese(text: str) -> bool:
    """Whether text has a letter only Vietnamese writes (a tone-marked letter such as ỗ, or ơ, ư)."""
    return _VIETNAMESE_CHAR.search(text) is not None


def right_to_left(text: str) -> bool:
    """Whether text reads right to left: it has more letters of right-to-left scripts (Persian,
    Arabic, Hebrew) than of left-to-right ones, so a Persian passage with an English name in it
    still does. Digits and marks count for neither."""
    rtl = ltr = 0
    for c in text:
        kind = unicodedata.bidirectional(c)
        if kind in ('R', 'AL'):
            rtl += 1
        elif kind == 'L':
            ltr += 1
    return rtl > ltr


def tagged(name: str, text: str) -> str:
    """A line of the app called name, as the transcript has it while two apps are captioned:
    'Discord: Hang on.'"""
    return f'{RLM if right_to_left(text) else ""}{name}: {text}'


def untagged(line: str, names: Iterable[str]) -> tuple[str, str]:
    """The app's name and the words of a line that has one of these names in front (see tagged), or
    ('', line) for any other."""
    for name in names:
        front, found, text = line.partition(f'{name}: ')
        if found and front in ('', RLM):
            return name, text
    return '', line


def units(text: str) -> list[str]:
    """text's words: split at spaces, and each Chinese character a word of its own."""
    return spaced(text).split()


def unmarked(text: str) -> str:
    """Spaced text (the Captioner's) without the KEEP_OPEN and KEEP_CLOSE words in it, for another
    language's model to read."""
    if KEEP_OPEN not in text and KEEP_CLOSE not in text:
        return text
    return ' '.join(w for w in text.split(' ') if w not in (KEEP_OPEN, KEEP_CLOSE))


def tight(language: str) -> bool:
    """Whether language (a code such as 'ja') is written with no space around Latin words (TIGHT)."""
    return language in TIGHT


def _gap(a: str, b: str, tight: bool = False) -> str:
    """What goes between word a and word b as people read them: nothing where Chinese runs on,
    a space between a Chinese character and a Latin letter or digit ("看 YouTube 视频") unless
    tight (Japanese: "10月1日"), and between other words."""
    x, y = a[-1], b[:1]
    if not _BOUNDARY.match(x + y, 1):
        return ' '
    if (_CJK_CHAR.match(x) and _LATIN.match(y)) or (_LATIN.match(x) and _CJK_CHAR.match(y)):
        return '' if tight else ' '
    return ''


def joined(words: list[str], tight: bool = False) -> str:
    """The words as people read them: like ' '.join(words), but with no space inside Chinese
    (tight: nor around a Latin word among Japanese, see TIGHT). units(joined(words)) gives the
    same words back."""
    if not words:
        return ''
    out = [words[0]]
    for a, b in pairwise(words):
        out += [_gap(a, b, tight), b]
    return ''.join(out)


def word_starts(words: list[str], tight: bool = False) -> list[int]:
    """Where each word starts in joined(words, tight), in UTF-8 bytes (as Pango counts)."""
    starts, pos = [], 0
    for i, w in enumerate(words):
        if i:
            pos += len(_gap(words[i - 1], w, tight))
        starts.append(pos)
        pos += len(w.encode())
    return starts


def unspaced(text: str, tight: bool = False) -> str:
    """Text from spaced() as people read it, with its line breaks kept (tight: see joined)."""
    if not has_cjk(text):
        return text
    return '\n'.join(joined(line.split(), tight) for line in text.split('\n'))


def unit_spans(text: str) -> list[tuple[int, int]]:
    """Where each of units(text)'s words is in text: [(start, end)], as character offsets."""
    out = []
    for m in re.finditer(r'\S+', text):
        start = m.start()
        for b in _BOUNDARY.finditer(text, m.start() + 1, m.end()):
            out.append((start, b.start()))
            start = b.start()
        out.append((start, m.end()))
    return out


class WordFixes:
    """The user's word list: words the speech model mishears, and how to write them.

    Each fix is (heard, write). heard is what the model writes instead, such as "in video" for
    "Nvidia" (it was never taught some names); every time it says that, write is shown instead.
    Without heard, the fix only spells write the user's way (casing, such as "NVIDIA") wherever
    the model hears it right. The model writes lower-case words, so heard is matched without case,
    and only as whole words. Spelling is applied after punctuation, keeping its marks: "nvidia's."
    shows as "Nvidia's.".
    """

    def __init__(self, fixes: Iterable[tuple[str, str]] = (), marked: Callable[[str], str] | None = None) -> None:
        """fixes: (heard, write) pairs. marked: what heard() writes for a fix, given its write (the words
        spaced, KEEP_OPEN and KEEP_CLOSE words of their own around what is to be kept as typed); without
        it, the words in lower case, as the model writes them, for the spelling to case."""
        self.fixes = []
        swaps, spell = [], {}
        for heard, write in fixes:
            write = ' '.join(str(write).replace(KEEP_OPEN, '').replace(KEEP_CLOSE, '').split())
            heard = ' '.join(str(heard or '').lower().split())
            if not write:
                continue
            self.fixes.append((heard, write))
            words = tuple(units(write))
            spell[tuple(w.lower() for w in words)] = words
            right = ' '.join(units(write.lower()))
            new = marked(write) if marked else right
            # The same words are a fix too when they are to be kept as typed: 台北, which would be 臺北
            if heard and (heard != write.lower() or KEEP_OPEN in new):
                swaps.append((' '.join(units(heard)), right, new))
        swaps.sort(key=lambda s: -len(s[0]))  # "and video card" before "and video"
        self.swaps = [(self.phrase(heard), self.phrase(right), write) for heard, right, write in swaps]
        self.spell = sorted(spell.items(), key=lambda s: -len(s[0]))  # longest phrase first
        self.longest = max((len(k) for k in spell), default=0)

    def __bool__(self) -> bool:
        return bool(self.fixes)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, WordFixes) and self.fixes == other.fixes

    @staticmethod
    def phrase(text: str) -> re.Pattern[str]:
        """A pattern for these words as whole words, with any spaces between them, in any case: the English
        model writes lower case, but a language pack writes Latin words as they are ("OB" in Japanese)."""
        return re.compile(r"(?<![\w'])" + r'\s+'.join(map(re.escape, units(text))) + r"(?![\w'])", re.IGNORECASE)

    def heard(self, raw: str) -> str:
        """The model's raw words with each misheard phrase replaced (still lower case). A phrase
        that is part of the right words already ("studio" in "visual studio" for a fix that writes
        "Visual Studio") is left alone; one written as it was heard, to be kept as typed, only where
        it is marked already."""
        for heard, right, write in self.swaps:
            if heard.search(raw):
                spans = [m.span() for m in (_KEPT if heard == right else right).finditer(raw)]
                # sub() calls the lambda before the loop moves on, so it sees this pass's spans and write
                raw = heard.sub(lambda m: m.group(0) if any(a <= m.start() and m.end() <= b for a, b in spans)  # noqa: B023
                                else write, raw)  # noqa: B023
        return raw

    def spelled(self, words: list[str]) -> list[str]:
        """Punctuated words (a list) with the user's spelling; the same number of words."""
        if not self.spell:
            return words
        out, i = list(words), 0
        cores = [self.core(w) for w in out]
        while i < len(out):
            for key, spelling in self.spell:
                n = len(key)
                if tuple(c[1].lower() for c in cores[i:i + n]) == key:
                    for j in range(n):
                        before, core, after = cores[i + j]
                        if core != spelling[j]:
                            out[i + j] = before + spelling[j] + after
                    i += n
                    break
            else:
                i += 1
        return out

    @staticmethod
    def core(word: str) -> tuple[str, str, str]:
        """(marks before, the word, marks and 's after) of a punctuated word."""
        start, end = 0, len(word)
        while start < end and word[start] in EDGE_MARKS:
            start += 1
        while end > start and word[end - 1] in EDGE_MARKS:
            end -= 1
        core = word[start:end]
        for s in ("'s", "’s"):
            if len(core) > 2 and core.lower().endswith(s):
                return word[:start], core[:-2], core[-2:] + word[end:]
        return word[:start], core, word[end:]


def words_file() -> Path:
    """The word list's file: $XDG_CONFIG_HOME/nowcaption/words.json (next to settings.ini)."""
    base = os.environ.get('XDG_CONFIG_HOME') or os.path.join(os.path.expanduser('~'), '.config')
    return Path(base) / 'nowcaption' / 'words.json'


def load_words(path: str | Path | None = None) -> list[tuple[str, str]]:
    """The saved word list as [(heard, write)]; empty if there is none or it cannot be read."""
    path = Path(path or words_file())
    try:
        data = json.loads(path.read_text())
        return [(str(f.get('heard', '')), str(f['write'])) for f in data.get('fixes', [])
                if isinstance(f, dict) and str(f.get('write', '')).strip()]
    except FileNotFoundError:
        return []
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        LOG.warning('Could not read the word list %s: %s', path, e)
        return []


def save_words(fixes: Iterable[tuple[str, str]], path: str | Path | None = None) -> None:
    """Save the word list, replacing the file in one step so it is never half written."""
    path = Path(path or words_file())
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {'fixes': [{'heard': heard, 'write': write} for heard, write in fixes]}
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n')
    os.replace(tmp, path)
