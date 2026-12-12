"""Rows the pages of More options share: a dropdown and a list of radio buttons, each bound to a
choice (a stateful action in the window's group 'options', see page.py)."""
from __future__ import annotations

from collections.abc import Iterable

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gio, GLib, Gtk

from ..weak import weakly

Option = tuple[str, str, 'str | None']  # (value, title, subtitle)


class ChoiceRow(Adw.ComboRow):
    """A dropdown row for a choice. Each option is listed with its subtitle under it and a tick on
    the chosen one. Choosing one activates action, as a radio button bound to it would, and a new
    state of action shows here. With describe, the row's own subtitle is the chosen option's."""

    def __init__(self, title: str, action: Gio.SimpleAction, options: Iterable[Option],
                 subtitle: str | None = None, describe: bool = False) -> None:
        """title, subtitle: the row's; action: the choice's stateful action, whose state is one of
        the options' values; options: (value, title, subtitle) each."""
        super().__init__(title=title, subtitle=subtitle)
        self.action, self.describe, self.quiet = action, describe, False
        self.values, self.subtitles = [], []
        factory = Gtk.SignalListItemFactory()
        factory.connect('setup', on_setup)
        factory.connect('bind', weakly(self.on_bind))
        self.set_list_factory(factory)
        self.connect('notify::selected', weakly(self.on_selected))
        action.connect('notify::state', weakly(self.on_state))
        self.set_options(options)

    def set_options(self, options: Iterable[Option]) -> None:
        """List these options, with the action's state chosen."""
        options = list(options)
        self.values = [value for value, _, _ in options]
        self.subtitles = [subtitle for _, _, subtitle in options]
        self.quiet = True  # a new list chooses its first option until the state is shown
        self.set_model(Gtk.StringList.new([title for _, title, _ in options]))
        self.quiet = False
        self.show_state()

    def value(self) -> str | None:
        """The value of the option chosen in the list, or None."""
        i = self.get_selected()
        return self.values[i] if 0 <= i < len(self.values) else None

    def show_state(self) -> None:
        """Choose the action's state in the list (nothing, if it is not listed)."""
        state = self.action.get_state().get_string()
        self.quiet = True
        self.set_selected(self.values.index(state) if state in self.values else Gtk.INVALID_LIST_POSITION)
        self.quiet = False
        if self.describe:
            i = self.get_selected()
            subtitle = self.subtitles[i] if 0 <= i < len(self.subtitles) else None
            self.set_subtitle(GLib.markup_escape_text(subtitle or ''))

    def on_selected(self, row, pspec):
        """An option chosen in the list: activate the action with it, unless it was set from here."""
        value = self.value()
        if not self.quiet and value is not None and value != self.action.get_state().get_string():
            self.action.activate(GLib.Variant('s', value))

    def on_state(self, action, pspec):
        """The action's state changed (chosen here or on the page, or applied): show it."""
        self.show_state()

    def on_bind(self, factory, item):
        """Show an option in the list: its title, with its subtitle under it."""
        box = item.get_child()
        title = box.get_first_child().get_first_child()
        subtitle, tick = title.get_next_sibling(), box.get_last_child()
        position = item.get_position()
        title.set_label(item.get_item().get_string())
        text = self.subtitles[position] if position < len(self.subtitles) else None
        subtitle.set_label(text or '')
        subtitle.set_visible(bool(text))
        tick.set_opacity(1 if item.get_selected() else 0)


def on_setup(factory, item):
    """A new place in a dropdown's list: a title, a subtitle under it, and a tick shown while its
    option is the one chosen (a custom list loses the dropdown's own tick)."""
    title = Gtk.Label(xalign=0)
    subtitle = Gtk.Label(xalign=0, wrap=True, max_width_chars=36, css_classes=['dim-label', 'caption'])
    text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, valign=Gtk.Align.CENTER)
    text.append(title)
    text.append(subtitle)
    tick = Gtk.Image(icon_name='object-select-symbolic', valign=Gtk.Align.CENTER,
                     accessible_role=Gtk.AccessibleRole.PRESENTATION)
    box = Gtk.Box(spacing=12)
    box.append(text)
    box.append(tick)
    item.set_child(box)
    item.connect('notify::selected', lambda item, pspec: tick.set_opacity(1 if item.get_selected() else 0))


def radio_rows(group: Adw.PreferencesGroup, action: str, options: Iterable[Option],
               icons: Iterable[str] = ()) -> list[Adw.ActionRow]:
    """A row in group for each option, chosen with a radio button bound to action (such as
    'options.source'), and with icons (an icon name for each option), that icon after its radio
    button. Returns the rows."""
    first, rows, icons = None, [], list(icons)
    for i, (value, title, subtitle) in enumerate(options):
        check = Gtk.CheckButton(action_name=action, action_target=GLib.Variant('s', value), valign=Gtk.Align.CENTER)
        if first:
            check.set_group(first)
        first = first or check
        row = Adw.ActionRow(title=title, subtitle=subtitle, activatable_widget=check)
        if i < len(icons):  # a prefix goes in front of those added before it
            row.add_prefix(Gtk.Image(icon_name=icons[i], pixel_size=24,
                                     accessible_role=Gtk.AccessibleRole.PRESENTATION))
        row.add_prefix(check)
        group.add(row)
        rows.append(row)
    return rows
