"""More options' Captions page: what to listen to (the desktop's sound, the microphone, or one app
picked from those playing sound, and beside it a second one), the characters Chinese is written in,
sound labels, and starting to listen again. The language spoken is in the captions' menu. Live
translation adds its row here (captions_language_row)."""
from __future__ import annotations

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gdk, GLib, Gtk

from ... import engine
from ..weak import weakly
from .page import OptionsPage
from .rows import ChoiceRow, radio_rows

SOURCES = (('desktop', 'Desktop audio', 'Everything your computer plays'),
           ('mic', 'Microphone', 'Your microphone, for the people around you'),
           ('app', 'One app', 'Just the app you choose, such as Discord or a web browser'))
APPS_EVERY_S = 2  # while the apps are listed, they are looked at again this often
NO_ICON = 'audio-x-generic-symbolic'
SOUNDS_NOTE = 'Sounds such as [Laughter], [Music] or [Doorbell], in the captions as they happen'
APPS_NOTE = 'Apps with sound now. Captions follow the app you choose, even when its sound stops and starts again.'
NO_APPS = ('No app is playing sound right now. Start the sound in the app you want, such as a call or a '
           'video, and it shows here.')
TWO_NOTE = ('A call and a game never share a line. Off by default: it only helps when the voices come from two apps, '
            'and uses about twice the processor time.')
SECOND_NOTE = ("Choose the second app below. Each app's captions show with its name, and a quiet app takes no space. "
               'The captions have at least two rows.')
NO_SECOND = 'No other app is playing sound right now. Start the sound in the second app, and it shows here.'

CHINESE = 'zh'
# Write Chinese in (the setting chinese_script, engine/chinese_script.py): value, title, what it writes
SCRIPTS = (('simplified', 'Simplified', 'As the speech model writes it: 软件, 信息'),
           ('taiwan', 'Traditional (Taiwan)', "Taiwan's characters and words: 軟體, 資訊"),
           ('hong-kong', 'Traditional (Hong Kong)', "Hong Kong's characters and words: 軟件, 滑鼠"))
SCRIPT_NOTE = 'For the captions, the transcript and subtitle files. Lines already kept stay as they are.'


class CaptionsPage(OptionsPage):
    """Captions: Listen to (desktop audio, the microphone or one app), the app, a second app beside it
    (off by default; it shows while One app is chosen), Write Chinese in and Sound labels, choices that
    wait for Apply, and Start again, which listens again at once.
    Sound labels show only where the sound model is (see engine.sound_model_dir), Write Chinese in
    only while Chinese is on this computer or chosen."""

    NAME, TITLE = 'captions', 'Captions'
    # The app comes before the source: Apply then starts listening to the app chosen with it once.
    SETTINGS = {'second-app': 'second_app', 'two-apps': 'two_apps', 'source-app': 'source_app', 'source': 'source',
                'sound-labels': 'sound_labels', 'chinese-script': 'chinese_script'}

    def __init__(self, app, chosen, on_change) -> None:
        """See OptionsPage."""
        super().__init__(app, chosen, on_change)
        listen = Adw.PreferencesGroup(title='Listen to')
        radio_rows(listen, 'options.source', SOURCES)
        self.add(listen)
        self.apps = Adw.PreferencesGroup(title='App')
        self.app_rows, self.apps_shown, self.apps_timer = [], None, None
        self.add(self.apps)
        self.later: list[Adw.PreferencesGroup] = []  # the groups under the apps
        self.second = self.two_row = None  # the second app's group and its switch, once One app is chosen
        self.second_rows, self.second_shown = [], None
        for name in ('source', 'source-app', 'second-app', 'two-apps'):
            chosen.lookup_action(name).connect('notify::state', weakly(self.on_source))
        self.show_apps_group()
        shown = self.captions_language_row()
        if shown:
            language = Adw.PreferencesGroup(title='Language')
            language.add(shown)
            self.later.append(language)
        self.later.append(self.chinese_group())
        self.sounds_row = None
        if engine.sound_model_dir() is not None:
            self.later.append(self.sounds_group())
        self.later.append(self.again_group())
        for group in self.later:
            self.add(group)

    def apply(self) -> None:
        """Use this page's choices (see OptionsPage). While two apps are captioned, or are to be,
        listening starts again once for them all."""
        if self.choice('two-apps') == 'True' or self.app.settings.get('two_apps'):
            with self.app.one_start():
                super().apply()
        else:
            super().apply()

    # --- the app listened to -----------------------------------------------------------------

    def on_source(self, action, pspec):
        """Listen to, or an app, changed here or with Apply: the apps show while one app is chosen."""
        self.show_apps_group()
        if self.apps_timer and action.get_name() != 'source':
            self.show_second()

    def show_apps_group(self) -> None:
        """Show the apps, kept up to date, while One app is chosen; hide them otherwise."""
        wanted = self.choice('source') == 'app'
        self.apps.set_visible(wanted)
        if wanted and self.second is None:
            self.add_second_group()
        if self.second:
            self.second.set_visible(wanted)
        if wanted and not self.apps_timer:
            self.show_apps()
            self.apps_timer = GLib.timeout_add_seconds(APPS_EVERY_S, weakly(self.show_apps))
        elif not wanted and self.apps_timer:
            GLib.source_remove(self.apps_timer)
            self.apps_timer = None

    def show_apps(self) -> bool:
        """List the apps with sound now, and the app chosen even when it has none. Keeps the timer
        that calls it again."""
        try:
            found, problem = engine.playing_apps(), ''
        except engine.PulseError as e:
            found, problem = [], str(e)
        listed = self.app_options(found)
        if (listed, problem) != self.apps_shown:
            self.apps_shown = (listed, problem)
            self.fill_apps(listed, problem)
        self.found = found
        self.show_second()
        return True

    def app_options(self, found: list[engine.App], name: str = 'source-app') -> list[tuple[str, str, str, str]]:
        """(value, title, subtitle, icon) for each app found, and for the app chosen (the choice name)
        if it is not among them."""
        chosen = self.choice(name)
        options = []
        for app in found:
            key = chosen if app.key.casefold() == chosen.casefold() else app.key
            options.append((key, app.title, 'Playing now' if app.playing else 'Paused', self.icon(app.icons)))
        if chosen and chosen not in [key for key, *_ in options]:
            options.append((chosen, engine.app_title(chosen), 'Not playing now', self.icon((chosen.lower(),))))
        return options

    def fill_apps(self, options: list[tuple[str, str, str, str]], problem: str) -> None:
        """Show these apps, each a radio button with its icon, and a note on them."""
        for row in self.app_rows:
            self.apps.remove(row)
        texts = [(key, GLib.markup_escape_text(title), subtitle) for key, title, subtitle, _ in options]
        self.app_rows = radio_rows(self.apps, 'options.source-app', texts, [icon for *_, icon in options])
        if problem:
            note = f'NowCaption could not ask the sound server which apps have sound: {problem}.'
        else:
            note = APPS_NOTE if options else NO_APPS
        self.apps.set_description(note)

    # --- a second app -------------------------------------------------------------------------

    def add_second_group(self) -> None:
        """The second app's switch, and while it is on, the apps to choose it from: under the first app's."""
        self.two_row = Adw.SwitchRow(title='Caption a second app separately', subtitle=TWO_NOTE)
        self.two_row.set_active(self.choice('two-apps') == 'True')
        self.two_row.connect('notify::active', weakly(self.on_two_switch))
        self.second = Adw.PreferencesGroup(title='Second app')
        self.second.add(self.two_row)
        for group in self.later:  # a page only adds at its end
            self.remove(group)
        for group in (self.second, *self.later):
            self.add(group)

    def on_two_switch(self, row, pspec):
        """The switch turned: choose it, so Apply uses it."""
        value = str(row.get_active())
        if value != self.choice('two-apps'):
            self.chosen.lookup_action('two-apps').activate(GLib.Variant('s', value))

    def show_second(self) -> None:
        """Show the switch as chosen, and while it is on, the apps with sound but the first one."""
        on = self.choice('two-apps') == 'True'
        if self.two_row.get_active() != on:
            self.two_row.set_active(on)
        first = self.choice('source-app').casefold()
        listed = [option for option in self.app_options(self.found, 'second-app')
                  if option[0].casefold() != first] if on else []
        if (on, listed) == self.second_shown:
            return
        self.second_shown = on, listed
        for row in self.second_rows:
            self.second.remove(row)
        texts = [(key, GLib.markup_escape_text(title), subtitle) for key, title, subtitle, _ in listed]
        self.second_rows = radio_rows(self.second, 'options.second-app', texts, [icon for *_, icon in listed])
        self.second.set_description((SECOND_NOTE if listed else NO_SECOND) if on else None)

    @staticmethod
    def icon(names) -> str:
        """The first of these icons the icon theme has, else a sound icon."""
        theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        return next((name for name in names if name and theme.has_icon(name)), NO_ICON)

    def close(self) -> None:
        """The window is closing: stop looking at the apps."""
        if self.apps_timer:
            GLib.source_remove(self.apps_timer)
            self.apps_timer = None

    # --- Show captions in -------------------------------------------------------------------

    def captions_language_row(self) -> Adw.PreferencesRow | None:
        """Show captions in: the language the captions are shown in, for live translation; None until
        NowCaption translates."""
        return None

    # --- Write Chinese in ---------------------------------------------------------------------

    def chinese_group(self) -> Adw.PreferencesGroup:
        """Chinese: the characters it is written in, a dropdown for the choice 'chinese-script', each
        way described. Shown only for Chinese (show_chinese)."""
        self.script_row = ChoiceRow('Write Chinese in', self.chosen.lookup_action('chinese-script'), SCRIPTS,
                                    describe=True)
        self.chinese = Adw.PreferencesGroup(title='Chinese', description=SCRIPT_NOTE)
        self.chinese.add(self.script_row)
        self.show_chinese()
        return self.chinese

    def show_chinese(self) -> None:
        """Show Write Chinese in while Chinese is on this computer or is the language chosen; hide it
        otherwise. What is chosen stays either way, and changes only Chinese."""
        codes = [code for code, *_ in self.app.languages_spoken()]
        self.chinese.set_visible(CHINESE in codes or self.app.settings.get('language') == CHINESE)

    # --- Sound labels -------------------------------------------------------------------------

    def sounds_group(self) -> Adw.PreferencesGroup:
        """Sound labels: a switch for the choice 'sound-labels' ('True' or 'False')."""
        self.sounds_row = Adw.SwitchRow(title='Sound labels', subtitle=SOUNDS_NOTE)
        self.sounds_row.set_active(self.choice('sound-labels') == 'True')
        self.sounds_row.connect('notify::active', weakly(self.on_sounds_switch))
        self.chosen.lookup_action('sound-labels').connect('notify::state', weakly(self.on_sounds_state))
        group = Adw.PreferencesGroup(title='Sounds')
        group.add(self.sounds_row)
        return group

    def on_sounds_switch(self, row, pspec):
        """The switch turned: choose it, so Apply uses it."""
        value = str(row.get_active())
        if value != self.choice('sound-labels'):
            self.chosen.lookup_action('sound-labels').activate(GLib.Variant('s', value))

    def on_sounds_state(self, action, pspec):
        """The choice changed (here, or applied): the switch shows it."""
        on = action.get_state().get_string() == 'True'
        if self.sounds_row.get_active() != on:
            self.sounds_row.set_active(on)

    # --- Start again --------------------------------------------------------------------------

    @staticmethod
    def again_group() -> Adw.PreferencesGroup:
        """Start again: an action, not a choice, so it listens again at once, without Apply."""
        restart = Gtk.Button(label='Restart', action_name='app.restart-listening', valign=Gtk.Align.CENTER)
        again = Adw.ActionRow(title='Start again', subtitle='After a problem, or when you change sound devices',
                              activatable_widget=restart)
        again.add_suffix(restart)
        group = Adw.PreferencesGroup()
        group.add(again)
        return group
