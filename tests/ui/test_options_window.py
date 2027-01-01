#!/usr/bin/env python3
"""More options: choices show in the sample and reach the captions only with Apply, Restart
listens again at once, and a closed window is freed. On the test display.

OptionsWindowTests come from the first window tests, OptionsWindowFixTests from 1.1.16,
OptionsWindowScreenTests from the distro test lab's 1366x768 laptop screen, OptionsLanguagesTests
and OptionsSidebarTests from 1.2.5, OptionsAppTests (One app under Listen to) from 1.2.9,
OptionsSoundLabelsTests from the sound labels and OptionsProfanityTests from the profanity filter.
"""
import gc
import shutil
import time
import unittest
import weakref
from pathlib import Path
from unittest.mock import patch

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine, style
from support import fake_packs
from support.windows import SKIP, nc, screen_size, shared_app

if nc:  # GTK and a display are there
    from gi.repository import Gdk, Graphene

    from nowcaption import settings
    from nowcaption.control.languages import Job
    from nowcaption.ui import options
    from nowcaption.ui.options import captions, languages, rows, word_fixes
    from nowcaption.ui.preview import Preview

PAGES = ['Captions', 'Languages', 'Look', 'Word fixes', 'Transcripts', 'Tools', 'Start and shortcuts']


def find(widget, kind):
    """widget's descendants of type kind, depth first."""
    child = widget.get_first_child()
    while child:
        if isinstance(child, kind):
            yield child
        yield from find(child, kind)
        child = child.get_next_sibling()


def settle(seconds=0.3):
    """Run the main loop for a while: a window is laid out on the frame clock's next tick."""
    context, end = nc.GLib.MainContext.default(), time.monotonic() + seconds
    while True:
        while context.pending():
            context.iteration(False)
        if time.monotonic() >= end:
            return
        time.sleep(0.01)


class OptionsCase(unittest.TestCase):
    """Opens More options on the shared app, and puts the choices these tests make back."""

    def setUp(self):
        self.app = shared_app()
        # The sound model is there, as in the Flatpak and the AppImage (a checkout may not have it)
        model = patch.object(captions.engine, 'sound_model_dir', lambda: Path('/sound-model'))
        model.start()
        self.addCleanup(model.stop)
        self.app.open_options()
        self.window = self.app.options
        self.addCleanup(lambda: self.app.options and self.app.options.close())
        for name, default in (('word-effect', 'fade'), ('word-speed', 'normal'), ('source', 'desktop')):
            self.addCleanup(self.app.lookup_action(name).change_state, nc.GLib.Variant('s', default))
            self.addCleanup(self.app.settings.set, name.replace('-', '_'), default)

    def checks(self):
        """The radio buttons, by the value each chooses."""
        return {c.get_action_target_value().get_string(): c for c in find(self.window, nc.Gtk.CheckButton)}

    def dropdowns(self):
        """The dropdown rows, by the choice each is for."""
        return {row.action.get_name(): row for row in find(self.window, rows.ChoiceRow)}

    def pick(self, name, value):
        """Choose value in the dropdown for the choice name, as a click in its list does."""
        row = self.dropdowns()[name]
        row.set_selected(row.values.index(value))


@unittest.skipIf(nc is None, SKIP)
class OptionsWindowTests(OptionsCase):
    def test_choices_show_in_the_sample_and_reach_the_captions_only_with_apply(self):
        self.assertEqual(set(self.checks()), {'desktop', 'mic', 'app'})
        dropdowns = self.dropdowns()
        self.assertEqual(set(dropdowns), {'word-effect', 'history-days', 'profanity', 'chinese-script'})
        self.assertEqual(dropdowns['word-effect'].values, list(style.WORD_EFFECTS))
        self.assertEqual(dropdowns['history-days'].values, [str(days) for days in nc.engine.HISTORY_CHOICES])
        self.assertFalse(self.window.apply_button.get_sensitive())
        self.pick('word-effect', 'assemble')
        speeds = {b.get_label(): b for b in find(self.window, nc.Gtk.ToggleButton)
                  if b.get_action_name() == 'options.word-speed'}
        self.assertEqual(set(speeds), {'Fast', 'Normal', 'Slow'})
        speeds['Slow'].emit('clicked')  # activate() clicks only after the press animation
        preview = self.window.pages['look'].preview
        self.assertEqual((preview.caption.effect, preview.caption.speed), ('assemble', 1.75))
        self.assertEqual((self.app.settings.get('word_effect'), self.app.settings.get('word_speed')),
                         ('fade', 'normal'))
        self.assertTrue(self.window.apply_button.get_sensitive())
        self.window.apply_button.emit('clicked')
        self.assertEqual((self.app.settings.get('word_effect'), self.app.settings.get('word_speed')),
                         ('assemble', 'slow'))
        self.assertEqual(self.app.lookup_action('word-effect').get_state().get_string(), 'assemble')
        self.assertFalse(self.window.apply_button.get_sensitive())

    def test_closing_without_apply_drops_the_choices(self):
        self.pick('word-effect', 'rain')
        self.checks()['mic'].activate()
        self.window.close()
        self.assertIsNone(self.app.options)
        self.assertEqual((self.app.settings.get('word_effect'), self.app.settings.get('source')), ('fade', 'desktop'))
        self.app.open_options()  # opens again with what the captions use
        self.window = self.app.options
        self.assertEqual(self.dropdowns()['word-effect'].value(), 'fade')
        self.assertTrue(self.checks()['desktop'].get_active())

    def test_listen_to_lives_here_and_waits_for_apply_too(self):
        checks = self.checks()
        self.assertTrue(checks['desktop'].get_active())
        checks['mic'].activate()
        self.assertEqual(self.app.settings.get('source'), 'desktop')
        self.window.apply_button.emit('clicked')
        self.assertEqual(self.app.settings.get('source'), 'mic')

    def test_speed_is_greyed_out_for_words_that_appear_at_once(self):
        [speed] = [row for row in find(self.window, nc.Adw.ActionRow) if row.get_title() == 'Speed']
        self.assertTrue(speed.get_sensitive())
        self.pick('word-effect', 'none')
        self.assertFalse(speed.get_sensitive())
        self.pick('word-effect', 'rain')
        self.assertTrue(speed.get_sensitive())

    def test_the_sample_keeps_adding_words_and_starts_again(self):
        preview = self.window.pages['look'].preview
        preview.play(False)
        preview.shown = 0
        preview.next_word()
        preview.next_word()
        self.assertEqual(preview.caption.words, Preview.SAMPLE[:2])
        preview.shown = len(Preview.SAMPLE)
        preview.next_word()
        self.assertEqual(preview.caption.words, Preview.SAMPLE[:1])

    def test_closing_forgets_the_window(self):
        self.window.close()
        self.assertIsNone(self.app.options)


@unittest.skipIf(nc is None, SKIP)
class OptionsWindowFixTests(OptionsCase):
    def test_restart_sits_on_the_captions_page_and_listens_again_at_once_without_apply(self):
        [row] = [row for row in find(self.window, nc.Adw.ActionRow) if row.get_title() == 'Start again']
        self.assertIs(row.get_ancestor(nc.Adw.PreferencesPage), self.window.pages['captions'])
        [restart] = [b for b in find(row, nc.Gtk.Button) if b.get_label() == 'Restart']
        self.checks()['mic'].activate()  # a choice that waits for Apply
        with patch.object(self.app.listening, 'ready', True), \
                patch.object(self.app.listening, 'start_capture') as start:
            restart.emit('clicked')
        start.assert_called_once_with()
        self.assertEqual(self.app.settings.get('source'), 'desktop')  # what the captions use, not the waiting choice
        self.assertTrue(self.window.apply_button.get_sensitive())  # the microphone still waits for Apply
        self.assertTrue(self.checks()['mic'].get_active())

    def test_a_closed_window_is_freed(self):
        self.window.show_page('look')
        settle()  # shown, so the sample is playing
        preview = self.window.pages['look'].preview
        self.assertTrue(preview.timer)
        self.pick('word-effect', 'rain')  # the handlers GTK holds have all run
        self.window.apply_button.emit('clicked')
        preview.row_height = None
        preview.label.styled()  # the sample still fits itself when GTK restyles it
        self.assertTrue(preview.row_height)
        refs = [weakref.ref(obj) for obj in (self.window, preview, self.window.pages['look'],
                                             self.dropdowns()['word-effect'], self.window.pages['languages'])]
        self.window.close()
        del self.window, preview
        settle()
        gc.collect()
        self.assertEqual([ref() for ref in refs], [None] * len(refs))


@unittest.skipIf(nc is None, SKIP)
class OptionsSidebarTests(OptionsCase):
    """1.2.5: More options had become one long page. Its options are now in pages, chosen in
    a sidebar, with Apply in the page's header; on a narrow window the two take turns."""

    def page_rows(self, name):
        """The titles of the rows on a page, group by group."""
        return [[row.get_title() for row in find(group, nc.Adw.PreferencesRow)]
                for group in find(self.window.pages[name], nc.Adw.PreferencesGroup)]

    def test_a_tool_opens_in_its_own_window_at_once(self):
        opened, page = [], self.window.pages['tools']
        theme = nc.Gtk.IconTheme.get_for_display(self.window.get_display())
        for row in find(page, nc.Adw.ActionRow):
            button = row.get_activatable_widget()
            name = button.get_action_name().removeprefix('app.')
            handler = self.app.lookup_action(name).connect('activate', lambda action, value: opened.append(
                action.get_name()))
            with patch.object(self.app, 'open_prompter'), patch.object(self.app, 'open_file_window'):
                button.emit('clicked')
            self.app.lookup_action(name).disconnect(handler)
            icon = next(find(row, nc.Gtk.Image)).get_icon_name()
            self.assertTrue(theme.has_icon(icon), icon)
        self.assertEqual(opened, ['teleprompter', 'file-subtitles'])
        self.assertEqual(page.changed(), {}, 'nothing here waits for Apply')
        for name in ('prompter_window', 'file_window'):  # the actions hold the methods they were made with
            if getattr(self.app, name):
                getattr(self.app, name).close()

    def test_the_sidebar_lists_the_pages_and_the_window_opens_on_captions(self):
        listbox = self.window.list
        self.assertEqual([row.get_child().get_label() for row in find(listbox, nc.Gtk.ListBoxRow)], PAGES)
        self.assertEqual([page.TITLE for page in self.window.pages.values()], PAGES)
        self.assertIs(self.window.stack.get_visible_child(), self.window.pages['captions'])
        self.assertEqual(self.window.content.get_title(), 'Captions')
        [note] = [label for label in find(self.window.split.get_sidebar(), nc.Gtk.Label)
                  if label.get_label().startswith('Changes show')]
        self.assertEqual(note.get_label(), 'Changes show in the sample first. Press Apply to use them.')
        listbox.select_row(listbox.get_row_at_index(2))  # as a click or the arrow keys do
        self.assertIs(self.window.stack.get_visible_child(), self.window.pages['look'])
        self.assertEqual(self.window.content.get_title(), 'Look')
        self.window.show_page('languages')
        self.assertIs(listbox.get_selected_row(), listbox.get_row_at_index(1))
        self.assertEqual(self.window.content.get_title(), 'Languages')

    def test_the_page_title_sits_on_the_left_of_its_header_and_changes_at_once(self):
        """1.2.5, from the user: the page title "looks stuck". It floated in the middle of the
        page's header with nothing between it and the page, and a new title kept marks of the one
        before ("Word fixes" with marks over its i). The title is on the left now, over a line,
        and changes at once; a page change redraws the whole window, as GTK's GL and Vulkan
        renderers left the top row of the old letters behind (over headings too)."""
        w = self.window
        w.present()
        settle()
        header = w.page_title.get_ancestor(nc.Adw.HeaderBar)
        self.assertIs(header, w.headers[1])
        self.assertIs(w.apply_button.get_ancestor(nc.Adw.HeaderBar), header)
        view = header.get_ancestor(nc.Adw.ToolbarView)
        self.assertEqual(view.get_top_bar_style(), nc.Adw.ToolbarStyle.RAISED_BORDER)  # the line under it
        self.assertEqual(w.page_title.get_label(), 'Captions')
        _, at = w.page_title.compute_point(header, Graphene.Point())
        self.assertLess(at.x, 30, 'on the left of the header')
        self.assertIn('heading', w.page_title.get_css_classes())
        self.assertEqual(w.stack.get_transition_type(), nc.Gtk.StackTransitionType.NONE)
        repainted = w.has_css_class('repaint')
        w.list.select_row(w.rows['word-fixes'])  # as a click does
        self.assertEqual(w.page_title.get_label(), 'Word fixes', 'at once, not on a later frame')
        self.assertEqual(w.content.get_title(), 'Word fixes')  # for screen readers and the back button
        self.assertNotEqual(w.has_css_class('repaint'), repainted, 'the page change redraws the window')
        self.assertIs(w.stack.get_visible_child(), w.pages['word-fixes'])

    def test_the_app_icon_shows_once(self):
        """1.2.5, from the user's KDE Plasma desktop, whose window buttons are 'icon:minimize,
        maximize,close': GTK put the app's icon at the start of the sidebar's header, and the
        sidebar's title has the icon too. The window's buttons stay; only GTK's icon goes."""
        gtk = nc.Gtk.Settings.get_default()
        self.addCleanup(gtk.set_property, 'gtk-decoration-layout', gtk.get_property('gtk-decoration-layout'))
        gtk.set_property('gtk-decoration-layout', 'icon:minimize,maximize,close')
        theme = nc.Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        if not theme.has_icon(settings.APP_ID):  # as installed
            theme.add_search_path(str(Path(__file__).parents[2] / 'data' / 'icons'))
        self.window.close()
        self.app.open_options()
        self.window = w = self.app.options
        w.present()
        settle()
        self.assertEqual([h.get_decoration_layout() for h in w.headers], [':minimize,maximize,close'] * 2)
        controls = [c for c in find(w, nc.Gtk.WindowControls) if c.get_mapped()]
        self.assertTrue(any(c.get_side() == nc.Gtk.PackType.END and not c.get_empty() for c in controls))
        self.assertFalse([image for c in controls for image in find(c, nc.Gtk.Image)
                          if image.get_mapped() and image.has_css_class('icon')], 'no icon from GTK')
        icons = [image for image in find(w.headers[0], nc.Gtk.Image)
                 if image.get_icon_name() == settings.APP_ID and image.get_mapped()]
        self.assertEqual(len(icons), 1, "the sidebar's own")
        self.assertEqual(options.window.without_icon('close,icon:menu'), 'close:menu')
        self.assertEqual(options.window.without_icon('menu:minimize,close'), 'menu:minimize,close')

    def test_the_note_on_apply_sits_at_the_foot_of_the_sidebar(self):
        """1.2.5: as in the design the user picked, not straight under the list of pages."""
        w = self.window
        w.present()
        settle()
        sidebar = w.split.get_sidebar()
        [note] = [label for label in find(sidebar, nc.Gtk.Label) if label.get_label().startswith('Changes show')]
        _, box = note.compute_bounds(sidebar)
        _, rows = w.list.get_row_at_index(len(PAGES) - 1).compute_bounds(sidebar)
        self.assertGreater(box.get_y(), rows.get_y() + rows.get_height() + 100, 'well below the list')
        self.assertLess(sidebar.get_height() - (box.get_y() + box.get_height()), 30, 'at the foot')

    def test_each_page_holds_its_options(self):
        self.assertEqual(self.page_rows('captions'), [['Desktop audio', 'Microphone', 'One app'], [],
                                                      ['Write Chinese in'], ['Sound labels'], ['Start again']])
        groups = list(find(self.window.pages['captions'], nc.Adw.PreferencesGroup))
        self.assertEqual([group.get_title() for group in groups], ['Listen to', 'App', 'Chinese', 'Sounds', ''])
        self.assertFalse(groups[1].get_visible())  # the apps show only while One app is chosen
        self.assertFalse(groups[2].get_visible())  # and Write Chinese in for Chinese (OptionsChineseScriptTests)
        self.assertEqual(self.page_rows('look'), [[], ['Caption font'], ['Effect', 'Speed'], []])
        look = list(find(self.window.pages['look'], nc.Adw.PreferencesGroup))
        self.assertIs(self.window.pages['look'].preview.get_ancestor(nc.Adw.PreferencesGroup), look[0])
        self.assertEqual([group.get_title() for group in look], ['', 'Text', 'New words', ''])
        self.assertIn('animations turned off', look[3].get_description())
        self.assertEqual(self.page_rows('word-fixes')[0], ['When NowCaption writes', 'Show instead'])
        self.assertEqual(self.page_rows('word-fixes')[2:], [['Profanity filter'], []])
        fixes = list(find(self.window.pages['word-fixes'], nc.Adw.PreferencesGroup))
        self.assertEqual([group.get_title() for group in fixes], ['', 'Your fixes', 'Profanity', ''])
        self.assertIn('subtitle files', fixes[2].get_description())
        self.assertEqual(self.page_rows('transcripts'), [['Keep transcripts for'], []])
        self.assertIn('A shorter time deletes the older ones',
                      list(find(self.window.pages['transcripts'], nc.Adw.PreferencesGroup))[1].get_description())
        self.assertEqual(self.page_rows('tools'), [['Teleprompter', 'Subtitles from a file']])
        self.assertEqual(self.page_rows('start')[0], ['Start when you log in', 'Keyboard shortcuts', 'Change the keys'])
        self.assertIn('--toggle', list(find(self.window.pages['start'], nc.Adw.PreferencesGroup))[1].get_description())
        keep = self.dropdowns()['history-days']
        self.assertEqual([keep.get_model().get_string(i) for i in range(len(keep.values))],
                         ['1 day', '7 days', '30 days', '90 days', 'Until you delete them'])

    def test_the_effect_dropdown_describes_each_effect(self):
        effect = self.dropdowns()['word-effect']
        self.assertEqual(effect.subtitles, [subtitle for _, subtitle in style.WORD_EFFECTS.values()])
        self.assertEqual(effect.get_subtitle(), 'Each word fades in')
        self.pick('word-effect', 'mosaic')
        self.assertEqual(effect.get_subtitle(), 'The word starts as big blocks and sharpens')
        self.window.chosen.lookup_action('word-effect').activate(nc.GLib.Variant('s', 'none'))  # set elsewhere
        self.assertEqual((effect.value(), effect.get_subtitle()), ('none', 'Each word appears at once'))

    def test_escape_closes_the_window(self):
        shortcuts = [controller.get_item(i) for controller in self.window.observe_controllers()
                     if isinstance(controller, nc.Gtk.ShortcutController) for i in range(controller.get_n_items())]
        [escape] = [s for s in shortcuts if s.get_trigger().to_string() == 'Escape']
        self.assertEqual(escape.get_action().get_action_name(), 'window.close')
        self.assertTrue(self.window.activate_action('window.close', None))
        self.assertIsNone(self.app.options)

    def test_a_narrow_window_shows_the_sidebar_and_the_page_in_turn(self):
        self.window.present()
        settle()
        self.assertFalse(self.window.split.get_collapsed())  # side by side
        self.window.set_default_size(options.OptionsWindow.MIN_WIDTH + 60, 600)
        settle()
        self.assertTrue(self.window.split.get_collapsed())
        # every page fits the narrowest window (libadwaita warned "exceeds width" at 400 px)
        self.assertLessEqual(self.window.split.measure(nc.Gtk.Orientation.HORIZONTAL, -1)[0],
                             options.OptionsWindow.MIN_WIDTH)
        self.assertTrue(self.window.split.get_show_content())  # it still opens on Captions
        self.window.content.activate_action('navigation.pop', None)  # the page's back button
        self.assertFalse(self.window.split.get_show_content())
        row = self.window.list.get_row_at_index(3)
        self.window.list.select_row(row)
        self.window.list.emit('row-activated', row)
        self.assertTrue(self.window.split.get_show_content())
        self.assertEqual(self.window.content.get_title(), 'Word fixes')

    def test_a_narrow_window_closed_as_a_page_opens_is_freed_only_after_libadwaita_is_done(self):
        """libadwaita ends a page change on a narrow window in an idle callback that holds no
        reference to the split view. Freed before it ran, the split view had 4 bytes of its old
        memory set to 0, and Python crashed later in another window's widgets."""
        self.window.present()
        self.window.set_default_size(options.OptionsWindow.MIN_WIDTH, 600)
        settle()
        self.assertTrue(self.window.split.get_collapsed())
        self.window.content.activate_action('navigation.pop', None)
        settle()
        row = self.window.list.get_row_at_index(2)
        self.window.list.emit('row-activated', row)  # a page opens…
        split = weakref.ref(self.window.split)
        self.window.close()  # …and the window closes before the main loop runs again
        del self.window, row
        gc.collect()
        self.assertIsNotNone(split())  # held until libadwaita's idle callback has run
        settle()
        gc.collect()
        self.assertIsNone(split())  # then freed

    def test_show_captions_in_has_a_group_of_its_own(self):
        """Live translation adds a row here; until then the page has none."""
        self.assertIsNone(self.window.pages['captions'].captions_language_row())
        self.window.close()
        with patch.object(captions.CaptionsPage, 'captions_language_row',
                          lambda page: nc.Adw.ActionRow(title='Show captions in')):
            self.app.open_options()
        self.window = self.app.options
        self.assertEqual(self.page_rows('captions')[2], ['Show captions in'])


@unittest.skipIf(nc is None, SKIP)
class OptionsSoundLabelsTests(OptionsCase):
    """Sound labels ("[Laughter]") on the Captions page: a switch, on by default, that waits for
    Apply like the other choices; without the sound model it is not there."""

    def setUp(self):
        super().setUp()
        self.calls = []
        worker, self.app.listening.worker = self.app.listening.worker, nc.engine.RecognitionWorker(lambda *a: None)
        self.app.listening.worker.set_sounds = self.calls.append
        self.addCleanup(setattr, self.app.listening, 'worker', worker)
        self.addCleanup(self.app.lookup_action('sound-labels').change_state, nc.GLib.Variant('s', 'True'))
        self.addCleanup(self.app.settings.set, 'sound_labels', True)
        self.page = self.window.pages['captions']

    def test_on_by_default(self):
        self.assertIs(settings.DEFAULTS['sound_labels'], True)
        self.assertTrue(self.page.sounds_row.get_active())
        self.assertIn('[Laughter]', self.page.sounds_row.get_subtitle())

    def test_the_switch_waits_for_apply_then_turns_them_off_and_on(self):
        self.page.sounds_row.set_active(False)
        self.assertEqual(self.app.settings.get('sound_labels'), True)  # not yet
        self.assertEqual(self.calls, [])
        self.assertTrue(self.window.apply_button.get_sensitive())
        self.window.apply_button.emit('clicked')
        self.assertIs(self.app.settings.get('sound_labels'), False)
        self.assertEqual(self.app.lookup_action('sound-labels').get_state().get_string(), 'False')
        self.assertEqual(self.calls, [False])
        self.assertFalse(self.window.apply_button.get_sensitive())
        self.page.sounds_row.set_active(True)
        self.window.apply_button.emit('clicked')
        self.assertEqual(self.calls, [False, True])
        self.assertIs(self.app.settings.get('sound_labels'), True)

    def test_closing_without_apply_keeps_them_as_they_were(self):
        self.page.sounds_row.set_active(False)
        self.window.close()
        self.app.open_options()
        self.window = self.app.options
        self.assertTrue(self.window.pages['captions'].sounds_row.get_active())
        self.assertEqual(self.calls, [])

    def test_without_the_sound_model_there_is_no_switch(self):
        self.window.close()
        with patch.object(captions.engine, 'sound_model_dir', lambda: None):
            self.app.open_options()
        self.window = self.app.options
        page = self.window.pages['captions']
        self.assertIsNone(page.sounds_row)
        titles = [row.get_title() for row in find(page, nc.Adw.PreferencesRow)]
        self.assertNotIn('Sound labels', titles)
        self.assertIn('Start again', titles)


@unittest.skipIf(nc is None, SKIP)
class OptionsProfanityTests(OptionsCase):
    """The profanity filter on the Word fixes page: off by default, then mask, hide or remove; a
    choice that waits for Apply, with a note while the language chosen has no list."""

    def setUp(self):
        super().setUp()
        self.calls = []
        worker, self.app.listening.worker = self.app.listening.worker, nc.engine.RecognitionWorker(lambda *a: None)
        self.app.listening.worker.set_profanity = self.calls.append
        self.addCleanup(setattr, self.app.listening, 'worker', worker)
        self.addCleanup(self.app.lookup_action('profanity').change_state, nc.GLib.Variant('s', 'off'))
        self.addCleanup(self.app.settings.set, 'profanity', 'off')
        self.page = self.window.pages['word-fixes']

    def test_off_by_default_with_three_ways_to_filter(self):
        self.assertEqual(settings.DEFAULTS['profanity'], 'off')
        row = self.dropdowns()['profanity']
        self.assertIs(row, self.page.profanity_row)
        self.assertEqual(row.values, ['off', 'mask', 'hide', 'remove'])
        self.assertEqual([row.get_model().get_string(i) for i in range(4)], ['Off', 'Mask', 'Hide', 'Remove'])
        self.assertEqual(row.value(), 'off')
        self.assertEqual(row.get_subtitle(), 'Every word as it is heard')
        self.pick('profanity', 'mask')
        self.assertEqual(row.get_subtitle(), 'The first letter kept: f***')

    def test_it_waits_for_apply_then_reaches_the_captions(self):
        self.pick('profanity', 'hide')
        self.assertEqual(self.app.settings.get('profanity'), 'off')  # not yet
        self.assertEqual(self.calls, [])
        self.assertTrue(self.window.apply_button.get_sensitive())
        self.window.apply_button.emit('clicked')
        self.assertEqual(self.app.settings.get('profanity'), 'hide')
        self.assertEqual(self.app.lookup_action('profanity').get_state().get_string(), 'hide')
        self.assertEqual(self.calls, ['hide'])
        self.assertFalse(self.window.apply_button.get_sensitive())
        self.pick('profanity', 'off')
        self.window.apply_button.emit('clicked')
        self.assertEqual(self.calls, ['hide', 'off'])

    def test_closing_without_apply_keeps_it_as_it_was(self):
        self.pick('profanity', 'remove')
        self.window.close()
        self.app.open_options()
        self.window = self.app.options
        self.assertEqual(self.window.pages['word-fixes'].profanity_row.value(), 'off')
        self.assertEqual((self.calls, self.app.settings.get('profanity')), ([], 'off'))

    def test_a_note_says_when_the_language_chosen_has_no_list(self):
        note = self.page.no_list
        self.addCleanup(self.app.settings.set, 'language', 'en')

        def switch(code):  # as Language in the captions' menu does
            self.app.settings.set('language', code)
            self.window.show_languages()
        self.assertFalse(note.get_visible())  # off
        self.pick('profanity', 'mask')
        self.assertFalse(note.get_visible())  # English has a list
        switch('el')
        self.assertTrue(note.get_visible())
        self.assertIn('nothing is filtered', note.get_description())
        with patch.object(self.app, 'languages_spoken', lambda: [('en', 'English', ''), ('zh', 'Chinese', '')]):
            switch('zh')
        self.assertEqual(note.get_description(), word_fixes.NO_LIST.format('Chinese'))
        switch('fa')  # Persian has one
        self.assertFalse(note.get_visible())
        switch('uk')
        self.assertTrue(note.get_visible())
        self.pick('profanity', 'off')
        self.assertFalse(note.get_visible())


@unittest.skipIf(nc is None, SKIP)
class OptionsChineseScriptTests(OptionsCase):
    """Write Chinese in, on the Captions page: Simplified (as the Chinese pack writes it) by default, or
    Taiwan's or Hong Kong's Traditional; shown only for Chinese, a choice that waits for Apply."""

    def setUp(self):
        super().setUp()
        self.calls = []
        worker, self.app.listening.worker = self.app.listening.worker, nc.engine.RecognitionWorker(lambda *a: None)
        self.app.listening.worker.set_chinese_script = self.calls.append
        self.addCleanup(setattr, self.app.listening, 'worker', worker)
        self.addCleanup(self.app.lookup_action('chinese-script').change_state, nc.GLib.Variant('s', 'simplified'))
        self.addCleanup(self.app.settings.set, 'chinese_script', 'simplified')
        self.page = self.window.pages['captions']

    def test_simplified_by_default_with_taiwan_and_hong_kong_to_choose(self):
        self.assertEqual(settings.DEFAULTS['chinese_script'], 'simplified')
        row = self.dropdowns()['chinese-script']
        self.assertIs(row, self.page.script_row)
        self.assertEqual(row.get_title(), 'Write Chinese in')
        self.assertEqual(row.values, ['simplified', 'taiwan', 'hong-kong'])
        self.assertEqual([row.get_model().get_string(i) for i in range(3)],
                         ['Simplified', 'Traditional (Taiwan)', 'Traditional (Hong Kong)'])
        self.assertEqual(row.value(), 'simplified')
        self.assertIn('软件', row.get_subtitle())
        self.pick('chinese-script', 'taiwan')
        self.assertIn('軟體', row.get_subtitle())

    def test_it_shows_only_while_chinese_is_on_this_computer_or_chosen(self):
        group = self.page.chinese
        self.assertFalse(group.get_visible())
        pack = fake_packs.write_pack(nc.engine.user_models_dir(), 'zh', 1)
        self.addCleanup(self.app.languages.refresh)
        self.addCleanup(shutil.rmtree, pack, True)
        self.app.languages.refresh()
        self.window.show_languages()  # as a download or a removal does
        self.assertTrue(group.get_visible())
        shutil.rmtree(pack)
        self.app.languages.refresh()
        self.window.show_languages()
        self.assertFalse(group.get_visible())
        self.addCleanup(self.app.settings.set, 'language', 'en')
        self.app.settings.set('language', 'zh')  # chosen, as the captions' menu does, though not here yet
        self.window.show_languages()
        self.assertTrue(group.get_visible())

    def test_it_waits_for_apply_then_reaches_the_captions_and_their_font(self):
        from nowcaption.desktop import CHINESE_FAMILY, TRADITIONAL_FAMILY
        from nowcaption.ui import caption_window
        self.app.window = caption_window.CaptionWindow(self.app)  # the caption box, which Apply restyles
        self.addCleanup(setattr, self.app, 'window', None)
        self.addCleanup(self.app.window.destroy)
        self.addCleanup(self.app.window.disconnect_monitors)
        self.app.window.show_text('的 人')
        self.assertEqual(self.app.window.look[2], CHINESE_FAMILY)
        self.pick('chinese-script', 'hong-kong')
        self.assertEqual(self.app.settings.get('chinese_script'), 'simplified')  # not yet
        self.assertEqual(self.calls, [])
        self.assertTrue(self.window.apply_button.get_sensitive())
        self.window.apply_button.emit('clicked')
        self.assertEqual(self.app.settings.get('chinese_script'), 'hong-kong')
        self.assertEqual(self.app.lookup_action('chinese-script').get_state().get_string(), 'hong-kong')
        self.assertEqual(self.calls, ['hong-kong'])
        self.assertEqual(self.app.window.look[2], TRADITIONAL_FAMILY, 'the caption box changed its font at once')
        self.assertEqual(settings.Settings().get('chinese_script'), 'hong-kong', 'kept for next time')
        self.assertFalse(self.window.apply_button.get_sensitive())

    def test_closing_without_apply_keeps_it_as_it_was(self):
        self.pick('chinese-script', 'taiwan')
        self.window.close()
        self.app.open_options()
        self.window = self.app.options
        self.assertEqual(self.window.pages['captions'].script_row.value(), 'simplified')
        self.assertEqual((self.calls, self.app.settings.get('chinese_script')), ([], 'simplified'))


@unittest.skipIf(nc is None, SKIP)
class OptionsAppTests(OptionsCase):
    """One app under Listen to: the apps with sound are listed, with their icons, while it is
    chosen, and the app chosen waits for Apply like every choice. The sound server is a fake."""

    def setUp(self):
        self.found = [engine.App('Discord', 'Discord', ('discord',), True),
                      engine.App('firefox', 'Firefox', ('firefox',), False)]
        self.asked = 0
        patcher = patch.object(engine, 'playing_apps', self.playing_apps)
        patcher.start()
        self.addCleanup(patcher.stop)
        super().setUp()
        self.addCleanup(self.app.lookup_action('source-app').change_state, nc.GLib.Variant('s', ''))
        self.addCleanup(self.app.settings.set, 'source_app', '')
        self.page = self.window.pages['captions']

    def playing_apps(self):
        self.asked += 1
        if isinstance(self.found, Exception):
            raise self.found
        return self.found

    def rows(self):
        """The apps listed: title -> (subtitle, icon shown)."""
        return {row.get_title(): (row.get_subtitle(), [i.get_icon_name() for i in find(row, nc.Gtk.Image)])
                for row in self.page.app_rows}

    def test_one_app_is_a_third_choice_that_lists_the_apps_with_sound(self):
        self.assertFalse(self.page.apps.get_visible())
        self.assertEqual(self.asked, 0)  # the sound server is not asked while another choice is made
        self.checks()['app'].activate()
        self.assertTrue(self.page.apps.get_visible())
        rows = self.rows()
        self.assertEqual(list(rows), ['Discord', 'Firefox'])
        self.assertEqual([subtitle for subtitle, _ in rows.values()], ['Playing now', 'Paused'])
        theme = nc.Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        for name, (_, icons) in rows.items():
            wanted = name.lower() if theme.has_icon(name.lower()) else captions.NO_ICON
            self.assertIn(wanted, icons)
        self.assertEqual(self.page.apps.get_description(), captions.APPS_NOTE)

    def test_the_app_waits_for_apply_like_the_other_choices(self):
        self.checks()['app'].activate()
        self.checks()['Discord'].activate()
        self.assertEqual((self.app.settings.get('source'), self.app.settings.get('source_app')), ('desktop', ''))
        self.assertTrue(self.window.apply_button.get_sensitive())
        self.window.apply_button.emit('clicked')
        self.assertEqual((self.app.settings.get('source'), self.app.settings.get('source_app')), ('app', 'Discord'))
        self.assertEqual(self.app.lookup_action('source-app').get_state().get_string(), 'Discord')
        self.assertFalse(self.window.apply_button.get_sensitive())

    def test_the_list_keeps_up_with_the_apps(self):
        self.checks()['app'].activate()
        self.assertTrue(self.page.apps_timer)
        first = list(self.page.app_rows)
        self.page.show_apps()  # as its timer does: the same apps, the same rows
        self.assertEqual(self.page.app_rows, first)
        self.found = [engine.App('mpv', 'Mpv', ('mpv',), True)]
        self.page.show_apps()
        self.assertEqual(list(self.rows()), ['Mpv'])

    def test_the_app_chosen_shows_even_while_it_has_no_sound(self):
        self.checks()['app'].activate()
        self.page.chosen.lookup_action('source-app').activate(nc.GLib.Variant('s', 'spotify'))
        self.page.show_apps()
        self.assertEqual(self.rows()['Spotify'][0], 'Not playing now')
        self.assertTrue(self.checks()['spotify'].get_active())

    def test_with_no_apps_or_no_sound_server_it_says_so(self):
        self.found = []
        self.checks()['app'].activate()
        self.assertEqual((self.rows(), self.page.apps.get_description()), ({}, captions.NO_APPS))
        self.found = engine.PulseError('no sound server (Connection refused)')
        self.page.show_apps()
        self.assertIn('could not ask the sound server', self.page.apps.get_description())
        self.assertIn('Connection refused', self.page.apps.get_description())

    def test_app_names_show_as_written(self):
        self.found = [engine.App('tj', 'Tom & Jerry <3', (), True)]
        self.checks()['app'].activate()
        [row] = self.page.app_rows
        self.assertIn('Tom & Jerry <3', [label.get_text() for label in find(row, nc.Gtk.Label)])

    def test_another_choice_or_closing_stops_looking_at_the_apps(self):
        self.checks()['app'].activate()
        self.checks()['desktop'].activate()
        self.assertFalse(self.page.apps.get_visible())
        self.assertIsNone(self.page.apps_timer)
        self.checks()['app'].activate()
        page = self.page
        self.window.close()
        self.assertIsNone(page.apps_timer)


@unittest.skipIf(nc is None, SKIP)
class OptionsLanguagesTests(unittest.TestCase):
    """1.2.5: the Languages page shows those on this computer, each with Remove, and every language that can be
    downloaded, with its state and buttons. Nothing here goes online: a download's thread is
    replaced."""

    def setUp(self):
        self.app = shared_app()
        self.languages = self.app.languages
        self.pack = fake_packs.write_pack(engine.user_models_dir(), 'fr', 3)
        self.addCleanup(shutil.rmtree, self.pack, True)
        self.addCleanup(self.app.lookup_action('language').change_state, nc.GLib.Variant('s', 'en'))
        self.addCleanup(self.app.settings.set, 'language', 'en')
        self.addCleanup(setattr, self.languages, 'target', None)
        self.addCleanup(setattr, self.languages, 'in_use', None)
        self.addCleanup(setattr, self.languages, 'message', '')
        self.addCleanup(self.languages.refresh)
        self.languages.refresh()
        self.app.open_options()
        self.window = self.app.options
        self.page = self.window.pages['languages']
        self.addCleanup(lambda: self.app.options and self.app.options.close())

    def test_the_language_spoken_is_not_chosen_here_but_shown(self):
        """1.2.24: it moved to the captions' menu (issue #19)."""
        self.assertIsNone(self.window.chosen.lookup_action('language'))
        self.assertEqual(self.page.installed.get_description(), languages.SWITCH_NOTE)
        self.assertEqual(self.page.english.get_subtitle(), 'Comes with NowCaption · in use')
        self.app.lookup_action('language').activate(nc.GLib.Variant('s', 'fr'))
        self.assertEqual(self.app.settings.get('language'), 'fr')
        self.assertEqual(self.languages.in_use.id, 'nowcaption-fr-v3')
        self.assertEqual(self.page.english.get_subtitle(), 'Comes with NowCaption')
        self.assertTrue(self.page.installed_rows['fr'].row.get_subtitle().endswith(' · in use'))

    def test_every_language_is_listed_by_name_with_its_state(self):
        buttons = self.page.language_buttons
        self.assertEqual(len(buttons), 29)
        titles = [b.row.get_title() for b in sorted(buttons.values(), key=lambda b: b.row.get_index())]
        self.assertEqual(titles, sorted(titles))
        self.assertEqual(titles[:3], ['Arabic (العربية)', 'Bulgarian (Български)', 'Chinese (普通话)'])
        self.assertIn('Persian (فارسی)', titles)
        self.assertIn('Japanese (日本語)', titles)
        self.assertIn('Hebrew (עברית)', titles)
        self.assertIn('Turkish (Türkçe)', titles)
        self.assertIn('Hindi (हिन्दी)', titles)
        self.assertIn('Arabic (العربية)', titles)
        self.assertIn('Indonesian (Bahasa Indonesia)', titles)
        self.assertIn('Bulgarian (Български)', titles)
        self.assertIn('Lithuanian (Lietuvių)', titles)
        self.assertIn('Vietnamese (Tiếng Việt)', titles)
        fr, de = buttons['fr'], buttons['de']
        self.assertRegex(de.row.get_subtitle(), r'^[0-9]+ MB download$')
        self.assertEqual((de.get.get_label(), de.get.get_visible()), ('Download', True))
        self.assertRegex(fr.row.get_subtitle(), r'^Installed v3 · update to v4 \([0-9]+ MB\)$')
        self.assertEqual((fr.get.get_label(), fr.get.get_visible()), ('Update', True))
        # on this computer: English, then French with its version, size and Remove
        rows = list(find(self.page.installed, nc.Adw.ActionRow))
        self.assertEqual((rows[0].get_title(), rows[0].get_subtitle()), ('English', 'Comes with NowCaption · in use'))
        self.assertEqual(rows[1].get_title(), 'French (Français)')
        self.assertRegex(rows[1].get_subtitle(), r'^Version 3 · [0-9.]+ [kKMG]?B$')
        remove = self.page.installed_rows['fr'].remove
        self.assertEqual((remove.get_visible(), remove.get_tooltip_text()), (True, 'Remove French'))
        self.assertEqual(list(find(rows[0], nc.Gtk.Button)), [])  # English comes with NowCaption
        self.assertIs(self.page.check_button.get_ancestor(nc.Adw.PreferencesGroup), self.page.installed)
        groups = list(find(self.page, nc.Adw.PreferencesGroup))
        self.assertEqual([group.get_title() for group in groups], ['On this computer', 'Download a language', ''])
        self.assertEqual(groups[2].get_description(), languages.LANGUAGES_NOTE)
        ask = [row for row in find(self.page, nc.Adw.ActionRow)][-1]  # the page's last row
        self.assertEqual(ask.get_title(), 'Your language is not listed?')
        [link] = find(ask, nc.Gtk.LinkButton)
        self.assertEqual((link.get_label(), link.get_uri()), ('Ask for it', 'https://nowcaption.co.uk/#languages'))

    def test_a_download_shows_its_progress_and_one_runs_at_a_time(self):
        jobs = []
        with patch.object(self.languages, 'download_thread', jobs.append):
            self.page.language_buttons['de'].get.emit('clicked')
        self.addCleanup(setattr, self.languages, 'job', None)
        [job] = jobs
        self.assertEqual(job.language, 'de')
        self.languages.on_progress(job, 'download', 0.45)
        de, it = self.page.language_buttons['de'], self.page.language_buttons['it']
        self.assertEqual(de.row.get_subtitle(), 'Downloading 45%')
        self.assertEqual((de.cancel.get_visible(), de.get.get_visible()), (True, False))
        self.assertEqual(de.progress.get_fraction(), 0.45)
        self.assertFalse(it.get.get_sensitive())
        self.assertEqual(it.get.get_tooltip_text(), 'One download at a time')
        self.assertFalse(self.page.check_button.get_sensitive())
        self.assertFalse(self.page.installed_rows['fr'].remove.get_sensitive())
        self.languages.on_progress(job, 'install', 0.5)
        self.assertEqual(de.row.get_subtitle(), 'Checking and installing 50%')
        de.cancel.emit('clicked')
        self.assertTrue(job.cancel.is_set())
        self.languages.on_downloaded(job, None, 'Download cancelled.')
        self.assertEqual(de.row.get_subtitle().split(' ')[1:], ['MB', 'download'])
        self.assertTrue(it.get.get_sensitive())
        self.assertTrue(self.page.installed_rows['fr'].remove.get_sensitive())
        self.assertTrue(self.page.downloads.get_description().startswith('Download cancelled.'))

    def test_remove_asks_first_then_frees_the_space(self):
        self.page.on_remove_answer(None, 'cancel', 'fr')
        self.assertTrue(self.pack.is_dir())
        self.page.on_remove_answer(None, 'remove', 'fr')
        self.assertFalse(self.pack.exists())
        self.assertFalse(self.page.installed.get_description())
        self.assertEqual(self.page.english.get_subtitle(), 'Comes with NowCaption')
        self.assertNotIn('fr', self.page.installed_rows)
        self.assertEqual([row.get_title() for row in find(self.page.installed, nc.Adw.ActionRow)], ['English'])
        fr = self.page.language_buttons['fr']
        self.assertEqual((fr.get.get_label(), fr.get.get_visible()), ('Download', True))
        self.assertTrue(self.page.downloads.get_description().startswith('French is removed.'))

    def test_a_language_downloaded_is_on_this_computer_and_not_used_until_chosen(self):
        pack = fake_packs.write_pack(engine.user_models_dir(), 'de', 4)
        self.addCleanup(shutil.rmtree, pack, True)
        self.languages.refresh()
        self.languages.on_downloaded(Job('de', 'German'), self.languages.installed['de'], '')  # as a download ends
        self.assertEqual(list(self.page.installed_rows), ['fr', 'de'])  # by name: French, German
        self.assertEqual([row.get_title() for row in find(self.page.installed, nc.Adw.ActionRow)],
                         ['English', 'French (Français)', 'German (Deutsch)'])
        self.assertEqual(self.app.settings.get('language'), 'en')
        self.assertIn('choose it under Language', self.page.downloads.get_description())
        self.assertFalse(self.window.apply_button.get_sensitive(), 'nothing here waits for Apply')


@unittest.skipIf(nc is None, SKIP)
class OptionsWindowScreenTests(unittest.TestCase):
    """On Debian 13 GNOME at 1366x768 the distro test lab found More options taller than the
    screen: its bottom options ran off the screen, out of reach. It must open within the space
    a laptop's desktop leaves it, with Apply in view and every option on every page reachable by
    scrolling, and as designed on a bigger screen."""

    TOP_BAR = 32  # GNOME's top bar, which the lab's desktop has above the windows

    def setUp(self):
        self.app = shared_app()

    def open_on(self, width, height):
        """More options shown on a width x height screen, and the height it asked for. GTK fits
        a window to the test display's own screen as it shows it, so what the window asks the
        desktop for is read before that."""
        with screen_size(width, height):
            window = options.OptionsWindow(self.app)
            self.addCleanup(window.close)
            window.realize()
            asked = window.get_default_size().height
            window.present()
            settle()
        return window, asked

    def test_it_fits_a_laptop_screen_with_every_option_in_reach(self):
        for width, height in ((1366, 768), (1280, 720)):
            with self.subTest(screen=f'{width}x{height}'):
                window, asked = self.open_on(width, height)
                room = height - self.TOP_BAR
                self.assertLessEqual(asked, room)
                self.assertLessEqual(window.get_height(), room)
                scrolls = []
                for name, page in window.pages.items():
                    window.show_page(name)
                    settle()
                    # Apply is in the header bar, outside what scrolls, so it is always in view
                    self.assertIsNone(window.apply_button.get_ancestor(nc.Gtk.ScrolledWindow))
                    self.assertTrue(window.apply_button.get_mapped())
                    scroller = next(find(page, nc.Gtk.ScrolledWindow))
                    ok, view = scroller.compute_bounds(window)
                    self.assertTrue(ok)
                    self.assertLessEqual(view.get_y() + view.get_height(), window.get_height())
                    last = [row for row in find(page, nc.Adw.PreferencesRow) if row.is_visible()][-1]
                    adjustment = scroller.get_vadjustment()
                    if adjustment.get_upper() > adjustment.get_page_size():
                        scrolls.append(name)
                    adjustment.set_value(adjustment.get_upper() - adjustment.get_page_size())
                    settle()
                    ok, bounds = last.compute_bounds(scroller)
                    self.assertTrue(ok, name)
                    self.assertGreaterEqual(bounds.get_y(), 0, name)
                    self.assertLessEqual(bounds.get_y() + bounds.get_height(), scroller.get_height(), name)
                self.assertIn('languages', scrolls)  # the longest page does scroll here

    def test_on_a_bigger_screen_it_opens_as_designed(self):
        window, asked = self.open_on(1920, 1080)
        self.assertEqual(asked, options.OptionsWindow.HEIGHT)
        self.assertFalse(window.split.get_collapsed())  # the sidebar beside the page


if __name__ == '__main__':
    unittest.main(verbosity=2)
