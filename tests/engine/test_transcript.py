#!/usr/bin/env python3
"""The transcript store (1.1.4): the session's lines live in an unnamed temporary file in the
cache folder, or in memory when that cannot be written. No models or GTK.

TimesTests come from the subtitles feature (2026-12-12): each line's start time to the millisecond.
"""
import errno
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine

TS = 1_700_000_000.0


class TranscriptStoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / 'nowcaption'

    def test_lines_go_to_a_private_file_without_a_name(self):
        store = engine.TranscriptStore(self.folder)
        store.append(TS, 'Hello there.')
        store.append(TS + 61, 'Café, naïve — 字幕.')
        self.assertEqual(store.lines(), [engine.stamp(TS) + 'Hello there.',
                                         engine.stamp(TS + 61) + 'Café, naïve — 字幕.'])
        self.assertEqual(store.count, 2)
        self.assertIsNone(store.memory)
        info = os.fstat(store.file.fileno())
        self.assertEqual(info.st_nlink, 0)  # no name: nothing else can open it, and it goes away with the app
        self.assertEqual(stat.S_IMODE(info.st_mode), 0o600)
        self.assertEqual(list(self.folder.iterdir()), [])
        self.assertEqual(stat.S_IMODE(self.folder.stat().st_mode), 0o700)

    def test_clear_frees_the_old_text_on_disk(self):
        store = engine.TranscriptStore(self.folder)
        store.append(TS, 'Private words.')
        store.clear()
        self.assertEqual(os.fstat(store.file.fileno()).st_size, 0)
        self.assertEqual((store.lines(), store.count), ([], 0))
        store.append(TS, 'New words.')
        self.assertEqual(store.lines(), [engine.stamp(TS) + 'New words.'])

    def test_cache_folder_follows_xdg_cache_home(self):
        with patch.dict(os.environ, XDG_CACHE_HOME=str(self.folder.parent)):
            self.assertEqual(engine.cache_dir(), self.folder)
            store = engine.TranscriptStore()
        self.assertIsNotNone(store.file)

    def test_an_unusable_cache_folder_keeps_the_transcript_in_memory(self):
        self.folder.parent.mkdir(exist_ok=True)
        self.folder.write_text('a file where the folder should be')
        store = engine.TranscriptStore(self.folder)
        self.assertIsNone(store.file)
        store.append(TS, 'Still kept.')
        self.assertEqual(store.lines(), [engine.stamp(TS) + 'Still kept.'])
        store.clear()
        self.assertEqual(store.lines(), [])

    def test_a_failed_write_moves_every_line_to_memory(self):
        store = engine.TranscriptStore(self.folder)
        store.append(TS, 'one')
        real_pwrite, calls = os.pwrite, []

        def full_disk(fd, data, offset):
            calls.append(offset)
            if len(calls) == 2:
                real_pwrite(fd, data[:3], offset)  # a partial line must not appear
                raise OSError(errno.ENOSPC, 'No space left on device')
            return real_pwrite(fd, data, offset)

        with patch.object(engine.transcript.os, 'pwrite', full_disk):
            store.append(TS, 'two')
            store.append(TS, 'three')
        self.assertIsNone(store.file)
        self.assertEqual(store.lines(), [engine.stamp(TS) + w for w in ('one', 'two', 'three')])
        self.assertEqual(store.count, 3)


class TimesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / 'nowcaption'

    def test_each_line_keeps_its_start_time_to_the_millisecond(self):
        store = engine.TranscriptStore(self.folder)
        store.append(TS + 0.123, 'Hello there.')
        store.append(TS + 61.987, 'Café, naïve — 字幕.')
        self.assertEqual(store.timed_lines(), [(TS + 0.123, 'Hello there.'), (TS + 61.987, 'Café, naïve — 字幕.')])
        self.assertEqual(store.lines(), [engine.stamp(TS) + 'Hello there.',
                                         engine.stamp(TS + 61) + 'Café, naïve — 字幕.'],
                         'the transcript itself is as before')

    def test_clear_forgets_the_times_too(self):
        store = engine.TranscriptStore(self.folder)
        store.append(TS + 0.5, 'Private words.')
        store.clear()
        self.assertEqual(store.timed_lines(), [])
        store.append(TS + 9.25, 'New words.')
        self.assertEqual(store.timed_lines(), [(TS + 9.25, 'New words.')])

    def test_lines_kept_in_memory_keep_their_times(self):
        self.folder.parent.mkdir(exist_ok=True)
        self.folder.write_text('a file where the folder should be')
        store = engine.TranscriptStore(self.folder)
        store.append(TS + 0.25, 'Still kept.')
        self.assertEqual(store.timed_lines(), [(TS + 0.25, 'Still kept.')])

    def test_the_times_stay_with_their_lines_when_a_failed_write_moves_them_to_memory(self):
        store = engine.TranscriptStore(self.folder)
        store.append(TS + 0.1, 'one')
        with patch.object(engine.transcript.os, 'pwrite', side_effect=OSError(errno.ENOSPC, 'No space left on device')):
            store.append(TS + 0.2, 'two')
        store.append(TS + 0.3, 'three')
        self.assertIsNone(store.file)
        self.assertEqual(store.timed_lines(), [(TS + 0.1, 'one'), (TS + 0.2, 'two'), (TS + 0.3, 'three')])

    def test_a_line_break_in_a_line_becomes_a_space_so_each_time_stays_with_its_line(self):
        store = engine.TranscriptStore(self.folder)
        history = self.folder.parent / 'history' / 'session.txt'
        store.set_history(history)
        store.append(TS + 0.1, 'one\ntwo\u2028three')
        store.append(TS + 0.2, 'four')
        self.assertEqual(store.timed_lines(), [(TS + 0.1, 'one two three'), (TS + 0.2, 'four')])
        self.assertEqual(history.read_text().splitlines(), [engine.stamp(TS) + 'one two three',
                                                            engine.stamp(TS) + 'four'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
