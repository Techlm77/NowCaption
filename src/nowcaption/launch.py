"""Launcher. Loads gtk4-layer-shell before GTK when it is available, so nothing here imports GTK, or
app.py, before preload_layer_shell() has run. On GNOME, picks X11 (prefer_x11_on_gnome). Also keeps
a terminal free of notices about the graphics stack that are not NowCaption's and need nothing done
(quiet_logs)."""
from __future__ import annotations

import ctypes.util
import os
import sys
from pathlib import Path


def preload_layer_shell() -> None:
    """gtk4-layer-shell must load before libwayland-client, so re-exec with LD_PRELOAD once."""
    if os.environ.pop('NOWCAPTION_REEXEC', None):  # restarted below, or by the AppImage
        # Loaded now: programs started from NowCaption (a browser opened from About) get the
        # LD_PRELOAD it started with, without gtk4-layer-shell.
        host = os.environ.pop('NOWCAPTION_HOST_LD_PRELOAD', None)
        if host:
            os.environ['LD_PRELOAD'] = host
        elif host is not None:
            os.environ.pop('LD_PRELOAD', None)
        return
    if not os.environ.get('WAYLAND_DISPLAY'):
        return
    lib = ctypes.util.find_library('gtk4-layer-shell')
    for d in ('/app/lib', '/usr/lib', '/usr/local/lib', '/usr/lib64',
              '/usr/lib/x86_64-linux-gnu', '/usr/lib/aarch64-linux-gnu'):
        if not lib and Path(d, 'libgtk4-layer-shell.so.0').exists():
            lib = str(Path(d, 'libgtk4-layer-shell.so.0'))
    if lib and 'layer-shell' not in os.environ.get('LD_PRELOAD', ''):
        env = dict(os.environ, NOWCAPTION_REEXEC='1',
                   NOWCAPTION_HOST_LD_PRELOAD=os.environ.get('LD_PRELOAD', ''),
                   LD_PRELOAD=(lib + ' ' + os.environ.get('LD_PRELOAD', '')).strip())
        os.execve(sys.executable, [sys.executable, '-m', 'nowcaption'] + sys.argv[1:], env)


def prefer_x11_on_gnome() -> None:
    """GNOME has no layer shell and no other way for a Wayland window to stay above the rest, so the
    captions went behind any window clicked, fullscreen videos included (issue #13). It does keep
    X11 windows on top when they ask (ui/caption_window/x11.py), so run through XWayland there,
    or on Wayland as before without it. GDK_BACKEND, if set, still decides."""
    desktop = os.environ.get('XDG_CURRENT_DESKTOP', '').split(':')  # such as "ubuntu:GNOME"
    if 'GNOME' in desktop and 'Budgie' not in desktop:  # "Budgie:GNOME" has layer shell on Wayland
        import gi
        gi.require_version('Gdk', '4.0')
        from gi.repository import Gdk
        Gdk.set_allowed_backends('x11,wayland')  # before GTK is imported: that connects to the display


# Notices that need nothing done, from libraries under NowCaption: GDK's frame timing warnings
# on Wayland (a GTK quirk with some compositors and high refresh rates; the frame was shown all
# the same). Matched on the start of the message, in that log domain only.
QUIET = (('Gdk', 'Duplicate call to gdk_frame_timings_presented()'),
         ('Gdk', 'gdk_frame_timings_presented() called on discarded frame'))


def quiet(domain: str, message: str) -> bool:
    """Whether a log message is one of QUIET."""
    return any(domain == d and message.startswith(m) for d, m in QUIET)


def _field(field) -> str:
    """A GLib.LogField's value as text: NUL-terminated (length -1) or of its own length."""
    if not field.value:
        return ''
    raw = ctypes.string_at(field.value) if field.length < 0 else ctypes.string_at(field.value, field.length)
    return raw.decode('utf-8', 'replace')


def quiet_logs() -> None:
    """Leave out notices that need nothing done: QUIET, and Mesa's line that the Vulkan driver of a
    new graphics card "is not a conformant Vulkan implementation" (GTK draws with Vulkan; Mesa's own
    switch). NOWCAPTION_DEBUG=1 keeps everything."""
    if os.environ.get('NOWCAPTION_DEBUG'):
        return
    os.environ.setdefault('MESA_VK_IGNORE_CONFORMANCE_WARNING', '1')
    from gi.repository import GLib

    def writer(level, fields, _n_fields, user_data):
        try:
            found = {f.key: f for f in fields if f.key in ('GLIB_DOMAIN', 'MESSAGE')}
            if 'MESSAGE' in found and quiet(_field(found['GLIB_DOMAIN']) if 'GLIB_DOMAIN' in found else '',
                                            _field(found['MESSAGE'])):
                return GLib.LogWriterOutput.HANDLED
        except Exception:  # never lose a message to this filter
            pass
        return GLib.log_writer_default(level, fields, user_data)

    GLib.log_set_writer_func(writer, None)


def main() -> int:
    """Start NowCaption (see preload_layer_shell); returns its exit status."""
    preload_layer_shell()
    quiet_logs()
    prefer_x11_on_gnome()
    from .app import main as run
    return run()
