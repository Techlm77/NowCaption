#!/usr/bin/env python3
"""NowCaption's own fonts (data/fonts/*.ttf) go into every package, each with OFL.txt beside it: the
Flatpak, the AppImage and the Arch, Debian, Fedora/openSUSE and Nix packages install them by name, so a
new font must be added to each, and to Debian's lintian overrides, desktop/fonts.py's FONTS and the
licence files. Read from the files, so it holds for any font added later.

No models, GTK or audio needed.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # the repository
FONTS = sorted(path.name for path in (ROOT / 'data/fonts').glob('*.ttf'))
BUILDS = ('io.github.Techlm77.NowCaption.yml', 'tools/build-appimage.sh', 'packaging/arch/PKGBUILD',
          'packaging/debian/debian/rules', 'packaging/rpm/nowcaption.spec', 'packaging/nix/package.nix')


class OwnFontPackagingTests(unittest.TestCase):
    def test_there_are_fonts(self):
        self.assertIn('NowCaptionSansSC.ttf', FONTS)
        self.assertTrue((ROOT / 'data/fonts/OFL.txt').is_file())

    def test_every_package_installs_every_font_with_its_licence(self):
        for build in BUILDS:
            [line] = [line for line in (ROOT / build).read_text().splitlines()
                      if 'data/fonts/NowCaptionSansSC.ttf' in line and 'install' in line]
            for name in FONTS + ['OFL.txt']:
                self.assertIn(f'data/fonts/{name}', line, build)

    def test_debian_accepts_each_font_outside_the_font_folders(self):
        overrides = (ROOT / 'packaging/debian/debian/nowcaption.lintian-overrides').read_text()
        for name in FONTS:
            for tag in ('font-in-non-font-package', 'font-outside-font-dir'):
                self.assertIn(f'nowcaption: {tag} [usr/share/nowcaption/fonts/{name}]', overrides)

    def test_the_app_adds_each_font_and_the_licences_name_it(self):
        fonts = (ROOT / 'src/nowcaption/desktop/fonts.py').read_text()  # desktop/ imports GTK
        listed = re.search(r'^FONTS = \(([^)]*)\)', fonts, re.M).group(1)
        licences = (ROOT / 'MODEL-LICENSES.md').read_text()
        for name in FONTS:
            self.assertIn(f"'{name}'", listed)
            self.assertIn(f'`data/fonts/{name}`', licences)


if __name__ == '__main__':
    unittest.main(verbosity=2)
