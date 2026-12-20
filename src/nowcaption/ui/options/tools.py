"""More options' Tools page: what NowCaption does besides captions, each in a window of its own. A
row opens it at once, with nothing to apply."""
from __future__ import annotations

from typing import NamedTuple

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gtk

from .page import OptionsPage


class Tool(NamedTuple):
    """One row: its title, what it is for, its icon, and the app's action that opens it."""
    title: str
    about: str
    icon: str
    action: str


TOOLS = (
    Tool('Teleprompter', 'A script that scrolls with your voice, or at a steady speed', 'format-justify-left-symbolic',
         'app.teleprompter'),
    Tool('Subtitles from a file', 'Make subtitles for a video or sound file, without playing it',
         'video-x-generic-symbolic', 'app.file-subtitles'),
)


class ToolsPage(OptionsPage):
    """Tools: a row for each, with a button that opens it (a click anywhere on the row does too)."""

    NAME, TITLE = 'tools', 'Tools'

    def __init__(self, app, chosen, on_change) -> None:
        """See OptionsPage."""
        super().__init__(app, chosen, on_change)
        group = Adw.PreferencesGroup()
        for tool in TOOLS:
            button = Gtk.Button(label='Open', action_name=tool.action, valign=Gtk.Align.CENTER)
            button.update_property([Gtk.AccessibleProperty.LABEL], [f'Open {tool.title}'])
            row = Adw.ActionRow(title=tool.title, subtitle=tool.about, activatable_widget=button)
            row.add_prefix(Gtk.Image(icon_name=tool.icon, pixel_size=24,
                                     accessible_role=Gtk.AccessibleRole.PRESENTATION))
            row.add_suffix(button)
            group.add(row)
        self.add(group)
