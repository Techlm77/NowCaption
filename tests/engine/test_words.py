#!/usr/bin/env python3
"""The word list (issue #5): fixes for words the model mishears, and the captions and transcript
showing them. words.py and the real Captioner with controlled models; no GTK.
"""
import tempfile
import unittest
from pathlib import Path

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine, words
from support.fakes import SILENCE, SPEECH, FakePunct, StrippedRecognizer

NVIDIA = [('in video', 'Nvidia'), ('and video', 'Nvidia')]


class WordFixTests(unittest.TestCase):
    def test_a_misheard_phrase_is_replaced_only_as_whole_words(self):
        fixes = words.WordFixes(NVIDIA)
        self.assertEqual(fixes.heard('i bought an in video card'), 'i bought an nvidia card')
        self.assertEqual(fixes.heard('and video is faster'), 'nvidia is faster')
        self.assertEqual(fixes.heard('clips in videos'), 'clips in videos')  # "videos" is another word
        self.assertEqual(fixes.heard('within video'), 'within video')

    def test_a_latin_word_written_in_capitals_is_fixed_too(self):
        fixes = words.WordFixes([('OB', 'OBS'), ('ナウキャプション', 'NowCaption')])
        raw = words.spaced('ナウキャプションっていうOBのプラグイン')
        self.assertEqual(words.unspaced(fixes.heard(raw), tight=True), 'nowcaptionっていうobsのプラグイン')
        self.assertEqual(fixes.heard('the OB plugin'), 'the obs plugin')

    def test_spelling_keeps_punctuation_and_possessives(self):
        fixes = words.WordFixes([('', 'NVIDIA'), ('', 'KDE Plasma')])
        out = fixes.spelled('I like nvidia. "Nvidia\'s" drivers, kde plasma!'.split())  # noqa: SIM905 - reads as text
        self.assertEqual(out, ['I', 'like', 'NVIDIA.', '"NVIDIA\'s"', 'drivers,', 'KDE', 'Plasma!'])

    def test_a_fix_never_repeats_words_that_are_already_right(self):
        fixes = words.WordFixes([('visual studio', 'Visual Studio Code')])
        self.assertEqual(fixes.heard('open visual studio code'), 'open visual studio code')
        self.assertEqual(fixes.heard('open visual studio now'), 'open visual studio code now')

    def test_empty_fixes_are_ignored(self):
        self.assertFalse(words.WordFixes([('something', '  ')]))
        self.assertFalse(words.WordFixes())

    def test_the_list_is_saved_and_read_back(self):
        path = Path(tempfile.mkdtemp()) / 'nowcaption' / 'words.json'
        words.save_words(NVIDIA + [('', 'KDE')], path)
        self.assertEqual(words.load_words(path), NVIDIA + [('', 'KDE')])
        path.write_text('{not json')
        self.assertEqual(words.load_words(path), [])  # a damaged file never stops NowCaption
        self.assertEqual(words.load_words(path.with_name('missing.json')), [])


class CaptionerWordTests(unittest.TestCase):
    def say(self, script, fixes=()):
        rec = StrippedRecognizer(script)
        self.updates = []
        cap = engine.Captioner(rec, FakePunct(), on_update=self.updates.append, fixes=words.WordFixes(fixes))
        for _ in script:
            cap.feed(SPEECH)
        for _ in range(12):
            cap.feed(SILENCE)
        return cap

    def test_captions_and_transcript_show_the_fix(self):
        cap = self.say(['i', ' bought', ' an', ' in', ' video', ' card'], NVIDIA)
        self.assertIn('Nvidia card', self.updates[-1])
        self.assertTrue(cap.transcript().endswith('I bought an Nvidia card.'))

    def test_words_still_being_spoken_are_fixed_too(self):
        rec = StrippedRecognizer(['the', ' in', ' video'])
        updates = []
        cap = engine.Captioner(rec, FakePunct(), on_update=updates.append, fixes=words.WordFixes(NVIDIA))
        for _ in range(3):
            cap.feed(SPEECH)
        self.assertEqual(updates[-1], 'The Nvidia.')
        self.assertTrue(cap.transcript().endswith('The Nvidia.'))

    def test_a_new_list_applies_to_the_live_passage(self):
        rec = StrippedRecognizer(['my', ' nvidia'])
        updates = []
        cap = engine.Captioner(rec, FakePunct(), on_update=updates.append)
        for _ in range(2):
            cap.feed(SPEECH)
        self.assertEqual(updates[-1], 'My nvidia.')
        cap.set_fixes(words.WordFixes([('', 'NVIDIA')]))
        self.assertEqual(updates[-1], 'My NVIDIA.')

    def test_without_a_list_nothing_changes(self):
        cap = self.say(['i', ' bought', ' an', ' in', ' video', ' card'])
        self.assertTrue(cap.transcript().endswith('I bought an in video card.'))



class ChineseWordTests(unittest.TestCase):
    """Chinese has no spaces between words: inside NowCaption each character is a word, and people
    read it without the spaces (1.2.6)."""

    TEXT = '所以，一个人的健康状况啊、收入啊。你满意吗？'

    def test_each_character_is_a_word_and_marks_stay_with_it(self):
        self.assertEqual(words.units('说「你好」。我们'), ['说', '「你', '好」。', '我', '们'])
        self.assertEqual(words.units(self.TEXT)[:3], ['所', '以，', '一'])

    def test_people_read_chinese_without_the_spaces(self):
        for text in (self.TEXT, '说「你好」。我们', 'OK，那就这样吧'):
            self.assertEqual(words.joined(words.units(text)), text)
            self.assertEqual(words.unspaced(words.spaced(text)), text)

    def test_a_latin_word_or_number_keeps_a_space_either_side(self):
        self.assertEqual(words.joined(words.units('我用Linux系统看YouTube视频')), '我用 Linux 系统看 YouTube 视频')
        self.assertEqual(words.unspaced(words.spaced('在2026年，GPU很贵。')), '在 2026 年，GPU 很贵。')

    def test_japanese_runs_latin_words_and_numbers_on_without_spaces(self):
        # 1.2.19: Japanese is written "10月1日", "Tシャツ", "OKです"; Chinese keeps "看 YouTube 视频"
        for text in ('10月1日にTシャツを買った。', 'OKです、YouTubeの動画を見ました！', 'iPhone 15を買った'):
            self.assertEqual(words.joined(words.units(text), tight=True), text)
            self.assertEqual(words.unspaced(words.spaced(text), tight=True), text)
            self.assertEqual(words.units(words.joined(words.units(text), tight=True)), words.units(text))
        self.assertEqual(words.unspaced(words.spaced('10月1日にTシャツ')), '10 月 1 日に T シャツ')
        self.assertTrue(words.tight('ja'))
        self.assertFalse(words.tight('zh') or words.tight('en'))
        units = words.units('OKです')
        self.assertEqual(words.word_starts(units, tight=True), [0, 2, 5])

    def test_text_without_chinese_is_unchanged(self):
        for text in ("Hello world, e.g. f(x) l’homme „Hallo“ don't", '¿Qué tal? Ça va. Привет, мир!'):
            self.assertEqual(words.spaced(text), text)
            self.assertEqual(words.units(text), text.split())
            self.assertEqual(words.joined(text.split()), text)
            self.assertEqual(words.unspaced(text), text)

    def test_text_read_earlier_keeps_its_spaces_as_it_grows(self):
        # The Captioner keeps offsets into the model's text as it grows (see Captioner._decode).
        text = '所以，一个人的YouTube视频2026年。「好」'
        for i in range(len(text) + 1):
            self.assertTrue(words.spaced(text).startswith(words.spaced(text[:i])), text[:i])

    def test_word_positions_match_the_text_people_read(self):
        found = words.units('我用Linux系统，看「YouTube」视频。')
        text = words.joined(found)
        self.assertEqual([text[a:b] for a, b in words.unit_spans(text)], found)
        raw = text.encode()
        self.assertEqual([raw[s:s + len(w.encode())].decode() for s, w in zip(words.word_starts(found), found)], found)
        self.assertEqual(words.unit_spans('one  two\n三四'), [(0, 3), (5, 8), (9, 10), (10, 11)])

    def test_a_chinese_fix_is_found_inside_running_text(self):
        fixes = words.WordFixes([('平果', '苹果'), ('', 'NowCaption')])
        self.assertEqual(words.unspaced(fixes.heard(words.spaced('我喜欢平果，你呢'))), '我喜欢苹果，你呢')
        self.assertEqual(fixes.spelled(words.units('nowcaption，好')), ['NowCaption，', '好'])


class DevanagariTests(unittest.TestCase):
    def test_hindi_is_found_by_its_script_and_keeps_its_spaces(self):
        # Hindi is written in Devanagari with spaces between words, so it is split like English
        self.assertTrue(words.has_devanagari('मैं ठीक हूँ, धन्यवाद। YouTube 10'))
        self.assertFalse(words.has_devanagari('Hello 10 国 سلام'))
        self.assertFalse(words.has_cjk('मैं ठीक हूँ'))
        self.assertEqual(words.units('मैं ठीक हूँ'), ['मैं', 'ठीक', 'हूँ'])
        self.assertFalse(words.right_to_left('मैं ठीक हूँ'))
        self.assertEqual(words.WordFixes.core('हूँ।'), ('', 'हूँ', '।'), 'the danda is punctuation, as . is')


class RightToLeftTests(unittest.TestCase):
    def test_persian_reads_right_to_left_even_with_an_english_name_or_a_number(self):
        self.assertTrue(words.right_to_left('سلام، حال شما چطور است؟'))
        self.assertTrue(words.right_to_left('من با Linux کار می کنم ۱۴۰۳'))
        self.assertTrue(words.right_to_left('שלום עולם'))  # Hebrew

    def test_other_languages_read_left_to_right(self):
        for text in ('Hello there', 'Привет, мир', '我用Linux系统', 'Καλημέρα', '', '12 34', 'Hello there, سلام'):
            self.assertFalse(words.right_to_left(text), text)


if __name__ == '__main__':
    unittest.main(verbosity=2)
