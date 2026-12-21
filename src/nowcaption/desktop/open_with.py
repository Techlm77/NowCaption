"""Open with: NowCaption in the file manager's Open with list for the video, sound and text files it reads,
without becoming the app that opens them (issues #17 and #18).

NowCaption's desktop file lists no file types on purpose. Where no default app was chosen for a type, the
most preferred app that lists it opens it (the freedesktop.org MIME applications specification), and with
types in its desktop file NowCaption opened 13 of 20 kinds of file on a double click on Ubuntu 24.04, Debian
and Fedora. So only when the user turns this on does NowCaption add itself, after the apps already there, to
the user's own $XDG_CONFIG_HOME/mimeapps.list, which that specification calls the "recommended location for
user configuration GUIs". An app added there is as preferred as any, so where no mimeapps.list names the
default for a type, the app that opens it now is written down as the default first. Types no app opens yet
are left out. What was written is kept in a record, and turning it off takes away only that, where it is
still as it was written.

Not in the Flatpak, which sees neither the desktop's apps nor that file, and not on KDE Plasma, which ranks
the apps of a type by its own rules (Dolphin's entries in data/kio cover it for the packages). The AppImage
needs a desktop file of its own first, as Gear Lever or AppImageLauncher make.
"""
from __future__ import annotations

import json
import logging
import os
import shlex
from collections.abc import Iterator
from pathlib import Path

import gi
from gi.repository import Gio, GLib

from .portal import in_flatpak

LOG = logging.getLogger(__name__)

TEXT = ('text/plain', 'text/markdown')  # the teleprompter's files (app.open_files sends text there)

# The kinds of video and sound file, each with the ways GStreamer reads it: each way is the elements it
# needs, all of them. Only what reads the file itself is checked; when a container holds sound in a codec
# this computer lacks, NowCaption says so. Each was tried with a file ffmpeg made (2026-12-21). Old and new
# names of a type are both here: the computer's shared-mime-info says which one it uses.
AAC = (('avdec_aac',), ('faad',), ('fdkaacdec',))
MEDIA = {
    **dict.fromkeys(('video/mp4', 'video/quicktime', 'video/3gpp', 'video/3gpp2', 'audio/mp4', 'audio/x-m4a'),
                    (('qtdemux',),)),
    **dict.fromkeys(('video/matroska', 'video/x-matroska', 'audio/matroska', 'audio/x-matroska', 'video/webm',
                     'audio/webm'), (('matroskademux',),)),
    **dict.fromkeys(('video/vnd.avi', 'video/x-msvideo'), (('avidemux',),)),
    'video/x-flv': (('flvdemux',),),
    **dict.fromkeys(('video/ogg', 'audio/ogg'), (('oggdemux',),)),
    'audio/x-vorbis+ogg': (('oggdemux', 'vorbisdec'),),
    'audio/x-opus+ogg': (('oggdemux', 'opusdec'),),
    'audio/x-flac+ogg': (('oggdemux', 'flacdec'),),
    'audio/x-speex+ogg': (('oggdemux', 'speexdec'),),
    'video/mpeg': (('mpegpsdemux',),),
    'video/mp2t': (('tsdemux',),),
    **dict.fromkeys(('video/x-ms-wmv', 'video/x-ms-asf', 'audio/x-ms-wma'), (('asfdemux',),)),
    'audio/mpeg': (('mpegaudioparse', 'mpg123audiodec'), ('mpegaudioparse', 'avdec_mp3')),
    'audio/aac': tuple(('aacparse', *way) for way in AAC),
    'audio/ac3': (('ac3parse', 'avdec_ac3'), ('ac3parse', 'a52dec')),
    **dict.fromkeys(('audio/flac', 'audio/x-flac'), (('flacparse', 'flacdec'),)),
    **dict.fromkeys(('audio/vnd.wave', 'audio/wav', 'audio/x-wav'), (('wavparse',),)),
    'audio/x-aiff': (('aiffparse',), ('avdemux_aiff',)),
    'audio/basic': (('auparse',),),
    'audio/AMR': (('amrparse', 'amrnbdec'), ('amrparse', 'avdec_amrnb')),
    'audio/AMR-WB': (('amrparse', 'amrwbdec'), ('amrparse', 'avdec_amrwb')),
    'audio/x-tta': (('ttaparse', 'ttadec'), ('avdemux_tta', 'avdec_tta')),
    'audio/x-wavpack': (('wavpackparse', 'wavpackdec'),),
}

ADDED, DEFAULTS, REMOVED = 'Added Associations', 'Default Applications', 'Removed Associations'
FLAGS = GLib.KeyFileFlags.KEEP_COMMENTS | GLib.KeyFileFlags.KEEP_TRANSLATIONS  # as GLib itself edits it

IN_FLATPAK = 'Not in the Flatpak, which cannot reach these settings. Choose NowCaption once under Open with instead'
ON_PLASMA = 'Not on KDE Plasma, which ranks the apps in its own way. Dolphin can have entries of its own'
NO_APPIMAGE_ENTRY = 'First add the AppImage to your apps, for example with Gear Lever'
NOT_INSTALLED = 'NowCaption is not installed on this computer'


def user_list() -> Path:
    """The user's own mimeapps.list."""
    return Path(GLib.get_user_config_dir()) / 'mimeapps.list'


def record_path() -> Path:
    """Where NowCaption keeps what it wrote into the user's mimeapps.list."""
    return Path(GLib.get_user_config_dir()) / 'nowcaption' / 'open-with.json'


def desktops() -> list[str]:
    """The current desktop's names, lowercase, as mimeapps.list's desktop-specific files take them."""
    return [name.lower() for name in os.environ.get('XDG_CURRENT_DESKTOP', '').split(':') if name]


def installed() -> set[str]:
    """The desktop file ids of every app here, hidden ones too."""
    return {info.get_id() for info in Gio.AppInfo.get_all()}


def desktop_id(app_id: str) -> tuple[str | None, str]:
    """The desktop file that starts this NowCaption, or None and why there is none here."""
    if in_flatpak():
        return None, IN_FLATPAK
    if 'kde' in desktops():
        return None, ON_PLASMA
    appimage = os.environ.get('APPIMAGE')
    if appimage:
        for info in Gio.AppInfo.get_all():
            try:
                first = shlex.split(info.get_commandline() or '')[0]
            except (ValueError, IndexError):
                continue
            if os.path.realpath(first) == os.path.realpath(appimage):
                return info.get_id(), ''
        return None, NO_APPIMAGE_ENTRY
    own = f'{app_id}.desktop'
    return (own, '') if own in installed() else (None, NOT_INSTALLED)


def known_types() -> set[str]:
    """Every type the computer's shared-mime-info knows, by its own name (empty if none is found)."""
    known = set()
    for folder in (GLib.get_user_data_dir(), *GLib.get_system_data_dirs()):
        try:
            known.update(line.strip() for line in (Path(folder) / 'mime' / 'types').read_text().splitlines())
        except OSError:
            continue
    return known


def gstreamer_has():
    """GStreamer's answer to whether it has an element of this name."""
    gi.require_version('Gst', '1.0')
    from gi.repository import Gst
    Gst.init(None)
    return lambda name: Gst.ElementFactory.find(name) is not None


def readable(element_exists=None) -> list[str]:
    """The types NowCaption can open here, each by the name this computer uses for it: text, and the
    video and sound GStreamer can read. element_exists(name) is GStreamer's by default (tests pass one)."""
    exists = element_exists or gstreamer_has()
    known = known_types()
    types = []
    for kind, ways in (*((kind, ((),)) for kind in TEXT), *MEDIA.items()):
        name = Gio.content_type_from_mime_type(kind) or kind  # the alias resolved, where this computer has one
        if name in types or (known and name not in known):
            continue
        if any(all(exists(element) for element in way) for way in ways):
            types.append(name)
    return types


def mimeapps_lists() -> Iterator[Path]:
    """Every mimeapps.list, in the order the specification looks up a default in them."""
    folders = [GLib.get_user_config_dir(), *GLib.get_system_config_dirs()]
    data = (GLib.get_user_data_dir(), *GLib.get_system_data_dirs())
    folders += [os.path.join(folder, 'applications') for folder in data]
    for folder in folders:
        for name in desktops():
            yield Path(folder) / f'{name}-mimeapps.list'
        yield Path(folder) / 'mimeapps.list'


def named_defaults() -> dict[str, list[str]]:
    """For each type, the installed apps mimeapps.list files name as its default, first one first."""
    named: dict[str, list[str]] = {}
    apps_here = installed()
    for path in mimeapps_lists():
        keys = GLib.KeyFile()
        try:
            keys.load_from_file(str(path), GLib.KeyFileFlags.NONE)
            kinds = keys.get_keys(DEFAULTS)[0]
        except GLib.Error:
            continue
        for kind in kinds:
            apps = [app for app in keys.get_string_list(DEFAULTS, kind) if app in apps_here]
            name = Gio.content_type_from_mime_type(kind) or kind
            if apps and name not in named:
                named[name] = apps
    return named


def strings(keys: GLib.KeyFile, group: str, kind: str) -> list[str]:
    """A list in the key file, or [] where there is none."""
    try:
        return [item for item in keys.get_string_list(group, kind) if item]
    except GLib.Error:
        return []


def load(path: Path) -> GLib.KeyFile:
    """A key file as GLib edits mimeapps.list, comments kept; empty if there is none."""
    keys = GLib.KeyFile()
    try:
        keys.load_from_file(str(path), FLAGS)
    except GLib.Error as e:
        if not e.matches(GLib.file_error_quark(), GLib.FileError.NOENT):
            raise
    return keys


def is_on() -> bool:
    """Whether NowCaption put itself in Open with (its record is there)."""
    return record_path().is_file()


def turn_on(app_id: str, element_exists=None) -> tuple[bool, str]:
    """Add NowCaption to Open with for every type it reads here that some app already opens. Returns
    whether it is on, and the reason when it is not."""
    if is_on():
        return True, ''
    own, why = desktop_id(app_id)
    if not own:
        return False, why
    path = user_list()
    keys, created = load(path), not path.exists()
    named = named_defaults()
    record = {'app': own, 'added': [], 'defaults': {}, 'associated': {}, 'created_list': created}
    for kind in readable(element_exists):
        current = Gio.AppInfo.get_default_for_type(kind, False)
        if current is None or current.get_id() == own:
            continue  # nothing opens it now (NowCaption would), or NowCaption already does
        opener = current.get_id()
        added = strings(keys, ADDED, kind)
        if own in added or own in strings(keys, REMOVED, kind):
            continue  # already there, or taken away by the user
        if named.get(kind, [None])[0] != opener:
            # Nothing names what opens it now: the most preferred app does, and an added app is as preferred.
            if keys.has_group(DEFAULTS) and kind in keys.get_keys(DEFAULTS)[0]:
                continue  # the user's own list names an app that is gone: NowCaption could not keep it so
            keys.set_string_list(DEFAULTS, kind, [opener])
            record['defaults'][kind] = opener
            if opener not in added:  # a default must be associated with its type, and may be so only by a parent
                added.append(opener)
                record['associated'][kind] = opener
        keys.set_string_list(ADDED, kind, [*added, own])
        record['added'].append(kind)
    path.parent.mkdir(parents=True, exist_ok=True)
    GLib.file_set_contents(str(path), keys.to_data()[0].encode())
    record_path().parent.mkdir(parents=True, exist_ok=True)
    record_path().write_text(json.dumps(record, indent=1) + '\n')
    LOG.info('Open with: added to %d types, %d defaults written down', len(record['added']), len(record['defaults']))
    return True, ''


def turn_off() -> None:
    """Take away what turn_on wrote, where it is still as written, and forget it."""
    try:
        record = json.loads(record_path().read_text())
    except (OSError, ValueError):
        return
    path = user_list()
    keys = load(path)
    own = record.get('app', '')
    associated = record.get('associated', {})
    for kind in record.get('added', []):
        added = strings(keys, ADDED, kind)
        if own in added:
            ours = {own, associated[kind]} if strings(keys, DEFAULTS, kind) == [associated.get(kind)] else {own}
            rest = [app for app in added if app not in ours]
            if rest:
                keys.set_string_list(ADDED, kind, rest)
            else:
                keys.remove_key(ADDED, kind)
    for kind, opener in record.get('defaults', {}).items():
        if strings(keys, DEFAULTS, kind) == [opener]:  # not changed since: the user's own choice stays
            keys.remove_key(DEFAULTS, kind)
    for group in (ADDED, DEFAULTS):
        if keys.has_group(group) and not keys.get_keys(group)[0]:
            keys.remove_group(group)
    if record.get('created_list') and not keys.get_groups()[0]:
        path.unlink(missing_ok=True)
    elif path.exists():
        GLib.file_set_contents(str(path), keys.to_data()[0].encode())
    record_path().unlink(missing_ok=True)
    LOG.info('Open with: taken away again')
