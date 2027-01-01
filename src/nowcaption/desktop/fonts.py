"""NowCaption's own fonts: two Chinese ones (Simplified and Traditional), a Japanese one and a Devanagari
one (Hindi), for systems that have no font for those scripts.

Many systems install none (Arch, for one), and Chinese captions then show as boxes; the ones
systems have differ (Korean or Traditional Chinese forms, a full stop in the middle of the line,
taller rows). NowCaption brings NowCaptionSansSC.ttf (Noto Sans SC cut down to the characters
Chinese captions need; see tools/make-chinese-font.py and OFL.txt beside it) and adds it to
fontconfig's application fonts for this process only, before GTK lays out any text. The caption
box and the transcript put it first for Chinese text (CHINESE_FAMILY, ui/fonts.py); nothing is
installed on the system. Japanese captions get NowCaptionSansJP.ttf the same way (Noto Sans JP cut
down, tools/make-japanese-font.py; JAPANESE_FAMILY): the Chinese font lacks a third of the
characters Japanese uses, ー among them, and draws the kanji it shares in their Chinese shapes.
Hindi captions get NowCaptionSansDevanagari.ttf (Noto Sans Devanagari cut down,
tools/make-devanagari-font.py; DEVANAGARI_FAMILY): Debian and openSUSE install no font with
Devanagari, and where fontconfig finds one by itself it is often GNU FreeSans, with no medium weight.
Chinese written in Traditional characters (engine/chinese_script.py) gets NowCaptionSansTC.ttf (Noto
Sans TC cut down, tools/make-chinese-font.py --traditional; TRADITIONAL_FAMILY): the Simplified font
lacks most of its characters and draws the ones they share in their Simplified shapes.

Uses nothing else in NowCaption. fontconfig is the system's (the Flatpak runtime's, or the host's
for the AppImage, which leaves fontconfig out on purpose), loaded with ctypes as Pango loads it.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import logging
import os
from pathlib import Path

LOG = logging.getLogger(__name__)

FONTS = ('NowCaptionSansSC.ttf', 'NowCaptionSansJP.ttf', 'NowCaptionSansDevanagari.ttf', 'NowCaptionSansTC.ttf')
CHINESE_FAMILY = 'NowCaption Sans SC'  # NowCaptionSansSC.ttf's family
TRADITIONAL_FAMILY = 'NowCaption Sans TC'  # NowCaptionSansTC.ttf's family: Chinese in Traditional characters
JAPANESE_FAMILY = 'NowCaption Sans JP'  # NowCaptionSansJP.ttf's family
DEVANAGARI_FAMILY = 'NowCaption Sans Devanagari'  # NowCaptionSansDevanagari.ttf's family


def font_dirs() -> tuple[Path, ...]:
    """Where NowCaption's fonts are: next to the models of the AppImage ($NOWCAPTION_MODELS), data/fonts
    in a checkout (before an installed copy, so a checkout runs with its own), or in the Flatpak's or
    the system's install."""
    dirs = []
    models = os.environ.get('NOWCAPTION_MODELS')
    if models:
        dirs.append(Path(models).parent / 'fonts')
    dirs += [Path(__file__).resolve().parents[3] / 'data' / 'fonts', Path('/app/share/nowcaption/fonts'),
             Path('/usr/local/share/nowcaption/fonts'), Path('/usr/share/nowcaption/fonts')]
    return tuple(dirs)


def own_fonts() -> list[Path]:
    """NowCaption's font files, each from the first folder that has it."""
    found = []
    for name in FONTS:
        path = next((d / name for d in font_dirs() if (d / name).is_file()), None)
        if path:
            found.append(path)
        else:
            LOG.warning('NowCaption\'s font %s is missing', name)
    return found


def add_own_fonts() -> list[Path]:
    """Add NowCaption's fonts to fontconfig for this process; the ones added. Call it before GTK
    lays out text: Pango keeps the fonts it found for a style once it has used it."""
    fonts = own_fonts()
    if not fonts:
        return []
    try:
        lib = ctypes.CDLL(ctypes.util.find_library('fontconfig') or 'libfontconfig.so.1')
        add = lib.FcConfigAppFontAddFile
        add.argtypes, add.restype = [ctypes.c_void_p, ctypes.c_char_p], ctypes.c_int
    except (OSError, AttributeError) as e:
        LOG.warning('Could not add NowCaption\'s fonts: no fontconfig (%s)', e)
        return []
    added = []
    for path in fonts:
        if add(None, os.fsencode(path)):  # None: the current configuration, which Pango uses
            added.append(path)
        else:
            LOG.warning('fontconfig could not add %s', path)
    return added
