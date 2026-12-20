#!/usr/bin/env python3
"""Starting NowCaption at login (issue #5), outside the Flatpak, where it writes its own
autostart file. Needs PyGObject.
"""
import os
import tempfile
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from support.gtk import SKIP, nc

if nc:  # GTK is there
    from gi.repository import Gio

    from nowcaption.desktop import autostart, portal
else:
    autostart = None


@unittest.skipIf(autostart is None, SKIP)
class AutostartTests(unittest.TestCase):
    def test_exec_quotes_paths_with_spaces(self):
        self.assertEqual(autostart.desktop_exec(['/home/me/My Apps/NowCaption.AppImage']),
                         '"/home/me/My Apps/NowCaption.AppImage"')
        self.assertEqual(autostart.desktop_exec(['nowcaption']), 'nowcaption')
        self.assertEqual(autostart.desktop_exec(['a$b']), '"a\\$b"')

    def test_outside_the_flatpak_a_file_is_written_and_removed(self):
        with patch.dict(os.environ, XDG_CONFIG_HOME=tempfile.mkdtemp(), APPIMAGE='/opt/My Apps/NowCaption.AppImage'), \
                patch.object(autostart, 'in_flatpak', lambda: False):
            auto = autostart.Autostart(None, 'io.github.Techlm77.NowCaption')
            results = []
            auto.set(True, lambda on, message: results.append((on, message)))
            text = auto.path().read_text()
            self.assertIn('Exec="/opt/My Apps/NowCaption.AppImage"\n', text)
            auto.set(False, lambda on, message: results.append((on, message)))
            self.assertFalse(auto.path().exists())
            self.assertEqual(results, [(True, ''), (False, '')])

    def ask(self, code, results):
        """What the Flatpak's switch is told when the portal answers so."""
        told = []
        portal = NS(request=lambda interface, method, make_args, on_response: on_response(code, results))
        with patch.object(autostart, 'in_flatpak', lambda: True):
            autostart.Autostart(portal, 'io.github.Techlm77.NowCaption').set(True, lambda *news: told.append(news))
        return told[0]

    def test_a_desktop_without_the_portal_gets_advice_not_an_error_from_d_bus(self):
        """labwc, Sway and others, seen in the lab with 1.2.23."""
        on, message = self.ask(2, {'error': 'GDBus.Error:org.freedesktop.DBus.Error.UnknownMethod: No such interface',
                                   'missing': True})
        self.assertFalse(on)
        self.assertIn('flatpak run io.github.Techlm77.NowCaption', message)
        self.assertNotIn('GDBus', message)
        self.assertEqual(self.ask(2, {'error': 'busy', 'missing': False}),
                         (False, 'The desktop did not allow it: busy'))
        self.assertEqual(self.ask(0, {'autostart': True}), (True, ''))

    def test_only_an_unknown_portal_counts_as_missing(self):
        error = autostart.GLib.Error.new_literal
        for code, missing in ((Gio.DBusError.UNKNOWN_METHOD, True), (Gio.DBusError.UNKNOWN_INTERFACE, True),
                              (Gio.DBusError.ACCESS_DENIED, False), (Gio.DBusError.TIMEOUT, False)):
            self.assertEqual(portal.missing(error(Gio.dbus_error_quark(), 'x', code)), missing, code)


if __name__ == '__main__':
    unittest.main(verbosity=2)
