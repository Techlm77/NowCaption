#!/usr/bin/env python3
"""The settings file: hand-edited values are brought back into range, and a file that cannot be
written does not stop NowCaption. Needs PyGObject (GLib's key files).
"""
import tempfile
import unittest
from pathlib import Path

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import style
from support.gtk import SKIP, nc

if nc:  # GTK is there
    from nowcaption import settings


@unittest.skipIf(nc is None, SKIP)
class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.settings = settings.Settings()
        self.settings.path = Path(tempfile.mkdtemp()) / 'settings.ini'

    def test_hand_edited_values_are_brought_back_into_range(self):
        kf = self.settings.kf
        kf.set_integer('main', 'size', 0)
        kf.set_double('main', 'opacity', 5.0)
        kf.set_integer('main', 'rows', -3)
        kf.set_integer('main', 'width', 5)
        kf.set_string('main', 'source', 'speakers')
        kf.set_string('main', 'colour', 'purple')
        kf.set_string('main', 'word_effect', 'sparkles')
        kf.set_string('main', 'word_speed', 'warp')
        self.assertEqual(self.settings.get('colour'), 'white')
        self.assertEqual((self.settings.get('word_effect'), self.settings.get('word_speed')), ('fade', 'normal'))
        self.assertEqual(self.settings.get('size'), style.SIZES[0])
        self.assertEqual(self.settings.get('opacity'), 1.0)
        self.assertEqual(self.settings.get('rows'), 1)
        self.assertEqual(self.settings.get('width'), style.MIN_WIDTH)
        self.assertEqual(self.settings.get('source'), 'desktop')

    def test_default_width_and_valid_values_are_kept(self):
        self.assertEqual(self.settings.get('width'), -1)
        self.settings.set('source', 'mic')
        self.settings.set('size', 42)
        self.assertEqual((self.settings.get('source'), self.settings.get('size')), ('mic', 42))

    def test_the_language_spoken_is_english_until_another_is_chosen(self):
        self.assertEqual(self.settings.get('language'), 'en')
        self.settings.set('language', 'fr')
        self.assertEqual(self.settings.get('language'), 'fr')
        for hand_edited in ('French', '../fr', 'fr-FR', ''):
            self.settings.kf.set_string('main', 'language', hand_edited)
            self.assertEqual(self.settings.get('language'), 'en', hand_edited)

    def test_the_profanity_filter_is_off_until_turned_on(self):
        self.assertEqual(self.settings.get('profanity'), 'off')
        for mode in ('mask', 'hide', 'remove', 'off'):
            self.settings.set('profanity', mode)
            self.assertEqual(self.settings.get('profanity'), mode)
        for hand_edited in ('Mask', 'bleep', ''):
            self.settings.kf.set_string('main', 'profanity', hand_edited)
            self.assertEqual(self.settings.get('profanity'), 'off', hand_edited)

    def test_chinese_is_written_in_simplified_until_traditional_is_chosen_and_kept(self):
        self.assertEqual(self.settings.get('chinese_script'), 'simplified')
        for script in ('taiwan', 'hong-kong', 'simplified', 'taiwan'):
            self.settings.set('chinese_script', script)
            self.assertEqual(self.settings.get('chinese_script'), script)
        again = settings.Settings()  # as NowCaption reads it the next time it starts
        again.path = self.settings.path
        again.kf.load_from_file(str(again.path), nc.GLib.KeyFileFlags.NONE)
        self.assertEqual(again.get('chinese_script'), 'taiwan')
        for hand_edited in ('Taiwan', 'traditional', 'zh-TW', ''):
            self.settings.kf.set_string('main', 'chinese_script', hand_edited)
            self.assertEqual(self.settings.get('chinese_script'), 'simplified', hand_edited)

    def test_one_app_is_a_sound_source_and_the_app_is_kept_by_its_programs_name(self):
        self.assertEqual((self.settings.get('source'), self.settings.get('source_app')), ('desktop', ''))
        self.settings.set('source', 'app')
        self.settings.set('source_app', 'Discord')
        self.assertEqual((self.settings.get('source'), self.settings.get('source_app')), ('app', 'Discord'))
        for hand_edited in ('a\tb', 'x' * 201, 'line\x7f'):
            self.settings.kf.set_string('main', 'source_app', hand_edited)
            self.assertEqual(self.settings.get('source_app'), '', repr(hand_edited))

    def test_the_text_colour_is_remembered_after_a_restart(self):
        self.settings.set('colour', 'lime')
        again = settings.Settings()  # as NowCaption reads it the next time it starts
        again.path = self.settings.path
        again.kf.load_from_file(str(again.path), nc.GLib.KeyFileFlags.NONE)
        self.assertEqual(again.get('colour'), 'lime')

    def test_a_settings_file_that_cannot_be_written_does_not_raise(self):
        blocker = Path(tempfile.mkdtemp()) / 'not-a-folder'
        blocker.write_text('')
        self.settings.path = blocker / 'settings.ini'
        self.settings.set('source', 'mic')  # must not raise
        self.assertEqual(self.settings.get('source'), 'mic')


if __name__ == '__main__':
    unittest.main(verbosity=2)
