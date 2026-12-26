#!/usr/bin/env python3
"""The sound model (sound labels, engine/sounds.py): the Flatpak, the AppImage and tools/fetch-models.sh
bundle the same archive into the folder the app looks in, with its licence beside it, and the
licences name the model's authors and the sound names' licence.

No models, GTK or audio needed; the checks of the archive itself run only where dist/ has it.
"""
import hashlib
import re
import tarfile
import unittest
from pathlib import Path

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine

ROOT = Path(__file__).resolve().parents[2]  # the repository
MANIFEST = ROOT / 'io.github.Techlm77.NowCaption.yml'
ARCHIVE = engine.SOUND_DIR + '.tar.bz2'
URL = f'https://github.com/Techlm77/NowCaption/releases/download/models-sound-v2/{ARCHIVE}'
SHIPPED = engine.SOUND_FILES + ('LICENSE', 'README.md')
AUTHORS = 'Heinrich Dinkel, Yongqing Wang, Zhiyong Yan, Junbo Zhang, Yujun Wang'


def manifest_sha():
    m = re.search(re.escape(f'url: {URL}') + r'\n\s+sha256: ([0-9a-f]{64})', MANIFEST.read_text())
    return m.group(1)


class SoundModelPackagingTests(unittest.TestCase):
    def test_the_flatpak_installs_the_folder_the_app_looks_in_with_its_licence(self):
        text = MANIFEST.read_text()
        self.assertTrue(manifest_sha())
        install = next(line for line in text.splitlines() if f'models/{engine.SOUND_DIR} ' in line)
        for name in SHIPPED:
            self.assertIn(f'sound/{name}', install)

    def test_fetch_models_gets_the_same_archive_as_the_flatpak(self):
        text = (ROOT / 'tools/fetch-models.sh').read_text()
        self.assertIn(f'sound={engine.SOUND_DIR}\n', text)
        self.assertIn(f'sound_sha={manifest_sha()}\n', text)
        self.assertIn(URL.replace(engine.SOUND_DIR, '$sound'), text)

    def test_the_appimage_bundles_it_with_its_licence(self):
        text = (ROOT / 'tools/build-appimage.sh').read_text()
        self.assertIn(f'models/{engine.SOUND_DIR}/', text)
        line = next(line for line in text.splitlines() if line.startswith('for f in model.int8.onnx class_labels'))
        self.assertEqual(set(line.split(' in ', 1)[1].split(';')[0].split()), set(SHIPPED))

    def test_a_local_flatpak_build_can_use_the_archive_in_dist(self):
        text = (ROOT / 'tools/build-flatpak.sh').read_text()
        self.assertIn("local_archive 'nowcaption-sound-*.tar.bz2' 'models-sound-v[0-9]*'", text)

    def test_licences_name_the_model_and_its_authors_and_nothing_is_share_alike(self):
        for name in ('MODEL-LICENSES.md', 'README.md'):
            text = (ROOT / name).read_text()
            for needle in ('CED-Tiny', AUTHORS, 'Xiaomi', 'mispeech/ced-tiny', 'converted to ONNX by NowCaption',
                           'Apache-2.0'):
                self.assertIn(needle, text, name)
        # since sound model v2: the sound names are NowCaption's own, and no AudioSet text is shipped
        table = (ROOT / 'MODEL-LICENSES.md').read_text().split('## Libraries')[0]
        self.assertNotIn('| CC BY-SA', table)
        self.assertNotIn('CC BY-SA', (ROOT / 'README.md').read_text())

    def test_the_export_starts_from_the_authors_apache_release_only(self):
        text = (ROOT / 'tools/export-sound-model.py').read_text()
        self.assertIn("HF_REPO = 'mispeech/ced-tiny'", text)
        self.assertRegex(text, r"REVISION = '[0-9a-f]{40}'")
        self.assertNotIn('github.com/RicherMans', text)  # the GPL-3.0 code is never used

    def test_the_archive_in_dist_matches_the_pinned_checksum_and_holds_the_licences(self):
        path = ROOT / 'dist' / ARCHIVE
        if not path.is_file():
            self.skipTest(f'no dist/{ARCHIVE} (tools/export-sound-model.py)')
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), manifest_sha())
        with tarfile.open(path) as tar:
            names = {m.name for m in tar.getmembers() if m.isfile()}
            self.assertEqual(names, {f'{engine.SOUND_DIR}/{n}' for n in SHIPPED})
            licence = tar.extractfile(f'{engine.SOUND_DIR}/LICENSE').read().decode()
            readme = tar.extractfile(f'{engine.SOUND_DIR}/README.md').read().decode()
            labels = tar.extractfile(f'{engine.SOUND_DIR}/class_labels_indices.csv').read().decode()
        self.assertIn('Apache License', licence)
        self.assertIn('Version 2.0, January 2004', licence)
        self.assertIn('huggingface.co/mispeech/ced-tiny', readme)
        self.assertNotIn('CC BY-SA', readme)
        rows = labels.splitlines()
        self.assertEqual(rows[0], 'index,mid,display_name')
        self.assertEqual(len(rows), 1 + 527)  # the header, then one row for each of the model's classes
        self.assertEqual(rows[138], '137,/nowcaption/137,"class 137"')   # placeholders only: no AudioSet names
        self.assertNotIn('Speech', labels)


if __name__ == '__main__':
    unittest.main(verbosity=2)
