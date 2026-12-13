"""More options' Captions page: what to listen to (the desktop's sound, the microphone, or one app
picked from those playing sound), the language spoken, sound labels, and starting to listen again.
Live translation adds its row here too (captions_language_row)."""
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


class CaptionsPage(OptionsPage):
    """Captions: Listen to (desktop audio, the microphone or one app), the app, Language spoken
    and Sound labels, choices that wait for Apply, and Start again, which listens again at once.
    Sound labels show only where the sound model is (see engine.sound_model_dir)."""

    NAME, TITLE = 'captions', 'Captions'
    # The app comes before the source: Apply then starts listening to the app chosen with it once.
    SETTINGS = {'source-app': 'source_app', 'source': 'source', 'language': 'language',
                'sound-labels': 'sound_labels'}

    def __init__(self, app, chosen, on_change) -> None:
        """See OptionsPage."""
        super().__init__(app, chosen, on_change)
        listen = Adw.PreferencesGroup(title='Listen to')
        radio_rows(listen, 'options.source', SOURCES)
        self.add(listen)
        self.apps = Adw.PreferencesGroup(title='App')
        self.app_rows, self.apps_shown, self.apps_timer = [], None, None
        self.add(self.apps)
        chosen.lookup_action('source').connect('notify::state', weakly(self.on_source))
        self.show_apps_group()
        self.language = Adw.PreferencesGroup(title='Language')
        self.spoken_items = None
        self.spoken = ChoiceRow('Language spoken', chosen.lookup_action('language'), (),
                                subtitle='Captions are written in the language spoken')
        self.language.add(self.spoken)
        shown = self.captions_language_row()
        if shown:
            self.language.add(shown)
        self.add(self.language)
        self.sounds_row = None
        if engine.sound_model_dir() is not None:
            self.add(self.sounds_group())
        self.add(self.again_group())
        self.show_spoken()

    # --- the app listened to -----------------------------------------------------------------

    def on_source(self, action, pspec):
        """Listen to changed here or with Apply: the apps show while one app is chosen."""
        self.show_apps_group()

    def show_apps_group(self) -> None:
        """Show the apps, kept up to date, while One app is chosen; hide them otherwise."""
        wanted = self.choice('source') == 'app'
        self.apps.set_visible(wanted)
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
        return True

    def app_options(self, found: list[engine.App]) -> list[tuple[str, str, str, str]]:
        """(value, title, subtitle, icon) for each app found, and for the app chosen if it is not
        among them."""
        chosen = self.choice('source-app')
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
        """Show captions in: the language the captions are shown in, for live translation. Its
        row goes in the Language group, under Language spoken; None until NowCaption translates."""
        return None

    # --- the language spoken ------------------------------------------------------------------

    def show_spoken(self) -> None:
        """List English and the languages installed. A language removed meanwhile is no longer
        chosen: the choice goes back to the one the captions use."""
        spoken = self.app.languages_spoken()
        if spoken == self.spoken_items:
            return
        self.spoken_items = spoken
        if self.choice('language') not in {code for code, _, _ in spoken}:
            in_use = str(self.app.settings.get('language'))
            self.chosen.lookup_action('language').set_state(GLib.Variant('s', in_use))
        self.spoken.set_options(spoken)

    def pick_language(self, code: str) -> None:
        """A language was just downloaded: choose it here, so Apply uses it."""
        self.show_spoken()
        if code in {c for c, _, _ in self.spoken_items}:
            self.chosen.lookup_action('language').activate(GLib.Variant('s', code))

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
