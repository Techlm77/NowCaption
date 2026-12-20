"""More options' Languages page: the languages on this computer, each downloaded one with Remove;
every language that can be downloaded, with Download or Update, a download's progress and Cancel;
Check for updates; and where to ask for a language that is not listed. These act at once, one
download at a time, and are the only times NowCaption goes online."""
from __future__ import annotations

from dataclasses import dataclass

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, GLib, Gtk

from ... import engine
from ..weak import weakly
from .page import OptionsPage

LANGUAGES_LINK = 'https://nowcaption.co.uk/#languages'
LANGUAGES_NOTE = 'NowCaption goes online only when you press Download, Update or Check for updates.'
SWITCH_NOTE = 'To switch between them, right-click the captions and choose Language.'


@dataclass
class LanguageButtons:
    """A language's row under Download a language, and what it holds: Download or Update, a
    download's progress and Cancel."""
    row: Adw.ActionRow
    progress: Gtk.ProgressBar
    get: Gtk.Button
    cancel: Gtk.Button


@dataclass
class InstalledLanguage:
    """A downloaded language's row under On this computer, with its Remove button."""
    row: Adw.ActionRow
    remove: Gtk.Button


def name_of(row) -> str:
    """A language's English name: 'French' for 'French (Français)'."""
    return row.title.split(' (')[0]


class LanguagesPage(OptionsPage):
    """Languages: what is on this computer and what can be downloaded, each language's state
    (control.languages.LanguageRow) shown in its rows, and what the last download, removal or
    check did."""

    NAME, TITLE = 'languages', 'Languages'

    def __init__(self, app, chosen, on_change) -> None:
        """See OptionsPage."""
        super().__init__(app, chosen, on_change)
        self.installed = Adw.PreferencesGroup(title='On this computer')
        self.check_button = Gtk.Button(label='Check for updates', valign=Gtk.Align.CENTER, css_classes=['flat'])
        self.check_button.connect('clicked', weakly(self.on_check_languages))
        self.installed.set_header_suffix(self.check_button)
        self.english = Adw.ActionRow(title='English')
        self.installed.add(self.english)
        self.add(self.installed)
        self.downloads = Adw.PreferencesGroup(title='Download a language')
        self.add(self.downloads)
        self.add(self.ask_group())
        self.installed_rows: dict[str, InstalledLanguage] = {}
        self.language_buttons: dict[str, LanguageButtons] = {}
        self.show_languages()

    def ask_group(self) -> Adw.PreferencesGroup:
        """When NowCaption goes online, and where to ask for a language that is not listed yet."""
        group = Adw.PreferencesGroup(description=LANGUAGES_NOTE)
        ask = Gtk.LinkButton(label='Ask for it', uri=LANGUAGES_LINK, valign=Gtk.Align.CENTER)
        self.ask_row = Adw.ActionRow(title='Your language is not listed?', subtitle='Ask for it on nowcaption.co.uk',
                                     activatable_widget=ask)
        self.ask_row.add_suffix(ask)
        group.add(self.ask_row)
        return group

    # --- showing them -------------------------------------------------------------------------

    def show_languages(self) -> None:
        """Show every language's state, and what the last download, removal or check did."""
        rows = self.app.language_rows()  # by English name
        installed = [row for row in rows if row.installed is not None]
        if [row.language for row in installed] != list(self.installed_rows):  # in order, whatever came or went
            for entry in self.installed_rows.values():
                self.installed.remove(entry.row)
            self.installed_rows = {row.language: self.installed_row(row.language) for row in installed}
        for row in installed:
            self.show_installed(self.installed_rows[row.language], row)
        self.installed.set_description(SWITCH_NOTE if installed else None)
        english = installed and not any(row.in_use for row in installed)
        self.english.set_subtitle('Comes with NowCaption' + (' · in use' if english else ''))
        offered = [row for row in rows if row.offered is not None]
        if [row.language for row in offered] != list(self.language_buttons):
            for buttons in self.language_buttons.values():
                self.downloads.remove(buttons.row)
            self.language_buttons = {row.language: self.download_row(row.language) for row in offered}
        for row in offered:
            self.show_download(self.language_buttons[row.language], row)
        message = self.app.languages_message()
        self.downloads.set_description(GLib.markup_escape_text(message) if message else None)
        self.check_button.set_sensitive(not any(row.busy for row in rows))

    def installed_row(self, code: str) -> InstalledLanguage:
        """A new row under On this computer for a downloaded language, with Remove."""
        remove = Gtk.Button(icon_name='user-trash-symbolic', valign=Gtk.Align.CENTER, css_classes=['flat'])
        remove.connect('clicked', weakly(self.on_remove_language), code)
        row = Adw.ActionRow()
        row.add_suffix(remove)
        self.installed.add(row)
        return InstalledLanguage(row, remove)

    @staticmethod
    def show_installed(entry: InstalledLanguage, row) -> None:
        """A downloaded language (a LanguageRow) on this computer: its version and size, whether the
        captions use it, and Remove, unless it came with NowCaption or is being downloaded again."""
        entry.row.set_title(GLib.markup_escape_text(row.title))
        parts = [f'Version {row.installed}', engine.megabytes(row.pack_bytes)]
        if row.in_use:
            parts.append('in use')
        entry.row.set_subtitle(GLib.markup_escape_text(' · '.join(parts)))
        entry.remove.set_visible(row.job is None and row.removable)
        entry.remove.set_sensitive(not row.busy)
        label = f'Remove {name_of(row)}'
        entry.remove.set_tooltip_text(label)
        entry.remove.update_property([Gtk.AccessibleProperty.LABEL], [label])

    def download_row(self, code: str) -> LanguageButtons:
        """A new row under Download a language, with its buttons."""
        progress = Gtk.ProgressBar(valign=Gtk.Align.CENTER, width_request=80, visible=False)
        get = Gtk.Button(valign=Gtk.Align.CENTER)
        get.connect('clicked', weakly(self.on_get_language), code)
        cancel = Gtk.Button(label='Cancel', valign=Gtk.Align.CENTER, visible=False)
        cancel.connect('clicked', weakly(self.on_cancel_language))
        row = Adw.ActionRow()
        for widget in (progress, get, cancel):
            row.add_suffix(widget)
        self.downloads.add(row)
        return LanguageButtons(row, progress, get, cancel)

    @staticmethod
    def show_download(buttons: LanguageButtons, row) -> None:
        """A language that can be downloaded (a LanguageRow): its size and Download, Installed v4,
        Update to v5, or a download's progress with Cancel."""
        job = row.job
        buttons.row.set_title(GLib.markup_escape_text(row.title))
        buttons.progress.set_visible(job is not None)
        buttons.cancel.set_visible(job is not None)
        if job:
            percent = f'{int(job.fraction * 100)}%'
            subtitle = f'Downloading {percent}' if job.stage == 'download' else f'Checking and installing {percent}'
            buttons.progress.set_fraction(job.fraction)
        elif row.installed is None:
            subtitle = f'{engine.megabytes(row.download_bytes)} download'
        elif row.update:
            subtitle = f'Installed v{row.installed} · update to v{row.offered} ({engine.megabytes(row.download_bytes)})'
        else:
            subtitle = f'Installed v{row.installed}'
        buttons.row.set_subtitle(GLib.markup_escape_text(subtitle))
        buttons.get.set_visible(job is None and (row.installed is None or row.update))
        buttons.get.set_label('Update' if row.installed is not None else 'Download')
        buttons.get.set_sensitive(not row.busy)
        buttons.get.set_tooltip_text('One download at a time' if row.busy else None)

    # --- the buttons --------------------------------------------------------------------------

    def on_get_language(self, button, code):
        """Download or Update: get the language's newest pack."""
        self.app.lookup_action('download-language').activate(GLib.Variant('s', code))

    def on_cancel_language(self, button):
        """Cancel: stop the download; nothing it did stays."""
        self.app.lookup_action('cancel-download').activate(None)

    def on_check_languages(self, button):
        """Check for updates: fetch the list of languages and say which have a newer version."""
        self.app.lookup_action('check-languages').activate(None)

    def on_remove_language(self, button, code):
        """Remove: ask first, then free the language's space."""
        row = next((r for r in self.app.language_rows() if r.language == code), None)
        if row is None:
            return
        body = f'This frees {engine.megabytes(row.pack_bytes)}. You can download it again at any time.'
        if row.in_use:
            body += ' Captions switch to English first.'
        dialog = Adw.AlertDialog(heading=f'Remove {name_of(row)}?', body=body)
        dialog.add_response('cancel', 'Cancel')
        dialog.add_response('remove', 'Remove')
        dialog.set_response_appearance('remove', Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response('cancel')
        dialog.set_close_response('cancel')
        dialog.connect('response', weakly(self.on_remove_answer), code)
        dialog.present(self)

    def on_remove_answer(self, dialog, response, code):
        """The Remove dialog's answer."""
        if response == 'remove':
            self.app.lookup_action('remove-language').activate(GLib.Variant('s', code))
