"""What X11 lets the captions' window do without layer shell: stay above other windows, fullscreen
ones included, and choose its place. GTK 4 can no longer ask for either, but every X11 window
manager still takes the requests (_NET_WM_STATE_ABOVE is what "Always on Top" in a window's menu
sets), so they are sent here with Xlib. GNOME has no layer shell and gives Wayland windows no other
way, so launch.py starts NowCaption through XWayland there. All of this does nothing on Wayland."""
from __future__ import annotations

import ctypes
import logging
from collections.abc import Iterator
from contextlib import contextmanager

import gi

gi.require_version('Gtk', '4.0')
from gi.repository import GLib, Gtk

try:
    gi.require_version('GdkX11', '4.0')
    from gi.repository import GdkX11
except (ValueError, ImportError):  # GTK built without X11
    GdkX11 = None

CLIENT_MESSAGE, FORMAT = 33, 32  # Xlib's ClientMessage, its data as longs
TO_WINDOW_MANAGER = 1 << 20 | 1 << 19  # SubstructureRedirectMask | SubstructureNotifyMask
REMOVE, ADD, FROM_APPLICATION = 0, 1, 1  # _NET_WM_STATE_REMOVE, _ADD and the source, in the EWMH specification
QUIET_MS = 800  # long enough for the window manager to have shown the window

log = logging.getLogger(__name__)


class ClientMessage(ctypes.Structure):
    """Xlib's XClientMessageEvent."""
    _fields_ = [('type', ctypes.c_int), ('serial', ctypes.c_ulong), ('send_event', ctypes.c_int),
                ('display', ctypes.c_void_p), ('window', ctypes.c_ulong), ('message_type', ctypes.c_ulong),
                ('format', ctypes.c_int), ('data', ctypes.c_long * 5)]


class Event(ctypes.Union):
    """Xlib's XEvent, which is larger than any one event."""
    _fields_ = [('client', ClientMessage), ('pad', ctypes.c_long * 24)]


def xlib() -> ctypes.CDLL:
    """libX11, which GTK has loaded already, with the types of the functions used here."""
    x = ctypes.CDLL('libX11.so.6')
    pointer, window, number = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int
    for name, result, *arguments in (
            ('XOpenDisplay', pointer, ctypes.c_char_p), ('XCloseDisplay', number, pointer),
            ('XDefaultRootWindow', window, pointer), ('XInternAtom', window, pointer, ctypes.c_char_p, number),
            ('XSendEvent', number, pointer, window, number, ctypes.c_long, ctypes.POINTER(Event)),
            ('XMoveWindow', number, pointer, window, number, number),
            ('XTranslateCoordinates', number, pointer, window, window, number, number,
             ctypes.POINTER(number), ctypes.POINTER(number), ctypes.POINTER(window))):
        function = getattr(x, name)
        function.restype, function.argtypes = result, arguments
    return x


@contextmanager
def connection(window: Gtk.Window) -> Iterator[tuple | None]:
    """Xlib, a connection of our own to window's display, and window's X11 ID; None unless the
    window shows on X11. What GTK has asked for so far reaches the window manager first."""
    surface = window.get_surface()
    if GdkX11 is None or not isinstance(surface, GdkX11.X11Surface) or not window.get_mapped():
        yield None
        return
    window.get_display().sync()
    try:
        x = xlib()
        display = x.XOpenDisplay(window.get_display().get_name().encode())
    except OSError as e:  # no libX11.so.6 by that name
        log.warning('the captions may go behind other windows: %s', e)
        display = None
    if not display:
        yield None
        return
    try:
        yield x, display, surface.get_xid()
    finally:
        x.XCloseDisplay(display)  # sends what was asked first


def change_state(window: Gtk.Window, change: int, state: bytes) -> None:
    """Ask the window manager to ADD one of the _NET_WM_STATE_ states to window, or REMOVE it."""
    with connection(window) as connected:
        if not connected:
            return
        x, display, xid = connected
        event = Event()
        event.client.type, event.client.window, event.client.format = CLIENT_MESSAGE, xid, FORMAT
        event.client.message_type = x.XInternAtom(display, b'_NET_WM_STATE', False)
        event.client.data[:] = [change, x.XInternAtom(display, b'_NET_WM_STATE_' + state, False), 0,
                                FROM_APPLICATION, 0]
        x.XSendEvent(display, x.XDefaultRootWindow(display), False, TO_WINDOW_MANAGER, ctypes.byref(event))


def keep_above(window: Gtk.Window) -> None:
    """Keep window above others. Window managers forget this once it is hidden: ask each time it shows."""
    change_state(window, ADD, b'ABOVE')


def show_quietly(window: Gtk.Window) -> None:
    """Show window, hidden until now, without taking the keyboard from the window that has it: there,
    keys meant for that one, Alt+F4 among them, would go to the captions. A window manager shows one
    that nobody used (user time 0) that way, but GNOME then says "NowCaption" is ready, as for any
    window that waits for attention, unless it is kept off the taskbar meanwhile."""
    surface = window.get_surface()
    if GdkX11 is None or not isinstance(surface, GdkX11.X11Surface):
        window.set_visible(True)
        return
    surface.set_user_time(0)
    surface.set_skip_taskbar_hint(True)
    window.set_visible(True)

    def shown():
        if window.get_surface() is surface:  # not closed meanwhile
            change_state(window, REMOVE, b'DEMANDS_ATTENTION')
            surface.set_skip_taskbar_hint(False)
        return GLib.SOURCE_REMOVE
    GLib.timeout_add(QUIET_MS, shown)


def move(window: Gtk.Window, left: int, top: int) -> None:
    """Ask for window's top left corner at left, top, in GTK's coordinates across all screens."""
    with connection(window) as connected:
        if connected:
            x, display, xid = connected
            scale = window.get_surface().get_scale_factor()
            x.XMoveWindow(display, xid, left * scale, top * scale)


def position(window: Gtk.Window) -> tuple[int, int] | None:
    """Where window's top left corner is now, as move() takes it; None unless it shows on X11."""
    with connection(window) as connected:
        if not connected:
            return None
        x, display, xid = connected
        left, top, child = ctypes.c_int(), ctypes.c_int(), ctypes.c_ulong()
        x.XTranslateCoordinates(display, xid, x.XDefaultRootWindow(display), 0, 0,
                                ctypes.byref(left), ctypes.byref(top), ctypes.byref(child))
        scale = window.get_surface().get_scale_factor()
        return left.value // scale, top.value // scale
