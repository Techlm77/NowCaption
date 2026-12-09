"""The fonts Chinese text is drawn in: NowCaption's own first (desktop/fonts.py), then the chosen
font or the desktop's. The font fontconfig picks for Chinese characters differs from system to
system: Korean or Traditional Chinese forms, a full stop in the middle of the line, rows taller than
the ones sized for it (Pop!_OS), narrow ，？： from a Mongolian font (Arch). NowCaption's own font
has no Latin letters or digits, so those stay in the font after it."""
from __future__ import annotations

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Pango', '1.0')
from gi.repository import Gtk, Pango

from ..desktop import CHINESE_FAMILY


def desktop_family() -> str:
    """The desktop's own font family, which NowCaption's text uses unless another is chosen."""
    name = Gtk.Settings.get_default().get_property('gtk-font-name') or 'Sans'
    return Pango.FontDescription.from_string(name).get_family() or 'Sans'


def chinese_first(context: Pango.Context, font: str) -> str:
    """The font to put before font (empty: the desktop's) for Chinese text: NowCaption's own,
    unless font has Chinese characters itself (then '')."""
    if font.strip():
        want = Pango.FontDescription()
        want.set_family(font)
        loaded = context.load_font(want)
        if loaded and loaded.has_char('国'):
            return ''
    return CHINESE_FAMILY


def chinese_families() -> str:
    """A Pango family list for Chinese text in the desktop's font: NowCaption's own, then it."""
    return f'{CHINESE_FAMILY},{desktop_family()}'
