#!/usr/bin/env python3
"""Language packs on this computer: where they are found, which count as installed (every file the
manifest names, at its size), the newest version of each language, manifests that are refused,
and what the About window credits. Tiny fake packs (support/fake_packs.py).
"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine
from nowcaption.engine import packs
from support import fake_packs


class PackTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.explicit, self.built_in = self.root / 'explicit', self.root / 'built-in'
        for patcher in (patch.dict(os.environ, NOWCAPTION_MODELS=str(self.explicit),
                                   XDG_DATA_HOME=str(self.root / 'data')),
                        patch.object(packs, 'built_in_dirs', lambda: (self.built_in,))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.user = engine.user_models_dir()

    def test_packs_are_found_in_every_folder_and_only_the_users_can_be_removed(self):
        fake_packs.write_pack(self.explicit, 'fr', 4)
        fake_packs.write_pack(self.built_in, 'de', 4)
        fake_packs.write_pack(self.user, 'pl', 5)
        found = engine.installed_packs()
        self.assertEqual(sorted(found), ['de', 'fr', 'pl'])
        self.assertEqual(found['pl'].folder, self.user / 'nowcaption-pl-v5')
        self.assertEqual(self.user, self.root / 'data' / 'nowcaption' / 'models')
        self.assertTrue(found['pl'].removable)
        self.assertFalse(found['fr'].removable)
        self.assertFalse(found['de'].removable)
        self.assertEqual((found['fr'].name, found['fr'].version, found['fr'].cased), ('French', 4, True))
        self.assertEqual(found['fr'].size, sum(map(len, fake_packs.contents('fr', 4).values())))

    def test_a_chinese_pack_is_shown_as_written_though_it_has_no_capitals(self):
        # 1.2.6's distro lab: the Chinese pack says it writes "full-width punctuation", and taking
        # only "capitals" to mean a pack writes its own punctuation left Chinese unspaced, so its
        # rows ran past the box and its full stops began the next line.
        writes = ('Simplified Chinese characters with full-width punctuation (，。？！、：；), numbers mostly as '
                  'Chinese numerals, Latin words as they are spoken')
        fake_packs.write_pack(self.user, 'zh', 1, writes=writes)
        fake_packs.write_pack(self.user, 'xx', 1, writes='lower-case words only')
        found = engine.installed_packs()
        self.assertTrue(found['zh'].cased)
        self.assertFalse(found['xx'].cased)

    def test_a_pack_can_name_the_words_its_beam_search_favours(self):
        # A pack's word list (zh2 on): hotwords.txt, listed like any other file (so its SHA-256 is
        # checked at install), and a "decoding" entry that 1.2.6 and older ignore.
        files = {**fake_packs.contents('zh', 2), 'hotwords.txt': '知道\n我们\n'.encode()}
        fake_packs.write_pack(self.user, 'zh', 2, files=files,
                              decoding={'hotwords': 'hotwords.txt', 'hotwords_score': 0.4, 'note': 'x'})
        zh = engine.installed_packs()['zh']
        self.assertEqual((zh.hotwords, zh.hotwords_score), ('hotwords.txt', 0.4))

    def test_a_bad_decoding_entry_is_ignored_and_the_pack_still_works(self):
        files = {**fake_packs.contents('zh', 3), 'hotwords.txt': b'x\n'}
        cases = [({'hotwords': 'missing.txt', 'hotwords_score': 0.5}, ('', None)),   # not a listed file
                 ({'hotwords': 'hotwords.txt', 'hotwords_score': 'high'}, ('hotwords.txt', None)),
                 ({'hotwords': 'hotwords.txt', 'hotwords_score': 99}, ('hotwords.txt', None)),
                 ('hotwords.txt', ('', None))]
        for decoding, want in cases:
            with self.subTest(decoding=decoding):
                folder = fake_packs.write_pack(self.root / 'case', 'zh', 3, files=files, decoding=decoding)
                pack = packs.read_pack(folder)
                self.assertIsNotNone(pack)
                self.assertEqual((pack.hotwords, pack.hotwords_score), want)
                import shutil
                shutil.rmtree(folder)

    def test_the_newest_version_of_a_language_is_used(self):
        fake_packs.write_pack(self.user, 'fr', 4)
        fake_packs.write_pack(self.built_in, 'fr', 12)
        fake_packs.write_pack(self.user, 'fr', 5)
        self.assertEqual(engine.find_pack('fr').version, 12)
        self.assertEqual(len(engine.all_packs()), 3)
        self.assertIsNone(engine.find_pack('de'))
        self.assertIsNone(engine.find_pack(engine.ENGLISH))

    def test_a_pack_missing_a_file_or_with_a_file_of_another_size_is_not_installed(self):
        cut = fake_packs.write_pack(self.user, 'fr', 4)
        (cut / 'joiner.int8.onnx').write_bytes(b'cut off')
        gone = fake_packs.write_pack(self.user, 'de', 4)
        (gone / 'tokens.txt').unlink()
        linked = fake_packs.write_pack(self.user, 'pl', 5)
        (linked / 'README.txt').unlink()
        (linked / 'README.txt').symlink_to(self.root / 'elsewhere.txt')
        (self.root / 'elsewhere.txt').write_bytes(fake_packs.contents('pl', 5)['README.txt'])
        fake_packs.write_pack(self.user, 'es', 3)
        self.assertEqual(list(engine.installed_packs()), ['es'])

    def test_an_older_complete_version_stands_in_for_a_broken_newer_one(self):
        fake_packs.write_pack(self.user, 'fr', 4)
        broken = fake_packs.write_pack(self.user, 'fr', 5)
        (broken / 'encoder.int8.onnx').unlink()
        self.assertEqual(engine.find_pack('fr').version, 4)

    def test_manifests_that_do_not_describe_their_pack_are_refused(self):
        files = fake_packs.contents('fr', 4)
        good = json.loads(fake_packs.manifest('fr', 4, files))
        packs.parse_manifest(json.dumps(good).encode(), 'nowcaption-fr-v4')
        bad = {
            'another folder': ({}, 'nowcaption-fr-v5'),
            'another language': ({'language': 'de'}, None),
            'another version': ({'version': 5}, None),
            'a version that is true': ({'version': True}, None),
            'no name': ({'language_name': ' '}, None),
            'a path': ({'files': good['files'] + [{'name': '../x', 'bytes': 1, 'sha256': '0' * 64}]}, None),
            'a folder': ({'files': good['files'] + [{'name': 'a/b', 'bytes': 1, 'sha256': '0' * 64}]}, None),
            'a hidden file': ({'files': good['files'] + [{'name': '.x', 'bytes': 1, 'sha256': '0' * 64}]}, None),
            'itself': ({'files': good['files'] + [{'name': 'manifest.json', 'bytes': 1, 'sha256': '0' * 64}]},
                       None),
            'a file twice': ({'files': good['files'] + good['files'][:1]}, None),
            'no hash': ({'files': [dict(good['files'][0], sha256='abc')] + good['files'][1:]}, None),
            'no model': ({'files': [f for f in good['files'] if f['name'] != 'joiner.int8.onnx']}, None),
            'a negative size': ({'files': [dict(good['files'][0], bytes=-1)] + good['files'][1:]}, None),
        }
        for why, (change, folder) in bad.items():
            with self.subTest(why), self.assertRaises(packs.ManifestError):
                packs.parse_manifest(json.dumps({**good, **change}).encode(), folder or 'nowcaption-fr-v4')
        for data in (b'not json', b'[]', b'{}', b'x' * (packs.MAX_MANIFEST + 1)):
            with self.subTest(data[:10]), self.assertRaises(packs.ManifestError):
                packs.parse_manifest(data, 'nowcaption-fr-v4')

    def test_a_pack_with_a_broken_manifest_is_left_out_and_others_are_kept(self):
        fake_packs.write_pack(self.user, 'fr', 4)
        bad = fake_packs.write_pack(self.user, 'de', 4)
        (bad / 'manifest.json').write_text('{')
        (self.user / 'nowcaption-xx-v1').write_text('a file, not a folder')
        (self.user / 'not-a-pack').mkdir()
        self.assertEqual(list(engine.installed_packs()), ['fr'])

    def test_the_about_window_credits_the_starting_model_and_each_source_once(self):
        pack = packs.read_pack(fake_packs.write_pack(self.user, 'fr', 4))
        by, terms = engine.pack_credit(pack)
        self.assertEqual(by, 'Trained by NowCaption from A starting model')
        self.assertEqual(terms, 'Creative Commons Attribution 4.0 International (CC-BY-4.0). Version 4. '
                                'Sources: Starting model: A starting model (CC-BY-4.0); '
                                'Audio: Some audio (CC-BY-4.0).')
        other = packs.read_pack(fake_packs.write_pack(self.user, 'de', 4, licence='', sources=[
            {'use': 'Starting point', 'name': 'Model A', 'licence': 'CC-BY-4.0'},
            {'use': 'Starting point', 'name': 'Model B'}]))
        self.assertEqual(engine.pack_credit(other), ('Trained by NowCaption from Model A',
                                                     "See the pack's README.txt. Version 4. "
                                                     'Sources: Starting point: Model A (CC-BY-4.0), Model B.'))


if __name__ == '__main__':
    unittest.main()
