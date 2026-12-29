#!/usr/bin/env python3
"""ScriptFollower: keeps the place in a script from the words heard, as a reader goes on, stops, skips,
repeats, says something else or is misheard. Words only: no models, audio or GTK.

From the teleprompter (2026-12-20, issue #14). The numbers in script_follower.py were chosen on real
readings aloud in English, Persian and French, and checked on others, Spanish, German and Japanese too.
"""
import random
import time
import unittest

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption.engine import ScriptFollower
from nowcaption.engine.script_follower import plain

SCRIPT = '''Good evening, and welcome to the museum. Tonight I would like to tell you about three paintings.
The first was found in an attic in Bristol, behind a broken wardrobe, and nobody knew who had painted it.
The second belonged to a sailor. He carried it around the world twice, and it still smells faintly of salt.
The third is the strangest of them all: it was never finished, and the painter never explained why.
When you walk home tonight, look at the windows above the shops. Somebody once painted every one of them.
Thank you for listening, and please mind the step on your way out.'''


def heard_words(text):
    return plain(text).split()


class Reader:
    """Says words one at a time, as the captions give them: everything so far, the newest last."""

    def __init__(self, script=SCRIPT):
        self.follower, self.said, self.places = ScriptFollower(script), [], []

    def say(self, text):
        for word in text.split():
            self.said.append(word)
            self.follower.hear(' '.join(self.said)[-600:])
            self.places.append(self.follower.place)
        return self.follower.place

    def word(self):
        """The word of the script the place is at, as it is written."""
        start, end = self.follower.spans[self.follower.place]
        return SCRIPT[start:end]


class FollowingTests(unittest.TestCase):
    def test_reading_on_moves_word_by_word_to_the_end(self):
        reader = Reader()
        for i, word in enumerate(heard_words(SCRIPT)):
            reader.say(word)
            self.assertLessEqual(abs(reader.follower.place - i), 2 if i > 3 else 4, word)
        self.assertEqual(reader.follower.place, len(reader.follower) - 1)
        self.assertEqual(reader.places, sorted(reader.places), 'reading straight on never steps back')

    def test_nothing_heard_moves_nothing(self):
        reader = Reader()
        self.assertEqual(reader.follower.place, -1)
        self.assertFalse(reader.follower.hear(''))
        reader.say('good evening and welcome to the museum')
        before = reader.follower.place
        self.assertFalse(reader.follower.hear(' '.join(reader.said)), 'the same words again: a pause')
        self.assertEqual((reader.word(), reader.follower.place), ('museum.', before))

    def test_a_sentence_skipped_is_found_within_its_first_words(self):
        reader = Reader()
        reader.say('good evening and welcome to the museum tonight i would like to tell you about three paintings')
        reader.say('the third is the strangest of them all')
        self.assertEqual(reader.word(), 'all:')

    def test_a_sentence_said_again_is_found_too(self):
        reader = Reader()
        reader.say(' '.join(heard_words(SCRIPT.split('The third')[0])))
        self.assertEqual(reader.word(), 'salt.')
        reader.say('he carried it around the world twice')
        self.assertEqual(reader.word(), 'twice,')

    def test_talk_that_is_not_in_the_script_moves_nothing(self):
        reader = Reader()
        here = reader.say('good evening and welcome to the museum tonight i would like to tell you about three '
                          'paintings')
        reader.say('oh sorry could somebody close that door at the back there is quite a draught coming in and i '
                   'can hear the traffic much better thanks so where was i')
        self.assertLessEqual(abs(reader.follower.place - here), 3)
        reader.say('the first was found in an attic in bristol')
        self.assertEqual(reader.word(), 'Bristol,')

    def test_words_misheard_left_out_and_added_do_not_lose_the_place(self):
        reader = Reader()
        reader.say('good evening and well come to the museum tonight i would um like to tell you about free paintings '
                   'the first was found in attic in bristle behind a a broken ward robe and nobody new who painted it')
        self.assertEqual(reader.word(), 'it.')

    def test_one_in_five_words_wrong_still_keeps_the_place(self):
        """What the Persian model gets wrong of reading by voices it has never heard."""
        words, rng = heard_words(SCRIPT), random.Random(4)
        reader, far = Reader(), 0
        for i, word in enumerate(words):
            reader.say(rng.choice(['banana', 'seventeen', 'glass']) if rng.random() < 0.2 else word)
            far += abs(reader.follower.place - i) > 5
        self.assertLess(far / len(words), 0.05)

    def test_a_word_again_is_never_a_step_back(self):
        reader = Reader()
        reader.say('good evening and welcome to the')
        here = reader.follower.place
        reader.say('to the')
        self.assertGreaterEqual(reader.follower.place, here)

    def test_the_reader_can_choose_a_place(self):
        reader = Reader()
        reader.say('good evening and welcome')
        reader.follower.move(reader.follower.at_offset(SCRIPT.index('When you walk')) - 1)
        reader.say('when you walk home')
        self.assertEqual(reader.word(), 'home')
        reader.follower.move(10 ** 6)
        self.assertEqual(reader.follower.place, len(reader.follower) - 1)
        reader.follower.move(-5)
        self.assertEqual(reader.follower.place, -1)

    def test_a_long_script_is_followed_in_next_to_no_time(self):
        """It runs on the thread that draws the window, at every word."""
        rng = random.Random(1)
        vocabulary = [''.join(rng.choices('abcdefghijklmnop', k=rng.randint(2, 9))) for _ in range(4000)]
        words = rng.choices(vocabulary, k=20000)  # over two hours of reading
        follower = ScriptFollower(' '.join(words))
        follower.move(15000)
        before = time.perf_counter()
        for i in range(15001, 15051):
            follower.hear(' '.join(words[i - 12:i + 1]))
        self.assertEqual(follower.place, 15050)
        self.assertLess((time.perf_counter() - before) / 50, 0.03)


class WritingTests(unittest.TestCase):
    """How a script is written, next to how the speech model writes what it hears."""

    def test_marks_case_accents_and_joined_words_make_no_difference(self):
        self.assertEqual(heard_words('“Well-known” — it’s CAFÉ №1!'), ['well', 'known', 'its', 'cafe', 'no1'])
        follower = ScriptFollower('The well-known café — it’s lovely — is closed.')
        follower.hear('the well known cafe its lovely is closed')
        self.assertEqual(follower.place, len(follower) - 1)

    def test_persian_written_with_either_keyboard_and_either_space(self):
        script = 'من می‌خواهم دربارهٔ کتاب‌های قدیمی صحبت کنم. این کتاب خیلی کمیاب است.'
        follower = ScriptFollower(script)
        arabic_letters = 'من می خواهم درباره كتاب هاي قديمي صحبت كنم'  # ك and ي, and spaces for the joiners
        follower.hear(arabic_letters)
        start, end = follower.spans[follower.place]
        self.assertEqual(script[start:end], 'کنم.')

    def test_chinese_and_japanese_go_character_by_character(self):
        for script, heard, last in (
                ('今天我想给大家介绍三幅画。第一幅是在一个旧仓库里找到的，没有人知道是谁画的。',
                 '今天我想给大家介绍三幅画', '画。'),
                ('本日は三枚の絵についてお話しします。一枚目は古い倉庫で見つかりました。',
                 '本日は三枚の絵についてお話しします一枚目は古い倉庫で', 'で')):
            follower = ScriptFollower(script)
            self.assertGreater(follower.scale, 1)
            for i in range(1, len(heard) + 1):
                follower.hear(heard[:i])
            start, end = follower.spans[follower.place]
            self.assertEqual(script[start:end], last)

    def test_hindi_keeps_its_vowel_signs_and_viramas(self):
        # Up to 1.2.33 its vowel signs became spaces and the NFD step dropped the virama, so the
        # teleprompter aligned fragments: 'कैसे हैं' as क / स / ह, 'नमस्ते दोस्तों' as नमसत / द / सत
        self.assertEqual(heard_words('कैसे हैं'), ['कैसे', 'हैं'])
        self.assertEqual(heard_words('नमस्ते दोस्तों। आप कैसे हैं?'), ['नमस्ते', 'दोस्तों', 'आप', 'कैसे', 'हैं'])
        self.assertNotEqual(heard_words('कैसे'), heard_words('केसे'))
        # written in two ways: with or without the nukta, chandrabindu or anusvara
        self.assertEqual(heard_words('ज़रूर हाँ'), heard_words('जरूर हां'))
        self.assertEqual(heard_words('ที่นี่สวยจริงๆ'), ['ที่นี่สวยจริงๆ'], "Thai's marks stay too")
        self.assertEqual(heard_words('Café naïve über — Ελληνικά, مُحَمَّد שָׁלוֹם việt'),
                         ['cafe', 'naive', 'uber', 'ελληνικα', 'محمد', 'שלום', 'viet'], 'accents and other marks go')

    def test_hindi_is_followed_word_by_word(self):
        script = ('नमस्ते दोस्तों। आज मैं आपको तीन चित्रों के बारे में बताना चाहता हूँ। पहला चित्र एक पुराने घर '
                  'की अटारी में मिला था, और किसी को नहीं पता था कि उसे किसने बनाया।')
        follower = ScriptFollower(script)
        self.assertEqual(len(follower), len(script.split()))
        said = []
        for word in script.split():
            said.append(word.replace('ँ', 'ं'))  # the model writes हूं for हूँ
            follower.hear(' '.join(said))
        self.assertEqual(follower.place, len(follower) - 1)

    def test_places_and_characters_go_together(self):
        follower = ScriptFollower(SCRIPT)
        for place in (0, 7, len(follower) - 1):
            start, _ = follower.spans[place]
            self.assertEqual(follower.at_offset(start), place)
            self.assertEqual(follower.at_offset(start + 1), place)
        self.assertEqual(follower.at_offset(0), 0)
        joined = ScriptFollower('A state-of-the-art museum')
        self.assertEqual([joined.at_offset(i) for i in (0, 2, 9, 17, 21)], [0, 1, 1, 1, 5], 'its first word')
        self.assertEqual([joined.from_offset(i) for i in (0, 1, 2, 3, 19, 20, 99)], [0, 1, 1, 5, 5, 6, 6])

    def test_a_script_without_words_is_no_trouble(self):
        for script in ('', '   \n\n', '— … —'):
            follower = ScriptFollower(script)
            self.assertEqual(len(follower), 0)
            self.assertFalse(follower.hear('hello there'))
            follower.move(3)
            self.assertEqual(follower.place, -1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
