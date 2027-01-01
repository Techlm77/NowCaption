"""Listening: the recognition worker and the audio capture it hears. Starts and pauses them,
switches the sound source (the desktop's sound, the microphone, one app's or two apps', each on a lane
of its own), retries a capture or recognition that failed, and shows the worker's and the capture's
events on the caption box. Uses the app's window, settings, transcript window and quit state; never
imports the windows (ui), and app.py only for annotations."""
from __future__ import annotations

import contextlib
import logging
import os
import time
from typing import TYPE_CHECKING

from gi.repository import GLib

from .. import engine, words

if TYPE_CHECKING:  # for annotations only
    from collections.abc import Iterator
    from pathlib import Path

    from ..app import NowCaption

LOG = logging.getLogger(__name__)


class Listening:
    """Owns the recognition worker and the capture. All methods run on the GTK thread; worker and
    capture callbacks are passed here with GLib.idle_add. source_gen tags the capture (audio still
    on its way from an older source is dropped) and ui_gen the captions (captions from before the
    last Clear are dropped)."""

    def __init__(self, app: NowCaption) -> None:
        self.app = app
        self.worker = None
        self.ready = False
        self.paused = False  # Pause captions: nothing is captured until it is turned off
        self.source_gen = self.ui_gen = 0
        self.capture_failures = self.recognition_failures = 0
        self.retry_id = None
        self.recognition_retry_id = None
        self.recognition_retry_token = 0
        self.apps = None  # the two apps captioned, each on its lane, or None (see set_lanes)
        self.titles, self.names, self.playing = [], (), []  # their names, what the lanes are called, which play
        self.named = set()  # everything a lane has been called: whose words a line is, in subtitles
        self.holding = self.due = False  # see one_start
        self.cleared = None  # when this session was last cleared: its subtitles count from then
        self.capture = engine.Capture(
            on_audio=lambda gen, pcm, *lane: self.worker.feed(gen, pcm, *lane),
            on_started=lambda gen: GLib.idle_add(self.capture_started, gen),
            on_ended=lambda gen, reason: GLib.idle_add(self.capture_ended, gen, reason),
            on_app=lambda gen, playing, title, *lane: GLib.idle_add(self.lane_playing if lane else self.app_playing,
                                                                    gen, playing, title, *lane))

    def start(self, history: Path | None, word_list: list[tuple[str, str]], pack: engine.Pack | None = None) -> None:
        """Start the recognition worker, keeping what is said in history (a file, or None while
        history is off), fixing the words in word_list, filtering profanity and writing Chinese as
        chosen, and captioning with pack's model (None: English). The models load on the worker
        thread, so the window stays responsive meanwhile; capture starts once they are ready."""
        self.worker = engine.RecognitionWorker(lambda kind, value: GLib.idle_add(self.on_worker, kind, value),
                                               pack=pack)
        if history:
            self.worker.set_history(history)
        if word_list:
            self.worker.set_words(words.WordFixes(word_list))
        self.worker.set_profanity(self.app.settings.get('profanity'))
        self.worker.set_chinese_script(self.app.settings.get('chinese_script'))
        self.worker.set_sounds(self.app.settings.get('sound_labels'))
        self.worker.start()

    def on_source(self, action, value):
        """The menu's sound source (desktop or mic): listen to it, or load the speech model again
        if it failed."""
        if self.app.closing or self.app.quitting.quit_requested:
            return
        self.cancel_recognition_retry(reset=True)
        action.set_state(value)
        self.app.settings.set('source', value.get_string())
        if self.ready:
            self.start_capture()
        elif self.worker and not self.app.closing:
            # replaces the load error until the model loads or fails again
            self.app.window.show_failure('model', 'Retrying the speech model…')
            self.worker.restart()

    def on_source_app(self, action, value):
        """The app whose sound is captioned when the sound source is one app: listen to it now,
        if that is the source."""
        if self.app.closing or self.app.quitting.quit_requested:
            return
        action.set_state(value)
        self.app.settings.set('source_app', value.get_string())
        if self.ready and self.app.settings.get('source') == 'app':
            self.start_capture()

    def on_second_app(self, action, value):
        """The second of two apps captioned at once: listen to it now, if two are."""
        if self.app.closing or self.app.quitting.quit_requested:
            return
        action.set_state(value)
        self.app.settings.set('second_app', value.get_string())
        if self.ready and self.app.settings.get('source') == 'app' and self.app.settings.get('two_apps'):
            self.start_capture()

    def on_two_apps(self, action, value):
        """Caption a second app beside the one chosen, each on a lane of its own ('True'), or only the
        one ('False'), as More options applies it."""
        if self.app.closing or self.app.quitting.quit_requested:
            return
        on = value.get_string() == 'True'
        action.set_state(GLib.Variant('s', str(on)))
        self.app.settings.set('two_apps', on)
        if self.apps:  # turned off: start_capture does not ask about lanes then
            self.set_lanes()
        if self.ready and self.app.settings.get('source') == 'app':
            self.start_capture()

    def set_lanes(self) -> tuple[str, str] | None:
        """The two apps to caption, each on a lane of its own, or None for one source: while one app is
        the source, two_apps is on and another app is chosen. Tells the worker and the caption box
        when that changes."""
        get = self.app.settings.get
        first, second = get('source_app'), get('second_app')
        two = (get('two_apps') and get('source') == 'app' and first and second
               and first.casefold() != second.casefold() and not os.environ.get('NOWCAPTION_SOURCE'))
        apps = (first, second) if two else None
        self.playing = [None, None]  # not known yet
        if apps != self.apps:
            self.apps = apps
            self.titles = [engine.app_title(key) for key in apps or ()]
            self.names = engine.lane_names(apps or (), self.titles)
            self.named.update(self.names)
            self.worker.set_lanes(apps, self.names)
            self.app.window.set_lanes(self.names if apps else None)
        return apps

    @contextlib.contextmanager
    def one_start(self) -> Iterator[None]:
        """For choices used together (More options' Apply): listening starts again once, after the last
        of them. Two apps swapped one at a time would be the same app for a moment, and start twice."""
        self.holding, self.due = True, False
        try:
            yield
        finally:
            self.holding = False
            if self.due:
                self.start_capture()

    def on_sound_labels(self, action, value):
        """Sound labels in the captions ("[Laughter]"), on ('True') or off ('False'), as More options
        applies them."""
        if self.app.closing or self.app.quitting.quit_requested:
            return
        on = value.get_string() == 'True'
        action.set_state(GLib.Variant('s', str(on)))
        self.app.settings.set('sound_labels', on)
        if self.worker:
            self.worker.set_sounds(on)

    def on_profanity(self, action, value):
        """The profanity filter ('off', 'mask', 'hide' or 'remove'), as More options applies it: the
        captions on screen show it at once, and the lines kept from now on."""
        if self.app.closing or self.app.quitting.quit_requested:
            return
        mode = value.get_string()
        if mode not in engine.PROFANITY_MODES:
            return
        action.set_state(value)
        self.app.settings.set('profanity', mode)
        if self.worker:
            self.worker.set_profanity(mode)

    def on_chinese_script(self, action, value):
        """The characters Chinese is written in ('simplified', 'taiwan' or 'hong-kong'), as More options
        applies them: the captions on screen show them at once, and the lines kept from now on; the
        caption box's font for Chinese follows."""
        if self.app.closing or self.app.quitting.quit_requested:
            return
        script = value.get_string()
        if script not in engine.CHINESE_SCRIPTS:
            return
        action.set_state(value)
        self.app.settings.set('chinese_script', script)
        if self.worker:
            self.worker.set_chinese_script(script)
        if self.app.window:
            self.app.window.restyle()

    def restart_listening(self) -> None:
        """Choose the same sound source again, which starts capture again, or loads the speech
        model again if it failed: More options' Restart, after a problem or a change of devices."""
        source = self.app.lookup_action('source')
        source.activate(source.get_state())

    def set_paused(self, paused: bool) -> None:
        """Pause captions: capture stops, so nothing is heard or kept, and the words already
        heard become a finished line. Resuming listens again from the chosen source."""
        if paused == self.paused or self.app.closing or self.app.quitting.quit_requested:
            return
        self.paused = paused
        if self.app.window:  # Pause captions becomes Resume captions, and back
            self.app.window.refresh_menu()
        if paused:
            self.cancel_recognition_retry(reset=True)
            if self.retry_id:
                GLib.source_remove(self.retry_id)
                self.retry_id = None
            self.source_gen += 1  # audio still on its way from the old capture is dropped
            if self.worker:
                self.worker.set_source(self.source_gen)  # the words being spoken become a line
            self.capture.stop()
            if self.app.window:
                self.app.window.clear_failure('capture')
                self.app.window.clear_failure('waiting')
                self.app.window.show_failure('paused', 'Captions paused. Nothing is being listened to.')
        else:
            if self.app.window:
                self.app.window.clear_failure('paused')
            self.start_capture()

    def clear_transcript(self) -> None:
        """Clear this session: its captions and lines, and the audio not yet recognised."""
        if self.worker and not self.app.closing and not self.app.quitting.quit_requested:
            self.cancel_recognition_retry(reset=True)
            self.ui_gen += 1  # captions already on their way from before the clear are dropped
            self.worker.clear(self.ui_gen)
            self.cleared = time.time()
            self.app.window.show_text('')
            # Discard pre-Clear audio buffered in GStreamer as well as in recognition.
            if self.ready:
                self.start_capture()

    def stop(self) -> None:
        """The app is shutting down: stop retrying, and stop the capture and the worker without
        waiting for them (see threads_finished)."""
        self.cancel_recognition_retry()
        if self.retry_id:
            GLib.source_remove(self.retry_id)
            self.retry_id = None
        self.capture.stop()
        if self.worker:
            self.worker.stop()

    def threads_finished(self, timeout: float) -> bool:
        """After the main loop, wait for the recognition worker and the capture to leave native
        code (never from the window's shutdown: a stalled model must not freeze it). Python 3.12
        and 3.13 end a daemon thread that is still in native code when the interpreter exits
        with pthread_exit, and sherpa-onnx's C++ code then aborts the process."""
        if self.worker and self.worker.is_alive():
            self.worker.join(timeout)
        return self.capture.wait_stopped(timeout) and not (self.worker and self.worker.is_alive())

    def cancel_recognition_retry(self, reset: bool = False) -> None:
        """Cancel a recognition restart that is waiting; with reset, also forget the failures so
        far, so the next one waits the shortest time again."""
        self.recognition_retry_token += 1
        if self.recognition_retry_id:
            GLib.source_remove(self.recognition_retry_id)
            self.recognition_retry_id = None
        if reset:
            self.recognition_failures = 0

    def retry_recognition(self, token, source_gen):
        """The recognition restart's timer: restart, unless it was cancelled or the source changed."""
        if token != self.recognition_retry_token:
            return False
        self.recognition_retry_id = None
        self.recognition_retry_token += 1
        if self.worker and not self.app.closing and source_gen == self.source_gen:
            self.worker.restart(recover_only=True, source_gen=source_gen)
        return False

    # --- recognition worker events ----------------------------------------------------------

    def on_worker(self, kind, value):
        """A recognition worker event (see RecognitionWorker), passed to the GTK thread."""
        if self.app.closing:
            return False
        if kind == 'ready':
            self.ready = True
            self.app.window.clear_failure('model')
            self.start_capture()
            self.app.languages.on_ready()
        elif kind == 'language':
            self.app.languages.on_switched(value)
        elif kind == 'language-error':
            self.app.languages.on_switch_failed(*value)
        elif kind == 'caption':
            gen, text = value
            if self.app.settings.get('two_apps') and self.apps:
                return False  # from before the lanes began
            if gen == self.ui_gen:  # ignore captions from before the last Clear
                self.app.window.show_text(text)
                if self.app.transcript:
                    self.app.transcript.changed()
        elif kind == 'lanes':
            gen, texts = value
            if gen == self.ui_gen and self.apps:  # nor those of lanes that have ended
                self.app.window.show_lanes(texts)
                if self.app.transcript:
                    self.app.transcript.changed()
        elif kind == 'recognition-ok':
            if value == self.source_gen:
                self.cancel_recognition_retry(reset=True)
                self.app.window.clear_failure('recognition')
        elif kind == 'snapshot':
            fn, text = value
            fn(text)
        elif kind == 'snapshot-error':
            fn, message = value
            if fn:
                fn(message)
            else:
                self.app.window.show_status(f'Could not prepare the transcript: {message}', seconds=8)
        elif kind == 'warning':
            self.app.window.show_status(value, seconds=6)
        elif kind == 'overload':
            self.app.window.show_status(f'Falling behind: skipped {value:.1f} s of audio', seconds=4)
        elif kind == 'load-error':
            self.ready = False
            self.app.window.show_failure('model', f'{value} To try again, open More options and press Restart.')
        elif kind == 'error':
            source_gen, stream_gen, message = value
            if (source_gen != self.source_gen or
                    stream_gen != getattr(self.worker, 'stream_gen', stream_gen) or
                    not getattr(self.worker, 'broken', True)):
                return False  # an obsolete source/stream cannot spend the current retry budget
            self.cancel_recognition_retry()
            self.recognition_failures += 1
            if self.recognition_failures <= 3:
                delay = 2 ** self.recognition_failures
                self.app.window.show_failure('recognition', f'{message}. Restarting in {delay} s…')
                self.recognition_retry_id = GLib.timeout_add_seconds(
                    delay, self.retry_recognition, self.recognition_retry_token, self.source_gen)
            else:
                self.app.window.show_failure('recognition',
                                             f'{message}. To try again, open More options and press Restart.')
        return False

    # --- capture ----------------------------------------------------------------------------

    def start_capture(self):
        """Capture from the chosen source, or NOWCAPTION_SOURCE, as a new source generation: once
        the speech model is ready, and not while paused or as the app closes."""
        if not self.ready or self.app.closing or self.paused:
            return
        if self.holding:
            self.due = True
            return
        self.cancel_recognition_retry()
        if self.retry_id:
            GLib.source_remove(self.retry_id)
            self.retry_id = None
        apps = self.set_lanes() if self.app.settings.get('two_apps') else None  # before the source they begin with
        self.source_gen += 1
        self.worker.set_source(self.source_gen)
        self.app.window.clear_failure('waiting')
        device, listening = self.chosen_source()
        if apps:
            listening = f'Listening to {self.names[0]} and {self.names[1]}…'
        # NOWCAPTION_SOURCE names any PulseAudio/PipeWire source (or app:<program>), overriding the choice
        device = os.environ.get('NOWCAPTION_SOURCE') or device
        if device is None:  # one app, but none chosen yet
            self.capture.stop()
            self.app.window.show_failure('waiting', 'Choose the app to caption in More options.')
            return
        try:
            self.capture.start(device, self.source_gen, *(engine.app_device(key) for key in (apps or ())[1:]))
        except Exception as e:
            return self.capture_ended(self.source_gen, str(e))
        if not self.app.window.text:
            self.app.window.show_status(listening)

    def chosen_source(self) -> tuple[str | None, str]:
        """The capture device for the sound source chosen (None: one app, but none chosen yet), and
        what the caption box says while it listens."""
        source = self.app.settings.get('source')
        if source == 'mic':
            return engine.MICROPHONE, 'Listening to the microphone…'
        if source == 'app':
            key = self.app.settings.get('source_app')
            return (engine.app_device(key), f'Listening to {engine.app_title(key)}…') if key else (None, '')
        return engine.DESKTOP, 'Listening to desktop audio…'

    def capture_started(self, gen):
        """The capture is running: after a failure, say the audio is back."""
        if gen == self.source_gen and self.capture_failures:
            self.capture_failures = 0
            self.app.window.clear_failure('capture')
            self.app.window.show_status('Audio is back.', seconds=3)
        return False

    def app_playing(self, gen, playing, title):
        """The app whose sound is captioned started or stopped playing: while it is silent, or not
        running, the caption box says so (nothing else is listened to meanwhile)."""
        if gen != self.source_gen or self.app.closing:
            return False
        if playing:
            self.app.window.clear_failure('waiting')
            if not self.app.window.text:
                self.app.window.show_status(f'Listening to {title}…')
        else:
            self.app.window.show_failure('waiting', f'Waiting for {title} to play sound…')
        return False

    def lane_playing(self, gen, playing, title, lane):
        """One of two apps started or stopped playing (app_playing, for lanes): its lane is called by
        the name its sound gives it, and the caption box says so while neither plays."""
        if gen != self.source_gen or self.app.closing or not self.apps:
            return False
        self.titles[lane], self.playing[lane] = title, playing
        names = engine.lane_names(self.apps, self.titles)
        if names != self.names:
            self.names = names
            self.named.update(names)
            self.worker.name_lanes(names)
            self.app.window.name_lanes(names)
        if any(self.playing):
            self.app.window.clear_failure('waiting')
            if not self.app.window.text:
                self.app.window.show_status(f'Listening to {names[0]} and {names[1]}…')
        elif None not in self.playing:
            self.app.window.show_failure('waiting', f'Waiting for {names[0]} or {names[1]} to play sound…')
        return False

    def capture_ended(self, gen, reason):
        """Capture stopped on its own (device gone, sound server restarted…): retry with backoff."""
        if gen != self.source_gen or self.app.closing:
            return False
        delay = min(30, 2 ** self.capture_failures)
        self.capture_failures += 1
        LOG.warning('Audio capture stopped (%s); retrying in %d s', reason, delay)
        self.app.window.show_failure('capture', f'Audio capture stopped ({reason}). Retrying in {delay} s…')
        self.retry_id = GLib.timeout_add_seconds(delay, self.retry_capture)
        return False

    def retry_capture(self):
        """The capture retry's timer: capture again."""
        self.retry_id = None
        self.start_capture()
        return False
