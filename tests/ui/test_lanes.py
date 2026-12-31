#!/usr/bin/env python3
"""Two apps in the caption box, each on a lane of its own (ui/caption_window/lanes.py): the names
beside the rows, the box's size, a quiet app's lane going, what a screen reader is told, and the box
exactly as it was for one source. On the test display; no models or audio pipeline are started.
"""
import gc
import time
import unittest
import weakref
from unittest.mock import patch

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import style
from support.windows import SKIP, nc, shared_app, use_fake_layer_shell

if nc:  # GTK and a display are there
    from nowcaption import settings
    from nowcaption.ui import caption_window
    from nowcaption.ui.caption_text import CaptionText
    from nowcaption.ui.caption_window import lanes
    from nowcaption.ui.caption_window import window as window_module
    from nowcaption.ui.caption_window.stylesheet import caption_css

NAMES = ('Discord', 'Firefox')
FRIEND = 'I told him we should wait for the others. So are we going tonight or not?'
GAME = 'The bridge is out. You will have to go around by the old mill, and be quick about it.'


class LanesCase(unittest.TestCase):
    """A caption box shown on the test display, with the settings these tests change put back."""

    ROWS = 4

    def setUp(self):
        self.app = shared_app()
        for key in ('rows', 'size', 'width', 'position', 'dock_rows', 'dock_width'):
            self.addCleanup(self.app.settings.set, key, settings.DEFAULTS[key])
        self.app.settings.set('rows', self.ROWS)
        self.app.settings.set('width', 900)
        self.window = caption_window.CaptionWindow(self.app)
        self.app.window = self.window
        self.addCleanup(setattr, self.app, 'window', None)
        self.addCleanup(self.window.destroy)
        self.addCleanup(self.window.disconnect_monitors)
        self.window.present()
        self.settle()

    def settle(self, seconds=0.2):
        context, end = nc.GLib.MainContext.default(), time.monotonic() + seconds
        while time.monotonic() < end:
            while context.pending():
                context.iteration(False)
            time.sleep(0.005)

    def two(self, *texts):
        self.window.set_lanes(NAMES)
        if texts:
            self.window.show_lanes(texts)
        self.settle()
        return self.window.lanes

    def bounds(self, widget):
        """widget's (x, y, width, height) in the caption box."""
        ok, box = widget.compute_bounds(self.window.box)
        self.assertTrue(ok)
        return box.get_x(), box.get_y(), box.get_width(), box.get_height()

    def shown(self):
        """The lanes on screen, by name."""
        rows = self.window.lanes
        return [name for name, label, text in zip(rows.names, rows.labels, rows.captions)
                if label.get_mapped() and text.get_mapped()]


@unittest.skipIf(nc is None, SKIP)
class LaneRowsTests(LanesCase):
    def test_each_app_has_its_name_beside_its_own_rows(self):
        rows = self.two(FRIEND, GAME)
        self.assertEqual(self.shown(), ['Discord', 'Firefox'])
        self.assertEqual([label.get_text() for label in rows.labels], list(NAMES))
        self.assertIn('going tonight', rows.captions[0].label.get_text())
        self.assertNotIn('bridge', rows.captions[0].label.get_text())
        self.assertIn('old mill', rows.captions[1].label.get_text())
        names, texts = [self.bounds(w) for w in rows.labels], [self.bounds(w) for w in rows.captions]
        self.assertLess(names[0][0] + names[0][2], texts[0][0])  # beside
        self.assertEqual(texts[0][0], texts[1][0])  # lined up
        self.assertLessEqual(texts[0][1] + texts[0][3], texts[1][1])  # one under the other
        self.assertLessEqual(texts[1][1] + texts[1][3], self.window.box.get_height() - style.PAD_Y)
        self.assertEqual([c.rows for c in rows.captions], [2, 2])

    def test_a_name_is_told_by_its_words_and_a_colour_that_is_only_extra(self):
        rows = self.two(FRIEND, GAME)
        colours = [label.get_color().to_string() for label in rows.labels]
        self.assertEqual(len(set(colours)), 2)
        self.assertEqual(rows.captions[0].label.get_color().to_string(), rows.captions[1].label.get_color().to_string())

    def test_a_screen_reader_hears_the_app_first(self):
        rows = self.two(FRIEND, 'Go now.')
        self.assertEqual(rows.spoken(1), 'Firefox: Go now.')
        self.assertTrue(rows.spoken(0).startswith('Discord: '))
        for lane, (label, caption) in enumerate(zip(rows.labels, rows.captions)):
            self.assertEqual(caption.get_accessible_role(), nc.Gtk.AccessibleRole.STATUS)
            self.assertTrue(nc.Gtk.test_accessible_has_property(caption, nc.Gtk.AccessibleProperty.LABEL), lane)
            # The name plate is not said twice, nor the rows' label at all: it has the words without the name
            for widget in (label, caption.label):
                self.assertEqual(widget.get_accessible_role(), nc.Gtk.AccessibleRole.PRESENTATION)
        given = []
        with patch.object(CaptionText, 'update_property',
                          lambda caption, properties, values: given.append((caption, properties, values))):
            self.window.show_lanes((FRIEND, 'Go now. Quick.'))
        self.assertEqual(given, [(rows.captions[1], [nc.Gtk.AccessibleProperty.LABEL], ['Firefox: Go now. Quick.'])])

    def redrawn(self, change):
        """The lanes whose rows change() wrapped again, and what it told a screen reader about each."""
        rows, wrapped, told, show = self.window.lanes, [], {}, CaptionText.show

        def noted(caption, *args, **kwargs):
            if caption in rows.captions:
                wrapped.append(rows.captions.index(caption))
            show(caption, *args, **kwargs)

        def update_property(caption, properties, values):
            told.setdefault(rows.captions.index(caption), []).extend(values)
        with patch.object(CaptionText, 'show', noted), patch.object(CaptionText, 'update_property', update_property):
            change()
        return wrapped, told

    def test_only_the_lane_that_changed_is_wrapped_and_read_out_again(self):
        rows = self.two(FRIEND, 'Go now.')
        said = rows.spoken(0)
        self.assertEqual(self.redrawn(lambda: self.window.show_lanes((FRIEND, 'Go now. Quick.'))),
                         ([1], {1: ['Firefox: Go now. Quick.']}))
        self.assertEqual(self.redrawn(lambda: self.window.show_lanes((FRIEND, 'Go now. Quick.'))), ([], {}))
        self.assertEqual(self.redrawn(lambda: self.window.show_status('Falling behind', seconds=4)), ([], {}))
        self.assertEqual((rows.spoken(0), self.shown()), (said, ['Discord', 'Firefox']))
        self.assertEqual(self.redrawn(lambda: self.window.name_lanes(('Discord Canary', 'Firefox')))[1],
                         {0: [said.replace('Discord', 'Discord Canary')]})

    def test_a_lane_that_comes_back_does_not_have_the_other_read_out_again(self):
        self.two(FRIEND, '')
        self.assertEqual(self.redrawn(lambda: self.window.show_lanes((FRIEND, 'Go now.'))),
                         ([1], {1: ['Firefox: Go now.']}))  # though Discord now has half the rows

    def test_a_new_width_wraps_both_lanes_again_though_no_one_speaks(self):
        rows = self.two(FRIEND, GAME)
        before = [list(caption.lines) for caption in rows.captions]
        self.app.settings.set('width', 500)
        self.window.restyle()
        self.settle()
        for lane, text in enumerate((FRIEND, GAME)):
            self.assertGreater(len(rows.captions[lane].lines), len(before[lane]))
            self.assertEqual(' '.join(rows.captions[lane].lines), text)
        self.window.lanes.set_tight(True)  # and so does a language that is wrapped another way
        self.assertEqual(self.redrawn(lambda: rows.show(''))[0], [0, 1])

    def test_a_new_text_size_tells_a_screen_reader_the_rows_it_wrapped(self):
        """GTK applies the new size after restyle(), so the words on each row change once more then."""
        rows = self.two(f'{FRIEND} {GAME}', f'{GAME} {FRIEND}')
        before = [rows.spoken(lane) for lane in (0, 1)]
        self.app.settings.set('size', 60)

        def restyle():
            self.window.restyle()
            self.settle()
        told = self.redrawn(restyle)[1]
        for lane in (0, 1):
            self.assertNotEqual(rows.spoken(lane), before[lane])
            self.assertEqual(told[lane][-1], rows.spoken(lane))

    def font_px(self, label):
        """The size of label's text as GTK draws it."""
        return label.get_pango_context().get_font_description().get_size() / lanes.Pango.SCALE

    def test_a_name_is_three_quarters_of_the_texts_size_and_never_under_14_px(self):
        rows = self.two(FRIEND, GAME)
        for px, name in ((60, 45), (40, 30), (style.SIZES[0], 14)):
            with self.subTest(px=px):
                self.app.settings.set('size', px)
                self.window.restyle()
                self.settle()
                self.assertEqual([self.font_px(label) for label in rows.labels], [name, name])
        for share in (0.75, 0.55, 0.1):
            with self.subTest(share=share), patch.object(lanes, 'NAME_SIZE', share):
                for px in (8, *style.SIZES):
                    self.assertIn(f'font-size: {max(14, round(px * share))}px', lanes.lanes_css(px))

    def test_the_names_size_is_one_number(self):
        self.app.settings.set('size', 40)
        rows = self.two(FRIEND, GAME)
        for size in (lanes.NAME_SIZE, 0.55, 1.0):
            with self.subTest(size=size), patch.object(lanes, 'NAME_SIZE', size):
                self.window.restyle()
                self.settle()
                self.assertEqual(self.font_px(rows.labels[0]), round(40 * size))
                self.assertEqual(self.window.box.get_height(), self.window.box_height())
                names, texts = [self.bounds(w) for w in rows.labels], [self.bounds(w) for w in rows.captions]
                for name, text in zip(names, texts):
                    self.assertGreaterEqual(name[1], text[1] - 1)
                    self.assertLessEqual(name[1] + name[3], text[1] + text[3] + 1)

    def test_the_box_keeps_its_size_as_lanes_come_and_go(self):
        self.window.set_lanes(NAMES)
        self.settle()
        height = self.window.box.get_height()
        self.assertEqual(height, self.window.box_height())
        for texts in ((FRIEND, ''), (FRIEND, GAME), ('', GAME)):
            self.window.show_lanes(texts)
            self.settle()
            self.assertEqual(self.window.box.get_height(), height)

    def test_an_app_that_has_said_nothing_takes_no_space(self):
        rows = self.two(FRIEND, '')
        self.assertEqual(self.shown(), ['Discord'])
        self.assertEqual(rows.captions[0].rows, 4)

    def test_a_lane_that_goes_quiet_gives_its_rows_to_the_other(self):
        with patch.object(lanes, 'QUIET_MS', 300):
            rows = self.two(FRIEND, GAME)
            self.assertEqual(self.shown(), ['Discord', 'Firefox'])
            for i in range(6):
                self.window.show_lanes((FRIEND, f'{GAME} {i}'))
                self.settle(0.1)
            self.assertEqual(self.shown(), ['Firefox'])
            self.assertEqual(rows.captions[1].rows, 4)
            self.settle(0.5)
            self.assertEqual(self.shown(), ['Firefox'], 'the newest words stay')
            self.window.show_lanes((FRIEND + ' Hello?', GAME + ' 5'))
            self.settle(0.05)
            self.assertIn('Discord', self.shown())
            self.assertEqual(rows.labels[0].compute_bounds(rows)[1].get_y() < rows.row_height, True, 'in its old place')

    def test_one_row_becomes_two(self):
        self.app.settings.set('rows', 1)
        rows = self.two(FRIEND, GAME)
        self.assertEqual((self.window.rows, [c.rows for c in rows.captions]), (2, [1, 1]))
        self.window.set_lanes(None)
        self.assertEqual(self.window.rows, 1)
        self.assertEqual(self.app.settings.get('rows'), 1)

    def test_a_long_name_leaves_room_for_the_words(self):
        self.app.settings.set('size', 60)
        self.window.set_lanes(('An extraordinarily long name for an app', 'Firefox'))
        self.window.show_lanes((FRIEND, GAME))
        self.settle()
        rows = self.window.lanes
        self.assertLessEqual(self.bounds(rows.labels[0])[2], 0.25 * 900)
        self.assertEqual(rows.labels[0].get_tooltip_text(), 'An extraordinarily long name for an app')
        self.assertGreater(self.bounds(rows.captions[0])[2], 0.6 * 900)

    def test_right_to_left_captions_have_the_name_on_the_right(self):
        rows = self.two('שלום, אנחנו יוצאים הערב או לא?', GAME)
        self.assertGreater(self.bounds(rows.labels[0])[0], self.bounds(rows.captions[0])[0])
        self.assertLess(self.bounds(rows.labels[1])[0], self.bounds(rows.captions[1])[0])

    def test_a_new_text_size_and_name_measure_again(self):
        rows = self.two(FRIEND, GAME)
        before = self.bounds(rows.captions[0])[0]
        self.app.settings.set('size', 50)
        self.window.restyle()
        self.settle()
        self.assertGreater(self.bounds(rows.captions[0])[0], before)
        self.assertEqual(rows.captions[0].row_height, self.window.row_height)
        self.assertEqual(self.window.box.get_height(), self.window.box_height())
        self.window.name_lanes(('Discord Canary', 'Firefox'))
        self.settle()
        self.assertEqual(rows.labels[0].get_text(), 'Discord Canary')
        self.assertTrue(rows.spoken(0).startswith('Discord Canary: '))

    def test_a_status_message_shows_while_nobody_has_spoken_and_under_the_lanes_after(self):
        self.two()
        self.window.show_status('Listening to Discord and Firefox…')
        self.settle()
        self.assertTrue(self.window.label.get_mapped())
        self.assertEqual((self.window.label.get_text(), self.shown()), ('Listening to Discord and Firefox…', []))
        self.window.show_lanes((FRIEND, ''))
        self.settle()
        self.assertFalse(self.window.label.get_mapped())
        self.window.show_failure('capture', 'Audio capture stopped')
        self.settle()
        self.assertEqual((self.shown(), self.window.status_label.get_mapped()), (['Discord'], True))
        self.window.show_text('')  # Clear
        self.settle()
        self.assertEqual(self.shown(), [])

    def test_vietnamese_marks_have_room_above_both_lanes(self):
        self.two('MỖI NGƯỜI', 'ẪY LÀ')
        rows = self.window.lanes
        self.assertGreater(rows.lift, 0)
        self.assertEqual(self.window.box.get_height(), self.window.box_height())
        self.assertLessEqual(sum(self.bounds(rows.captions[1])[1::2]), self.window.box.get_height() - style.PAD_Y)

    def test_docked_at_a_side_the_names_go_above_their_rows(self):
        self.window.destroy()
        self.window.disconnect_monitors()
        use_fake_layer_shell(self)
        self.window = caption_window.CaptionWindow(self.app)
        self.app.window = self.window
        self.addCleanup(self.window.destroy)
        self.addCleanup(self.window.disconnect_monitors)
        self.app.settings.set('position', 'left')
        self.window.reposition()
        self.window.present()
        rows = self.two(FRIEND, GAME)
        self.assertEqual(self.shown(), ['Discord', 'Firefox'])
        for label, caption in zip(rows.labels, rows.captions):
            self.assertLessEqual(self.bounds(label)[1] + self.bounds(label)[3], self.bounds(caption)[1] + 1)
            self.assertEqual(self.bounds(caption)[0], style.PAD_X)


@unittest.skipIf(nc is None, SKIP)
class OneSourceTests(LanesCase):
    """Without a second app nothing is different: the same widget, the same stylesheet, the same box."""

    ROWS = 2

    def picture(self):
        """The box as drawn, and what it is made of."""
        w = self.window
        return (w.box.get_width(), w.box.get_height(), self.bounds(w.caption), w.label.get_text(), w.rows, w.lift,
                w.caption.get_margin_start(), w.caption.get_margin_top(), w.caption.get_size_request())

    def test_the_box_has_the_one_passage_and_no_trace_of_lanes(self):
        w, sheets = self.window, []
        self.assertIsNone(w.lanes)
        self.assertIs(type(w.caption), CaptionText)
        self.assertIs(w.rows_area.get_child(), w.caption)
        self.assertIs(w.label.get_parent(), w.caption)
        with patch.object(type(w.css), 'load_from_string', lambda css, text: sheets.append(text)), \
                patch.object(window_module, 'lanes_css', side_effect=AssertionError):
            w.restyle()
        self.assertEqual(sheets, [caption_css(30, '', 0.78, '#ffffff')])

    def test_lanes_of_two_apps_are_let_go_of_when_they_end(self):
        w = self.window
        w.show_text(f'{FRIEND} {GAME}')
        self.settle()
        before = self.picture()
        self.two(FRIEND, GAME)
        self.assertNotEqual(self.picture()[2], before[2])
        w.set_lanes(None)
        w.show_lanes((FRIEND, GAME))  # one that was still on its way
        self.assertEqual(w.text, '')
        w.show_text(f'{FRIEND} {GAME}')
        self.settle()
        self.assertEqual(self.picture(), before)
        self.assertTrue(w.label.get_mapped())
        self.test_the_box_has_the_one_passage_and_no_trace_of_lanes()

    def test_the_lanes_widgets_are_freed_when_they_end(self):
        """Python cannot see the references GTK holds, so a label that held the lanes would keep them for ever."""
        gone = []
        for texts in ((FRIEND, GAME), (FRIEND, ''), ()):
            rows = self.two(*texts)
            gone += [weakref.ref(widget) for widget in (rows, *rows.labels, *rows.captions)]
            del rows
            self.window.set_lanes(None)
            self.settle()
        gc.collect()
        self.settle()
        gc.collect()
        self.assertEqual([ref() for ref in gone], [None] * len(gone))

    def test_a_label_still_in_use_does_not_keep_the_lanes(self):
        """GTK may hold a label a little longer than its lanes, and the label hears about new styles."""
        rows = self.two(FRIEND, GAME)
        gone, held = weakref.ref(rows), [*rows.labels, *(caption.label for caption in rows.captions)]
        del rows
        self.window.set_lanes(None)
        self.settle()
        gc.collect()
        self.assertIsNone(gone())
        for label in held:
            label.styled()  # and says nothing to lanes that are gone


if __name__ == '__main__':
    unittest.main(verbosity=2)
