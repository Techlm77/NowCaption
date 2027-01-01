"""The caption box's window: it builds the box, follows the screens, sizes and places the box, and
shows the captions and status messages in it. Its parts have modules of their own: docking.py
(floating, or docked along an edge with layer shell), pointer.py (dragging and resizing), menu.py,
stylesheet.py, lanes.py (the rows while two apps are captioned), and stage.py (Stage and Drawer,
which place and slide the box)."""
from __future__ import annotations

import math
from collections.abc import Callable

import cairo
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Pango', '1.0')
from gi.repository import Adw, Gdk, GLib, Gtk, Pango

from ...style import BOTTOM_GAP, COLOURS, FADE_IN_MS, MIN_WIDTH, PAD_X, PAD_Y, ROWS, STATUS_MS
from ...words import VIETNAMESE, has_cjk, has_devanagari, has_vietnamese, tight
from ..caption_text import CaptionText, StyledLabel
from ..fonts import JAPANESE, TRADITIONAL_FAMILY, chinese_first, desktop_family, devanagari_first, own_family
from . import layer_shell, x11
from .docking import Docking
from .lanes import LaneRows, lanes_css, lanes_room
from .menu import CaptionMenu
from .pointer import Pointer
from .stage import Drawer, Stage
from .stylesheet import caption_css

# Many systems have no font with Chinese characters until one is installed (most call the package
# noto-fonts-cjk, fonts-noto-cjk or google-noto-sans-cjk-fonts).
CJK_FONT_HINT = 'To see Chinese, install a Chinese font such as Noto Sans CJK'
JAPANESE_FONT_HINT = 'To see Japanese, install a Japanese font such as Noto Sans CJK'
DEVANAGARI_FONT_HINT = 'To see Hindi, install a Devanagari font such as Noto Sans Devanagari'
FONT_CHECK_US = 5_000_000  # how often Chinese captions are checked for characters without a font


class CaptionWindow(Gtk.ApplicationWindow):
    """Caption box of a chosen width and number of rows, newest words at the end of the last row.
    Dragging inside the box moves it; dragging its edges or corners resizes it, snapping the
    height to whole rows.

    On compositors with layer-shell (KDE Plasma, Hyprland, Sway, ...) the window is a transparent
    overlay covering one monitor. Only the caption box takes pointer input (everything else clicks
    through), and dragging moves the box inside the overlay, so nothing moves under the pointer.
    Elsewhere it is an undecorated normal window that the window manager moves.

    The window holds the box's widgets and geometry (monitor, edge, x, y, box_width, rows...),
    which its parts change through it: docking (where the box goes), pointer (dragging and
    resizing) and menu.
    """

    def __init__(self, app) -> None:
        """app: the NowCaption application: its settings, the menu's model, and the KWin watches."""
        super().__init__(application=app, title='NowCaption')
        self.app, self.settings = app, app.settings
        self.set_decorated(False)
        self.set_resizable(False)
        self.layer = layer_shell.supported()
        self.pointer = Pointer(self)  # moving and resizing the box
        self.rows = self.settings.get('rows')
        self.text, self.status, self.status_timer = '', '', None
        self.status_sticky = False
        self.failures, self.status_scope = {}, None
        self.font_checked, self.font_hinted = -FONT_CHECK_US, False  # see check_font
        self.cjk_rows = False  # rows sized for Chinese characters too (see check_chinese)
        self.devanagari_rows = False  # and for Hindi's vowel signs above and below (see check_devanagari)
        self.vietnamese_rows = False  # and for Vietnamese's letters and stacked marks (see check_vietnamese)
        self.lift = self.drop = 0  # room above the top row and below the bottom one, px (row_room)
        self.devanagari_now = False  # the newest captions are in Devanagari (see first_font)
        self.monitor = self.pick_monitor(self.settings.get('monitor'))
        self.box_width = self.width_for(self.monitor)
        self.edge = self.span = self.fitted = None  # see Docking.dock(), on_layout() and fit()
        self.asked = ()  # on X11, where the window was and where it was asked to go (see remember_place)
        self.docking = Docking(self)  # floating or docked, and moving between them

        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self.css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.add_css_class('nowcaption')
        self.label = StyledLabel(self.on_fonts, xalign=0, yalign=0, wrap=False, single_line_mode=False,
                                 accessible_role=Gtk.AccessibleRole.STATUS)
        self.label.add_css_class('caption-text')
        self.caption = CaptionText(self.label, margin_start=PAD_X, margin_end=PAD_X,
                                   margin_top=PAD_Y, margin_bottom=PAD_Y)
        self.caption.set_effect(*app.word_effect())
        self.lanes = None  # the LaneRows in caption's place while two apps are captioned (set_lanes)
        self.rows_area = Gtk.Overlay(child=self.caption)  # docked, status messages show over it
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.box.add_css_class('caption-box')
        self.box.append(self.rows_area)
        self.status_label = StyledLabel(self.on_fonts, xalign=0, ellipsize=Pango.EllipsizeMode.END,
                                        single_line_mode=True, accessible_role=Gtk.AccessibleRole.STATUS)
        self.status_label.add_css_class('caption-status')
        self.status_label.set_visible(False)
        self.box.append(self.status_label)
        self.footer_shown = self.footer_hiding = False
        self.fades, self.faded_in = {}, False
        self.box.connect('map', self.fade_in)
        self.drawer = Drawer(self.box)  # docked, slides the captions into their edge and out
        self.stage = Stage(self.drawer)  # floating, the box moves inside the window while dragged
        self.set_child(self.stage)
        self.menu = CaptionMenu(self)

        if self.layer:
            shell = layer_shell.LayerShell
            shell.init_for_window(self)
            shell.set_layer(self, shell.Layer.OVERLAY)
            shell.set_namespace(self, 'nowcaption')
            shell.set_keyboard_mode(self, shell.KeyboardMode.NONE)
            if self.monitor:
                shell.set_monitor(self, self.monitor)
            self.set_resizable(True)  # or the compositor cannot stretch it across the edges it is anchored to
            self.docking.dock()
            self.connect('realize', lambda *a: self.get_surface().connect('layout', self.on_layout))
        else:
            self.connect('map', self.on_map)
        self.restyle()

        drag = Gtk.GestureDrag()  # primary button
        drag.connect('drag-begin', self.pointer.on_drag_begin)
        drag.connect('drag-update', self.pointer.on_drag_update)
        drag.connect('drag-end', self.pointer.on_drag_end)
        self.add_controller(drag)
        motion = Gtk.EventControllerMotion()  # show a resize cursor over the edges
        motion.connect('motion', self.pointer.on_motion)
        self.add_controller(motion)
        click = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        click.connect('pressed', self.menu.on_menu)
        self.add_controller(click)
        hold = Gtk.GestureLongPress(touch_only=True)  # a touchscreen's right-click, see Pointer.on_long_press
        hold.connect('pressed', self.pointer.on_long_press)
        self.add_controller(hold)
        self.set_cursor(Gdk.Cursor.new_from_name(self.pointer.cursor(), None))

        self._monitor_handlers, self._monitors_handler = [], None
        self._monitors = Gdk.Display.get_default().get_monitors()
        self.watch_screens()
        # gtk4-layer-shell unrealizes and maps the window again whenever its screen changes,
        # so watch again on realize; destroying the window unrealizes it for good.
        self.connect('realize', self.watch_screens)
        self.connect('unrealize', self.disconnect_monitors)

    # --- screens --------------------------------------------------------------------------

    @staticmethod
    def monitor_count() -> int:
        """How many screens there are."""
        return Gdk.Display.get_default().get_monitors().get_n_items()

    @staticmethod
    def pick_monitor(connector: str) -> Gdk.Monitor | None:
        """The screen with this connector name (such as 'DP-1'), or else the first; None without
        screens."""
        monitors = Gdk.Display.get_default().get_monitors()
        items = [monitors.get_item(i) for i in range(monitors.get_n_items())]
        for m in items:
            if connector and m.get_connector() == connector:
                return m
        return items[0] if items else None

    @staticmethod
    def width_for(monitor: Gdk.Monitor | None) -> int:
        """The floating box's default width on monitor: 70% of the screen, at most 1000 px."""
        geo = monitor.get_geometry() if monitor else None
        return min(1000, int(geo.width * 0.7)) if geo else 1000

    def use_monitor(self, monitor: Gdk.Monitor | None) -> None:
        """Move to monitor, resizing the box and its text wrapping to fit it."""
        self.monitor = monitor
        self.span = None
        self.box_width = self.width_for(monitor)
        if self.layer and monitor:
            self.docking.watch_fullscreen()
            self.docking.touch_panels()
        self.watch_monitor()
        if self.layer and monitor:
            layer_shell.LayerShell.set_monitor(self, monitor)
        self.restyle()

    def on_monitors_changed(self, monitors, position, removed, added):
        """A screen was connected or disconnected: stay on a screen that exists, go back to the
        chosen screen when it is plugged in again (a laptop docked again), update the menu."""
        items = [monitors.get_item(i) for i in range(monitors.get_n_items())]
        connector = self.settings.get('monitor')
        chosen = next((m for m in items if connector and m.get_connector() == connector), None)
        if chosen and chosen != self.monitor:
            self.use_monitor(chosen)
        elif self.monitor not in items:
            self.use_monitor(self.pick_monitor(connector))
        self.menu.update_menu(self.layer and len(items) > 1)

    def watch_screens(self, *args):
        """Follow screens being connected or disconnected, and the current screen's geometry."""
        if self._monitors_handler is None:
            self._monitors_handler = self._monitors.connect('items-changed', self.on_monitors_changed)
        self.watch_monitor()

    def watch_monitor(self) -> None:
        """Follow the current screen's geometry and scale, in place of the screen before."""
        for monitor, handler in self._monitor_handlers:
            monitor.disconnect(handler)
        self._monitor_handlers = []
        if self.monitor:
            for prop in ('geometry', 'scale-factor'):
                handler = self.monitor.connect(f'notify::{prop}', self.on_monitor_geometry)
                self._monitor_handlers.append((self.monitor, handler))

    def on_monitor_geometry(self, monitor, pspec):
        """The current screen's size or scale changed: fit the box to it again."""
        if monitor == self.monitor:
            self.box_width = self.width_for(monitor)
            self.restyle()
            if self.layer:  # KWin 5 finds the screen by its area
                self.docking.watch_fullscreen()

    def disconnect_monitors(self, *args):
        """Stop following the screens, as the window is unrealized (see watch_screens)."""
        for monitor, handler in self._monitor_handlers:
            monitor.disconnect(handler)
        self._monitor_handlers = []
        if self._monitors_handler is not None:
            self._monitors.disconnect(self._monitors_handler)
            self._monitors_handler = None

    def next_monitor(self) -> None:
        """Move the captions to the next screen, at its default place, and keep them there. Only
        with layer shell and more than one screen."""
        monitors = Gdk.Display.get_default().get_monitors()
        items = [monitors.get_item(i) for i in range(monitors.get_n_items())]
        if len(items) < 2 or not self.layer:
            return
        monitor = items[(items.index(self.monitor) + 1) % len(items)] if self.monitor in items else items[0]
        self.settings.set('monitor', monitor.get_connector() or '')
        self.settings.set('x', -1)
        self.settings.set('y', -1)
        self.use_monitor(monitor)

    # --- size and place -------------------------------------------------------------------

    def dock_span(self) -> int:
        """The docked strip's length along its edge: what the compositor gave it beside any
        panels, or until it says, the whole screen's."""
        if self.span:
            return self.span
        geo = self.monitor.get_geometry() if self.monitor else None
        if not geo:
            return 1000
        return geo.width if self.edge in ('top', 'bottom') else geo.height

    def on_layout(self, surface, width, height):
        """The compositor sized the window. Docked, fit the captions to the strip it gave them."""
        span = (width if self.edge in ('top', 'bottom') else height) if self.edge else None
        if span and span != self.span and not self.pointer.resizing:
            self.span = span
            self.fit()
        self.update_input()

    def seat_footer(self) -> None:
        """Floating, status messages get a row of their own under the captions. Docked, the strip
        must keep its size (the windows beside it would resize), so they show over its corner."""
        footer, docked = self.status_label, bool(self.edge)
        if docked and footer.get_parent() is self.box:
            self.box.remove(footer)
            self.rows_area.add_overlay(footer)
        elif not docked and footer.get_parent() is self.rows_area:
            self.rows_area.remove_overlay(footer)
            self.box.append(footer)
        footer.set_halign(Gtk.Align.END if docked else Gtk.Align.FILL)
        footer.set_valign(Gtk.Align.START if docked else Gtk.Align.FILL)
        footer.set_max_width_chars(48 if docked else -1)
        (footer.add_css_class if docked else footer.remove_css_class)('corner')

    def box_height(self) -> int:
        """The box's height, px: the caption rows, and the status row while it shows under them."""
        if self.edge in ('left', 'right'):  # the column runs the strip's whole height
            return self.dock_span()
        return self.caption_height() + (self.status_height if self.text and self.status and not self.edge else 0)

    def caption_height(self) -> int:
        """The caption rows' height with their padding, px."""
        return self.rows * self.row_height + self.around()

    def around(self) -> int:
        """The height around the caption rows, px: the padding, and the room for marks (row_room)."""
        return 2 * PAD_Y + self.lift + self.drop

    def clamp(self, x: float | None, y: float | None) -> tuple[int, int]:
        """x, y on the monitor (None: centred near the bottom), keeping the whole box on screen."""
        geo = self.monitor.get_geometry()
        w, h = self.box_width, self.box_height()
        x = (geo.width - w) // 2 if x is None else x
        y = geo.height - h - BOTTOM_GAP if y is None else y
        return max(0, min(int(x), geo.width - w)), max(0, min(int(y), geo.height - h))

    def place(self, x: float | None = None, y: float | None = None) -> None:
        """Put the caption box at x, y on its monitor (docked, it fills the strip)."""
        if not self.layer or not self.monitor or self.edge:
            self.x = self.y = 0
            if self.edge:
                self.stage.move(0, 0)
                self.update_input()
            return
        self.x, self.y = self.clamp(x, y)
        self.stage.move(self.x, self.y)
        self.update_input()

    def on_map(self, window) -> None:
        """Without layer shell, the captions were shown: on X11, above other windows and where they
        were last, or else near the bottom, out of the way of the windows opened from them."""
        x11.keep_above(self)
        self.move_window()

    def show_again(self) -> None:
        """Show the hidden captions, and leave the keyboard where it is. A Wayland desktop without
        layer shell (COSMIC's, for a Flatpak) gives it to them all the same: a window of NowCaption
        that had it then takes it back. There is no way to give it back to another program."""
        before = self.get_application().get_active_window()
        x11.show_quietly(self)
        if self.layer or before in (None, self) or not before.is_active():
            return

        def taken(*_):
            if self.is_active():
                stop()
                if before.get_visible():
                    before.present()

        def stop():
            if self.handler_is_connected(watching):
                self.disconnect(watching)
            return GLib.SOURCE_REMOVE
        watching = self.connect('notify::is-active', taken)
        GLib.timeout_add(x11.QUIET_MS, stop)  # later, the user chose them

    def move_window(self) -> None:
        """Without layer shell, the box is the whole window: on X11, move that to the saved place."""
        here = None if self.layer else x11.position(self)
        if here and self.monitor:
            x, y = self.settings.get('x'), self.settings.get('y')
            if x == y == 0:  # what resizing saved here up to 1.2.20, wherever the captions were
                x = y = -1
            geo, (left, top) = self.monitor.get_geometry(), self.clamp(x if x >= 0 else None, y if y >= 0 else None)
            self.asked = here, (geo.x + left, geo.y + top)
            x11.move(self, *self.asked[1])

    def remember_place(self) -> None:
        """Save where the user dragged the captions on X11: the window manager moves them there
        and does not say where they ended up, so this is called before they are hidden, closed or
        placed again. Where they were asked to go, or were just before, is not the user's choice."""
        here = None if self.layer else x11.position(self)
        if not here or not self.monitor or here in self.asked:
            return
        self.asked = (here,)
        middle = here[0] + self.box_width // 2, here[1] + self.box_height() // 2
        for monitor in self._monitors:
            if monitor != self.monitor and monitor.get_geometry().contains_point(*middle):
                self.monitor = monitor  # dragged to another screen: the box keeps its size there
                self.settings.set('monitor', monitor.get_connector() or '')
                self.watch_monitor()
                break
        geo = self.monitor.get_geometry()
        x, y = max(0, here[0] - geo.x), max(0, here[1] - geo.y)
        self.settings.set('x', x)
        self.settings.set('y', y if x or y else 1)  # 0, 0 means no place: see move_window

    def update_input(self) -> None:
        """Only the caption box takes pointer input; the rest of the overlay clicks through."""
        surface = self.get_surface()
        if self.layer and surface:
            if self.edge:
                x, y, w, h = self.docking.docked_part(surface.get_width(), surface.get_height())
            else:
                x, y, w, h = self.x, self.y, self.box_width, self.box_height()
            surface.set_input_region(cairo.Region(cairo.RectangleInt(int(x), int(y), max(0, int(w)), max(0, int(h)))))

    def reset_position(self) -> None:
        """Back to the default place, centred near the bottom of the screen."""
        self.settings.set('x', -1)
        self.settings.set('y', -1)
        self.place()
        self.move_window()

    def reset_size(self) -> None:
        """The floating box's size, or docked, the strip's."""
        if self.edge:
            self.settings.set('dock_rows', ROWS)
            self.settings.set('dock_width', -1)
        else:
            self.settings.set('width', -1)
            self.settings.set('rows', ROWS)
            self.rows = ROWS
            self.box_width = self.width_for(self.monitor)
        self.restyle()

    def max_rows(self) -> int:
        """As many rows as fit on the screen."""
        geo = self.monitor.get_geometry() if self.monitor else None
        if not geo:
            return 20
        height = geo.height // 2 if self.edge in ('top', 'bottom') else geo.height  # a strip leaves room for windows
        return max(1, (height - self.around() - self.status_height) // max(1, self.row_height))

    def restyle(self) -> None:
        """Apply the text size, background and text colour, and fit the box. A new background or
        colour on its own moves nothing, so the box is not fitted again: that wrapped the rows
        afresh, moving words between them, and stopped the glide and the words arriving."""
        px, alpha = self.settings.get('size'), self.settings.get('opacity')
        colour = COLOURS[self.settings.get('colour')][1]
        font = self.settings.get('font')
        first = self.first_font(font)
        before, self.look = getattr(self, 'look', None), (px, font, first, alpha, colour)
        recoloured = before is not None and before[:3] == self.look[:3] and before != self.look
        css = caption_css(px, (font.strip() or desktop_family()) if first else font, alpha, colour, first)
        self.css.load_from_string(css + lanes_css(px) if self.lanes else css)
        self.menu.show_values()
        if not recoloured:
            self.fit()

    def first_font(self, font: str) -> str:
        """The font to put before font for captions in a script NowCaption brings a font for, once
        such captions have been shown: Devanagari while the newest captions are in it (or if no
        Chinese has been shown), else Chinese or Japanese. It follows the text, not the language
        chosen: the model loaded before keeps captioning while the next one loads."""
        if self.devanagari_rows and (self.devanagari_now or not self.cjk_rows):
            return self.devanagari_font(font)
        return self.chinese_font(font) if self.cjk_rows else ''

    def devanagari_font(self, font: str) -> str:
        """The font to put before font (empty: the desktop's) for Hindi captions: NowCaption's own
        Devanagari font, unless font has Devanagari itself."""
        return devanagari_first(self.label.get_pango_context(), font)

    def chinese_font(self, font: str) -> str:
        """The font to put before font (empty: the desktop's) for Chinese or Japanese captions:
        NowCaption's own for the language spoken and the characters Chinese is written in
        (ui/fonts.py), unless font has its characters itself."""
        return chinese_first(self.label.get_pango_context(), font, self.settings.get('language'),
                             self.settings.get('chinese_script'))

    def row_sample(self) -> str:
        """Text as tall as a caption row: Chinese characters stand taller than Latin letters in
        most fonts that have them (see check_chinese), Devanagari fonts reach higher and lower
        for Hindi's vowel signs (see check_devanagari), and some of Vietnamese's letters may come
        from a taller font than the caption's own (see check_vietnamese). The Chinese one is in the
        characters the captions are written in: the Traditional font has 國, not 国."""
        own = own_family(self.settings.get('language'), self.settings.get('chinese_script'))
        chinese = '國' if own == TRADITIONAL_FAMILY else '国'
        return ('Ag' + (chinese if self.cjk_rows else '') + ('कि' if self.devanagari_rows else '')
                + (VIETNAMESE if self.vietnamese_rows else ''))

    def font_heights(self) -> tuple[int, int]:
        """The height of a caption row and of the status row, in the fonts the labels have now."""
        row = self.label.create_pango_layout(self.row_sample())
        height = row.get_pixel_size()[1]
        if self.vietnamese_rows:  # rounded up, or the part of a pixel missing from each row adds up at the bottom
            height = math.ceil(row.get_size()[1] / Pango.SCALE)
        return height, self.status_label.create_pango_layout('Ag').get_pixel_size()[1] + PAD_Y

    def on_fonts(self):
        """GTK applied new CSS to a label. A new text size reaches the labels only now, a frame
        after restyle() measured them, so size the box again if the fonts measure differently: the
        rows, or the room around them, which two fonts with rows of one height can need differently."""
        if hasattr(self, 'status_height') and (*self.font_heights(), *self.row_room()) != (
                self.row_height, self.status_height, self.lift, self.drop):
            self.fit()

    def fit(self) -> None:
        """Size the box for the caption font and the position. Floating: exactly self.rows rows at
        its width and place, and a new text size keeps its bottom edge where it was. Docked at
        the top or bottom: the strip's rows across the whole edge. Docked at a side: a column of
        its width with as many rows as the strip's height holds."""
        before = self.fitted
        self.remember_place()
        self.row_height, self.status_height = self.font_heights()
        self.lift, self.drop = self.row_room()
        geo = self.monitor.get_geometry() if self.monitor else None
        if self.edge in ('top', 'bottom'):
            self.box_width = self.dock_span()
            self.rows = max(self.fewest_rows(), min(self.settings.get('dock_rows'), self.max_rows()))
        elif self.edge:  # a width edited by hand is kept to what dragging the edge allows
            width = self.settings.get('dock_width')
            widest = int(geo.width * 0.6) if geo else 2000
            self.box_width = max(MIN_WIDTH, min(width, widest)) if width > 0 else self.dock_width_for(self.monitor)
            self.rows = max(1, (self.dock_span() - self.around()) // max(1, self.row_height))
        else:  # a size the user dragged to, kept within the current screen
            width = self.settings.get('width')
            if width > 0:
                self.box_width = min(width, geo.width) if geo else width
            elif before and before[0]:  # back from docked
                self.box_width = self.width_for(self.monitor)
            self.rows = max(self.fewest_rows(), min(self.settings.get('rows'), self.max_rows()))
        self.relayout()
        x, y = self.settings.get('x'), self.settings.get('y')
        floated = before and before[0] is None and self.edge is None  # floating before and now
        grown = self.caption_height() - before[1] if self.layer and floated else 0
        if grown and y >= 0:  # the default place keeps its bottom edge already
            self.place(x if x >= 0 else None, self.y - grown)
            self.settings.set('y', self.y)
        else:
            self.place(x if x >= 0 else None, y if y >= 0 else None)
        self.move_window()
        self.fitted = (self.edge, self.caption_height())
        self.render()

    def fewest_rows(self) -> int:
        """The fewest caption rows the box can have: one, or one for each of two apps' lanes."""
        return 2 if self.lanes else 1

    @staticmethod
    def dock_width_for(monitor: Gdk.Monitor | None) -> int:
        """A docked column's default width on monitor: a quarter of the screen, from MIN_WIDTH to
        480 px."""
        geo = monitor.get_geometry() if monitor else None
        return max(MIN_WIDTH, min(480, geo.width // 4)) if geo else 480

    def relayout(self) -> None:
        """Wrap the text to the box width and fix the caption at exactly self.rows rows."""
        self.layout = self.label.create_pango_layout('')
        self.layout.set_width((self.box_width - 2 * PAD_X) * Pango.SCALE)
        self.layout.set_wrap(Pango.WrapMode.WORD_CHAR)
        # Docked, the compositor sets the length along the edge (what panels leave): wrap to it,
        # but never ask for it, or the strip would reach under the panels.
        across = self.edge in ('top', 'bottom')
        self.caption.set_size_request(-1 if across else self.box_width - 2 * PAD_X, -1)
        self.caption.configure(self.layout, self.rows, self.row_height, flexible=self.edge in ('left', 'right'),
                               sample=self.row_sample(), lift=self.lift, drop=self.drop, mixed=self.vietnamese_rows)
        self.status_label.set_size_request(-1 if self.edge else self.box_width, -1)
        self.stage.fill = bool(self.edge)
        if self.edge:  # let the strip shrink with the box too, not only grow
            self.set_default_size(1, 1)

    # --- two apps, each on a lane of its own ------------------------------------------------

    def set_lanes(self, names: tuple[str, str] | None) -> None:
        """Two apps with these names are captioned from here on, each on a lane of its own (LaneRows,
        in the caption rows' place); None: one source again. The box is emptied, as the captions
        start afresh."""
        if self.lanes and names:
            self.lanes.set_names(names)
        elif names:
            plain = self.caption
            self.rows_area.set_child(None)
            plain.set_size_request(-1, -1)  # the lanes have the width and the margins now
            for side in ('margin-start', 'margin-end', 'margin-top', 'margin-bottom'):
                plain.set_property(side, 0)
            self.caption = self.lanes = LaneRows(plain, names, self.on_fonts, margin_start=PAD_X, margin_end=PAD_X,
                                                 margin_top=PAD_Y, margin_bottom=PAD_Y)
            self.lanes.set_effect(*self.app.word_effect())
            self.rows_area.set_child(self.lanes)
        elif self.lanes:
            self.rows_area.set_child(None)
            self.caption, self.lanes = self.lanes.release(), None
            self.caption.set_properties(margin_start=PAD_X, margin_end=PAD_X, margin_top=PAD_Y, margin_bottom=PAD_Y)
            self.rows_area.set_child(self.caption)
        self.text = ''
        self.restyle()

    def name_lanes(self, names: tuple[str, str]) -> None:
        """The two apps' names, now that their sound has told them better."""
        if self.lanes:
            self.lanes.set_names(names)

    def show_lanes(self, texts: tuple[str, str]) -> None:
        """New caption passages, the first app's and the second's."""
        if self.lanes:
            self.lanes.texts = list(texts)
            self.show_text('\n'.join(text for text in texts if text))

    # --- text -----------------------------------------------------------------------------

    def show_text(self, text: str) -> bool:
        """New caption passage. It replaces a persistent status message such as 'Listening…'."""
        self.text = text
        self.devanagari_now = has_devanagari(text) and not has_cjk(text)
        self.caption.set_tight(tight(self.settings.get('language')))  # Japanese: "10月1日", not "10 月 1 日"
        if text and self.status and not self.status_timer and not self.status_sticky:
            self.status = ''
        self.render()
        if has_cjk(text):
            self.check_chinese(text)
        elif has_devanagari(text):
            self.check_devanagari(text)
        elif has_vietnamese(text) and not self.vietnamese_rows:
            self.check_vietnamese()
        return False

    def check_vietnamese(self) -> None:
        """Vietnamese captions, from the first one on: rows as tall as Vietnamese's letters need, and
        room around them (row_room). A capital with two marks (Ỗ, Ẫ, Ễ) reaches above a row's top in
        most fonts, and the rows are clipped there, so MỖI showed as MÔI. And Ubuntu's font, which
        Linux Mint has too, lacks some of the letters: they come from another font, whose rows are
        taller, and two rows sized for 'Ag' cut the second one off, so được showed as đươc."""
        self.vietnamese_rows = True
        self.fit()

    def row_room(self) -> tuple[int, int]:
        """Px of room above the top row and below the bottom one: how far Vietnamese's letters reach
        above and below a row, and a pixel for smoothing; none until Vietnamese is shown. Each letter
        is measured in a row of its own. A row is as tall as the fonts of the letters in it, so next
        to ả, from a taller font, Ỗ is inside a row that it reaches out of by itself. Two apps'
        lanes each need this room, and a gap between them (lanes_room)."""
        if not self.vietnamese_rows:
            return lanes_room(0, 0) if self.lanes else (0, 0)
        layout = self.label.create_pango_layout('\n'.join(VIETNAMESE))  # its lines need it kept
        rows = [line.get_extents() for line in layout.get_lines_readonly()]
        above = max(logical.y - ink.y for ink, logical in rows)
        below = max(ink.y + ink.height - logical.y - logical.height for ink, logical in rows)
        room = max(0, math.ceil(above / Pango.SCALE) + 1), max(0, math.ceil(below / Pango.SCALE) + 1)
        return lanes_room(*room) if self.lanes else room

    def check_chinese(self, text: str) -> None:
        """Chinese captions: NowCaption's own font for them (chinese_font), rows as tall as
        Chinese characters need (most fonts that have them stand taller than Latin letters, and
        two rows sized for 'Ag' cut the second row off), and once a session, a hint if no font
        has them."""
        if not self.cjk_rows:
            self.cjk_rows = True
            self.restyle()
        elif self.look[2] != self.first_font(self.settings.get('font')):  # Chinese, then Japanese
            self.restyle()
        self.check_font(text)

    def check_devanagari(self, text: str) -> None:
        """Hindi captions: NowCaption's own Devanagari font for them (devanagari_font), rows as tall
        as its vowel signs above and below need (two rows sized for 'Ag' cut them off), and once a
        session, a hint if no font has them."""
        if not self.devanagari_rows:
            self.devanagari_rows = True
            self.restyle()
        elif self.look[2] != self.first_font(self.settings.get('font')):  # Chinese, then Hindi
            self.restyle()
        self.check_font(text)

    def check_font(self, text: str) -> None:
        """Say once a session if Chinese, Japanese or Hindi captions have no font to show them.
        NowCaption brings one (desktop/fonts.py), so this is for when adding it failed. Every few seconds the newest
        text is looked at again, until a character without a font turns up: the first words may
        all be ones that some other font happens to have."""
        now = GLib.get_monotonic_time()
        if self.font_hinted or now - self.font_checked < FONT_CHECK_US:
            return
        self.font_checked = now
        if self.missing_glyphs(text):
            self.font_hinted = True
            if has_devanagari(text) and not has_cjk(text):
                hint = DEVANAGARI_FONT_HINT
            else:
                hint = JAPANESE_FONT_HINT if self.settings.get('language') == JAPANESE else CJK_FONT_HINT
            self.show_status(hint, seconds=15)

    def missing_glyphs(self, text: str) -> bool:
        """Whether no font here has some of text's characters (Pango shows them as boxes)."""
        probe = self.label.create_pango_layout(''.join(text[-200:].split()))  # a space is no character
        return probe.get_unknown_glyphs_count() > 0

    def show_status(self, message: str, seconds: int | None = None, sticky: bool = False) -> None:
        """Show status below existing captions, or in the empty caption box: for seconds, or until
        replaced (by captions too, unless sticky)."""
        if self.status_timer:
            GLib.source_remove(self.status_timer)
            self.status_timer = None
        self.status_scope = None
        if self.failures and not seconds and not sticky:
            self.end_status()  # replayed captions and a new Listening notice do not prove recovery
            return
        self.status = message
        self.status_sticky = sticky
        if seconds:
            self.status_timer = GLib.timeout_add_seconds(seconds, self.end_status)
        self.render()

    def show_failure(self, scope: str, message: str) -> None:
        """Retain a runtime problem until that component actually recovers."""
        self.failures.pop(scope, None)
        self.failures[scope] = message
        self.show_status(message, sticky=True)
        self.status_scope = scope

    def clear_failure(self, scope: str) -> None:
        """That component recovered: stop showing its problem."""
        self.failures.pop(scope, None)
        if self.status_scope == scope:
            self.end_status()

    def end_status(self) -> bool:
        """End the status message; a problem not yet recovered from shows again in its place."""
        self.status_timer, self.status = None, ''
        self.status_sticky = False
        self.status_scope = None
        if self.failures:
            self.status_scope = next(reversed(self.failures))
            self.status = self.failures[self.status_scope]
            self.status_sticky = True
        self.render()
        return False

    def render(self) -> None:
        """Show the captions, or the status message in their place, and the status row."""
        # the text flows on; only the last rows show, so the newest words are always visible
        waiting = not self.text and self.status.endswith('…') and self.status not in self.failures.values()
        self.caption.show(self.text or self.status, status=not self.text, waiting=waiting)
        self.show_footer(self.status if self.text else '')
        # The optional status row participates in overlay clamping and pointer input.
        self.place(self.x, self.y)

    def show_footer(self, message: str) -> None:
        """The status row under the captions. It fades in, and fades out before the box shrinks."""
        footer = self.status_label
        if message:
            footer.set_text(message)
            footer.set_tooltip_text(message)
            footer.set_visible(True)
            if not self.footer_shown:
                self.fade(footer, None if self.footer_hiding else 0.0, 1.0, STATUS_MS)
            self.footer_hiding = False
        elif self.footer_shown:
            def hidden():
                self.footer_hiding = False
                footer.set_visible(False)
                self.place(self.x, self.y)
            self.footer_hiding = True
            self.fade(footer, None, 0.0, STATUS_MS, hidden)
        elif not self.footer_hiding:
            footer.set_visible(False)
        self.footer_shown = bool(message)

    def fade(self, widget: Gtk.Widget, start: float | None, end: float, ms: int,
             done: Callable[[], None] | None = None) -> None:
        """Fade widget's opacity from start (None: from where it is) to end, then call done.
        Instant while the widget is hidden or the desktop turns animations off."""
        old = self.fades.pop(widget, None)
        if old:
            old.pause()  # replaced: its done never runs
        if start is not None:
            widget.set_opacity(start)
        animation = Adw.TimedAnimation.new(widget, widget.get_opacity(), end, ms,
                                           Adw.PropertyAnimationTarget.new(widget, 'opacity'))
        animation.set_easing(Adw.Easing.EASE_OUT_CUBIC if end > widget.get_opacity() else Adw.Easing.EASE_IN_CUBIC)

        def finished(animation):
            if self.fades.get(widget) is animation:
                del self.fades[widget]
            if done:
                done()
        animation.connect('done', finished)
        self.fades[widget] = animation
        animation.play()

    def fade_in(self, box):
        """The caption box fades in when it first appears, not when it moves to another screen."""
        if not self.faded_in:
            self.faded_in = True
            self.fade(box, 0.0, 1.0, FADE_IN_MS)

    def save_png(self, path: str) -> bool:
        """Render the window exactly as drawn, for store screenshots."""
        w, h = self.box.get_width(), self.box.get_height()
        snap = Gtk.Snapshot()
        Gtk.WidgetPaintable.new(self.box).snapshot(snap, w, h)
        node = snap.to_node()
        if node:
            self.get_renderer().render_texture(node, None).save_to_png(path)
        return False

    # --- docking and the menu, for the app ------------------------------------------------

    def reposition(self) -> None:
        """Float or dock as the menu now says (see Docking.reposition)."""
        self.docking.reposition()

    def set_covered(self, covered: bool) -> None:
        """A fullscreen app on this screen opened or closed: float over it, or dock again."""
        self.docking.set_covered(covered)

    def touch_panels(self) -> None:
        """Docked, touch the panels on the captions' edge again, as the captions show again."""
        self.docking.touch_panels()

    @property
    def popover(self) -> Gtk.PopoverMenu:
        """The caption box's menu, which the app closes when it hides the captions."""
        return self.menu.popover

    def refresh_menu(self) -> None:
        """Build the menu again, for an item whose label changed."""
        self.menu.refresh_menu()
