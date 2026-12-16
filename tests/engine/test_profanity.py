#!/usr/bin/env python3
"""The profanity filter (engine/profanity.py): each mode, whole words and phrases, case but not
accents, the marks around a word, Chinese runs, the entries left out, and the lists that come with
NowCaption; then the captions, the transcript, its history and subtitles showing it, after the word
fixes, and the worker using the list for the language captioned.

FilterTests are NowCaption for OBS 0.1.2's own unit tests of its filter (test-outputs.cpp), and
profanity_cases.json, shared with NowCaption Web's tests, holds the plugin's output for each of its
sentences: the three give the same text. Fake models (support/fakes.py); no GTK.
"""
import json
import tempfile
import unittest
from pathlib import Path

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine, words
from nowcaption.engine import profanity
from nowcaption.engine.profanity import ProfanityFilter, left_out_for, profanity_filter
from support.fakes import SILENCE, SPEECH, Events, FakePunct, FakeRecognizer, StrippedRecognizer

CASES = json.loads((Path(__file__).with_name('profanity_cases.json')).read_text(encoding='utf-8'))
LISTED = {'cs', 'da', 'de', 'en', 'es', 'fa', 'fi', 'fr', 'hu', 'it', 'nl', 'pl', 'pt', 'ru', 'sv'}


class FilterTests(unittest.TestCase):
    LIST = '# a note\nfuck\nano\nblow job\nShit\n他妈的\n'
    TEXT = 'What the Fuck? "fuck\'s" a blow job, shit! Año ano fuckin dofuck'

    def make(self, mode):
        return ProfanityFilter(self.LIST, mode)

    def test_whole_words_and_phrases_without_case_but_with_accents_marks_and_s_kept(self):
        off = self.make('off')
        self.assertFalse(off.active)
        self.assertEqual(off.apply(self.TEXT), self.TEXT)
        self.assertEqual(self.make('mask').apply(self.TEXT),
                         'What the F***? "f***\'s" a b*** j**, s***! Año a** fuckin dofuck')
        self.assertEqual(self.make('hide').apply(self.TEXT),
                         'What the ****? "****\'s" a **** ***, ****! Año *** fuckin dofuck')
        self.assertEqual(self.make('remove').apply(self.TEXT), 'What the? a! Año fuckin dofuck')

    def test_a_removed_word_gives_its_sentence_end_to_the_word_before(self):
        self.assertEqual(self.make('remove').apply('Fuck, it is ¿fuck? fine'), 'it is? fine')
        self.assertEqual(self.make('remove').apply('Really, shit! Fine'), 'Really, Fine')  # it has a mark already
        self.assertEqual(self.make('mask').apply('Nothing here.'), 'Nothing here.')

    def test_chinese_is_found_as_runs_of_characters_in_the_passage_and_in_a_line(self):
        self.assertEqual(self.make('mask').apply('我 说 他 妈 的 好'), '我 说 他 ** 好')
        self.assertEqual(self.make('mask').apply('我说他妈的好'), '我说他**好')
        self.assertEqual(self.make('hide').apply('我说他妈的好'), '我说***好')
        self.assertEqual(self.make('remove').apply('我说他妈的好'), '我说好')

    def test_entries_left_out_and_the_english_list(self):
        self.assertEqual(left_out_for('# note\nit pesce\nit porco\nen scat\n', 'it'), 'pesce\nporco\n')
        self.assertEqual(ProfanityFilter('pesce\ncazzo\n', 'hide', 'pesce\n').apply('un pesce, cazzo'),
                         'un pesce, *****')
        self.assertEqual(profanity_filter('en', 'mask').apply("Holy shit, that's a fucking great escort."),
                         "Holy s***, that's a f****** great escort.")

    def test_a_mode_it_does_not_know_is_off(self):
        for mode in ('', 'Mask', 'bleep'):
            self.assertFalse(ProfanityFilter(self.LIST, mode).active, mode)
            self.assertFalse(profanity_filter('en', mode).active, mode)
        self.assertEqual(engine.PROFANITY_MODES, ('off', 'mask', 'hide', 'remove'))

    def test_the_same_text_gives_the_same_result_as_the_plugin_and_nowcaption_web(self):
        self.assertGreater(len(CASES['cases']), 100)
        for case in CASES['cases']:
            if case['language'] == 'test':
                f = ProfanityFilter(CASES['test_list'], case['mode'])
            else:
                f = profanity_filter(case['language'], case['mode'])
            self.assertEqual(f.apply(case['text']), case['expected'], case)

    def test_lower_case_is_the_plugins(self):
        # one character for one, for Latin, Greek and Cyrillic (the plugin's engine/text.cpp)
        self.assertEqual(profanity.lower('ÀÉÎ ŒŸ ŁŃ ΣΆΏ ЁЖЯ Ѣ ABC'), 'àéî œÿ łń σάώ ёжя ѣ abc')
        self.assertEqual(profanity.lower('ẞ'), 'ẞ')  # not in its table: str.lower() would give ß


class ListTests(unittest.TestCase):
    def test_fifteen_languages_have_a_list(self):
        found = {p.stem for p in profanity.LISTS.glob('*.txt')} - {'left-out', 'NOTICE'}
        self.assertEqual(found, LISTED)
        for code in LISTED:
            self.assertTrue(engine.has_profanity_list(code), code)
        for code in ('el', 'hr', 'ro', 'sk', 'uk', 'zh'):  # LDNOOBW has none, or (Chinese) it hides everyday words
            self.assertFalse(engine.has_profanity_list(code), code)
            self.assertFalse(profanity_filter(code, 'mask').active, code)

    def test_odd_codes_are_never_read_as_lists(self):
        for code in ('', 'EN', 'left-out', '../en', 'en/../en', 'NOTICE', 'e'):
            self.assertFalse(engine.has_profanity_list(code), code)

    def test_every_entry_left_out_is_in_its_language_list(self):
        left = (profanity.LISTS / 'left-out.txt').read_text(encoding='utf-8')
        codes = {line.split(' ', 1)[0] for line in left.splitlines() if line and not line.startswith('#')}
        self.assertTrue(codes <= LISTED, codes - LISTED)
        total = 0
        for code in codes:
            entries = set(profanity._entries((profanity.LISTS / f'{code}.txt').read_text(encoding='utf-8')))
            for entry in profanity._entries(left_out_for(left, code)):
                self.assertIn(entry, entries, (code, entry))
                total += 1
            # and the filter leaves it alone
            self.assertEqual(profanity_filter(code, 'hide').apply(left_out_for(left, code).split('\n')[0]),
                             left_out_for(left, code).split('\n')[0])
        self.assertEqual(total, 60)

    def test_the_lists_are_credited(self):
        notice = (profanity.LISTS / 'NOTICE.txt').read_text(encoding='utf-8')
        for text in ('List of Dirty, Naughty, Obscene, and Otherwise Bad Words', 'commit 5faf2ba', 'CC-BY-4.0'):
            self.assertIn(text, notice)


class CaptionerProfanityTests(unittest.TestCase):
    def say(self, script, mode='mask', fixes=(), store=None):
        self.updates = []
        cap = engine.Captioner(StrippedRecognizer(script), FakePunct(), on_update=self.updates.append,
                               fixes=words.WordFixes(fixes), profanity=profanity_filter('en', mode), store=store)
        for _ in script:
            cap.feed(SPEECH)
        for _ in range(12):
            cap.feed(SILENCE)
        return cap

    def test_captions_transcript_history_and_subtitles_show_the_filter(self):
        history = Path(tempfile.mkdtemp()) / 'session.txt'
        store = engine.TranscriptStore()
        store.set_history(history)
        cap = self.say(['oh', ' shit', ' it', ' works'], store=store)
        self.assertEqual(self.updates[-1], 'Oh s*** it works.')
        self.assertTrue(cap.transcript().endswith('] Oh s*** it works.'))
        self.assertEqual(cap.timed_lines()[-1][1], 'Oh s*** it works.')  # what subtitle files are made from
        cap.finish()  # the line is kept, as the session ends
        self.assertTrue(history.read_text().rstrip('\n').endswith('] Oh s*** it works.'))
        self.assertEqual(cap.timed_lines()[-1][1], 'Oh s*** it works.')

    def test_it_comes_after_the_word_fixes(self):
        self.say(['a', ' sheet'], fixes=[('sheet', 'shit')])
        self.assertEqual(self.updates[-1], 'A s***.')

    def test_removed_words_leave_the_sentence_end(self):
        cap = self.say(['well', ' shit'], mode='remove')
        self.assertEqual(self.updates[-1], 'Well.')
        self.assertTrue(cap.transcript().endswith('] Well.'))

    def test_another_mode_shows_at_once_and_kept_lines_stay_as_they_were(self):
        cap = self.say(['oh', ' shit'], mode='off')
        cap.finish()
        self.assertEqual(self.updates[-1], 'Oh shit.')
        cap.set_profanity(profanity_filter('en', 'hide'))
        self.assertEqual(self.updates[-1], 'Oh ****.')
        self.assertTrue(cap.transcript().endswith('] Oh shit.'))

    def test_off_and_without_a_filter_nothing_changes(self):
        self.say(['oh', ' shit'], mode='off')
        self.assertEqual(self.updates[-1], 'Oh shit.')
        rec = StrippedRecognizer(['oh', ' shit'])
        updates = []
        cap = engine.Captioner(rec, FakePunct(), on_update=updates.append)
        for _ in range(2):
            cap.feed(SPEECH)
        self.assertEqual(updates[-1], 'Oh shit.')


class WorkerProfanityTests(unittest.TestCase):
    """The worker keeps the mode and makes the filter for the language captioned: another language
    brings its own list."""

    def setUp(self):
        self.models = {None: lambda: (FakeRecognizer(['shit '] * 20), FakePunct()),
                       'fr': lambda: (FakeRecognizer(['merde '] * 20), None)}
        self.events = Events()
        self.worker = engine.RecognitionWorker(self.events, load=self.load)
        self.worker.start()
        self.addCleanup(self.worker.join, 2)
        self.addCleanup(self.worker.stop)
        self.events.wait('ready')
        self.worker.set_source(1)

    def load(self):
        return self.models[self.worker.pack and self.worker.pack.language]()

    def test_the_mode_reaches_the_captions_in_each_language(self):
        events = self.events
        self.worker.set_profanity('mask')
        self.worker.feed(1, SPEECH)
        events.wait('caption', lambda v: 'S***' in v[1])
        fr = engine.Pack('nowcaption-fr-v4', 'fr', 'French', 4, Path('/nowhere'), (),
                         writes='capitals, punctuation and digits')
        self.worker.set_language(fr)
        self.assertIs(events.wait('language'), fr)
        self.worker.feed(1, SPEECH)
        events.wait('caption', lambda v: 'm****' in v[1])
        self.worker.set_profanity('off')
        events.wait('caption', lambda v: v[1].endswith('merde'))
        lines = [line.split('] ', 1)[1] for line in events.snapshot(self.worker).splitlines()]
        self.assertEqual(lines, ['S***.', 'merde'])  # the English line as it was kept


if __name__ == '__main__':
    unittest.main(verbosity=2)
