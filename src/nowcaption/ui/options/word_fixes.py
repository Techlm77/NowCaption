"""More options' Word fixes page: what NowCaption should write for a word it gets wrong, and the
fixes so far, each with Remove; then the profanity filter. Fixes are not choices to compare: they
apply at once, to everything heard from then on (the app's set_words). The profanity filter is a
choice, which waits for Apply like the other pages' choices; it filters after the word fixes."""
from __future__ import annotations

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, GLib, Gtk

from ... import engine
from ..weak import weakly
from .page import OptionsPage
from .rows import ChoiceRow

EXPLANATION = ('For names and words NowCaption gets wrong, such as Nvidia written as “in video”. '
               'Leave the first box empty to only fix how a word is spelled, such as NVIDIA. '
               'Fixes apply at once, to everything heard from then on.')
PROFANITY = (('off', 'Off', 'Every word as it is heard'),
             ('mask', 'Mask', 'The first letter kept: f***'),
             ('hide', 'Hide', 'Every letter hidden: ****'),
             ('remove', 'Remove', 'The word left out'))
PROFANITY_HELP = ('Filters words from a list for the language spoken, wherever the captions go: the caption box, '
                  'the transcript and its history, and subtitle files.')
NO_LIST = 'There is no list of words for {}, so nothing is filtered.'


class WordFixesPage(OptionsPage):
    """Word fixes: two boxes and Add for a new fix, then the fixes so far; then Profanity, the
    profanity filter, with a note when the language chosen has no list."""

    NAME, TITLE = 'word-fixes', 'Word fixes'
    SETTINGS = {'profanity': 'profanity'}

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
        self.add(self.profanity_group())
        self.no_list = Adw.PreferencesGroup()  # the note: no list for the language chosen
        self.add(self.no_list)
        language = chosen.lookup_action('language')  # the Captions page's choice
        if language is not None:
            language.connect('notify::state', weakly(self.on_language))
        self.show_choices()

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

    # --- the profanity filter -----------------------------------------------------------------

    def profanity_group(self) -> Adw.PreferencesGroup:
        """Profanity: the filter's four ways (off, mask, hide, remove), each described."""
        group = Adw.PreferencesGroup(title='Profanity', description=PROFANITY_HELP)
        self.profanity_row = ChoiceRow('Profanity filter', self.chosen.lookup_action('profanity'), PROFANITY,
                                       describe=True)
        group.add(self.profanity_row)
        return group

    def language_chosen(self) -> str:
        """The language spoken as chosen on the Captions page (Apply may not have used it yet)."""
        action = self.chosen.lookup_action('language')
        return action.get_state().get_string() if action is not None else str(self.app.settings.get('language'))

    def show_choices(self) -> None:
        """The note under the filter, while it is on and the language chosen has no list."""
        code = self.language_chosen()
        name = next((title for c, title, _ in self.app.languages_spoken() if c == code), 'this language')
        self.no_list.set_description(GLib.markup_escape_text(NO_LIST.format(name)))
        self.no_list.set_visible(self.choice('profanity') != 'off' and not engine.has_profanity_list(code))

    def on_language(self, action, pspec):
        """Another language chosen on the Captions page: the note follows it."""
        self.show_choices()
