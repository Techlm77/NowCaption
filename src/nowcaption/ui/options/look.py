"""More options' Look page: a sample caption that keeps adding words (preview.py), the captions'
font, and how new words arrive, an effect and its speed. Each is a choice that shows in the sample
first and reaches the captions with Apply."""
from __future__ import annotations

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Pango', '1.0')
from gi.repository import Adw, Gdk, GLib, Gtk, Pango

from ...style import WORD_EFFECTS, WORD_SPEEDS, css_font
from ..preview import Preview
from ..weak import weakly
from .page import OptionsPage
from .rows import ChoiceRow

MOTION_NOTE = 'With animations turned off for your desktop, new words appear at once, whichever way is chosen.'


class LookPage(OptionsPage):
    """Look: the sample caption at the top, then the font (Text) and how new words arrive (New
    words: the effect, each described, and its speed)."""

    NAME, TITLE = 'look', 'Look'
    SETTINGS = {'font': 'font', 'word-effect': 'word_effect', 'word-speed': 'word_speed'}

    def __init__(self, app, chosen, on_change) -> None:
        """See OptionsPage."""
        super().__init__(app, chosen, on_change)
        self.quiet = False  # set while the font button is set from here, not by the user
        self.sample_css = Gtk.CssProvider()  # the sample's font, chosen here but not applied yet
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self.sample_css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.preview = Preview(app)
        self.preview.add_css_class('options-sample')
        sample = Adw.PreferencesGroup()
        sample.add(self.preview)
        self.add(sample)
        self.add(self.font_group())
        self.add(self.words_group())
        self.add(Adw.PreferencesGroup(description=MOTION_NOTE))
        self.show_choices()

    def close(self) -> None:
        """Take the sample's font off the display."""
        Gtk.StyleContext.remove_provider_for_display(Gdk.Display.get_default(), self.sample_css)

    def words_group(self) -> Adw.PreferencesGroup:
        """New words: how each arrives (every effect, described), and how fast."""
        group = Adw.PreferencesGroup(title='New words', description='How each new word appears in the captions')
        self.effect = ChoiceRow('Effect', self.chosen.lookup_action('word-effect'),
                                ((name, title, subtitle) for name, (title, subtitle) in WORD_EFFECTS.items()),
                                describe=True)
        group.add(self.effect)
        speeds = Gtk.Box(css_classes=['linked'], valign=Gtk.Align.CENTER)
        for name, (label, _) in WORD_SPEEDS.items():
            speeds.append(Gtk.ToggleButton(label=label, action_name='options.word-speed',
                                           action_target=GLib.Variant('s', name)))
        self.speed = Adw.ActionRow(title='Speed')
        self.speed.add_suffix(speeds)
        group.add(self.speed)
        return group

    def show_choices(self) -> None:
        """Show the font and the way new words arrive in the sample; no speed for words that
        appear at once."""
        self.show_font()
        effect = self.choice('word-effect')
        self.preview.caption.set_effect(effect, WORD_SPEEDS[self.choice('word-speed')][1])
        self.speed.set_sensitive(effect != 'none')

    # --- the font -----------------------------------------------------------------------------

    @staticmethod
    def desktop_font() -> Pango.FontDescription:
        """The desktop's own font, which the captions use unless another is chosen."""
        return Pango.FontDescription.from_string(Gtk.Settings.get_default().get_property('gtk-font-name') or 'Sans')

    def font_group(self) -> Adw.PreferencesGroup:
        """Text: the caption font, any installed family or the desktop's own (the default)."""
        group = Adw.PreferencesGroup(title='Text')
        self.font_button = Gtk.FontDialogButton(dialog=Gtk.FontDialog(title='Caption font'), level=Gtk.FontLevel.FAMILY,
                                                use_font=True, valign=Gtk.Align.CENTER)
        family = self.choice('font')
        self.font_button.set_font_desc(Pango.FontDescription.from_string(family) if family else self.desktop_font())
        self.font_button.connect('notify::font-desc', weakly(self.on_font_picked))
        self.font_reset = Gtk.Button(icon_name='edit-undo-symbolic', tooltip_text='Use the desktop\'s font',
                                     valign=Gtk.Align.CENTER, css_classes=['flat'])
        self.font_reset.update_property([Gtk.AccessibleProperty.LABEL], ['Use the desktop\'s font'])
        self.font_reset.connect('clicked', weakly(self.on_font_reset))
        self.font_row = Adw.ActionRow(title='Caption font', activatable_widget=self.font_button)
        self.font_row.add_suffix(self.font_reset)
        self.font_row.add_suffix(self.font_button)
        group.add(self.font_row)
        return group

    def on_font_picked(self, button, pspec):
        """A family picked in the font button is chosen, unless it was set from here."""
        desc = button.get_font_desc()
        if not self.quiet and desc and desc.get_family():
            self.chosen.lookup_action('font').activate(GLib.Variant('s', desc.get_family()))

    def on_font_reset(self, button):
        """Show the desktop's font in the button, and choose it (no family)."""
        self.quiet = True
        self.font_button.set_font_desc(self.desktop_font())
        self.quiet = False
        self.chosen.lookup_action('font').activate(GLib.Variant('s', ''))

    def show_font(self) -> None:
        """Show the chosen font in its row and in the sample."""
        family = self.choice('font')
        self.font_row.set_subtitle(GLib.markup_escape_text(family) if family else 'Your desktop\'s font')
        self.font_reset.set_visible(bool(family))
        self.sample_css.load_from_string(f'.caption-preview.options-sample .caption-text {{ font-family: '
                                         f'{css_font(family) if family else "inherit"}; }}')
