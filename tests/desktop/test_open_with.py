#!/usr/bin/env python3
"""Show in Open with (issues #17 and #18): NowCaption is added to the user's own mimeapps.list for the
files it reads, and nothing then opens differently on a double click. Needs PyGObject.

Apps of the test's own (two players, a text editor, an AppImage's entry as Gear Lever writes it) come
before the system's, and a mimeapps.list of theirs names a default; what opens what is asked of GLib in
a process of its own each time, as this one keeps what it has read.
"""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import support.sandbox  # private XDG folders and a quiet log for this process

# GLib reads these once, before its first use: set them before anything imports it.
OWN = 'io.github.Techlm77.NowCaption.desktop'
APPS = Path(support.sandbox.HOME) / 'apps'
APPIMAGE = Path(support.sandbox.HOME) / 'My Apps' / 'NowCaption.AppImage'
os.environ['XDG_DATA_DIRS'] = f'{APPS}:{os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"}'
os.environ['XDG_CURRENT_DESKTOP'] = 'GNOME'
DESKTOP = '[Desktop Entry]\nType=Application\nName={name}\nExec={exec}\n{types}'
ENTRIES = {
    Path(os.environ['XDG_DATA_HOME'], 'applications', OWN): ('NowCaption', 'true %F', ''),
    APPS / 'applications' / 'test-player-a.desktop':
        ('Player A', 'true %U', 'MimeType=video/mp4;audio/mpeg;video/webm;text/plain;\n'),
    APPS / 'applications' / 'test-player-b.desktop': ('Player B', 'true %U', 'MimeType=video/mp4;audio/mpeg;\n'),
    APPS / 'applications' / 'test-editor.desktop': ('Editor', 'true %F', 'MimeType=text/plain;\n'),
    Path(os.environ['XDG_DATA_HOME'], 'applications', 'gearlever_nowcaption.desktop'):
        ('NowCaption', f'"{APPIMAGE}" %F', ''),
}
for _path, (_name, _exec, _types) in ENTRIES.items():
    _path.parent.mkdir(parents=True, exist_ok=True)
    _path.write_text(DESKTOP.format(name=_name, exec=_exec, types=_types))
(APPS / 'applications' / 'mimeapps.list').write_text('[Default Applications]\naudio/mpeg=test-player-b.desktop;\n')
APPIMAGE.parent.mkdir()
APPIMAGE.write_text('#!/bin/sh\n')
APPIMAGE.chmod(0o755)

from support.gtk import SKIP, nc  # noqa: E402

if nc:  # GTK is there
    from gi.repository import GLib

    from nowcaption.desktop import open_with
else:
    open_with = None

SEEN = '''
import json, sys
from gi.repository import Gio
answer = {}
for kind in json.loads(sys.argv[1]):
    default = Gio.AppInfo.get_default_for_type(kind, False)
    listed = Gio.AppInfo.get_recommended_for_type(kind)
    answer[kind] = [default and default.get_id(), sorted(app.get_id() for app in listed)]
print(json.dumps(answer))
'''


def seen(kinds):
    """For each type: the app a double click opens, and the apps under Open with, as a new process sees them."""
    done = subprocess.run([sys.executable, '-c', SEEN, json.dumps(kinds)], capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def everything(name):
    """Every GStreamer element is there."""
    return True


@unittest.skipIf(open_with is None, SKIP)
class OpenWithTests(unittest.TestCase):
    def setUp(self):
        open_with.turn_off()
        open_with.user_list().unlink(missing_ok=True)

    def record(self):
        return json.loads(open_with.record_path().read_text())

    def test_nothing_opens_differently_and_nowcaption_is_under_open_with(self):
        kinds = open_with.readable(everything)
        before = seen(kinds)
        self.assertEqual(open_with.turn_on('io.github.Techlm77.NowCaption', everything), (True, ''))
        after, record = seen(kinds), self.record()
        self.assertTrue(record['added'])
        for kind in kinds:
            self.assertEqual(after[kind][0], before[kind][0], f'what opens {kind}')
        for kind in record['added']:
            self.assertIsNotNone(before[kind][0], f'{kind}: nothing opened it, so NowCaption would')
            self.assertIn(OWN, after[kind][1], kind)
        self.assertIn('audio/mpeg', record['added'])
        self.assertNotIn('audio/mpeg', record['defaults'])  # a mimeapps.list names what opens it: nothing to write down
        open_with.turn_off()
        self.assertEqual(seen(kinds), before)
        self.assertFalse(open_with.user_list().exists())  # there was none before
        self.assertFalse(open_with.is_on())

    def test_turning_it_off_leaves_the_users_own_list_as_it_was(self):
        text = ('# mine\n[Default Applications]\nvideo/webm=test-player-a.desktop;\n\n'
                '[Added Associations]\nvideo/mp4=test-player-b.desktop;\n')
        keys = GLib.KeyFile()
        keys.load_from_data(text, len(text.encode()), open_with.FLAGS)
        mine = keys.to_data()[0]
        open_with.user_list().write_text(mine)
        open_with.turn_on('io.github.Techlm77.NowCaption', everything)
        listed = open_with.strings(open_with.load(open_with.user_list()), open_with.ADDED, 'video/mp4')
        self.assertEqual(listed[0], 'test-player-b.desktop')  # the user's order kept, NowCaption last
        self.assertEqual(listed[-1], OWN)
        open_with.turn_off()
        self.assertEqual(open_with.user_list().read_text(), mine)

    def test_a_default_the_user_chooses_later_stays(self):
        open_with.turn_on('io.github.Techlm77.NowCaption', everything)
        written = self.record()['defaults']
        if not written:
            self.skipTest('every type has a default named here')
        kind = next(iter(written))
        keys = open_with.load(open_with.user_list())
        keys.set_string_list(open_with.DEFAULTS, kind, ['test-editor.desktop'])
        open_with.user_list().write_text(keys.to_data()[0])
        open_with.turn_off()
        self.assertEqual(open_with.strings(open_with.load(open_with.user_list()), open_with.DEFAULTS, kind),
                         ['test-editor.desktop'])

    def test_only_what_this_computer_reads(self):
        kinds = open_with.readable(lambda name: name == 'qtdemux')
        self.assertIn('text/plain', kinds)
        self.assertIn('video/mp4', kinds)
        self.assertNotIn('audio/mpeg', kinds)
        self.assertNotIn('video/webm', kinds)

    def test_where_it_is_not_offered(self):
        with patch.object(open_with, 'in_flatpak', lambda: True):
            self.assertEqual(open_with.turn_on('io.github.Techlm77.NowCaption'), (False, open_with.IN_FLATPAK))
        with patch.dict(os.environ, XDG_CURRENT_DESKTOP='KDE'):
            self.assertEqual(open_with.desktop_id('io.github.Techlm77.NowCaption'), (None, open_with.ON_PLASMA))
        self.assertFalse(open_with.is_on())

    def test_the_appimage_uses_the_entry_that_starts_it(self):
        with patch.dict(os.environ, APPIMAGE=str(APPIMAGE)):
            self.assertEqual(open_with.desktop_id('io.github.Techlm77.NowCaption'),
                             ('gearlever_nowcaption.desktop', ''))
        with patch.dict(os.environ, APPIMAGE='/elsewhere/NowCaption.AppImage'):
            self.assertEqual(open_with.desktop_id('io.github.Techlm77.NowCaption'),
                             (None, open_with.NO_APPIMAGE_ENTRY))


if __name__ == '__main__':
    unittest.main()
