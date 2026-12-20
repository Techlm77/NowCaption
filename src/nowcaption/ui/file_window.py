"""The Subtitles from a file window: choose a video or sound file (or drop one on it), watch how far
it is, then look at the subtitles and save them. The work is the app's (start_file, cancel_file,
save_file_subtitles and file_job, which it shows); it calls show_job() and saved() with the news."""
from __future__ import annotations

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango

from .. import engine
from ..words import has_cjk
from .fonts import JAPANESE_FAMILY, chinese_families, line_family
from .screen_fit import captions_room, fit_height
from .weak import weakly

ABOUT = ('Choose a video or sound file, or drop one here. NowCaption listens to it on this computer, much faster '
         'than playing it, and writes its subtitles.')
# libadwaita 1.5 leaves a dialog open for good if it is closed before its first frames are drawn
OPENING_MS = 300
MORE_LANGUAGES = 'Download others under More options → Languages'


def clock(seconds: float) -> str:
    """'3:27', or '1:02:05' from an hour."""
    minutes, s = divmod(int(seconds), 60)
    hours, m = divmod(minutes, 60)
    return f'{hours}:{m:02d}:{s:02d}' if hours else f'{m}:{s:02d}'


def left_text(seconds: float) -> str:
    """'about 4 min left'."""
    if seconds < 60:
        return 'less than a minute left'
    hours, minutes = divmod(round(seconds / 60), 60)
    return f'about {hours} h {minutes} min left' if hours else f'about {minutes} min left'


def faster(pieces: int) -> str:
    """What Turbo gains with this many pieces at once: 1.7 times the speed with 2, 2.7 with 4 and 3.6
    with 6 (a Ryzen 7, English)."""
    return ('About 3 times faster' if pieces >= 6 else 'About 2.5 times faster' if pieces >= 4 else
            'About twice as fast' if pieces == 3 else 'About 1.5 times faster')


def pill(label: str, *classes: str) -> Gtk.Button:
    """A large round button."""
    return Gtk.Button(label=label, css_classes=['pill', *classes], halign=Gtk.Align.CENTER)


def column(*children: Gtk.Widget) -> Adw.Clamp:
    """These widgets under each other, no wider than reads well."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
    for child in children:
        box.append(child)
    return Adw.Clamp(child=box, maximum_size=460)


class FileWindow(Adw.Window):
    """One page for each step: 'choose', 'running', 'done' and 'failed'."""

    def __init__(self, app) -> None:
        """app: the NowCaption application: its settings, its languages and the file's subtitles."""
        super().__init__(application=app, title='Subtitles from a file', default_width=560)
        fit_height(self, 640, captions_room(app))  # each page scrolls, so on a short screen it can be shorter
        self.app, self.sure = app, False  # sure: the user agreed to close it all the same
        self.codes = []  # the languages listed, in their order
        self.primary = {}  # each page's main button, which Enter presses
        self.asking = None  # the dialog that asks before letting a file go, while it is open
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.stack.add_named(self.choose_page(), 'choose')
        self.stack.add_named(self.running_page(), 'running')
        self.stack.add_named(self.done_page(), 'done')
        self.stack.add_named(self.failed_page(), 'failed')
        self.toasts = Adw.ToastOverlay(child=self.stack)
        page = Adw.ToolbarView(content=self.toasts)
        page.add_top_bar(Adw.HeaderBar())
        self.set_content(page)
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect('drop', weakly(self.on_drop))
        self.add_controller(drop)
        self.show_job()

    # --- the pages ------------------------------------------------------------------------------

    def choose_page(self) -> Gtk.Widget:
        """The language spoken in the file, Turbo, and Choose a file…."""
        group = Adw.PreferencesGroup()
        self.language = Adw.ComboRow(title='Language spoken in the file', subtitle=MORE_LANGUAGES)
        group.add(self.language)
        self.turbo = Adw.SwitchRow(title='Turbo', active=self.app.settings.get('file_turbo'))
        cores = engine.turbo_pieces()
        self.turbo.set_subtitle(f'{faster(cores)}, using up to {cores} processor cores instead of 1. Leave it off '
                                'while you play a game or on battery.')
        self.turbo.set_visible(cores > 1)
        group.add(self.turbo)
        choose = self.primary['choose'] = pill('Choose a file…', 'suggested-action')
        choose.connect('clicked', weakly(self.choose))
        self.list_languages()
        return Adw.StatusPage(icon_name='video-x-generic-symbolic', title='Subtitles from a file', description=ABOUT,
                              css_classes=['compact'], child=column(group, choose))

    def running_page(self) -> Gtk.Widget:
        """How far the file is, its newest line, and Cancel."""
        self.bar = Gtk.ProgressBar()
        self.bar.update_property([Gtk.AccessibleProperty.LABEL], ['How much of the file is done'])
        self.times = Gtk.Label(css_classes=['dim-label', 'numeric'])
        progress = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        progress.append(self.bar)
        progress.append(self.times)
        self.line = Gtk.Label(wrap=True, lines=3, ellipsize=Pango.EllipsizeMode.END, justify=Gtk.Justification.CENTER,
                              height_request=60, yalign=0)
        cancel = pill('Cancel')
        cancel.connect('clicked', weakly(self.on_again))
        self.running = Adw.StatusPage(icon_name='video-x-generic-symbolic', description='Making the subtitles…',
                                      css_classes=['compact'], child=column(progress, self.line, cancel))
        return self.running

    def done_page(self) -> Gtk.Widget:
        """The subtitles, and where to save them."""
        self.text = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                 left_margin=12, right_margin=12, top_margin=12, bottom_margin=12)
        self.text.update_property([Gtk.AccessibleProperty.LABEL], ['The subtitles'])
        self.preview = Gtk.ScrolledWindow(child=self.text, height_request=230, css_classes=['card'],
                                          overflow=Gtk.Overflow.HIDDEN)
        self.save_row = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER, homogeneous=True)
        for kind, label, classes in (('srt', 'Save as SRT…', ['suggested-action']), ('vtt', 'Save as WebVTT…', [])):
            button = pill(label, *classes)
            button.set_name(kind)
            button.connect('clicked', weakly(self.on_save))
            self.save_row.append(button)
        self.primary['done'] = self.save_row.get_first_child()
        again = pill('Another file', 'flat')
        again.connect('clicked', weakly(self.on_again))
        self.done = Adw.StatusPage(css_classes=['compact'], child=column(self.preview, self.save_row, again))
        return self.done

    def failed_page(self) -> Gtk.Widget:
        """Why there are no subtitles."""
        again = self.primary['failed'] = pill('Choose another file', 'suggested-action')
        again.connect('clicked', weakly(self.on_again))
        self.failed = Adw.StatusPage(icon_name='dialog-warning-symbolic', title='Could not make the subtitles',
                                     css_classes=['compact'], child=column(again))
        return self.failed

    # --- showing the file -----------------------------------------------------------------------

    def list_languages(self) -> None:
        """List the languages installed, with the captions' chosen, unless another was."""
        before = self.chosen_language() if self.codes else ''
        spoken = self.app.languages_spoken()
        if self.codes == [code for code, _, _ in spoken]:
            return  # nothing new: a download's progress also comes here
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

    def show_job(self) -> None:
        """Show the page for the file's state, with its news."""
        job = self.app.file_job
        state = job.state if job else 'choose'
        if state == 'running':
            self.show_progress(job)
        elif self.stack.get_visible_child_name() != state:  # these are shown once
            if self.asking:  # what it asked about has just changed: its answer no longer counts
                dialog, self.asking = self.asking, None
                GLib.timeout_add(OPENING_MS, dialog.force_close)
            if state == 'choose':
                self.list_languages()
            elif state == 'done':
                self.show_subtitles(job)
            else:
                self.failed.set_description(GLib.markup_escape_text(f'{job.name}\n\n{job.message}'))
        if self.stack.get_visible_child_name() != state or (state in self.primary and not self.get_focus()):
            self.stack.set_visible_child_name(state)
            if state in self.primary:
                self.primary[state].grab_focus()
            else:  # GTK chose Cancel: an Enter meant for something else would stop the work
                self.set_focus(None)

    def show_progress(self, job) -> None:
        """How far the file is, and its newest line."""
        self.running.set_title(job.name)
        if job.duration:
            self.bar.set_fraction(min(1.0, job.seconds / job.duration))
            text = f'{clock(job.seconds)} of {clock(job.duration)}'
            if job.left is not None:
                text += f' · {left_text(job.left)}'
        else:  # some files do not say how long they are
            self.bar.pulse()
            text = clock(job.seconds) if job.seconds else 'Starting…'
        self.times.set_label(text)
        self.line.set_label(job.line)
        self.line.set_attributes(self.font_for(job.line))

    def show_subtitles(self, job) -> None:
        """The subtitles of a finished file, or that it has no speech."""
        text = engine.file_subtitles('srt', job.lines)
        self.preview.set_visible(bool(text))
        self.save_row.set_visible(bool(text))
        buffer = self.text.get_buffer()
        buffer.set_text(text.lstrip('\ufeff').replace('\r\n', '\n').rstrip())
        if has_cjk(text):
            tag = buffer.create_tag(None, family=self.family(text))
            buffer.apply_tag(tag, *buffer.get_bounds())
        self.preview.get_vadjustment().set_value(0)
        self.done.set_title('Subtitles ready' if text else 'No speech found')
        if text:
            count = text.count(' --> ')
            subtitles = '1 subtitle' if count == 1 else f'{count} subtitles'
            about = f'{job.name}\n{subtitles} for {clock(job.seconds)} of sound'
        else:
            about = f'NowCaption heard no words in {job.name}. Check that the right language is chosen.'
        self.done.set_description(GLib.markup_escape_text(about))

    def family(self, text: str) -> str:
        """The fonts for Chinese or Japanese text, as the captions have them."""
        japanese = line_family(text, self.chosen_language()) == JAPANESE_FAMILY
        return chinese_families(JAPANESE_FAMILY) if japanese else chinese_families()

    def font_for(self, text: str) -> Pango.AttrList | None:
        """The same, for a label; None for any other text."""
        if not has_cjk(text):
            return None
        attributes = Pango.AttrList()
        attributes.insert(Pango.attr_family_new(self.family(text)))
        return attributes

    def saved(self, error: str) -> None:
        """The subtitles were saved, or could not be."""
        self.toasts.add_toast(Adw.Toast(title=f'Could not save the subtitles: {error}' if error else 'Subtitles saved',
                                        use_markup=False))

    # --- what the user does ---------------------------------------------------------------------

    def choose(self, button=None) -> None:
        """Ask for a file, and start on it."""
        dialog = Gtk.FileDialog(title='Choose a video or sound file')
        media, every = Gtk.FileFilter(name='Video and sound'), Gtk.FileFilter(name='All files')
        media.add_mime_type('video/*')
        media.add_mime_type('audio/*')
        every.add_pattern('*')
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(media)
        filters.append(every)
        dialog.set_filters(filters)
        dialog.open(self, None, weakly(self.on_chosen))

    def on_chosen(self, dialog, result):
        """A file was chosen, or the dialog closed without one."""
        try:
            f = dialog.open_finish(result)
        except GLib.Error as e:
            if not e.matches(Gtk.DialogError.quark(), Gtk.DialogError.DISMISSED):
                self.toasts.add_toast(Adw.Toast(title=f'Could not open the file: {e.message}', use_markup=False))
            return
        self.start(f)

    def on_drop(self, target, value, x, y):
        """Files dropped on the window: start on the first, unless another is being worked on or its
        subtitles are not saved yet."""
        files = value.get_files()
        if not files or self.unfinished():
            return False
        self.start(files[0])
        return True

    def take(self, files: list[Gio.File]) -> None:
        """Files opened with NowCaption: start on the first, unless another is being worked on or its
        subtitles are not saved yet, and say so."""
        if self.unfinished():
            running = self.app.file_job.state == 'running'
            title = 'Still working on another file' if running else 'Save these subtitles first, then open the next'
        else:
            self.start(files[0])
            title = 'One file at a time: only the first was opened' if len(files) > 1 else ''
        if title:
            self.toasts.add_toast(Adw.Toast(title=title))

    def start(self, f: Gio.File) -> None:
        """Make subtitles from this file, if it is on this computer: NowCaption never fetches one."""
        path = f.get_path()
        if path is None:
            self.toasts.add_toast(Adw.Toast(title='Copy the file to this computer first'))
            return
        self.app.start_file(path, self.chosen_language(), self.turbo.get_active())

    def on_save(self, button):
        """Save as SRT… or Save as WebVTT…."""
        self.app.save_file_subtitles(button.get_name())

    def on_again(self, button):
        """Cancel, or on to another file; asks first if the subtitles are not saved."""
        job = self.app.file_job
        if job and job.state == 'done' and self.unfinished():
            self.ask(self.app.cancel_file)
        else:
            self.app.cancel_file()

    def unfinished(self) -> bool:
        """Whether a file is being worked on, or its subtitles are not saved yet."""
        job = self.app.file_job
        return bool(job) and (job.state == 'running' or (job.state == 'done' and bool(job.lines) and not job.saved))

    def keep_open(self) -> bool:
        """Whether the window, asked to close, should stay: it asks first if a file is unfinished."""
        if self.sure or not self.unfinished():
            return False

        def close():
            self.sure = True
            self.close()
        self.ask(close)
        return True

    def ask(self, then) -> None:
        """Ask before letting the file go; then() if the user agrees."""
        if self.asking:
            return
        running = self.app.file_job.state == 'running'
        dialog = self.asking = Adw.AlertDialog(
            heading='Stop making the subtitles?' if running else 'Discard the subtitles?',
            body='What is done so far is lost.' if running else 'They are not saved yet.')
        dialog.add_response('keep', 'Continue' if running else 'Keep')
        dialog.add_response('go', 'Stop' if running else 'Discard')
        dialog.set_response_appearance('go', Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response('keep')
        dialog.set_close_response('keep')

        def answered(d, response):
            if self.asking is not d:
                return
            self.asking = None
            if response == 'go':
                then()
        dialog.connect('response', answered)
        dialog.present(self)
