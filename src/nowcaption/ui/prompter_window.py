"""The teleprompter's window: write, paste or open a script, then read it aloud while it follows by
itself, or goes on at a steady speed. The listening and the pace are the app's (start_prompter,
pause_prompter, move_prompter, pace_prompter, stop_prompter and prompter, whose state it shows); it
calls show_state() and show_place() with the news."""
from __future__ import annotations

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango

from .. import engine
from ..style import COLOURS, PROMPTER_SIZES, PROMPTER_SPEED, PROMPTER_SPEEDS
from ..words import has_cjk, units
from .prompter_view import ScriptView
from .screen_fit import captions_room, fit_height
from .script_file import NoScript, read_script
from .weak import weakly

KEEP_S = 2           # the script is kept this long after the last key, in case the computer goes off
HINTS = {'loading': 'Getting ready…', 'listening': 'Start reading: the text follows your voice',
         'rolling': 'Space pauses, ← and → change the speed', 'paused': 'Paused'}
BARS_S = 2.5         # in full screen the buttons go this long after the pointer last moved


def duration_text(text: str, speed: int = PROMPTER_SPEED) -> str:
    """'312 words · about 2 min' at this many words a minute, '' for no words."""
    count = len(units(text))
    if not count:
        return ''
    minutes = max(1, round(engine.SteadyPace(text).total / speed))
    what = 'character' if has_cjk(text) else 'word'
    return f'{count:,} {what}{"" if count == 1 else "s"} · about {minutes} min'


class PrompterWindow(Adw.Window):
    """Two pages: 'script', to write it, and 'reading'."""

    def __init__(self, app) -> None:
        """app: the NowCaption application: its settings, its languages and the teleprompter."""
        super().__init__(application=app, title='Teleprompter', default_width=920)
        fit_height(self, 680, captions_room(app))  # or they cover Start reading on a small screen
        self.app, self.codes, self.moved, self.bars_id, self.keep_id = app, [], None, None, None
        self.speed_labels = []  # each with what comes after the number
        self.heading = Adw.WindowTitle(title='Teleprompter')
        self.header = Adw.HeaderBar(title_widget=self.heading)
        self.back = self.icon_button('go-previous-symbolic', 'Back to the script', self.on_back)
        self.open = self.icon_button('document-open-symbolic', 'Open a text file…', self.on_open)
        self.full = self.icon_button('view-fullscreen-symbolic', 'Full screen (F11)', self.on_full)
        self.pause = self.icon_button('media-playback-pause-symbolic', 'Pause (Space)', self.on_pause)
        self.look = Gtk.MenuButton(icon_name='open-menu-symbolic', tooltip_text='How it looks')
        self.look.update_property([Gtk.AccessibleProperty.LABEL], ['How it looks'])
        self.look.set_popover(Gtk.Popover(child=self.look_page()))
        self.header.pack_start(self.back)
        self.header.pack_start(self.open)
        for button in (self.look, self.full, self.pause):
            self.header.pack_end(button)
        self.view = ScriptView(weakly(self.on_pick))
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.stack.add_named(self.script_page(), 'script')
        self.stack.add_named(self.view, 'reading')
        self.toasts = Adw.ToastOverlay(child=self.stack)
        self.page = Adw.ToolbarView(content=self.toasts)
        self.page.add_top_bar(self.header)
        self.set_content(self.page)
        motion = Gtk.EventControllerMotion()
        motion.connect('motion', weakly(self.on_motion))
        self.add_controller(motion)
        keys = Gtk.EventControllerKey(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        keys.connect('key-pressed', weakly(self.on_key))
        self.add_controller(keys)
        self.connect('notify::fullscreened', weakly(self.on_fullscreened))
        self.connect('close-request', weakly(self.on_close))
        self.text.get_buffer().set_text(app.prompter_script())
        self.on_typed(None)  # an empty script changes nothing, so GTK says nothing
        self.list_languages()
        self.show_speed()
        self.restyle()
        self.show_state()

    def icon_button(self, icon: str, label: str, run) -> Gtk.Button:
        """A button of the header bar."""
        button = Gtk.Button(icon_name=icon, tooltip_text=label)
        button.update_property([Gtk.AccessibleProperty.LABEL], [label])
        button.connect('clicked', weakly(run))
        return button

    # --- the pages --------------------------------------------------------------------------------------

    def script_page(self) -> Gtk.Widget:
        """The script, the language it is read in, about how long it takes, and Start reading."""
        self.text = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=18, right_margin=18, top_margin=14,
                                 bottom_margin=14, accepts_tab=False, css_classes=['prompter-script'])
        self.text.update_property([Gtk.AccessibleProperty.LABEL], ['Your script'])
        self.text.get_buffer().connect('changed', weakly(self.on_typed))
        self.hint = Gtk.Label(label='Type or paste your script here, or open a text file', can_target=False, wrap=True,
                              css_classes=['dim-label', 'prompter-script'], halign=Gtk.Align.START,
                              valign=Gtk.Align.START, margin_start=18, margin_top=14)
        paper = Gtk.Overlay(child=Gtk.ScrolledWindow(child=self.text, vexpand=True), css_classes=['card'],
                            overflow=Gtk.Overflow.HIDDEN)
        paper.add_overlay(self.hint)
        self.mode = Gtk.DropDown(model=Gtk.StringList.new(['Follow my voice', 'Steady speed']),
                                 tooltip_text='How the script scrolls')
        self.mode.update_property([Gtk.AccessibleProperty.LABEL], ['How the script scrolls'])
        self.mode.set_selected(self.app.settings.get('prompter_steady'))
        self.mode.connect('notify::selected', weakly(self.on_mode))
        self.language = Gtk.DropDown(tooltip_text='The language you read in')
        self.language.update_property([Gtk.AccessibleProperty.LABEL], ['The language you read in'])
        self.speed = self.speed_steps(' words/min')
        self.length = Gtk.Label(css_classes=['dim-label', 'numeric'], hexpand=True, xalign=0,
                                ellipsize=Pango.EllipsizeMode.END)
        self.start = Gtk.Button(label='Start reading', css_classes=['pill', 'suggested-action'])
        self.start.connect('clicked', weakly(self.on_start))
        row = Gtk.Box(spacing=12)
        for child in (self.mode, self.language, self.speed, self.length, self.start):
            row.append(child)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=6, margin_bottom=18,
                      margin_start=18, margin_end=18)
        box.append(paper)
        box.append(row)
        return box

    def look_page(self) -> Gtk.Widget:
        """What the menu button opens: the steady speed, the text's size and colour, mirroring, and hiding
        the captions."""
        settings = self.app.settings
        group = Adw.PreferencesGroup(width_request=340)
        self.speed_row = Adw.ActionRow(title='Speed', subtitle='Words a minute')
        self.speed_row.add_suffix(self.speed_steps(''))
        group.add(self.speed_row)
        sizes = Adw.ActionRow(title='Text size')
        self.size_label = Gtk.Label(css_classes=['numeric'], width_chars=4)
        for child in (self.stepper('−', 'Smaller text (Ctrl+−)', self.on_smaller), self.size_label,
                      self.stepper('+', 'Larger text (Ctrl++)', self.on_larger)):
            sizes.add_suffix(child)
        group.add(sizes)
        self.colour = Adw.ComboRow(title='Text colour',
                                   model=Gtk.StringList.new([name for name, _ in COLOURS.values()]))
        self.colour.set_selected(list(COLOURS).index(settings.get('prompter_colour')))
        self.colour.connect('notify::selected', weakly(self.on_colour))
        group.add(self.colour)
        self.mirrored = Adw.SwitchRow(title='Mirrored', subtitle='For teleprompter glass',
                                      active=settings.get('prompter_mirror'))
        self.mirrored.connect('notify::active', weakly(self.on_mirrored))
        group.add(self.mirrored)
        self.hide = Adw.SwitchRow(title='Hide the captions while reading', active=settings.get('prompter_hide'))
        self.hide.connect('notify::active', weakly(self.on_hide))
        group.add(self.hide)
        return group

    def speed_steps(self, unit: str) -> Gtk.Box:
        """The steady speed, with − and +: on the script's page, and in the menu for while it scrolls."""
        box = Gtk.Box(spacing=6)
        label = Gtk.Label(css_classes=['numeric'], width_chars=4, tooltip_text='Words a minute')
        for child in (self.stepper('−', 'Slower (←, while it scrolls)', self.on_slower), label,
                      self.stepper('+', 'Faster (→, while it scrolls)', self.on_faster)):
            box.append(child)
        self.speed_labels.append((label, unit))
        return box

    def stepper(self, sign: str, label: str, run) -> Gtk.Button:
        """A − or + beside a number."""
        button = Gtk.Button(label=sign, tooltip_text=label, valign=Gtk.Align.CENTER, css_classes=['circular'])
        button.update_property([Gtk.AccessibleProperty.LABEL], [label])
        button.connect('clicked', weakly(run))
        return button

    # --- the script ---------------------------------------------------------------------------------------

    def script(self) -> str:
        """The script as it is typed now."""
        buffer = self.text.get_buffer()
        return buffer.get_text(*buffer.get_bounds(), False)

    def on_typed(self, buffer):
        """The script changed: about how long it now takes to read; and it is kept soon."""
        if buffer:
            if self.keep_id:
                GLib.source_remove(self.keep_id)
            self.keep_id = GLib.timeout_add(KEEP_S * 1000, weakly(self.on_keep))
        text = self.script()
        self.hint.set_visible(not text)
        self.show_length(text)
        self.start.set_sensitive(bool(units(text)))

    def show_length(self, text: str) -> None:
        """How many words, and about how long they take at the steady speed, or read calmly."""
        steady = self.app.settings.get('prompter_steady')
        speed = self.app.settings.get('prompter_speed') if steady else PROMPTER_SPEED
        self.length.set_label(duration_text(text, speed))
        self.length.set_tooltip_text(self.length.get_label() or None)  # where there is no room for it

    def on_mode(self, dropdown, pspec):
        """With the voice, or at a steady speed."""
        self.app.settings.set('prompter_steady', bool(dropdown.get_selected()))
        self.show_speed()

    def on_close(self, window):
        """The window is closing (the app keeps the script): no timer comes after it."""
        for timer in (self.keep_id, self.bars_id):
            if timer:
                GLib.source_remove(timer)
        self.keep_id = self.bars_id = None
        # The input method goes before the window does: were anything to hold the closed window a moment longer, GTK
        # 4.24 would still tell it where the caret is, and IBus's ends the program (see TranscriptWindow's view).
        self.text.set_property('im-module', 'gtk-im-context-simple')
        return False

    def on_keep(self):
        """No key for a moment: keep the script."""
        self.keep_id = None
        self.app.keep_prompter_script(self.script())
        return False

    def replace(self, text: str) -> None:
        """Another script, which Ctrl+Z takes back."""
        buffer = self.text.get_buffer()
        buffer.begin_user_action()
        buffer.delete(*buffer.get_bounds())
        buffer.insert(buffer.get_start_iter(), text)
        buffer.end_user_action()

    def list_languages(self) -> None:
        """List the languages installed, with the captions' chosen, unless another was."""
        before = self.chosen_language() if self.codes else ''
        spoken = self.app.languages_spoken()
        if self.codes == [code for code, _, _ in spoken]:
            return
        self.codes = [code for code, _, _ in spoken]
        self.language.set_model(Gtk.StringList.new([title for _, title, _ in spoken]))
        for code in (before, self.app.settings.get('language')):
            if code in self.codes:
                self.language.set_selected(self.codes.index(code))
                break

    def chosen_language(self) -> str:
        """The code of the language chosen, English while there is none."""
        i = self.language.get_selected()
        return self.codes[i] if 0 <= i < len(self.codes) else engine.ENGLISH

    def on_open(self, button):
        """Open a text file…: its text takes the place of the script."""
        dialog = Gtk.FileDialog(title='Open a script')
        text, every = Gtk.FileFilter(name='Text files'), Gtk.FileFilter(name='All files')
        text.add_mime_type('text/plain')
        every.add_pattern('*')
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(text)
        filters.append(every)
        dialog.set_filters(filters)
        dialog.open(self, None, weakly(self.on_opened))

    def on_opened(self, dialog, result):
        """A file was chosen, or the dialog closed without one."""
        try:
            self.read_file(dialog.open_finish(result))
        except GLib.Error as e:
            if not e.matches(Gtk.DialogError.quark(), Gtk.DialogError.DISMISSED):
                self.say(f'Could not open the file: {e.message}')

    def read_file(self, f: Gio.File) -> None:
        """Make this file's text the script; say so if it is not text."""
        try:
            self.replace(read_script(f))
        except NoScript as e:
            self.say(str(e))

    def take(self, files: list[Gio.File]) -> None:
        """Text files opened with NowCaption: the first becomes the script, unless one is being read."""
        if self.app.prompter.state != 'idle':
            return self.say('Go back to the script first, then open the next file')
        before = self.script()
        try:
            self.read_file(files[0])
        except GLib.Error as e:
            return self.say(f'Could not open the file: {e.message}')
        if before.strip() and self.script() != before:
            self.say('Ctrl+Z brings back the script that was here')

    def say(self, text: str) -> None:
        """A short message at the bottom."""
        self.toasts.add_toast(Adw.Toast(title=text, use_markup=False))

    # --- reading ------------------------------------------------------------------------------------------

    def on_start(self, button=None):
        """Start reading: from the script's first line."""
        text = self.script().strip()
        if not units(text):
            return
        self.view.set_script(text, self.chosen_language(), self.app.settings.get('font'),
                             self.app.settings.get('chinese_script'))
        self.app.start_prompter(text, self.chosen_language())

    def show_state(self) -> None:
        """Show the page and the buttons for what the teleprompter is doing."""
        prompter = self.app.prompter
        reading = prompter.state != 'idle'
        before = self.stack.get_visible_child_name()
        self.stack.set_visible_child_name('reading' if reading else 'script')
        for button in (self.back, self.pause):
            button.set_visible(reading)
        self.open.set_visible(not reading)
        paused = prompter.state == 'paused'
        self.pause.set_icon_name('media-playback-start-symbolic' if paused else 'media-playback-pause-symbolic')
        label = 'Go on (Space)' if paused else 'Pause (Space)'
        self.pause.set_tooltip_text(label)
        self.pause.update_property([Gtk.AccessibleProperty.LABEL], [label])
        self.pause.set_sensitive(prompter.state in ('listening', 'rolling', 'paused'))
        self.show_hint()
        if reading and before == 'script':
            self.view.grab_focus()
        elif not reading:
            if self.is_fullscreen():
                self.unfullscreen()
            self.text.grab_focus()
        self.show_bars()

    def show_hint(self) -> None:
        """Under the title: what to do, or what is wrong. Nothing once the reading is under way."""
        prompter = self.app.prompter
        started = prompter.follower is not None and prompter.follower.place >= 0
        hint = prompter.message or ('' if prompter.state == 'listening' and started else HINTS.get(prompter.state, ''))
        if prompter.pace and prompter.ended():
            hint = 'The end. Space starts again from the top'
        elif prompter.pace and (started or prompter.state == 'paused'):
            speed = f'{self.app.settings.get("prompter_speed")} words a minute'
            hint = speed if prompter.state == 'rolling' else f'{hint} · {speed}'
        self.heading.set_subtitle(hint)

    def show_place(self, at_once: bool = False) -> None:
        """The reader got to another word."""
        follower = self.app.prompter.follower
        if follower is None:
            return
        place, spans = follower.place, follower.spans
        said = spans[place][1] if place >= 0 else 0
        following = next((start for start, _ in spans[place + 1:] if start >= said), said)
        self.view.show_place(said, following, at_once)
        self.show_hint()

    def on_back(self, button=None):
        """Back to the script: stop listening."""
        self.app.stop_prompter()

    def on_pause(self, button=None):
        """Pause, or go on."""
        self.app.pause_prompter(self.app.prompter.state != 'paused')

    def on_pick(self, offset):
        """A word was clicked: it is the next one to read."""
        follower = self.app.prompter.follower
        if follower:
            self.app.move_prompter(follower.at_offset(offset) - 1)

    def step(self, rows: int) -> None:
        """Up (-1) or down (1) a row, by the arrow keys, to its first word; over empty rows, to the next."""
        follower = self.app.prompter.follower
        if not follower or not len(follower):
            return
        here, before = follower.spans[min(follower.place + 1, len(follower) - 1)][0], None
        for n in range(1, 100):
            there = self.view.row(here, rows * n)
            place = follower.from_offset(there) - 1
            if (place - follower.place) * rows > 0 and place < len(follower) - 1:
                return self.app.move_prompter(place)
            if there == before:  # the script's first or last row
                return
            before = there

    def on_key(self, controller, key, code, state):
        """Keys while reading: Space pauses, up and down move, left and right change the steady speed,
        Escape leaves full screen, then the reading; F11 and Ctrl with + or − any time."""
        if state & Gdk.ModifierType.CONTROL_MASK:
            step = {Gdk.KEY_plus: 1, Gdk.KEY_equal: 1, Gdk.KEY_KP_Add: 1, Gdk.KEY_minus: -1,
                    Gdk.KEY_KP_Subtract: -1}.get(key)
            if step:
                self.resize(step)
            return bool(step)
        if key == Gdk.KEY_F11:
            self.on_full()
            return True
        if self.app.prompter.state == 'idle':
            return False
        if key == Gdk.KEY_space:
            self.on_pause()
        elif key in (Gdk.KEY_Up, Gdk.KEY_Down):
            self.step(-1 if key == Gdk.KEY_Up else 1)
        elif key in (Gdk.KEY_Left, Gdk.KEY_Right) and self.app.prompter.pace:
            self.change_speed(-1 if key == Gdk.KEY_Left else 1)
        elif key == Gdk.KEY_Escape:
            self.unfullscreen() if self.is_fullscreen() else self.on_back()
        else:
            return False
        return True

    # --- how it looks -------------------------------------------------------------------------------------

    def restyle(self) -> None:
        """Show the script as the settings say."""
        settings = self.app.settings
        size = settings.get('prompter_size')
        self.size_label.set_label(str(size))
        self.view.set_look(size, settings.get('prompter_colour'), settings.get('prompter_mirror'))

    def resize(self, step: int) -> None:
        """The next size up or down."""
        size = self.app.settings.get('prompter_size')
        at = min(range(len(PROMPTER_SIZES)), key=lambda i: abs(PROMPTER_SIZES[i] - size)) + step
        self.app.settings.set('prompter_size', PROMPTER_SIZES[max(0, min(at, len(PROMPTER_SIZES) - 1))])
        self.restyle()

    def show_speed(self) -> None:
        """The language while it follows the voice, or else the steady speed; and how long that takes."""
        steady = self.app.settings.get('prompter_steady')
        self.language.set_visible(not steady)
        for child in (self.speed, self.speed_row):
            child.set_visible(steady)
        for label, unit in self.speed_labels:
            label.set_label(f"{self.app.settings.get('prompter_speed')}{unit}")
        self.show_length(self.script())

    def change_speed(self, step: int) -> None:
        """Slower (-1) or faster (1), and say how fast, also in full screen."""
        low, high = PROMPTER_SPEEDS[0], PROMPTER_SPEEDS[-1]
        speed = self.app.settings.get('prompter_speed') + step * PROMPTER_SPEEDS.step
        self.app.pace_prompter(max(low, min(speed, high)))
        self.show_speed()

    def on_slower(self, button):
        """−."""
        self.change_speed(-1)

    def on_faster(self, button):
        """+."""
        self.change_speed(+1)

    def on_smaller(self, button):
        """−."""
        self.resize(-1)

    def on_larger(self, button):
        """+."""
        self.resize(+1)

    def on_colour(self, row, pspec):
        """Another text colour."""
        self.app.settings.set('prompter_colour', list(COLOURS)[row.get_selected()])
        self.restyle()

    def on_mirrored(self, row, pspec):
        """Mirrored, or not."""
        self.app.settings.set('prompter_mirror', row.get_active())
        self.restyle()

    def on_hide(self, row, pspec):
        """Whether the captions hide during the next reading."""
        self.app.settings.set('prompter_hide', row.get_active())

    # --- full screen --------------------------------------------------------------------------------------

    def on_full(self, button=None):
        """Full screen, or back."""
        self.unfullscreen() if self.is_fullscreen() else self.fullscreen()

    def on_fullscreened(self, window, pspec):
        """Full screen came or went."""
        full = self.is_fullscreen()
        self.full.set_icon_name('view-restore-symbolic' if full else 'view-fullscreen-symbolic')
        self.page.set_extend_content_to_top_edge(full)
        self.page.set_top_bar_style(Adw.ToolbarStyle.RAISED if full else Adw.ToolbarStyle.FLAT)  # over the text
        self.show_bars()

    def show_bars(self) -> None:
        """The header bar: always there in a window; in full screen, while reading, only for a moment
        after the pointer moved."""
        if self.bars_id:
            GLib.source_remove(self.bars_id)
            self.bars_id = None
        self.page.set_reveal_top_bars(True)
        self.view.hide_pointer(False)
        prompter = self.app.prompter
        if self.is_fullscreen() and prompter.state != 'idle' and not prompter.message:  # a problem stays in sight
            self.bars_id = GLib.timeout_add(int(BARS_S * 1000), weakly(self.on_hide_bars))

    def on_hide_bars(self):
        """The pointer has been still for a while."""
        self.bars_id = None
        if self.look.get_popover().get_visible():
            self.show_bars()
        elif self.is_fullscreen():
            self.page.set_reveal_top_bars(False)
            self.view.hide_pointer(True)
        return False

    def on_motion(self, controller, x, y):
        """The pointer moved (GTK also says so when only what is under it did)."""
        if (x, y) != self.moved:
            self.moved = (x, y)
            if self.is_fullscreen():
                self.show_bars()
