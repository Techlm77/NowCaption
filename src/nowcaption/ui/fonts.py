"""The fonts Chinese and Japanese text is drawn in: NowCaption's own first (desktop/fonts.py), then
the chosen font or the desktop's. The font fontconfig picks for Chinese characters differs from
system to system: Korean or Traditional Chinese forms, a full stop in the middle of the line, rows
taller than the ones sized for it (Pop!_OS), narrow ，？： from a Mongolian font (Arch). Japanese gets
its own font, not the Chinese one: that one lacks a third of the characters Japanese uses (ー among
them) and draws the kanji the two share in their Chinese shapes. NowCaption's own fonts have no
Latin letters or digits, so those stay in the font after them."""
from __future__ import annotations

import re

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Pango', '1.0')
from gi.repository import Gtk, Pango

from ..desktop import CHINESE_FAMILY, JAPANESE_FAMILY

JAPANESE = 'ja'
KANA = re.compile('[\u3041-\u30ff]')  # hiragana and katakana, with ー: only Japanese has them
# Characters a font must have to draw the language itself: then a chosen font is kept.
NEEDS = {CHINESE_FAMILY: '国', JAPANESE_FAMILY: 'ー場'}


def desktop_family() -> str:
    """The desktop's own font family, which NowCaption's text uses unless another is chosen."""
    name = Gtk.Settings.get_default().get_property('gtk-font-name') or 'Sans'
    return Pango.FontDescription.from_string(name).get_family() or 'Sans'


def own_family(language: str) -> str:
    """NowCaption's own font for captions in language (a code such as 'ja'): the Japanese one for
    Japanese, the Chinese one for any other text with Chinese characters."""
    return JAPANESE_FAMILY if language == JAPANESE else CHINESE_FAMILY


def line_family(line: str, language: str) -> str:
    """NowCaption's own font for a transcript line with Chinese characters or kana: Japanese when it
    has kana or Japanese is the language spoken now, else Chinese (an older session can be in
    either)."""
    return JAPANESE_FAMILY if KANA.search(line) or language == JAPANESE else CHINESE_FAMILY


def chinese_first(context: Pango.Context, font: str, language: str = '') -> str:
    """The font to put before font (empty: the desktop's) for Chinese or Japanese text in language:
    NowCaption's own (own_family), unless font has that script's characters itself (then '')."""
    family = own_family(language)
    if font.strip():
        want = Pango.FontDescription()
        want.set_family(font)
        loaded = context.load_font(want)
        if loaded and all(loaded.has_char(c) for c in NEEDS[family]):
            return ''
    return family


def chinese_families(family: str = CHINESE_FAMILY) -> str:
    """A Pango family list for Chinese or Japanese text in the desktop's font: NowCaption's own
    (family), then the desktop's. Japanese also falls back on the Chinese font, for an older
    session's Chinese line shown while Japanese is spoken."""
    fallback = f'{CHINESE_FAMILY},' if family == JAPANESE_FAMILY else ''
    return f'{family},{fallback}{desktop_family()}'
