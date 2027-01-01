#!/usr/bin/env python3
"""The caption window built for real on the test display: its menu, text size and colours, the
rows, screens and status messages. No models or audio pipeline are started.

WindowTests come from the first window tests; FloatingWidthTests, RestyleTests and ScreenTests
from 1.1.16, LayerShellTests from the distro test lab (Ubuntu 22.04 on X11).
"""
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import style
from support.windows import SKIP, FakeLayerShell, nc, shared_app, use_fake_layer_shell

if nc:  # GTK and a display are there
    from gi.repository import Gdk, Graphene, Pango

    from nowcaption import settings, words
    from nowcaption.desktop import CHINESE_FAMILY, DEVANAGARI_FAMILY, JAPANESE_FAMILY, TRADITIONAL_FAMILY
    from nowcaption.ui import caption_text, caption_window
    from nowcaption.ui.caption_window import window as window_module
    from nowcaption.ui.caption_window import x11


def find_type(widget, name):
    """widget's descendants whose GTK type is name (such as GtkModelButton, which GTK keeps to
    itself), depth first."""
    child = widget.get_first_child()
    while child:
        if type(child).__gtype__.name == name:
            yield child
        yield from find_type(child, name)
        child = child.get_next_sibling()


@unittest.skipIf(nc is None, SKIP)
class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def setUp(self):
        self.app.settings.set('size', 30)
        self.window = caption_window.CaptionWindow(self.app)
        self.app.window = self.window

    def tearDown(self):
        self.window.disconnect_monitors()
        self.window.destroy()
        self.app.window = None

    def test_window_and_menu_construct_with_a_status_role_on_the_caption_only(self):
        self.assertEqual(self.window.label.get_accessible_role(), nc.Gtk.AccessibleRole.STATUS)
        other = nc.Gtk.Label(label='Ordinary label')
        self.assertEqual(other.get_accessible_role(), nc.Gtk.AccessibleRole.LABEL)
        self.assertIsNotNone(self.window.menu.popover)

    def settle(self):
        context = nc.GLib.MainContext.default()
        for _ in range(50):
            while context.pending():
                context.iteration(False)

    def buttons(self, widget):
        child = widget.get_first_child()
        while child:
            if isinstance(child, nc.Gtk.Button) and child.get_action_name():
                yield child
            yield from self.buttons(child)
            child = child.get_next_sibling()

    def test_shown_again_a_window_of_ours_takes_the_keyboard_back(self):
        """COSMIC gives it to the captions of a Flatpak whatever they ask for: after the teleprompter's
        Back, Alt+F4 went to them, and NowCaption quit."""
        w, active, calls = self.window, [], []
        w.present()
        w.set_visible(False)
        before = NS(is_active=lambda: True, get_visible=lambda: True, present=lambda: calls.append(1))
        with (patch.object(self.app, 'get_active_window', lambda: before),
              patch.object(w, 'is_active', lambda: bool(active)), patch.object(x11, 'QUIET_MS', 50)):
            w.show_again()
            w.notify('is-active')
            self.assertEqual(calls, [], 'not before the captions have it')
            active.append(1)
            w.notify('is-active')
            w.notify('is-active')
            self.assertEqual(calls, [1], 'once')
            w.set_visible(False)
            active.clear()
            w.show_again()
            self.settle()
            time.sleep(0.06)
            self.settle()
            active.append(1)
            w.notify('is-active')
            self.assertEqual(calls, [1], 'later, the user chose the captions')

    def test_text_size_and_background_buttons_keep_the_menu_open(self):
        w = self.window
        w.present()
        w.menu.popover.popup()
        self.settle()
        appearance = w.menu.values['text-size'].get_ancestor(nc.Gtk.PopoverMenu)
        appearance.popup()
        self.settle()
        found = {b.get_action_name(): b for b in self.buttons(appearance)}
        for action in ('app.smaller', 'app.larger', 'app.lighter', 'app.darker'):
            self.assertIn(action, found)
        before = self.app.settings.get('size')
        for _ in range(3):
            found['app.larger'].emit('clicked')
            self.settle()
        self.assertGreater(self.app.settings.get('size'), before)
        self.assertTrue(w.menu.popover.get_visible(), 'the menu closed after pressing a + button')
        self.assertTrue(appearance.get_visible(), 'Appearance closed after pressing a + button')
        found['app.darker'].emit('clicked')
        self.settle()
        self.assertTrue(w.menu.popover.get_visible())
        self.assertTrue(appearance.get_visible())
        w.menu.popover.popdown()

    def test_menu_rows_survive_a_menu_rebuild(self):
        self.window.menu.update_menu(True)
        actions = {b.get_action_name() for b in self.buttons(self.window.menu.popover)}
        self.assertTrue({'app.smaller', 'app.larger', 'app.lighter', 'app.darker', 'app.colour'} <= actions)

    def test_text_colour_swatches_colour_the_captions_and_keep_the_menu_open(self):
        w = self.window
        self.addCleanup(self.app.activate_action, 'colour', nc.GLib.Variant('s', 'white'))
        w.present()
        w.menu.popover.popup()
        self.settle()
        swatches = {b.get_action_target_value().get_string(): b for b in self.buttons(w.menu.popover)
                    if b.get_action_name() == 'app.colour'}
        self.assertEqual(list(swatches), list(style.COLOURS))
        for name, button in swatches.items():
            self.assertEqual(button.get_property('tooltip-text'), style.COLOURS[name][0])
        swatches['yellow'].emit('clicked')
        self.settle()
        self.assertEqual(self.app.settings.get('colour'), 'yellow')
        self.assertTrue(w.menu.popover.get_visible(), 'the menu closed after choosing a colour')
        self.assertTrue(swatches['yellow'].get_active())
        self.assertFalse(swatches['white'].get_active())
        self.assertEqual(w.menu.values['text-colour'].get_label(), 'Yellow')
        rgba = w.label.get_color()
        self.assertEqual((rgba.red, rgba.green, rgba.blue), (1.0, 1.0, 0.0))
        swatches['yellow'].emit('clicked')  # choosing the current colour again keeps it chosen
        self.settle()
        self.assertTrue(swatches['yellow'].get_active())
        self.assertEqual(self.app.settings.get('colour'), 'yellow')
        w.menu.popover.popdown()

    def test_appearance_position_and_history_open_beside_the_menu(self):
        """1.2.5: the submenus open as menus of their own beside the menu (NESTED), not in its place,
        so the captions and the menu stay in view while Appearance's buttons are pressed."""
        w = self.window
        w.present()
        w.menu.popover.popup()
        self.settle()
        appearance = w.menu.values['text-size'].get_ancestor(nc.Gtk.PopoverMenu)
        self.assertIsNot(appearance, w.menu.popover)
        self.assertIs(w.menu.values['text-colour'].get_ancestor(nc.Gtk.PopoverMenu), appearance)
        self.assertEqual(len(list(w.menu.menus())), 4)  # the menu, then Appearance, Position and History
        appearance.popup()
        self.wait()
        self.assertTrue(w.menu.popover.get_visible())
        self.assertTrue(appearance.get_visible())
        top, sub = w.menu.popover.get_surface(), appearance.get_surface()
        self.assertEqual(sub.get_parent(), top)
        _, menu = w.menu.popover.get_child().compute_bounds(w.menu.popover)
        _, beside = appearance.get_child().compute_bounds(appearance)
        # to the right of the menu, overlapping it by no more than the menus' rounded corners
        self.assertGreaterEqual(sub.get_position_x() + beside.get_x(), menu.get_x() + menu.get_width() - 12)
        w.menu.popover.popdown()

    def test_the_menu_keeps_no_room_for_ticks_and_its_values_are_not_greyed_out(self):
        """1.2.5: Pause captions was a tick-box, and one tick-box made GTK keep room for a tick on
        the left of every item in the menu, a 22 px gap. It is a plain item now, which says
        Resume captions while paused. The values beside the − and + buttons were greyed out, so
        they looked disabled; and the rows of buttons are as tall as the menu's items."""
        w = self.window
        w.present()
        w.menu.popover.popup()
        self.wait()
        items = {b.get_property('text'): b for b in find_type(w.menu.popover, 'GtkModelButton') if b.get_mapped()}
        self.assertEqual(list(items), ['Pause captions', 'Open transcript', 'Appearance', 'Position', 'History',
                                       'More options…', 'About NowCaption', 'Quit'])
        content = w.menu.popover.get_child()
        for text, item in items.items():
            label = next(find_type(item, 'GtkLabel'))
            _, at = label.compute_point(content, Graphene.Point())
            self.assertLess(at.x, 24, f'{text} starts {at.x} px in')
        self.assertEqual(set(w.menu.values), {'text-size', 'background', 'text-colour'})  # Position: layer shell only
        for name, value in w.menu.values.items():
            self.assertNotIn('dim-label', value.get_css_classes(), name)
        appearance = w.menu.values['text-size'].get_ancestor(nc.Gtk.PopoverMenu)
        appearance.popup()
        self.wait()
        tall = items['Open transcript'].get_height()
        for name in ('text-size', 'background'):
            self.assertEqual(w.menu.values[name].get_parent().get_height(), tall, name)
        w.menu.popover.popdown()

    def test_the_steppers_say_minus_and_plus_and_their_values_keep_one_width(self):
        """Some icon themes drew list-remove-symbolic as a cross, so − read as a times sign. The signs
        are text now, and a value's width never changes, so + stays under the pointer while it is
        pressed."""
        buttons = {b.get_action_name(): b for b in self.buttons(self.window.menu.popover)}
        for action, sign, name in (('app.smaller', '−', 'Smaller text'), ('app.larger', '+', 'Larger text'),
                                   ('app.lighter', '−', 'More see-through'), ('app.darker', '+', 'More solid')):
            self.assertEqual(buttons[action].get_label(), sign)
            self.assertIsNone(buttons[action].get_icon_name())
            self.assertEqual(buttons[action].get_tooltip_text(), name)
        for name, values in (('text-size', [f'{px} px' for px in style.SIZES]),
                             ('background', [f'{percent}%' for percent in range(20, 101)])):
            label = self.window.menu.values[name]
            widths = set()
            for value in values:
                label.set_label(value)
                widths.add(label.measure(nc.Gtk.Orientation.HORIZONTAL, -1)[1])
            self.assertEqual(len(widths), 1, f'{name}: {sorted(widths)}')

    def wait(self, seconds=0.3):
        """Run the main loop for a while: a popover is placed and laid out once the display answers."""
        context, end = nc.GLib.MainContext.default(), time.monotonic() + seconds
        while time.monotonic() < end:
            while context.pending():
                context.iteration(False)
            time.sleep(0.01)

    @staticmethod
    def drawn(widget, area):
        """The pixels widget draws in area (x, y, width, height, in widget coordinates), as RGB
        tuples."""
        snapshot = nc.Gtk.Snapshot()
        nc.Gtk.WidgetPaintable.new(widget).snapshot(snapshot, widget.get_width(), widget.get_height())
        texture = widget.get_native().get_renderer().render_texture(snapshot.to_node(), None)
        downloader = Gdk.TextureDownloader.new(texture)
        downloader.set_format(Gdk.MemoryFormat.R8G8B8A8)
        data, stride = downloader.download_bytes()
        data = data.get_data()
        x0, y0, w, h = area
        return [tuple(data[y * stride + x * 4:y * stride + x * 4 + 3])
                for y in range(y0, y0 + h) for x in range(x0, x0 + w)]

    def test_the_chosen_colour_has_a_ring_and_a_tick(self):
        """The chosen colour is marked with a ring and a tick, not by its colour alone: the white
        dot, drawn chosen and not, gains dark tick pixels inside it and a ring around it."""
        w = self.window
        self.addCleanup(self.app.activate_action, 'colour', nc.GLib.Variant('s', 'white'))
        w.present()
        w.menu.popover.popup()
        appearance = w.menu.values['text-colour'].get_ancestor(nc.Gtk.PopoverMenu)
        appearance.popup()
        self.wait()
        [white] = [b for b in self.buttons(appearance) if b.get_action_name() == 'app.colour'
                   and b.get_action_target_value().get_string() == 'white']
        tick = white.get_child().get_first_child()
        self.assertIsInstance(tick, nc.Gtk.Image)
        self.assertEqual(tick.get_icon_name(), 'object-select-symbolic')
        row = white.get_parent().get_parent()  # with the title above the dots, so the ring is drawn whole
        _, dot = white.get_child().compute_bounds(row)
        x, y, size = int(dot.get_x()), int(dot.get_y()), int(dot.get_width())
        middle = size // 2  # the tick crosses the middle of the dot; the ring is 2 to 4 px out from its edge
        inside, above = (x + middle - 4, y + middle - 4, 8, 8), (x + middle - 1, y - 4, 3, 2)

        def look():
            self.wait()
            return (sum(1 for rgb in self.drawn(row, inside) if max(rgb) < 100),  # dark: the tick
                    self.drawn(row, above))

        self.app.activate_action('colour', nc.GLib.Variant('s', 'yellow'))
        dark, plain = look()
        self.assertEqual(dark, 0)
        self.app.activate_action('colour', nc.GLib.Variant('s', 'white'))
        self.assertTrue(white.get_active())
        dark, ringed = look()
        self.assertGreater(dark, 4)
        self.assertNotEqual(ringed, plain)
        w.menu.popover.popdown()

    def test_a_new_window_uses_the_saved_text_colour(self):
        self.app.settings.set('colour', 'cyan')
        self.addCleanup(self.app.settings.set, 'colour', 'white')
        window = caption_window.CaptionWindow(self.app)
        self.addCleanup(window.destroy)
        self.addCleanup(window.disconnect_monitors)
        rgba = window.label.get_color()
        self.assertEqual((rgba.red, rgba.green, rgba.blue), (0.0, 1.0, 1.0))

    def test_the_size_and_background_rows_show_their_values(self):
        self.app.settings.set('opacity', 0.78)
        self.window.restyle()
        self.assertEqual(self.window.menu.values['text-size'].get_label(), '30 px')
        self.assertEqual(self.window.menu.values['background'].get_label(), '78%')
        self.app.appearance.resize(+1)
        self.assertEqual(self.window.menu.values['text-size'].get_label(), '36 px')

    def test_two_row_caption_renders_and_font_size_can_change(self):
        self.window.show_text('hello ' * 100)
        self.assertLessEqual(len(self.window.label.get_text().splitlines()), style.ROWS)
        self.app.settings.set('size', 50)
        self.window.restyle()
        self.assertGreater(self.window.box_height(), 0)
        self.assertTrue(self.window.label.get_text())

    def fonts(self):
        w = self.window
        return (w.label.create_pango_layout('Ag').get_pixel_size()[1],
                w.status_label.create_pango_layout('Ag').get_pixel_size()[1] + style.PAD_Y)

    def new_size(self, step):
        """Change the text size, and wait until GTK has applied it to the labels and the window has
        fitted the box to it (on_fonts), or 5 s. The labels can measure the new font a few main
        loop iterations before GTK tells them their CSS changed (GTK 4.24 does), so the new font
        alone is not the moment to check the box; a box that never fits fails the test's check."""
        w = self.window
        before = self.fonts()
        self.app.appearance.resize(step)
        end = time.monotonic() + 5
        while (self.fonts() == before or (w.row_height, w.status_height) != self.fonts()) and time.monotonic() < end:
            nc.GLib.MainContext.default().iteration(False)
            time.sleep(0.005)
        self.assertNotEqual(self.fonts(), before, 'GTK never applied the new text size')

    def test_the_box_fits_a_new_text_size_once_gtk_applies_it(self):
        # GTK applies a new font size when it next lays the window out, after restyle() has
        # measured the old font: the box then lagged a step behind the text (1.1.10).
        w = self.window
        w.present()
        w.show_text('hello ' * 100)
        self.settle()
        for step in (+1, +1, -1):
            self.new_size(step)
            self.assertEqual((w.row_height, w.status_height), self.fonts())
            self.assertEqual(w.caption_height(), w.rows * self.fonts()[0] + 2 * style.PAD_Y)

    def placed_box(self, x, y):
        """The box placed by NowCaption itself (layer shell), at x, y, as if dragged there."""
        w = self.window
        if not w.monitor:
            self.skipTest('No monitor advertised by the display')
        for key in ('x', 'y'):
            self.addCleanup(self.app.settings.set, key, settings.DEFAULTS[key])
        w.layer = True
        w.present()
        w.show_text('hello ' * 100)
        self.settle()
        w.place(x, y)
        self.app.settings.set('x', w.x)
        self.app.settings.set('y', w.y)
        return w

    def test_a_new_text_size_keeps_a_floating_box_bottom_edge_in_place(self):
        w = self.placed_box(100, 300)
        bottom = w.y + w.box_height()
        self.new_size(+1)
        self.assertEqual(w.y + w.box_height(), bottom)
        self.assertLess(w.y, 300)
        self.new_size(-1)
        self.assertEqual(w.y + w.box_height(), bottom)
        self.assertEqual(self.app.settings.get('y'), w.y, 'the next start would put it elsewhere')

    def test_growing_upwards_at_the_top_of_the_screen_stays_on_screen(self):
        w = self.placed_box(100, 0)
        self.new_size(+1)
        self.assertEqual(w.y, 0)

    def test_rows_stay_put_when_the_passage_drops_its_oldest_line(self):
        # The passage holds the last 60 finished lines: in a long conversation each new line
        # dropped the oldest, the whole passage wrapped afresh, and words hopped between rows.
        rows = self.window.caption.wrapper
        words = [f'word{i}' if i % 3 else f'longerword{i}' for i in range(80)]
        before = rows(words)
        # rows wholly after the dropped words, but not the last row, which is still being written
        finished = [row for (start, _), row in zip(rows.spans, before) if start >= 7][:-1]
        self.assertGreater(len(finished), 2)
        after = rows(words[7:] + ['more'])
        self.assertEqual(after[-len(finished) - 1:-1], finished)

    def test_a_comma_at_the_end_of_a_row_does_not_move_words(self):
        rows = self.window.caption.wrapper
        words = [f'word{i}' for i in range(60)]
        before = rows(words)
        end = len(before[0].split()) - 1
        after = rows(words[:end] + [words[end] + ','] + words[end + 1:])
        self.assertEqual(after[0], before[0] + ',')
        self.assertEqual(after[1:], before[1:])

    def test_the_last_row_keeps_filling(self):
        rows = self.window.caption.wrapper
        self.assertEqual(rows(['The', 'music']), ['The music'])
        self.assertEqual(rows(['The', 'music', 'came']), ['The music came'])

    def test_geometry_refresh_keeps_caption_width_within_the_current_screen(self):
        if not self.window.monitor:
            self.skipTest('No monitor advertised by the display')
        self.window.on_monitor_geometry(self.window.monitor, None)
        self.assertLessEqual(self.window.box_width, self.window.monitor.get_geometry().width)
        self.assertEqual(self.window.box_width, self.window.width_for(self.window.monitor))

    def test_changing_screen_keeps_watching_screens_until_the_window_is_destroyed(self):
        # gtk4-layer-shell unrealizes and maps the window again whenever its screen changes
        # (Move to next screen, or a screen unplugged). That is not the window closing.
        w = self.window
        w.present()
        self.settle()
        w.unrealize()
        w.map()
        self.settle()
        self.assertIsNotNone(w._monitors_handler, 'screens plugged in or removed are no longer noticed')
        if w.monitor:
            self.assertTrue(w._monitor_handlers, 'resolution and scale changes are no longer noticed')
        other = caption_window.CaptionWindow(self.app)
        other.present()
        self.settle()
        other.destroy()
        self.assertIsNone(other._monitors_handler)
        self.assertEqual(other._monitor_handlers, [])

    def test_dragging_the_bottom_right_corner_adds_rows_and_width(self):
        w = self.window
        w.show_text('hello ' * 100)
        rows, width = w.rows, w.box_width
        w.pointer.resizing = ('se', w.x, w.y, w.x + w.box_width, w.y + w.caption_height())
        w.pointer.resize_by(-100, 2 * w.row_height)
        self.assertEqual(w.rows, min(rows + 2, w.max_rows()))
        self.assertEqual(w.box_width, max(style.MIN_WIDTH, width - 100))
        self.assertLessEqual(len(w.label.get_text().splitlines()), w.rows)
        w.pointer.on_drag_end(None, 0, 0)
        self.assertEqual(self.app.settings.get('rows'), w.rows)
        w.reset_size()
        self.assertEqual(w.rows, style.ROWS)
        self.assertEqual(self.app.settings.get('width'), -1)

    def test_notification_uses_a_separate_row_without_replacing_captions(self):
        self.window.show_text('Words that must remain visible')
        self.window.show_status('Transcript copied.', seconds=3)
        self.assertEqual(self.window.label.get_text(), 'Words that must remain visible')
        self.assertEqual(self.window.status_label.get_text(), 'Transcript copied.')
        self.assertTrue(self.window.status_label.get_visible())
        self.assertEqual(self.window.box_height(), self.window.caption_height() + self.window.status_height)
        self.window.show_text('New speech continues')
        self.assertEqual(self.window.label.get_text(), 'New speech continues')
        if self.window.status_timer:
            nc.GLib.source_remove(self.window.status_timer)
        self.window.end_status()
        self.assertFalse(self.window.status_label.get_visible())

    def test_capture_failure_stays_visible_until_explicit_recovery(self):
        self.window.show_text('Already displayed speech')
        self.window.show_failure('capture', 'Device unavailable')
        self.window.show_text('Buffered speech')
        self.assertEqual(self.window.status_label.get_text(), 'Device unavailable')
        self.window.clear_failure('capture')
        self.assertFalse(self.window.status_label.get_visible())


@unittest.skipIf(nc is None, SKIP)
class FloatingWidthTests(unittest.TestCase):
    """Floating, the box was laid out at its natural width: the whole of an ellipsized status
    message, or a word wider than the box, so it ran off the screen past the part taking clicks."""

    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def setUp(self):
        self.app.settings.set('size', 60)
        self.addCleanup(self.app.settings.set, 'size', 30)
        self.window = caption_window.CaptionWindow(self.app)
        self.app.window = self.window
        self.addCleanup(setattr, self.app, 'window', None)
        self.addCleanup(self.window.destroy)
        self.addCleanup(self.window.disconnect_monitors)
        if not self.window.monitor:
            self.skipTest('No monitor advertised by the display')
        self.geo = self.window.monitor.get_geometry()
        self.window.present()
        context = nc.GLib.MainContext.default()
        for _ in range(50):
            while context.pending():
                context.iteration(False)
        self.window.box_width = 300
        self.window.relayout()

    def lay_out(self):
        self.window.stage.allocate(self.geo.width, self.geo.height, -1, None)

    def test_a_long_status_message_is_cut_short_within_the_box(self):
        w = self.window
        w.show_text('hello there')
        w.show_failure('capture', 'Audio capture stopped (the device went away). Retrying in 4 s…')
        self.lay_out()
        self.assertEqual(w.box.get_width(), 300)
        self.assertTrue(w.status_label.get_layout().is_ellipsized(), 'the ellipsis never showed')
        # the box takes clicks exactly where it is drawn
        self.assertEqual(w.stage.measure(nc.Gtk.Orientation.HORIZONTAL, -1)[1], w.stage.x + 300)

    def test_a_word_wider_than_the_box_is_clipped_inside_it(self):
        w = self.window
        w.show_text('internationalization')
        self.assertGreater(w.label.measure(nc.Gtk.Orientation.HORIZONTAL, -1)[1], 300)
        self.lay_out()
        self.assertEqual(w.box.get_width(), 300)
        self.assertEqual(w.caption.get_width(), 300 - 2 * style.PAD_X)
        self.assertEqual(w.caption.get_overflow(), nc.Gtk.Overflow.HIDDEN)
        self.assertEqual(w.box.get_height(), w.caption_height())


@unittest.skipIf(nc is None, SKIP)
class RestyleTests(unittest.TestCase):
    """A new text colour or background wrapped the passage afresh: with lines dropped from its
    start, words moved between the rows on screen, and the glide and the words arriving stopped."""

    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def setUp(self):
        self.app.settings.set('size', 30)
        for key in ('opacity', 'colour', 'size'):
            self.addCleanup(self.app.settings.set, key, settings.DEFAULTS[key])
        self.window = caption_window.CaptionWindow(self.app)
        self.app.window = self.window
        self.addCleanup(setattr, self.app, 'window', None)
        self.addCleanup(self.window.destroy)
        self.addCleanup(self.window.disconnect_monitors)
        words = [f'word{i}' if i % 3 else f'longerword{i}' for i in range(80)]
        self.window.show_text(' '.join(words))
        w = self.window

        def rows(*passages):
            wrap = caption_text.Rows(w.layout, w.row_height)
            return [wrap(passage) for passage in passages][-1]
        # The passage drops its oldest words: as many as it takes, in this display's font, for
        # a fresh wrap to differ from the rows kept on screen.
        drop = next((d for d in range(1, 30) if rows(words, words[d:] + ['more']) != rows(words[d:] + ['more'])),
                    None)
        if drop is None:
            self.skipTest('In this font, every passage wraps the same afresh')
        self.words = words[drop:] + ['more']
        self.window.show_text(' '.join(self.words))

    def test_a_new_background_or_colour_keeps_the_rows(self):
        w, caption = self.window, self.window.caption
        fresh = caption_text.Rows(w.layout, w.row_height)(self.words)
        self.assertNotEqual(fresh, caption.lines, 'wrapped afresh, the rows would be the same anyway')
        rows, wrapper = list(caption.lines), caption.wrapper
        caption.glide, caption.appeared = 1.0, {len(self.words) - 1: nc.GLib.get_monotonic_time()}
        self.app.appearance.opacity(+0.05)
        self.app.activate_action('colour', nc.GLib.Variant('s', 'yellow'))
        self.assertIs(caption.wrapper, wrapper)
        self.assertEqual(caption.lines, rows)
        self.assertEqual(caption.glide, 1.0)
        self.assertIn(len(self.words) - 1, caption.appeared)
        self.assertEqual(w.menu.values['background'].get_label(), f"{round(self.app.settings.get('opacity') * 100)}%")
        self.assertEqual(w.menu.values['text-colour'].get_label(), 'Yellow')

    def test_a_new_text_size_still_fits_the_box_again(self):
        wrapper = self.window.caption.wrapper
        self.app.appearance.resize(+1)
        self.assertIsNot(self.window.caption.wrapper, wrapper)
        self.assertEqual(self.window.menu.values['text-size'].get_label(), '36 px')

    def test_a_layout_change_with_the_same_look_still_fits(self):
        wrapper = self.window.caption.wrapper
        self.window.reset_size()
        self.assertIsNot(self.window.caption.wrapper, wrapper)


@unittest.skipIf(nc is None, SKIP)
class VietnameseTests(unittest.TestCase):
    """Vietnamese capitals with two marks (Ỗ, Ẫ, Ễ) reach above a row's top in most fonts, and the
    rows are clipped there: MỖI showed as MÔI, a different word (30 Dec 2026). From the first
    Vietnamese caption the rows get room above them; every other language looks as before."""

    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def setUp(self):
        self.app.settings.set('size', 30)
        self.window = caption_window.CaptionWindow(self.app)
        self.app.window = self.window
        self.window.present()

    def tearDown(self):
        self.window.disconnect_monitors()
        self.window.destroy()
        self.app.window = None

    def test_vietnamese_capitals_get_room_above_the_top_row(self):
        w = self.window
        before, latin = w.caption_height(), w.row_height
        w.show_text('Ở đây MỖI NGƯỜI đều hiểu')
        self.assertGreater(w.lift, 0)
        self.assertEqual((w.caption.lift, w.caption.drop), (w.lift, w.drop))
        # the box grows by the room, and by taller rows in a font that lacks some of the letters
        self.assertEqual(w.caption_height(), before + w.lift + w.drop + w.rows * (w.row_height - latin))
        ink, logical = w.label.create_pango_layout('ẪỄỖ').get_pixel_extents()
        self.assertLessEqual(logical.y - ink.y, w.lift, 'the tallest marks fit in the room')

    def test_a_font_with_rows_of_the_same_height_gets_the_room_it_needs(self):
        """DejaVu Sans Mono to Hack: the rows stay 35 px, and Ỗ reaches 9 px further up. GTK says it has applied
        the new font (on_fonts) a frame after restyle() measured the old one."""
        w = self.window
        w.show_text('MỖI')
        heights, lift, drop, before = w.font_heights(), w.lift, w.drop, w.caption_height()
        with patch.object(w, 'row_room', lambda: (lift + 9, drop)):
            w.on_fonts()
            self.assertEqual(w.font_heights(), heights)
            self.assertEqual((w.lift, w.caption.lift), (lift + 9, lift + 9))
            self.assertEqual(w.caption_height(), before + 9)
            with patch.object(w, 'fit') as fit:
                w.on_fonts()  # nothing changed since
            self.assertEqual(fit.call_count, 0)

    def test_other_languages_get_no_room(self):
        w = self.window
        before = (0, 0, w.row_height, w.caption_height())
        # ă and đ are not only Vietnamese: Romanian and Croatian write them too
        for text in ('Hello there, how are you?', 'Bună ziua, Țară și Ăla', 'Đorđe i ćevapi'):
            w.show_text(text)
            self.assertEqual((w.lift, w.drop, w.row_height, w.caption_height()), before, text)


@unittest.skipIf(nc is None, SKIP)
class ChineseTests(unittest.TestCase):
    """Chinese has no spaces (1.2.6): its rows break between characters, never past the box's
    width, and read without the spaces the Captioner puts between characters."""

    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def setUp(self):
        self.window = caption_window.CaptionWindow(self.app)
        self.app.window = self.window
        self.addCleanup(setattr, self.app, 'window', None)
        self.addCleanup(self.window.destroy)
        self.addCleanup(self.window.disconnect_monitors)

    def test_rows_break_between_characters_and_fit_the_box(self):
        text = '所以一个人的健康状况啊、收入啊、思维，就受到你最常花时间相处的人的影响。你满意现在自己的水准吗？' * 3
        found = words.units(text)
        self.window.show_text(' '.join(found))
        caption = self.window.caption
        self.assertGreater(len(caption.lines), 1)
        self.assertEqual(''.join(caption.lines), text)  # no spaces, and no character lost
        fit = self.window.layout.copy()
        fit.set_width(-1)
        for row in caption.lines:
            fit.set_text(row, -1)
            self.assertLessEqual(fit.get_size()[0], self.window.layout.get_width(), row)
        for row in caption.lines[1:]:
            self.assertNotIn(row[0], words.CJK_CLOSE, 'a row starts with a mark')

    def test_two_rows_of_chinese_fit_the_box_from_top_to_bottom(self):
        latin = self.window.row_height
        text = '所以一个人的健康状况啊、收入啊、思维，就受到你最常花时间相处的人的影响。' * 4
        self.window.show_text(' '.join(words.units(text)))
        w = self.window
        probe = w.label.create_pango_layout('国')
        self.assertGreaterEqual(w.row_height, probe.get_pixel_size()[1])
        self.assertGreaterEqual(w.row_height, latin)
        probe.set_text('\n'.join(w.caption.lines[-w.rows:]), -1)
        self.assertLessEqual(probe.get_pixel_size()[1], w.rows * w.row_height)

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

    def test_chinese_is_drawn_in_nowcaptions_own_font_in_rows_that_hold_it(self):
        # Pop!_OS (1.2.6 lab): the system's pick for Chinese characters drew 。 in the middle of
        # the line, in rows taller than the box measured, so the second row was cut off.
        w, caption = self.window, self.window.caption
        w.present()
        w.show_text(' '.join(words.units('所以一个人的健康状况啊、收入啊、思维，我们看 YouTube 视频。' * 4)))
        end = time.monotonic() + 5
        while time.monotonic() < end and (
                ('NowCaption Sans SC', '所以') not in [(f, t[:2]) for f, t in self.runs(w.label.get_layout())]
                or w.row_height != w.label.create_pango_layout('Ag国').get_pixel_size()[1]):
            nc.GLib.MainContext.default().iteration(False)
            time.sleep(0.005)
        runs = self.runs(w.label.get_layout())
        for family, text in runs:
            if words.has_cjk(text):
                self.assertEqual(family, CHINESE_FAMILY, text)
            elif 'YouTube' in text:
                self.assertNotEqual(family, CHINESE_FAMILY, 'Latin words keep the desktop font')
        self.assertEqual(w.row_height, w.label.create_pango_layout('Ag国').get_pixel_size()[1])
        layout, tops = w.label.get_layout(), []
        it = layout.get_iter()
        while True:
            tops.append(it.get_line_extents()[1].y / Pango.SCALE)
            line = it.get_line_extents()[1].height / Pango.SCALE
            self.assertLessEqual(line, w.row_height)
            if not it.next_line():
                break
        self.assertEqual(len(tops), w.rows)
        self.assertAlmostEqual(tops[1] - tops[0], caption.pitch, delta=0.01)  # the rows glide by a row

    def test_a_chosen_font_with_chinese_characters_is_kept(self):
        self.assertEqual(self.window.chinese_font(''), CHINESE_FAMILY)
        self.assertEqual(self.window.chinese_font(CHINESE_FAMILY), '')

    def traditional(self, script='taiwan'):
        """Chinese written in Traditional characters (More options' Write Chinese in), until the test ends."""
        self.app.settings.set('chinese_script', script)
        self.addCleanup(self.app.settings.set, 'chinese_script', 'simplified')

    def test_traditional_chinese_is_drawn_in_its_own_font_in_rows_that_hold_it(self):
        # The Simplified font lacks most of Traditional's characters and draws the shared ones in its
        # own shapes: Chinese in Taiwan's or Hong Kong's characters gets NowCaption Sans TC.
        self.traditional()
        w = self.window
        w.present()
        w.show_text(' '.join(words.units('這個軟體的資訊很重要，我們看 YouTube 影片。' * 4)))
        end = time.monotonic() + 5
        while time.monotonic() < end and (
                (TRADITIONAL_FAMILY, '這個') not in [(f, t[:2]) for f, t in self.runs(w.label.get_layout())]
                or w.row_height != w.label.create_pango_layout('Ag國').get_pixel_size()[1]):
            nc.GLib.MainContext.default().iteration(False)
            time.sleep(0.005)
        self.assertEqual(w.look[2], TRADITIONAL_FAMILY)
        self.assertEqual(w.row_sample(), 'Ag國', 'the Traditional font has 國, not 国')
        for family, text in self.runs(w.label.get_layout()):
            if words.has_cjk(text):
                self.assertEqual(family, TRADITIONAL_FAMILY, text)
            elif 'YouTube' in text:
                self.assertNotEqual(family, TRADITIONAL_FAMILY, 'Latin words keep the desktop font')
        self.assertEqual(w.row_height, w.label.create_pango_layout('Ag國').get_pixel_size()[1])

    def test_the_chinese_font_follows_the_characters_chosen_and_never_japanese(self):
        w = self.window
        w.show_text('的 人')
        self.assertEqual(w.look[2], CHINESE_FAMILY)
        self.traditional('hong-kong')
        w.restyle()  # as Apply does
        self.assertEqual(w.look[2], TRADITIONAL_FAMILY)
        self.assertEqual(w.chinese_font(TRADITIONAL_FAMILY), '', 'a chosen font with Traditional characters is kept')
        self.addCleanup(self.app.settings.set, 'language', 'en')
        self.app.settings.set('language', 'ja')
        w.show_text('ゲームの 売 り 場')
        self.assertEqual(w.look[2], JAPANESE_FAMILY, 'Japanese keeps its own font')
        self.assertEqual(w.row_sample(), 'Ag国')

    def test_a_missing_chinese_font_is_pointed_out_once(self):
        clock = [0]
        found = [False]
        with patch.object(self.window, 'missing_glyphs', side_effect=lambda text: not found[0]) as missing, \
                patch.object(window_module.GLib, 'get_monotonic_time', side_effect=lambda: clock[0]):
            self.window.show_text('Hello there')
            missing.assert_not_called()  # only Chinese captions look for the font
            found[0] = True  # the first characters happen to have a font
            self.window.show_text('的 人')
            self.assertNotEqual(self.window.status, window_module.CJK_FONT_HINT)
            found[0] = False
            self.window.show_text('的 人 所 以')
            self.assertEqual(missing.call_count, 1)  # not looked at again straight away
            clock[0] += window_module.FONT_CHECK_US
            self.window.show_text('的 人 所 以 我')
            self.assertEqual(self.window.status, window_module.CJK_FONT_HINT)
            clock[0] += window_module.FONT_CHECK_US
            self.window.show_text('的 人 所 以 我 们')
            self.assertEqual(missing.call_count, 2)  # said once: never looked at again
        self.assertFalse(self.window.missing_glyphs('你好'), 'NowCaption brings a Chinese font')

    def test_hindi_is_drawn_in_nowcaptions_own_font_in_rows_that_hold_its_vowel_signs(self):
        # Hindi's vowel signs reach above and below the line: in rows sized for 'Ag' the second row
        # was cut off (DejaVu Sans: letters 60 px tall in 57 px rows). Where the system picks a font
        # by itself it is often GNU FreeSans, and Debian and openSUSE have none.
        w = self.window
        w.present()
        w.show_text('मैं ठीक हूँ, धन्यवाद। हम YouTube पर वीडियो देखते हैं और कृपया शुद्ध हिंदी बोलें। ' * 3)
        end = time.monotonic() + 5
        while time.monotonic() < end and (
                DEVANAGARI_FAMILY not in [f for f, _ in self.runs(w.label.get_layout())]
                or w.row_height != w.label.create_pango_layout('Agकि').get_pixel_size()[1]):
            nc.GLib.MainContext.default().iteration(False)
            time.sleep(0.005)
        for family, text in self.runs(w.label.get_layout()):
            if words.has_devanagari(text):
                self.assertEqual(family, DEVANAGARI_FAMILY, text)
            elif 'YouTube' in text:
                self.assertNotEqual(family, DEVANAGARI_FAMILY, 'Latin words keep the desktop font')
        self.assertEqual(w.row_height, w.label.create_pango_layout('Agकि').get_pixel_size()[1])
        self.assertGreaterEqual(w.row_height, w.label.create_pango_layout('Ag').get_pixel_size()[1])
        it = w.label.get_layout().get_iter()
        lines = 0
        while True:
            lines += 1
            self.assertLessEqual(it.get_line_extents()[1].height / Pango.SCALE, w.row_height)
            if not it.next_line():
                break
        self.assertEqual(lines, w.rows)

    def test_the_first_font_follows_the_newest_captions_script(self):
        # A session that showed Chinese and then Hindi (or back): the font put first is the one for
        # the captions shown now, also while the model before keeps captioning as the next one loads.
        w = self.window
        w.show_text('的 人 所 以')
        self.assertEqual(w.look[2], CHINESE_FAMILY)
        w.show_text('मैं ठीक हूँ')
        self.assertEqual(w.look[2], DEVANAGARI_FAMILY)
        self.assertEqual(w.row_sample(), 'Ag国कि', 'rows as tall as both scripts need')
        w.show_text('的 人')
        self.assertEqual(w.look[2], CHINESE_FAMILY)

    def test_a_chosen_font_with_devanagari_is_kept(self):
        self.assertEqual(self.window.devanagari_font(''), DEVANAGARI_FAMILY)
        self.assertEqual(self.window.devanagari_font(DEVANAGARI_FAMILY), '')

    def test_a_missing_hindi_font_is_pointed_out_with_its_own_hint(self):
        with patch.object(self.window, 'missing_glyphs', return_value=True):
            self.window.show_text('नमस्ते दोस्तों')
        self.assertEqual(self.window.status, window_module.DEVANAGARI_FONT_HINT)
        self.assertFalse(self.window.missing_glyphs('नमस्ते दोस्तों'), 'NowCaption brings a Devanagari font')

    def test_a_new_character_fades_in_on_its_own(self):
        found = words.units('大家好，欢迎来到这里')
        caption = self.window.caption
        self.window.show_text(' '.join(found))
        text = '\n'.join(caption.lines)
        now = nc.GLib.get_monotonic_time()
        caption.appeared = {len(found) - 1: now}
        attrs, _drawing = caption.arrivals(text, now)
        spans = [(a.start_index, a.end_index) for a in attrs.get_attributes()]
        last = len(text.encode())
        self.assertEqual(spans, [(last - len('里'.encode()), last)])


@unittest.skipIf(nc is None, SKIP)
class ScreenTests(unittest.TestCase):
    """The captions moved only when their screen went away: docked again, a laptop kept them on
    its own panel until NowCaption restarted, though the chosen screen was back."""

    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def setUp(self):
        self.addCleanup(self.app.settings.set, 'monitor', settings.DEFAULTS['monitor'])
        self.window = caption_window.CaptionWindow(self.app)
        self.app.window = self.window
        self.addCleanup(setattr, self.app, 'window', None)
        self.addCleanup(self.window.destroy)
        self.addCleanup(self.window.disconnect_monitors)
        if not self.window.monitor:
            self.skipTest('No monitor advertised by the display')
        self.used = []
        self.window.use_monitor = self.used.append
        self.external = NS(get_connector=lambda: 'HDMI-9')

    def plugged(self, *items):
        self.window.on_monitors_changed(NS(get_n_items=lambda: len(items), get_item=items.__getitem__), 0, 0, 1)

    def test_the_chosen_screen_is_used_again_when_it_is_plugged_in(self):
        self.app.settings.set('monitor', 'HDMI-9')
        self.plugged(self.window.monitor, self.external)
        self.assertEqual(self.used, [self.external])

    def test_other_screens_plugged_in_leave_the_captions_where_they_are(self):
        self.app.settings.set('monitor', '')
        self.plugged(self.window.monitor, self.external)
        self.app.settings.set('monitor', self.window.monitor.get_connector() or '')
        self.plugged(self.window.monitor, self.external)
        self.assertEqual(self.used, [])

    def test_a_screen_unplugged_still_moves_the_captions(self):
        self.app.settings.set('monitor', 'HDMI-9')
        self.plugged(NS(get_connector=lambda: 'eDP-1'))
        self.assertEqual(len(self.used), 1)
        self.assertIsNot(self.used[0], self.external)


@unittest.skipIf(nc is None, SKIP)
class ScreenMenuTests(unittest.TestCase):
    """With layer shell, the menu offers "Move to next screen" while there is one: a screen
    plugged in or unplugged updates it. (ScreenTests above have no layer shell, so without these
    the menu not being updated failed no test.)"""

    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def setUp(self):
        use_fake_layer_shell(self)
        for key in ('monitor', 'position'):
            self.addCleanup(self.app.settings.set, key, settings.DEFAULTS[key])
        self.window = caption_window.CaptionWindow(self.app)
        self.app.window = self.window
        self.addCleanup(setattr, self.app, 'window', None)
        self.addCleanup(self.window.destroy)
        self.addCleanup(self.window.disconnect_monitors)
        if not self.window.monitor:
            self.skipTest('No monitor advertised by the display')
        self.window.use_monitor = lambda monitor: None
        self.app.settings.set('monitor', '')  # no chosen screen: plugging one in moves nothing

    def plugged(self, *items):
        self.window.on_monitors_changed(NS(get_n_items=lambda: len(items), get_item=items.__getitem__), 0, 0, 1)

    def actions(self, menu=None):
        """Every action in the menu, its sections' and submenus' too."""
        menu, found = menu or self.window.menu.popover.get_menu_model(), set()
        for i in range(menu.get_n_items()):
            action = menu.get_item_attribute_value(i, 'action', None)
            if action:
                found.add(action.get_string())
            for link in ('section', 'submenu'):
                if menu.get_item_link(i, link):
                    found |= self.actions(menu.get_item_link(i, link))
        return found

    def test_a_second_screen_plugged_in_or_unplugged_updates_the_menu(self):
        self.assertTrue(self.window.layer)
        self.plugged(self.window.monitor, NS(get_connector=lambda: 'HDMI-9'))
        self.assertIn('app.next-screen', self.actions())
        self.plugged(self.window.monitor)
        self.assertNotIn('app.next-screen', self.actions())



@unittest.skipIf(nc is None, SKIP)
class LayerShellTests(unittest.TestCase):
    """On X11 (Ubuntu 22.04's default session in the lab) NowCaption asked gtk4-layer-shell
    whether it was supported, and it logged "CRITICAL init_and_get_layer_shell_global: assertion
    'GDK_IS_WAYLAND_DISPLAY (gdk_display)' failed". Only a Wayland display is asked now."""

    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def asking(self):
        shell, asked = FakeLayerShell(), []
        shell.is_supported = lambda: asked.append(True) or True
        patcher = patch.object(caption_window.layer_shell, 'LayerShell', shell)
        patcher.start()
        self.addCleanup(patcher.stop)
        return asked

    def test_on_x11_layer_shell_is_never_asked_and_the_window_floats(self):
        asked = self.asking()  # the test display is X11
        self.assertFalse(caption_window.layer_shell.supported())
        window = caption_window.CaptionWindow(self.app)
        self.addCleanup(window.destroy)
        self.addCleanup(window.disconnect_monitors)
        self.assertFalse(window.layer)
        self.assertEqual(asked, [])
        self.assertFalse(caption_window.layer_shell.on_wayland())

    def test_on_wayland_layer_shell_is_asked(self):
        asked = self.asking()
        with patch.object(caption_window.layer_shell, 'on_wayland', lambda: True):
            self.assertTrue(caption_window.layer_shell.supported())
        self.assertEqual(asked, [True])


if __name__ == '__main__':
    unittest.main(verbosity=2)
