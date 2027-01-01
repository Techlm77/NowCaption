"""The app's actions (app.colour, app.pause, app.quit…), each handled by the collaborator whose job it
is, their keyboard shortcuts, and the caption box's menu that offers them. Never imports the
windows (ui); app.py only for annotations."""
from __future__ import annotations

from typing import TYPE_CHECKING

from gi.repository import Gio, GLib

from .. import engine
from ..style import STEPPERS

if TYPE_CHECKING:  # for annotations only
    from ..app import NowCaption


def add_actions(app: NowCaption) -> dict[str, list[str]]:
    """Add every action to app. Returns the keyboard accelerators (action -> keys), which are
    registered once we know the window can take keyboard focus."""
    accels = {}

    def act(name, fn, keys=()):
        a = Gio.SimpleAction.new(name, None)
        a.connect('activate', lambda *_: fn())
        app.add_action(a)
        if keys:
            accels['app.' + name] = list(keys)
    settings, appearance, history, listening = app.settings, app.appearance, app.history, app.listening
    languages = app.languages
    source = Gio.SimpleAction.new_stateful('source', GLib.VariantType.new('s'),
                                           GLib.Variant('s', settings.get('source')))
    source.connect('activate', listening.on_source)
    app.add_action(source)
    source_app = Gio.SimpleAction.new_stateful('source-app', GLib.VariantType.new('s'),
                                               GLib.Variant('s', settings.get('source_app')))
    source_app.connect('activate', listening.on_source_app)  # the app whose sound is captioned
    app.add_action(source_app)
    for name, key, handler in (('second-app', 'second_app', listening.on_second_app),
                               ('two-apps', 'two_apps', listening.on_two_apps)):  # 'True' or 'False'
        action = Gio.SimpleAction.new_stateful(name, GLib.VariantType.new('s'),
                                               GLib.Variant('s', str(settings.get(key))))
        action.connect('activate', handler)
        app.add_action(action)
    colour = Gio.SimpleAction.new_stateful('colour', GLib.VariantType.new('s'),
                                           GLib.Variant('s', settings.get('colour')))
    colour.connect('activate', appearance.on_colour)
    app.add_action(colour)
    act('larger', lambda: appearance.resize(+1), ['<Control>plus', '<Control>equal'])
    act('smaller', lambda: appearance.resize(-1), ['<Control>minus'])
    act('lighter', lambda: appearance.opacity(-0.15))
    act('darker', lambda: appearance.opacity(+0.15))
    position = Gio.SimpleAction.new_stateful('position', GLib.VariantType.new('s'),
                                             GLib.Variant('s', settings.get('position')))
    position.connect('activate', appearance.on_position)
    app.add_action(position)
    for name, key, handler in (('word-effect', 'word_effect', appearance.on_word_effect),
                               ('word-speed', 'word_speed', appearance.on_word_speed),
                               ('history-days', 'history_days', history.on_history_days),
                               ('font', 'font', appearance.on_font)):
        action = Gio.SimpleAction.new_stateful(name, GLib.VariantType.new('s'),
                                               GLib.Variant('s', str(settings.get(key))))
        action.connect('activate', handler)
        app.add_action(action)
    sounds = Gio.SimpleAction.new_stateful('sound-labels', GLib.VariantType.new('s'),  # 'True' or 'False'
                                           GLib.Variant('s', str(settings.get('sound_labels'))))
    sounds.connect('activate', listening.on_sound_labels)  # as More options applies it
    app.add_action(sounds)
    profanity = Gio.SimpleAction.new_stateful('profanity', GLib.VariantType.new('s'),  # 'off', 'mask'…
                                              GLib.Variant('s', settings.get('profanity')))
    profanity.connect('activate', listening.on_profanity)  # as More options applies it
    app.add_action(profanity)
    script = Gio.SimpleAction.new_stateful('chinese-script', GLib.VariantType.new('s'),  # 'simplified'…
                                           GLib.Variant('s', settings.get('chinese_script')))
    script.connect('activate', listening.on_chinese_script)  # as More options applies it
    app.add_action(script)
    language = Gio.SimpleAction.new_stateful('language', GLib.VariantType.new('s'),
                                             GLib.Variant('s', settings.get('language')))
    language.connect('activate', languages.on_language)
    app.add_action(language)
    for name, fn in (('download-language', languages.download), ('remove-language', languages.remove)):
        a = Gio.SimpleAction.new(name, GLib.VariantType.new('s'))
        a.connect('activate', lambda action, value, fn=fn: fn(value.get_string()))
        app.add_action(a)
    act('cancel-download', languages.cancel)
    act('check-languages', languages.check)
    history_on = Gio.SimpleAction.new_stateful('history', None, GLib.Variant('b', settings.get('history')))
    history_on.connect('activate', history.on_history)
    app.add_action(history_on)
    act('pause', lambda: listening.set_paused(not listening.paused))  # the menu says which it does
    act('toggle', app.toggle_captions)
    act('transcript', app.open_transcript, ['<Control>t'])
    act('file-subtitles', app.open_file_window)
    act('teleprompter', app.open_prompter)
    act('options', app.open_options, ['<Control>comma'])
    act('restart-listening', listening.restart_listening)
    act('reset', lambda: (app.window.reset_position(), app.window.reset_size()))
    act('reset-position', lambda: app.window.reset_position())
    act('reset-size', lambda: app.window.reset_size())
    act('next-screen', lambda: app.window.next_monitor())
    act('copy', app.saving.copy_transcript)
    act('save', app.saving.save_transcript, ['<Control>s'])
    act('clear', listening.clear_transcript)
    act('about', app.about)
    act('quit', app.quitting.ask_quit, ['<Control>q'])
    return accels


def build_menu(history_days: int, several_screens: bool = False, layer: bool = False,
               paused: bool = False, languages: list[tuple[str, str]] | None = None) -> Gio.Menu:
    """The caption box's menu: kept short, with what is used most (pausing, the transcript), then
    Language (with more than one to choose from: languages, as (code, title)), Appearance, Position
    and History, each a submenu that opens beside the menu, then More options (a window for the
    rest) and the app. CaptionMenu.update_menu
    (ui/caption_window/menu.py) fills the 'custom' items with rows of buttons that keep the menu
    open. history_days is how long sessions are kept.

    Pause captions says Resume captions while paused, rather than showing a tick: one tick-box
    made GTK keep room for a tick beside every item in the menu, a gap on their left."""
    menu = Gio.Menu()
    pause = item('Resume captions' if paused else 'Pause captions', 'app.pause')
    menu.append_item(section(pause, item('Open transcript', 'app.transcript')))
    language = [Gio.MenuItem.new_submenu('Language', language_menu(languages))] if len(languages or ()) > 1 else []
    menu.append_item(section(*language, Gio.MenuItem.new_submenu('Appearance', appearance_menu()),
                             Gio.MenuItem.new_submenu('Position', position_menu(several_screens, layer)),
                             Gio.MenuItem.new_submenu('History', history_menu(history_days))))
    menu.append_item(section(item('More options…', 'app.options'), item('About NowCaption', 'app.about'),
                             item('Quit', 'app.quit')))
    return menu


def language_menu(languages: list[tuple[str, str]]) -> Gio.Menu:
    """Language: those on this computer, with a tick at the one captioned; a click switches at once."""
    return section_menu(*(item(title, Gio.Action.print_detailed_name('app.language', GLib.Variant('s', code)))
                          for code, title in languages))


def appearance_menu() -> Gio.Menu:
    """Appearance: text size and background, each a − / + row, then the text colours."""
    menu = Gio.Menu()
    menu.append_item(section(*(custom(name) for name in STEPPERS)))
    menu.append_item(section(custom('text-colour')))
    return menu


def position_menu(several_screens: bool, layer: bool) -> Gio.Menu:
    """Position: where the box goes, where layer shell lets NowCaption place it (elsewhere the
    window manager does), then putting it back and, with several screens, moving it on."""
    place = [item('Reset position and size', 'app.reset')]
    if several_screens:
        place.append(item('Move to next screen', 'app.next-screen'))
    menu = Gio.Menu()
    if layer:
        menu.append_item(section(custom('position')))
    menu.append_item(section(*place))
    return menu


def history_menu(history_days: int) -> Gio.Menu:
    """History: whether sessions are kept (for history_days, as More options sets it), and
    clearing this one."""
    span = engine.history_span(history_days)
    return section_menu(item(f'Keep {span} of history' if span else 'Keep history', 'app.history'),
                        item('Clear this session', 'app.clear'))


def item(label: str, action: str) -> Gio.MenuItem:
    """A menu item that runs an app action."""
    return Gio.MenuItem.new(label, action)


def custom(name: str) -> Gio.MenuItem:
    """A place in the menu for a row of buttons (see CaptionMenu.update_menu)."""
    entry = Gio.MenuItem.new(None, None)
    entry.set_attribute_value('custom', GLib.Variant('s', name))
    return entry


def section_menu(*items: Gio.MenuItem) -> Gio.Menu:
    """A menu of these items."""
    menu = Gio.Menu()
    for entry in items:
        menu.append_item(entry)
    return menu


def section(*items: Gio.MenuItem) -> Gio.MenuItem:
    """These items as a section, set apart from the ones around it by a line."""
    return Gio.MenuItem.new_section(None, section_menu(*items))
