#!/usr/bin/env python3
"""Two apps captioned at once, from More options to the capture: off by default, the choices that turn
it on, what the caption box says while the apps are quiet, and one source left exactly as it was.
The real application on the test display, with a stand-in worker, capture and sound server.
"""
import os
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine
from support.windows import SKIP, nc, shared_app

if nc:  # GTK and a display are there
    from nowcaption import settings
    from nowcaption.ui import caption_window
    from nowcaption.ui.options import captions

KEYS = {'two-apps': 'two_apps', 'second-app': 'second_app', 'source-app': 'source_app', 'source': 'source'}


def find(widget, kind):
    """widget's descendants of type kind, depth first."""
    child = widget.get_first_child()
    while child:
        if isinstance(child, kind):
            yield child
        yield from find(child, kind)
        child = child.get_next_sibling()


class TwoAppsCase(unittest.TestCase):
    """The application listening, as far as the worker and the capture, which only note what they are asked."""

    def setUp(self):
        self.app = shared_app()
        self.window = self.app.window = caption_window.CaptionWindow(self.app)
        self.listening = self.app.listening
        self.worker, self.capture = Mock(), Mock()
        for name, value in (('worker', self.worker), ('capture', self.capture), ('ready', True), ('apps', None),
                            ('named', set())):
            patcher = patch.object(self.listening, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self.put_back)

    def put_back(self):
        for name, key in KEYS.items():
            self.app.lookup_action(name).change_state(nc.GLib.Variant('s', str(settings.DEFAULTS[key])))
            self.app.settings.set(key, settings.DEFAULTS[key])
        self.window.disconnect_monitors()
        self.window.destroy()
        self.app.window = None

    def choose(self, **choices):
        """What More options' Apply does with these choices."""
        for name, value in choices.items():
            self.app.lookup_action(name.replace('_', '-')).activate(nc.GLib.Variant('s', value))

    def two(self):
        self.choose(second_app='firefox', two_apps='True', source_app='Discord', source='app')


@unittest.skipIf(nc is None, SKIP)
class ListeningTests(TwoAppsCase):
    def test_it_is_off_by_default(self):
        self.assertEqual((settings.DEFAULTS['two_apps'], settings.DEFAULTS['second_app']), (False, ''))
        self.assertEqual(self.app.lookup_action('two-apps').get_state().get_string(), 'False')

    def test_one_source_asks_the_worker_and_the_capture_for_what_it_always_did(self):
        gen = self.listening.source_gen
        self.choose(source='mic')
        self.choose(source_app='Discord', source='app')
        self.assertEqual(self.worker.mock_calls, [call.set_source(gen + 1), call.set_source(gen + 2)])
        self.assertEqual(self.capture.mock_calls, [call.start(engine.MICROPHONE, gen + 1),
                                                   call.start('app:Discord', gen + 2)])
        self.assertIsNone(self.window.lanes)

    def test_two_apps_are_listened_to_together(self):
        self.two()
        gen = self.listening.source_gen
        self.assertEqual(self.worker.mock_calls, [call.set_lanes(('Discord', 'firefox'), ('Discord', 'Firefox')),
                                                  call.set_source(gen)])  # the lanes begin with the source
        self.assertEqual(self.capture.mock_calls, [call.start('app:Discord', gen, 'app:firefox')])
        self.assertEqual(self.window.lanes.names, ('Discord', 'Firefox'))
        self.assertEqual(self.window.status, 'Listening to Discord and Firefox…')

    def test_captions_reach_their_lanes_and_late_ones_are_let_go(self):
        self.two()
        gen = self.listening.ui_gen
        self.listening.on_worker('caption', (gen, 'the old source'))
        self.assertEqual(self.window.text, '')
        self.listening.on_worker('lanes', (gen, ('Hang on.', 'Go now.')))
        self.assertEqual(self.window.lanes.shown, ['Hang on.', 'Go now.'])
        self.listening.on_worker('lanes', (gen - 1, ('Before Clear.', '')))
        self.assertEqual(self.window.lanes.shown, ['Hang on.', 'Go now.'])
        self.choose(two_apps='False')
        self.listening.on_worker('lanes', (gen, ('Late.', '')))
        self.assertEqual((self.window.text, self.window.lanes), ('', None))
        self.listening.on_worker('caption', (gen, 'One again.'))
        self.assertEqual(self.window.text, 'One again.')

    def test_turned_off_or_another_source_goes_back_to_one(self):
        for back in ({'two_apps': 'False'}, {'source': 'desktop'}, {'source_app': 'Firefox'}):
            with self.subTest(back):
                self.two()
                self.assertIsNotNone(self.window.lanes)
                self.worker.reset_mock()
                self.choose(**back)
                self.assertEqual(self.worker.mock_calls, [call.set_lanes(None, ()),
                                                          call.set_source(self.listening.source_gen)])
                self.assertEqual(len(self.capture.mock_calls[-1].args), 2)
                self.assertIsNone(self.window.lanes)

    def test_pause_and_restart_keep_the_lanes(self):
        self.two()
        self.worker.reset_mock()
        self.listening.set_paused(True)
        self.listening.set_paused(False)
        self.listening.restart_listening()
        self.assertEqual({c[0] for c in self.worker.mock_calls}, {'set_source'})
        self.assertEqual(self.capture.mock_calls[-1].args[2:], ('app:firefox',))
        self.assertIsNotNone(self.window.lanes)

    def test_a_source_given_in_the_environment_is_the_only_one(self):
        with patch.dict(os.environ, NOWCAPTION_SOURCE='app:mpv'):
            self.two()
        self.assertEqual(self.capture.mock_calls, [call.start('app:mpv', self.listening.source_gen)])
        self.assertIsNone(self.window.lanes)

    def test_it_says_it_is_waiting_only_while_neither_app_plays(self):
        self.two()
        gen, says = self.listening.source_gen, lambda: self.window.failures.get('waiting')
        self.listening.lane_playing(gen, False, 'Discord', 0)
        self.assertIsNone(says())  # the other one has not said yet
        self.listening.lane_playing(gen, False, 'Firefox', 1)
        self.assertEqual(says(), 'Waiting for Discord or Firefox to play sound…')
        self.listening.lane_playing(gen, True, 'Firefox', 1)
        self.assertIsNone(says())
        self.assertEqual(self.window.status, 'Listening to Discord and Firefox…')
        self.listening.lane_playing(gen - 1, False, 'Firefox', 1)
        self.assertIsNone(says())

    def test_the_name_an_apps_sound_gives_is_used_everywhere(self):
        self.two()
        self.listening.lane_playing(self.listening.source_gen, True, 'Mozilla Firefox', 1)
        self.worker.name_lanes.assert_called_once_with(('Discord', 'Mozilla Firefox'))
        self.assertEqual(self.window.lanes.names, ('Discord', 'Mozilla Firefox'))

    def test_saved_subtitles_know_every_name_the_apps_had_in_the_session(self):
        self.two()
        self.listening.lane_playing(self.listening.source_gen, True, 'Mozilla Firefox', 1)
        self.choose(two_apps='False')
        saving, saved = self.app.saving, []
        start = saving.session_start()[0]
        with patch.object(saving, 'ask_where', lambda title, name, what, then: then(Mock())), \
                patch.object(saving, 'write_file', lambda f, data, **kwargs: saved.append(data.decode())):
            saving.save_subtitles('vtt')
            self.worker.snapshot.call_args.args[0](
                [(start + 5 * n, line) for n, line in enumerate(
                    ('Discord: Hang on.', 'Firefox: Go now.', 'Mozilla Firefox: Quick.', 'Note: one again.'), 1)])
        self.assertEqual([cue.splitlines()[2] for cue in saved[0].strip().split('\n\n')[2:]],
                         ['<v Discord>Discord: Hang on.</v>', '<v Firefox>Firefox: Go now.</v>',
                          '<v Mozilla Firefox>Mozilla Firefox: Quick.</v>', 'Note: one again.'])


@unittest.skipIf(nc is None, SKIP)
class OptionTests(TwoAppsCase):
    """The switch in More options, under One app, with why it starts off beside it."""

    def setUp(self):
        super().setUp()
        self.found = [engine.App('Discord', 'Discord', ('discord',), True),
                      engine.App('firefox', 'Firefox', ('firefox',), False)]
        for name, value in (('playing_apps', lambda: self.found), ('sound_model_dir', lambda: Path('/sound-model'))):
            patcher = patch.object(engine, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.open()

    def open(self):
        self.app.open_options()
        self.options = self.app.options
        self.page = self.options.pages['captions']
        self.addCleanup(lambda: self.app.options and self.app.options.close())

    def pick(self, name, value):
        self.options.chosen.lookup_action(name).activate(nc.GLib.Variant('s', value))

    def second(self):
        return [row.get_title() for row in self.page.second_rows]

    def groups(self):
        return [g.get_title() for g in find(self.page, nc.Adw.PreferencesGroup) if g.get_visible()]

    def test_the_switch_shows_with_one_app_and_says_what_it_helps_and_costs(self):
        self.assertIsNone(self.page.second)
        self.pick('source', 'app')
        self.assertEqual(self.groups(), ['Listen to', 'App', 'Second app', 'Sounds', ''])
        row = self.page.two_row
        self.assertFalse(row.get_active())
        self.assertEqual((row.get_title(), row.get_subtitle()), ('Caption a second app separately', captions.TWO_NOTE))
        for words in ('A call and a game', 'Off by default', 'only helps when the voices come from two apps',
                      'twice the processor time'):
            self.assertIn(words, captions.TWO_NOTE)
        self.assertEqual(self.second(), [])
        self.pick('source', 'desktop')
        self.assertEqual(self.groups(), ['Listen to', 'Sounds', ''])
        self.pick('source', 'app')
        self.assertEqual(self.groups(), ['Listen to', 'App', 'Second app', 'Sounds', ''])

    def test_the_second_app_is_any_but_the_first_and_waits_for_apply(self):
        self.pick('source', 'app')
        self.pick('source-app', 'Discord')
        self.page.two_row.set_active(True)
        self.assertEqual(self.second(), ['Firefox'])
        self.assertEqual(self.page.second.get_description(), captions.SECOND_NOTE)
        next(find(self.page.second_rows[0], nc.Gtk.CheckButton)).activate()
        self.assertEqual(self.app.settings.get('two_apps'), False)
        self.assertIsNone(self.window.lanes)
        self.options.apply_button.emit('clicked')
        self.assertEqual([self.app.settings.get(key) for key in KEYS.values()], [True, 'firefox', 'Discord', 'app'])
        self.assertEqual(self.window.lanes.names, ('Discord', 'Firefox'))
        self.assertEqual(self.capture.start.call_count, 1)
        self.assertFalse(self.options.apply_button.get_sensitive())
        self.pick('source-app', 'firefox')  # the two can never be the same
        self.assertEqual(self.second(), ['Discord'])
        self.pick('source-app', 'Discord')
        self.page.two_row.set_active(False)
        self.assertEqual((self.second(), self.page.second.get_description() or ''), ([], ''))
        self.options.apply_button.emit('clicked')
        self.assertIsNone(self.window.lanes)

    def test_choices_applied_together_start_listening_once(self):
        """Each on its own would start it: swapped one at a time, the two would be the same app for a
        moment, which ends the lanes and starts them again."""
        self.two()
        self.options.close()
        self.open()
        for what, picks, apps in (
                ('the two swapped', {'source-app': 'firefox', 'second-app': 'Discord'}, ('firefox', 'Discord')),
                ('both others', {'source-app': 'mpv', 'second-app': 'zoom'}, ('mpv', 'zoom')),
                ('the switch off, with another app', {'two-apps': 'False', 'source-app': 'Discord'}, None),
                ('on again, with other apps', {'two-apps': 'True', 'source-app': 'mpv', 'second-app': 'firefox'},
                 ('mpv', 'firefox')),
                ('another source', {'source': 'desktop', 'second-app': 'Discord'}, None)):
            with self.subTest(what):
                self.worker.reset_mock()
                self.capture.reset_mock()
                for name, value in picks.items():
                    self.pick(name, value)
                self.assertEqual((self.worker.mock_calls, self.capture.mock_calls), ([], []))  # until Apply
                self.options.apply_button.emit('clicked')
                names = tuple(app.capitalize() for app in apps) if apps else ()
                gen = self.listening.source_gen
                self.assertEqual(self.worker.mock_calls, [call.set_lanes(apps, names), call.set_source(gen)])
                self.assertEqual(self.capture.start.call_count, 1)
                self.assertEqual(self.window.lanes.names if self.window.lanes else (), names)
                self.assertFalse(self.options.apply_button.get_sensitive())

    def test_with_one_app_apply_starts_listening_as_it_always_did(self):
        with patch.object(type(self.listening), 'one_start', side_effect=AssertionError):
            self.pick('source', 'app')
            self.pick('source-app', 'Discord')
            self.options.apply_button.emit('clicked')
        self.assertEqual(self.capture.mock_calls, [call.start('app:Discord', self.listening.source_gen)])

    def test_it_keeps_up_with_the_apps_and_opens_as_it_was_left(self):
        self.two()
        self.options.close()
        self.open()
        self.assertTrue(self.page.two_row.get_active())
        self.assertEqual(self.groups(), ['Listen to', 'App', 'Second app', 'Sounds', ''])
        self.assertEqual(self.second(), ['Firefox'])
        self.assertTrue(next(find(self.page.second_rows[0], nc.Gtk.CheckButton)).get_active())
        self.found = self.found[:1]
        self.page.show_apps()
        self.assertEqual(self.page.second_rows[0].get_subtitle(), 'Not playing now')  # the one chosen stays
        self.pick('second-app', '')
        self.page.show_apps()
        self.assertEqual((self.second(), self.page.second.get_description()), ([], captions.NO_SECOND))


if __name__ == '__main__':
    unittest.main(verbosity=2)
