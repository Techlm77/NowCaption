#!/usr/bin/env python3
"""The captions on X11, which GNOME uses too (issue #13, "Always on top"): NowCaption starts through
XWayland there, asks the window manager to keep the captions above other windows each time they
show, puts them near the bottom of the screen, and remembers where the user dragged them. The test
display is X11 without a window manager, so a test listens for the request in its place and windows
move at once."""
import ctypes
import os
import time
import unittest
from unittest.mock import patch

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from support.windows import SKIP, nc, shared_app, use_fake_layer_shell

if nc:  # GTK and a display are there
    from gi.repository import Gdk

    from nowcaption import launch
    from nowcaption.style import BOTTOM_GAP
    from nowcaption.ui import caption_window
    from nowcaption.ui.caption_window import x11

    EventP = ctypes.POINTER(x11.Event)


@unittest.skipIf(nc is None, SKIP)
class StartTests(unittest.TestCase):
    def backends(self, desktop):
        """What launch.py tells GTK to use on this desktop; None if it leaves it alone."""
        with (patch.dict(os.environ, {'XDG_CURRENT_DESKTOP': desktop}),
              patch.object(Gdk, 'set_allowed_backends') as chosen):
            launch.prefer_x11_on_gnome()
        return chosen.call_args.args[0] if chosen.called else None

    def test_gnome_starts_on_x11_or_wayland_without_it(self):
        for desktop in ('GNOME', 'ubuntu:GNOME', 'zorin:GNOME', 'GNOME-Classic:GNOME'):
            self.assertEqual(self.backends(desktop), 'x11,wayland', desktop)

    def test_desktops_with_layer_shell_or_x11_already_are_left_alone(self):
        for desktop in ('KDE', 'Hyprland', 'sway', 'COSMIC', 'X-Cinnamon', 'Budgie:GNOME', ''):
            self.assertIsNone(self.backends(desktop), desktop)


@unittest.skipIf(nc is None, SKIP)
class X11WindowTests(unittest.TestCase):
    def setUp(self):
        self.app = shared_app()
        for key in ('x', 'y', 'width'):
            self.app.settings.set(key, -1)
        self.window = self.app.window = caption_window.CaptionWindow(self.app)

    def tearDown(self):
        self.window.disconnect_monitors()
        self.window.destroy()
        self.app.window = None

    def settle(self, seconds=0.2):
        context, end = nc.GLib.MainContext.default(), time.monotonic() + seconds
        while time.monotonic() < end:
            if not context.iteration(False):
                time.sleep(0.005)

    def show(self):
        self.window.present()
        self.settle()

    def default_place(self):
        w, geo = self.window, self.window.monitor.get_geometry()
        return geo.x + (geo.width - w.box_width) // 2, geo.y + geo.height - w.box_height() - BOTTOM_GAP

    def requests(self, action):
        """The _NET_WM_STATE requests the window manager gets while action runs, as (window, data),
        and the data of the two that NowCaption makes: to stay above, and to want no attention."""
        x = x11.xlib()
        x.XSelectInput.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_long]
        x.XSync.argtypes = x.XPending.argtypes = [ctypes.c_void_p]
        x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        x.XNextEvent.argtypes = [ctypes.c_void_p, EventP]
        display = x.XOpenDisplay(Gdk.Display.get_default().get_name().encode())
        self.addCleanup(x.XCloseDisplay, display)
        state = x.XInternAtom(display, b'_NET_WM_STATE', False)
        above, attention = (x.XInternAtom(display, b'_NET_WM_STATE_' + name, False)
                            for name in (b'ABOVE', b'DEMANDS_ATTENTION'))
        x.XSelectInput(display, x.XDefaultRootWindow(display), 1 << 19)  # SubstructureNotifyMask
        x.XSync(display, False)
        action()
        x.XSync(display, False)
        found, event = [], x11.Event()
        while x.XPending(display):
            x.XNextEvent(display, ctypes.byref(event))
            if event.client.type == x11.CLIENT_MESSAGE and event.client.message_type == state:
                found.append((event.client.window, list(event.client.data)))
        return found, [x11.ADD, above, 0, x11.FROM_APPLICATION, 0], [x11.REMOVE, attention, 0, x11.FROM_APPLICATION, 0]

    def test_asks_to_stay_above_each_time_the_captions_show(self):
        for _ in range(2):  # window managers forget it when the window is hidden
            found, wanted, _ = self.requests(self.show)
            self.assertIn((self.window.get_surface().get_xid(), wanted), found)
            self.window.set_visible(False)
            self.settle()

    def test_shown_again_without_taking_the_keyboard_or_asking_for_attention(self):
        """After the teleprompter's Back, Alt+F4 went to the captions on GNOME, and NowCaption quit."""
        self.show()
        self.window.set_visible(False)
        self.settle()
        asked = []
        surface = self.window.get_surface()
        mapped = self.window.connect('map', lambda window: asked.append('shown'))
        self.addCleanup(self.window.disconnect, mapped)
        with (patch.object(type(surface), 'set_user_time', lambda s, t: asked.append(('used', t))),
              patch.object(type(surface), 'set_skip_taskbar_hint', lambda s, skip: asked.append(('skip', skip))),
              patch.object(x11, 'QUIET_MS', 50)):
            found, above, calm = self.requests(lambda: (self.window.show_again(), self.settle()))
        self.assertEqual(asked, [('used', 0), ('skip', True), 'shown', ('skip', False)])
        data = [data for _, data in found]
        self.assertIn(above, data)
        self.assertIn(calm, data[data.index(above):])

    def test_shown_again_and_closed_at_once(self):
        self.show()
        self.window.set_visible(False)
        with patch.object(x11, 'QUIET_MS', 20):
            self.window.show_again()
            self.window.disconnect_monitors()
            self.window.destroy()
            self.settle()
        self.window = self.app.window = caption_window.CaptionWindow(self.app)  # for tearDown

    def test_starts_near_the_bottom_and_new_captions_leave_it_there(self):
        self.show()
        self.assertEqual(x11.position(self.window), self.default_place())
        self.window.show_text('Some words')  # rendering them used to ask for 0, 0
        self.settle()
        self.assertEqual(x11.position(self.window), self.default_place())
        self.window.remember_place()
        self.assertEqual((self.app.settings.get('x'), self.app.settings.get('y')), (-1, -1))

    def test_comes_back_where_it_was_dragged(self):
        self.show()
        x11.move(self.window, 40, 60)  # as the window manager does while the user drags it
        self.settle()
        self.window.remember_place()
        self.assertEqual((self.app.settings.get('x'), self.app.settings.get('y')), (40, 60))
        self.window.set_visible(False)
        self.settle()
        self.show()
        self.assertEqual(x11.position(self.window), (40, 60))

    def test_a_new_text_size_keeps_the_place_it_was_dragged_to(self):
        self.show()
        x11.move(self.window, 40, 60)
        self.settle()
        before = self.app.settings.get('size')
        self.addCleanup(self.app.settings.set, 'size', before)
        self.app.settings.set('size', before + 6)
        self.window.restyle()
        self.settle()
        self.assertEqual(x11.position(self.window), (40, 60))

    def test_reset_position_brings_it_back(self):
        self.show()
        x11.move(self.window, 40, 60)
        self.settle()
        self.window.reset_position()
        self.window.reset_size()  # fits the box again before the window manager may have moved it
        self.settle()
        self.assertEqual(x11.position(self.window), self.default_place())
        self.assertEqual((self.app.settings.get('x'), self.app.settings.get('y')), (-1, -1))

    def test_a_place_off_the_screen_is_brought_back_onto_it(self):
        self.app.settings.set('x', 9000)  # a larger screen, since unplugged
        self.app.settings.set('y', 9000)
        self.show()
        left, top = x11.position(self.window)
        geo = self.window.monitor.get_geometry()
        self.assertLessEqual(left + self.window.box_width, geo.x + geo.width)
        self.assertLessEqual(top + self.window.box_height(), geo.y + geo.height)

    def test_the_0_0_that_resizing_saved_up_to_1_2_20_is_not_a_place(self):
        self.app.settings.set('x', 0)
        self.app.settings.set('y', 0)
        self.show()
        self.assertEqual(x11.position(self.window), self.default_place())

    def test_dragged_into_the_corner_it_comes_back_there(self):
        self.show()  # at 0, 0 until it is placed, as there is no window manager: show it again, placed
        self.window.set_visible(False)
        self.settle()
        self.show()
        x11.move(self.window, 0, 0)
        self.settle()
        self.window.remember_place()
        self.window.set_visible(False)
        self.settle()
        self.show()
        left, top = x11.position(self.window)
        self.assertEqual(left, 0)
        self.assertLessEqual(top, 1)

    def test_resized_it_comes_back_where_it_was(self):
        self.show()
        place, pointer = x11.position(self.window), self.window.pointer
        pointer.resizing = ('e', 0, 0, self.window.box_width, self.window.caption_height())
        pointer.resize_by(-200, 0)
        pointer.on_drag_end(None, -200, 0)
        self.assertEqual((self.app.settings.get('x'), self.app.settings.get('y')), place)
        self.window.set_visible(False)
        self.settle()
        self.show()
        self.assertEqual(x11.position(self.window), place)  # not centred again at its new width

    def test_without_xlib_the_captions_still_show(self):
        with patch.object(x11, 'xlib', side_effect=OSError('no libX11.so.6')), self.assertLogs(x11.log, 'WARNING'):
            self.show()
        self.assertTrue(self.window.get_mapped())
        self.assertIsNotNone(x11.position(self.window))

    def test_with_layer_shell_nothing_is_asked_of_x11(self):
        use_fake_layer_shell(self)
        window = caption_window.CaptionWindow(self.app)
        self.addCleanup(window.destroy)
        self.addCleanup(window.disconnect_monitors)
        with patch.object(x11, 'keep_above') as above, patch.object(x11, 'move') as move:
            window.present()
            self.settle()
            window.remember_place()
        self.assertFalse(above.called or move.called)


if __name__ == '__main__':
    unittest.main(verbosity=2)
