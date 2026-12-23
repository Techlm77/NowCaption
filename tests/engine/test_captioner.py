#!/usr/bin/env python3
"""The Captioner: how recognised words become caption lines and the exported transcript: where
lines end, timestamps, the warm-up silence of each new stream, the memory a long session keeps,
and exports that match the captions. Fake models; no GTK, audio server or downloaded models.

TimestampTests come from the reliability review, BoundedCaptionerTests from 1.1.4,
WordBoundaryTests and TranscriptFormattingTests from 1.1.5, WarmUpTests from 1.1.6, BeamSearchTests
from the beam-search prototype, SilenceRestartTests from the digital-silence fix (2026-12-10) and
UnstickTests from the two-voices fix (2026-12-12).
"""
import time
import unittest
from unittest.mock import patch

import numpy as np

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine
from support import fakes as fixtures
from support.fakes import SILENCE, SPEECH, Events, FakePunct, FakeRecognizer, FakeStream, StrippedRecognizer

BLOCK = np.full(640, 1000, dtype=np.int16).tobytes()  # 40 ms, as the capture delivers it


def talk(cap, words):
    """Speak some words, then pause long enough to finish the line."""
    for _ in range(words):
        cap.feed(fixtures.SPEECH)
    for _ in range(9):
        cap.feed(fixtures.SILENCE)


def transcript_words(text):
    """The exported passage without its per-line timestamps."""
    return ' '.join(line.split('] ', 1)[1] for line in text.splitlines())


class TimestampTests(unittest.TestCase):
    def test_unfinished_words_are_timestamped_when_they_started(self):
        rec = FakeRecognizer(['hello ', 'there '])
        cap = engine.Captioner(rec)
        t0 = time.time()
        cap.feed(SPEECH)
        cap.partial_since -= 120  # pretend the sentence began two minutes ago
        cap.feed(SPEECH)
        stamp = cap.transcript().split(']')[0].strip('[')
        self.assertEqual(stamp, time.strftime('%H:%M:%S', time.localtime(t0 - 120)))


class BoundedCaptionerTests(unittest.TestCase):
    def test_a_long_session_keeps_only_what_the_caption_box_needs(self):
        script = [f'word{i} ' for i in range(3000)]
        updates = []
        cap = engine.Captioner(fixtures.FakeRecognizer(script), on_update=updates.append)
        for _ in range(500):
            talk(cap, 6)
        self.assertEqual(cap.count, 500)
        self.assertLessEqual(len(cap.recent), cap.LIVE_LINES + 1)
        self.assertLessEqual(len(cap.shown), cap.DISPLAY_LINES)
        lines = cap.transcript().splitlines()
        self.assertEqual(len(lines), 500)
        self.assertTrue(lines[0].endswith('Word0 word1 word2 word3 word4 word5'))
        self.assertIn('word2999', lines[-1])
        self.assertTrue(updates[-1].endswith('word2999'))
        self.assertIsNone(cap.raw)  # raw history is kept only for benchmark tracing

    def test_without_caption_updates_memory_is_bounded_too(self):
        cap = engine.Captioner(fixtures.FakeRecognizer([f'word{i} ' for i in range(1000)]))
        for _ in range(300):
            talk(cap, 3)
        self.assertEqual(cap.count, 300)
        self.assertLessEqual(len(cap.recent), cap.DISPLAY_LINES + cap.LIVE_LINES + 1)
        self.assertEqual(len(cap.transcript().splitlines()), 300)

    def test_recovery_continues_the_same_transcript_file(self):
        events = fixtures.Events()
        worker = engine.RecognitionWorker(events, load=lambda: (fixtures.FakeRecognizer(['before ', 'after ']), None))
        worker.start()
        self.addCleanup(lambda: (worker.stop(), worker.join(3)))
        events.wait('ready')
        store = worker.captioner.store
        worker.feed(0, fixtures.SPEECH)
        events.snapshot(worker)
        worker.restart()
        worker.feed(0, fixtures.SPEECH)
        self.assertIs(worker.captioner.store, store)
        text = events.snapshot(worker)
        self.assertEqual(text.lower().count('before'), 1)
        self.assertIn('after', text.lower())

    def test_tracing_keeps_the_complete_raw_text(self):
        events = fixtures.Events()
        traces = []
        worker = engine.RecognitionWorker(events, load=lambda: (fixtures.FakeRecognizer(['one ', 'two ']), None),
                                          on_trace=traces.append)
        worker.start()
        self.addCleanup(lambda: (worker.stop(), worker.join(3)))
        events.wait('ready')
        for _ in range(2):
            worker.feed(0, fixtures.SPEECH)
        events.snapshot(worker)
        self.assertEqual(traces[-1], 'one two')
        with self.assertRaises(RuntimeError):
            engine.Captioner(fixtures.FakeRecognizer()).raw_text()


class WordBoundaryTests(unittest.TestCase):
    def make(self, prefix):
        self.rec = StrippedRecognizer([prefix])
        self.updates = []
        return engine.Captioner(self.rec, FakePunct(), on_update=self.updates.append)

    def wait_without_new_tokens(self, cap):
        for _ in range(10):
            cap.feed(SPEECH)  # sound continues; only the text is unchanged

    def test_a_pause_over_background_sound_finishes_the_whole_line(self):
        # A microphone or a video with music is never digitally silent: holding the last
        # word until digital silence moved every line's last word onto the next line.
        cap = self.make('we understand')
        cap.feed(SPEECH)
        self.wait_without_new_tokens(cap)
        self.assertEqual(cap.count, 1)
        self.assertFalse(cap.partial.strip())
        self.rec.script.append(' today')
        cap.feed(SPEECH)
        cap.flush()
        lines = [line.split('] ', 1)[1] for line in cap.transcript().splitlines()]
        self.assertEqual(lines, ['We understand', 'today.'])  # not ['We', 'understand today.']

    def test_real_digital_silence_can_finish_a_single_word(self):
        cap = self.make('hello')
        cap.feed(SPEECH)
        for _ in range(9):
            cap.feed(SILENCE)
        self.assertEqual(cap.count, 1)
        self.assertFalse(cap.partial.strip())
        self.assertEqual(transcript_words(cap.transcript()), 'Hello.')

    def test_length_limit_does_not_insert_spaces_inside_a_long_word(self):
        word = 'x' * (engine.MAX_LINE + 20)
        cap = self.make(word)
        cap.feed(SPEECH)
        self.wait_without_new_tokens(cap)
        self.assertEqual(cap.count, 0)
        self.rec.script.append(' end')
        cap.feed(SPEECH)
        cap.flush()
        self.assertEqual(transcript_words(cap.transcript()).lower(), word + ' end.')


class TranscriptFormattingTests(unittest.TestCase):
    def make(self, script, punctuation=None):
        self.rec, self.updates = FakeRecognizer(script), []
        return engine.Captioner(self.rec, punctuation or FakePunct(), on_update=self.updates.append)

    def test_two_lines_export_the_same_sentence_as_the_caption_passage(self):
        cap = self.make(['hello ', 'world '])
        cap.feed(SPEECH)
        cap.feed(SILENCE * 12)
        cap.feed(SPEECH)
        cap.flush()
        self.assertEqual(self.updates[-1], 'Hello world.')
        self.assertEqual(transcript_words(cap.transcript()), self.updates[-1])

    def test_copying_does_not_freeze_punctuation_before_the_next_words_arrive(self):
        cap = self.make(['hello ', 'world '])
        cap.feed(SPEECH)
        cap.feed(SILENCE * 12)
        before = cap.transcript()
        cap.feed(SPEECH)
        after = cap.transcript()
        self.assertEqual(transcript_words(before), 'Hello.')
        self.assertEqual(transcript_words(after), 'Hello world.')
        self.assertEqual(before.split(']')[0], after.split(']')[0])

    def test_punctuation_whitespace_changes_do_not_drop_exported_words(self):
        class ExpandedPunctuation(FakePunct):
            def add_punctuation_with_case(self, text):
                return super().add_punctuation_with_case(text.replace('cannot', 'can not'))

        cap = self.make(['cannot ', 'go '], ExpandedPunctuation())
        cap.feed(SPEECH)
        cap.feed(SILENCE * 12)
        cap.feed(SPEECH)
        cap.flush()
        self.assertEqual(self.updates[-1], 'Can not go.')
        self.assertEqual(transcript_words(cap.transcript()), self.updates[-1])

    def test_unchanged_exports_reuse_the_visible_punctuation(self):
        class ChangingPunctuation:
            calls = 0

            def add_punctuation_with_case(self, text):
                self.calls += 1
                return text.capitalize() + ('.' if self.calls % 2 else '?')

        punct = ChangingPunctuation()
        cap = self.make(['hello '], punct)
        cap.feed(SPEECH)
        calls = punct.calls
        for _ in range(3):
            self.assertEqual(transcript_words(cap.transcript()), self.updates[-1])
        self.assertEqual(punct.calls, calls)

    def test_settled_punctuation_survives_scrolling_and_every_word_is_exported_once(self):
        cap = self.make([f'line{i} word ' for i in range(200)])
        with patch.object(engine.Captioner, 'DISPLAY_LINES', 3):
            for _ in range(200):
                cap.feed(SPEECH)
                cap.feed(SILENCE * 12)
            lines = cap.transcript().splitlines()
            self.assertEqual(len(lines), 200)
            self.assertEqual(transcript_words('\n'.join(lines[-3:])), self.updates[-1])
            for i in range(200):
                self.assertEqual(transcript_words(lines[i]).lower().split()[0], f'line{i}')
            self.assertLessEqual(len(cap.recent), cap.LIVE_LINES + 1)
            self.assertEqual(cap.store.count, cap.settled)

    def test_recovery_keeps_pending_lines_and_the_same_exported_punctuation(self):
        events = Events()
        rec = FakeRecognizer(['hello ', 'world ', 'again '])
        worker = engine.RecognitionWorker(events, load=lambda: (rec, FakePunct()))
        worker.start()
        self.addCleanup(lambda: (worker.stop(), worker.join(3)))
        events.wait('ready')
        worker.feed(0, SPEECH)
        worker.feed(0, SILENCE * 12)
        worker.feed(0, SPEECH)
        before = events.snapshot(worker)
        rec.fail = True
        worker.feed(0, SPEECH)
        events.wait('error')
        rec.fail = False
        worker.restart()
        self.assertEqual(events.snapshot(worker), before)
        worker.feed(0, SPEECH)
        after = events.snapshot(worker)
        self.assertEqual(transcript_words(after), 'Hello world again.')
        worker.clear(1)
        self.assertEqual(events.snapshot(worker), '')


class WarmUpTests(unittest.TestCase):
    # NowCaption's own model (1.1.6) shows words up to 80 ms later when speech starts on a
    # stream's very first sample, so each new stream gets silence in front of its first block.
    class Rec(FakeRecognizer):
        def __init__(self, script):
            super().__init__(script)
            self.accepted = []

        def create_stream(self):
            rec = self

            class Stream(FakeStream):
                def accept_waveform(self, rate, samples):
                    super().accept_waveform(rate, samples)
                    rec.accepted.append(np.asarray(samples))
            return Stream(self)

    def test_the_first_block_of_a_stream_comes_after_the_warm_up_silence(self):
        rec = self.Rec(['hello '] * 10)
        cap = engine.Captioner(rec)
        cap.feed(BLOCK)
        cap.feed(BLOCK)
        warm = int(engine.WARMUP_S * engine.RATE)
        self.assertEqual(len(rec.accepted), 2, 'the silence goes in the same call as the first block')
        first, second = rec.accepted
        self.assertEqual(len(first), warm + 640)
        self.assertFalse(first[:warm].any())
        self.assertTrue(first[warm:].all())
        self.assertEqual(len(second), 640)

    def test_clear_starts_a_new_stream_that_is_warmed_up_again(self):
        rec = self.Rec(['hello '] * 10)
        cap = engine.Captioner(rec)
        cap.feed(BLOCK)
        cap.clear()
        cap.feed(BLOCK)
        self.assertEqual([len(x) for x in rec.accepted], [int(engine.WARMUP_S * engine.RATE) + 640] * 2)


class CasedModelTests(unittest.TestCase):
    """1.2.5's language packs write their own capitals and punctuation. Their words are shown as
    written; a sentence's final mark that only came once the next sentence began goes back to the
    end of its line, and an opening ¿ or ¡ written straight after the word before gets a space."""

    def make(self, script):
        self.updates = []
        return engine.Captioner(FakeRecognizer(script), FakePunct(), on_update=self.updates.append,
                                keep_raw=True, cased=True)

    def lines(self, cap):
        return [line.split('] ', 1)[1] for line in cap.transcript().splitlines()]

    def test_words_are_shown_as_the_model_wrote_them(self):
        cap = self.make(['das ', 'iPhone ', 'ist ', 'gut'])
        talk(cap, 4)
        self.assertEqual(self.lines(cap), ['das iPhone ist gut'])  # no punctuation model, no sentence case

    def test_turkish_dotted_and_dotless_i_stay_as_the_model_wrote_them(self):
        # Turkish pairs İ with i and I with ı; Python's upper() and lower() pair I with i, so recasing would
        # write "Istanbul" or "ıyi". The words grow while they are spoken, as the pack writes them.
        cap = self.make(['İst', 'anbul ', 'ılık ', 've ', 'iyi. ', 'Işık'])
        talk(cap, 6)
        self.assertEqual(self.lines(cap), ['İstanbul ılık ve iyi. Işık'])
        self.assertEqual(self.updates[-1], 'İstanbul ılık ve iyi. Işık')
        written = ['İstanbul', 'ılık', 've', 'iyi.', 'Işık']
        shown = {w for u in self.updates for w in u.split()}
        self.assertFalse({w for w in shown if not any(full.startswith(w) for full in written)})  # only as written

    def test_a_late_full_stop_goes_back_to_the_end_of_its_line(self):
        cap = self.make(['Das ', 'ist ', 'gut', '. Und ', 'dann?'])
        talk(cap, 3)
        self.assertEqual(self.lines(cap), ['Das ist gut'])
        cap.feed(SPEECH)
        self.assertTrue(self.updates[-1].startswith('Das ist gut. Und'), self.updates[-1])
        talk(cap, 1)
        self.assertEqual(self.lines(cap), ['Das ist gut.', 'Und dann?'])
        self.assertEqual(cap.raw_text(), 'Das ist gut. Und dann?')

    def test_a_late_mark_on_its_own_ends_the_line_too(self):
        cap = self.make(['Wie ', 'geht', '?', 'Gut.'])
        talk(cap, 2)
        talk(cap, 1)  # the question mark alone, then another pause
        talk(cap, 1)
        self.assertEqual(self.lines(cap), ['Wie geht?', 'Gut.'])

    def test_a_late_persian_question_mark_goes_back_to_the_end_of_its_line(self):
        cap = self.make(['حال ', 'شما ', 'چطور ', 'است', '؟ ', 'خوبم.'])
        talk(cap, 4)
        talk(cap, 2)
        self.assertEqual(self.lines(cap), ['حال شما چطور است؟', 'خوبم.'])

    def test_a_late_hindi_danda_goes_back_to_the_end_of_its_line(self):
        cap = self.make(['मैं ', 'ठीक ', 'हूँ', '। ', 'धन्यवाद।'])
        talk(cap, 3)
        talk(cap, 2)
        self.assertEqual(self.lines(cap), ['मैं ठीक हूँ।', 'धन्यवाद।'])

    def test_a_late_mark_reaches_a_line_already_frozen_only_while_it_is_live(self):
        cap = self.make(['Eins', 'zwei', 'drei', '.', 'vier'])
        for _ in range(3):
            talk(cap, 1)
        self.assertEqual(cap.count - cap.settled, cap.LIVE_LINES)  # the newest lines are still live
        talk(cap, 1)
        talk(cap, 1)
        self.assertEqual(self.lines(cap), ['Eins', 'zwei', 'drei.', 'vier'])

    def test_a_mark_before_any_words_is_dropped(self):
        cap = self.make(['. ', 'Hallo'])
        talk(cap, 2)
        self.assertEqual(self.lines(cap), ['Hallo'])

    def test_an_opening_question_mark_gets_a_space_after_a_comma(self):
        cap = self.make(['Bueno', ',¿', 'qué ', 'tal?', ' ¿Y ', 'tú?¡', 'Hola!'])
        talk(cap, 7)
        self.assertEqual(self.lines(cap), ['Bueno, ¿qué tal? ¿Y tú? ¡Hola!'])

    def test_english_is_not_changed(self):
        cap = engine.Captioner(FakeRecognizer(['hello ', '. there']), FakePunct())
        talk(cap, 1)
        talk(cap, 1)
        self.assertEqual(self.lines(cap), ['Hello', '. there.'])  # the mark stays where it came



class ChineseTests(unittest.TestCase):
    """A Chinese pack writes no spaces (1.2.6): each character is a word to the Captioner, and the
    transcript reads without spaces."""

    def make(self, script):
        self.updates = []
        return engine.Captioner(FakeRecognizer(script), FakePunct(), on_update=self.updates.append,
                                keep_raw=True, cased=True)

    def lines(self, cap):
        return [line.split('] ', 1)[1] for line in cap.transcript().splitlines()]

    def test_the_transcript_reads_without_spaces(self):
        cap = self.make(['你好', '，', '我们', '用Linux'])
        talk(cap, 4)
        self.assertEqual(self.lines(cap), ['你好，我们用 Linux'])
        self.assertEqual(self.updates[-1].split(), ['你', '好，', '我', '们', '用', 'Linux'])
        self.assertEqual(cap.raw_text(), '你好，我们用 Linux')

    def test_japanese_reads_without_spaces_around_latin_words(self):
        # 1.2.19: a Japanese pack's Captioner is tight (words.TIGHT): "10月1日", not "10 月 1 日"
        self.updates = []
        cap = engine.Captioner(FakeRecognizer(['10月1日に', 'Tシャツを', '買った']), FakePunct(),
                               on_update=self.updates.append, keep_raw=True, cased=True, tight=True)
        talk(cap, 3)
        self.assertEqual(self.lines(cap), ['10月1日にTシャツを買った'])
        self.assertEqual(cap.raw_text(), '10月1日にTシャツを買った')

    def test_a_late_full_stop_goes_back_to_the_end_of_its_line(self):
        cap = self.make(['你好', '。我们', '走吧'])
        talk(cap, 1)
        talk(cap, 2)
        self.assertEqual(self.lines(cap), ['你好。', '我们走吧'])

    def test_a_long_line_ends_after_a_comma_rather_than_inside_a_word(self):
        phrase = '我们今天讨论这个问题'  # 10 characters, 20 with the spaces between them
        script = [phrase, '，'] * 4 + [phrase] * 4
        cap = self.make(script)
        for _ in script:
            cap.feed(SPEECH)
        cap.flush()
        lines = self.lines(cap)
        self.assertGreater(len(lines), 1)
        self.assertTrue(lines[0].endswith('，'), lines)
        self.assertEqual(''.join(lines), ''.join(script))


class Guesses(FakeStream):
    def accept_waveform(self, rate, samples):
        self.rec.accepted.append(len(samples))
        if np.abs(samples).max(initial=0) > 0.01 and self.rec.guesses:  # speech, not a quiet hum
            self.text = self.rec.guesses.pop(0)
        self.ready = True


class BeamRecognizer(FakeRecognizer):
    """A beam search: each block of speech brings its whole best guess so far, which may change words
    it gave before (load_recognizer sets rewrites for more than one path)."""
    rewrites = True

    def __init__(self, guesses):
        super().__init__()
        self.guesses = list(guesses)
        self.resets, self.streams, self.accepted = 0, 0, []

    def reset(self, stream):
        self.resets += 1
        super().reset(stream)

    def create_stream(self):
        self.streams += 1
        if self.streams > 1:  # the Captioner started again on a new stream
            self.resets += 1
        return Guesses(self)

    def get_result(self, stream):
        return stream.text.strip()


class BeamSearchTests(unittest.TestCase):
    """Beam search (Chinese, from 1.2.7) changes words already shown. Words on screen for
    HOLD_S and finished lines must never change, the newest words may, and the transcript, history and
    Captioner's offsets must neither double nor lose a word when the recognizer rewrites frozen text.
    Each block of SPEECH is 0.1 s; a stream's first block comes after WARMUP_S of silence."""

    def make(self, guesses, cased=False):
        self.updates = []
        return engine.Captioner(BeamRecognizer(guesses), on_update=self.updates.append, keep_raw=True, cased=cased)

    def lines(self, cap):
        return [line.split('] ', 1)[1] for line in cap.transcript().splitlines()]

    def test_a_greedy_recognizer_is_not_held(self):
        self.assertIsNone(engine.Captioner(FakeRecognizer()).steady)
        self.assertIsNotNone(self.make([]).steady)

    def test_the_newest_words_may_still_change(self):
        cap = self.make(['the cat', 'the cat sad', 'the cat sat'])
        for _ in range(3):
            cap.feed(SPEECH)
        self.assertEqual([u.lower() for u in self.updates], ['the cat', 'the cat sad', 'the cat sat'])
        talk(cap, 0)
        self.assertEqual(self.lines(cap), ['The cat sat'])

    def test_words_on_screen_for_hold_s_are_never_rewritten(self):
        growing = ['the cat', 'the cat sat', 'the cat sat on', 'the cat sat on the', 'the cat sat on the mat',
                   'the cat sat on the mat now', 'the cat sat on the mat now and']
        cap = self.make(growing + ['a cat sat on the mat now and then'])
        for _ in range(len(growing) + 1):  # "the" has been on screen 0.7 s when the last guess drops it
            cap.feed(SPEECH)
        self.assertFalse([u for u in self.updates if u.lower().startswith('a cat')])
        self.assertEqual(self.updates[-1].lower(), 'the cat sat on the mat now and then')
        talk(cap, 0)
        self.assertEqual(self.lines(cap), ['The cat sat on the mat now and then'])

    def test_finished_lines_never_change_and_nothing_is_doubled_or_lost(self):
        cap = self.make(['hello', 'hello there', 'hullo there friend', 'hullo there friend of',
                         'hullo their friend of mine'])
        cap.feed(SPEECH)
        talk(cap, 1)  # a pause: "hello there" is a line
        self.assertEqual(self.lines(cap), ['Hello there'])
        talk(cap, 3)
        self.assertEqual(self.lines(cap), ['Hello there', 'friend of mine'])  # one passage, sentence-cased
        self.assertEqual(cap.raw_text(), 'hello there friend of mine')
        self.assertFalse([u for u in self.updates if 'hullo' in u.lower() or 'their' in u.lower()])

    def test_a_frozen_word_the_recognizer_drops_is_not_shown_twice_when_it_comes_back(self):
        cap = self.make(['我们在这里', '我们在这里', '我们在这里', '我们在这里', '我们在这里', '我们在这里', '我们',
                         '我们在这里好', '我们在这里好的'], cased=True)
        for _ in range(9):
            cap.feed(SPEECH)
        self.assertEqual(self.updates[-1].split(), list('我们在这里好的'))
        talk(cap, 0)
        self.assertEqual(self.lines(cap), ['我们在这里好的'])

    def test_a_late_full_stop_still_goes_back_to_the_end_of_its_line(self):
        cap = self.make(['你好', '你好。我们', '你好。我们走吧'], cased=True)
        talk(cap, 1)
        talk(cap, 2)
        self.assertEqual(self.lines(cap), ['你好。', '我们走吧'])
        self.assertEqual(cap.raw_text(), '你好。我们走吧')

    def test_a_pause_in_digital_silence_starts_a_fresh_warmed_up_stream(self):
        cap = self.make(['hello', 'hello there', 'next', 'next words'])
        cap.feed(SPEECH)
        cap.feed(SPEECH)
        for _ in range(12):  # over SILENCE_FLUSH_S of digital silence: a flush
            cap.feed(SILENCE)
        warm = int(engine.WARMUP_S * engine.RATE)
        self.assertEqual(cap.rec.resets, 1)
        self.assertEqual(cap.rec.accepted[-1], warm)  # warmed up at once, in the pause
        self.assertEqual((cap.done, cap.steady.kept), (0, ''))
        talk(cap, 2)
        self.assertEqual(self.lines(cap), ['Hello there', 'next words'])
        self.assertEqual(cap.raw_text(), 'hello there next words')
        greedy = engine.Captioner(FakeRecognizer(['hello ', 'there ']))
        talk(greedy, 2)
        self.assertEqual(greedy.done, len('hello there '))  # greedy search keeps its stream

    def test_a_long_stream_starts_again_at_the_first_natural_break_past_the_limit(self):
        words = [f'word{i:03d}' for i in range(200)]  # 1,399 characters
        # a reset stream's guesses start again from nothing
        before = [' '.join(words[:i + 1]) for i in range(150)]
        after = [' '.join(words[150:i + 1]) for i in range(150, 200)]
        cap = self.make(before + after + [' '.join(words[150:] + ['more'])])
        quiet = np.full(1600, 3, dtype=np.int16).tobytes()  # not digital silence: no flush, a pause only
        for _ in range(150):
            cap.feed(SPEECH)
        self.assertEqual(cap.rec.resets, 0)  # past the limit, but no break yet
        for _ in range(9):
            cap.feed(quiet)
        self.assertEqual(cap.rec.resets, 1)
        for _ in range(50):
            cap.feed(SPEECH)
        talk(cap, 1)
        raw = cap.raw_text().split()
        self.assertEqual(raw, words + ['more'])

    def test_the_stream_reset_at_a_natural_break_starts_holding_again(self):
        words = [f'word{i:04d}' + 'x' * 50 for i in range(400)]  # over 20,000 characters
        guesses = [' '.join(words[:i + 1]) for i in range(len(words))]
        cap = self.make(guesses + ['fresh', 'fresh start'])
        for _ in range(len(words)):
            cap.feed(SPEECH)
        for _ in range(30):  # a pause commits the line, then the stream is reset
            cap.feed(SILENCE)
        self.assertEqual((cap.steady.kept, cap.steady.raw), ('', ''))
        talk(cap, 2)
        transcript = cap.transcript().lower()
        self.assertEqual(transcript.count('word0000'), 1)
        self.assertEqual(transcript.count('word0399'), 1)
        self.assertEqual(transcript.count('fresh start'), 1)


class SilenceRestartTests(unittest.TestCase):
    """Digital silence (a video paused, nothing playing: the desktop's monitor gives exact zeros)
    ends the line, and the next sound starts on a new stream, warmed up at once as a new stream
    is. A stream that went on missed the first seconds of the next speech in the language packs
    (Spanish, 100 YouTube test clips: 16.71% words wrong on one stream, 7.75% with this). Quiet
    sound that is not exactly zero keeps its stream, so speech without digital silence is
    captioned as before."""

    class Rec(FakeRecognizer):
        def __init__(self, script=()):
            super().__init__(script)
            self.streams, self.accepted = 0, []

        def create_stream(self):
            rec = self
            rec.streams += 1

            class Stream(FakeStream):
                def accept_waveform(self, rate, samples):
                    rec.accepted.append(len(samples))
                    super().accept_waveform(rate, samples)
            return Stream(self)

        @property
        def resets(self):
            """Streams made after the first: the times the Captioner started again."""
            return self.streams - 1

    def lines(self, cap):
        return [line.split('] ', 1)[1] for line in cap.transcript().splitlines()]

    def test_digital_silence_starts_a_fresh_stream_warmed_up_at_once(self):
        rec = self.Rec(['hello ', 'there '])
        cap = engine.Captioner(rec, keep_raw=True)
        cap.feed(SPEECH)
        cap.feed(SPEECH)
        for _ in range(12):  # 1.2 s of exact zeros: past SILENCE_FLUSH_S
            cap.feed(SILENCE)
        self.assertEqual(rec.resets, 1)
        self.assertEqual(rec.accepted[-1], int(engine.WARMUP_S * engine.RATE))  # in the silence, not later
        self.assertEqual((cap.done, cap.partial), (0, ''))
        for _ in range(30):  # more silence: nothing more happens
            cap.feed(SILENCE)
        self.assertEqual(rec.resets, 1)
        rec.script += ['again ']
        cap.feed(SPEECH)  # the next sound goes straight in: the stream is warmed up already
        self.assertEqual(rec.accepted[-1], len(SPEECH) // 2)
        talk(cap, 0)
        self.assertEqual(self.lines(cap), ['Hello there', 'again'])
        self.assertEqual(cap.raw_text(), 'hello there again')

    def test_a_quiet_pause_keeps_the_stream(self):
        rec = self.Rec(['hello ', 'there '])
        cap = engine.Captioner(rec)
        cap.feed(SPEECH)
        cap.feed(SPEECH)
        quiet = np.full(1600, 2, dtype=np.int16).tobytes()  # 0.1 s at about -84 dBFS
        for _ in range(20):
            cap.feed(quiet)
        self.assertEqual(self.lines(cap), ['Hello there'])  # the pause still ends the line
        self.assertEqual(rec.resets, 0)

    def test_a_short_digital_gap_keeps_the_stream(self):
        rec = self.Rec(['hello ', 'there '])
        cap = engine.Captioner(rec)
        cap.feed(SPEECH)
        for _ in range(9):  # 0.9 s, under SILENCE_FLUSH_S
            cap.feed(SILENCE)
        cap.feed(SPEECH)
        self.assertEqual(rec.resets, 0)

    def test_a_flush_for_a_new_sound_source_does_not_restart_the_stream(self):
        rec = self.Rec(['hello '])
        cap = engine.Captioner(rec)
        cap.feed(SPEECH)
        cap.flush()  # the worker flushes the old source's words, then makes a new Captioner
        self.assertEqual(rec.resets, 0)


class UnstickTests(unittest.TestCase):
    """Two people talking at once could leave the model following the voice that stopped: no new
    words for seconds while the other one went on. A fresh stream takes over (Captioner.unstick)."""

    class Rec(FakeRecognizer):
        def __init__(self, script=()):
            super().__init__(script)
            self.created = 0

        def create_stream(self):
            self.created += 1
            return FakeStream(self)

    @staticmethod
    def stick(stream):
        """The stream hears sound but gives no more words, as the model did after an overlap."""
        stream.accept_waveform = lambda rate, samples: setattr(stream, 'ready', True)

    def test_a_stuck_stream_gives_way_to_a_fresh_one_with_the_words_it_missed(self):
        rec = self.Rec(['one ', 'two ', 'three ', 'four '])
        cap = engine.Captioner(rec, keep_raw=True)
        for _ in range(4):  # words are coming
            cap.feed(SPEECH)
        stuck = cap.stream
        self.stick(stuck)
        rec.script += ['five ', 'six ']
        for _ in range(15):  # 1.5 s of speech with no word: past STALL_S
            cap.feed(SPEECH)
        self.assertEqual(cap.unstuck, 1)
        self.assertIsNot(cap.stream, stuck)
        talk(cap, 0)
        self.assertEqual(cap.raw_text(), 'one two three four five six')

    def test_sound_that_never_gave_words_is_left_alone(self):
        rec = self.Rec([])
        cap = engine.Captioner(rec)
        for _ in range(50):  # 5 s of sound, music say, and no words at all
            cap.feed(SPEECH)
        self.assertEqual((cap.unstuck, rec.created), (0, 1))

    def test_a_pause_in_quiet_sound_is_not_a_stall(self):
        rec = self.Rec(['one ', 'two ', 'three '])
        cap = engine.Captioner(rec)
        for _ in range(3):
            cap.feed(SPEECH)
        hush = np.full(1600, 50, dtype=np.int16).tobytes()  # under STALL_FLOOR
        for _ in range(30):
            cap.feed(hush)
        self.assertEqual((cap.unstuck, rec.created), (0, 1))

    def test_a_fresh_stream_that_hears_nothing_waits_longer_before_the_next_try(self):
        rec = self.Rec(['one ', 'two ', 'three '])
        cap = engine.Captioner(rec)
        for _ in range(3):
            cap.feed(SPEECH)
        self.stick(cap.stream)
        for _ in range(100):  # 10 s of sound with no words from any stream
            cap.feed(SPEECH)
        self.assertEqual(cap.unstuck, 0)
        # tries after 1.2, then 2.4 and 4.8 s more of it: 3 fresh streams, not one every 1.2 s
        self.assertEqual(rec.created - 1, 3)

    def test_takeovers_are_at_least_stall_every_s_apart(self):
        rec = self.Rec(['one ', 'two ', 'three ', 'four '])
        cap = engine.Captioner(rec)
        for _ in range(4):
            cap.feed(SPEECH)
        self.stick(cap.stream)
        rec.script += ['five ', 'six ', 'seven ', 'eight ']
        for _ in range(15):
            cap.feed(SPEECH)
        self.assertEqual(cap.unstuck, 1)
        for _ in range(3):  # the fresh stream gives words, then sticks too
            cap.feed(SPEECH)
        self.stick(cap.stream)
        rec.script += ['nine ']
        for _ in range(30):  # 3 s: past STALL_S, but within STALL_EVERY_S of the first takeover
            cap.feed(SPEECH)
        self.assertEqual(cap.unstuck, 1)
        for _ in range(80):
            cap.feed(SPEECH)
        self.assertEqual(cap.unstuck, 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
