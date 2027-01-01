"""An input method that notes what crashes IBus's, for the tests that close windows with text in them.

GTK tells a text widget's input method where the caret is. IBus's (libim-ibus.so of IBus 1.5.35, in the GNOME 51
Flatpak runtime) then asks for the surface of the widget's window, and ends the program if the window has closed and
has none. This one notes those moments instead. Where IBus itself runs, the tests go on with that: it is the real
thing, and changing the input method under it damages its memory (1.5.35). Import support.windows first: GTK must
have started.
"""
import contextlib
import os
from unittest.mock import patch

from gi.repository import Gio, GLib, Gtk

NAME = 'nowcaption-test'


class WatchingInput(Gtk.IMContext):
    __gtype_name__ = 'NowCaptionTestInput'

    client, focused = None, False
    told = 0  # how often one was told where a caret is
    without_surface = []  # the widgets looked for after their window had closed

    def do_set_client_widget(self, widget):
        self.client = widget
        if widget is not None:
            GLib.idle_add(self.answer)

    def do_focus_in(self):
        self.focused = True

    def do_focus_out(self):
        self.focused = False

    def answer(self):
        """IBus's hears from its daemon a moment after it is made, and if the widget has the keyboard, it looks where
        that is."""
        if self.focused:
            self.look()
        return False

    def do_set_cursor_location(self, area):
        WatchingInput.told += 1
        self.look()

    def look(self):
        if self.client is None or self.client.get_root() is None:
            return  # IBus's stops here too
        if self.client.get_native().get_surface() is None:
            WatchingInput.without_surface.append(type(self.client).__name__)


def ibus_runs():
    """Whether IBus is the input method of this process's text widgets."""
    context = Gtk.IMMulticontext()
    context.get_preedit_string()  # it looks for one at the first use
    return context.get_context_id() == 'ibus'


@contextlib.contextmanager
def watching_input():
    """The text widgets there are use WatchingInput while this lasts, as they use IBus's where IBus runs, except
    those given an input method by name. Where IBus does run, nothing changes and nothing is noted: a mistake ends
    the process, as it ended NowCaption. Make the windows first: PyGObject mixes up a widget being made in Python
    with an input method in Python that GTK makes for it at once (GTK 4.24)."""
    if not any(extension.get_name() == NAME for extension in
               Gio.io_extension_point_lookup('gtk-im-module').get_extensions()):
        Gio.io_extension_point_implement('gtk-im-module', WatchingInput, NAME, 0)
        os.environ.setdefault('GTK_IM_MODULE', 'gtk-im-context-simple')  # or GTK may choose it for later widgets too
    settings = Gtk.Settings.get_default()
    if ibus_runs():
        WatchingInput.told, WatchingInput.without_surface = 1, []  # IBus is told, though it does not say so
        yield WatchingInput
        return
    try:
        with patch.dict(os.environ, {'GTK_IM_MODULE': NAME}):  # what GTK goes by
            settings.set_property('gtk-im-module', NAME)  # each widget takes its input method afresh when this changes
            WatchingInput.told, WatchingInput.without_surface = 0, []
            yield WatchingInput
    finally:
        settings.reset_property('gtk-im-module')
