"""The app's ID and its settings: what each one may be, its default, and the key file that keeps them.
Imports GLib, whose key file is the settings file's format and whose config folder is the
Flatpak's own, but never GTK, the windows or app.py."""
from __future__ import annotations

import logging
import re
from pathlib import Path

from gi.repository import GLib

from . import engine
from .style import (
    COLOURS,
    MIN_WIDTH,
    POSITIONS,
    PROMPTER_SIZES,
    PROMPTER_SPEED,
    PROMPTER_SPEEDS,
    ROWS,
    SIZES,
    WORD_EFFECTS,
    WORD_SPEEDS,
)

APP_ID = 'io.github.Techlm77.NowCaption'
LOG = logging.getLogger(__name__)
DEFAULTS = {'source': 'desktop', 'size': 30, 'opacity': 0.78, 'x': -1, 'y': -1, 'monitor': '',
            'width': -1, 'rows': ROWS, 'colour': 'white', 'history': True,
            'position': 'floating', 'dock_rows': ROWS, 'dock_width': -1,
            'word_effect': 'fade', 'word_speed': 'normal', 'unfloated': '',
            'history_days': engine.HISTORY_DAYS, 'font': '', 'shortcuts': False, 'autostart': False,
            'language': engine.ENGLISH, 'source_app': '', 'sound_labels': True, 'profanity': 'off',
            'two_apps': False, 'second_app': '',
            'file_turbo': False, 'prompter_size': 48, 'prompter_colour': 'white', 'prompter_mirror': False,
            'prompter_hide': True, 'prompter_steady': False, 'prompter_speed': PROMPTER_SPEED,
            'chinese_script': engine.CHINESE_SCRIPTS[0]}
LIMITS = {'size': (SIZES[0], SIZES[-1]), 'opacity': (0.2, 1.0), 'rows': (1, 100), 'dock_rows': (1, 100),
          'prompter_size': (PROMPTER_SIZES[0], PROMPTER_SIZES[-1]),
          'prompter_speed': (PROMPTER_SPEEDS[0], PROMPTER_SPEEDS[-1])}
CHOICES = {'source': ('desktop', 'mic', 'app'), 'colour': tuple(COLOURS),
           'prompter_colour': tuple(COLOURS), 'position': tuple(POSITIONS),
           'word_effect': tuple(WORD_EFFECTS), 'word_speed': tuple(WORD_SPEEDS),
           'history_days': engine.HISTORY_CHOICES, 'profanity': engine.PROFANITY_MODES,
           'chinese_script': engine.CHINESE_SCRIPTS}
# Settings whose values are not a fixed list: the language spoken is any language code, and its pack
# may or may not be installed (Languages.start_pack falls back to English when it is not); the app
# whose sound is captioned (source 'app') is a program's name (engine.app_audio.app_key), and so is the
# second one's (two_apps).
PROGRAM = re.compile(r'^[^\x00-\x1f\x7f]{0,200}\Z')
FORMS = {'language': re.compile(r'^[a-z]{2,3}$'), 'source_app': PROGRAM, 'second_app': PROGRAM}


class Settings:
    """Small key file in the user's config directory."""

    def __init__(self) -> None:
        self.path = Path(GLib.get_user_config_dir()) / 'nowcaption' / 'settings.ini'
        self.kf = GLib.KeyFile()
        try:
            self.kf.load_from_file(str(self.path), GLib.KeyFileFlags.NONE)
        except GLib.Error:
            pass

    def get(self, key: str) -> bool | int | float | str:
        """The stored value, brought back into range if the file was edited by hand."""
        default = DEFAULTS[key]
        try:
            if isinstance(default, bool):
                value = self.kf.get_boolean('main', key)
            elif isinstance(default, int):
                value = self.kf.get_integer('main', key)
            elif isinstance(default, float):
                value = self.kf.get_double('main', key)
            else:
                value = self.kf.get_string('main', key)
        except GLib.Error:
            return default
        if key in LIMITS:
            low, high = LIMITS[key]
            value = max(low, min(high, value))
        if key == 'width' and 0 < value < MIN_WIDTH:
            value = MIN_WIDTH
        if (key in CHOICES and value not in CHOICES[key]) or (key in FORMS and not FORMS[key].match(value)):
            value = default
        return value

    def set(self, key: str, value: bool | int | float | str) -> None:
        """Remember value; if the file cannot be written it still applies until the app quits."""
        {bool: self.kf.set_boolean, int: self.kf.set_integer,
         float: self.kf.set_double}.get(type(DEFAULTS[key]), self.kf.set_string)('main', key, value)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.kf.save_to_file(str(self.path))
        except (OSError, GLib.Error) as e:
            LOG.warning('Could not save settings to %s: %s', self.path, e)
