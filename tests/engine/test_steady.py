#!/usr/bin/env python3
"""SteadyText: a beam search's text held steady once it has been on screen HOLD_S. Beam search can
change words already shown (about 30 times per 1,000 Chinese characters); the shown text must never
change where it has been on screen that long, or where the Captioner made it into lines, and what
the recognizer says after the frozen part must follow it with nothing doubled or lost. No models.
"""
import unittest

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption.engine.steady import SteadyText, realigned, whole_at_end


class GrowingTextTests(unittest.TestCase):
    def test_text_that_only_grows_is_shown_as_it_is(self):
        s = SteadyText(0.5)
        for i, text in enumerate(['the', 'the cat', 'the cat sat', 'the cat sat on the mat']):
            self.assertEqual(s.update(text, i * 0.4), text)

    def test_the_newest_words_may_still_change(self):
        s = SteadyText(0.5)
        s.update('我 们 在', 0.0)
        self.assertEqual(s.update('我 们 再', 0.3), '我 们 再')

    def test_words_on_screen_long_enough_never_change(self):
        s = SteadyText(0.5)
        s.update('我 们 在', 0.0)
        s.update('我 们 在 这', 0.4)
        self.assertEqual(s.update('我 门 再 这 里', 0.6), '我 们 在 这 里')

    def test_a_word_changed_on_screen_waits_again_before_it_freezes(self):
        s = SteadyText(0.5)
        s.update('我 们 在', 0.0)
        s.update('我 们 再', 0.4)  # 再 has been on screen from 0.4 only
        self.assertEqual(s.update('我 们 在 这', 0.6), '我 们 在 这')  # 在 again, from 0.6
        self.assertEqual(s.update('我 们 再 这', 0.95), '我 们 再 这')
        self.assertEqual(s.update('我 们 在 这 里', 1.5), '我 们 再 这 里')


class FrozenRewriteTests(unittest.TestCase):
    def frozen(self, text):
        s = SteadyText(0.5)
        s.update(text, 0.0)
        return s

    def test_a_character_put_in_inside_the_frozen_text_is_not_shown_and_nothing_after_it_is_lost(self):
        s = self.frozen('他 说 我')
        self.assertEqual(s.update('他 说 了 我 们 好', 1.0), '他 说 我 们 好')

    def test_a_character_taken_out_of_the_frozen_text_stays_and_nothing_after_it_is_doubled(self):
        s = self.frozen('他 说 了 我')
        self.assertEqual(s.update('他 说 我 们 好', 1.0), '他 说 了 我 们 好')

    def test_a_frozen_word_that_grows_keeps_its_frozen_form(self):
        s = SteadyText(0.5)
        s.update('the cat sat', 0.0)
        s.update('the cat sat on', 0.6)  # "the cat" is frozen; "sat" may still grow
        self.assertEqual(s.kept, 'the cat')
        self.assertEqual(s.update('the cats at on the', 0.7), 'the cat sat on the')

    def test_a_mark_after_a_frozen_word_is_shown(self):
        s = SteadyText(0.5)
        s.update('Hallo wie', 0.0)
        s.update('Hallo wie geht', 0.6)
        self.assertEqual(s.update('Hallo wie, geht es', 0.7), 'Hallo wie, geht es')

    def test_text_the_recognizer_drops_from_the_frozen_part_stays_shown(self):
        s = self.frozen('我 们 在 这 里')
        self.assertEqual(s.update('我 们', 1.0), '我 们 在 这 里')
        self.assertEqual(s.update('我 们 在 这 里 好', 1.1), '我 们 在 这 里 好')

    def test_a_rewrite_long_before_the_end_does_not_matter(self):
        # In continuous use the guesses can differ from the frozen text in a mark minutes back; only
        # the end of the frozen text is matched (a word dropped, then back with a mark after it).
        words = [f'字{i}' for i in range(300)]
        early = ' '.join(words[:5]) + '， ' + ' '.join(words[5:])
        s = SteadyText(0.5)
        s.update(early + ' 啊', 0.0)
        s.update(early + ' 啊', 1.0)
        changed = early.replace('，', '。')
        self.assertEqual(s.update(changed, 1.1), early + ' 啊')
        self.assertEqual(s.update(changed + ' 啊， 安', 1.2), early + ' 啊， 安')

    def test_after_a_rewrite_the_text_goes_on_from_the_new_guess(self):
        s = self.frozen('我 们 在')
        s.update('我 门 再 这', 1.0)
        self.assertEqual(s.update('我 门 再 这 里', 1.1), '我 们 在 这 里')


class EdgeTests(unittest.TestCase):
    def test_a_chinese_character_at_the_end_is_a_whole_word_a_latin_one_is_not(self):
        s = SteadyText(0.5)
        s.update('我 们', 0.0)
        s.update('我 们', 0.6)
        self.assertEqual(s.kept, '我 们')
        t = SteadyText(0.5)
        t.update('the pl', 0.0)
        t.update('the pl', 0.6)
        self.assertEqual(t.kept, 'the')
        self.assertEqual(t.update('the plus', 0.7), 'the plus')

    def test_a_chinese_character_freezes_before_a_mark_that_came_after_it(self):
        s = SteadyText(0.5)
        s.update('北 约 战 场', 0.0)
        s.update('北 约 战 场，', 0.3)  # the mark came later: the character is still whole
        s.update('北 约 战 场， 对', 0.6)
        self.assertEqual(s.kept, '北 约 战 场')
        self.assertEqual(s.update('北 约 战 成。 对，', 0.7), '北 约 战 场。 对，')

    def test_a_mark_may_follow_a_frozen_chinese_character(self):
        s = SteadyText(0.5)
        s.update('我 们', 0.0)
        s.update('我 们', 0.6)
        self.assertEqual(s.update('我 们。', 0.7), '我 们。')

    def test_hold_freezes_what_became_lines(self):
        s = SteadyText(0.5)
        s.update('the cat sat', 0.0)
        s.hold(len('the cat sat'))
        self.assertEqual(s.update('a cat sat on', 0.1), 'the cat sat on')

    def test_reset_starts_again(self):
        s = SteadyText(0.5)
        s.update('the cat', 0.0)
        s.update('the cat', 1.0)
        s.reset()
        self.assertEqual((s.text, s.kept, s.at), ('', '', 0))
        self.assertEqual(s.update('new words', 0.0), 'new words')

    def test_helpers(self):
        self.assertTrue(whole_at_end('好') and whole_at_end('好。') and whole_at_end(''))
        self.assertFalse(whole_at_end('plus'))
        self.assertEqual(realigned('a b c', 'a x b c d e'), 7)  # "a b c" ends after "c" in the new text
        self.assertEqual(realigned('a b c ', 'a x b c d e'), 8)  # kept ends with a space: at the next word


def distance(a, b):
    """Word edit distance."""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


class SimulatedBeamTests(unittest.TestCase):
    """Random rewrites of the newest words, as a beam search makes them: the frozen start of the shown
    text only ever grows, and once the recognizer's guess is right again the shown text is right too,
    but for a frozen word or two, with nothing doubled or lost after them."""

    def test_random_rewrites_never_change_frozen_text_and_lose_or_double_nothing(self):
        import random
        rng = random.Random(0)
        chars = '我们在这里好的人说了他是有不一'
        exact = 0
        for _ in range(300):
            truth = [rng.choice(chars) for _ in range(30)]
            s, prev_kept, t = SteadyText(0.5), '', 0.0
            for n in range(1, 31):
                guess = list(truth[:n])
                for _ in range(rng.randrange(3)):  # rewrite up to two of the last 12 characters
                    i = rng.randrange(max(0, len(guess) - 12), len(guess))
                    op = rng.randrange(3)
                    if op == 0:
                        guess[i] = rng.choice(chars)
                    elif op == 1 and len(guess) > 1:
                        del guess[i]
                    else:
                        guess.insert(i, rng.choice(chars))
                t += rng.choice((0.08, 0.16, 0.24))
                shown = s.update(' '.join(guess), t)
                self.assertTrue(shown.startswith(s.kept))
                self.assertTrue(s.kept.startswith(prev_kept))
                prev_kept = s.kept
            final = s.update(' '.join(truth), t + 0.16)
            self.assertTrue(final.startswith(prev_kept))
            self.assertLessEqual(distance(final.split(), truth), 2)
            exact += final.split() == truth
        self.assertGreaterEqual(exact, 285)


if __name__ == '__main__':
    unittest.main(verbosity=2)
