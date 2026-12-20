"""More options: the window for what the caption box's menu has no room for. A sidebar lists its
pages, each in a module of its own, and the page chosen shows beside it, under a header with its
title on the left and Apply on the right. Pages change at once, with nothing animated. On a narrow
window the sidebar and the page take turns."""
from __future__ import annotations

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Pango', '1.0')
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango

from ...settings import APP_ID
from ..screen_fit import fit_height
from ..weak import weakly
from .captions import CaptionsPage
from .languages import LanguagesPage
from .look import LookPage
from .page import OptionsPage
from .start import StartPage
from .tools import ToolsPage
from .transcripts import TranscriptsPage
from .word_fixes import WordFixesPage

# the sidebar's order
PAGES = (CaptionsPage, LanguagesPage, LookPage, WordFixesPage, TranscriptsPage, ToolsPage, StartPage)
NOTE = 'Changes show in the sample first. Press Apply to use them.'
# The groups' headings are small and grey, as in the design, and a page chosen in the sidebar
# shows at once, its row's highlight too. .repaint gives the window a background that looks the
# same but is not, so a page change redraws all of it (see OptionsWindow.on_row_selected).
CSS = """
window.more-options preferencesgroup > box > box.header > box.labels > label.heading { opacity: 0.7; }
window.more-options .navigation-sidebar > row { transition: none; }
window.more-options.repaint { background-color: shade(@window_bg_color, 0.999); }
"""
STYLED = []  # the display the stylesheet was added to, once


def without_icon(layout: str) -> str:
    """The window's button layout (such as KDE Plasma's 'icon:minimize,maximize,close') without
    the app's icon, which the sidebar's title shows already. The buttons stay where they were."""
    return ':'.join(','.join(button for button in side.split(',') if button.strip() != 'icon')
                    for side in layout.split(':'))


def keep(split: Adw.NavigationSplitView) -> bool:
    """An idle callback that only holds split until it runs (see OptionsWindow.show_content)."""
    return GLib.SOURCE_REMOVE


class OptionsWindow(Adw.Window):
    """More options: Captions, Languages, Look, Word fixes, Transcripts, Tools, and Start and shortcuts.
    Choices show on their page (the font and new words in the Look page's sample) and reach the
    captions only with Apply; closing without it drops them. Downloads, word fixes, the
    tools, starting at login and the shortcuts are not choices to compare, so they happen at once."""

    WIDTH, HEIGHT = 820, 640  # px, at first; the pages scroll, so a short screen can have it shorter
    NARROW = 'max-width: 700sp'  # narrower than this, the sidebar and the page take turns
    MIN_WIDTH = 500  # px; the Look page's sample needs 488 of them

    def __init__(self, app) -> None:
        """app: the NowCaption application: its settings and actions, the languages, the word
        list, starting at login and the keyboard shortcuts."""
        super().__init__(application=app, title='More options', default_width=self.WIDTH,
                         width_request=self.MIN_WIDTH, height_request=294)
        fit_height(self, self.HEIGHT)
        self.app = app
        self.chosen = Gio.SimpleActionGroup()  # every page's choices, until Apply
        self.insert_action_group('options', self.chosen)
        self.apply_button = Gtk.Button(label='Apply', css_classes=['suggested-action'],
                                       tooltip_text='Use these choices for the captions')
        self.apply_button.connect('clicked', weakly(self.apply))
        self.pages: dict[str, OptionsPage] = {}
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.NONE)
        for kind in PAGES:
            page = kind(app, self.chosen, weakly(self.show_apply))
            self.pages[page.NAME] = page
            self.stack.add_named(page, page.NAME)
        self.add_css_class('more-options')
        self.style_display()
        layout = Gtk.Settings.get_default().get_property('gtk-decoration-layout') or ''
        self.headers = [self.header(), self.header()]  # the sidebar's, then the page's
        self.page_title = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END,
                               css_classes=['heading'], margin_start=6)
        self.headers[1].pack_start(self.page_title)
        self.headers[1].pack_end(self.apply_button)
        for header in self.headers:
            header.set_decoration_layout(without_icon(layout))
        view = Adw.ToolbarView(content=self.stack, top_bar_style=Adw.ToolbarStyle.RAISED_BORDER)
        view.add_top_bar(self.headers[1])
        self.content = Adw.NavigationPage(tag='page', child=view)  # titled after the page shown
        self.split = Adw.NavigationSplitView(sidebar=self.sidebar(), content=self.content,
                                             min_sidebar_width=200, max_sidebar_width=260)
        self.set_content(self.split)
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(self.NARROW))
        narrow.add_setter(self.split, 'collapsed', True)
        self.add_breakpoint(narrow)
        close = Gtk.ShortcutController()
        close.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string('Escape'),
                                            Gtk.NamedAction.new('window.close')))
        self.add_controller(close)
        self.connect('close-request', weakly(self.on_close))
        self.show_page(CaptionsPage.NAME)
        self.show_apply()

    @staticmethod
    def header() -> Adw.HeaderBar:
        """A header whose title is on its left, put there by the caller, not in its middle."""
        return Adw.HeaderBar(title_widget=Adw.Bin())

    @staticmethod
    def style_display() -> None:
        """Add the window's stylesheet (CSS) to the display, the first time a window opens."""
        display = Gdk.Display.get_default()
        if display not in STYLED:
            css = Gtk.CssProvider()
            css.load_from_string(CSS)
            Gtk.StyleContext.add_provider_for_display(display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            STYLED.append(display)

    def sidebar(self) -> Adw.NavigationPage:
        """The sidebar: the app's icon and More options, the pages, and at its foot a note on Apply."""
        self.list = Gtk.ListBox(css_classes=['navigation-sidebar'])
        self.rows = {}
        for name, page in self.pages.items():
            self.rows[name] = Gtk.ListBoxRow(child=Gtk.Label(label=page.TITLE, xalign=0))
            self.list.append(self.rows[name])
        self.list.connect('row-selected', weakly(self.on_row_selected))
        self.list.connect('row-activated', weakly(self.on_row_activated))
        note = Gtk.Label(label=NOTE, wrap=True, xalign=0, css_classes=['dim-label', 'caption'],
                         margin_start=18, margin_end=12, margin_top=12, margin_bottom=14)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(Gtk.ScrolledWindow(child=self.list, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True))
        box.append(note)
        icon = Gtk.Image(icon_name=APP_ID, pixel_size=20, accessible_role=Gtk.AccessibleRole.PRESENTATION)
        icon.set_visible(Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).has_icon(APP_ID))
        title = Gtk.Box(spacing=8, margin_start=6)
        title.append(icon)
        title.append(Gtk.Label(label='More options', css_classes=['heading']))
        self.headers[0].pack_start(title)
        view = Adw.ToolbarView(content=box, top_bar_style=Adw.ToolbarStyle.RAISED_BORDER)
        view.add_top_bar(self.headers[0])
        return Adw.NavigationPage(title='More options', tag='sidebar', child=view)

    def show_page(self, name: str) -> None:
        """Show the page name ('captions', 'languages'…), as choosing it in the sidebar does."""
        self.list.select_row(self.rows[name])
        self.show_content()

    def on_row_selected(self, listbox, row):
        """A page chosen in the sidebar, with the pointer or the arrow keys: show it."""
        if row is None:
            return
        page = list(self.pages.values())[row.get_index()]
        # GTK's GL and Vulkan renderers draw a letter's top row of pixels (and its bottom one) just
        # outside the area they redraw when text changes, so the page before left dots over this
        # one: over its title ('Word fïxes') and its headings. Redrawn whole, nothing of it stays.
        (self.remove_css_class if self.has_css_class('repaint') else self.add_css_class)('repaint')
        self.stack.set_visible_child(page)
        self.page_title.set_label(page.TITLE)  # on the left of the header, as in the design
        self.content.set_title(page.TITLE)  # what a screen reader and a narrow window's back button say

    def on_row_activated(self, listbox, row):
        """A page clicked or opened with Enter: on a narrow window, go to it from the sidebar."""
        self.show_content()

    def show_content(self, show: bool = True) -> None:
        """On a narrow window, show the page (or, show=False, the sidebar).

        libadwaita (1.10 here) finishes this in an idle callback that it gives the split view
        without a reference. A window closed and freed before that ran had 4 bytes of freed memory
        set to 0, which crashed Python later, somewhere else. So the split view is held until an
        idle after libadwaita's has run."""
        self.split.set_show_content(show)
        GLib.idle_add(keep, self.split, priority=GLib.PRIORITY_LOW)

    def on_close(self, window):
        """Closing: the pages let go of what they put outside the window; it closes as usual."""
        for page in self.pages.values():
            page.close()
        return False

    # --- choices and Apply --------------------------------------------------------------------

    def changed(self) -> dict[str, str]:
        """Every choice made here that differs from what the captions use: action name -> value."""
        return {name: value for page in self.pages.values() for name, value in page.changed().items()}

    def show_apply(self) -> None:
        """Allow Apply once a choice differs from what the captions use."""
        self.apply_button.set_sensitive(bool(self.changed()))

    def apply(self, button: Gtk.Button | None = None) -> None:
        """Use the choices made here for the captions."""
        for page in self.pages.values():
            page.apply()
        self.show_apply()

    # --- what the app tells the window --------------------------------------------------------

    def show_languages(self) -> None:
        """The languages changed (a download, a removal, a check): show them again."""
        self.pages[CaptionsPage.NAME].show_spoken()
        self.pages[LanguagesPage.NAME].show_languages()
        self.show_apply()

    def pick_language(self, code: str) -> None:
        """A language was just downloaded: choose it as the language spoken, so Apply uses it."""
        self.pages[CaptionsPage.NAME].pick_language(code)

    def show_shortcuts(self) -> None:
        """The keyboard shortcuts' keys, or whether they work, changed: show them again."""
        self.pages[StartPage.NAME].show_shortcuts()

