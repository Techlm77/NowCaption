#!/usr/bin/env python3
"""NowCaption's own Chinese font (1.2.6) and Japanese font (1.2.18): on a system with no font for
Chinese characters, captions showed boxes. desktop/fonts.py adds data/fonts/NowCaptionSansSC.ttf and
NowCaptionSansJP.ttf to fontconfig before GTK lays out text. Checked in fresh processes that see no
system fonts at all (an empty fontconfig setup), with Pango as GTK uses it. Needs PyGObject.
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

# Counts the characters Pango finds no font for, after adding NowCaption's fonts or not (argv[1]).
PROBE = '''
import sys
from nowcaption.desktop import fonts
added = fonts.add_own_fonts() if sys.argv[1] == "add" else []
import gi
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo
layout = Pango.Layout.new(PangoCairo.FontMap.get_default().create_context())
layout.set_font_description(Pango.FontDescription.from_string("Sans 500 24"))
layout.set_text(sys.argv[2], -1)
print(len(added), layout.get_unknown_glyphs_count())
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
        self.assertGreater(self.probe('none')[1], 0, 'with no fonts at all, Chinese shows as boxes')
        added, unknown = self.probe('add')
        self.assertEqual(added, 2)
        self.assertEqual(unknown, 0)

    def test_japanese_has_a_font_even_where_the_system_has_none(self):
        self.assertGreater(self.probe('none', JAPANESE)[1], 0, 'with no fonts at all, Japanese shows as boxes')
        self.assertEqual(self.probe('add', JAPANESE), (2, 0))

    def test_the_font_comes_with_its_licence(self):
        from nowcaption.desktop import fonts
        chinese, japanese = fonts.own_fonts()
        self.assertEqual(chinese, ROOT / 'data' / 'fonts' / 'NowCaptionSansSC.ttf')
        self.assertEqual(japanese, ROOT / 'data' / 'fonts' / 'NowCaptionSansJP.ttf')
        self.assertIn('SIL OPEN FONT LICENSE Version 1.1', (chinese.parent / 'OFL.txt').read_text())


if __name__ == '__main__':
    unittest.main(verbosity=2)
