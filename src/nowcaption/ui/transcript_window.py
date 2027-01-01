"""The transcript window: this session's captions and the kept history, searchable, with the
session headings and times they are shown with, and saving them as text or subtitles."""
from __future__ import annotations

import bisect
import logging
import re
from collections import Counter
from collections.abc import Callable

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Pango', '1.0')
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango

from .. import engine
from ..engine import history_title, session_heading
from ..words import has_cjk, has_devanagari
from .fonts import DEVANAGARI_FAMILY, JAPANESE_FAMILY, TRADITIONAL_FAMILY, chinese_families, line_family
from .screen_fit import fit_height

LOG = logging.getLogger(__name__)


def rgba(spec: str) -> Gdk.RGBA:
    """A colour given in CSS, such as 'rgba(255, 140, 0, 0.75)'."""
    colour = Gdk.RGBA()
    colour.parse(spec)
    return colour


TIME = re.compile(r'(\[\d\d:\d\d:\d\d\]) ')
# The GTK accessibility contexts whose announce() works. GTK falls back on another (GtkTestATContext) where it
# finds no accessibility bus, or one that cannot start, and announce() then crashes the whole program: GTK 4.14
# and 4.24, December 2026. A context not named here stays silent.
ANNOUNCING = ('GtkAtSpiContext', 'GtkAccessKitContext')
SUBTITLES = (('srt', 'Subtitle file (SRT)'), ('vtt', 'Subtitle file (WebVTT)'))  # what Save offers besides text


def menu_item(label: str, action: str, target: GLib.Variant | None = None) -> Gio.MenuItem:
    """A menu item that runs one of the transcript window's actions (transcript.<action>)."""
    item = Gio.MenuItem.new(label, None)
    item.set_action_and_target_value(f'transcript.{action}', target)
    return item


def menu_of(*items: Gio.MenuItem) -> Gio.Menu:
    """A menu (or a menu's section) of these items."""
    menu = Gio.Menu()
    for item in items:
        menu.append_item(item)
    return menu


class TranscriptWindow(Adw.Window):
    """Every kept session, oldest first, then this one as it grows: scroll, select and copy any
    of it, find words (Ctrl+F), save it as text or a session as subtitles, or delete the history.
    Earlier sessions come from the history folder; this one is fetched again from the recognition
    worker shortly after each caption, and only its changed lines are replaced, so a selection or
    the place being read stays put. The view follows new lines while it is at the end, and goes on
    following them as the window is resized or the text wraps again; once the reader scrolls up, a
    "3 new lines" button with a down arrow counts the lines that came in out of sight (#24)."""

    REFRESH_MS = 500

    def __init__(self, app) -> None:
        """app: the NowCaption application: its settings, the kept sessions, the recognition worker,
        and copying, saving and deleting the transcript."""
        super().__init__(application=app, default_width=680)
        fit_height(self, 720)  # the text scrolls, so on a short screen the window can be shorter
        self.app, self.closed = app, False
        self.block, self.current = [], None  # this session's lines as shown (heading first), and its start
        self.matches, self.match, self.refresh_id = [], -1, None
        self.searched = ''  # the search text the matches are of
        self.handlers = []  # (object, handler id) for handlers that refer back to this window, until it closes

        self.buffer = Gtk.TextBuffer()
        self.time_tag = self.buffer.create_tag('time')
        self.heading_tag = self.buffer.create_tag('heading', weight=Pango.Weight.BOLD,
                                                  pixels_above_lines=18, pixels_below_lines=6)
        self.match_tag = self.buffer.create_tag('match', background_rgba=rgba('rgba(246, 211, 45, 0.45)'))
        self.current_tag = self.buffer.create_tag('current-match', background_rgba=rgba('rgba(255, 140, 0, 0.75)'))
        self.chinese_tag = self.buffer.create_tag('chinese', family=chinese_families())  # as the captions show it
        self.japanese_tag = self.buffer.create_tag('japanese', family=chinese_families(JAPANESE_FAMILY))
        self.traditional_tag = self.buffer.create_tag('traditional', family=chinese_families(TRADITIONAL_FAMILY))
        self.devanagari_tag = self.buffer.create_tag('devanagari', family=chinese_families(DEVANAGARI_FAMILY))
        self.end = self.buffer.create_mark('end', self.buffer.get_end_iter(), False)
        # The caret shows, so the keyboard (Shift+arrows) can select, and screen readers can follow it. Nothing is
        # typed here (Find has its own box), so the text needs no input method. GTK 4.24 tells it where the caret is
        # even just after the window has closed, and IBus's then ended the whole program (the Flatpak's GNOME runtime
        # 51, December 2026). GTK's own simple one takes no notice.
        self.view = Gtk.TextView(buffer=self.buffer, editable=False, im_module='gtk-im-context-simple',
                                 wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=18, right_margin=18,
                                 top_margin=6, bottom_margin=18)
        self.scroller = Gtk.ScrolledWindow(child=self.view, vexpand=True)
        self.stack = Gtk.Stack()
        self.stack.add_named(Adw.StatusPage(icon_name='format-justify-left-symbolic', title='No captions yet',
                                            description='Each line appears here once it is finished.'), 'empty')
        self.stack.add_named(self.scroller, 'text')
        # Lines that came in while the view was scrolled up (#24): a deaf reader re-reading something can't hear
        # that someone has started talking again. The pill never moves the view or takes the focus; it goes at the
        # end, or when it is clicked.
        self.unread, self.announced = 0, None  # announced: when the pill last was, since the reader was at the end
        # The times in front of this session's lines, and of those the reader has had in view: each line keeps its
        # own as its words change, so the lines without one in read are new. None until the session's lines are in.
        self.stamps, self.read = None, None
        # Whether the view follows the end. Only the reader scrolling up stops it: a desktop sizing the window as
        # it opens, or the text wrapping again, moves the end away from a view that was following it (1.2.37
        # showed "1 new line" as the transcript opened). seen is (value, (upper, page size)) as last seen.
        self.following, self.relayout, self.settle_id, self.follow_id = True, False, None, None
        self.seen = (0.0, (0.0, 0.0))
        self.pill_content = Adw.ButtonContent(icon_name='go-down-symbolic')  # the arrow, then "3 new lines"
        self.pill = Gtk.Button(child=self.pill_content, halign=Gtk.Align.CENTER, valign=Gtk.Align.END, margin_bottom=18,
                               visible=False, css_classes=['pill', 'suggested-action'],
                               tooltip_text='Go to the newest line')
        self.connect_to(self.pill, 'clicked', lambda b: self.jump_to_end())
        overlay = Gtk.Overlay(child=self.stack)
        overlay.add_overlay(self.pill)
        self.toasts = Adw.ToastOverlay(child=overlay)
        self.connect_to(self.scroller.get_vadjustment(), 'value-changed', lambda a: self.scrolled())
        self.connect_to(self.scroller.get_vadjustment(), 'changed', lambda a: self.relaid())

        self.entry = Gtk.SearchEntry(placeholder_text='Find in transcript', hexpand=True)
        self.count = Gtk.Label(css_classes=['dim-label', 'numeric'])
        bar = Gtk.Box(spacing=6)
        bar.append(self.entry)
        bar.append(self.count)
        for icon, tooltip, step in (('go-up-symbolic', 'Previous match', -1), ('go-down-symbolic', 'Next match', 1)):
            button = Gtk.Button(icon_name=icon, tooltip_text=tooltip)
            button.update_property([Gtk.AccessibleProperty.LABEL], [tooltip])
            self.connect_to(button, 'clicked', lambda b, step=step: self.step(step))
            bar.append(button)
        self.search = Gtk.SearchBar(child=Adw.Clamp(child=bar, maximum_size=560), show_close_button=True)
        self.search.connect_entry(self.entry)
        self.search.set_key_capture_widget(self)  # typing anywhere starts a search
        self.connect_to(self.entry, 'search-changed', lambda e: self.find())
        self.connect_to(self.entry, 'activate', lambda e: self.step(1))
        self.connect_to(self.entry, 'next-match', lambda e: self.step(1))
        self.connect_to(self.entry, 'previous-match', lambda e: self.step(-1))

        header = Adw.HeaderBar()
        self.title = Adw.WindowTitle(title='Transcript')
        header.set_title_widget(self.title)
        find = Gtk.ToggleButton(icon_name='edit-find-symbolic', tooltip_text='Find (Ctrl+F)')
        find.update_property([Gtk.AccessibleProperty.LABEL], ['Find'])
        find.bind_property('active', self.search, 'search-mode-enabled',
                           GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE)
        header.pack_start(find)
        self.save_menu = Gio.Menu()  # filled by reload(), which reads the earlier sessions
        self.add_save_actions()
        save = Gtk.MenuButton(icon_name='document-save-symbolic', tooltip_text='Save…', menu_model=self.save_menu)
        for button, action in ((Gtk.Button(icon_name='user-trash-symbolic', tooltip_text='Delete history…'),
                                self.confirm_delete),
                               (save, None),
                               (Gtk.Button(icon_name='edit-copy-symbolic', tooltip_text='Copy all'), self.copy_all)):
            button.update_property([Gtk.AccessibleProperty.LABEL], [button.get_tooltip_text()])
            if action:
                self.connect_to(button, 'clicked', lambda b, action=action: action())
            header.pack_end(button)
        page = Adw.ToolbarView(content=self.toasts)
        page.add_top_bar(header)
        page.add_top_bar(self.search)
        self.set_content(page)

        keys = Gtk.ShortcutController()  # each action is given the window (w), so GTK holds nothing that holds it
        for trigger, action in (('<Control>f', lambda w: w.search.set_search_mode(True)),
                                ('<Control>w', lambda w: w.close())):
            keys.add_shortcut(Gtk.Shortcut(trigger=Gtk.ShortcutTrigger.parse_string(trigger),
                                           action=Gtk.CallbackAction.new(lambda w, a, call=action: call(w) or True)))
        self.add_controller(keys)
        self.connect_to(Adw.StyleManager.get_default(), 'notify::dark', lambda *a: GLib.idle_add(self.restyle))
        self.connect('close-request', self.on_close)
        self.restyle()
        self.reload()

    def add_save_actions(self) -> None:
        """What the Save menu runs: transcript.save-text, everything as text (as Ctrl+S does);
        transcript.save-subtitles('srt' or 'vtt'), this session as subtitles, which only works once
        it has a line; and transcript.save-earlier-subtitles((kind, start)), an earlier session."""
        self.actions = Gio.SimpleActionGroup()
        for name, target, run in (
                ('save-text', None, lambda action, value: self.app.save_transcript()),
                ('save-subtitles', 's', lambda action, value: self.app.save_subtitles(value.get_string())),
                ('save-earlier-subtitles', '(sd)', lambda action, value: self.app.save_subtitles(*value.unpack()))):
            action = Gio.SimpleAction.new(name, GLib.VariantType.new(target) if target else None)
            self.connect_to(action, 'activate', run)
            self.actions.add_action(action)
        self.actions.lookup_action('save-subtitles').set_enabled(False)
        self.insert_action_group('transcript', self.actions)

    def fill_save_menu(self, earlier: list[float]) -> None:
        """Save offers Text… (every kept session and this one), then a session as subtitles: this
        one, or with earlier sessions kept (their start times, oldest first), a submenu for each
        kind that lists this one, then the earlier ones, newest first."""
        self.save_menu.remove_all()
        self.save_menu.append_section(None, menu_of(menu_item('Text…', 'save-text')))
        subtitles = Gio.Menu()
        for kind, label in SUBTITLES:
            this = menu_item('This session' if earlier else f'{label}…', 'save-subtitles', GLib.Variant('s', kind))
            if not earlier:
                subtitles.append_item(this)
                continue
            sessions = Gio.Menu()
            sessions.append_section(None, menu_of(this))
            sessions.append_section('Earlier sessions', menu_of(*(
                menu_item(session_heading(started), 'save-earlier-subtitles', GLib.Variant('(sd)', (kind, started)))
                for started in reversed(earlier))))
            subtitles.append_submenu(label, sessions)
        self.save_menu.append_section(None, subtitles)

    def connect_to(self, obj: GObject.Object, signal: str, handler: Callable[..., object]) -> None:
        """Connect handler to obj's signal until this window closes."""
        self.handlers.append((obj, obj.connect(signal, handler)))

    def on_close(self, window):
        """Let go of what GTK holds that refers back to this window: the handlers and the refresh
        timer. Python's garbage collector cannot see those cycles, so otherwise the closed window and
        the whole history in it would never be freed, and it would still follow the theme. The text
        goes at once. Nothing here is left for after the window has gone."""
        self.closed = True
        for obj, handler in self.handlers:
            obj.disconnect(handler)
        self.handlers = []
        if self.refresh_id is not None:
            GLib.source_remove(self.refresh_id)
            self.refresh_id = None
        for source in (self.settle_id, self.follow_id):
            if source is not None:
                GLib.source_remove(source)
        self.settle_id = self.follow_id = None
        self.matches, self.match = [], -1
        # Now, while the window is still whole. It used to be emptied just after, with the view still showing it: the
        # view then laid itself out again in a window that had gone, and told its input method where the caret was.
        self.view.set_buffer(Gtk.TextBuffer())
        self.buffer.set_text('')
        # Find is typed in, so it has the desktop's input method until now. IBus's answers a moment after a text is
        # made, and in a window closed before then that answer ended the program too.
        self.entry.get_delegate().set_property('im-module', 'gtk-im-context-simple')
        return False

    def restyle(self) -> bool:
        """Dim the times from the text colour, which follows the light or dark style. False, so
        it runs once as an idle callback."""
        colour = self.view.get_color()  # the text colour, dimmed for the times
        colour.alpha *= 0.55
        self.time_tag.set_property('foreground-rgba', colour)
        return False

    def show_title(self) -> None:
        """Say under the title what the window shows: how long sessions are kept, or this one."""
        keep = self.app.settings.get('history')
        self.title.set_subtitle(history_title(self.app.history_days()) if keep else 'This session only')

    def reload(self) -> None:
        """Read the kept sessions again and fetch this one."""
        self.app.prune_history()
        if self.current:
            self.buffer.delete_mark(self.current)
        self.buffer.set_text('')
        earlier = self.app.earlier_sessions()
        for started, text in earlier:
            self.add_lines([session_heading(started)] + text.splitlines())
        self.fill_save_menu([started for started, _ in earlier])
        self.current = self.buffer.create_mark(None, self.buffer.get_end_iter(), True)  # stays before this session
        self.block, self.stamps = [], None
        self.clear_unread()
        self.following = True  # opened, or the history deleted: at the end of what is there
        self.actions.lookup_action('save-subtitles').set_enabled(False)
        self.find(keep=True)  # the old matches went with the text
        self.show_title()
        self.show_page()
        self.refresh()
        GLib.idle_add(self.scroll_to_end)

    def add_lines(self, lines: list[str], heading: bool = True) -> None:
        """Append lines; the first is a session's heading unless heading is False."""
        for i, line in enumerate(lines):
            if i == 0 and heading:
                self.buffer.insert_with_tags(self.buffer.get_end_iter(), line + '\n', self.heading_tag)
                continue
            stamp = TIME.match(line)
            if stamp:
                self.buffer.insert_with_tags(self.buffer.get_end_iter(), stamp.group(1), self.time_tag)
                line = ' ' + line[stamp.end():]
            if has_cjk(line):
                family = line_family(line, self.app.settings.get('language'), self.app.settings.get('chinese_script'))
                tag = {JAPANESE_FAMILY: self.japanese_tag, TRADITIONAL_FAMILY: self.traditional_tag}.get(family)
                self.buffer.insert_with_tags(self.buffer.get_end_iter(), line + '\n', tag or self.chinese_tag)
            elif has_devanagari(line):
                self.buffer.insert_with_tags(self.buffer.get_end_iter(), line + '\n', self.devanagari_tag)
            else:
                self.buffer.insert(self.buffer.get_end_iter(), line + '\n')

    def changed(self) -> None:
        """A caption changed: fetch this session again soon (at most twice a second)."""
        if self.refresh_id is None:
            self.refresh_id = GLib.timeout_add(self.REFRESH_MS, self.refresh)

    def refresh(self) -> bool:
        """Ask the recognition worker for this session's lines again (apply gets them). False, so
        it runs once as a timer callback."""
        self.refresh_id = None
        if self.app.worker and not self.app.closing and not self.closed:
            try:
                self.app.worker.snapshot(self.apply)
            except RuntimeError as e:
                LOG.warning('Could not refresh the transcript: %s', e)
        return False

    def apply(self, text: str) -> None:
        """Show this session's transcript, replacing only the lines that changed."""
        if self.closed:
            return
        lines = text.splitlines()
        block = [session_heading(self.app.started)] + lines if lines else []
        opening, self.stamps = self.stamps is None, [line[:10] for line in lines]  # '[14:05:20]'
        if opening:
            self.read = self.stamps  # said before the transcript was opened: not new, however late they come in
        same = 0
        while same < min(len(block), len(self.block)) and block[same] == self.block[same]:
            same += 1
        if same == len(block) == len(self.block):
            return
        follow = self.following or self.at_end()
        start = self.buffer.get_iter_at_mark(self.current).get_offset()
        start += sum(len(line) + 1 for line in self.block[:same])
        self.buffer.delete(self.buffer.get_iter_at_offset(start), self.buffer.get_end_iter())
        self.add_lines(block[same:], heading=same == 0)
        self.block = block
        self.actions.lookup_action('save-subtitles').set_enabled(bool(block))
        self.show_page()
        if self.entry.get_text():
            self.find(keep=True, since=start)
        if not block:
            self.clear_unread()  # Clear: this session's lines are gone
        elif follow:
            self.read, self.following = self.stamps, True
            self.follow_soon()
        else:
            self.count_unread()

    def count_unread(self) -> None:
        """The view is scrolled up: count the lines the reader has not had in view on the pill, and tell a
        screen reader of more (when the pill appears, then at most every 30 s), without moving the view or
        the focus. Counted afresh each time, so a line that comes and goes, or Clear, leaves no wrong number."""
        before, self.unread = self.unread, (Counter(self.stamps) - Counter(self.read)).total()
        if self.unread == before:
            return
        if not self.unread:
            self.hide_pill()
            return
        lines = f"{self.unread} new {'line' if self.unread == 1 else 'lines'}"
        self.pill_content.set_label(lines)
        self.pill.update_property([Gtk.AccessibleProperty.LABEL], [f'{lines}. Go to the newest line'])
        self.pill.set_visible(True)
        now = GLib.get_monotonic_time() / 1e6
        if self.unread > before and (self.announced is None or now - self.announced >= 30) and self.can_announce():
            self.announce(f'{lines} below', Gtk.AccessibleAnnouncementPriority.MEDIUM)
            self.announced = now

    def can_announce(self) -> bool:
        """Whether GTK can speak to a screen reader here without crashing (see ANNOUNCING)."""
        if not hasattr(self, 'announce'):  # GTK 4.14+
            return False
        context = self.get_at_context()
        return context is not None and context.__gtype__.name in ANNOUNCING

    def clear_unread(self) -> None:
        """The reader is at the end: every line has been in view."""
        self.unread, self.read, self.announced = 0, self.stamps, None
        self.hide_pill()

    def hide_pill(self) -> None:
        """Hide the pill. The text takes the keyboard focus from it, or GTK would give it to the Find button."""
        if self.get_focus() is self.pill:
            self.view.grab_focus()
        self.pill.set_visible(False)

    def scrolled(self) -> None:
        """The view moved. At the end, it follows new lines again, and the pill goes as they are in sight.
        Moved up by the reader, it stays where it is as lines come in. Moved as the text's height or the
        view's changed (relaid), or while it has no height yet (GTK moves it to and fro as the window opens),
        it follows the end as before."""
        adjustment = self.scroller.get_vadjustment()
        value, measures = adjustment.get_value(), (adjustment.get_upper(), adjustment.get_page_size())
        last_value, last_measures = self.seen
        self.seen = (value, measures)
        if self.at_end():
            self.following = True
            self.clear_unread()
        elif value < last_value and measures == last_measures and measures[1] and not self.relayout:
            self.following = False

    def relaid(self) -> None:
        """The text's height or the view's changed: lines came in, the window was resized, or the text
        wrapped again. A view that was following the end goes back to it once this has settled."""
        self.relayout = True
        self.seen = (self.seen[0], (self.scroller.get_vadjustment().get_upper(),
                                    self.scroller.get_vadjustment().get_page_size()))
        if self.settle_id is None:
            # After drawing (GDK_PRIORITY_REDRAW, 120) and before GtkTextView lays out more of the text (125). At an
            # idle's own priority it waited for the whole of a long history to wrap again, a second or more, and a
            # reader who scrolled up meanwhile was taken back to the end. One who scrolls up at the very moment the
            # layout changes still is: nothing here tells that from the layout moving the view.
            self.settle_id = GLib.idle_add(self.settled, priority=GLib.PRIORITY_HIGH_IDLE + 22)

    def settled(self) -> bool:
        """After a change of layout: back to the end, if the view was following it; and a view the end has
        come to (the text got shorter, or all fits) follows it from now on. False, so it runs once as an
        idle callback."""
        self.settle_id, self.relayout = None, False
        if self.at_end():
            self.following = True
            self.clear_unread()
        elif self.following:
            self.follow_soon()
        return False

    def jump_to_end(self) -> None:
        """The pill was pressed: go to the newest line, and the caret with it, so the arrow keys go on from
        there and not from the place that was being read."""
        newest = self.buffer.get_end_iter()
        newest.backward_line()  # the text ends with a line break: this is the start of the last line
        self.buffer.place_cursor(newest)
        self.clear_unread()
        self.following = True
        self.follow_soon()

    def at_end(self) -> bool:
        """Whether the view is scrolled to the end, give or take 24 px."""
        adjustment = self.scroller.get_vadjustment()
        return adjustment.get_value() + adjustment.get_page_size() >= adjustment.get_upper() - 24

    def follow_soon(self) -> None:
        """Go to the end once the text is laid out, however long that takes (an idle's own priority is after
        GtkTextView's). Asked to scroll before, GTK would keep that for later, and either take a reader who has
        scrolled up since back to the end, or never get round to it."""
        if self.follow_id is None:
            self.follow_id = GLib.idle_add(self.follow_end)

    def follow_end(self) -> bool:
        """Go to the end, unless the reader has scrolled up since. False, so it runs once as an idle callback."""
        self.follow_id = None
        if self.following:
            self.scroll_to_end()
        return False

    def scroll_to_end(self) -> bool:
        """Scroll to the last line. False, so it runs once as an idle callback."""
        if not self.closed:  # closed as soon as it opened: the view has let go of the text
            self.view.scroll_to_mark(self.end, 0, False, 0, 1)
        return False

    def show_page(self) -> None:
        """Show the text, or while there is none, 'No captions yet'."""
        self.stack.set_visible_child_name('text' if self.buffer.get_char_count() else 'empty')

    def find(self, keep: bool = False, since: int = 0) -> None:
        """Highlight every match of the search text and go to the newest (or keep the place).
        Matches before offset since are kept: apply() passes where its new lines begin, so live
        captions search only those again, however long the history is."""
        text = self.entry.get_text()
        if '\n' in text or text != self.searched:  # other text, or pasted lines whose match could begin before since
            since = 0
        self.searched = text
        # Matches in the lines apply() replaced had their start marks left at since (they keep to the left)
        kept = bisect.bisect_left(self.matches, since, key=lambda m: self.buffer.get_iter_at_mark(m[0]).get_offset())
        where, end = self.buffer.get_iter_at_offset(since), self.buffer.get_end_iter()
        self.buffer.remove_tag(self.match_tag, where, end)
        self.buffer.remove_tag(self.current_tag, *self.buffer.get_bounds())
        for a, b in self.matches[kept:]:
            self.buffer.delete_mark(a)
            self.buffer.delete_mark(b)
        del self.matches[kept:]
        while text:
            found = where.forward_search(text, Gtk.TextSearchFlags.CASE_INSENSITIVE, None)
            if found and len(found) == 3:  # (found, start, end) in older PyGObject
                found = found[1:] if found[0] else None
            if not found:
                break
            a, b = found
            self.buffer.apply_tag(self.match_tag, a, b)
            self.matches.append((self.buffer.create_mark(None, a, True), self.buffer.create_mark(None, b, False)))
            where = b
        if keep and 0 <= self.match < len(self.matches):
            self.show_match(scroll=False)
        else:
            self.match = len(self.matches) - 1
            self.show_match(scroll=True)

    def step(self, direction: int) -> None:
        """Go to the next match (1) or the previous one (-1), going round at either end."""
        if self.matches:
            self.buffer.remove_tag(self.current_tag, *self.buffer.get_bounds())
            self.match = (self.match + direction) % len(self.matches)
            self.show_match(scroll=True)

    def show_match(self, scroll: bool) -> None:
        """Highlight the current match and say which it is; with scroll, also go to it."""
        if not self.entry.get_text():
            self.count.set_label('')
        elif not self.matches:
            self.count.set_label('No matches')
        else:
            a, b = self.matches[self.match]
            self.buffer.apply_tag(self.current_tag, self.buffer.get_iter_at_mark(a), self.buffer.get_iter_at_mark(b))
            self.count.set_label(f'{self.match + 1} of {len(self.matches)}')
            if scroll:
                self.buffer.place_cursor(self.buffer.get_iter_at_mark(a))  # the arrow keys go on from the match
                self.view.scroll_to_mark(a, 0.1, True, 0, 0.3)

    def copy_all(self) -> None:
        """Copy every kept session and this one, each under its heading, and say so."""
        self.app.copy_transcript()
        self.toasts.add_toast(Adw.Toast(title='Transcript copied', timeout=2))

    def confirm_delete(self) -> None:
        """Ask before deleting every kept transcript, this session's included."""
        span = engine.history_span(self.app.history_days())
        kept = (f'everything NowCaption has kept from the last {span}' if span
                else 'every transcript NowCaption has kept')
        dialog = Adw.AlertDialog(heading='Delete all transcripts?',
                                 body=f'This deletes {kept}, including this session, and clears the captions '
                                      'on screen.')
        dialog.add_response('cancel', 'Cancel')
        dialog.add_response('delete', 'Delete')
        dialog.set_response_appearance('delete', Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response('cancel')
        dialog.set_close_response('cancel')
        dialog.connect('response', lambda d, response: response == 'delete' and self.app.delete_history())
        dialog.present(self)
