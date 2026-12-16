#!/usr/bin/env python3
"""The profanity filter's lists (src/nowcaption/engine/profanity-lists/) go into every package: the
Flatpak, the AppImage and the Arch, Debian, Fedora/openSUSE and Nix packages copy src/nowcaption
whole, and a wheel takes them as package data. Their licence is credited where each package
installs its licences: MODEL-LICENSES.md and the Debian copyright file.

No models, GTK or audio needed.
"""
import re
import unittest
from pathlib import Path

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption.engine import profanity

ROOT = Path(__file__).resolve().parents[2]  # the repository
LISTS = 'src/nowcaption/engine/profanity-lists'
# Each package's build, and the line in it that copies the app's code with everything beside it.
BUILDS = {
    'io.github.Techlm77.NowCaption.yml': 'cp -r src/nowcaption /app/share/nowcaption/',
    'tools/build-appimage.sh': 'cp -a src/nowcaption "$DIST/"',
    'packaging/arch/PKGBUILD': 'cp -R src/nowcaption "$share/"',
    'packaging/debian/debian/rules': 'cp -R src/nowcaption $(SHARE)/',
    'packaging/rpm/nowcaption.spec': 'cp -R src/nowcaption "$share/"',
    'packaging/nix/package.nix': 'cp -R src/nowcaption "$share/"',
}


class ProfanityListPackagingTests(unittest.TestCase):
    def test_the_lists_are_where_the_filter_reads_them(self):
        self.assertEqual(profanity.LISTS, ROOT / LISTS)
        self.assertTrue((ROOT / LISTS / 'left-out.txt').is_file())
        self.assertTrue((ROOT / LISTS / 'NOTICE.txt').is_file())

    def test_every_package_copies_the_app_with_its_lists(self):
        for build, copy in BUILDS.items():
            self.assertIn(copy, (ROOT / build).read_text(), build)

    def test_a_wheel_takes_them_as_package_data(self):
        text = (ROOT / 'pyproject.toml').read_text()
        data = re.search(r'^"nowcaption\.engine" = \[(.*)\]$', text, re.M).group(1)
        self.assertIn('"profanity-lists/*.txt"', data)

    def test_their_licence_is_credited(self):
        licences = (ROOT / 'MODEL-LICENSES.md').read_text()
        self.assertIn('List of Dirty, Naughty, Obscene, and Otherwise Bad Words', licences)
        self.assertIn('`src/nowcaption/engine/profanity-lists/`', licences)
        copyright_file = (ROOT / 'packaging/debian/debian/copyright').read_text()
        stanza = next(p for p in copyright_file.split('\n\n') if p.startswith(f'Files: {LISTS}/*\n'))
        self.assertIn('License: CC-BY-4.0', stanza)
        self.assertIn('commit 5faf2ba', stanza)


if __name__ == '__main__':
    unittest.main(verbosity=2)
