#!/usr/bin/env python3
"""The About window's Legal page credits everything NowCaption contains. It went out of step before
1.2.22: fonts, the profanity filter's lists and most libraries were in MODEL-LICENSES.md or in the
packages, but not on the page. These tests compare the page with the licence files, the folders
that are packaged, and what each package installs, so something added to one is missed nowhere."""
import re
import tempfile
import unittest
from pathlib import Path

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from support import fake_packs
from support.windows import SKIP, nc

ROOT = Path(__file__).resolve().parents[2]
NOTICES = 'THIRD-PARTY-NOTICES.txt'

if nc:  # GTK and a display are there
    from unittest.mock import patch

    from nowcaption.engine import packs
    from nowcaption.ui import about


def page(installed=(), sounds=True):
    """The Legal page: (the app's own text, {title: (who, terms)}), as markup, in the page's order."""
    sections = {}

    class Dialog:
        def __init__(self, **kw):
            self.kw = kw

        def add_legal_section(self, title, by, kind, terms):
            assert kind == nc.Gtk.License.CUSTOM  # GTK's own texts say "This application comes with..." of each part
            sections[title] = (by or '', terms)
    with patch.object(about.Adw, 'AboutDialog', Dialog):
        dialog = about.about_window(installed, sounds)
    return dialog.kw, sections


def words(markup):
    """Markup's text, as read: links by their words, no-break spaces as spaces."""
    label = nc.Gtk.Label(label=markup, use_markup=True)  # links are GTK's addition to Pango's markup
    return label.get_text().replace('\u00a0', ' ')


@unittest.skipIf(nc is None, SKIP)
class LegalPageTests(unittest.TestCase):
    def everything(self):
        kw, sections = page()
        return words(kw['license']) + ''.join(f'\n{title}\n{words(by)}\n{words(terms)}'
                                              for title, (by, terms) in sections.items())

    def test_nowcaption_itself_comes_first_with_its_licence_and_trademark(self):
        kw, _ = page()
        self.assertEqual(kw['copyright'],
                         '© 2026 Techlm77\nNowCaption™ is a trademark of Techlm77, in use since 11 October 2026.')
        self.assertIn('under the MIT licence. It comes with no warranty.', words(kw['license']))
        for name in ('MODEL-LICENSES.md', NOTICES):
            self.assertIn(f'/blob/main/{name}"', kw['license'])
            self.assertTrue((ROOT / name).is_file())

    def test_every_library_in_the_licence_files_is_on_the_page(self):
        text, notices = self.everything(), (ROOT / NOTICES).read_text()
        tables = (ROOT / 'MODEL-LICENSES.md').read_text().split('## Libraries')[1].split('\n## ')[0]
        listed = re.findall(r'^\| \[([^\]]+)\]', tables, re.M)
        self.assertGreater(len(listed), 15)
        for name in listed:
            self.assertIn(name.lower(), text.lower(), f'{name} is in MODEL-LICENSES.md, not on the Legal page')
            self.assertIn(name.lower(), notices.lower(), f'{name} is in MODEL-LICENSES.md, not in {NOTICES}')
        inside = [name for title, libraries in about.LIBRARIES if title != 'App libraries' for name, *_ in libraries]
        self.assertEqual(set(inside) - set(listed), set())

    def test_models_fonts_and_word_lists_are_on_the_page(self):
        text = self.everything()
        for what in ("NVIDIA's FastConformer", 'Parakeet TDT 0.6B v2', 'Edge-Punct-Casing', 'CED-Tiny', 'AudioSet',
                     'Noto Sans SC', 'Noto Sans JP', "Reserved Font Name 'Source'", 'Shutterstock'):
            self.assertIn(what, text)
        for font in (ROOT / 'data/fonts').glob('*.ttf'):  # NowCaptionSansSC.ttf is "NowCaption Sans SC"
            self.assertIn(re.sub(r'NowCaptionSans(\w+)', r'NowCaption Sans \1', font.stem), text)

    def test_the_sound_model_is_credited_only_where_there_is_one(self):
        self.assertIn('Sound model', page(sounds=True)[1])
        self.assertFalse({'Sound model', 'Sound names'} & set(page(sounds=False)[1]))
        self.assertNotIn('Sound names', page(sounds=True)[1])  # NowCaption's own since sound model v2 (MIT)

    def test_addresses_are_links_and_file_names_are_not_shown(self):
        text = self.everything()
        self.assertNotRegex(text, r'https?://|\w+_\w+_\w+')  # they broke in the middle of words
        kw, sections = page()
        links = re.findall(r'href="([^"]+)"', kw['license'] + ''.join(t for _, t in sections.values()))
        self.assertGreater(len(links), 30)
        self.assertTrue(all(url.startswith('https://') for url in links))

    def test_each_language_installed_lists_every_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            fr = packs.read_pack(fake_packs.write_pack(tmp, 'fr', 4, sources=[
                {'use': 'Starting model', 'name': f'NVIDIA {about.NVIDIA_MODEL}', 'licence': 'CC-BY-4.0'},
                {'use': 'Speech', 'name': 'Speech <one> & two', 'licence': 'CC-BY-4.0, original content CC-BY-3.0'},
                {'use': 'Speech', 'name': 'Speech three'}]))
            de = packs.read_pack(fake_packs.write_pack(tmp, 'de', 2, licence='', sources=[]))
        _, sections = page([fr, de])
        self.assertEqual(list(sections)[-2:], ['French speech model', 'German speech model'])
        by, terms = sections['French speech model']
        self.assertEqual(words(by), "NowCaption, based on NVIDIA's FastConformer")
        self.assertEqual(words(terms), "CC BY 4.0 · Version 4\n\n"
                         "Starting model\n• NVIDIA's FastConformer · CC BY 4.0\n\n"
                         'Speech\n• Speech <one> & two · CC BY 4.0, original content CC BY 3.0\n• Speech three')
        by, terms = sections['German speech model']
        self.assertEqual((words(by), words(terms)), ('NowCaption', "See the pack's README.txt · Version 2"))

    def test_the_real_window_opens(self):
        window = about.about_window([], True)
        self.assertIsInstance(window, nc.Adw.AboutDialog)


class PackagedNoticesTests(unittest.TestCase):
    def test_every_package_installs_the_notices(self):
        for path in ('io.github.Techlm77.NowCaption.yml', 'tools/build-appimage.sh', 'packaging/arch/PKGBUILD',
                     'packaging/rpm/nowcaption.spec', 'packaging/debian/debian/nowcaption.docs',
                     'packaging/nix/package.nix'):
            text = (ROOT / path).read_text()
            self.assertIn(NOTICES, text, path)
            self.assertIn('MODEL-LICENSES.md', text, path)
            if not path.endswith('.docs'):
                self.assertIn('ThirdPartyNotices.txt', text, f"{path} leaves out ONNX Runtime's notices")
        self.assertIn('ThirdPartyNotices.txt', (ROOT / 'packaging/debian/debian/rules').read_text())

    def test_the_notices_are_for_the_versions_packaged(self):
        notices = (ROOT / NOTICES).read_text()
        flatpak = (ROOT / 'io.github.Techlm77.NowCaption.yml').read_text()
        sherpa = re.search(r'sherpa_onnx-([\d.]+)-cp', flatpak).group(1)
        onnx = re.search(r'onnxruntime/v([\d.]+)/ThirdPartyNotices', flatpak).group(1)
        self.assertIn(f'sherpa-onnx {sherpa}\n', notices)
        self.assertIn(f'ONNX Runtime {onnx}, inside', notices)
        appimage = (ROOT / 'tools/build-appimage.sh').read_text()
        ffmpeg, plugin = re.search(r'FFMPEG=ffmpeg-([\d.]+) GSTLIBAV=gst-libav-([\d.]+)', appimage).groups()
        self.assertIn(f'FFmpeg {ffmpeg} (its sound decoders) and gst-libav {plugin}, in the AppImage', notices)

    def test_the_appimages_ffmpeg_stays_lgpl_and_offline(self):
        appimage = (ROOT / 'tools/build-appimage.sh').read_text()
        self.assertNotIn('--enable-gpl', appimage)
        self.assertNotIn('--enable-nonfree', appimage)
        for needed in ('--disable-network', "grep -q '^#define CONFIG_GPL 0'", 'COPYING.LGPLv2.1', 'SOURCE.txt'):
            self.assertIn(needed, appimage)


if __name__ == '__main__':
    unittest.main()
