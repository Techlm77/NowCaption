"""What every page of More options has in common: its place in the sidebar, the choices it owns,
and how they wait for Apply. The pages are in modules of their own (captions.py, languages.py…)."""
from __future__ import annotations

from collections.abc import Callable

import gi

gi.require_version('Adw', '1')
from gi.repository import Adw, Gio, GLib

from ..weak import weakly


class OptionsPage(Adw.PreferencesPage):
    """A page of More options, shown when NAME is chosen in the sidebar, under TITLE. Its choices
    are the settings in SETTINGS (action name: settings key), each a stateful action in the
    window's group 'options', so its widgets can bind to options.<name>. A choice shows on the
    page first (show_choices) and reaches the captions only when the window's Apply calls apply();
    closing the window drops it. What is not a choice to compare, such as a download, a page does
    at once."""

    NAME = ''
    TITLE = ''
    SETTINGS: dict[str, str] = {}

    def __init__(self, app, chosen: Gio.SimpleActionGroup, on_change: Callable[[], None]) -> None:
        """app: the NowCaption application; chosen: the window's group of choices, which the page
        adds its own to; on_change: called after one of them changes (the window shows Apply)."""
        super().__init__(title=self.TITLE)
        self.app, self.chosen, self.on_change = app, chosen, on_change
        for name, key in self.SETTINGS.items():
            action = Gio.SimpleAction.new_stateful(name, GLib.VariantType.new('s'),
                                                   GLib.Variant('s', str(app.settings.get(key))))
            action.connect('activate', weakly(self.on_choice))
            chosen.add_action(action)

    def choice(self, name: str) -> str:
        """What is chosen here for the action name (see SETTINGS), as a string."""
        return self.chosen.lookup_action(name).get_state().get_string()

    def choices(self) -> dict[str, str]:
        """What is chosen on this page: action name -> value."""
        return {name: self.choice(name) for name in self.SETTINGS}

    def changed(self) -> dict[str, str]:
        """The choices on this page that differ from what the captions use."""
        return {name: value for name, value in self.choices().items()
                if value != str(self.app.settings.get(self.SETTINGS[name]))}

    def on_choice(self, action, value):
        """A choice made here: show it, until Apply uses it for the captions."""
        action.set_state(value)
        self.show_choices()
        self.on_change()

    def show_choices(self) -> None:
        """Show the choices where they show before Apply (the Look page's sample). Nothing by default."""

    def apply(self) -> None:
        """Use this page's choices for the captions: only those that changed, so choosing the same
        source again does not restart capture."""
        for name, value in self.changed().items():
            self.app.lookup_action(name).activate(GLib.Variant('s', value))
        self.show_choices()

    def close(self) -> None:
        """The window is closing: let go of what the page put outside it. Nothing by default."""
