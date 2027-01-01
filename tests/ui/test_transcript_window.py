#!/usr/bin/env python3
"""The transcript window: earlier sessions under their headings, Find, deleting the history, and
(1.1.16) live captions searching only their new lines, a caret for the keyboard, and a closed
window freed; and Save's choices: text, or a session as subtitles. On the test display; no models
or audio pipeline are started.

TranscriptWindowTests come from the first window tests, TranscriptFixTests from 1.1.16,
TranscriptScreenTests from the distro test lab's laptop screens, and SaveMenuTests from the
subtitles feature (2026-12-12), and UnreadPillTests from #24 (2026-12-30). The review of 1.2.35 to
1.2.38 (2026-12-31) added the count, keyboard and accessibility tests there, and LongHistoryTests.
ClosingTests are from the 1.2.39 lab round (2026-12-31): the Flatpak crashed when the window was closed.
"""
import gc
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import weakref
from types import SimpleNamespace as NS
from unittest.mock import patch

import numpy as np

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from support.fakes import FakePunct, StrippedRecognizer
from support.windows import SKIP, nc, screen_size, shared_app

if nc:  # GTK and a display are there
    from gi.repository import Pango

    from nowcaption.desktop import CHINESE_FAMILY, DEVANAGARI_FAMILY, JAPANESE_FAMILY, TRADITIONAL_FAMILY
    from nowcaption.ui import transcript_window
    from support.input_method import watching_input


def settle(quiet=0.05):
    """Run the main loop until it has had nothing to do for quiet seconds, or 20 s. Not only until nothing is
    waiting: between two frames nothing is, and a window just opened, or text just added, has no height yet."""
    start = last = time.monotonic()
    context = nc.GLib.MainContext.default()
    while time.monotonic() - last < quiet and time.monotonic() - start < 20:
        if context.iteration(False):
            last = time.monotonic()
        else:
            time.sleep(0.002)


@unittest.skipIf(nc is None, SKIP)
class TranscriptWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def setUp(self):
        self.app.settings.set('history', True)
        for _, path in nc.engine.history_files():
            path.unlink()
        folder = nc.engine.history_dir()
        folder.mkdir(parents=True, exist_ok=True)
        now = time.time()
        self.older_start, self.newer_start = now - 2 * 86400, now - 3600
        self.older = nc.engine.history_file(self.older_start, folder)
        self.newer = nc.engine.history_file(self.newer_start, folder)
        self.older.write_text('[09:00:01] Good morning everyone.\n[09:00:05] Bright and early today.\n')
        self.newer.write_text('[13:00:00] Welcome back.\n')
        self.window = transcript_window.TranscriptWindow(self.app)
        self.addCleanup(self.window.destroy)

    def text(self):
        return self.window.buffer.get_text(*self.window.buffer.get_bounds(), False)

    def test_earlier_sessions_are_shown_oldest_first_under_their_headings(self):
        text = self.text()
        self.assertLess(text.index('Good morning'), text.index('Welcome back'))
        self.assertLess(text.index(transcript_window.session_heading(int(self.older_start))),
                        text.index('Good morning'))
        self.assertEqual(self.window.title.get_subtitle(), 'Last 7 days')

    def test_this_session_grows_without_touching_the_earlier_text(self):
        w = self.window
        before = self.text()
        w.apply('[14:05:20] Hello there.')
        self.assertTrue(self.text().startswith(before))
        self.assertIn(transcript_window.session_heading(self.app.started), self.text())
        w.apply('[14:05:20] Hello there, how are you?\n[14:05:26] Fine')  # the newest line changed
        self.assertTrue(self.text().endswith('[14:05:20] Hello there, how are you?\n[14:05:26] Fine\n'))
        self.assertEqual(self.text().count('Hello there'), 1)
        w.apply('')  # Clear this session
        self.assertEqual(self.text(), before)

    def test_find_counts_matches_and_steps_through_them(self):
        w = self.window
        w.apply('[14:05:20] A bright idea.')
        w.entry.set_text('bright')
        w.find()
        self.assertEqual(w.count.get_label(), '2 of 2', 'the newest match first')
        w.step(1)
        self.assertEqual(w.count.get_label(), '1 of 2')
        w.entry.set_text('nothing like this')
        w.find()
        self.assertEqual(w.count.get_label(), 'No matches')

    def test_chinese_lines_are_drawn_in_the_captions_font(self):
        # Arch (1.2.6 lab): with no Chinese font installed, ，？： came from a Mongolian font, narrow
        self.newer.write_text('[13:00:00] Welcome back.\n[13:00:04] 我们看 YouTube 视频，好吗？是：\n')
        self.window.reload()
        buffer, tag = self.window.buffer, self.window.chinese_tag
        for word, chinese in (('Welcome', False), ('我们', True), ('YouTube', True)):
            found = buffer.get_start_iter().forward_search(word, 0, None)
            where = found[1] if len(found) == 3 else found[0]
            self.assertEqual(where.has_tag(tag), chinese, word)
        self.assertEqual(tag.get_property('family').split(',')[0], CHINESE_FAMILY)
        text = '我们看 YouTube 视频，好吗？是：'
        layout = self.window.view.create_pango_layout(text)
        layout.set_font_description(Pango.FontDescription.from_string(tag.get_property('family') + ' 12'))
        it, runs = layout.get_iter(), []
        while True:
            run = it.get_run_readonly()
            if run:
                item = run.item
                runs.append((item.analysis.font.describe().get_family(),
                             text.encode()[item.offset:item.offset + item.length].decode()))
            if not it.next_run():
                break
        for family, part in runs:
            latin = part.strip().isascii()
            self.assertEqual(family != CHINESE_FAMILY, latin, (family, part))

    def test_hindi_lines_get_the_devanagari_font(self):
        # 1.2.27: a line in Devanagari gets NowCaption's Devanagari font, as the captions have it
        self.newer.write_text('[13:00:00] मैं ठीक हूँ, धन्यवाद।\n[13:00:04] Welcome back.\n')
        self.window.reload()
        buffer, tag = self.window.buffer, self.window.devanagari_tag
        self.assertEqual(tag.get_property('family').split(',')[0], DEVANAGARI_FAMILY)
        for word, hindi in (('धन्यवाद', True), ('Welcome', False)):
            found = buffer.get_start_iter().forward_search(word, 0, None)
            where = found[1] if len(found) == 3 else found[0]
            self.assertEqual(where.has_tag(tag), hindi, word)

    def test_chinese_lines_get_the_traditional_font_while_chinese_is_written_in_it(self):
        # Write Chinese in (More options): Taiwan's or Hong Kong's characters get NowCaption Sans TC
        self.app.settings.set('chinese_script', 'taiwan')
        self.addCleanup(self.app.settings.set, 'chinese_script', 'simplified')
        self.newer.write_text('[13:00:00] 這個軟體的資訊很重要。\n[13:00:04] Welcome back.\n')
        self.window.reload()
        buffer, tag = self.window.buffer, self.window.traditional_tag
        self.assertEqual(tag.get_property('family').split(',')[:2], [TRADITIONAL_FAMILY, CHINESE_FAMILY])
        for word, traditional in (('軟體', True), ('Welcome', False)):
            found = buffer.get_start_iter().forward_search(word, 0, None)
            where = found[1] if len(found) == 3 else found[0]
            self.assertEqual(where.has_tag(tag), traditional, word)
        self.assertEqual(self.window.chinese_tag.get_property('family').split(',')[:2],
                         [CHINESE_FAMILY, TRADITIONAL_FAMILY], 'Simplified falls back on Traditional')

    def test_japanese_lines_get_the_japanese_font(self):
        # 1.2.18: a line with kana is Japanese; one with only kanji is Japanese while Japanese is spoken
        self.app.settings.set('language', 'ja')
        self.addCleanup(self.app.settings.set, 'language', 'en')
        self.newer.write_text('[13:00:00] コーヒーは五百円です。\n[13:00:04] 本日晴天\n[13:00:08] Welcome back.\n')
        self.window.reload()
        buffer, tag = self.window.buffer, self.window.japanese_tag
        self.assertEqual(tag.get_property('family').split(',')[:2], [JAPANESE_FAMILY, CHINESE_FAMILY])
        for word, japanese in (('コーヒー', True), ('本日', True), ('Welcome', False)):
            found = buffer.get_start_iter().forward_search(word, 0, None)
            where = found[1] if len(found) == 3 else found[0]
            self.assertEqual(where.has_tag(tag), japanese, word)
        self.app.settings.set('language', 'zh')
        self.window.reload()
        found = self.window.buffer.get_start_iter().forward_search('本日', 0, None)
        where = found[1] if len(found) == 3 else found[0]
        self.assertTrue(where.has_tag(self.window.chinese_tag), 'kanji alone follow the language spoken')
        found = self.window.buffer.get_start_iter().forward_search('コーヒー', 0, None)
        where = found[1] if len(found) == 3 else found[0]
        self.assertTrue(where.has_tag(self.window.japanese_tag), 'kana are always Japanese')

    def test_turning_history_off_says_so(self):
        self.app.settings.set('history', False)
        self.window.show_title()
        self.assertEqual(self.window.title.get_subtitle(), 'This session only')

    def test_delete_history_removes_every_kept_session(self):
        from types import SimpleNamespace as NS
        cleared, sent = [], []
        self.app.listening.worker = NS(clear=cleared.append, set_history=sent.append,
                                       snapshot=lambda fn, on_error=None: None)
        self.app.window = NS(show_text=lambda text: None)
        self.app.transcript = self.window
        self.app.listening.ready = self.app.closing = self.app.quitting.quit_requested = False
        for owner, name in ((self.app.listening, 'worker'), (self.app, 'window'), (self.app, 'transcript')):
            self.addCleanup(setattr, owner, name, None)
        self.app.delete_history()
        self.assertEqual(nc.engine.history_files(), [])
        self.assertEqual(len(cleared), 1)
        self.assertEqual(sent, [self.app.history.history_path])
        self.assertEqual(self.text(), '')


@unittest.skipIf(nc is None, SKIP)
class TranscriptFixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def setUp(self):
        self.app.settings.set('history', True)
        for _, path in nc.engine.history_files():
            path.unlink()
        folder = nc.engine.history_dir()
        folder.mkdir(parents=True, exist_ok=True)
        now = time.time()
        self.older_start, self.newer_start = now - 2 * 86400, now - 3600
        self.older = nc.engine.history_file(self.older_start, folder)
        self.newer = nc.engine.history_file(self.newer_start, folder)
        self.older.write_text('[09:00:01] Good morning everyone.\n[09:00:05] Bright and early today.\n')
        self.newer.write_text('[13:00:00] Welcome back.\n')
        self.window = transcript_window.TranscriptWindow(self.app)
        self.addCleanup(self.window.destroy)

    def tearDown(self):
        for _, path in nc.engine.history_files():  # the tests after these expect no earlier sessions
            path.unlink()

    def text(self):
        return self.window.buffer.get_text(*self.window.buffer.get_bounds(), False)

    def offset(self, mark):
        return self.window.buffer.get_iter_at_mark(mark).get_offset()

    def caret(self):
        return self.offset(self.window.buffer.get_insert())

    def toggles(self, tag):
        """Where tag starts and ends, in order."""
        offsets, where = [], self.window.buffer.get_start_iter()
        while where.forward_to_tag_toggle(tag):
            offsets.append(where.get_offset())
        return offsets

    def assert_as_a_full_search(self, word):
        """The matches, their highlights, the current one and the count are what searching the
        whole transcript again would give."""
        w = self.window
        found = [(m.start(), m.end()) for m in re.finditer(re.escape(word), self.text(), re.IGNORECASE)]
        self.assertEqual([(self.offset(a), self.offset(b)) for a, b in w.matches], found)
        self.assertEqual(self.toggles(w.match_tag), [offset for match in found for offset in match])
        self.assertEqual(self.toggles(w.current_tag), list(found[w.match]))
        self.assertEqual(w.count.get_label(), f'{w.match + 1} of {len(found)}')

    def test_new_lines_are_searched_without_searching_the_history_again(self):
        w = self.window
        w.apply('[14:05:20] A bright idea.')
        w.entry.set_text('bright')
        w.find()
        earlier = w.matches[0]  # in an earlier session
        searched, search = [], nc.Gtk.TextIter.forward_search

        def spy(where, *args):
            searched.append(where.get_offset())
            return search(where, *args)
        new_line = len(self.text())
        with patch.object(nc.Gtk.TextIter, 'forward_search', spy):
            w.apply('[14:05:20] A bright idea.\n[14:05:31] Bright lights, bright')
        self.assertIs(w.matches[0], earlier, 'the earlier matches are kept, not found again')
        self.assertEqual(min(searched), new_line, 'only the new line is searched')
        self.assert_as_a_full_search('bright')

    def test_the_current_match_stays_on_its_words_when_its_line_is_replaced(self):
        w = self.window
        w.apply('[14:05:20] Bright and')
        w.entry.set_text('bright')
        w.find()  # the newest: in this session's line, still being spoken
        self.assertEqual(w.count.get_label(), '2 of 2')
        current = self.offset(w.matches[w.match][0])
        w.apply('[14:05:20] Bright and sunny, very bright')
        self.assertEqual(w.count.get_label(), '2 of 3')
        self.assertEqual(self.offset(w.matches[w.match][0]), current)
        self.assert_as_a_full_search('bright')
        w.step(1)  # Enter
        self.assertEqual(w.count.get_label(), '3 of 3')
        self.assert_as_a_full_search('bright')
        w.step(1)
        w.step(-1)  # Shift+Enter
        w.step(-1)
        self.assertEqual(w.count.get_label(), '2 of 3')
        self.assert_as_a_full_search('bright')
        w.apply('')  # Clear: the current match went with this session
        self.assertEqual(w.count.get_label(), '1 of 1')
        self.assert_as_a_full_search('bright')

    def test_a_current_match_in_the_history_stays_highlighted_as_new_lines_arrive(self):
        w = self.window
        w.apply('[14:05:20] Bright')
        w.entry.set_text('bright')
        w.find()
        w.step(1)  # round to the first, in an earlier session
        caret = self.caret()
        w.apply('[14:05:20] Bright, bright')
        self.assertEqual(w.count.get_label(), '1 of 3')
        self.assertEqual(self.caret(), caret, 'new lines leave the caret alone')
        self.assert_as_a_full_search('bright')

    def test_a_caption_before_new_search_text_is_searched_finds_only_the_new_text(self):
        w = self.window
        w.apply('[14:05:20] A bright idea.')
        w.entry.set_text('bright')
        w.find()
        w.entry.set_text('idea')  # GTK waits a moment before it says the search changed
        w.apply('[14:05:20] A bright idea.\n[14:05:31] Another idea')
        self.assert_as_a_full_search('idea')

    def test_a_search_across_lines_still_finds_a_match_that_begins_in_a_kept_line(self):
        w = self.window
        w.apply('[14:05:20] Hello there.')
        w.entry.set_text('there.\n[14:05:26] fine')
        w.find()
        self.assertEqual(w.count.get_label(), 'No matches')
        w.apply('[14:05:20] Hello there.\n[14:05:26] Fine')
        self.assertEqual(w.count.get_label(), '1 of 1')

    def test_deleting_the_history_drops_its_matches(self):
        w = self.window
        self.app.listening.worker = NS(clear=lambda gen: None, set_history=lambda path: None,
                             snapshot=lambda fn, on_error=None: None)
        self.app.window = NS(show_text=lambda text: None)
        self.app.transcript = w
        self.app.listening.ready = self.app.closing = self.app.quitting.quit_requested = False
        for owner, name in ((self.app.listening, 'worker'), (self.app, 'window'), (self.app, 'transcript')):
            self.addCleanup(setattr, owner, name, None)
        w.apply('[14:05:20] Bright')
        w.entry.set_text('bright')
        w.find()
        self.app.delete_history()
        self.assertEqual(w.count.get_label(), 'No matches')
        self.assertEqual(w.matches, [])
        w.apply('[14:06:00] Bright again')
        self.assert_as_a_full_search('bright')
        self.assertEqual(w.count.get_label(), '1 of 1')

    def test_a_closed_window_is_freed(self):
        self.app.open_transcript()
        self.addCleanup(lambda: self.app.transcript and self.app.transcript.close())
        w = self.app.transcript
        w.apply('[14:05:20] Bright and early.')
        w.entry.set_text('bright')
        w.find()
        w.changed()  # a refresh is due
        buffer, window = w.buffer, weakref.ref(w)
        w.close()
        settle()
        self.assertIsNone(self.app.transcript)
        self.assertIsNone(w.refresh_id)
        self.assertEqual(buffer.get_char_count(), 0, 'its text is let go of at once')
        del w
        gc.collect()
        self.assertIsNone(window(), 'nothing GTK holds keeps the closed window, or the theme handler, alive')

    def test_the_text_has_a_caret_so_the_keyboard_can_select_it(self):
        w = self.window
        self.assertTrue(w.view.get_cursor_visible())
        self.assertFalse(w.view.get_editable())
        w.present()
        settle()
        w.view.grab_focus()
        w.buffer.place_cursor(w.buffer.get_start_iter())
        w.view.emit('move-cursor', nc.Gtk.MovementStep.DISPLAY_LINES, 1, True)  # Shift+Down
        selected = w.buffer.get_selection_bounds()
        self.assertTrue(selected, 'Shift+Down selects instead of scrolling')
        self.assertEqual(w.buffer.get_text(*selected, False),
                         transcript_window.session_heading(int(self.older_start)) + '\n')

    def test_find_puts_the_caret_on_the_match_it_goes_to(self):
        w = self.window
        w.apply('[14:05:20] A bright idea.')
        w.entry.set_text('bright')
        w.find()
        self.assertEqual(self.caret(), self.offset(w.matches[1][0]))
        w.step(1)
        self.assertEqual(self.caret(), self.offset(w.matches[0][0]))


@unittest.skipIf(nc is None, SKIP)
class UnreadPillTests(unittest.TestCase):
    """#24: while the reader is scrolled up, new lines arrive out of sight, and a deaf reader cannot hear
    that someone has started talking again. A "3 new lines" button with a down arrow counts them; it never moves the
    view, and goes when the reader reaches the end or clicks it."""

    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def setUp(self):
        self.app.settings.set('history', False)
        self.window = transcript_window.TranscriptWindow(self.app)
        self.addCleanup(self.window.destroy)
        self.window.set_default_size(680, 400)
        self.window.present()
        settle()

    def lines(self, n, last='Line'):
        return '\n'.join(f'[14:{i // 60:02d}:{i % 60:02d}] {last if i == n - 1 else "Line"} {i}' for i in range(n))

    def scrolled_up(self):
        w = self.window
        w.apply(self.lines(80))
        settle()
        w.scroll_to_end()
        settle()
        adjustment = w.scroller.get_vadjustment()
        adjustment.set_value(0)
        settle()
        self.assertFalse(w.at_end(), 'the test needs more lines than the window shows')
        return adjustment

    def test_no_pill_while_the_view_follows_the_end(self):
        w = self.window
        w.apply(self.lines(80))
        settle()
        w.scroll_to_end()
        settle()
        w.apply(self.lines(82))
        settle()
        self.assertFalse(w.pill.get_visible())

    def test_lines_arriving_out_of_sight_are_counted_and_the_view_stays_put(self):
        w = self.window
        adjustment = self.scrolled_up()
        w.apply(self.lines(81))
        settle()
        self.assertTrue(w.pill.get_visible())
        self.assertEqual(w.pill_content.get_label(), '1 new line')
        w.apply(self.lines(83))
        settle()
        self.assertEqual(w.pill_content.get_label(), '3 new lines')
        w.apply(self.lines(83, last='Changed'))  # the newest line was refined: not a new line
        settle()
        self.assertEqual(w.pill_content.get_label(), '3 new lines')
        self.assertEqual(adjustment.get_value(), 0, 'the place being read does not move')
        self.assertFalse(w.pill.has_focus(), 'the pill does not take the focus')

    def test_clicking_the_pill_goes_to_the_end_and_it_goes(self):
        w = self.window
        self.scrolled_up()
        w.apply(self.lines(82))
        settle()
        w.pill.emit('clicked')
        settle()
        self.assertFalse(w.pill.get_visible())
        self.assertTrue(w.at_end())

    def test_scrolling_back_to_the_end_clears_it(self):
        w = self.window
        adjustment = self.scrolled_up()
        w.apply(self.lines(82))
        settle()
        adjustment.set_value(adjustment.get_upper() - adjustment.get_page_size())
        settle()
        self.assertFalse(w.pill.get_visible())
        self.assertEqual(w.unread, 0)

    def context(self, name):
        """The accessibility context GTK would give the window, by the name of its type (None: none)."""
        return name and NS(__gtype__=NS(name=name))

    def test_it_is_announced_only_where_gtk_can_speak(self):
        """GTK's announce() crashes the program on the context it falls back on when no accessibility bus is
        there (30 Dec 2026), or one is installed but cannot start (31 Dec): only contexts known to work speak."""
        w = self.window
        for name, said in ((None, 0), ('GtkTestATContext', 0), ('GtkSomeNewContext', 0),
                           ('GtkAtSpiContext', 1), ('GtkAccessKitContext', 1)):
            heard = []
            with patch.object(type(w), 'get_at_context', lambda self, name=name: UnreadPillTests.context(self, name)), \
                    patch.object(type(w), 'announce', lambda self, text, priority, heard=heard: heard.append(text),
                                 create=True):
                w.clear_unread()
                self.scrolled_up()
                w.apply(self.lines(82))
                settle()
                self.assertTrue(w.pill.get_visible())
                self.assertEqual(len(heard), said, name)
            w.apply('')
            settle()

    @unittest.skipUnless(shutil.which('dbus-run-session'), 'dbus-run-session is not installed')
    def test_the_app_survives_where_the_accessibility_bus_cannot_start(self):
        """org.a11y.Bus is installed, but its service fails: 1.2.38 took that for a bus and the first new line
        while scrolled up ended the program (a segmentation fault), so this runs in a process of its own."""
        folder = tempfile.mkdtemp(prefix='nc-bus-', dir='/tmp')  # a socket's path must be short; $TMPDIR may not be
        self.addCleanup(shutil.rmtree, folder, True)
        with open(os.path.join(folder, 'org.a11y.Bus.service'), 'w') as f:
            f.write(f"[D-BUS Service]\nName=org.a11y.Bus\nExec={shutil.which('false')}\n")
        with open(os.path.join(folder, 'bus.conf'), 'w') as f:
            f.write(f"""<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <listen>unix:tmpdir={folder}</listen>
  <servicedir>{folder}</servicedir>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
""")
        env = {name: value for name, value in os.environ.items() if name not in ('AT_SPI_BUS_ADDRESS', 'GTK_A11Y')}
        session = ['dbus-run-session', f'--config-file={folder}/bus.conf', '--']
        bus = subprocess.run([*session, 'true'], env=env, capture_output=True, text=True, timeout=30)
        if bus.returncode:
            self.skipTest(f'a private D-Bus cannot start here: {bus.stderr.strip()}')
        child = subprocess.run([*session, sys.executable, os.path.abspath(__file__), 'UnreadPillTests.'
                                'test_lines_arriving_out_of_sight_are_counted_and_the_view_stays_put'],
                               env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(child.returncode, 0, child.stdout + child.stderr)
        self.assertIn('Ran 1 test', child.stderr)

    def test_the_text_has_the_keyboard_after_the_pill_is_pressed(self):
        """GTK gave the focus of the hidden pill to the Find button, and the caret stayed at the old place, so
        the next arrow key left the newest line again."""
        w = self.window
        self.scrolled_up()
        w.buffer.place_cursor(w.buffer.get_start_iter())
        w.apply(self.lines(82))
        settle()
        w.pill.grab_focus()
        self.assertIs(w.get_focus(), w.pill)
        w.pill.emit('clicked')
        settle()
        self.assertIs(w.get_focus(), w.view)
        caret = w.buffer.get_iter_at_mark(w.buffer.get_insert())
        end = caret.copy()
        end.forward_to_line_end()
        self.assertEqual(w.buffer.get_text(caret, end, False), '[14:01:21] Line 81', 'the caret is at the newest line')
        for lines in (1, -1, -1):  # Down, Up, Up
            w.view.emit('move-cursor', nc.Gtk.MovementStep.DISPLAY_LINES, lines, False)
            settle()
            self.assertTrue(w.at_end())

    def test_scrolling_to_the_end_leaves_the_caret_and_keeps_the_keyboard_in_the_text(self):
        w = self.window
        adjustment = self.scrolled_up()
        w.buffer.place_cursor(w.buffer.get_iter_at_line(3)[1])
        w.apply(self.lines(82))
        settle()
        w.pill.grab_focus()
        adjustment.set_value(adjustment.get_upper() - adjustment.get_page_size())
        settle()
        self.assertFalse(w.pill.get_visible())
        self.assertIs(w.get_focus(), w.view)
        self.assertEqual(w.buffer.get_iter_at_mark(w.buffer.get_insert()).get_line(), 3)

    def count(self, text):
        """The pill's words once the session's lines are text (None: no pill)."""
        self.window.apply(text)
        settle()
        return self.window.pill_content.get_label() if self.window.pill.get_visible() else None

    def test_a_line_that_comes_and_goes_leaves_no_wrong_number(self):
        self.scrolled_up()
        for n, pill in ((81, '1 new line'), (80, None), (81, '1 new line'), (80, None), (81, '1 new line'),
                        (83, '3 new lines'), (82, '2 new lines')):
            self.assertEqual(self.count(self.lines(n)), pill)
            self.assertGreaterEqual(self.window.unread, 0)

    def test_a_line_already_read_is_not_new_when_it_goes_and_comes_back(self):
        self.scrolled_up()
        self.assertIsNone(self.count(self.lines(79)))
        self.assertEqual(self.window.unread, 0)
        self.assertIsNone(self.count(self.lines(80)))
        self.assertEqual(self.count(self.lines(81)), '1 new line')

    def test_a_line_that_comes_and_goes_is_not_announced_each_time(self):
        w, heard = self.window, []
        self.scrolled_up()
        with patch.object(w, 'can_announce', lambda: True), \
                patch.object(type(w), 'announce', lambda self, text, priority: heard.append(text), create=True):
            for n in (81, 80, 81, 80, 81):
                self.count(self.lines(n))
        self.assertEqual(heard, ['1 new line below'])

    def test_clearing_the_session_clears_it(self):
        w = self.window
        self.scrolled_up()
        w.apply(self.lines(82))
        settle()
        w.apply('')
        settle()
        self.assertFalse(w.pill.get_visible())


@unittest.skipIf(nc is None, SKIP)
class PillOnOpenTests(unittest.TestCase):
    """Opened over a long history, the transcript goes to the end and stays there: the first lines of
    this session are no "new lines". 1.2.37 showed "1 new line" as it opened (seen on the desktop, 30 Dec
    2026), as the line came in before the view had reached the end of the history."""

    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def setUp(self):
        self.app.settings.set('history', True)
        for _, path in nc.engine.history_files():
            path.unlink()
        folder = nc.engine.history_dir()
        folder.mkdir(parents=True, exist_ok=True)
        nc.engine.history_file(time.time() - 3600, folder).write_text(''.join(
            f'[21:{i // 60:02d}:{i % 60:02d}] An earlier line, long enough to wrap in a narrow window, {i}.\n'
            for i in range(400)))
        self.addCleanup(self.forget_history)

    def forget_history(self):
        for _, path in nc.engine.history_files():  # the tests after these expect no earlier sessions
            path.unlink()

    def test_lines_said_before_it_was_opened_are_not_new_however_late_they_come(self):
        """The worker is busy, loading another language: its first answer comes once the reader has scrolled up."""
        asked = []
        with patch.object(self.app.listening, 'worker', NS(snapshot=asked.append)):
            w = transcript_window.TranscriptWindow(self.app)
            self.addCleanup(w.destroy)
            w.set_default_size(680, 400)
            w.present()
            settle()
        self.assertTrue(w.at_end())
        w.scroller.get_vadjustment().set_value(100)
        settle()
        session = [f'[22:40:{i:02d}] Line {i}' for i in range(50)]
        asked[0]('\n'.join(session))
        settle()
        self.assertFalse(w.pill.get_visible(), w.pill_content.get_label())
        w.apply('\n'.join([*session, '[22:41:00] And the next line.']))
        settle()
        self.assertEqual(w.pill_content.get_label(), '1 new line')

    def test_clear_and_then_speech_before_the_next_refresh_counts_from_the_clear(self):
        w = self.opened(None)
        w.scroller.get_vadjustment().set_value(100)  # reading an earlier session
        settle()
        for text, pill in (('[22:40:01] [Music]\n[22:40:05] One\n[22:40:09] Two\n[22:40:12] Three', '3 new lines'),
                           ('[22:41:00] Hello', '1 new line'),
                           ('[22:41:00] Hello there.\n[22:41:04] And more', '2 new lines')):
            w.apply(text)
            settle()
            self.assertEqual(w.pill_content.get_label(), pill)

    def test_the_first_line_of_all_is_new_to_a_reader_of_an_earlier_session(self):
        asked = []
        with patch.object(self.app.listening, 'worker', NS(snapshot=asked.append)):
            w = transcript_window.TranscriptWindow(self.app)
            self.addCleanup(w.destroy)
            w.set_default_size(680, 400)
            w.present()
            settle()
        w.scroller.get_vadjustment().set_value(100)
        settle()
        asked[0]('')  # nothing said yet
        w.apply('[22:40:01] Hello')
        settle()
        self.assertTrue(w.pill.get_visible())
        self.assertEqual(w.pill_content.get_label(), '1 new line')

    def opened(self, delay):
        """Open the transcript as the app does; the worker answers its first snapshot with one line after
        delay ms (None: at once, as it is asked)."""
        def snapshot(apply):
            if delay is None:
                apply('[22:40:01] [Music]')
            else:
                nc.GLib.timeout_add(delay, lambda: apply('[22:40:01] [Music]') and False)

        with patch.object(self.app.listening, 'worker', NS(snapshot=snapshot)):
            w = transcript_window.TranscriptWindow(self.app)
            self.addCleanup(w.destroy)
            w.set_default_size(680, 400)
            w.present()
            settle(0.5)  # longer than the longest delay
        return w

    def test_the_first_line_of_this_session_is_not_a_new_line(self):
        for delay in (None, 0, 10, 50, 150, 400):
            w = self.opened(delay)
            self.assertIn('[Music]', w.buffer.get_text(*w.buffer.get_bounds(), False))
            self.assertFalse(w.pill.get_visible(), f'answered after {delay} ms')
            self.assertTrue(w.at_end(), f'answered after {delay} ms')
            w.destroy()

    def test_many_lines_that_come_in_late_are_followed_with_no_history_kept(self):
        """The text has no height until its first line, and GTK moves the view to and fro in it as the window
        opens: that is not the reader scrolling up."""
        self.app.settings.set('history', False)
        self.forget_history()
        lines = [f'[22:{40 + i // 60}:{i % 60:02d}] Line {i}' for i in range(81)]
        for delay in (0, 0.01, 0.03, 0.1, 0.5):
            asked = []
            with patch.object(self.app.listening, 'worker', NS(snapshot=asked.append)):
                w = transcript_window.TranscriptWindow(self.app)
                self.addCleanup(w.destroy)
                w.set_default_size(680, 400)
                w.present()
                settle(delay)
            asked[0]('\n'.join(lines[:80]))
            settle()
            self.assertTrue(w.at_end(), f'answered after {delay} s')
            w.apply('\n'.join(lines))
            settle()
            self.assertTrue(w.at_end(), f'answered after {delay} s')
            self.assertFalse(w.pill.get_visible(), f'answered after {delay} s')
            w.destroy()

    def test_the_view_stays_at_the_end_as_the_window_is_resized(self):
        """A desktop gives the window its size after it opens, and the text wraps again: the end moves
        down past the view, but the view was following it, so it goes with it."""
        for width, height in ((420, 400), (680, 260), (360, 600)):
            w = self.opened(None)
            w.set_default_size(width, height)
            settle(0.1)
            self.assertTrue(w.at_end(), f'resized to {width}x{height}')
            w.apply('[22:40:01] [Music]\n[22:40:09] And the next line.')
            settle()
            self.assertFalse(w.pill.get_visible(), f'resized to {width}x{height}')
            w.destroy()

    def test_a_reader_scrolled_up_stays_put_as_the_window_is_resized(self):
        w = self.opened(None)
        adjustment = w.scroller.get_vadjustment()
        adjustment.set_value(adjustment.get_upper() / 2)
        settle()
        w.set_default_size(420, 400)
        settle(0.1)
        self.assertFalse(w.at_end(), 'the reader is still up in the history')
        w.apply('[22:40:01] [Music]\n[22:40:09] And the next line.')
        settle()
        self.assertEqual(w.pill_content.get_label(), '1 new line')


@unittest.skipIf(nc is None, SKIP)
class LongHistoryTests(unittest.TestCase):
    """GTK lays a long text out part by part, and moves the view itself as it does: GTK 4.14 (Ubuntu 24.04 and the
    AppImage) not even to the same line each time. A view nobody scrolled follows the end all the same."""

    LINES = 6000

    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def setUp(self):
        self.app.settings.set('history', True)
        self.forget_history()
        folder = nc.engine.history_dir()
        folder.mkdir(parents=True, exist_ok=True)
        nc.engine.history_file(time.time() - 3600, folder).write_text(''.join(
            f'[21:{i // 60 % 60:02d}:{i % 60:02d}] An earlier line, long enough to wrap in a narrow window, {i}.\n'
            for i in range(self.LINES)))
        self.addCleanup(self.forget_history)
        self.window = transcript_window.TranscriptWindow(self.app)
        self.addCleanup(self.window.destroy)
        self.window.set_default_size(680, 400)
        self.window.present()
        settle(0.1)
        self.window.apply('[22:40:01] Hello')
        settle(0.1)

    def forget_history(self):
        for _, path in nc.engine.history_files():  # the tests after these expect no earlier sessions
            path.unlink()

    def resize(self, width, height=400):
        """Ask for a window size, and return as GTK begins to lay the text out for it."""
        begun = []
        adjustment = self.window.scroller.get_vadjustment()
        handler = adjustment.connect('changed', lambda a: begun.append(a))
        self.window.set_default_size(width, height)
        end = time.monotonic() + 5
        while not begun and time.monotonic() < end:
            nc.GLib.MainContext.default().iteration(True)
        adjustment.disconnect(handler)
        self.assertTrue(begun, 'the window never changed size')

    def test_a_view_nobody_scrolled_ends_at_the_end_however_the_window_is_resized(self):
        w = self.window
        for i, (width, height) in enumerate(((420, 400), (680, 640), (900, 300), (500, 700), (980, 560), (390, 420))):
            self.resize(width, height)
            w.apply('\n'.join(f'[22:40:{n:02d}] Hello, and a few more words so that this one wraps too'
                              for n in range(i + 2)))
            settle(0.1)
            self.assertTrue(w.at_end(), f'{width}x{height}')
            self.assertFalse(w.pill.get_visible(), f'{width}x{height}')

    def test_a_view_nobody_scrolled_ends_at_the_end_however_large_the_text_is(self):
        w, settings = self.window, nc.Gtk.Settings.get_default()
        self.addCleanup(settings.reset_property, 'gtk-font-name')
        for i, font in enumerate(('Sans 16', 'Sans 10', 'Sans 20', 'Sans 8')):
            settings.set_property('gtk-font-name', font)
            settle(0.1)
            w.apply('\n'.join(f'[22:40:{n:02d}] Hello, and a few more words' for n in range(i + 2)))
            settle(0.1)
            self.assertTrue(w.at_end(), font)
            self.assertFalse(w.pill.get_visible(), font)

    def test_a_reader_who_scrolls_up_between_two_parts_of_the_layout_stays_there(self):
        """1.2.38 looked at where the view was only once the whole text was laid out, and took them back."""
        w = self.window
        adjustment = w.scroller.get_vadjustment()
        w.relaid()  # one part is done
        nc.GLib.idle_add(lambda: adjustment.set_value(adjustment.get_value() - 300) or False,
                         priority=nc.GLib.PRIORITY_HIGH_IDLE + 25)  # as GtkTextView would go on to the next one
        settle(0.1)
        self.assertFalse(w.at_end())
        self.assertFalse(w.following)


@unittest.skipIf(nc is None, SKIP)
class ClosingTests(unittest.TestCase):
    """Closing the transcript ended NowCaption's Flatpak on GNOME, Cinnamon and Zorin (1.2.38 and 1.2.39, GNOME
    runtime 51): GTK 4.24 told IBus's input method where the caret was in a window that had just gone."""

    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def setUp(self):
        self.app.open_transcript()
        self.addCleanup(lambda: self.app.transcript and self.app.transcript.close())
        self.window = self.app.transcript
        self.window.apply('\n'.join(f'[14:05:{n:02}] Line {n}.' for n in range(40)))
        settle()

    def test_no_input_method_hears_of_a_window_that_has_gone(self):
        """With the keyboard in the text it was GTK's own doing, whatever NowCaption did; with it in Find, or
        anywhere else, it came of emptying the text after the window had closed. Before GTK 4.23 neither happened."""
        for place in ('view', 'entry'):
            with self.subTest(keyboard=place):
                self.app.open_transcript()
                w = self.app.transcript  # held until the end of the test, as an open one is until Python lets go of it
                w.apply('\n'.join(f'[14:05:{n:02}] Line {n}.' for n in range(40)))
                settle()
                with watching_input() as watching:
                    w.search.set_search_mode(place == 'entry')
                    getattr(w, place).grab_focus()
                    settle()
                    watching.without_surface.clear()
                    w.close()
                    settle(0.2)
                    self.assertEqual(watching.without_surface, [], 'IBus ends the program at the first of these')

    def test_closed_at_once_no_input_method_looks_for_it_later(self):
        """IBus's answers a moment after Find's text is made. Closed within about 5 ms of opening, the window had
        gone by then, and that ended the program too."""
        self.window.close()
        self.app.open_transcript()
        w = self.app.transcript
        with watching_input() as watching:
            w.close()
            settle(0.2)
        self.assertEqual(watching.without_surface, [])

    def test_find_has_the_desktops_input_method_until_the_window_closes(self):
        text = self.window.entry.get_delegate()
        self.assertIsNone(text.get_property('im-module'), 'it is typed in')
        self.window.close()
        self.assertEqual(text.get_property('im-module'), 'gtk-im-context-simple')

    def test_the_text_has_no_use_for_an_input_method(self):
        self.assertEqual(self.window.view.get_property('im-module'), 'gtk-im-context-simple')
        self.assertFalse(self.window.view.get_editable(), 'if it can be typed in, it needs one')

    def test_nothing_touches_the_text_once_the_window_has_gone(self):
        w, going, late = self.window, [], []
        w.connect('unrealize', lambda *a: going.append((w.buffer.get_char_count(), w.view.get_buffer() is w.buffer)))
        w.changed()  # a refresh is due
        w.relaid()  # and a look at where the view is
        w.follow_soon()
        w.close()
        self.assertEqual(going, [(0, False)], 'the text was let go of while the window was still whole')
        for buffer in (w.buffer, w.view.get_buffer()):
            buffer.connect('changed', lambda b: late.append('changed'))
            buffer.connect('mark-set', lambda b, where, mark: late.append('mark-set'))
        w.scroller.get_vadjustment().connect('value-changed', lambda a: late.append('scrolled'))
        settle(0.2)
        self.assertEqual(late, [])

    def test_it_can_be_closed_as_soon_as_it_opens(self):
        self.window.close()
        self.app.open_transcript()
        w = self.app.transcript
        with patch.object(type(w.view), 'scroll_to_mark') as scroll:  # the text's end is no longer in this view
            w.close()
            settle()
        scroll.assert_not_called()

    def test_what_it_showed_is_in_the_history_before_it_closes(self):
        words, block = [' one', ' two', ' three'], np.full(640, 1000, dtype=np.int16).tobytes()
        worker = nc.engine.RecognitionWorker(
            lambda kind, value: kind == 'snapshot' and nc.GLib.idle_add(lambda: value[0](value[1]) and False),
            load=lambda: (StrippedRecognizer(words), FakePunct()))
        path = nc.engine.history_file(self.app.started)
        self.addCleanup(path.unlink, True)
        self.addCleanup(setattr, self.app.listening, 'worker', self.app.listening.worker)
        self.addCleanup(worker.join, 3)
        self.addCleanup(worker.stop)
        self.app.listening.worker = worker
        worker.set_history(path)
        worker.start()
        worker.set_source(1)
        end = time.monotonic() + 10
        for _ in words:
            for sound in [block] + [bytes(1280)] * 22:  # a word, and a pause: the line is finished
                worker.feed(1, sound)
                while worker.backlog and time.monotonic() < end:
                    time.sleep(0.001)
        self.window.refresh()
        while len(self.window.block) != 4 and time.monotonic() < end:
            settle()
        self.assertEqual(len(self.window.block), 4, 'a heading and three lines')
        kept = []
        self.window.connect('close-request', lambda w: kept.append(path.read_text().splitlines()) and False)
        shown = self.window.block[1:]
        self.window.close()
        self.assertEqual(kept, [shown])


@unittest.skipIf(nc is None, SKIP)
class TranscriptScreenTests(unittest.TestCase):
    """The transcript window opened 720 px tall, which is taller than the space a 1280x720 laptop
    screen leaves under GNOME's top bar, so its bottom ran off the screen. It must fit there, and
    open as before on a bigger screen."""

    TOP_BAR = 32  # GNOME's top bar, above the windows

    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def asked_on(self, width, height):
        """The height the transcript asks the desktop for on a width x height screen, read
        before GTK fits it to the test display's own screen as it shows it."""
        with screen_size(width, height):
            window = transcript_window.TranscriptWindow(self.app)
            self.addCleanup(window.destroy)
            window.realize()
            return window.get_default_size().height

    def test_it_fits_a_laptop_screen(self):
        self.assertLessEqual(self.asked_on(1280, 720), 720 - self.TOP_BAR)

    def test_on_a_bigger_screen_it_opens_as_before(self):
        self.assertEqual(self.asked_on(1920, 1080), 720)


def menu_items(model):
    """A menu's items as (label, action, target, submenu items), sections opened out, each
    labelled section as ('section', label)."""
    def value(i, name):
        v = model.get_item_attribute_value(i, name, None)
        return v and v.unpack()
    items = []
    for i in range(model.get_n_items()):
        section = model.get_item_link(i, nc.Gio.MENU_LINK_SECTION)
        if section is not None:
            items += ([('section', value(i, 'label'))] if value(i, 'label') else []) + menu_items(section)
            continue
        submenu = model.get_item_link(i, nc.Gio.MENU_LINK_SUBMENU)
        items.append((value(i, 'label'), value(i, 'action'), value(i, 'target'), submenu and menu_items(submenu)))
    return items


@unittest.skipIf(nc is None, SKIP)
class SaveMenuTests(unittest.TestCase):
    """Save offers the transcript as text, or a session as subtitles (SubRip or WebVTT): this one,
    and any earlier one still kept."""

    @classmethod
    def setUpClass(cls):
        cls.app = shared_app()

    def setUp(self):
        self.app.settings.set('history', True)
        for _, path in nc.engine.history_files():
            path.unlink()
        folder = nc.engine.history_dir()
        folder.mkdir(parents=True, exist_ok=True)
        now = time.time()
        nc.engine.history_file(now - 2 * 86400, folder).write_text('[09:00:01] Good morning everyone.\n')
        nc.engine.history_file(now - 3600, folder).write_text('[13:00:00] Welcome back.\n')
        self.older, self.newer = [started for started, _ in nc.engine.history_files()]
        self.window = transcript_window.TranscriptWindow(self.app)
        self.addCleanup(self.window.destroy)
        self.saved = []
        for name in ('save_transcript', 'save_subtitles'):
            patcher = patch.object(self.app, name, lambda *args, name=name: self.saved.append((name, *args)))
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        for _, path in nc.engine.history_files():  # the tests after these expect no earlier sessions
            path.unlink()

    def test_save_offers_text_then_subtitles_of_this_session_or_an_earlier_one(self):
        heading = transcript_window.session_heading

        def sessions(kind):
            return [('This session', 'transcript.save-subtitles', kind, None),
                    ('section', 'Earlier sessions'),
                    (heading(self.newer), 'transcript.save-earlier-subtitles', (kind, self.newer), None),
                    (heading(self.older), 'transcript.save-earlier-subtitles', (kind, self.older), None)]
        self.assertEqual(menu_items(self.window.save_menu),
                         [('Text…', 'transcript.save-text', None, None),
                          ('Subtitle file (SRT)', None, None, sessions('srt')),
                          ('Subtitle file (WebVTT)', None, None, sessions('vtt'))])

    def test_with_no_earlier_sessions_each_kind_saves_this_session_at_once(self):
        for _, path in nc.engine.history_files():
            path.unlink()
        self.window.reload()
        self.assertEqual(menu_items(self.window.save_menu),
                         [('Text…', 'transcript.save-text', None, None),
                          ('Subtitle file (SRT)…', 'transcript.save-subtitles', 'srt', None),
                          ('Subtitle file (WebVTT)…', 'transcript.save-subtitles', 'vtt', None)])

    def test_the_save_button_opens_this_menu(self):
        buttons = []
        stack = [self.window.get_content()]
        while stack:
            widget = stack.pop()
            if isinstance(widget, nc.Gtk.MenuButton):
                buttons.append(widget)
            child = widget.get_first_child()
            while child:
                stack.append(child)
                child = child.get_next_sibling()
        [save] = [b for b in buttons if b.get_icon_name() == 'document-save-symbolic']
        self.assertIs(save.get_menu_model(), self.window.save_menu)
        self.assertEqual(save.get_tooltip_text(), 'Save…')

    def test_this_sessions_subtitles_can_be_saved_once_it_has_a_line(self):
        w = self.window
        self.assertFalse(w.actions.lookup_action('save-subtitles').get_enabled(), 'nothing to save yet')
        self.assertTrue(w.actions.lookup_action('save-earlier-subtitles').get_enabled())
        self.assertTrue(w.actions.lookup_action('save-text').get_enabled())
        w.apply('[14:05:20] Hello there.')
        self.assertTrue(w.actions.lookup_action('save-subtitles').get_enabled())
        w.apply('')  # Clear this session
        self.assertFalse(w.actions.lookup_action('save-subtitles').get_enabled())

    def test_each_choice_asks_the_app_to_save_it(self):
        w = self.window
        w.apply('[14:05:20] Hello there.')
        w.activate_action('transcript.save-text', None)
        w.activate_action('transcript.save-subtitles', nc.GLib.Variant('s', 'srt'))
        w.activate_action('transcript.save-subtitles', nc.GLib.Variant('s', 'vtt'))
        w.activate_action('transcript.save-earlier-subtitles', nc.GLib.Variant('(sd)', ('vtt', self.older)))
        self.assertEqual(self.saved, [('save_transcript',), ('save_subtitles', 'srt'), ('save_subtitles', 'vtt'),
                                      ('save_subtitles', 'vtt', self.older)])


if __name__ == '__main__':
    unittest.main(verbosity=2)
