#!/usr/bin/env python3
"""How tall windows open: within their screen, and clear of captions that float at its bottom (on a
1366x768 screen they covered the teleprompter's Start reading button, seen in 1.2.23)."""
import unittest
from types import SimpleNamespace as NS

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from support.windows import SKIP, nc

if nc:  # GTK and a display are there
    from nowcaption.style import BOTTOM_GAP
    from nowcaption.ui import screen_fit


@unittest.skipIf(nc is None, SKIP)
class ScreenFitTests(unittest.TestCase):
    def height(self, screen, wanted=680, clear=0):
        """The height a window opens with on a screen this tall."""
        window = nc.Gtk.Window()
        self.addCleanup(window.destroy)
        screen_fit.fit(window, NS(get_geometry=lambda: NS(height=screen)), wanted, clear)
        return window.get_property('default-height')

    def test_a_window_keeps_its_height_where_there_is_room(self):
        self.assertEqual(self.height(1080), 680)
        self.assertEqual(self.height(1080, clear=180), 680, 'captions there are under it already')
        self.assertEqual(self.height(2160, clear=300), 680)

    def test_a_short_screen_makes_it_shorter(self):
        self.assertEqual(self.height(768), int(768 * screen_fit.SCREEN_SHARE))
        self.assertEqual(self.height(768, clear=180), 768 - 2 * 180)
        self.assertEqual(self.height(600, clear=180), screen_fit.LEAST, 'but not uselessly short')

    def room(self, **settings):
        settings = {'position': 'floating', 'y': -1, **settings}
        return screen_fit.captions_room(NS(window=NS(box_height=lambda: 90), settings=settings))

    def test_captions_take_room_only_where_they_start(self):
        self.assertEqual(self.room(), 90 + BOTTOM_GAP)
        self.assertEqual(self.room(y=40), 0, 'the user put them elsewhere')
        self.assertEqual(self.room(position='bottom'), 0, 'docked, windows make room by themselves')
        self.assertEqual(screen_fit.captions_room(NS(window=None, settings={})), 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
