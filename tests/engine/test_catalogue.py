#!/usr/bin/env python3
"""The list of languages that can be downloaded: the copy that comes with NowCaption lists the 12
languages of 1.2.5, entries that could point anywhere but a pack file are left out, and the last
list fetched is used at the next start only if it is not older than that copy.
"""
import json
import unittest

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine
from nowcaption.engine import catalogue
from support import fake_packs

LANGUAGES = {'es', 'pt', 'fr', 'de', 'it', 'ru', 'uk', 'pl', 'nl', 'sv', 'da', 'cs', 'el', 'fi', 'hu', 'ro', 'zh',
             'sk', 'hr', 'fa', 'ja', 'he', 'tr', 'hi', 'ar', 'id', 'bg', 'lt', 'vi'}


def entry(**change):
    return fake_packs.offer(b'data', **change)


class CatalogueTests(unittest.TestCase):
    def tearDown(self):
        catalogue.cache_file().unlink(missing_ok=True)

    def test_the_built_in_copy_lists_the_twenty_languages(self):
        c = catalogue.built_in()
        self.assertEqual(set(c.offers), LANGUAGES)
        self.assertTrue(c.updated)
        fr = c.offers['fr']
        self.assertEqual(fr.title, 'French (Français)')
        self.assertRegex(fr.file, r'^nowcaption-fr-v[0-9]+\.tar\.gz$')
        for offer in c.offers.values():
            self.assertLess(offer.bytes, offer.unpacked_bytes)
            self.assertTrue(offer.native and offer.native != offer.name, offer)

    def test_a_good_entry_is_read_with_its_numbers(self):
        c = catalogue.parse(fake_packs.catalogue(entry(language='de')))
        de = c.offers['de']
        self.assertEqual((de.id, de.name, de.native, de.version, de.file),
                         ('nowcaption-de-v4', 'German', 'Deutsch', 4, 'nowcaption-de-v4.tar.gz'))
        self.assertEqual((de.wer_youtube, de.cpu_cores, de.ram_mb, de.licence), (12.5, 0.08, 300, 'CC-BY-4.0'))
        self.assertEqual(c.updated, '2026-12-03')
        self.assertEqual(catalogue.title('Dansk', 'Dansk'), 'Dansk')

    def test_chinese_comes_with_its_character_error_rate(self):
        # Format 2 (1.2.6): a language without spaces is scored by characters, and only versions
        # that can show it read this list; 1.2.5 reads format 1's languages.json, without it.
        self.assertEqual(catalogue.FILE_NAME, 'languages-5.json')
        zh = catalogue.built_in().offers['zh']
        self.assertEqual(zh.title, 'Chinese (普通话)')
        self.assertIsNone(zh.wer_youtube)
        self.assertLess(zh.cer_youtube, 12)
        older = catalogue.parse(json.dumps({'catalogue': 1, 'packs': [entry()]}).encode())
        self.assertEqual(set(older.offers), {'fr'})

    def test_japanese_needs_format_4(self):
        # Format 4 (1.2.18): Japanese needs the Japanese font 1.2.18 brings, so only versions that
        # have it read the list with Japanese; 1.2.16 and 1.2.17 read languages-3.json, without it.
        self.assertGreaterEqual(catalogue.VERSION, 4)
        ja = catalogue.built_in().offers['ja']
        self.assertEqual((ja.title, ja.version), ('Japanese (日本語)', 1))
        self.assertIsNone(ja.wer_youtube)
        self.assertLess(ja.cer_youtube, 14)

    def test_hindi_needs_format_5(self):
        # Format 5 (1.2.27): Hindi needs the Devanagari font 1.2.27 brings (Debian and openSUSE have
        # none), so only versions that have it read the list with Hindi; 1.2.18 to 1.2.26 read
        # languages-4.json, without it. A list newer than this version understands is refused.
        self.assertEqual(catalogue.VERSION, 5)
        hindi = entry(language='hi', version=1, name='Hindi', native='हिन्दी')
        c = catalogue.parse(json.dumps({'catalogue': 5, 'packs': [hindi]}).encode())
        self.assertEqual((c.offers['hi'].title, c.offers['hi'].file), ('Hindi (हिन्दी)', 'nowcaption-hi-v1.tar.gz'))
        with self.assertRaisesRegex(catalogue.CatalogueError, 'newer NowCaption'):
            catalogue.parse(json.dumps({'catalogue': 6, 'packs': [hindi]}).encode())

    def test_entries_that_name_anything_but_their_own_pack_file_are_left_out(self):
        bad = {
            'an address': entry(file='https://example.org/nowcaption-fr-v4.tar.gz'),
            'a path': entry(file='../nowcaption-fr-v4.tar.gz'),
            'another pack': entry(file='nowcaption-de-v4.tar.gz'),
            'another version': entry(file='nowcaption-fr-v3.tar.gz'),
            'another kind of file': entry(file='nowcaption-fr-v4.zip'),
            'a long language code': entry(id='nowcaption-fren-v4', language='fren'),
            'a capital': entry(language='FR'),
            'a wrong id': entry(id='nowcaption-fr-v5'),
            'no version': entry(version='4'),
            'a version that is true': entry(version=True, id='nowcaption-fr-vTrue'),
            'no size': entry(bytes=0),
            'a huge size': entry(bytes=catalogue.MAX_PACK + 1),
            'a size that is text': entry(unpacked_bytes='100'),
            'no hash': entry(sha256='abc'),
            'no name': entry(name=' '),
            'not a pack': 'nowcaption-fr-v4.tar.gz',
        }
        for why, p in bad.items():
            with self.subTest(why):
                self.assertEqual(catalogue.parse(fake_packs.catalogue(p, entry(language='de'))).offers.keys(),
                                 {'de'})

    def test_the_newest_version_of_each_language_is_offered(self):
        c = catalogue.parse(fake_packs.catalogue(entry(version=5), entry(version=7), entry(version=6)))
        self.assertEqual(c.offers['fr'].version, 7)

    def test_a_list_that_is_not_one_or_too_large_or_too_new_is_refused(self):
        for data in (b'not json', b'[]', b'{"catalogue": 1}', b'\xff\xfe',
                     json.dumps({'catalogue': catalogue.VERSION + 1, 'packs': []}).encode(),
                     json.dumps({'catalogue': 0, 'packs': []}).encode(),
                     fake_packs.catalogue(entry()) + b' ' * catalogue.MAX_BYTES):
            with self.subTest(data[:20]), self.assertRaises(catalogue.CatalogueError):
                catalogue.parse(data)

    def test_the_list_kept_from_last_time_is_used_only_if_it_is_not_older(self):
        copy = catalogue.built_in()
        self.assertEqual(engine.current_catalogue(), copy)
        catalogue.save(fake_packs.catalogue(entry(version=99), updated='2099-01-01'))
        self.assertEqual(engine.current_catalogue().offers['fr'].version, 99)
        catalogue.save(fake_packs.catalogue(entry(version=99), updated='2000-01-01'))
        self.assertEqual(engine.current_catalogue(), copy)
        catalogue.cache_file().write_text('{')
        self.assertEqual(engine.current_catalogue(), copy)


if __name__ == '__main__':
    unittest.main()
