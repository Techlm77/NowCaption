#!/usr/bin/env python3
"""The teleprompter's steady speed: how long each word of a script takes."""
import unittest

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption.engine import ScriptFollower, SteadyPace

SCRIPT = ('Good evening, and welcome to the museum. Tonight I would like to tell you about three paintings. '
          'The first was found in an attic in Bristol, behind a broken wardrobe.')


class SteadyPaceTests(unittest.TestCase):
    def test_an_ordinary_script_takes_about_as_many_words_as_it_has(self):
        self.assertAlmostEqual(SteadyPace(SCRIPT).total / len(SCRIPT.split()), 1, delta=0.12)

    def test_long_words_take_longer_than_short_ones(self):
        self.assertAlmostEqual(SteadyPace('hello').total, 1)
        self.assertGreater(SteadyPace('Geschwindigkeitsbegrenzung').total, 4)
        self.assertLess(SteadyPace('a').total, 0.5)
        self.assertGreater(SteadyPace('2026').total, SteadyPace('year').total, 'numbers are said as words')

    def test_there_is_a_pause_after_a_sentence_a_line_and_a_comma(self):
        plain = SteadyPace('one two').total
        for script, more in (('one. two', True), ('one!” two', True), ('one\ntwo', True), ('one, two', True),
                             ('one-two', False), ('one two.', False)):
            self.assertEqual(SteadyPace(script).total > plain, more, script)
        self.assertGreater(SteadyPace('one. two').total, SteadyPace('one, two').total)

    def test_scripts_without_spaces_or_with_marks_are_not_read_at_a_glance(self):
        self.assertAlmostEqual(SteadyPace('你好' * 100).total, 100)
        thai = 'สวัสดีตอนเย็นและยินดีต้อนรับสู่พิพิธภัณฑ์'  # one unit, as it has no spaces
        self.assertGreater(SteadyPace(thai).total, 4)
        self.assertAlmostEqual(SteadyPace('مَرْحَبًا').total, SteadyPace('مرحبا').total)  # Arabic, with and without marks

    def test_every_word_is_reached_in_its_turn(self):
        follower = ScriptFollower(SCRIPT + ' A well-known one — really.')
        pace = SteadyPace(SCRIPT + ' A well-known one — really.', follower.spans)
        self.assertEqual(len(pace.ends), len(follower))
        self.assertEqual((pace.at(-5), pace.at(0), pace.after(-1)), (-1, -1, 0))
        seen = [pace.at(pace.total * i / 2000) for i in range(2001)]
        self.assertEqual(seen, sorted(seen))
        self.assertEqual(seen[-1], len(follower) - 1)
        known = next(i for i, (start, _) in enumerate(follower.spans) if i and follower.spans[i - 1][0] == start)
        self.assertEqual(set(range(len(follower))) - set(seen), {known - 1}, '"well-known" is one word, read at once')
        for place in range(len(follower)):
            self.assertGreaterEqual(pace.at(pace.after(place)), place)

    def test_nothing_to_say_takes_no_time(self):
        for script in ('', '—', '* * *'):
            self.assertEqual(SteadyPace(script).total, 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
