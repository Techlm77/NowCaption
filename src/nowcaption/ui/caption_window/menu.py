"""The caption box's menu: the app's menu model in a popover whose submenus (Appearance, Position,
History) open beside it, with rows of buttons that keep it open (menu_rows.py: text size,
background, text colour and position), pointed toward the room on the screen, never taller than
the screen, and opened by a right-click or a long press. It reads the window's place and size, and
changes nothing but the menu, except that a docked strip holds its room while the menu is open
(Docking.hold)."""
from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

import gi

gi.require_version('Gtk', '4.0')
from gi.repository import Gdk, GLib, Gtk

from ...style import COLOURS, POSITIONS, STEPPERS
from . import layer_shell
from .menu_rows import colour_row, position_row, stepper_row

if TYPE_CHECKING:  # for annotations only
    from .window import CaptionWindow

SCREEN_MARGIN = 8  # px the menu keeps from the screen's edges
KEYBOARD_BACK_MS = 150  # after the menu closes, before the keyboard goes back (KDE)


class CaptionMenu:
    """The menu that belongs to the caption box. The app builds its model (build_menu); this
    fills the model's custom items, shows the current values in them, and points and opens it."""

    def __init__(self, window: CaptionWindow) -> None:
        self.window = window
        self.shown_before: set = set()  # NowCaption's other windows on screen when the menu opened
        self.popover: Gtk.PopoverMenu | None = None
        self.update_menu(window.layer and window.monitor_count() > 1)

    def update_menu(self, several_screens: bool) -> None:
        """Set the menu, with the text size, background, text colour and position rows as buttons
        that keep it open, in the submenus that hold them.

        A new menu each time, never a new model in the same one: GTK 4.14 (Ubuntu 24.04, and so the
        AppImage, built there) leaves the old model's menu listening to the popover's position after
        it is freed, so the next menu opening above instead of below (or beside) used freed memory
        and could crash NowCaption."""
        old = self.popover
        # NESTED: a submenu opens beside the menu, as a popover of its own, instead of sliding
        # into the menu's place, so the menu stays in view while Appearance's buttons are pressed
        self.popover = Gtk.PopoverMenu.new_from_model_full(
            self.window.app.build_menu(several_screens, self.window.layer), Gtk.PopoverMenuFlags.NESTED)
        self.popover.set_parent(self.window.box)
        self.popover.set_has_arrow(False)
        self.popover.set_position(old.get_position() if old else Gtk.PositionType.BOTTOM)
        self.popover.connect('closed', self.on_closed)
        if old:
            if old.get_visible():
                old.popdown()  # closed: gives the keyboard back
            old.unparent()
        rows = {name: stepper_row(title, buttons) for name, (title, *buttons) in STEPPERS.items()}
        rows['text-colour'] = colour_row()
        if self.window.layer:  # elsewhere the window manager places the window
            rows['position'] = position_row()
        self.values = {}
        for name, (row, value) in rows.items():
            self.add_row(row, name)
            self.values[name] = value
        self.show_values()

    def add_row(self, row: Gtk.Widget, name: str) -> None:
        """Put row where the menu has the custom item name: GTK looks for it in one menu at a
        time, and each submenu is a menu of its own."""
        for menu in self.menus():
            if menu.add_child(row, name):
                return

    def menus(self, widget: Gtk.Widget | None = None) -> Iterator[Gtk.PopoverMenu]:
        """The menu, then its submenus, found among the menu's widgets."""
        if widget is None:
            yield self.popover
            widget = self.popover
        child = widget.get_first_child()
        while child:
            if isinstance(child, Gtk.PopoverMenu):
                yield child
            yield from self.menus(child)
            child = child.get_next_sibling()

    def refresh_menu(self) -> None:
        """Build the menu again, for an item whose label changed."""
        self.update_menu(self.window.layer and self.window.monitor_count() > 1)

    def show_values(self) -> None:
        """Show the text size, background, text colour and position chosen now in their rows."""
        values, settings = self.values, self.window.settings
        values['text-size'].set_label(f"{settings.get('size')} px")
        values['background'].set_label(f"{round(settings.get('opacity') * 100)}%")
        values['text-colour'].set_label(COLOURS[settings.get('colour')][0])
        if 'position' in values:
            values['position'].set_label(POSITIONS[settings.get('position')])

    def point_menu(self, x: float, y: float) -> None:
        """Point the menu at x, y in the window, opening toward the room on the screen: away
        from a docked strip's edge, beside a docked column, and upwards from captions low on
        the screen. KWin squeezes a layer-shell menu that does not fit, or lets it run off the
        screen, rather than flipping it.

        A menu taller than the room there opens beside the pointer instead, moved up or down to
        fit the screen, and one taller than the screen scrolls. A floating window does not know
        where it is on the screen (Wayland), so there the menu opens beside the pointer, where the
        compositor slides it onto the screen, unless half the screen holds it: then it fits
        above or below the pointer, wherever the box is. Hyprland squeezed it there (the menu
        scrolled), and Sway let it run off the bottom of the screen."""
        win = self.window
        rect = Gdk.Rectangle()  # the menu belongs to the box, so use box coordinates
        w, h = win.box_width, win.box_height()
        screen = self.screen()
        tall, wide = self.menu_size()
        side, room, align = Gtk.PositionType.BOTTOM, None, Gtk.Align.FILL  # room: the menu's height there
        if win.edge == 'bottom':
            side, (rect.x, rect.y, rect.width, rect.height) = Gtk.PositionType.TOP, (int(x), 0, 1, 1)
            room = screen and screen.height - h
        elif win.edge == 'top':
            rect.x, rect.y, rect.width, rect.height = int(x), h - 1, 1, 1
            room = screen and screen.height - h
        elif win.edge in ('left', 'right'):
            side = Gtk.PositionType.RIGHT if win.edge == 'left' else Gtk.PositionType.LEFT
            rect.x, rect.y, rect.width, rect.height = w - 1 if win.edge == 'left' else 0, 0, 1, h
            room = screen and screen.height  # GTK lets the compositor slide it along the column
        else:
            bx, by = (win.x, win.y) if win.layer else (0, 0)
            rect.x, rect.y, rect.width, rect.height = int(x - bx), int(y - by), 1, 1
            if win.layer and screen:  # the overlay covers the screen, so x, y are on it
                side = Gtk.PositionType.TOP if y > screen.height / 2 else Gtk.PositionType.BOTTOM
                room = y if side == Gtk.PositionType.TOP else screen.height - y
                if tall + SCREEN_MARGIN > room:  # beside the pointer, as high as fits the screen
                    room, align = screen.height, Gtk.Align.START
                    left = x + wide + SCREEN_MARGIN > screen.width
                    side = Gtk.PositionType.LEFT if left else Gtk.PositionType.RIGHT
                    rect.y = int(max(SCREEN_MARGIN, min(y, screen.height - SCREEN_MARGIN - tall)) - by)
            elif screen and tall + SCREEN_MARGIN > screen.height / 2:
                side, room, align = Gtk.PositionType.RIGHT, screen.height, Gtk.Align.START
        self.fit_height(room, tall)
        self.popover.set_valign(align)
        self.popover.set_position(side)
        self.popover.set_pointing_to(rect)

    def screen(self) -> Gdk.Rectangle | None:
        """The size of the screen the captions are on, or None if there is none."""
        win = self.window
        surface = win.get_surface()
        monitor = win.monitor if win.layer or surface is None else \
            Gdk.Display.get_default().get_monitor_at_surface(surface) or win.monitor
        return monitor.get_geometry() if monitor else None

    def menu_size(self) -> tuple[int, int]:
        """The menu's full height and width, px, as if nothing limited its height."""
        child = self.popover.get_child()
        if isinstance(child, Gtk.ScrolledWindow):
            child.set_max_content_height(-1)
        frame = child.get_parent() if child else None  # the popover's contents, with its padding
        widget = frame or child
        if widget is None:
            return 0, 0
        return (widget.measure(Gtk.Orientation.VERTICAL, -1)[1],
                widget.measure(Gtk.Orientation.HORIZONTAL, -1)[1])

    def fit_height(self, room: float | None, tall: int) -> None:
        """Let the menu, tall px high in full, be no taller than room (px, less a margin),
        scrolling what does not fit."""
        child = self.popover.get_child()
        if isinstance(child, Gtk.ScrolledWindow) and room and tall + SCREEN_MARGIN > room:
            frame = tall - child.measure(Gtk.Orientation.VERTICAL, -1)[1]  # the padding around it
            child.set_max_content_height(max(1, int(room - SCREEN_MARGIN - frame)))

    def on_menu(self, gesture, n, x, y):
        """A right-click, or a long press (Pointer.on_long_press): open the menu at x, y. A docked
        strip keeps its room from other windows while the menu is open (Docking.reserve)."""
        win = self.window
        if win.layer:  # the menu takes the keyboard while it is open, so Esc and the arrow keys reach it
            # Exclusive, not on demand: Sway and Mango give an on-demand layer the keyboard only when
            # it is clicked, and the click that opened the menu came before the mode changed, so Esc
            # went to the window behind. on_closed gives the keyboard back whichever way it closes.
            shell = layer_shell.LayerShell
            shell.set_keyboard_mode(win, shell.KeyboardMode.EXCLUSIVE)
            win.docking.hold(True)
            self.shown_before = self.shown_windows()
        self.point_menu(x, y)
        if win.layer:  # let the compositor apply the keyboard mode first, or KWin closes the menu at once
            GLib.timeout_add(60, self.popup_held)
        else:
            self.popover.popup()

    def popup_held(self) -> bool:
        """Open the menu that on_menu readied. If the captions were hidden meanwhile it cannot open,
        and no 'closed' would come to give the keyboard back, so give it back now."""
        if self.window.get_mapped():
            self.popover.popup()
        else:
            self.on_closed(self.popover)
        return False

    def on_closed(self, popover):
        """The menu closed: give the keyboard back, and let a docked strip's room follow its size again."""
        win = self.window
        if win.layer:
            shell = layer_shell.LayerShell
            shell.set_keyboard_mode(win, shell.KeyboardMode.NONE)
            win.docking.hold(False)
            # KWin keeps the keyboard on the captions all the same (see desktop.KeyboardReturn); once
            # it has settled after the menu, hand it to the window that had it
            GLib.timeout_add(KEYBOARD_BACK_MS, self.keyboard_back)

    def shown_windows(self) -> set:
        """NowCaption's windows on screen now, other than the captions."""
        return {w for w in self.window.app.get_windows() if w is not self.window and w.get_visible()}

    def keyboard_back(self) -> bool:
        """After the menu closed, give the keyboard back to the window that had it, unless the menu
        opened one of NowCaption's own windows (More options, the transcript), which keeps it until
        it closes."""
        if self.window not in self.window.app.get_windows():
            return False  # the captions were closed meanwhile: NowCaption is quitting
        opened = self.shown_windows() - self.shown_before
        if not opened:
            self.give_back(False)
        for w in opened:
            self.watch_closing(w)
        return False

    def watch_closing(self, w) -> None:
        """Once a window the menu opened closes, KWin may leave the keyboard with no window."""
        def hidden(*_):
            if not w.get_visible():
                w.disconnect(handler)
                GLib.timeout_add(KEYBOARD_BACK_MS, self.give_back, True)
        handler = w.connect('unmap', hidden)  # a window destroyed on closing gives no notify::visible

    def give_back(self, closed: bool) -> bool:
        keyboard_return = getattr(self.window.app, 'keyboard_return', None)
        if keyboard_return:
            keyboard_return.give_back(closed)
        return False
