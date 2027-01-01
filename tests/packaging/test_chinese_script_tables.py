#!/usr/bin/env python3
"""OpenCC's tables for Chinese in Traditional characters (src/nowcaption/engine/opencc/) go into every
package, with nothing more to install: the Flatpak, the AppImage and the Arch, Debian, Fedora/openSUSE
and Nix packages copy src/nowcaption whole, and a wheel takes them as package data. Their licence
comes with them and is credited where each package installs its licences: MODEL-LICENSES.md and the
Debian copyright file.

No models, GTK or audio needed.
"""
import re
import unittest
from pathlib import Path

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption.engine import chinese_script

ROOT = Path(__file__).resolve().parents[2]  # the repository
TABLES = 'src/nowcaption/engine/opencc'
# Each package's build, and the line in it that copies the app's code with everything beside it.
BUILDS = {
    'io.github.Techlm77.NowCaption.yml': 'cp -r src/nowcaption /app/share/nowcaption/',
    'tools/build-appimage.sh': 'cp -a src/nowcaption "$DIST/"',
    'packaging/arch/PKGBUILD': 'cp -R src/nowcaption "$share/"',
    'packaging/debian/debian/rules': 'cp -R src/nowcaption $(SHARE)/',
    'packaging/rpm/nowcaption.spec': 'cp -R src/nowcaption "$share/"',
    'packaging/nix/package.nix': 'cp -R src/nowcaption "$share/"',
}


class ChineseScriptPackagingTests(unittest.TestCase):
    def test_the_tables_are_where_the_converter_reads_them(self):
        self.assertEqual(chinese_script.TABLES, ROOT / TABLES)
        for name in ('STPhrases.txt', 'LICENSE', 'NOTICE.txt'):
            self.assertTrue((ROOT / TABLES / name).is_file(), name)

    def test_every_package_copies_the_app_with_its_tables(self):
        for build, copy in BUILDS.items():
            self.assertIn(copy, (ROOT / build).read_text(), build)

    def test_a_wheel_takes_them_as_package_data(self):
        text = (ROOT / 'pyproject.toml').read_text()
        data = re.search(r'^"nowcaption\.engine" = \[(.*)\]$', text, re.M).group(1)
        self.assertIn('"opencc/*.txt"', data)
        self.assertIn('"opencc/LICENSE"', data)

    def test_their_licence_is_credited(self):
        licences = (ROOT / 'MODEL-LICENSES.md').read_text()
        self.assertIn('[Open Chinese Convert (OpenCC)](https://github.com/BYVoid/OpenCC) 1.4.2', licences)
        self.assertIn('`src/nowcaption/engine/opencc/`', licences)
        copyright_file = (ROOT / 'packaging/debian/debian/copyright').read_text()
        stanza = next(p for p in copyright_file.split('\n\n') if p.startswith(f'Files: {TABLES}/*\n'))
        self.assertIn('License: Apache-2.0', stanza)
        self.assertIn('version 1.4.2', stanza)
        self.assertIn('\nLicense: Apache-2.0\n Licensed under the Apache License', copyright_file)  # its text


if __name__ == '__main__':
    unittest.main(verbosity=2)
