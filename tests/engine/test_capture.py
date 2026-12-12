#!/usr/bin/env python3
"""The audio capture's lifecycle, with a fake GStreamer: errors, end of stream, a missing source,
switching sources without waiting, a pipeline slow or failing to shut down, and which source
"Desktop audio" records; and one app's sound, with a fake sound server.

CaptureTests come from the reliability review (findings 1-3), CaptureRegressions from 1.0.3,
DesktopAudioTests from the distro test lab (Debian 12), AppCaptureTests from 1.2.9.
"""
import queue
import threading
import time
import unittest

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine
from support.fakes import FakeConnection, FakeDeviceProvider, FakeGst, FakePipeline, playback


class CaptureTests(unittest.TestCase):
    def capture(self, behaviour, on_audio=lambda gen, pcm: None):
        ended, started = queue.Queue(), []
        gst = FakeGst(behaviour)
        cap = engine.Capture(on_audio, on_started=started.append,
                            on_ended=lambda gen, reason: ended.put((gen, reason)), gst=gst)
        return cap, gst, ended, started

    def test_device_error_is_reported_and_cleaned_up(self):
        """Finding 3: a GStreamer error ends the capture, shuts the pipeline down and is reported."""
        cap, gst, ended, started = self.capture('error')
        cap.start('dev', 7)
        self.assertEqual(ended.get(timeout=2), (7, 'device disappeared'))
        self.assertEqual(gst.pipelines[0].state, 'null')
        self.assertEqual(started, [7])

    def test_end_of_stream_ends_capture_without_spinning(self):
        """Finding 3: an immediate end of stream is detected instead of looping forever."""
        cap, gst, ended, _ = self.capture('eos')
        cap.start('dev', 1)
        self.assertEqual(ended.get(timeout=2), (1, 'the audio stream ended'))
        self.assertLess(gst.pipelines[0].pulls, 5)
        self.assertEqual(gst.pipelines[0].state, 'null')

    def test_exception_in_callback_is_reported_and_cleaned_up(self):
        """Finding 2: a failing consumer ends the capture visibly instead of killing it silently."""
        def boom(gen, pcm):
            raise RuntimeError('injected consumer failure')
        cap, gst, ended, _ = self.capture('ok', on_audio=boom)
        cap.start('dev', 3)
        gen, reason = ended.get(timeout=2)
        self.assertEqual(gen, 3)
        self.assertIn('injected consumer failure', reason)
        self.assertEqual(gst.pipelines[0].state, 'null')

    def test_missing_source_is_reported_not_replaced_by_the_default(self):
        cap, gst, ended, started = self.capture('missing')
        cap.start('headphones.monitor', 4)
        gen, reason = ended.get(timeout=2)
        self.assertEqual(gen, 4)
        self.assertIn('headphones.monitor was not found', reason)
        self.assertEqual(started, [])  # no audio from the substitute device was ever delivered
        self.assertEqual(gst.pipelines[0].state, 'null')

    def test_refused_start_is_reported_and_leaves_nothing_running(self):
        cap, gst, ended, _ = self.capture('refuse')
        cap.start('dev', 1)
        self.assertIn('could not start capturing', ended.get(timeout=2)[1])
        self.assertTrue(cap.wait_stopped())
        self.assertEqual(gst.pipelines[0].state, 'null')
        self.assertIsNone(cap.current)

    def test_restart_does_not_wait_and_old_capture_stops_quietly(self):
        """Finding 1: switching sources never blocks, stops the old pipeline, and a requested
        stop is not reported as a failure."""
        cap, gst, ended, _ = self.capture('ok')
        cap.start('desktop', 1)
        end = time.monotonic() + 2
        while not gst.pipelines and time.monotonic() < end:
            time.sleep(0.002)
        self.assertTrue(gst.pipelines)
        t0 = time.monotonic()
        cap.start('mic', 2)
        self.assertLess(time.monotonic() - t0, 0.1)
        cap.stop()
        self.assertTrue(cap.wait_stopped())
        self.assertEqual(gst.pipelines[0].state, 'null')
        self.assertTrue(ended.empty())


class CaptureRegressions(unittest.TestCase):
    def test_failed_teardown_is_retained_and_retried_before_a_replacement(self):
        started, ended = queue.Queue(), queue.Queue()
        fail = threading.Event()
        class Pipeline(FakePipeline):
            def set_state(self, state):
                if state == 'null' and self.device == 'desktop' and fail.is_set():
                    return 'failure'
                return super().set_state(state)
        class Gst(FakeGst):
            def parse_launch(self, description):
                p = Pipeline('ok')
                self.pipelines.append(p)
                return p
        gst = Gst('ok')
        cap = engine.Capture(lambda *a: None, on_started=started.put,
                            on_ended=lambda gen, why: ended.put((gen, why)), gst=gst)
        try:
            cap.start('desktop', 1)
            self.assertEqual(started.get(timeout=2), 1)
            fail.set()
            cap.start('mic', 2)
            gen, reason = ended.get(timeout=2)
            self.assertEqual(gen, 2)
            self.assertIn('could not shut down', reason)
            self.assertEqual(len(gst.pipelines), 1)
            self.assertIs(cap._stranded, gst.pipelines[0])
            fail.clear()
            cap.start('mic', 3)
            self.assertEqual(started.get(timeout=2), 3)
            self.assertEqual(gst.pipelines[0].state, 'null')
            self.assertIsNone(cap._stranded)
        finally:
            fail.clear()
            cap.stop()
            self.assertTrue(cap.wait_stopped(3))

    def test_slow_shutdown_does_not_block_actions_or_overlap_replacements(self):
        entered, release = threading.Event(), threading.Event()
        calls, started, ended = [], queue.Queue(), queue.Queue()
        class Pipeline(FakePipeline):
            def set_state(self, state):
                calls.append((threading.current_thread().name, state))
                if state == 'null' and self.device == 'desktop':
                    entered.set()
                    if not release.wait(3):
                        raise TimeoutError('test did not release native shutdown')
                return super().set_state(state)
        class Gst(FakeGst):
            def parse_launch(self, description):
                p = Pipeline('ok')
                self.pipelines.append(p)
                return p
        gst = Gst('ok')
        cap = engine.Capture(lambda *a: None, on_started=started.put, on_ended=lambda *a: ended.put(a), gst=gst)
        try:
            cap.start('desktop', 1)
            self.assertEqual(started.get(timeout=2), 1)
            cap.start('mic', 2)
            self.assertTrue(entered.wait(1))
            returned = threading.Event()
            action = threading.Thread(target=lambda: (cap.start('newest', 3), returned.set()), name='window-action')
            action.start()
            self.assertTrue(returned.wait(0.3), 'source action waited for native shutdown')
            action.join(1)
            self.assertEqual(len(gst.pipelines), 1)
            release.set()
            self.assertEqual(started.get(timeout=2), 3)
            self.assertEqual(len(gst.pipelines), 2)
        finally:
            release.set()
            cap.stop()
            self.assertTrue(cap.wait_stopped(3))
        self.assertEqual({name for name, _ in calls}, {'nowcaption-capture'})
        self.assertTrue(ended.empty())

    def test_stop_during_slow_pipeline_setup_cancels_playing(self):
        entered, release = threading.Event(), threading.Event()
        class Gst(FakeGst):
            def parse_launch(self, description):
                entered.set()
                if not release.wait(3):
                    raise TimeoutError('test did not release pipeline setup')
                return super().parse_launch(description)
        gst, started = Gst('ok'), []
        cap = engine.Capture(lambda *a: None, on_started=started.append, gst=gst)
        try:
            cap.start('desktop', 1)
            self.assertTrue(entered.wait(1))
            cap.stop()
        finally:
            release.set()
            self.assertTrue(cap.wait_stopped(3))
        self.assertEqual(started, [])
        self.assertEqual(gst.pipelines[0].state, 'null')


class DesktopAudioTests(unittest.TestCase):
    """On Debian 12 (PipeWire 0.3.65, WirePlumber 0.4.13) a pulsesrc asked for @DEFAULT_MONITOR@
    records the default microphone, so "Desktop audio" captioned the room instead of the computer.
    It now records the default output's monitor by its name, and falls back to @DEFAULT_MONITOR@
    only when the sound server cannot say which that is."""

    def started_device(self, provider, device=engine.DESKTOP):
        started = queue.Queue()
        gst = FakeGst('ok')
        gst.provider = provider
        cap = engine.Capture(lambda *a: None, on_started=started.put, gst=gst)
        try:
            cap.start(device, 1)
            self.assertEqual(started.get(timeout=2), 1)
            return gst.pipelines[0].device
        finally:
            cap.stop()
            self.assertTrue(cap.wait_stopped(3))

    def speakers(self, **changes):
        devices = dict(sinks=['hdmi', 'speakers'], sources=['mic', 'hdmi.monitor', 'speakers.monitor'],
                       default_sink='speakers', default_source='mic')
        return FakeDeviceProvider(**dict(devices, **changes))

    def test_desktop_audio_records_the_default_outputs_monitor_by_name(self):
        provider = self.speakers()
        self.assertEqual(self.started_device(provider), 'speakers.monitor')
        self.assertEqual((provider.starts, provider.running), (1, 0))  # asked once, and let go

    def test_each_start_asks_again_so_restarting_follows_a_new_default_output(self):
        provider = self.speakers()
        self.assertEqual(self.started_device(provider), 'speakers.monitor')
        provider.default_sink = 'hdmi'
        self.assertEqual(self.started_device(provider), 'hdmi.monitor')

    def test_without_an_answer_it_still_asks_for_the_default_monitor(self):
        class Broken(FakeDeviceProvider):
            def get_devices(self):
                raise RuntimeError('injected provider failure')
        for provider in (None, self.speakers(can_start=False), self.speakers(default_sink=None),
                         self.speakers(sources=['mic', 'hdmi.monitor']), Broken()):
            with self.subTest(provider=provider):
                self.assertEqual(self.started_device(provider), engine.DESKTOP)
                if provider is not None:
                    self.assertEqual(provider.running, 0)

    def test_the_microphone_and_named_sources_are_recorded_as_they_are(self):
        # NOWCAPTION_SOURCE names any source, and the menu's microphone is the default source
        for device in (engine.MICROPHONE, 'hdmi.monitor', 'usb-mic'):
            with self.subTest(device=device):
                provider = self.speakers()
                self.assertEqual(self.started_device(provider, device), device)
                self.assertEqual(provider.starts, 0)


class AppCaptureTests(unittest.TestCase):
    """"One app": the app's sound alone, in the capture's 40 ms blocks, from the same owner thread
    as a pipeline, so switching to and from it is like switching between pipelines."""

    def capture(self, connection):
        self.audio, self.started, self.ended, self.told = queue.Queue(), queue.Queue(), queue.Queue(), queue.Queue()
        self.gst = FakeGst('ok')
        cap = engine.Capture(lambda gen, pcm: self.audio.put((gen, pcm)), on_started=self.started.put,
                             on_ended=lambda gen, reason: self.ended.put((gen, reason)), gst=self.gst,
                             on_app=lambda gen, playing, title: self.told.put((gen, playing, title)),
                             connect=lambda: connection)
        self.addCleanup(lambda: (cap.stop(), self.assertTrue(cap.wait_stopped(3))))
        return cap

    def test_the_apps_sound_comes_in_blocks_of_the_capture_generation(self):
        connection = FakeConnection([playback(1), playback(2, 'firefox', 'Firefox')], live=bytes(640))
        cap = self.capture(connection)
        cap.start(engine.app_device('Discord'), 5)
        self.assertEqual(self.started.get(timeout=2), 5)
        self.assertEqual(self.told.get(timeout=2), (5, True, 'Discord'))
        gen, pcm = self.audio.get(timeout=2)
        self.assertEqual((gen, len(pcm)), (5, engine.capture.BLOCK))
        self.assertEqual(connection.records, [1])
        self.assertEqual(self.gst.pipelines, [])  # no GStreamer pipeline for an app

    def test_stopping_is_quiet_and_lets_the_sound_server_go(self):
        connection = FakeConnection([playback(1)], live=bytes(640))
        cap = self.capture(connection)
        cap.start(engine.app_device('Discord'), 1)
        self.assertEqual(self.started.get(timeout=2), 1)
        cap.stop()
        self.assertTrue(cap.wait_stopped(3))
        self.assertTrue(connection.closed)
        self.assertTrue(connection.recordings[0].closed)
        self.assertTrue(self.ended.empty())

    def test_without_a_sound_server_the_capture_ends_and_says_why(self):
        cap = self.capture(FakeConnection(no_server=True))
        cap.start(engine.app_device('Discord'), 2)
        gen, reason = self.ended.get(timeout=2)
        self.assertEqual(gen, 2)
        self.assertIn('no sound server', reason)
        self.assertTrue(self.started.empty())

    def test_the_sound_server_going_away_ends_the_capture(self):
        connection = FakeConnection([playback(1)])
        cap = self.capture(connection)
        cap.start(engine.app_device('Discord'), 3)
        self.assertEqual(self.started.get(timeout=2), 3)
        connection.alive = False
        self.assertIn('connection ended', self.ended.get(timeout=2)[1])
        self.assertTrue(connection.closed)

    def test_switching_back_to_desktop_audio_works_as_before(self):
        connection = FakeConnection([playback(1)], live=bytes(640))
        cap = self.capture(connection)
        cap.start(engine.app_device('Discord'), 1)
        self.assertEqual(self.started.get(timeout=2), 1)
        cap.start('speakers.monitor', 2)
        self.assertEqual(self.started.get(timeout=2), 2)
        self.assertTrue(connection.closed)
        self.assertEqual(self.gst.pipelines[0].device, 'speakers.monitor')
        gens = [self.audio.get(timeout=2)[0]]
        while gens[-1] != 2:  # the desktop's sound follows, never more of the app's after it
            gens.append(self.audio.get(timeout=2)[0])
        self.assertEqual(self.audio.get(timeout=2)[0], 2)
        self.assertTrue(self.ended.empty())


if __name__ == '__main__':
    unittest.main(verbosity=2)
