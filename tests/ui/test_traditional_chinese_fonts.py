#!/usr/bin/env python3
"""Chinese written in Traditional characters (More options' Write Chinese in) is drawn in NowCaption Sans
TC everywhere Chinese text is shown: the file subtitles' preview and the teleprompter take their font
lists from ui/fonts.py, as the captions and the transcript do. Simplified, Japanese and Hindi keep the
fonts they had. On the test display; no models or audio.
"""
import unittest

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from support.windows import SKIP, nc

if nc:  # GTK and a display are there
    from nowcaption.desktop import CHINESE_FAMILY, DEVANAGARI_FAMILY, JAPANESE_FAMILY, TRADITIONAL_FAMILY
    from nowcaption.ui import fonts
    from nowcaption.ui.prompter_view import ScriptView


@unittest.skipIf(nc is None, SKIP)
class FamilyTests(unittest.TestCase):
    def families(self, text, language, script):
        return fonts.own_families(text, language, script).split(',')

    def test_traditional_chinese_gets_its_own_font_then_the_simplified_one(self):
        for script in ('taiwan', 'hong-kong'):
            self.assertEqual(self.families('這個軟體的資訊', 'zh', script)[:2], [TRADITIONAL_FAMILY, CHINESE_FAMILY])
            self.assertEqual(fonts.own_family('zh', script), TRADITIONAL_FAMILY)

    def test_simplified_japanese_and_hindi_keep_their_fonts(self):
        self.assertEqual(self.families('这个软件的信息', 'zh', 'simplified')[:2], [CHINESE_FAMILY, TRADITIONAL_FAMILY])
        self.assertEqual(self.families('ゲームの売り場', 'zh', 'taiwan')[:2], [JAPANESE_FAMILY, CHINESE_FAMILY])
        self.assertEqual(self.families('会社', 'ja', 'taiwan')[0], JAPANESE_FAMILY)
        self.assertEqual(self.families('मैं ठीक हूँ', 'hi', 'taiwan')[0], DEVANAGARI_FAMILY)
        self.assertEqual(fonts.own_families('Hello there', 'en', 'taiwan'), '')
        self.assertEqual(fonts.own_family('zh'), CHINESE_FAMILY, 'Simplified by default')

    def test_the_teleprompter_draws_a_traditional_script_in_it(self):
        view = ScriptView(lambda offset: None)
        view.set_script('這個軟體的資訊很重要。', 'zh', '', 'taiwan')
        self.assertEqual(view.look.get_property('family').split(',')[0], TRADITIONAL_FAMILY)
        view.set_script('这个软件的信息很重要。', 'zh')
        self.assertEqual(view.look.get_property('family').split(',')[0], CHINESE_FAMILY)


if __name__ == '__main__':
    unittest.main(verbosity=2)
