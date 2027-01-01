"""The teleprompter: listens to the microphone and keeps the place in a script as it is read aloud
(engine.ScriptFollower), or goes through it at a steady speed and listens to nothing
(engine.SteadyPace). It has a recognition worker and a capture of its own, so the live captions,
which may be of something else, carry on; nothing it hears is kept. Uses the app's settings, word
list, languages and caption box; never imports the windows (ui), and app.py only for annotations."""
from __future__ import annotations

import logging
import math
import os
import time
from pathlib import Path
from typing import TYPE_CHECKING

import gi

gi.require_version('Gtk', '4.0')
from gi.repository import GLib, Gtk

from .. import engine, words

if TYPE_CHECKING:  # for annotations only
    from ..app import NowCaption

LOG = logging.getLogger(__name__)

ENOUGH = 600  # characters of what was heard last: more than the follower looks at
TRIES = 3     # how often recognition is started again after an error, before giving up
LEAD_S = 3    # at a steady speed, this long to look up before the first word


class Prompter:
    """One script being read. state is 'idle', 'loading', 'listening', 'rolling' (at a steady speed),
    'paused' or 'failed'; message says why it failed, or what is wrong with the microphone meanwhile.
    All methods run on the GTK thread; the worker's and the capture's news comes with GLib.idle_add,
    tagged with the reading (run) or the capture (gen) it is of, so late news is dropped."""

    def __init__(self, app: NowCaption) -> None:
        self.app = app
        self.state, self.message = 'idle', ''
        self.follower = None  # the engine.ScriptFollower of the script being read
        self.pace = None      # the engine.SteadyPace of the script, when it goes at a steady speed
        self.done, self.since, self.speed = 0.0, 0.0, 0  # words read of it at the time since, and how many a minute
        self.roll_id = None
        self.worker = None
        self.stopped = []     # workers told to stop, for threads_finished
        self.run = self.gen = self.moves = self.failures = self.silences = 0
        self.readable = True  # the script kept could be read: an empty one may take its place
        self.awake = 0        # GTK's cookie for keeping the screen on
        self.retry_id = None
        self.hid = False      # the captions were hidden for the reading
        self.capture = None   # made when first needed: it starts GStreamer

    # --- the script, kept for next time -----------------------------------------------------------

    @staticmethod
    def script_file() -> Path:
        """Where the script is kept, on this computer only, readable only by the user."""
        return Path(GLib.get_user_data_dir()) / 'nowcaption' / 'teleprompter.txt'

    def script(self) -> str:
        """The script as it was last left, '' if there is none."""
        self.readable = True
        try:
            return self.script_file().read_bytes().decode('utf-8', 'replace')
        except FileNotFoundError:
            return ''
        except OSError as e:
            LOG.warning('Could not read the script kept: %s', e)
            self.readable = False
            return ''

    def keep(self, text: str) -> None:
        """Keep the script for next time; an empty one deletes what was kept."""
        path = self.script_file()
        try:
            if not text.strip():
                if self.readable:
                    path.unlink(missing_ok=True)
                return
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
                os.fchmod(f.fileno(), 0o600)  # a file that was already there keeps its mode otherwise
                f.write(text)
        except OSError as e:
            LOG.warning('Could not keep the script: %s', e)

    # --- reading ----------------------------------------------------------------------------------

    def start(self, script: str, language: str) -> None:
        """Follow this script, read aloud in this installed language, from its start; or go through it at
        a steady speed, if so set."""
        if self.app.closing or self.app.quitting.quit_requested:
            return
        self.stop()
        steady = self.app.settings.get('prompter_steady')
        # Chinese is heard in the captions' characters (set_chinese_script below), and the script is read
        # in them too: one written in Simplified still follows while Traditional is chosen
        self.follower = engine.ScriptFollower(script, None if steady else engine.script_converter(
            language, self.app.settings.get('chinese_script')))
        if steady:
            self.pace = engine.SteadyPace(script, self.follower.spans)
            self.from_the_top()
            return self.hide_captions()
        pack = self.app.languages.installed.get(language)
        if pack is None and language != engine.ENGLISH:
            return self.fail(f'{self.app.languages.name(language)} is not installed any more.')
        self.run += 1
        run, self.moves, self.failures, self.silences = self.run, 0, 0, 0
        # No punctuation model: the follower wants the words alone
        self.worker = engine.RecognitionWorker(
            lambda kind, value: GLib.idle_add(self.on_worker, run, kind, value),
            load=lambda: (engine.load_models(pack=pack)[0], None), pack=pack, keep=False)
        if self.app.word_list:
            self.worker.set_words(words.WordFixes(self.app.word_list))
        # Chinese heard in the captions' characters, as the follower reads the script
        self.worker.set_chinese_script(self.app.settings.get('chinese_script'))
        self.show('loading')
        self.worker.start()
        self.hide_captions()

    def hide_captions(self) -> None:
        """Hide the captions during the reading, if so set."""
        if self.app.settings.get('prompter_hide') and self.app.window and not self.app.hidden:
            self.app.toggle_captions()
            self.hid = True  # after it: the user's own toggling clears this (app.toggle_captions)

    def stop(self) -> None:
        """Stop listening, without waiting, and show the captions again if they were hidden for this."""
        self.run += 1  # news still on its way is of nothing now
        self.quiet()
        if self.worker:
            self.worker.stop()
            self.stopped = [w for w in self.stopped if w.is_alive()] + [self.worker]
            self.worker = None
        self.follower = self.pace = None
        if self.hid:
            self.hid = False
            if self.app.hidden and not self.app.closing:
                self.app.toggle_captions()
        self.show('idle')

    def set_paused(self, paused: bool) -> None:
        """Stop listening but keep the place, or go on from it."""
        if paused and self.state in ('listening', 'rolling'):
            self.done = self.read_by_now()
            self.quiet()
            self.show('paused')
        elif not paused and self.state == 'paused':
            if not self.pace:
                self.listen()
            elif self.ended():
                self.from_the_top()
            else:
                self.roll()

    def move(self, place: int) -> None:
        """The reader chose this word: go on from there. What was heard before it no longer counts, or
        the next caption, which still has it, would lead straight back."""
        if self.follower:
            self.follower.move(place)
            if self.pace:
                self.done, self.since = self.pace.after(self.follower.place), time.monotonic()
                if self.state == 'rolling':
                    self.await_word()
            self.moves += 1
            if self.worker:
                self.worker.clear(self.moves)
            self.changed(place=True)

    def listen(self) -> None:
        """Listen to the microphone (or NOWCAPTION_SOURCE, as the captions do), as a new capture."""
        self.quiet()
        if self.capture is None:
            self.capture = engine.Capture(
                on_audio=self.on_audio,
                on_started=lambda gen: GLib.idle_add(self.on_started, gen),
                on_ended=lambda gen, reason: GLib.idle_add(self.on_ended, gen, reason))
        self.worker.set_source(self.gen)
        self.show('listening', self.message)
        try:
            self.capture.start(os.environ.get('NOWCAPTION_SOURCE') or engine.MICROPHONE, self.gen)
        except Exception as e:
            self.on_ended(self.gen, str(e))

    def quiet(self) -> None:
        """No more sound from the capture running now, nor another try at one, nor a next word."""
        self.gen += 1
        if self.roll_id:
            GLib.source_remove(self.roll_id)
            self.roll_id = None
        if self.retry_id:
            GLib.source_remove(self.retry_id)
            self.retry_id = None
        if self.capture:
            self.capture.stop()

    def fail(self, message: str) -> None:
        """Give up, and say why."""
        self.quiet()
        self.show('failed', message)

    # --- at a steady speed ------------------------------------------------------------------------

    def from_the_top(self) -> None:
        """Begin with the first word, after a moment to look up."""
        self.follower.move(-1)
        self.done = -LEAD_S * self.app.settings.get('prompter_speed') / 60
        self.changed(place=True)
        self.roll()

    def roll(self) -> None:
        """Go on by itself, at the speed set."""
        self.speed, self.since = self.app.settings.get('prompter_speed'), time.monotonic()
        self.show('rolling')
        self.await_word()

    def new_speed(self) -> None:
        """Another speed was set: go on from here at that."""
        if self.state == 'rolling':
            self.done = self.read_by_now()
            self.roll()
        else:
            self.changed()

    def read_by_now(self) -> float:
        """How much of the script has gone by, in words (SteadyPace); below 0 before its start."""
        if self.state != 'rolling':
            return self.done
        return self.done + (time.monotonic() - self.since) * self.speed / 60

    def ended(self) -> bool:
        """Whether it went through all of the script."""
        return bool(self.pace and self.follower.place >= len(self.follower) - 1)

    def await_word(self) -> None:
        """Wait until the next word has been read."""
        if self.roll_id:
            GLib.source_remove(self.roll_id)
        left = self.pace.after(self.follower.place + 1) - self.read_by_now()
        self.roll_id = GLib.timeout_add(max(1, math.ceil(left * 60000 / self.speed)), self.on_word_read)

    def on_word_read(self):
        """The timer: on to the next word, or to where that is by now. It pauses after the last."""
        self.roll_id = None
        place = self.pace.at(self.read_by_now())
        if place != self.follower.place:
            self.follower.move(place)
            self.changed(place=True)
        if self.ended():
            self.set_paused(True)
        else:
            self.await_word()
        return False

    # --- news from the worker and the capture -------------------------------------------------------

    def on_audio(self, gen, pcm):
        """The capture's thread: sound from the microphone."""
        worker = self.worker
        if worker:
            worker.feed(gen, pcm)

    def on_worker(self, run, kind, value):
        """The recognition worker's news (see RecognitionWorker), passed to the GTK thread."""
        if run != self.run or self.app.closing:
            return False
        if kind == 'ready':
            self.listen()
        elif kind == 'caption' and self.state == 'listening' and value[0] == self.moves:
            if self.follower.hear(value[1][-ENOUGH:]):
                self.changed(place=True)
        elif kind == 'recognition-ok':
            self.failures = 0
        elif kind == 'load-error':
            self.fail(value)
        elif kind == 'error':
            self.failures += 1
            if self.failures > TRIES:
                self.fail(f'{value[2]}.')
            else:
                self.worker.restart(recover_only=True)
        return False

    def on_started(self, gen):
        """The microphone is heard (again)."""
        if gen == self.gen and self.state == 'listening':
            self.silences = 0
            if self.message:
                self.show('listening')
        return False

    def on_ended(self, gen, reason):
        """The microphone went away, or could not be opened: try again, a little later each time."""
        if gen != self.gen or self.state != 'listening' or self.app.closing:
            return False
        delay = min(30, 2 ** self.silences)
        self.silences += 1
        LOG.warning('The teleprompter\'s microphone stopped (%s); trying again in %d s', reason, delay)
        self.show('listening', 'No sound from the microphone. Trying again…')
        self.retry_id = GLib.timeout_add_seconds(delay, self.on_retry)
        return False

    def on_retry(self):
        """The timer: listen again."""
        self.retry_id = None
        self.listen()
        return False

    # --- telling the window -------------------------------------------------------------------------

    def show(self, state: str, message: str = '') -> None:
        """This is the state now."""
        self.state, self.message = state, message
        self.keep_screen_on(state in ('loading', 'listening', 'rolling'))
        self.changed()

    def keep_screen_on(self, on: bool) -> None:
        """Nobody touches the computer while reading: the screen must not blank or lock meanwhile."""
        window = self.app.prompter_window
        if on and not self.awake and window:
            self.awake = self.app.inhibit(window, Gtk.ApplicationInhibitFlags.IDLE, 'Reading a script aloud')
        elif not on and self.awake:
            self.app.uninhibit(self.awake)
            self.awake = 0

    def changed(self, place: bool = False) -> None:
        """Show the state, or only the new place, in the teleprompter's window, if that is open."""
        window = self.app.prompter_window
        if window:
            window.show_place() if place else window.show_state()

    def threads_finished(self, timeout: float) -> bool:
        """After the main loop: whether the workers and the capture left native code in time (see
        Listening.threads_finished)."""
        for worker in self.stopped:
            if worker.is_alive():
                worker.join(timeout)
        captured = self.capture.wait_stopped(timeout) if self.capture else True
        return captured and not any(worker.is_alive() for worker in self.stopped)
