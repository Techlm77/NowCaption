#!/usr/bin/env python3
"""Docked captions on the edge of a floating Plasma panel (1.2.1): the panel stops floating while
they are there, as it does for a window that touches it, and floats again when they leave or
NowCaption quits, also after a crash.

A fake session bus stands in for Plasma, and PANELS_SCRIPT runs in Node.js against fake panels
(skipped where Node.js is not installed). Needs PyGObject's GLib; no GTK window, audio server or
models.
"""
import json
import shutil
import subprocess
import unittest

from gi.repository import GLib

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption.desktop import plasma


class FakeSettings:
    def __init__(self, unfloated=''):
        self.values = {'unfloated': unfloated}

    def get(self, key):
        return self.values[key]

    def set(self, key, value):
        self.values[key] = value


class FakeBus:
    """Plasma's evaluateScript: records each script and answers with what it would print."""
    def __init__(self, reply='[]', error=None):
        self.scripts, self.reply, self.error = [], reply, error

    def call_sync(self, name, path, iface, method, params, reply_type, flags, timeout, cancellable):
        self.scripts.append((name, path, iface, method, params.unpack()[0]))
        if self.error:
            raise self.error
        return GLib.Variant('(s)', (self.reply,))


def panel_float(unfloated='', reply='[]', error=None):
    p = plasma.PanelFloat(FakeSettings(unfloated))
    p.bus = FakeBus(reply, error)
    return p


def values(script):
    """OURS, EDGE and OUTPUT as the script was given them."""
    lines = {line.split(' = ')[0][4:]: line.split(' = ')[1].split(';')[0]
             for line in script.splitlines() if line.startswith('var ') and ' = ' in line}
    return json.loads(lines['OURS']), json.loads(lines['EDGE']), json.loads(lines['OUTPUT'])


class PanelFloatTests(unittest.TestCase):
    def test_docking_asks_plasma_and_remembers_the_panels_it_changed(self):
        p = panel_float(reply='[98]')
        p.dock('bottom', 'DP-1')
        name, path, iface, method, script = p.bus.scripts[0]
        self.assertEqual((name, path, iface, method),
                         ('org.kde.plasmashell', '/PlasmaShell', 'org.kde.PlasmaShell', 'evaluateScript'))
        self.assertEqual(values(script), ([], 'bottom', 'DP-1'))
        self.assertEqual(p.settings.get('unfloated'), '98')

    def test_the_same_dock_again_asks_nothing(self):
        p = panel_float(reply='[98]')
        p.dock('bottom', 'DP-1')
        p.dock('bottom', 'DP-1')
        self.assertEqual(len(p.bus.scripts), 1)

    def test_leaving_the_edge_floats_the_remembered_panels_again(self):
        p = panel_float(reply='[98]')
        p.dock('bottom', 'DP-1')
        p.bus.reply = '[]'
        p.dock('top', 'DP-1')
        self.assertEqual(values(p.bus.scripts[1][4]), ([98], 'top', 'DP-1'))
        self.assertEqual(p.settings.get('unfloated'), '')

    def test_floating_captions_with_nothing_remembered_ask_nothing(self):
        p = panel_float()
        p.dock(None)
        p.stop()
        self.assertEqual(p.bus.scripts, [])

    def test_the_first_start_after_a_crash_floats_remembered_panels_again(self):
        p = panel_float(unfloated='98,120')
        p.dock(None)
        self.assertEqual(values(p.bus.scripts[0][4]), ([98, 120], '', ''))
        self.assertEqual(p.settings.get('unfloated'), '')

    def test_quitting_floats_them_again(self):
        p = panel_float(reply='[98]')
        p.dock('left', 'HDMI-A-1')
        p.bus.reply = '[]'
        p.stop()
        self.assertEqual(values(p.bus.scripts[-1][4]), ([98], '', ''))
        self.assertEqual(p.settings.get('unfloated'), '')

    def test_without_plasma_nothing_changes(self):
        error = GLib.Error.new_literal(GLib.quark_from_string('g-dbus-error-quark'),
                                       'The name is not activatable', 2)
        p = panel_float(unfloated='98', error=error)
        p.dock('bottom', 'DP-1')
        p.stop()
        self.assertEqual(p.settings.get('unfloated'), '98')

    def test_a_reply_that_is_not_the_list_changes_nothing(self):
        for reply in ('', 'TypeError: panels is not a function', '{"98": true}'):
            p = panel_float(unfloated='98', reply=reply)
            p.dock('bottom', 'DP-1')
            self.assertEqual(p.settings.get('unfloated'), '98', reply)

    def test_without_a_session_bus_nothing_is_asked(self):
        p = panel_float(reply='[98]')
        p.bus = None
        p.dock('bottom', 'DP-1')
        self.assertEqual(p.settings.get('unfloated'), '')


@unittest.skipUnless(shutil.which('node'), 'Node.js runs the Plasma script')
class PanelsScriptTests(unittest.TestCase):
    """PANELS_SCRIPT in Node.js, with panels() and screenForConnector() as Plasma 6 has them."""
    SCREENS = {'DP-1': 0, 'DP-2': 1}

    def run_script(self, panels, ours=(), edge='', output='', plasma5=False):
        script = plasma.PANELS_SCRIPT % tuple(map(json.dumps, (list(ours), edge, output)))
        harness = (
            f'const state = {json.dumps(panels)};\n'
            f'const PLASMA5 = {json.dumps(plasma5)};\n'
            'const printed = [];\n'
            'function print(s) { printed.push(s); }\n'
            'function panels() {\n'
            '  return state.map(function (s) {\n'
            '    const p = {id: s.id, location: s.location, screen: s.screen};\n'
            '    if (!PLASMA5) Object.defineProperty(p, "floating", '
            '{get: () => s.floating, set: v => { s.floating = v; }});\n'
            '    return p;\n'
            '  });\n'
            '}\n'
            + ('' if plasma5 else 'function screenForConnector(c) '
               f'{{ const s = {json.dumps(self.SCREENS)}; return c in s ? s[c] : -1; }}\n')
            + script
            + '\nconsole.log(JSON.stringify({printed: printed, state: state}));\n')
        out = subprocess.run(['node', '-e', harness], capture_output=True, text=True, check=True).stdout
        result = json.loads(out)
        return json.loads(result['printed'][-1]), {s['id']: s['floating'] for s in result['state']}

    def panels(self):
        return [{'id': 1, 'location': 'bottom', 'screen': 0, 'floating': True},
                {'id': 2, 'location': 'bottom', 'screen': 1, 'floating': True},
                {'id': 3, 'location': 'top', 'screen': 0, 'floating': True},
                {'id': 4, 'location': 'bottom', 'screen': 0, 'floating': False}]

    def test_only_floating_panels_on_the_docked_edge_and_screen_stop_floating(self):
        now, floating = self.run_script(self.panels(), edge='bottom', output='DP-1')
        self.assertEqual(now, [1])
        self.assertEqual(floating, {1: False, 2: True, 3: True, 4: False})

    def test_a_panel_the_user_keeps_from_floating_is_left_alone(self):
        now, floating = self.run_script(self.panels(), edge='bottom', output='DP-1')
        self.assertNotIn(4, now)
        now, floating = self.run_script(self.panels(), ours=now, edge='', output='')
        self.assertEqual(now, [])
        self.assertFalse(floating[4])

    def test_panels_float_again_when_the_captions_leave(self):
        panels = self.panels()
        panels[0]['floating'] = False
        now, floating = self.run_script(panels, ours=[1], edge='top', output='DP-1')
        self.assertEqual(now, [3])
        self.assertEqual(floating, {1: True, 2: True, 3: False, 4: False})

    def test_docked_again_on_the_same_edge_the_panel_stays_ours(self):
        panels = self.panels()
        panels[0]['floating'] = False
        now, floating = self.run_script(panels, ours=[1], edge='bottom', output='DP-1')
        self.assertEqual(now, [1])
        self.assertFalse(floating[1])

    def test_without_a_screen_name_every_screen_counts(self):
        now, _ = self.run_script(self.panels(), edge='bottom', output='')
        self.assertEqual(now, [1, 2])

    def test_an_unknown_screen_touches_no_panel(self):
        now, floating = self.run_script(self.panels(), edge='bottom', output='HDMI-A-9')
        self.assertEqual(now, [])
        self.assertTrue(floating[1])

    def test_plasma_5_has_no_floating_to_change(self):
        now, _ = self.run_script(self.panels(), edge='bottom', output='DP-1', plasma5=True)
        self.assertEqual(now, [])



class FakeKWin:
    """FullscreenWatch's KWin calls: records each one and answers at once."""
    def __init__(self):
        self.calls = []

    def call(self, method, args, done=None, sync=False):
        self.calls.append((method, args))
        if done:
            done()


class KeyboardReturnTests(unittest.TestCase):
    def test_the_script_is_reloaded_and_started_each_time(self):
        kwin = FakeKWin()
        keyboard = plasma.KeyboardReturn(kwin)
        keyboard.give_back()
        path, name = kwin.calls[1][1][1]
        with open(path) as f:
            self.assertIn('var CLOSED = false;', f.read())
        keyboard.give_back(closed=True)
        methods = [method for method, _ in kwin.calls]
        self.assertEqual(methods, ['unloadScript', 'loadScript', 'start'] * 2)
        self.assertEqual(name, plasma.KeyboardReturn.NAME)
        with open(path) as f:
            self.assertEqual(f.read(), plasma.KEYBOARD_SCRIPT % 'true')


@unittest.skipUnless(shutil.which('node'), 'Node.js runs the KWin script')
class KeyboardScriptTests(unittest.TestCase):
    """KEYBOARD_SCRIPT in Node.js, against a workspace as KWin 6 (or 5.27) has it."""
    CAPTIONS = {'id': 'captions', 'caption': '', 'desktopFileName': '', 'normalWindow': True}

    def run_script(self, windows, active='captions', kwin5=False, desktop='d1', activity='a1', closed=False):
        """windows: bottom to top. Returns the id of the active window afterwards."""
        script = plasma.KEYBOARD_SCRIPT % json.dumps(closed)
        harness = (
            f'const KWIN5 = {json.dumps(kwin5)};\n'
            f'const list = {json.dumps(windows)};\n'
            'const byId = {};\n'
            'list.forEach(function (w) {\n'
            '  if (KWIN5) {\n'
            '    w.desktop = w.desktops ? (w.desktops.length ? w.desktops[0] : -1) : 1;\n'
            '    delete w.desktops;\n'
            '  }\n'
            '  byId[w.id] = w;\n'
            '});\n'
            f'let current = byId[{json.dumps(active)}] || null;\n'
            'const workspace = {stackingOrder: list, currentActivity: '
            f'{json.dumps(activity)}, currentDesktop: KWIN5 ? 1 : {json.dumps(desktop)}}};\n'
            'Object.defineProperty(workspace, KWIN5 ? "activeClient" : "activeWindow", '
            '{get: () => current, set: w => { current = w; }});\n'
            + script
            + '\nconsole.log(JSON.stringify(current ? current.id : null));\n')
        out = subprocess.run(['node', '-e', harness], capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def window(self, id, **kw):
        w = {'id': id, 'caption': id + ' - app', 'desktopFileName': 'org.example.' + id, 'normalWindow': True,
             'desktops': ['d1'], 'activities': []}
        w.update(kw)
        return w

    def test_the_keyboard_goes_back_to_the_top_window(self):
        windows = [self.window('below'), self.window('editor'), dict(self.CAPTIONS)]
        self.assertEqual(self.run_script(windows), 'editor')

    def test_a_window_that_has_the_keyboard_keeps_it(self):
        windows = [self.window('editor'), self.window('options'), dict(self.CAPTIONS)]
        self.assertEqual(self.run_script(windows, active='options'), 'options')

    def test_panels_minimised_kept_above_and_other_desktops_are_passed_over(self):
        windows = [self.window('editor'),
                   self.window('elsewhere', desktops=['d2']),
                   self.window('other-activity', activities=['a2']),
                   self.window('minimised', minimized=True),
                   self.window('picture-in-picture', keepAbove=True),
                   self.window('panel', specialWindow=True, normalWindow=False),
                   self.window('menu', normalWindow=False),
                   dict(self.CAPTIONS)]
        self.assertEqual(self.run_script(windows), 'editor')

    def test_a_dialog_and_a_window_on_every_desktop_count(self):
        self.assertEqual(self.run_script([self.window('editor'), self.window('ask', normalWindow=False, dialog=True),
                                          dict(self.CAPTIONS)]), 'ask')
        self.assertEqual(self.run_script([self.window('editor'), self.window('sticky', desktops=[], onAllDesktops=True),
                                          dict(self.CAPTIONS)]), 'sticky')

    def test_nothing_to_give_it_to_changes_nothing(self):
        self.assertEqual(self.run_script([self.window('elsewhere', desktops=['d2']), dict(self.CAPTIONS)]),
                         'captions')
        self.assertIsNone(self.run_script([self.window('editor')], active=None))

    def test_after_a_window_of_ours_closed_the_keyboard_goes_back_even_if_nothing_has_it(self):
        """More options closed: KWin hands the keyboard to the captions, which no longer take it."""
        windows = [self.window('editor'), self.window('options', deleted=True), dict(self.CAPTIONS)]
        self.assertEqual(self.run_script(windows, active=None, closed=True), 'editor')
        self.assertEqual(self.run_script(windows, closed=True), 'editor')
        self.assertEqual(self.run_script(windows, active='editor', closed=True), 'editor')
        windows = [self.window('editor'), self.window('browser'), dict(self.CAPTIONS)]
        self.assertEqual(self.run_script(windows, active='editor', closed=True), 'editor')  # the user chose it

    def test_kwin_5_has_clients_and_desktop_numbers(self):
        windows = [self.window('editor', desktops=[1]), self.window('elsewhere', desktops=[2]), dict(self.CAPTIONS)]
        self.assertEqual(self.run_script(windows, kwin5=True), 'editor')

if __name__ == '__main__':
    unittest.main(verbosity=2)
