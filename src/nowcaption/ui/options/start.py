"""More options' Start and shortcuts page: starting NowCaption at login and its keyboard shortcuts,
through the desktop's portals (the app's set_autostart and set_shortcuts), and NowCaption in the file
manager's Open with list (desktop/open_with.py). These act at once."""
from __future__ import annotations

import os

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, GLib, Gtk

from ...desktop import open_with, portal
from ...settings import APP_ID
from ..weak import weakly
from .page import OptionsPage

READY = 'Captions are ready straight away'
OPEN_WITH = 'For the video, sound and text files NowCaption reads. What opens them on a double click stays the same'


class StartPage(OptionsPage):
    """Start and shortcuts: Start when you log in, Keyboard shortcuts and Change the keys, and the
    commands any desktop can run from a shortcut of its own."""

    NAME, TITLE = 'start', 'Start and shortcuts'

    def __init__(self, app, chosen, on_change) -> None:
        """See OptionsPage."""
        super().__init__(app, chosen, on_change)
        self.quiet = False  # set while a switch is set from here, not by the user
        group = Adw.PreferencesGroup()
        self.login_row = Adw.SwitchRow(title='Start when you log in', subtitle=READY)
        self.login_row.set_active(app.starts_at_login())
        self.login_row.connect('notify::active', weakly(self.on_login))
        group.add(self.login_row)
        self.keys_row = Adw.SwitchRow(title='Keyboard shortcuts')
        self.keys_row.set_active(app.settings.get('shortcuts'))
        self.keys_row.connect('notify::active', weakly(self.on_keys))
        group.add(self.keys_row)
        change = Gtk.Button(label='Change…', valign=Gtk.Align.CENTER)
        change.connect('clicked', weakly(self.on_change_keys))
        self.change_row = Adw.ActionRow(title='Change the keys', subtitle='In your desktop\'s settings',
                                        activatable_widget=change)
        self.change_row.add_suffix(change)
        group.add(self.change_row)
        self.add(group)
        command = self.launch_command()
        self.add(Adw.PreferencesGroup(
            description=f'Any desktop can also run these from a shortcut of its own: “{command} --toggle” '
                        f'shows or hides the captions, “{command} --pause” pauses them.'))
        files = Adw.PreferencesGroup()
        self.open_row = Adw.SwitchRow(title='Show in Open with')
        self.open_row.set_active(open_with.is_on())
        self.open_row.connect('notify::active', weakly(self.on_open_with))
        files.add(self.open_row)
        self.add(files)
        self.show_open_with()
        self.show_shortcuts()

    @staticmethod
    def launch_command() -> str:
        """What a desktop shortcut runs to reach this NowCaption: the Flatpak, the AppImage
        (it has no command of its own) or the installed `nowcaption`."""
        if portal.in_flatpak():
            return f'flatpak run {APP_ID}'
        return os.environ.get('APPIMAGE') or 'nowcaption'

    def on_login(self, row, pspec):
        """The login switch: ask the desktop to start NowCaption at login, or not (unless set from here)."""
        if self.quiet:
            return
        row.set_sensitive(False)  # until the desktop answers
        self.app.set_autostart(row.get_active(), weakly(self.login_answered))

    def login_answered(self, on: bool, message: str) -> None:
        """The desktop answered: whether NowCaption now starts at login, and why not as asked
        ('' when it is)."""
        self.quiet = True
        self.login_row.set_active(on)
        self.quiet = False
        self.login_row.set_sensitive(True)
        self.login_row.set_subtitle(GLib.markup_escape_text(message) if message else READY)

    def on_open_with(self, row, pspec):
        """The Open with switch: add NowCaption to the file manager's Open with list, or take it away
        (unless set from here)."""
        if self.quiet:
            return
        why = ''
        try:
            if row.get_active():
                on, why = open_with.turn_on(APP_ID)
            else:
                open_with.turn_off()
                on = False
        except (OSError, ValueError, GLib.Error) as e:
            on, why = open_with.is_on(), f'Could not change Open with: {e}'
        self.quiet = True
        row.set_active(on)
        self.quiet = False
        self.show_open_with(why)

    def show_open_with(self, why: str = '') -> None:
        """Say what the Open with switch does, or why it cannot do it here."""
        if not why and not open_with.is_on():
            why = open_with.desktop_id(APP_ID)[1]
            self.open_row.set_sensitive(not why)
        self.open_row.set_subtitle(GLib.markup_escape_text(why or OPEN_WITH))

    def on_keys(self, row, pspec):
        """The shortcuts switch: turn the keyboard shortcuts on or off (unless set from here)."""
        if not self.quiet:
            self.app.set_shortcuts(row.get_active())

    def on_change_keys(self, button):
        """Change…: open the desktop's own settings for NowCaption's keys."""
        if self.app.shortcuts:
            self.app.shortcuts.configure()

    def show_shortcuts(self) -> None:
        """Say which keys the shortcuts have, or why there are none."""
        keys = self.app.shortcuts
        on = self.app.settings.get('shortcuts')
        if not on:
            text = 'Show or hide and pause the captions from any app'
        elif not keys:
            text = 'Not available: NowCaption is not on a session bus'
        elif keys.error and not keys.bound:
            text = keys.error
        elif keys.bound:
            names = dict((sid, text) for sid, text, _ in keys.SHORTCUTS)
            text = ' · '.join(f'{keys.bound.get(sid) or "No key"}: {names[sid].lower()}' for sid in names)
        else:
            text = 'Asking your desktop…'
        self.keys_row.set_subtitle(GLib.markup_escape_text(text))
        self.change_row.set_visible(bool(on and keys and keys.available and keys.can_configure))
