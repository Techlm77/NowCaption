"""A window's first height, kept within its screen: a height that suits a desktop monitor runs off
a laptop's 1366x768 or 1280x720 screen. The windows that use it scroll their content, so any
height fits. No widgets of its own."""
from __future__ import annotations

from typing import TYPE_CHECKING

import gi

gi.require_version('Gtk', '4.0')
from gi.repository import Gtk

from ..style import BOTTOM_GAP

if TYPE_CHECKING:  # for annotations only
    from gi.repository import Gdk

# The most of its screen's height a window opens with. On Wayland GTK sees only the whole screen,
# not the panels on it, so the rest is left for them: GNOME's top bar, a Plasma panel or a dock.
SCREEN_SHARE = 0.85
LEAST = 400  # px: a window keeps clear of the captions only down to this height


def fit_height(window: Gtk.Window, height: int, clear: int = 0) -> None:
    """Have window open height tall, or SCREEN_SHARE of its screen's height on a screen too short
    for that, so its bottom never runs off the screen; and clear of this many px at the bottom of
    the screen, where the captions float (captions_room). Only its first height: the window can
    still be made taller by hand."""
    window.set_property('default-height', height)
    window.connect('realize', on_realize, height, clear)


def captions_room(app) -> int:
    """How much of the bottom of the screen the captions take: 0 unless they float where they started."""
    captions, settings = app.window, app.settings
    if not captions or settings.get('position') != 'floating' or settings.get('y') >= 0:
        return 0
    return captions.box_height() + BOTTOM_GAP


def on_realize(window, height, clear):
    """The window has a surface: fit it to the screen GTK expects it on. Until the desktop shows
    the window, GTK can only guess which screen that is, so fit it again once it is shown."""
    surface = window.get_surface()
    fit(window, window.get_display().get_monitor_at_surface(surface), height, clear)
    surface.connect('enter-monitor', on_enter_monitor, height, clear)


def on_enter_monitor(surface, monitor, height, clear):
    """The window is shown on its first screen: fit it to that one. Only the first, so a window
    the user has moved to another screen keeps its size."""
    surface.disconnect_by_func(on_enter_monitor)
    window = Gtk.Native.get_for_surface(surface)
    if window:
        fit(window, monitor, height, clear)


def fit(window: Gtk.Window, monitor: Gdk.Monitor | None, height: int, clear: int = 0) -> None:
    """Make window's default height height, or SCREEN_SHARE of monitor's height if that is less, or what
    leaves clear px free under it: desktops open a window in the middle, so as much is left above it."""
    if monitor:
        screen = monitor.get_geometry().height
        height = min(height, int(screen * SCREEN_SHARE), max(LEAST, screen - 2 * clear))
    window.set_property('default-height', height)
