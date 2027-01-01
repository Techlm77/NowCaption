#!/usr/bin/env python3
"""NowCaption's own Chinese font (1.2.6), Japanese font (1.2.18) and Devanagari font (1.2.27), and the
Traditional Chinese one: on a system with no font for Chinese characters, captions showed boxes, and
Debian and openSUSE have none for Hindi. desktop/fonts.py adds data/fonts/NowCaptionSansSC.ttf,
NowCaptionSansJP.ttf, NowCaptionSansDevanagari.ttf and the rest of its FONTS to fontconfig before GTK lays
out text. Checked in fresh processes that see no system fonts at all (an empty fontconfig setup), with
Pango as GTK uses it. Needs PyGObject.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from support.gtk import SKIP, nc

ROOT = Path(__file__).resolve().parents[2]
TEXT = '所以，一个人的健康状况啊、收入啊。你 满意吗？'  # a space between characters too (1.2.6 lab)
# ー and 場, 働, 円 are among the third of Japanese's characters the Chinese font lacks.
JAPANESE = 'ゲームの売り場で働いています。コーヒーは五百円です！ 本当？'
# Conjuncts (द्ध, क्ष, त्र), the repha of र्, vowel signs above and below, a nukta, chandrabindu, the danda
# (commas and question marks are the desktop font's, which these fresh processes do not have).
HINDI = 'मैं ठीक हूँ धन्यवाद। क्षमा करें यह शुद्ध त्रुटि है। कर्म और ज़िंदगी कृपया।'
# Taiwan's and Hong Kong's characters and words, as engine/chinese_script.py writes them (綫 and 衞 are Hong Kong's)
TRADITIONAL = '這個軟體的資訊很重要，我的頭髮乾了嗎？「後來」他們說：綫、衞、裏。'

# Counts the characters Pango finds no font for, after adding NowCaption's fonts, its Simplified Chinese
# one alone, or none (argv[1]).
PROBE = '''
import sys
from nowcaption.desktop import fonts
if sys.argv[1] == "sc":
    fonts.FONTS = ("NowCaptionSansSC.ttf",)
added = fonts.add_own_fonts() if sys.argv[1] in ("add", "sc") else []
import gi
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo
layout = Pango.Layout.new(PangoCairo.FontMap.get_default().create_context())
layout.set_font_description(Pango.FontDescription.from_string("Sans 500 24"))
layout.set_text(sys.argv[2], -1)
print(len(added), layout.get_unknown_glyphs_count())
'''

# The shapes Pango makes of argv[1] with only NowCaption's fonts: the glyphs it gives the text, the
# family it draws क in, and how many of 'Aa0' have no font. The layout is kept while its runs are read
# (they belong to it), and the family comes from the fontset: PyGObject 3.50 (Debian 13) and Ubuntu
# 24.04's crash reading a run's font through item.analysis.
SHAPE = '''
import sys
from nowcaption.desktop import fonts
fonts.add_own_fonts()
import gi
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo
context = PangoCairo.FontMap.get_default().create_context()
description = Pango.FontDescription.from_string("Sans 500 24")
def layout(text):
    lay = Pango.Layout.new(context)
    lay.set_font_description(description)
    lay.set_text(text, -1)
    return lay
shaped = layout(sys.argv[1])
glyphs, it = [], shaped.get_iter()
while True:
    run = it.get_run_readonly()
    if run:
        glyphs.append(run.glyphs.num_glyphs)
    if not it.next_run():
        break
print(" ".join(map(str, glyphs)))
fontset = context.load_fontset(description, Pango.Language.from_string("hi"))
print(fontset.get_font(ord("\u0915")).describe().get_family())
print(layout("Aa0").get_unknown_glyphs_count())
'''


@unittest.skipIf(nc is None, SKIP)
class OwnFontTests(unittest.TestCase):
    def probe(self, mode, text=TEXT):
        with tempfile.TemporaryDirectory() as tmp:
            conf = Path(tmp) / 'fonts.conf'
            conf.write_text(f'<?xml version="1.0"?>\n<fontconfig><cachedir>{tmp}/cache</cachedir></fontconfig>\n')
            env = dict(os.environ, FONTCONFIG_FILE=str(conf), PYTHONPATH=str(ROOT / 'src'))
            env.pop('NOWCAPTION_MODELS', None)
            out = subprocess.run([sys.executable, '-c', PROBE, mode, text], env=env, capture_output=True, text=True,
                                 timeout=60, check=True).stdout.split()
        return int(out[0]), int(out[1])

    def test_chinese_has_a_font_even_where_the_system_has_none(self):
        from nowcaption.desktop import fonts
        self.assertGreater(self.probe('none')[1], 0, 'with no fonts at all, Chinese shows as boxes')
        added, unknown = self.probe('add')
        self.assertEqual(added, len(fonts.FONTS))
        self.assertEqual(unknown, 0)

    def test_japanese_has_a_font_even_where_the_system_has_none(self):
        from nowcaption.desktop import fonts
        self.assertGreater(self.probe('none', JAPANESE)[1], 0, 'with no fonts at all, Japanese shows as boxes')
        self.assertEqual(self.probe('add', JAPANESE), (len(fonts.FONTS), 0))

    def test_hindi_has_a_font_even_where_the_system_has_none(self):
        from nowcaption.desktop import fonts
        self.assertGreater(self.probe('none', HINDI)[1], 0, 'with no fonts at all, Hindi shows as boxes')
        self.assertEqual(self.probe('add', HINDI), (len(fonts.FONTS), 0))

    def test_traditional_chinese_has_a_font_that_the_simplified_one_is_not(self):
        from nowcaption.desktop import fonts
        added, unknown = self.probe('sc', TRADITIONAL)
        self.assertEqual(added, 1)
        self.assertGreater(unknown, 10, 'the Simplified font lacks most of Traditional Chinese')
        self.assertEqual(self.probe('add', TRADITIONAL), (len(fonts.FONTS), 0))

    def test_the_devanagari_font_joins_conjuncts_and_leaves_latin_to_the_desktop_font(self):
        # With no other fonts, क्ष (three characters) becomes one shape and द्ध a stacked one: the
        # font kept its conjunct rules. Latin letters and digits are not in it (they stay in the
        # desktop's font), so here they have no font.
        glyphs, family, latin = self.shape('क्ष द्ध')
        self.assertEqual(family, 'NowCaption Sans Devanagari')
        self.assertEqual(sum(glyphs), 3, 'seven characters: क्ष, the space and द्ध, one shape each')
        self.assertEqual(latin, 3)

    def shape(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            conf = Path(tmp) / 'fonts.conf'
            conf.write_text(f'<?xml version="1.0"?>\n<fontconfig><cachedir>{tmp}/cache</cachedir></fontconfig>\n')
            env = dict(os.environ, FONTCONFIG_FILE=str(conf), PYTHONPATH=str(ROOT / 'src'))
            env.pop('NOWCAPTION_MODELS', None)
            out = subprocess.run([sys.executable, '-c', SHAPE, text], env=env, capture_output=True, text=True,
                                 timeout=60, check=True).stdout.split('\n')
        return [int(n) for n in out[0].split()], out[1], int(out[2])

    def test_the_font_comes_with_its_licence(self):
        from nowcaption.desktop import fonts
        found = fonts.own_fonts()
        self.assertEqual(found, [ROOT / 'data' / 'fonts' / name for name in fonts.FONTS])
        self.assertEqual({path.name for path in (ROOT / 'data' / 'fonts').glob('*.ttf')}, set(fonts.FONTS))
        for name in ('NowCaptionSansSC.ttf', 'NowCaptionSansJP.ttf', 'NowCaptionSansDevanagari.ttf'):
            self.assertIn(name, fonts.FONTS)
        self.assertIn('NowCaptionSansTC.ttf', fonts.FONTS)
        licence = (found[0].parent / 'OFL.txt').read_text()
        self.assertIn('SIL OPEN FONT LICENSE Version 1.1', licence)
        self.assertIn('Copyright 2022 The Noto Project Authors', licence)  # the Devanagari font's


if __name__ == '__main__':
    unittest.main(verbosity=2)
