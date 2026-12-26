#!/usr/bin/env python3
"""Sound labels ("[Laughter]", engine/sounds.py): the sounds that can be labelled and their names
(sounds.json), when a label shows (thresholds, holding a sound that goes on, no repeats, sounds that
cover others), the thread that hears the sound, the labels in the captions, the transcript and the
subtitles, the recognition worker's part, and everything without the sound model. Fake models; no
GTK or audio server. The real model is used only if it is there (test_the_real_model_...).
"""
import importlib.util
import json
import os
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine
from nowcaption.engine import sounds
from support.fakes import SILENCE, SPEECH, Events, FakePunct, FakeRecognizer

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'src' / 'nowcaption' / 'engine' / 'sounds.json'
INDEX = {s.key: s.classes[0] for s in sounds.sounds()}


def probs(**found):
    """The model's probabilities with these sounds (by key) at these values, every other class at 0."""
    p = np.zeros(sounds.CLASSES, np.float32)
    for key, value in found.items():
        p[INDEX[key]] = value
    return p


def heard(labels, series, start=1.0):
    """Feed SoundLabels one window a second: series of dicts (key: probability). Returns [(time, key)]."""
    shown = []
    for i, found in enumerate(series):
        t = start + i
        shown += [(t, key) for key in labels.update(probs(**found), t)]
    return shown


def talk(cap, words):
    for _ in range(words):
        cap.feed(SPEECH)
    for _ in range(9):
        cap.feed(SILENCE)


def lines(cap):
    return [line.split('] ', 1)[1] for line in cap.transcript().splitlines()]


class CuratedSoundsTests(unittest.TestCase):
    """sounds.json: a short list of sounds worth a caption, never speech or a vague class, each
    with an English name; NowCaption's own names (MIT), with the model's classes by number."""

    SPEECH = set(range(8))  # AudioSet's first classes: speech of every kind

    def setUp(self):
        self.data = json.loads(DATA.read_text(encoding='utf-8'))

    def test_the_names_are_nowcaptions_own_with_no_audioset_text(self):
        self.assertIn('MIT', self.data['licence'])
        self.assertNotIn('CC BY-SA', self.data['licence'])
        for s in self.data['sounds']:  # only the classes' numbers, not AudioSet's IDs or names
            self.assertTrue(all(set(c) == {'index'} for c in s['classes']), s['key'])

    def test_a_curated_set_of_sounds_with_their_classes(self):
        found = sounds.sounds()
        self.assertTrue(25 <= len(found) <= 40, len(found))
        self.assertEqual(len({s.key for s in found}), len(found))
        for s in found:
            self.assertTrue(s.classes, s.key)
            self.assertTrue(all(0 <= c < sounds.CLASSES for c in s.classes), s.key)
            self.assertFalse(set(s.classes) & self.SPEECH, s.key)
        for key in ('music', 'laughter', 'applause', 'doorbell', 'phone', 'siren', 'dog', 'baby_crying'):
            self.assertIn(key, sounds.by_key())

    # AudioSet's numbers for Speech, Male speech, Conversation, Narration, Animal, Domestic animals,
    # Vehicle, Silence and Inside, small room: classes too vague (or speech) to label
    VAGUE = {0, 1, 4, 5, 72, 73, 300, 500, 506}

    def test_never_speech_or_a_vague_class(self):
        numbers = {c['index'] for s in self.data['sounds'] for c in s['classes']}
        self.assertFalse(numbers & self.VAGUE, numbers & self.VAGUE)

    def test_every_sound_has_a_name_in_every_listed_language(self):
        for s in self.data['sounds']:
            self.assertEqual(set(s['names']), set(self.data['languages']), s['key'])
            self.assertTrue(all(name.strip() for name in s['names'].values()), s['key'])
        self.assertEqual(self.data['languages'][0], 'en')


class LabelTests(unittest.TestCase):
    def test_labels_are_in_square_brackets(self):
        self.assertEqual(sounds.label('laughter'), '[Laughter]')
        self.assertEqual(sounds.label('phone', 'en'), '[Phone ringing]')

    def test_a_caption_language_with_names_has_them(self):
        self.assertEqual(sounds.label('laughter', 'de'), '[Lachen]')
        self.assertEqual(sounds.label('applause', 'fr'), '[Applaudissements]')
        self.assertEqual(sounds.label('dog', 'ru'), '[Лай собаки]')

    def test_chinese_has_full_width_brackets(self):
        self.assertEqual(sounds.label('music', 'zh'), '［音乐］')

    def test_japanese_has_names_in_full_width_brackets(self):
        self.assertEqual(sounds.label('laughter', 'ja'), '［笑い］')
        self.assertEqual(sounds.label('music', 'ja'), '［音楽］')

    def test_croatian_and_slovak_have_names_too(self):
        self.assertEqual(sounds.label('laughter', 'hr'), '[Smijeh]')
        self.assertEqual(sounds.label('doorbell', 'sk'), '[Zvonček pri dverách]')

    def test_a_language_without_names_falls_back_to_english(self):
        for language in ('xx', ''):
            self.assertEqual(sounds.label('doorbell', language), '[Doorbell]')

    def test_an_unknown_sound_is_an_error(self):
        with self.assertRaises(KeyError):
            sounds.label('speech')


class SoundLabelsTests(unittest.TestCase):
    """When a label shows: each sound once as it starts, after its threshold, not on every window
    while it goes on, and again only after it has been gone for a while."""

    def test_below_the_threshold_nothing_shows(self):
        labels = sounds.SoundLabels()
        on = sounds.by_key()['doorbell'].tuning.on
        self.assertEqual(heard(labels, [{'doorbell': on - 0.01}] * 5), [])
        self.assertEqual(heard(labels, [{'doorbell': on}], start=10), [(10, 'doorbell')])

    def test_a_sound_that_goes_on_shows_once(self):
        labels = sounds.SoundLabels()
        shown = heard(labels, [{'applause': 0.9}] * 20)
        self.assertEqual(shown, [(1, 'applause')])

    def test_a_dip_above_off_keeps_it_going(self):
        labels = sounds.SoundLabels()
        t = sounds.by_key()['applause'].tuning
        series = [{'applause': 0.9}, {'applause': t.off}, {'applause': t.off}] * 10
        self.assertEqual(heard(labels, series), [(1, 'applause')])

    def test_a_short_gap_does_not_show_it_again(self):
        labels = sounds.SoundLabels()
        t = sounds.by_key()['laughter'].tuning
        gap = int(t.hold) - 1
        series = [{'laughter': 0.9}] * 3 + [{}] * gap + [{'laughter': 0.9}] * 3
        self.assertEqual(heard(labels, series), [(1, 'laughter')])

    def test_after_a_long_gap_it_shows_again(self):
        labels = sounds.SoundLabels()
        t = sounds.by_key()['laughter'].tuning
        gap = int(max(t.hold, t.again)) + 2
        series = [{'laughter': 0.9}] * 3 + [{}] * gap + [{'laughter': 0.9}] * 3
        shown = heard(labels, series)
        self.assertEqual([key for _, key in shown], ['laughter', 'laughter'])
        self.assertEqual(shown[1][0], 1 + 3 + gap)

    def test_music_needs_several_windows_in_a_row(self):
        need = sounds.by_key()['music'].tuning.need
        self.assertGreaterEqual(need, 2)  # a jingle or a sound effect is not music
        labels = sounds.SoundLabels()
        self.assertEqual(heard(labels, ([{'music': 0.9}] * (need - 1) + [{}]) * 3), [])
        self.assertEqual(heard(labels, [{'music': 0.9}] * need, start=20), [(20 + need - 1, 'music')])

    def test_music_under_speech_shows_once_not_on_every_line(self):
        need = sounds.by_key()['music'].tuning.need
        rng = np.random.default_rng(0)
        series = [{'music': float(rng.uniform(0.25, 0.7))} for _ in range(120)]  # two minutes, up and down
        series[:need] = [{'music': 0.7}] * need
        self.assertEqual(heard(sounds.SoundLabels(), series), [(need, 'music')])

    def test_a_sound_that_covers_another_hides_it(self):
        labels = sounds.SoundLabels()
        shown = heard(labels, [{'smoke_alarm': 0.6, 'alarm': 0.9}] * 5)
        self.assertEqual(shown, [(1, 'smoke_alarm')])  # a smoke alarm is an alarm: one label
        self.assertEqual(heard(sounds.SoundLabels(), [{'alarm': 0.9}]), [(1, 'alarm')])

    def test_singing_covers_music(self):
        series = [{'music': 0.9, 'singing': 0.8}] * 4 + [{'music': 0.9}] * 5
        shown = heard(sounds.SoundLabels(), series)
        self.assertEqual([key for _, key in shown], ['singing'])  # and not [Music] when the singing stops

    def test_several_sounds_at_once_most_likely_first_and_at_most_two(self):
        shown = heard(sounds.SoundLabels(), [{'dog': 0.6, 'doorbell': 0.9, 'knocking': 0.7}])
        self.assertEqual([key for _, key in shown], ['doorbell', 'knocking'])
        self.assertEqual(sounds.MAX_AT_ONCE, 2)

    def test_reset_forgets_what_was_heard(self):
        labels = sounds.SoundLabels()
        heard(labels, [{'siren': 0.9}] * 3)
        labels.reset()
        self.assertEqual(heard(labels, [{'siren': 0.9}], start=4), [(4, 'siren')])

    def test_speech_alone_never_shows(self):
        p = np.zeros(sounds.CLASSES, np.float32)
        p[0] = 0.95  # Speech
        p[1] = 0.6   # Male speech
        labels = sounds.SoundLabels()
        self.assertEqual([k for t in range(60) for k in labels.update(p, t)], [])


class FakeModel:
    """Says the sound is a doorbell whenever the window is loud; records each window it hears."""

    def __init__(self):
        self.windows, self.lock = [], threading.Lock()

    def probabilities(self, samples):
        with self.lock:
            self.windows.append(samples.copy())
        return probs(doorbell=0.9) if np.abs(samples).max() > 0.5 else probs()


class SoundTaggerTests(unittest.TestCase):
    def make(self, model=None, load=None):
        self.found, self.failed = [], []
        self.model = model or FakeModel()
        tagger = sounds.SoundTagger(lambda keys: self.found.append(keys), load=load or (lambda: self.model),
                                    on_failed=self.failed.append)
        self.addCleanup(lambda: (tagger.stop(), tagger.join(3)))
        return tagger

    def wait(self, predicate, timeout=3):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if predicate():
                return
            time.sleep(0.01)
        self.fail('timed out')

    def test_it_hears_the_last_three_seconds_once_a_second(self):
        tagger = self.make()
        ramp = (np.arange(5 * sounds.RATE) % 30000).astype(np.int16)
        for k in range(0, len(ramp), 640):  # 40 ms blocks, as the capture sends them
            tagger.feed(ramp[k:k + 640].tobytes())
        tagger.start()
        self.wait(lambda: len(self.model.windows) >= 1)
        time.sleep(0.1)
        self.assertEqual(len(self.model.windows), 1)  # 5 s waiting: heard once, the newest of it
        expected = ramp[-int(sounds.WINDOW_S * sounds.RATE):].astype(np.float32) / 32768
        np.testing.assert_allclose(self.model.windows[0], expected)  # in order, oldest first
        tagger.feed(ramp[:sounds.RATE // 2])
        time.sleep(0.1)
        self.assertEqual(len(self.model.windows), 1)  # half a second more: not yet
        tagger.feed(ramp[:sounds.RATE // 2])
        self.wait(lambda: len(self.model.windows) == 2)

    def test_the_ring_keeps_the_newest_sound_in_order(self):
        tagger = sounds.SoundTagger(lambda keys: None, load=FakeModel)
        x = np.arange(10 * sounds.RATE, dtype=np.int64) % 32000
        for k in range(0, len(x), 700):
            tagger.feed(x[k:k + 700].astype(np.int16))
        np.testing.assert_array_equal(tagger.window(), x[-tagger.size:].astype(np.int16))
        tagger.feed(np.ones(4 * sounds.RATE, np.int16))  # more than the ring holds at once
        np.testing.assert_array_equal(tagger.window(), np.ones(tagger.size, np.int16))

    def test_a_loud_doorbell_that_goes_on_is_reported_once(self):
        tagger = self.make()
        tagger.start()
        loud = np.full(sounds.RATE, 30000, np.int16)
        for n in range(1, 5):
            tagger.feed(loud)
            self.wait(lambda n=n: len(self.model.windows) >= n)
        time.sleep(0.05)
        self.assertEqual(self.found, [['doorbell']])

    def test_quiet_sound_is_not_given_to_the_model(self):
        tagger = self.make()
        tagger.start()
        for _ in range(3):
            tagger.feed(np.zeros(sounds.RATE, np.int16))
            tagger.feed(np.full(sounds.RATE, 5, np.int16))  # far under QUIET
        time.sleep(0.2)
        self.assertEqual(self.model.windows, [])

    def test_sound_heard_before_a_reset_is_not_reported(self):
        gate = threading.Event()

        class Slow(FakeModel):
            def probabilities(self, samples):
                gate.wait(3)
                return super().probabilities(samples)

        tagger = self.make(Slow())
        tagger.start()
        tagger.feed(np.full(sounds.RATE, 30000, np.int16))
        self.wait(lambda: tagger.fresh == 0)  # the model is hearing it now
        tagger.reset()
        gate.set()
        time.sleep(0.1)
        self.assertEqual(self.found, [])

    def test_a_model_that_cannot_load_says_why_and_ends(self):
        def broken():
            raise FileNotFoundError('the sound model is missing')
        tagger = self.make(load=broken)
        tagger.start()
        tagger.join(3)
        self.assertFalse(tagger.is_alive())
        self.assertEqual(len(self.failed), 1)
        self.assertIn('the sound model is missing', self.failed[0])

    def test_the_thread_runs_at_a_lower_priority(self):
        seen = []
        before = os.getpriority(os.PRIO_PROCESS, threading.get_native_id())
        tagger = self.make(load=lambda: seen.append(os.getpriority(os.PRIO_PROCESS, threading.get_native_id()))
                           or FakeModel())
        tagger.start()
        self.wait(lambda: seen)
        self.assertGreaterEqual(seen[0], max(before, sounds.NICE))
        self.assertEqual(os.getpriority(os.PRIO_PROCESS, threading.get_native_id()), before)  # only its own thread


class MissingModelTests(unittest.TestCase):
    def setUp(self):
        self.patches = [patch.object(sounds, 'built_in_dirs', lambda: (Path('/nonexistent'),)),
                        patch.dict(os.environ, {'NOWCAPTION_MODELS': ''})]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def test_no_model_folder_means_no_sound_labels(self):
        self.assertIsNone(sounds.sound_model_dir())
        with self.assertRaises(FileNotFoundError):
            sounds.SoundModel()

    def test_the_worker_turns_nothing_on_without_the_model(self):
        made = []
        worker = engine.RecognitionWorker(Events(), load=lambda: (FakeRecognizer(), None),
                                          tagger=lambda *a, **k: made.append(1))
        self.assertFalse(worker.set_sounds(True))
        self.assertEqual(made, [])
        worker.feed(0, SPEECH)  # and audio still flows as before

    def test_a_model_folder_in_nowcaption_models_is_found(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / sounds.SOUND_DIR
            folder.mkdir()
            for name in sounds.SOUND_FILES:
                (folder / name).write_text('x')
            with patch.dict(os.environ, {'NOWCAPTION_MODELS': tmp}):
                self.assertEqual(sounds.sound_model_dir(), folder)
            (folder / sounds.SOUND_FILES[0]).write_text('')  # a cut-off download
            with patch.dict(os.environ, {'NOWCAPTION_MODELS': tmp}):
                self.assertIsNone(sounds.sound_model_dir())


class CaptionerSoundTests(unittest.TestCase):
    """A label is a line of its own, after the words heard so far, never inside a word, and the
    words around it are punctuated as if it were not there."""

    def make(self, script, cased=False):
        self.updates = []
        return engine.Captioner(FakeRecognizer(script), None if cased else FakePunct(),
                                on_update=self.updates.append, cased=cased)

    def test_between_lines_it_shows_at_once(self):
        cap = self.make(['so ', 'funny '])
        talk(cap, 2)
        cap.add_sound('[Laughter]')
        self.assertEqual(self.updates[-1], 'So funny. [Laughter]')
        self.assertEqual(lines(cap), ['So funny.', '[Laughter]'])

    def test_while_words_come_it_waits_for_the_next_word(self):
        cap = self.make(['and ', 'then', ' he', ' left '])
        cap.feed(SPEECH)
        cap.feed(SPEECH)  # "and then": "then" may still grow
        cap.add_sound('[Doorbell]')
        self.assertNotIn('[Doorbell]', self.updates[-1])
        cap.feed(SPEECH)  # " he": a new word, so "then" was whole
        self.assertEqual(self.updates[-1], 'And then [Doorbell] he.')
        talk(cap, 1)
        self.assertEqual(lines(cap), ['And then', '[Doorbell]', 'he left.'])

    def test_a_label_never_splits_a_growing_word(self):
        cap = self.make(['pre', 'ferred ', 'it '])
        cap.feed(SPEECH)
        cap.add_sound('[Music]')
        cap.feed(SPEECH)  # the word grows: "preferred"
        cap.feed(SPEECH)
        talk(cap, 0)
        self.assertEqual(lines(cap), ['Preferred', '[Music]', 'it.'])

    def test_with_no_new_piece_for_a_while_the_word_is_whole(self):
        cap = self.make(['and ', 'then'])
        cap.feed(SPEECH)
        cap.feed(SPEECH)
        for _ in range(4):  # 0.4 s with the same text: past WORD_END_S, before a pause ends the line
            cap.feed(SPEECH)
        cap.add_sound('[Knocking]')
        self.assertEqual(self.updates[-1], 'And then. [Knocking]')

    def test_punctuation_never_sees_the_label(self):
        seen = []

        class Recording(FakePunct):
            def add_punctuation_with_case(self, text):
                seen.append(text)
                return super().add_punctuation_with_case(text)

        cap = engine.Captioner(FakeRecognizer(['one ', 'two ', 'three ']), Recording(), on_update=lambda text: None)
        talk(cap, 1)
        cap.add_sound('[Applause]')
        talk(cap, 2)
        self.assertTrue(seen)
        self.assertFalse(any('applause' in text.lower() or '[' in text for text in seen))
        self.assertEqual(cap.caption_text(), 'One [Applause] two three.')

    def test_the_transcript_and_subtitles_have_it_as_a_line_and_cue_of_its_own(self):
        cap = self.make(['hello ', 'there '])
        talk(cap, 2)
        cap.add_sound('[Applause]')
        timed = cap.timed_lines()
        self.assertEqual([text for _, text in timed], ['Hello there.', '[Applause]'])
        self.assertLessEqual(timed[0][0], timed[1][0])
        cues = engine.subtitles.cues(timed)
        self.assertEqual([c.rows for c in cues], [['Hello there.'], ['[Applause]']])
        srt = engine.subtitle_file('srt', timed, timed[0][0])
        self.assertIn('\r\n[Applause]\r\n', srt)

    def test_settled_lines_keep_the_label_in_the_history(self):
        cap = self.make([f'w{i} ' for i in range(20)])
        talk(cap, 1)
        cap.add_sound('[Music]')
        for _ in range(6):
            talk(cap, 1)
        self.assertIn('[Music]', cap.store.lines()[1])  # frozen into the session's lines, as shown
        self.assertEqual(lines(cap).count('[Music]'), 1)

    def test_speech_after_a_label_is_punctuated_as_going_on_from_the_speech_before(self):
        cap = self.make(['so ', 'then ', 'we ', 'went ', 'home '])
        talk(cap, 1)
        cap.add_sound('[Doorbell]')
        for _ in range(4):
            talk(cap, 1)
        self.assertGreater(cap.settled, 2)  # the label has settled, and lines after it
        # not "Then": the line after the label is punctuated after "so", not as a new start
        self.assertEqual(lines(cap), ['So', '[Doorbell]', 'then', 'we', 'went', 'home.'])
        self.assertLessEqual(len(cap.recent), cap.LIVE_LINES + 3)  # memory stays bounded

    def test_a_late_full_stop_passes_over_the_label(self):
        cap = self.make(['Das ', 'ist ', 'gut', '. Und ', 'dann?'], cased=True)
        talk(cap, 3)
        cap.add_sound('[Lachen]')
        talk(cap, 2)
        self.assertEqual(lines(cap), ['Das ist gut.', '[Lachen]', 'Und dann?'])

    def test_chinese_labels_read_without_spaces(self):
        cap = engine.Captioner(FakeRecognizer(['你好', '吗']), cased=True)
        talk(cap, 2)
        cap.add_sound('［笑声］')
        self.assertEqual(lines(cap), ['你好吗', '［笑声］'])

    def test_clear_drops_a_waiting_label_and_quitting_keeps_it(self):
        cap = self.make(['a ', 'b', ' c'])
        cap.feed(SPEECH)
        cap.feed(SPEECH)
        cap.add_sound('[Siren]')
        cap.clear()
        talk(cap, 1)
        self.assertNotIn('[Siren]', cap.transcript())
        cap2 = self.make(['a ', 'b'])
        cap2.feed(SPEECH)
        cap2.feed(SPEECH)
        cap2.add_sound('[Siren]')
        cap2.finish()
        self.assertEqual([line.split('] ', 1)[1] for line in cap2.store.lines()], ['A b.', '[Siren]'])

    def test_a_digital_silence_flush_does_not_strand_a_waiting_label(self):
        cap = self.make(['a ', 'b'])
        cap.feed(SPEECH)
        cap.feed(SPEECH)
        cap.add_sound('[Thunder]')
        for _ in range(30):  # exact zeros: flushed, then idle
            cap.feed(SILENCE)
        self.assertTrue(self.updates[-1].endswith('[Thunder]'), self.updates[-1])


class WorkerSoundTests(unittest.TestCase):
    """The worker feeds its SoundTagger, starts it again from nothing at a new source or a clear,
    and puts the sounds it hears into the captions in the caption language."""

    class Tagger:
        def __init__(self, on_sounds, on_failed=None):
            self.on_sounds, self.on_failed = on_sounds, on_failed
            self.fed, self.resets, self.started, self.stopped = 0, 0, False, False

        def feed(self, pcm):
            self.fed += 1

        def reset(self):
            self.resets += 1

        def start(self):
            self.started = True

        def stop(self):
            self.stopped = True

    def setUp(self):
        patcher = patch.object(engine.worker, 'sound_model_dir', lambda: Path('/model'))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.events = Events()
        self.made = []

    def make(self, pack=None, script=('hello ', 'there ')):
        def tagger(on_sounds, on_failed=None):
            self.made.append(self.Tagger(on_sounds, on_failed))
            return self.made[-1]
        worker = engine.RecognitionWorker(self.events, load=lambda: (FakeRecognizer(list(script)), None),
                                          pack=pack, tagger=tagger)
        self.addCleanup(lambda: (worker.stop(), worker.is_alive() and worker.join(3)))
        return worker

    def test_sounds_heard_join_the_captions(self):
        worker = self.make()
        self.assertTrue(worker.set_sounds(True))
        worker.start()
        self.events.wait('ready')
        tagger = self.made[0]
        self.assertTrue(tagger.started)
        tagger.on_sounds(['laughter'])
        self.events.wait('caption', lambda v: v[1].endswith('[Laughter]'))

    def test_audio_reaches_the_tagger_and_a_new_source_resets_it(self):
        worker = self.make()
        worker.set_sounds(True)
        worker.start()
        self.events.wait('ready')
        worker.feed(0, SPEECH)
        worker.feed(5, SPEECH)  # an old source's audio: not heard
        self.assertEqual(self.made[0].fed, 1)
        worker.set_source(1)
        worker.clear(1)
        self.assertEqual(self.made[0].resets, 2)

    def test_labels_are_in_the_caption_language(self):
        pack = type('Pack', (), {'language': 'de', 'cased': True, 'name': 'German', 'folder': Path('/x')})()
        worker = self.make(pack=pack)
        worker.set_sounds(True)
        worker.start()
        self.events.wait('ready')
        self.made[0].on_sounds(['applause'])
        self.events.wait('caption', lambda v: v[1].endswith('[Applaus]'))

    def test_turning_them_off_stops_the_tagger_and_drops_sounds_on_their_way(self):
        worker = self.make()
        worker.set_sounds(True)
        worker.start()
        self.events.wait('ready')
        tagger = self.made[0]
        self.assertFalse(worker.set_sounds(False))
        self.assertTrue(tagger.stopped)
        tagger.on_sounds(['music'])  # heard just before it stopped
        worker.feed(0, SPEECH)
        caption = self.events.wait('caption')
        self.assertNotIn('[Music]', caption[1])
        worker.feed(0, SPEECH)
        self.assertEqual(tagger.fed, 0)

    def test_a_model_that_cannot_load_is_a_warning_and_labels_go_off(self):
        worker = self.make()
        worker.set_sounds(True)
        self.made[0].on_failed('Sound labels are off: broken')
        self.assertEqual(self.events.wait('warning'), 'Sound labels are off: broken')
        self.assertIsNone(worker.tagger)

    def test_stopping_the_worker_stops_the_tagger(self):
        worker = self.make()
        worker.set_sounds(True)
        worker.stop()
        self.assertTrue(self.made[0].stopped)


@unittest.skipIf(sounds.sound_model_dir() is None or importlib.util.find_spec('sherpa_onnx') is None,
                 'needs sherpa-onnx and the sound model in ./models (tools/export-sound-model.py)')
class RealModelTests(unittest.TestCase):
    def test_the_real_model_hears_no_sound_in_speech(self):
        import wave
        model = sounds.SoundModel()
        labels = sounds.SoundLabels()
        shown = []
        for name in ('1272-128104-0002.wav', '1272-128104-0004.wav'):
            with wave.open(str(ROOT / 'tests' / 'fixtures' / name)) as w:
                x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
            speech = []
            for end in range(sounds.RATE, len(x) + 1, sounds.RATE):
                p = model.probabilities(x[max(0, end - 3 * sounds.RATE):end])
                self.assertEqual(p.shape, (sounds.CLASSES,))
                speech.append(p[0])  # Speech
                shown += labels.update(p, end / sounds.RATE)
            self.assertGreater(np.mean(speech), 0.5)
        self.assertEqual(shown, [])


if __name__ == '__main__':
    unittest.main()
