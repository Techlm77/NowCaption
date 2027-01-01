"""The script as the teleprompter shows it: large, on black, with the row being read always at the
same height, where a marker points at it. What has been read is dimmed, and the text glides up a row
at a time. It knows nothing of listening: PrompterWindow tells it the place."""
from __future__ import annotations

from collections.abc import Callable

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gsk', '4.0')
gi.require_version('Graphene', '1.0')
from gi.repository import Adw, Gdk, Graphene, Gsk, Gtk, Pango

from ..engine.chinese_script import SIMPLIFIED
from ..style import COLOURS, SCROLL_MS
from ..words import right_to_left
from .fonts import desktop_family, own_families
from .weak import weakly

READ_AT = 0.32     # where the row being read is, as a share of the view's height: the eye reads ahead
WIDEST = 21        # the text's widest, in its own size: longer rows make the eyes visibly move
DIMMED = 0.38      # how much of their colour the words already read keep
CSS = '''
.prompter, .prompter textview, .prompter textview text { background: #000000; color: #ffffff; }
.prompter textview text selection { background: rgba(255, 255, 255, 0.25); }
.prompter .reading-mark { color: #ffffff; opacity: 0.55; }
.prompter-script { font-size: 1.2em; }
'''


class Mirror(Adw.Bin):
    """Holds one widget, mirrored left to right or not: teleprompter glass shows a mirror image of the
    screen under it. Clicks land where they seem to.

    A Bin, whose child libadwaita itself lets go of: with a plain Gtk.Widget that unparented its child
    in do_dispose, GTK 4.14 freed the one before the other as the window closed, and the process
    crashed a little later."""

    def __init__(self, child: Gtk.Widget) -> None:
        super().__init__(child=child, hexpand=True, vexpand=True)
        self.set_layout_manager(None)  # the Bin's own would place the child, never mirrored
        self.mirrored = False

    def set_mirrored(self, mirrored: bool) -> None:
        """Mirror it, or show it as it is."""
        self.mirrored = mirrored
        self.queue_allocate()

    def do_measure(self, orientation, for_size):
        """The widget's own size."""
        minimum, natural, _, _ = self.get_child().measure(orientation, for_size)
        return minimum, natural, -1, -1

    def do_size_allocate(self, width, height, baseline):
        """All the room there is, turned over if mirrored."""
        turn = None
        if self.mirrored:
            turn = Gsk.Transform().translate(Graphene.Point().init(width, 0)).scale(-1, 1)
        self.get_child().allocate(width, height, -1, turn)


class ScriptView(Gtk.Box):
    """The script, large. on_pick(offset) is called with the character clicked."""

    styled = False  # the style sheet above is the display's, added once

    def __init__(self, on_pick: Callable[[int], None]) -> None:
        super().__init__(css_classes=['prompter'])
        if not ScriptView.styled:
            css = Gtk.CssProvider()
            css.load_from_string(CSS)
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                                      Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
            ScriptView.styled = True
        self.on_pick = on_pick
        self.size, self.language, self.font, self.said, self.target = 48, 'en', '', 0, None
        self.chinese = SIMPLIFIED  # the characters Chinese is written in (see set_script)
        self.buffer = Gtk.TextBuffer()
        self.look = self.buffer.create_tag('look')
        self.dim = self.buffer.create_tag('said')
        # Nothing is typed here, so it needs no input method: IBus's could end the program as the window closes (see
        # TranscriptWindow's view).
        self.view = Gtk.TextView(buffer=self.buffer, editable=False, cursor_visible=False, can_focus=False,
                                 im_module='gtk-im-context-simple', wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.view.update_property([Gtk.AccessibleProperty.LABEL], ['The script'])
        click = Gtk.GestureClick()
        click.connect('released', weakly(self.on_click))
        self.view.add_controller(click)
        self.scroller = Gtk.ScrolledWindow(child=self.view, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                           vscrollbar_policy=Gtk.PolicyType.EXTERNAL, hexpand=True, vexpand=True)
        self.mark = Gtk.Label(css_classes=['reading-mark'], valign=Gtk.Align.START, can_target=False,
                              accessible_role=Gtk.AccessibleRole.PRESENTATION)
        self.mark.set_direction(Gtk.TextDirection.LTR)  # START is the left, also on a right-to-left desktop
        overlay = Gtk.Overlay(child=self.scroller)
        overlay.add_overlay(self.mark)
        self.mirror = Mirror(overlay)
        self.append(self.mirror)
        adjustment = self.scroller.get_vadjustment()
        adjustment.connect('notify::page-size', weakly(self.on_resized))
        target = Adw.CallbackAnimationTarget.new(weakly(self.on_glide))
        self.glide = Adw.TimedAnimation.new(self, 0, 0, SCROLL_MS, target)
        self.glide.set_easing(Adw.Easing.EASE_OUT_CUBIC)

    # --- how it looks ---------------------------------------------------------------------------------

    def set_script(self, text: str, language: str, font: str = '', chinese: str = SIMPLIFIED) -> None:
        """Show this script from its start, in the captions' font ('': the desktop's), Chinese in
        NowCaption's font for the characters the captions write it in (chinese: the setting
        chinese_script)."""
        self.language, self.font, self.chinese = language, font, chinese
        self.buffer.set_text(text)
        self.said, self.target = 0, None
        self.glide.pause()
        self.scroller.get_vadjustment().set_value(0)  # wherever the last reading ended
        self.mark.set_label('◀' if right_to_left(text) else '▶')
        self.mark.set_halign(Gtk.Align.END if right_to_left(text) else Gtk.Align.START)
        self.restyle()

    def set_look(self, size: int, colour: str, mirrored: bool) -> None:
        """The text's size in px, its colour (a name in style.COLOURS), and whether it is mirrored."""
        self.size = size
        rgba = Gdk.RGBA()
        rgba.parse(COLOURS[colour][1])
        self.look.set_property('foreground-rgba', rgba)
        dim = rgba.copy()
        dim.alpha = DIMMED
        self.dim.set_property('foreground-rgba', dim)
        self.mirror.set_mirrored(mirrored)
        self.restyle()

    def restyle(self) -> None:
        """The font, size and spacing, over the whole script."""
        start, end = self.buffer.get_bounds()
        text = self.buffer.get_text(start, end, False)
        family = self.font.strip() or desktop_family()
        own = own_families(text, self.language, self.chinese)
        if own:
            family = f'{self.font},{own}' if self.font.strip() else own
        self.look.set_property('family', family)
        self.look.set_property('size', int(self.size * 0.75 * Pango.SCALE))  # px to points, at 96 dpi
        self.look.set_property('weight', Pango.Weight.MEDIUM)
        self.look.set_property('pixels-inside-wrap', round(self.size * 0.22))
        self.look.set_property('pixels-below-lines', round(self.size * 0.45))
        self.buffer.apply_tag(self.look, start, end)
        self.dim.set_priority(self.buffer.get_tag_table().get_size() - 1)
        self.mark.set_markup(f'<span size="{int(self.size * 0.4 * Pango.SCALE)}">{self.mark.get_text()}</span>')
        self.fit()

    def fit(self) -> None:
        """Margins: so the first and the last row can both be at the reading height, and rows are not
        too long to read without moving the eyes."""
        height, width = self.scroller.get_height(), self.scroller.get_width()
        if height <= 0 or width <= 0:
            return
        side = max(round(self.size * 0.9), (width - WIDEST * self.size) // 2)
        self.view.set_top_margin(round(height * READ_AT))
        self.view.set_bottom_margin(round(height * (1 - READ_AT)))
        self.view.set_left_margin(side)
        self.view.set_right_margin(side)
        self.mark.set_margin_top(round(height * READ_AT + self.size * 0.32))
        self.mark.set_margin_start(max(6, side - round(self.size * 0.75)))
        self.mark.set_margin_end(max(6, side - round(self.size * 0.75)))

    def on_resized(self, adjustment, pspec):
        """Another height, or another number of rows: the row being read goes back to its place."""
        self.fit()
        self.add_tick_callback(weakly(self.on_laid_out))

    def on_laid_out(self, widget, clock):
        """The next frame, when the rows are where they now belong: go there at once."""
        self.go(self.said, at_once=True)
        return False

    def hide_pointer(self, hide: bool) -> None:
        """No pointer over the script (GTK's text has one of its own, a bar), or the usual one again."""
        self.view.set_cursor(Gdk.Cursor.new_from_name('none' if hide else 'default'))

    # --- the place --------------------------------------------------------------------------------------

    def show_place(self, said: int, following: int, at_once: bool = False) -> None:
        """The script is read up to the character said; the next word starts at following, and its
        row is the one to read."""
        start, end = self.buffer.get_bounds()
        here = self.buffer.get_iter_at_offset(said)
        self.buffer.remove_tag(self.dim, here, end)
        self.buffer.apply_tag(self.dim, start, here)
        self.said = following
        self.go(following, at_once)

    def go(self, offset: int, at_once: bool = False) -> None:
        """Bring this character's row to the reading height: in a glide, unless at_once or the desktop
        has animations off."""
        row = self.view.get_iter_location(self.buffer.get_iter_at_offset(offset))
        adjustment = self.scroller.get_vadjustment()
        target = max(0.0, min(float(row.y), adjustment.get_upper() - adjustment.get_page_size()))
        if target == self.target and not at_once:
            return
        self.target = target
        self.glide.pause()
        if at_once:
            adjustment.set_value(target)
            return
        self.glide.set_value_from(adjustment.get_value())
        self.glide.set_value_to(target)
        self.glide.reset()
        self.glide.play()

    def on_glide(self, value):
        """A frame of the glide."""
        self.scroller.get_vadjustment().set_value(value)

    def row(self, offset: int, rows: int) -> int:
        """Where the row starts that is this many up (negative) or down from the one with offset in it."""
        where = self.buffer.get_iter_at_offset(offset)
        for _ in range(abs(rows)):
            moved = self.view.forward_display_line(where) if rows > 0 else self.view.backward_display_line(where)
            if not moved:
                break
        self.view.backward_display_line_start(where)
        return where.get_offset()

    def on_click(self, gesture, presses, x, y):
        """A click on the text: on from that word."""
        bx, by = self.view.window_to_buffer_coords(Gtk.TextWindowType.WIDGET, int(x), int(y))
        found = self.view.get_iter_at_location(bx, by)
        where = found[1] if isinstance(found, tuple) else found
        if where:
            self.on_pick(where.get_offset())
