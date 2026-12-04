"""The rows of buttons in the caption box's menu: text size and background (− and + with the value
between), the text colours and the positions. They are buttons, not menu items, because GTK closes
a menu when one of its items is chosen, and these are pressed several times. Each function returns
its row and the label that shows the row's value; CaptionMenu puts them in the menu."""
from __future__ import annotations

import gi

gi.require_version('Gtk', '4.0')
from gi.repository import GLib, Gtk

from ...style import COLOURS, POSITIONS

INDENT = 12  # px: the rows start where the submenus' item labels do
# The widest value ("60 px", "100%") fits this many characters, so a value keeps one width and the
# + button beside it stays put while it is pressed.
VALUE_CHARS = 6


def stepper_row(title: str, buttons: tuple[tuple[str, str, str], ...]) -> tuple[Gtk.Box, Gtk.Label]:
    """A row such as Text size: its title, then −, the value and +. buttons: (tooltip, action,
    sign) for − and for +; the tooltip is also what a screen reader says for the button."""
    row = Gtk.Box(spacing=2, margin_start=INDENT, margin_end=6, css_classes=['menu-row'])
    row.append(Gtk.Label(label=title, xalign=0, hexpand=True, margin_end=12))
    value = Gtk.Label(width_chars=VALUE_CHARS, max_width_chars=VALUE_CHARS, xalign=0.5,
                      css_classes=['numeric'])  # in the text's colour: greyed out, it looked disabled
    for i, (tooltip, action, sign) in enumerate(buttons):
        button = Gtk.Button(label=sign, action_name=action, tooltip_text=tooltip, css_classes=['flat', 'stepper'],
                            valign=Gtk.Align.CENTER)
        button.update_property([Gtk.AccessibleProperty.LABEL], [tooltip])
        row.append(button)
        if i == 0:
            row.append(value)
    return row, value


def titled(title: str, choices: Gtk.Box) -> tuple[Gtk.Box, Gtk.Label]:
    """A row of choices under a line with its title, and the chosen one's name on the right."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_start=INDENT, margin_end=6,
                  margin_top=6, margin_bottom=4)
    line = Gtk.Box()
    line.append(Gtk.Label(label=title, xalign=0, hexpand=True, margin_end=12))
    value = Gtk.Label(margin_end=6)
    line.append(value)
    box.append(line)
    box.append(choices)
    return box, value


def colour_row() -> tuple[Gtk.Box, Gtk.Label]:
    """Text colour: a dot for each colour. The chosen dot has a ring and a tick, so it does not
    rely on telling colours apart."""
    dots = Gtk.Box(spacing=1)
    for name, (label, _) in COLOURS.items():
        tick = Gtk.Image(icon_name='object-select-symbolic', pixel_size=12, css_classes=['tick'],
                         hexpand=True, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        swatch = Gtk.Box(css_classes=['colour-swatch', f'colour-{name}'],
                         halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        swatch.append(tick)
        button = Gtk.ToggleButton(child=swatch, action_name='app.colour', action_target=GLib.Variant('s', name),
                                  tooltip_text=label, css_classes=['flat', 'colour-dot'])
        button.update_property([Gtk.AccessibleProperty.LABEL], [label])
        dots.append(button)
    return titled('Text colour', dots)


def position_row() -> tuple[Gtk.Box, Gtk.Label]:
    """Position: a little screen for each position, showing where the captions go."""
    icons = Gtk.Box(spacing=2)
    for name, label in POSITIONS.items():
        screen = Gtk.Box(css_classes=['screen'], halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        strip = Gtk.Box(css_classes=['strip', 'across' if name in ('top', 'bottom') else
                                     'down' if name in ('left', 'right') else 'floating'],
                        hexpand=True, vexpand=name in ('left', 'right'),
                        halign={'left': Gtk.Align.START, 'right': Gtk.Align.END,
                                'floating': Gtk.Align.CENTER}.get(name, Gtk.Align.FILL),
                        valign={'top': Gtk.Align.START, 'left': Gtk.Align.FILL,
                                'right': Gtk.Align.FILL}.get(name, Gtk.Align.END))
        screen.append(strip)
        button = Gtk.ToggleButton(child=screen, action_name='app.position', tooltip_text=label,
                                  action_target=GLib.Variant('s', name), css_classes=['flat', 'position'])
        button.update_property([Gtk.AccessibleProperty.LABEL], [label])
        icons.append(button)
    return titled('Position', icons)
