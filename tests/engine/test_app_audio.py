#!/usr/bin/env python3
"""Captioning one app's sound, with a fake sound server: which app a stream belongs to and its
name, the apps listed, adding an app's streams together, and following the app (its streams as
they come and go, never another app's, and waiting quietly while it is silent).

From 1.2.9 (One app under Listen to).
"""
import ctypes
import threading
import unittest
from unittest.mock import patch

import numpy as np

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption.engine import app_audio, pulse
from nowcaption.engine.app_audio import Follower, Mixer, app_key, app_title, apps
from support.fakes import FakeConnection, playback


def pcm(*samples):
    return np.array(samples, np.int16).tobytes()


class AppTests(unittest.TestCase):
    def test_an_app_is_its_program_whatever_each_stream_is_called(self):
        self.assertEqual(app_key(playback(1, 'Discord', 'WEBRTC VoiceEngine')), 'Discord')
        self.assertEqual(app_key(playback(1, '', 'Spotify')), 'Spotify')  # no program name: the app's
        self.assertEqual(app_key(playback(1, '', '')), '')

    def test_the_name_people_see(self):
        self.assertEqual(app_title('Discord', ['WEBRTC VoiceEngine']), 'Discord')
        self.assertEqual(app_title('Discord', ['WEBRTC VoiceEngine', 'Discord']), 'Discord')
        self.assertEqual(app_title('firefox', ['Firefox']), 'Firefox')
        self.assertEqual(app_title('firefox-bin', ['Firefox']), 'Firefox')
        self.assertEqual(app_title('chrome', ['Google Chrome']), 'Google Chrome')
        self.assertEqual(app_title('nc-test-a', ['NC test A']), 'NC test A')
        self.assertEqual(app_title('mpv'), 'Mpv')
        self.assertEqual(app_title('vlc', ['***']), 'Vlc')  # a name with no letters says nothing

    def test_apps_are_listed_once_by_name_with_their_icons(self):
        listed = apps([playback(1, 'Discord', 'WEBRTC VoiceEngine'),
                       playback(2, 'Discord', 'Discord', corked=True),
                       playback(3, 'firefox', 'Firefox', corked=True, icon='firefox'),
                       playback(4, '', 'Spotify', icon='spotify-client'),
                       playback(5, '', '')])
        self.assertEqual([(a.key, a.title, a.playing) for a in listed],
                         [('Discord', 'Discord', True), ('firefox', 'Firefox', False), ('Spotify', 'Spotify', True)])
        self.assertEqual([a.icons for a in listed], [('discord',), ('firefox',), ('spotify-client', 'spotify')])


class MixerTests(unittest.TestCase):
    def test_one_stream_passes_straight_through_in_whole_samples(self):
        mixer = Mixer()
        mixer.add(1, pcm(1, 2, 3) + b'\x04', 0.0)
        self.assertEqual(mixer.take(0.0), pcm(1, 2, 3))
        mixer.add(1, b'\x00', 0.02)  # the half sample left over is finished by the next audio
        self.assertEqual(mixer.take(0.02), pcm(4))

    def test_two_streams_are_added_sample_by_sample(self):
        mixer = Mixer()
        mixer.add(1, pcm(100, 200, 30000), 0.0)
        mixer.add(2, pcm(5, -5, 30000), 0.0)
        self.assertEqual(mixer.take(0.0), pcm(105, 195, 32767))  # clipped, not wrapped round

    def test_the_sum_waits_for_a_stream_still_sending(self):
        mixer = Mixer()
        mixer.add(1, pcm(*[1] * 320), 0.0)
        mixer.add(2, pcm(*[2] * 160), 0.0)
        self.assertEqual(mixer.take(0.0), pcm(*[3] * 160))  # stream 1's second half waits for stream 2
        mixer.add(2, pcm(*[2] * 160), 0.02)
        self.assertEqual(mixer.take(0.02), pcm(*[3] * 160))

    def test_a_stream_that_stopped_sending_holds_the_others_up_for_at_most_lag(self):
        mixer = Mixer()
        mixer.add(1, pcm(1), 0.0)
        mixer.add(2, pcm(2), 0.0)
        self.assertEqual(mixer.take(0.0), pcm(3))
        mixer.add(1, pcm(*[1] * 160), 0.05)
        self.assertEqual(mixer.take(0.05), b'')  # stream 2 may still be on its way
        self.assertEqual(mixer.take(0.05 + Mixer.LAG), pcm(*[1] * 160))  # paused: no longer waited for

    def test_no_stream_gets_more_than_lag_ahead(self):
        mixer = Mixer()
        lag = int(Mixer.LAG * 16000)
        mixer.add(1, pcm(*[1] * (lag + 100)), 0.0)
        mixer.add(2, b'', 0.0)
        mixer.pending[2][1] = 0.0  # stream 2 counts as sending, but has sent nothing yet
        self.assertEqual(len(mixer.take(0.0)), 200)

    def test_a_stream_gone_is_sent_to_its_end_then_forgotten(self):
        mixer = Mixer()
        mixer.add(1, pcm(1, 1), 0.0)
        mixer.add(2, pcm(2), 0.0)
        mixer.drop(1)
        self.assertEqual(mixer.take(0.0), pcm(3))  # stream 2 is still sending: its next sample...
        mixer.add(2, pcm(2), 0.02)
        self.assertEqual(mixer.take(0.02), pcm(3))  # ...goes with stream 1's last one
        self.assertEqual(list(mixer.pending), [2])


class FollowerTests(unittest.TestCase):
    """Following Discord on a fake sound server where other apps play too."""

    def follower(self, *streams, key='Discord'):
        self.connection = FakeConnection(streams)
        self.heard, self.told = [], []
        self.follow = Follower(self.connection, key, self.heard.append,
                               lambda playing, title: self.told.append((playing, title)))
        self.connection.refresh()  # as run() does
        return self.follow

    def step(self, times=1):
        for _ in range(times):
            self.follow.step()

    def test_only_the_chosen_apps_streams_are_recorded(self):
        self.follower(playback(1), playback(2, 'firefox', 'Firefox'), playback(3, 'game.exe', 'Game'))
        self.step()
        self.assertEqual(self.connection.records, [1])  # Firefox and the game are never even opened
        self.connection.recording(1).sound.append(pcm(7, 8))
        self.step()
        self.assertEqual(b''.join(self.heard), pcm(7, 8))
        self.assertEqual(self.told, [(True, 'Discord')])

    def test_capitals_in_the_programs_name_do_not_matter(self):
        self.follower(playback(1, 'Discord'), key='discord')
        self.step()
        self.assertEqual(self.connection.records, [1])

    def test_nothing_is_said_before_the_server_has_listed_its_streams(self):
        self.follower(playback(1))
        self.connection.asking = False  # the answer is not in yet
        self.step()
        self.assertEqual((self.told, self.connection.records), ([], []))

    def test_a_missing_app_is_waited_for_quietly_and_nothing_else_is_heard(self):
        self.follower(playback(2, 'firefox', 'Firefox'), playback(3, 'spotify', 'Spotify'))
        self.step(5)
        self.assertEqual(self.told, [(False, 'Discord')])
        self.assertEqual((self.heard, self.connection.records), ([], []))

    def test_a_call_that_ends_and_starts_again_is_followed(self):
        self.follower(playback(1), playback(2, 'firefox', 'Firefox'))
        self.step()
        first = self.connection.recording(1)
        first.sound.append(pcm(5))
        self.connection.set_streams(playback(2, 'firefox', 'Firefox'))  # the call ends
        self.step()
        self.assertTrue(first.closed)
        self.assertEqual(self.told, [(True, 'Discord'), (False, 'Discord')])
        # its last sound, then digital silence so the words being spoken become a line
        self.assertEqual(self.heard, [pcm(5), app_audio.SILENCE])
        self.connection.set_streams(playback(2, 'firefox', 'Firefox'), playback(9))  # a new call
        self.step()
        self.assertEqual(self.connection.records, [1, 9])
        self.connection.recording(9).sound.append(pcm(6))
        self.step()
        self.assertEqual(self.heard[-1], pcm(6))
        self.assertEqual(self.told[-1], (True, 'Discord'))

    def test_all_the_apps_streams_are_heard_together(self):
        self.follower(playback(1), playback(2, 'Discord', 'Discord'), playback(3, 'firefox', 'Firefox'))
        self.step()
        self.connection.recording(1).sound.append(pcm(100, 100))
        self.connection.recording(2).sound.append(pcm(1, 2))
        self.step()
        self.assertEqual(b''.join(self.heard), pcm(101, 102))

    def test_an_app_gone_is_waited_for_by_the_name_its_streams_gave(self):
        self.follower(playback(3, 'chrome', 'Google Chrome'), key='chrome')
        self.step()
        self.connection.set_streams()
        self.step()
        self.assertEqual(self.told, [(True, 'Google Chrome'), (False, 'Google Chrome')])

    def test_a_paused_app_is_waited_for(self):
        self.follower(playback(3, 'firefox', 'Firefox', corked=True), key='firefox')
        self.step()
        self.assertEqual(self.told, [(False, 'Firefox')])
        self.connection.set_streams(playback(3, 'firefox', 'Firefox'))
        self.step()
        self.assertEqual(self.told[-1], (True, 'Firefox'))
        self.assertEqual(self.connection.records, [3])  # the same recording, kept while it was paused

    def test_a_stream_that_cannot_be_recorded_is_not_tried_again_and_again(self):
        self.follower(playback(1))
        self.connection.refuse.add(1)
        for _ in range(5):
            self.connection.set_streams(playback(1))  # Discord's other streams changing, say
            self.step()
        self.assertEqual(self.connection.records, [1])
        self.assertEqual(self.told, [(False, 'Discord')])
        self.connection.refuse.clear()
        self.connection.set_streams(playback(1, sink=2))  # moved to other speakers: tried there
        self.step()
        self.assertEqual(self.connection.records, [1, 1])
        self.assertEqual(self.told[-1], (True, 'Discord'))

    def test_a_recording_the_server_ends_is_started_again_where_its_stream_moved(self):
        self.follower(playback(1))
        self.step()
        self.connection.recording(1).dead = True  # PulseAudio ends it when its stream moves
        self.step()
        self.assertTrue(self.connection.changed)  # so the streams are listed again
        self.step()
        self.assertEqual(self.connection.records, [1])  # not again on the same output
        self.connection.set_streams(playback(1, sink=2))
        self.step()
        self.assertEqual(self.connection.records, [1, 1])

    def test_the_sound_server_going_away_ends_following(self):
        self.follower(playback(1))
        self.step()
        self.connection.alive = False
        with self.assertRaises(pulse.PulseError):
            self.step()

    def test_run_follows_until_stopped_then_lets_every_recording_go(self):
        self.follower(playback(1), playback(2, 'Discord', 'Discord'))
        stop = threading.Event()
        thread = threading.Thread(target=self.follow.run, args=(stop,))
        thread.start()
        try:
            for _ in range(200):
                if len(self.connection.recordings) == 2:
                    break
                threading.Event().wait(0.005)
        finally:
            stop.set()
            thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertTrue(self.connection.watched)
        self.assertEqual([r.closed for r in self.connection.recordings], [True, True])


class PulseLibraryTests(unittest.TestCase):
    def test_the_structures_match_libpulse_on_64_bit_systems(self):
        """Offsets from libpulse's headers (gcc offsetof on x86_64): a field out of place would read
        another field's bytes as a pointer."""
        if ctypes.sizeof(ctypes.c_void_p) != 8:
            self.skipTest('the offsets below are for 64-bit systems')
        self.assertEqual((pulse.SinkInputInfo.sink.offset, pulse.SinkInputInfo.proplist.offset,
                          pulse.SinkInputInfo.corked.offset), (24, 344, 352))
        self.assertEqual((pulse.SinkInfo.index.offset, pulse.SinkInfo.monitor_source_name.offset), (8, 312))
        self.assertEqual(ctypes.sizeof(pulse.BufferAttr), 20)

    def test_without_libpulse_it_says_so(self):
        saved, pulse._LIBRARY[:] = list(pulse._LIBRARY), []
        try:
            with patch.object(pulse, 'LIBRARY', 'libpulse-not-here.so.0'), \
                    self.assertRaisesRegex(pulse.PulseError, 'could not be loaded'):
                pulse.library()
        finally:
            pulse._LIBRARY[:] = saved

    def test_without_a_sound_server_listing_fails_quickly(self):
        try:
            pulse.library()
        except pulse.PulseError:
            self.skipTest('no libpulse here')
        with self.assertRaises(pulse.PulseError):  # support.sandbox points PULSE_SERVER at nothing
            app_audio.playing_apps()


if __name__ == '__main__':
    unittest.main(verbosity=2)
