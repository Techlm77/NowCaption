#!/usr/bin/env python3
"""FileTranscriber: a whole file's words with the file's own times, as one stream or as Turbo's
pieces, and how it ends: done, failed or cancelled. Stand-in models; no GTK or GStreamer.

From the subtitles from a file feature (2026-12-20).
"""
import threading
import time
import unittest
from types import SimpleNamespace as NS

import numpy as np

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine
from nowcaption.engine.file_transcriber import START, pieces_of, quietest, sentence_case
from nowcaption.words import WordFixes
from support.fakes import FakePunct, FakeRecognizer

SECOND = engine.RATE * 2  # bytes


def loud(seconds):
    return np.full(int(seconds * engine.RATE), 1000, np.int16).tobytes()


def quiet(seconds):
    """Not digital silence, which the captions skip: a room between two sentences."""
    return np.resize(np.array([3, -3], np.int16), int(seconds * engine.RATE)).tobytes()


class Audio:
    """A file's sound, in blocks of this many bytes."""

    def __init__(self, pcm, block=7001, error=None):  # an odd block: samples arrive cut in half
        self.pcm, self.block, self.error = pcm, block, error
        self.duration, self.closed, self.read = len(pcm) / SECOND, 0, 0

    def __iter__(self):
        for i in range(0, len(self.pcm), self.block):
            self.read = i
            yield self.pcm[i:i + self.block]
            yield b''
        if self.error:
            raise self.error

    def close(self):
        self.closed += 1


class LoudRecognizer(FakeRecognizer):
    """Says which second of the sound it is hearing, from the level it was given ("w3 " for 3000), once
    a second of it: so a word says where in the file it came from, whichever piece it is in."""

    def create_stream(self):
        stream = super().create_stream()
        stream.said, accept = None, stream.accept_waveform

        def hear(rate, samples):
            accept(rate, samples)
            level = round(float(np.abs(samples[-1])) * 32768 / 100)
            if level > 1 and level != stream.said:
                stream.said = level
                stream.text += f'w{level} '
        stream.accept_waveform = hear
        return stream


class Base(unittest.TestCase):
    def run_file(self, audio, recognizer=None, punctuation=None, **kwargs):
        events = []
        self.transcriber = engine.FileTranscriber(
            audio, lambda kind, value: events.append((kind, value)),
            load=lambda: (recognizer or FakeRecognizer(), punctuation), **kwargs)
        self.transcriber.start()
        self.transcriber.join(20)
        self.assertFalse(self.transcriber.is_alive())
        self.assertEqual(audio.closed, 1, 'the file is let go')
        self.assertIsNone(self.transcriber.models, 'and so is the model')
        return events


class WholeFileTests(Base):
    def test_lines_are_timed_by_the_file_not_by_the_clock_on_the_wall(self):
        audio = Audio(quiet(2) + loud(0.04) + quiet(8) + loud(0.04) + quiet(2))
        [*progress, (kind, lines)] = self.run_file(audio, FirstWords(['hello ', 'there ']))
        self.assertEqual(kind, 'done')
        self.assertEqual([text for _, text in lines], ['Hello', 'there'])
        self.assertAlmostEqual(lines[0][0] - START, 2.04, delta=0.05)
        self.assertAlmostEqual(lines[1][0] - START, 10.08, delta=0.05)
        self.assertTrue(all(kind == 'progress' for kind, _ in progress))

    def test_its_subtitles_start_with_the_file(self):
        srt = engine.file_subtitles('srt', [(START + 62.5, 'Hello there.')])
        self.assertIn('00:01:02,000 --> 00:01:03,800\r\nHello there.', srt)
        vtt = engine.file_subtitles('vtt', [(START + 62.5, 'Hello there.')])
        self.assertTrue(vtt.startswith('WEBVTT\n\nNOTE Made by NowCaption\n\n1\n00:01:02.000'), vtt)
        self.assertEqual(engine.file_subtitles('srt', []), '')

    def test_the_word_list_and_the_profanity_filter_apply(self):
        audio = Audio(loud(0.12) + quiet(2))
        *_, (_, lines) = self.run_file(audio, FakeRecognizer(['in ', 'video ', 'shit ']), profanity='hide',
                                       fixes=WordFixes([('in video', 'NVIDIA')]))
        self.assertEqual([text for _, text in lines], ['NVIDIA ****'])

    def test_the_last_words_count_even_if_the_file_ends_as_they_are_spoken(self):
        *_, (kind, lines) = self.run_file(Audio(loud(0.08)), FakeRecognizer(['good', 'bye']))
        self.assertEqual((kind, [text for _, text in lines]), ('done', ['Goodbye']))

    def test_a_file_without_speech_is_done_with_no_lines(self):
        self.assertEqual(self.run_file(Audio(quiet(3)))[-1], ('done', []))
        self.assertEqual(self.run_file(Audio(b''))[-1], ('done', []))

    def test_what_is_wrong_with_the_file_or_the_model_is_said(self):
        events = self.run_file(Audio(loud(1), error=ValueError('This file has no sound.')))
        self.assertEqual(events[-1], ('failed', 'This file has no sound.'))
        recognizer = FakeRecognizer()
        recognizer.fail = True
        self.assertEqual(self.run_file(Audio(loud(1)), recognizer)[-1], ('failed', 'injected recognizer failure'))
        events, audio = [], Audio(loud(1))

        def load():
            raise FileNotFoundError('no model')
        transcriber = engine.FileTranscriber(audio, lambda *event: events.append(event), load=load)
        transcriber.run()
        self.assertEqual(events, [('failed', 'Could not load the speech model: no model.')])
        self.assertEqual(audio.closed, 1)

    def test_cancel_ends_it_soon_and_says_nothing_more(self):
        for pieces in (1, 3):
            with self.subTest(pieces=pieces):
                recognizer, events = FakeRecognizer(['word '] * 9999), []
                recognizer.slow = 0.002
                audio = Audio(loud(600), block=SECOND * 20)
                transcriber = engine.FileTranscriber(audio, lambda *event, to=events: to.append(event), pieces=pieces,
                                                     load=lambda r=recognizer: (r, None))
                transcriber.start()
                time.sleep(0.2)
                transcriber.cancel()
                before = time.monotonic()
                transcriber.join(5)
                self.assertFalse(transcriber.is_alive())
                self.assertLess(time.monotonic() - before, 1)
                self.assertNotIn('done', [kind for kind, _ in events])
                self.assertNotIn('failed', [kind for kind, _ in events])
                self.assertEqual(audio.closed, 1)

    def test_the_last_progress_is_the_whole_file_however_short(self):
        for pieces in (1, 3):
            events = self.run_file(Audio(quiet(2.4)), pieces=pieces)
            self.assertEqual([kind for kind, _ in events][-2:], ['progress', 'done'])
            self.assertAlmostEqual(events[-2][1][0], 2.4, delta=0.05)

    def test_the_word_list_spells_the_start_of_a_sentence_too(self):
        audio = Audio(loud(0.08) + quiet(2))
        *_, (_, lines) = self.run_file(audio, FakeRecognizer(['systemd ', 'starts ']), FakePunct(),
                                       fixes=WordFixes([('systemd', 'systemd')]))
        self.assertEqual([text for _, text in lines], ['systemd starts.'])

    def test_progress_says_how_far_it_is_and_the_newest_line(self):
        recognizer = FirstWords(['hello ', 'there '])
        recognizer.slow = 0.003
        events = self.run_file(Audio((loud(0.04) + quiet(4)) * 2 + quiet(4)), recognizer)
        progress = [value for kind, value in events if kind == 'progress']
        self.assertGreaterEqual(len(progress), 2)
        self.assertEqual([p[0] for p in progress], sorted(p[0] for p in progress))
        self.assertEqual({p[1] for p in progress}, {12.08})
        self.assertEqual(progress[-1][2], 'there')


class FirstWords(FakeRecognizer):
    """The next word for each loud block; nothing for a quiet one."""

    def create_stream(self):
        stream = super().create_stream()
        accept = stream.accept_waveform

        def hear(rate, samples):
            accept(rate, samples if np.abs(samples).max(initial=0) > 0.01 else np.zeros(len(samples), np.float32))
        stream.accept_waveform = hear
        return stream


class TurboTests(Base):
    """Several pieces at once give the same words at the same times as the whole, in order."""

    def sound(self, seconds):
        """Each second as loud as its number, with a breath before it."""
        return b''.join(quiet(0.4) + np.full(int(0.6 * engine.RATE), 100 * (s + 2), np.int16).tobytes()
                        for s in range(seconds))

    def test_turbo_gives_the_words_and_times_of_the_whole_file(self):
        pcm = self.sound(160)
        (_, whole), (_, turbo) = (self.run_file(Audio(pcm, block=SECOND * 3), LoudRecognizer(), pieces=pieces)[-1]
                                  for pieces in (1, 4))
        words = [' '.join(text for _, text in lines).lower().split() for lines in (whole, turbo)]
        self.assertEqual(words[0], [f'w{s + 2}' for s in range(160)])
        self.assertEqual(words[1], words[0], 'no word is lost, cut or said twice where pieces meet')
        times = [when - START for when, _ in turbo]
        self.assertEqual(times, sorted(times))
        for when, text in turbo:  # each line starts when its first word does
            self.assertAlmostEqual(when - START, int(text.split()[0][1:]) - 2 + 0.44, delta=0.05, msg=text)

    def test_the_pieces_run_at_once_but_never_more_than_asked(self):
        recognizer = LoudRecognizer()
        recognizer.slow = 0.0005
        self.run_file(Audio(self.sound(200), block=SECOND * 3), recognizer, pieces=3)
        self.assertEqual(len(recognizer.threads), 3)
        self.assertGreater(recognizer.max_active, 1)
        self.assertLessEqual(recognizer.max_active, 3)

    def test_the_punctuation_model_is_used_by_one_piece_at_a_time(self):
        busy, most, lock = [0], [0], threading.Lock()

        class Punct(FakePunct):
            def add_punctuation_with_case(self, text):
                with lock:
                    busy[0] += 1
                    most[0] = max(most[0], busy[0])
                time.sleep(0.001)
                with lock:
                    busy[0] -= 1
                return super().add_punctuation_with_case(text)
        self.run_file(Audio(self.sound(120), block=SECOND * 3), LoudRecognizer(), Punct(), pieces=3)
        self.assertEqual(most[0], 1)

    def test_a_failing_piece_fails_the_file(self):
        recognizer = LoudRecognizer()
        recognizer.fail = True
        self.assertEqual(self.run_file(Audio(self.sound(100)), recognizer, pieces=3)[-1],
                         ('failed', 'injected recognizer failure'))

    def test_pieces_are_cut_at_the_quietest_moment_and_lose_nothing(self):
        pcm = loud(37) + quiet(0.5) + loud(50) + quiet(0.5) + loud(12)
        pieces = list(pieces_of(pcm[i:i + 50000] for i in range(0, len(pcm), 50000)))
        self.assertEqual(b''.join(piece for _, piece in pieces), pcm)
        self.assertAlmostEqual(pieces[1][0], 37.25, delta=0.15)
        at = 0
        for start, piece in pieces:
            self.assertEqual(start * SECOND, at)
            self.assertEqual(len(piece) % 2, 0)
            at += len(piece)
        self.assertEqual(list(pieces_of([])), [])
        self.assertAlmostEqual(quietest(loud(5) + quiet(0.4) + loud(5)) / SECOND, 5.2, delta=0.1)

    def test_turbo_leaves_half_the_processor_free(self):
        self.assertEqual([engine.turbo_pieces(cores) for cores in (1, 2, 4, 8, 12, 16, 64)], [1, 1, 2, 4, 6, 6, 6])


class SentenceCaseTests(unittest.TestCase):
    def test_each_sentence_starts_with_a_capital_across_lines(self):
        lines = [(1, 'on my own computer.'), (2, 'no Internet,'), (3, 'no graphics card. and it is free?'), (4, 'yes')]
        self.assertEqual([text for _, text in sentence_case(lines)],
                         ['On my own computer.', 'No Internet,', 'no graphics card. And it is free?', 'Yes'])
        self.assertEqual([when for when, _ in sentence_case(lines)], [1, 2, 3, 4])

    def test_names_and_shortened_words_stay_as_they_are(self):
        for text in ('The U.S. and Canada', 'Met Dr. who', 'Yes. iPhone it is', 'Version 2.5 is out', '“Well…” He'):
            self.assertEqual(sentence_case([(0, text)]), [(0, text)])

    def test_a_language_pack_writes_its_own_capitals(self):
        for cased, shown in ((True, 'hola. qué tal'), (False, 'Hola. Qué tal')):
            events, pack = [], NS(language='es', cased=cased)
            sound = np.full(1600, 1000, np.int16).tobytes()
            engine.FileTranscriber(Audio(sound), lambda *event, to=events: to.append(event), pack=pack,
                                   load=lambda: (FakeRecognizer(['hola. ', 'qué ', 'tal']), None)).run()
            self.assertEqual([text for _, text in events[-1][1]], [shown])


if __name__ == '__main__':
    unittest.main(verbosity=2)
