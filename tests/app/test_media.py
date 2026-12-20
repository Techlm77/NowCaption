#!/usr/bin/env python3
"""MediaAudio: the sound of real little files through GStreamer, as the speech model takes it, and
what is said of a file that has none or is not one. Nothing is played, and nothing goes online.

From the subtitles from a file feature (2026-12-20).
"""
import os
import shutil
import socket
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process

try:
    import gi
    gi.require_version('Gst', '1.0')
    from gi.repository import Gst

    from nowcaption.control.media import MediaAudio, MediaError
    Gst.init(None)
    lacking = [name for name in ('uridecodebin', 'audiorate', 'wavparse') if Gst.ElementFactory.find(name) is None]
    if lacking:
        raise ImportError(f'GStreamer has no {", ".join(lacking)}')
except (ImportError, ValueError) as e:
    if os.environ.get('NOWCAPTION_REQUIRE_GUI_TESTS') == '1':
        raise
    Gst, SKIP = None, f'GStreamer is not available: {e}'
else:
    SKIP = ''

import numpy as np


@unittest.skipIf(Gst is None, SKIP)
class MediaTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)

    def tone(self, name='sound.wav', rate=44100, channels=2, seconds=2.0):
        """A 440 Hz tone, with its first half second silent."""
        t = np.arange(int(rate * seconds)) / rate
        sound = (np.sin(2 * np.pi * 440 * t) * 12000 * (t >= 0.5)).astype(np.int16)
        path = self.folder / name
        with wave.open(str(path), 'wb') as f:
            f.setnchannels(channels)
            f.setsampwidth(2)
            f.setframerate(rate)
            f.writeframes(np.repeat(sound, channels).tobytes())
        return path

    def read(self, path):
        audio = MediaAudio(path)
        self.addCleanup(audio.close)
        pcm, lengths = b'', set()
        for block in audio:
            pcm += block
            lengths.add(audio.duration)
        return np.frombuffer(pcm, np.int16), lengths

    def test_any_sound_comes_as_16_khz_mono_at_its_own_times(self):
        for rate, channels in ((44100, 2), (48000, 1), (16000, 1), (8000, 2)):
            with self.subTest(rate=rate, channels=channels):
                sound, lengths = self.read(self.tone(rate=rate, channels=channels))
                self.assertAlmostEqual(len(sound) / 16000, 2, delta=0.02)
                self.assertIn(2.0, lengths)
                first = int(np.argmax(np.abs(sound) > 3000)) / 16000
                self.assertAlmostEqual(first, 0.5, delta=0.01)

    def test_a_name_with_spaces_and_signs_is_found(self):
        sound, _ = self.read(self.tone('my film #1 100% é ü.wav', seconds=0.6))
        self.assertGreater(len(sound), 9000)

    def test_what_is_not_media_is_said_plainly(self):
        cases = {'notes.txt': (b'Just some words.\n' * 40, 'not a video or sound file NowCaption can read'),
                 'empty.mp4': (b'', 'not a video or sound file NowCaption can read')}
        for name, (data, message) in cases.items():
            with self.subTest(name=name):
                path = self.folder / name
                path.write_bytes(data)
                with self.assertRaises(MediaError) as raised:
                    self.read(path)
                self.assertIn(message, str(raised.exception))

    def test_a_file_that_is_gone_is_said_to_be(self):
        with self.assertRaisesRegex(MediaError, 'not there any more'):
            self.read(self.folder / 'gone.mp4')

    @unittest.skipUnless(Gst and any(map(Gst.ElementFactory.find, ('hlsdemux', 'hlsdemux2'))),
                         'this GStreamer has nothing that would fetch a playlist')
    def test_opening_a_playlist_makes_no_connection(self):
        with socket.create_server(('127.0.0.1', 0)) as server:
            server.settimeout(0.5)
            path = self.folder / 'stream.m3u8'
            path.write_text('#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:10\n#EXTINF:9.0,\n'
                            f'http://127.0.0.1:{server.getsockname()[1]}/a.ts\n#EXT-X-ENDLIST\n')
            with self.assertRaisesRegex(MediaError, 'playlist for an online stream'):
                self.read(path)
            with self.assertRaises(TimeoutError):
                server.accept()

    @unittest.skipUnless(Gst and Gst.ElementFactory.find('qtmux') and Gst.ElementFactory.find('videotestsrc'),
                         'this GStreamer cannot write a test film')
    def test_sound_that_starts_after_the_picture_keeps_its_place(self):
        """An MP4 or MOV says so beside the track (an edit list), not in it: its subtitles came early."""
        path = self.folder / 'late.mov'
        film = Gst.parse_launch(
            'videotestsrc num-buffers=50 ! video/x-raw,format=UYVY,width=16,height=16,framerate=10/1 ! queue ! mux. '
            'audiotestsrc num-buffers=20 samplesperbuffer=1600 timestamp-offset=2000000000 volume=0.5 '
            '! audio/x-raw,format=S16LE,rate=16000,channels=1 ! queue ! mux. '
            f'qtmux name=mux ! filesink location="{path}"')
        film.set_state(Gst.State.PLAYING)
        message = film.get_bus().timed_pop_filtered(10 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
        film.set_state(Gst.State.NULL)
        self.assertEqual(message.type, Gst.MessageType.EOS)
        sound, _ = self.read(path)
        self.assertAlmostEqual(int(np.argmax(np.abs(sound) > 3000)) / 16000, 2, delta=0.05)
        self.assertAlmostEqual(len(sound) / 16000, 4, delta=0.05)

    def test_without_the_plugins_for_files_it_says_so(self):
        with patch('nowcaption.control.media.PIPELINE', 'nosuchelement name=file ! fakesink name=sink'), \
                self.assertRaisesRegex(MediaError, 'no GStreamer plugins for reading files'):
            self.read(self.tone())

    def test_nothing_that_goes_online_is_ever_used(self):
        class Factory:
            def __init__(self, kind):
                self.kind = kind

            def get_metadata(self, key):
                return self.kind
        audio = MediaAudio(self.folder / 'x')
        self.assertEqual(audio.on_select(None, None, None, Factory('Codec/Demuxer')), 0)
        self.assertFalse(audio.online)
        for kind in ('Codec/Demuxer/Adaptive', 'Codec/Demuxer/Network/RTP'):
            self.assertEqual(audio.on_select(None, None, None, Factory(kind)), 2)
        self.assertEqual(audio.reason(), 'This is a playlist for an online stream, not a video or sound file.')

    def test_the_reason_names_the_decoder_that_is_missing_for_the_sound_alone(self):
        audio = MediaAudio(self.folder / 'x')
        audio.opened = True  # GStreamer could look inside the file
        aac = ('no suitable plugins found:\nMissing decoder: H.264 (High Profile) (video/x-h264, level=5)\n'
               'Missing decoder: MPEG-4 AAC (audio/mpeg, mpegversion=(int)4)\n')
        missing = "This computer has no decoder for this file's sound (MPEG-4 AAC)."
        with patch.dict(os.environ, APPIMAGE='/x.AppImage'):  # installing a package would not help there
            self.assertEqual(audio.reason(aac), missing)
        with patch('nowcaption.control.media.self_contained', lambda: False):
            self.assertEqual(audio.reason(aac), f"{missing} Your system's GStreamer libav package usually has it.")
        self.assertEqual(audio.reason(aac.splitlines()[1]), 'This file has no sound.')
        audio.missing = 'MPEG-4 AAC decoder'
        audio.opened = True
        self.assertIn(missing, audio.reason())
        unopened = MediaAudio(self.folder / 'x').reason('Missing decoder: Quicktime (video/quicktime, variant=iso)')
        self.assertEqual(unopened, 'This computer has no GStreamer plugin for this kind of file.')

    def test_closing_twice_or_before_reading_is_fine(self):
        audio = MediaAudio(self.tone())
        audio.close()
        self.assertIsNone(audio.duration)
        next(iter(audio))
        audio.close()
        audio.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
