#!/usr/bin/env python3
"""Japanese captions (1.2.18) in the caption window built for real on the test display: drawn in
NowCaption's own Japanese font, and in the Chinese one again when Chinese is spoken next. In a
process of their own, with one caption box as the app has: after another box had drawn Chinese in
the same process, the label's font sometimes stayed as it was when Chinese came back. No models or
audio pipeline are started.
"""
import time
import unittest

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from support.windows import SKIP, nc, shared_app

if nc:  # GTK and a display are there
    from nowcaption import words
    from nowcaption.desktop import CHINESE_FAMILY, JAPANESE_FAMILY
    from nowcaption.ui import caption_window


@unittest.skipIf(nc is None, SKIP)
class JapaneseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def setUp(self):
        self.window = caption_window.CaptionWindow(self.app)
        self.app.window = self.window
        self.addCleanup(setattr, self.app, 'window', None)
        self.addCleanup(self.window.destroy)
        self.addCleanup(self.window.disconnect_monitors)

    @staticmethod
    def runs(layout):
        """The font family of each run of layout's text, with the run's text."""
        text, found, it = layout.get_text().encode(), [], layout.get_iter()
        while True:
            run = it.get_run_readonly()
            if run:
                item = run.item
                found.append((item.analysis.font.describe().get_family(),
                              text[item.offset:item.offset + item.length].decode()))
            if not it.next_run():
                return found

    def test_japanese_is_drawn_in_its_own_font_and_chinese_again_after(self):
        # 1.2.18: the Chinese font lacks a third of Japanese's characters (ー, 場, 働, 円 among
        # them) and draws the kanji the two share in their Chinese shapes.
        w = self.window
        self.addCleanup(self.app.settings.set, 'language', 'en')
        w.present()

        def families(text, family):
            # the new font reaches the label a frame after the text: wait for every run to have it
            w.show_text(' '.join(words.units(text * 3)))
            end = time.monotonic() + 5
            while time.monotonic() < end and {f for f, t in self.runs(w.label.get_layout())
                                              if words.has_cjk(t)} != {family}:
                nc.GLib.MainContext.default().iteration(False)
                time.sleep(0.005)
            return [(f, t) for f, t in self.runs(w.label.get_layout()) if words.has_cjk(t)]

        self.app.settings.set('language', 'zh')  # a Chinese session first, as one switching to Japanese has
        families('所以一个人的健康状况啊、收入啊。', CHINESE_FAMILY)
        self.app.settings.set('language', 'ja')
        japanese = families('ゲームの売り場で働いています。コーヒーは五百円です！', JAPANESE_FAMILY)
        self.assertTrue(japanese)
        for family, text in japanese:
            self.assertEqual(family, JAPANESE_FAMILY, text)
        self.assertFalse(w.missing_glyphs('ゲームの売り場で働いています。'), 'NowCaption brings a Japanese font')
        self.app.settings.set('language', 'zh')
        for family, text in families('所以一个人的健康状况啊、收入啊。', CHINESE_FAMILY):
            self.assertEqual(family, CHINESE_FAMILY, text)


if __name__ == '__main__':
    unittest.main(verbosity=2)
