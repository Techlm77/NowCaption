#!/usr/bin/env python3
"""Vietnamese captions in a font that lacks some of Vietnamese's letters, as Ubuntu's does (Linux Mint
has it too). Pango takes those letters from another font, whose rows are taller, so the rows of one
caption can differ in height. The lower row was cut off along its bottom there (được showed as đươc, and
on Mint the newest words could not be read at all), and Ỗ, Ễ and Ẫ lost their tilde on the top row unless
the row had a letter with a hook in it (the distro lab, 31 Dec 2026).

The captions are drawn for real on the test display, in tests/fixtures/ShortLatin.ttf, so the fonts of the
computer running the tests do not matter. In a process of their own: the font must be there before GTK
lays out any text. No models or audio pipeline are started.
"""
import itertools
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import settings, style
from support.windows import SKIP, nc, shared_app, use_fake_layer_shell

FAMILY = 'ShortLatin'
if nc:  # GTK and a display are there
    from gi.repository import Gdk, Graphene, Gsk, Pango

    from nowcaption.desktop import fonts
    from nowcaption.ui import caption_window
    from nowcaption.words import VIETNAMESE

    SHORT = Path(__file__).resolve().parents[1] / 'fixtures' / f'{FAMILY}.ttf'
    with patch.object(fonts, 'own_fonts', lambda: [SHORT]):
        ADDED = fonts.add_own_fonts()


@unittest.skipIf(nc is None, SKIP)
class MixedRowTests(unittest.TestCase):
    # Ỗ Ễ Ẫ ỵ are the font's own; ạ ả ở ợ and the others come from a taller one. No two rows are alike.
    TOPS = ('ỄNH LÀ MỖI CÁI ẪM', 'ẢNH Ở MỖI', 'xin mai', 'gypjq')
    LOWS = ('giá được người ỵ', 'cả ở ngủ', 'MỖI gypjỵ', 'gypjq', 'mai xa')

    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()
        if not ADDED:
            raise AssertionError('fontconfig could not add the test font')

    def setUp(self):
        for key in ('font', 'size', 'rows', 'position', 'word_effect'):
            self.addCleanup(self.app.settings.set, key, settings.DEFAULTS[key])
        self.app.settings.set('font', FAMILY)
        self.window = None
        self.addCleanup(self.close)

    def close(self):
        if self.window:
            self.window.disconnect_monitors()
            self.window.destroy()
        self.window = self.app.window = None

    def open(self, size=30, rows=2):
        """A new caption box that has shown Vietnamese, with text size px high."""
        self.close()
        self.app.settings.set('size', size)
        self.app.settings.set('rows', rows)
        self.window = self.app.window = w = caption_window.CaptionWindow(self.app)
        w.present()
        self.settle()
        fade = w.fades.get(w.box)
        if fade:  # with animations on, the box fades in: skip to its end, or the pictures are empty
            fade.skip()
        w.show_text('MỖI NGƯỜI')
        self.settle()
        return w

    @staticmethod
    def settle():
        context = nc.GLib.MainContext.default()
        for _ in range(50):
            while context.pending():
                context.iteration(False)

    def show(self, rows):
        """Show exactly these rows."""
        self.window.caption.wrapper = lambda words: list(rows)
        self.window.show_text(' '.join(rows))

    def picture(self):
        """The caption box as GTK draws it, by row: each pixel's four values in turn."""
        w = self.window
        width = w.box.measure(nc.Gtk.Orientation.HORIZONTAL, -1)[1]
        height = w.box.measure(nc.Gtk.Orientation.VERTICAL, width)[1]
        w.box.allocate(width, height, -1, None)
        snap = nc.Gtk.Snapshot()
        w.drawer.snapshot_child(w.box, snap)
        renderer = Gsk.CairoRenderer()
        renderer.realize_for_display(Gdk.Display.get_default())
        try:
            texture = renderer.render_texture(snap.to_node(), Graphene.Rect().init(0, 0, width, height))
        finally:
            renderer.unrealize()
        data, stride = Gdk.TextureDownloader.new(texture).download_bytes()
        pixels = np.frombuffer(data.get_data(), np.uint8).reshape(height, stride)[:, :width * 4].astype(int)
        self.assertGreater(int((pixels[:, ::4] > 200).sum()), 100, 'the picture has no text in it')
        return pixels

    def cut(self):
        """How much of the caption is missing: what a box that did not clip its rows would also show."""
        clipped = self.picture()
        clips = [self.window.caption, *(self.window.lanes.captions if self.window.lanes else ())]
        for widget in clips:
            widget.set_overflow(nc.Gtk.Overflow.VISIBLE)
        whole = self.picture()
        for widget in clips:
            widget.set_overflow(nc.Gtk.Overflow.HIDDEN)
        return int((abs(whole - clipped) > 8).sum())

    def test_the_test_font_has_short_rows_and_borrows_vietnamese_letters(self):
        w = self.open()

        def height(text):
            return w.label.create_pango_layout(text).get_pixel_size()[1]
        self.assertEqual(height('MỖI ỄẪỵ'), height('Ag'))
        self.assertGreater(height('cả'), height('Ag') + 2)

    def test_no_row_is_cut_at_the_top_or_the_bottom(self):
        for size, rows in ((18, 2), (30, 1), (30, 2), (30, 3), (42, 2), (60, 2)):
            w = self.open(size, rows)
            self.assertEqual(w.rows, rows)
            captions = [(low,) for low in self.TOPS + self.LOWS] if rows == 1 else [
                (top, *['cả MỖI'] * (rows - 2), low) for top, low in itertools.product(self.TOPS, self.LOWS)]
            for caption in captions:
                self.show(caption)
                self.assertEqual(w.label.get_text(), '\n'.join(caption))
                self.assertEqual(self.cut(), 0, (size, caption))

    def test_no_row_of_two_apps_is_cut_either(self):
        """Each app's lane has a top and a bottom row of its own (ui/caption_window/lanes.py)."""
        shown = {}
        for size, rows in ((30, 2), (30, 4), (60, 4)):
            w = self.open(size, rows)
            w.set_lanes(('Discord', 'Firefox'))
            w.show_lanes(('MỖI', 'cả'))
            self.settle()
            for lane, caption in enumerate(w.lanes.captions):
                self.assertEqual(caption.rows, rows // 2)
                caption.wrapper = lambda words, lane=lane: list(shown[lane])
            self.assertEqual(w.box.measure(nc.Gtk.Orientation.VERTICAL, -1)[1], w.caption_height())
            for top, low in itertools.product(self.TOPS, self.LOWS):
                shown[0], shown[1] = ((top,), (low,)) if rows == 2 else ((top, low), ('MỖI mai', low))
                w.show_lanes((' '.join(shown[0]) + ' .', ' '.join(shown[1]) + ' .'))
                self.assertEqual([c.label.get_text() for c in w.lanes.captions], ['\n'.join(shown[i]) for i in (0, 1)])
                self.assertEqual(self.cut(), 0, (size, rows, top, low))

    def test_the_room_above_is_enough_for_a_row_without_borrowed_letters(self):
        # next to ả, whose font is taller, Ỗ is inside its row: measured together, it seemed to need no room
        w = self.open()

        def over(text):
            ink, logical = w.label.create_pango_layout(text).get_pixel_extents()
            return logical.y - ink.y
        self.assertGreater(over('MỖI'), over('MỖI cả'))
        self.assertGreaterEqual(w.lift, over('MỖI'))

    def test_a_column_at_the_side_has_no_more_rows_than_fit(self):
        use_fake_layer_shell(self)
        w = self.open()
        self.app.activate_action('position', nc.GLib.Variant('s', 'left'))
        self.assertEqual(w.edge, 'left')
        self.assertGreater(w.rows, 5)
        tallest = w.label.create_pango_layout('\n'.join([VIETNAMESE] * w.rows)).get_size()[1] / Pango.SCALE
        self.assertLessEqual(w.lift + tallest + w.drop, w.dock_span() - 2 * style.PAD_Y)

    def test_a_glide_ends_exactly_where_the_rows_come_to_rest(self):
        # 'xin mai' is a shorter row than the others: the rows glided further than it is high, then jumped back
        gtk = nc.Gtk.Settings.get_default()
        gtk.set_property('gtk-enable-animations', True)
        self.addCleanup(gtk.set_property, 'gtk-enable-animations', False)
        self.app.settings.set('word_effect', 'none')
        for top in self.TOPS:
            w = self.open()
            self.show((top, 'cả ở ngủ'))
            w.caption.wrapper = lambda words, top=top: [top, 'cả ở ngủ', 'giá được']
            w.show_text(f'{top} cả ở ngủ giá được')
            self.assertEqual((w.caption.glide, w.caption.offset), (1.0, 0.0))
            w.caption.update(w.caption.glide_start + style.GLIDE_MS * 1000 - 1)  # its last moment
            self.assertEqual(len(w.label.get_text().splitlines()), 3)
            gliding = self.picture()
            w.caption.update(w.caption.glide_start + style.GLIDE_MS * 1000)
            self.assertEqual((w.label.get_text(), w.caption.offset), ('cả ở ngủ\ngiá được', 0.0))
            top_row = slice(style.PAD_Y + w.lift, None)  # the row on its way out may still show above it
            moved = abs(gliding - self.picture())[top_row]
            self.assertEqual(int((moved > 64).sum()), 0, top)

    def test_the_pieces_of_a_word_with_a_borrowed_letter_land_exactly_on_it(self):
        # The word's box was as high as its first letter's font: MỔN flew in without Ổ's hook, which
        # stands higher in the other font.
        gtk = nc.Gtk.Settings.get_default()
        gtk.set_property('gtk-enable-animations', True)
        self.addCleanup(gtk.set_property, 'gtk-enable-animations', False)
        for effect in ('assemble', 'dissolve', 'rain'):
            self.app.settings.set('word_effect', effect)
            for word in ('MỔN', 'gợn', 'MỖI'):
                w = self.open()
                self.assertEqual(w.caption.effect, effect)
                self.show(('xin mai',))
                w.caption.update(w.caption.glide_start + 10 ** 12)
                w.caption.wrapper = lambda words, word=word: [f'xin mai {word}']
                w.show_text(f'xin mai {word}')
                [began] = w.caption.appeared.values()
                w.caption.update(began + int(style.PIXEL_MS * 0.8 * 1000))
                self.assertTrue(w.caption.drawing, (effect, word))
                landed = self.picture()
                w.caption.update(began + style.PIXEL_MS * 1000 + 50000)
                self.assertEqual(w.caption.drawing, [], (effect, word))
                self.assertLess(int((abs(landed - self.picture()) > 64).sum()), 20, (effect, word))

    def test_other_languages_keep_their_rows(self):
        self.close()
        self.app.settings.set('size', 30)
        self.window = self.app.window = w = caption_window.CaptionWindow(self.app)
        w.present()
        self.settle()
        before = (w.row_height, w.lift, w.drop, w.caption_height(), w.caption.pitch)
        for text in ('Hello there, how are you?', 'Bună ziua, Țară și Ăla', 'Đorđe i ćevapi', 'ÊTRE à Évry, garçon'):
            w.show_text(text)
            self.assertEqual((w.row_height, w.lift, w.drop, w.caption_height(), w.caption.pitch), before, text)
            self.assertFalse(w.caption.mixed)


if __name__ == '__main__':
    unittest.main(verbosity=2)
