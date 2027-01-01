"""Desktop integration: the XDG desktop portals (keys that work in any app, starting at login) and
KDE Plasma (fullscreen apps, floating panels), all over D-Bus, and NowCaption's own Chinese
(Simplified and Traditional), Japanese and Devanagari fonts.
Uses nothing else in NowCaption, but names Settings in annotations (CONTRIBUTING.md)."""
from .autostart import Autostart, desktop_exec, launch_command
from .fonts import CHINESE_FAMILY, DEVANAGARI_FAMILY, JAPANESE_FAMILY, TRADITIONAL_FAMILY, add_own_fonts
from .plasma import FULLSCREEN_IFACE, FULLSCREEN_PATH, FULLSCREEN_XML, FullscreenWatch, KeyboardReturn, PanelFloat
from .portal import Portal, in_flatpak, portal_for
from .shortcuts import GlobalShortcuts

__all__ = ['Autostart', 'desktop_exec', 'launch_command', 'CHINESE_FAMILY', 'JAPANESE_FAMILY',
           'DEVANAGARI_FAMILY', 'TRADITIONAL_FAMILY', 'add_own_fonts',
           'FULLSCREEN_IFACE', 'FULLSCREEN_PATH', 'FULLSCREEN_XML', 'FullscreenWatch', 'KeyboardReturn', 'PanelFloat',
           'Portal', 'in_flatpak', 'portal_for', 'GlobalShortcuts']
