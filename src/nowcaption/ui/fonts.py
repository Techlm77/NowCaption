"""The fonts Chinese, Japanese and Hindi text is drawn in: NowCaption's own first (desktop/fonts.py),
then the chosen font or the desktop's. The font fontconfig picks for Chinese characters differs from
system to system: Korean or Traditional Chinese forms, a full stop in the middle of the line, rows
taller than the ones sized for it (Pop!_OS), narrow ，？： from a Mongolian font (Arch). Japanese gets
its own font, not the Chinese one: that one lacks a third of the characters Japanese uses (ー among
them) and draws the kanji the two share in their Chinese shapes. Chinese written in Traditional
characters (the captions' choice, engine/chinese_script.py) gets the Traditional font, for the same
reasons. Hindi (Devanagari) gets its own too: some systems have no font for it, and the one
fontconfig finds by itself is often GNU FreeSans, plain and with no medium weight. NowCaption's own
fonts have no Latin letters or digits, so those stay in the font after them."""
from __future__ import annotations

import re

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Pango', '1.0')
from gi.repository import Gtk, Pango

from ..desktop import CHINESE_FAMILY, DEVANAGARI_FAMILY, JAPANESE_FAMILY, TRADITIONAL_FAMILY
from ..engine.chinese_script import SIMPLIFIED
from ..words import has_cjk, has_devanagari

JAPANESE = 'ja'
KANA = re.compile('[\u3041-\u30ff]')  # hiragana and katakana, with ー: only Japanese has them
# Characters a font must have to draw the language itself: then a chosen font is kept.
NEEDS = {CHINESE_FAMILY: '国', TRADITIONAL_FAMILY: '國', JAPANESE_FAMILY: 'ー場', DEVANAGARI_FAMILY: 'कि'}


def desktop_family() -> str:
    """The desktop's own font family, which NowCaption's text uses unless another is chosen."""
    name = Gtk.Settings.get_default().get_property('gtk-font-name') or 'Sans'
    return Pango.FontDescription.from_string(name).get_family() or 'Sans'


def chinese_family(script: str = SIMPLIFIED) -> str:
    """NowCaption's own font for Chinese written in script (the setting chinese_script): the
    Traditional one for Taiwan's or Hong Kong's characters, else the Simplified one."""
    return CHINESE_FAMILY if script == SIMPLIFIED else TRADITIONAL_FAMILY


def own_family(language: str, script: str = SIMPLIFIED) -> str:
    """NowCaption's own font for captions in language (a code such as 'ja'): the Japanese one for
    Japanese, the Chinese one for script (chinese_family) for any other text with Chinese characters."""
    return JAPANESE_FAMILY if language == JAPANESE else chinese_family(script)


def line_family(line: str, language: str, script: str = SIMPLIFIED) -> str:
    """NowCaption's own font for a transcript line with Chinese characters or kana: Japanese when it
    has kana or Japanese is the language spoken now, else Chinese in script (an older session can be
    in either)."""
    return JAPANESE_FAMILY if KANA.search(line) or language == JAPANESE else chinese_family(script)


def chinese_first(context: Pango.Context, font: str, language: str = '', script: str = SIMPLIFIED) -> str:
    """The font to put before font (empty: the desktop's) for Chinese or Japanese text in language:
    NowCaption's own (own_family), unless font has that script's characters itself (then '')."""
    return first_of(context, font, own_family(language, script))


def devanagari_first(context: Pango.Context, font: str) -> str:
    """The same for Hindi (Devanagari) text: NowCaption's Devanagari font, unless font has it."""
    return first_of(context, font, DEVANAGARI_FAMILY)


def first_of(context: Pango.Context, font: str, family: str) -> str:
    """family (one of NowCaption's own) to put before font, or '' when font draws that script itself."""
    if font.strip():
        want = Pango.FontDescription()
        want.set_family(font)
        loaded = context.load_font(want)
        if loaded and all(loaded.has_char(c) for c in NEEDS[family]):
            return ''
    return family


def chinese_families(family: str = CHINESE_FAMILY) -> str:
    """A Pango family list for Chinese, Japanese or Hindi text in the desktop's font: NowCaption's own
    (family), then the desktop's. Japanese and Traditional Chinese also fall back on the Simplified
    font, and Simplified on the Traditional one, for an older session's line in the other (or a
    word in the word list): each has characters the other lacks."""
    fallback = {JAPANESE_FAMILY: f'{CHINESE_FAMILY},', TRADITIONAL_FAMILY: f'{CHINESE_FAMILY},',
                CHINESE_FAMILY: f'{TRADITIONAL_FAMILY},'}.get(family, '')
    return f'{family},{fallback}{desktop_family()}'


def own_families(text: str, language: str, script: str = SIMPLIFIED) -> str:
    """The Pango family list for text in one of NowCaption's own fonts, as the captions have it:
    Chinese (in script) or Japanese for text with Chinese characters or kana (line_family),
    Devanagari for Hindi's script; '' for any other text."""
    if has_cjk(text):
        return chinese_families(line_family(text, language, script))
    if has_devanagari(text):
        return chinese_families(DEVANAGARI_FAMILY)
    return ''
