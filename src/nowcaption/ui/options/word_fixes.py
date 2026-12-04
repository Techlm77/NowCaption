"""More options' Word fixes page: what NowCaption should write for a word it gets wrong, and the
fixes so far, each with Remove. Fixes are not choices to compare: they apply at once, to
everything heard from then on (the app's set_words)."""
from __future__ import annotations

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, GLib, Gtk

from ..weak import weakly
from .page import OptionsPage

EXPLANATION = ('For names and words NowCaption gets wrong, such as Nvidia written as “in video”. '
               'Leave the first box empty to only fix how a word is spelled, such as NVIDIA. '
               'Fixes apply at once, to everything heard from then on.')


class WordFixesPage(OptionsPage):
    """Word fixes: two boxes and Add for a new fix, then the word list's fixes."""

    NAME, TITLE = 'word-fixes', 'Word fixes'

    def __init__(self, app, chosen, on_change) -> None:
        """See OptionsPage."""
        super().__init__(app, chosen, on_change)
        group = Adw.PreferencesGroup(description=EXPLANATION)
        self.heard_entry = Adw.EntryRow(title='When NowCaption writes')
        self.write_entry = Adw.EntryRow(title='Show instead')
        add = Gtk.Button(label='Add', valign=Gtk.Align.CENTER, css_classes=['suggested-action'])
        add.connect('clicked', weakly(self.add_fix))
        self.write_entry.add_suffix(add)
        for entry in (self.heard_entry, self.write_entry):
            entry.connect('entry-activated', weakly(self.add_fix))
        group.add(self.heard_entry)
        group.add(self.write_entry)
        self.add(group)
        self.fixes = Adw.PreferencesGroup(title='Your fixes')  # one row each
        self.fix_rows = []
        self.add(self.fixes)
        self.show_fixes()

    def add_fix(self, *args):
        """Add the fix typed in the two boxes (Add, or Enter in either), in place of any fix for
        the same words."""
        write = ' '.join(self.write_entry.get_text().split())
        heard = ' '.join(self.heard_entry.get_text().split())
        if not write:
            self.write_entry.grab_focus()
            return
        fixes = [f for f in self.app.word_list if f[0].lower() != heard.lower() or (not heard and f[1] != write)]
        self.save_fixes(fixes + [(heard, write)])
        self.heard_entry.set_text('')
        self.write_entry.set_text('')
        self.heard_entry.grab_focus()

    def remove_fix(self, fix: tuple[str, str]) -> None:
        """Remove this (heard, write) fix from the word list."""
        self.save_fixes([f for f in self.app.word_list if f != fix])

    def save_fixes(self, fixes: list[tuple[str, str]]) -> None:
        """Use these (heard, write) fixes from now on, and show them, or why they were not saved."""
        error = self.app.set_words(fixes)
        self.show_fixes()
        if error:
            self.fixes.set_description(GLib.markup_escape_text(error))

    def show_fixes(self) -> None:
        """List the word list's fixes, each with a button that removes it."""
        for row in self.fix_rows:
            self.fixes.remove(row)
        self.fix_rows = []
        self.fixes.set_description(None if self.app.word_list else 'No fixes yet.')
        for heard, write in self.app.word_list:
            row = Adw.ActionRow(title=GLib.markup_escape_text(write),
                                subtitle=GLib.markup_escape_text(f'instead of “{heard}”' if heard else 'spelling only'))
            remove = Gtk.Button(icon_name='user-trash-symbolic', tooltip_text='Remove this fix',
                                valign=Gtk.Align.CENTER, css_classes=['flat'])
            remove.update_property([Gtk.AccessibleProperty.LABEL], [f'Remove the fix for {write}'])
            remove.connect('clicked', weakly(self.on_remove_fix), (heard, write))
            row.add_suffix(remove)
            self.fixes.add(row)
            self.fix_rows.append(row)

    def on_remove_fix(self, button, fix):
        """A fix's Remove button: remove that fix."""
        self.remove_fix(fix)
