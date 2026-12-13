#!/usr/bin/env python3
"""The version is written in five places; a release must update all of them together.

The release workflow names the .flatpak files from pyproject.toml, the About dialog shows
__init__.py, software centres show the newest <release> in the metainfo file, the pacman
package's PKGBUILD has it too (its workflow builds each tag as that tag's version, and a build
from a checkout as this one), and so does the Nix package (packaging/nix/package.nix, which the
flake builds from the checkout it is in).
"""
import re
import unittest
from pathlib import Path

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process

ROOT = Path(__file__).resolve().parents[2]  # the repository


class VersionTests(unittest.TestCase):
    def test_pyproject_package_and_metainfo_agree(self):
        pyproject = re.search(r'^version = "(.+)"', (ROOT / 'pyproject.toml').read_text(), re.M)[1]
        package = re.search(r"__version__ = '(.+)'", (ROOT / 'src/nowcaption/__init__.py').read_text())[1]
        metainfo = re.search(r'<release version="([^"]+)"',
                             (ROOT / 'data/io.github.Techlm77.NowCaption.metainfo.xml').read_text())[1]
        self.assertEqual(package, pyproject, '__init__.py and pyproject.toml disagree')
        self.assertEqual(metainfo, pyproject, 'the newest <release> in the metainfo is not this version')
        pkgver = re.search(r'^pkgver=(.+)$', (ROOT / 'packaging/arch/PKGBUILD').read_text(), re.M)[1]
        self.assertEqual(pkgver, pyproject, 'packaging/arch/PKGBUILD\'s pkgver is not this version')
        nix = re.search(r'^  version = "(.+)";$', (ROOT / 'packaging/nix/package.nix').read_text(), re.M)[1]
        self.assertEqual(nix, pyproject, 'packaging/nix/package.nix\'s version is not this version')


if __name__ == '__main__':
    unittest.main(verbosity=2)
