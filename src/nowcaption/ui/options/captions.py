"""More options' Captions page: what to listen to, the language spoken, and starting to listen
again. Live translation adds its row here too (captions_language_row)."""
from __future__ import annotations

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, GLib, Gtk

from .page import OptionsPage
from .rows import ChoiceRow, radio_rows

SOURCES = (('desktop', 'Desktop audio', 'Everything your computer plays'),
           ('mic', 'Microphone', 'Your microphone, for the people around you'))


class CaptionsPage(OptionsPage):
    """Captions: Listen to (desktop audio or the microphone) and Language spoken, both choices
    that wait for Apply, and Start again, which listens again at once."""

    NAME, TITLE = 'captions', 'Captions'
    SETTINGS = {'source': 'source', 'language': 'language'}

    def __init__(self, app, chosen, on_change) -> None:
        """See OptionsPage."""
        super().__init__(app, chosen, on_change)
        listen = Adw.PreferencesGroup(title='Listen to')
        radio_rows(listen, 'options.source', SOURCES)
        self.add(listen)
        self.language = Adw.PreferencesGroup(title='Language')
        self.spoken_items = None
        self.spoken = ChoiceRow('Language spoken', chosen.lookup_action('language'), (),
                                subtitle='Captions are written in the language spoken')
        self.language.add(self.spoken)
        shown = self.captions_language_row()
        if shown:
            self.language.add(shown)
        self.add(self.language)
        self.add(self.again_group())
        self.show_spoken()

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
