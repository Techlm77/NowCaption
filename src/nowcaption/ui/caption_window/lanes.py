"""The caption rows while two apps are captioned at once: a lane for each, its app's name beside its
own rows, so the words of two people never share a line. It stands where the one passage's rows
(CaptionText) stand, and takes the same calls, so the window need not know which it has.

The first app's lane is always the upper one: lanes never change places. A lane whose app has said
nothing for a while goes, and the other has all the rows; the newest words always stay."""
from __future__ import annotations

from collections.abc import Callable

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Pango', '1.0')
gi.require_version('Gsk', '4.0')
gi.require_version('Graphene', '1.0')
from gi.repository import GLib, Graphene, Gsk, Gtk, Pango

from ..caption_text import CaptionText, StyledLabel
from ..weak import weakly

QUIET_MS = 10_000  # how long a lane stays after its last word: time to finish reading it
LANE_GAP = 6  # px between the lanes
NAME_GAP = 12  # px between a name and its rows
NAME_SIZE = 0.75  # of the caption text's size: a name's
SMALLEST_NAME = 14  # px: a name is never smaller
WIDEST_NAME = 0.25  # of the rows' width: a longer name is cut short, and its tooltip has it all


def lanes_css(px: int) -> str:
    """The names' stylesheet, for caption text px pixels high: on a solid plate, so they can be read
    whatever is behind a see-through background, and each in a colour of its own as an extra cue (two
    that also differ for colour-blind readers). The caption text keeps the colour the user chose."""
    return f"""
            window.nowcaption .lane-name {{ font-size: {max(SMALLEST_NAME, round(px * NAME_SIZE))}px; font-weight: 700;
                                           padding: 1px 8px; background: rgba(0, 0, 0, 0.85); border-radius: 6px; }}
            window.nowcaption .lane-name.first {{ color: #00ff00; }}
            window.nowcaption .lane-name.second {{ color: #c8a2ff; }}"""


class LaneRows(Gtk.Widget):
    """Both lanes, or a status message in their place (shown by plain, the CaptionText used while one
    source is captioned)."""

    def __init__(self, plain: CaptionText, names: tuple[str, str], styled: Callable[[], None], **kwargs) -> None:
        """plain: becomes this widget's child until release(); names: the apps'; styled: called when
        GTK has restyled a caption label; kwargs: the Gtk.Widget's properties, such as margins."""
        super().__init__(overflow=Gtk.Overflow.HIDDEN, **kwargs)
        self.plain, self.styled = plain, styled
        self.how = self.measured = None  # configure()'s arguments, and the labels' sizes they were used with
        self.texts, self.shown = ['', ''], ['', '']  # each lane's passage: to show, and shown
        self.stale = {0, 1}  # the lanes whose rows were wrapped for another width, font or language
        self.said = [None, None]  # what a screen reader was last told each lane says
        self.changed = [0, 0]  # when each last changed (µs)
        self.lanes: list[int] = []  # those on screen
        self.timer = 0
        self.beside, self.name_width, self.name_height = True, 0, 0
        plain.set_parent(self)
        self.labels, self.captions = [], []
        restyled = weakly(self.on_styled)  # or the labels would keep this widget alive after its lanes end
        for kind in ('first', 'second'):
            label = StyledLabel(restyled, xalign=0, ellipsize=Pango.EllipsizeMode.END, single_line_mode=True,
                                css_classes=['lane-name', kind], accessible_role=Gtk.AccessibleRole.PRESENTATION)
            label.set_parent(self)
            # A label tells a screen reader its own text each time it changes, without the app's name, so
            # it is the CaptionText around it that has the lane's words for one (see describe)
            text = StyledLabel(restyled, xalign=0, yalign=0, css_classes=['caption-text'],
                               accessible_role=Gtk.AccessibleRole.PRESENTATION)
            caption = CaptionText(text, accessible_role=Gtk.AccessibleRole.STATUS)
            caption.set_parent(self)
            self.labels.append(label)
            self.captions.append(caption)
        self.set_names(names)
        self.place_children()

    def do_dispose(self):
        """Let the children go, and the timer."""
        self.stop_timer()
        for child in (self.plain, *self.labels, *self.captions):
            if child.get_parent() is self:
                child.unparent()
        Gtk.Widget.do_dispose(self)

    def release(self) -> CaptionText:
        """One source is captioned again: give plain back, and let the lanes' own widgets go. By hand,
        as PyGObject 3.48 (Ubuntu 24.04) never calls do_dispose, and a widget freed with children still
        in it leaves them behind."""
        self.stop_timer()
        for child in (self.plain, *self.labels, *self.captions, *(caption.label for caption in self.captions)):
            child.unparent()
        self.plain.set_child_visible(True)
        return self.plain

    def set_names(self, names: tuple[str, str]) -> None:
        """What the lanes are called."""
        self.names = tuple(names)
        for label, name in zip(self.labels, self.names):
            label.set_text(name)
            label.set_tooltip_text(name)
        for lane in (0, 1):
            self.describe(lane)
        self.on_styled(again=True)

    def describe(self, lane: int) -> None:
        """What a screen reader says for a lane: the app first, then its words. Only told when it is
        something new, so a lane is not read out again because the other one changed."""
        said = self.spoken(lane)
        if said != self.said[lane]:
            self.said[lane] = said
            self.captions[lane].update_property([Gtk.AccessibleProperty.LABEL], [said])

    def spoken(self, lane: int) -> str:
        """The lane's rows as a screen reader has them, such as 'Discord: Hang on.'"""
        caption = self.captions[lane]
        return f'{self.names[lane]}: {" ".join(caption.lines[-caption.rows:])}'

    # --- what the window asks of a CaptionText ------------------------------------------------

    def set_tight(self, tight: bool) -> None:
        """See CaptionText.set_tight."""
        if tight != self.captions[0].tight:
            self.stale = {0, 1}
        for caption in (self.plain, *self.captions):
            caption.set_tight(tight)

    def set_effect(self, effect: str, speed: float) -> None:
        """See CaptionText.set_effect."""
        for caption in (self.plain, *self.captions):
            caption.set_effect(effect, speed)

    def configure(self, layout: Pango.Layout, rows: int, row_height: int, flexible: bool = False,
                  sample: str = 'Ag', lift: int = 0, drop: int = 0, mixed: bool = False) -> None:
        """See CaptionText.configure. rows are both lanes' together; lift and drop are the room the
        lanes need besides (see lanes_room). flexible, docked at a side, is a narrow column: the names
        go above their rows there."""
        self.how = layout, rows, row_height, flexible, sample, lift, drop, mixed
        self.plain.configure(layout, rows, row_height, flexible=flexible, sample=sample, lift=lift, drop=drop,
                             mixed=mixed)
        self.rows, self.row_height, self.beside, self.lift = rows, row_height, not flexible, (lift - LANE_GAP) // 2
        width = layout.get_width() // Pango.SCALE
        widths = [label.measure(Gtk.Orientation.HORIZONTAL, -1)[1] for label in self.labels]
        self.name_height = max(label.measure(Gtk.Orientation.VERTICAL, -1)[1] for label in self.labels)
        self.name_width = min(max(widths), int(width * WIDEST_NAME) if self.beside else width)
        self.measured = self.measures(sample)
        layout = layout.copy()
        layout.set_width((width - (self.name_width + NAME_GAP if self.beside else 0)) * Pango.SCALE)
        for caption in self.captions:
            caption.configure(layout, rows, row_height, sample=sample, lift=self.lift, drop=drop // 2, mixed=mixed)
        self.stale = {0, 1}
        self.place_children()
        self.queue_resize()

    def show(self, text: str, status: bool = False, waiting: bool = False) -> None:
        """Show the lanes' passages (texts), or with status, a status message in their place. A lane
        with nothing new is left as it is: its rows are not wrapped again, nor its words read out again."""
        now = GLib.get_monotonic_time()
        if status:
            self.texts = ['', '']
            self.plain.show(text, status=True, waiting=waiting)
        new = [lane for lane in (0, 1) if self.texts[lane] != self.shown[lane]]
        for lane in new:
            self.shown[lane], self.changed[lane] = self.texts[lane], now
        new = self.wrap(new)
        self.place_children()
        for lane in new:
            self.describe(lane)

    def wrap(self, lanes: list[int]) -> set[int]:
        """Show the words of these lanes, and of any whose rows were wrapped for another width, font
        or language, in rows. Returns the lanes it did."""
        lanes, self.stale = self.stale.union(lanes), set()
        for lane in lanes:
            self.captions[lane].show(self.shown[lane])
        return lanes

    # --- which lanes, and where ---------------------------------------------------------------

    def measures(self, sample: str) -> list[tuple[int, int]]:
        """The labels' sizes, which change once GTK applies new CSS to them."""
        return [label.create_pango_layout(text).get_size() for labels, texts in
                ((self.labels, self.names), ([c.label for c in self.captions], (sample, sample)))
                for label, text in zip(labels, texts)]

    def on_styled(self, again: bool = False) -> None:
        """GTK applied new CSS to a label, or (again) a name changed: measure and wrap again if needed."""
        if getattr(self, 'how', None) is None:
            return
        sample = self.how[4]
        if again or self.measures(sample) != self.measured:
            self.configure(*self.how)
            for lane in self.wrap([]):
                self.describe(lane)
            self.styled()

    def wanted(self, now: int) -> list[int]:
        """The lanes to show: those that said something in the last QUIET_MS, and the last that did."""
        spoken = [lane for lane in (0, 1) if self.shown[lane]]
        newest = max(spoken, key=lambda lane: self.changed[lane], default=None)
        return [lane for lane in spoken if lane == newest or now - self.changed[lane] < QUIET_MS * 1000]

    def place_children(self) -> bool:
        """Share the rows between the lanes to show, and look again when one of two may go. False, so
        it runs once as a timer's callback."""
        self.stop_timer()
        now = GLib.get_monotonic_time()
        self.lanes = lanes = self.wanted(now)
        self.plain.set_child_visible(not lanes)
        for lane in (0, 1):
            self.labels[lane].set_child_visible(lane in lanes)
            self.captions[lane].set_child_visible(lane in lanes)
        if self.how and lanes:
            rows = self.rows
            if not self.beside:  # the names take some of the column's height
                rows = max(len(lanes), rows - -(-len(lanes) * self.name_height // self.row_height))
            for lane, share in zip(lanes, ((rows + 1) // 2, max(1, rows // 2)) if len(lanes) == 2 else (rows,)):
                self.captions[lane].set_rows(share)
        if len(lanes) == 2:
            left = QUIET_MS - (now - min(self.changed)) // 1000
            self.timer = GLib.timeout_add(max(1, left + 1), weakly(self.on_quiet))
        self.queue_allocate()
        return False

    def on_quiet(self):
        """The timer: a lane may have been quiet for long enough."""
        self.timer = 0
        return self.place_children()

    def stop_timer(self) -> None:
        """Stop waiting for a lane to go quiet."""
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def do_measure(self, orientation, for_size):
        """As tall as the rows, however many lanes show, so the box keeps its size."""
        return self.plain.measure(orientation, for_size)

    def do_size_allocate(self, width, height, baseline):
        """The status message, or each lane under the one before: the name level with its first row,
        beside the rows on the side they are read from, or above them in a narrow column."""
        if not self.lanes:
            self.plain.allocate(width, height, -1, None)
            return
        y = 0
        for lane in self.lanes:
            label, caption = self.labels[lane], self.captions[lane]
            tall = caption.measure(Gtk.Orientation.VERTICAL, -1)[1]
            name = min(label.measure(Gtk.Orientation.HORIZONTAL, -1)[1], self.name_width)
            if self.beside:
                x = self.name_width + NAME_GAP
                put(label, width - name if caption.rtl else 0,
                    y + self.lift + (self.row_height - self.name_height) // 2, name, self.name_height)
                put(caption, 0 if caption.rtl else x, y, max(1, width - x), tall)
            else:
                put(label, width - name if caption.rtl else 0, y, name, self.name_height)
                y += self.name_height
                put(caption, 0, y, width, tall)
            y += tall + LANE_GAP


def put(child: Gtk.Widget, x: int, y: int, width: int, height: int) -> None:
    """Give child this place."""
    child.allocate(width, height, -1, Gsk.Transform().translate(Graphene.Point().init(x, y)))


def lanes_room(lift: int, drop: int) -> tuple[int, int]:
    """The room two lanes need besides their rows, px, as (above, below): for each, the room one
    passage has above and below it (CaptionWindow.row_room), and with the first, the gap between them."""
    return LANE_GAP + 2 * lift, 2 * drop
