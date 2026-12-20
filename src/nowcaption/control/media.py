"""The sound of a video or sound file, decoded by GStreamer for its subtitles (engine.FileTranscriber).

Only files on this computer are read, and nothing in one can make NowCaption go online: a playlist or
stream description that names addresses (HLS, DASH, SDP) is refused. Any format GStreamer has a
decoder for works. Nothing is played."""
from __future__ import annotations

import logging
import os
import re
from collections.abc import Iterator
from pathlib import Path

from .. import engine

LOG = logging.getLogger(__name__)

# The video is never decoded (caps, expose-all-streams). audiorate keeps the sound in step with the
# picture: silence where a track starts late or has a gap.
PIPELINE = ('uridecodebin name=file caps=audio/x-raw expose-all-streams=false '
            'audioconvert name=sound ! audiorate ! audioresample '
            f'! audio/x-raw,format=S16LE,rate={engine.RATE},channels=1 '
            '! appsink name=sink sync=false max-buffers=32 drop=false emit-signals=false')
LATE_S = 0.04  # sound this much later than what came before it gets silence in front
WAIT_NS = 100_000_000  # how long a read waits before it gives b'' instead
TRY, SKIP = 0, 2  # GstAutoplugSelectResult, which GStreamer has no typelib for
ONLINE = ('Adaptive', 'Network')  # the kinds of element that fetch what a file only names


LIBAV = ' Your system\'s GStreamer libav package usually has it.'  # gst-libav, gstreamer1.0-libav, ...


def self_contained() -> bool:
    """Whether this is the Flatpak or the AppImage, which use none of the system's decoders."""
    return bool(os.environ.get('APPIMAGE')) or os.path.exists('/.flatpak-info')


class MediaError(Exception):
    """A file whose sound cannot be read; its text says why, for the user."""


class MediaAudio:
    """One file's sound as engine.FileTranscriber takes it. Used by one thread at a time: it is made
    and read on the transcriber's."""

    def __init__(self, path: str | Path, gst=None) -> None:
        """path: the file. gst: the Gst module (tests pass a fake), imported here by default."""
        self.path = Path(path)
        if gst is None:
            import gi
            gi.require_version('Gst', '1.0')
            gi.require_version('GstApp', '1.0')
            from gi.repository import Gst, GstApp  # noqa: F401 - GstApp gives appsink its methods
            gst = Gst
        self.gst = gst
        self.pipeline = None
        self.missing = ''  # what would decode the sound, if this computer lacks it
        # opened: GStreamer could look inside the file; online: it only names a stream to fetch
        self.linked = self.no_sound = self.opened = self.online = False

    @property
    def duration(self) -> float | None:
        """The file's length in seconds, or None while it is not known."""
        if self.pipeline is None:
            return None
        known, ns = self.pipeline.query_duration(self.gst.Format.TIME)
        return ns / self.gst.SECOND if known and ns > 0 else None

    def __iter__(self) -> Iterator[bytes]:
        """The sound in order, b'' while waiting for it. Raises MediaError."""
        if not os.access(self.path, os.R_OK):
            raise MediaError('The file is not there any more, or NowCaption may not read it.')
        gst = self.gst
        gst.init(None)
        try:
            self.pipeline = gst.parse_launch(PIPELINE)
        except Exception as e:  # GLib.Error: an element is not there
            LOG.warning('Could not make the pipeline for a file: %s', e)
            raise MediaError('This NowCaption has no GStreamer plugins for reading files.') from e
        source = self.pipeline.get_by_name('file')
        source.set_property('uri', gst.filename_to_uri(str(self.path.resolve())))
        source.connect('pad-added', self.on_pad)
        source.connect('no-more-pads', self.on_no_more_pads)
        source.connect('autoplug-select', self.on_select)
        sink, bus = self.pipeline.get_by_name('sink'), self.pipeline.get_bus()
        self.pipeline.set_state(gst.State.PLAYING)
        given = 0  # bytes so far
        while True:
            sample = sink.try_pull_sample(WAIT_NS)
            if sample is not None:
                buffer = sample.get_buffer()
                for silence in self.silence_before(sample, buffer, given):
                    given += len(silence)
                    yield silence
                given += buffer.get_size()
                yield buffer.extract_dup(0, buffer.get_size())
                continue
            self.check(bus)
            if sink.is_eos():
                return
            yield b''

    def silence_before(self, sample, buffer, given: int) -> Iterator[bytes]:
        """The silence missing in front of this sound, a second at a time. audiorate fills a gap in a
        track, but an MP4 whose sound starts after its picture says so beside the track (an edit
        list), which only the sound's running time shows."""
        second = engine.RATE * 2
        at = sample.get_segment().to_running_time(self.gst.Format.TIME, buffer.pts)
        if at == self.gst.CLOCK_TIME_NONE or at / self.gst.SECOND > (self.duration or 0):
            return
        missing = int(at * engine.RATE // self.gst.SECOND) * 2 - given
        if missing > LATE_S * second:
            for i in range(0, missing, second):
                yield bytes(min(second, missing - i))

    def check(self, bus) -> None:
        """Raise MediaError for what GStreamer says went wrong, if anything."""
        types = self.gst.MessageType
        while (message := bus.pop_filtered(types.ERROR | types.ELEMENT)) is not None:
            if message.type == types.ERROR:
                error, debug = message.parse_error()
                LOG.info('Could not read %s: %s (%s)', self.path.name, error.message, debug)
                raise MediaError(self.reason(debug or ''))
            structure = message.get_structure()
            if structure is not None and structure.get_name() == 'missing-plugin':
                self.missing = structure.get_string('name') or ''
        if self.no_sound:
            raise MediaError(self.reason())

    def reason(self, debug: str = '') -> str:
        """Why the file's sound cannot be read, for the user. debug: the details GStreamer gives,
        which name each track it has no decoder for; the picture's is never wanted."""
        if self.online:
            return 'This is a playlist for an online stream, not a video or sound file.'
        missing = re.search(r'Missing decoder: (.+?) \(audio/', debug)
        name = missing.group(1) if missing else self.missing
        if name and 'video' not in name.lower() and (missing or 'Missing decoder' not in debug):
            return (f'This computer has no decoder for this file\'s sound ({name.removesuffix(" decoder")}).'
                    + ('' if self_contained() else LIBAV))
        if 'Missing decoder' in debug and not self.opened:
            return 'This computer has no GStreamer plugin for this kind of file.'
        if self.no_sound or 'Missing decoder' in debug:
            return 'This file has no sound.'
        return 'This is not a video or sound file NowCaption can read.'

    def on_pad(self, source, pad):
        """GStreamer's thread: a sound track is ready. The first is the one used."""
        sound = self.pipeline.get_by_name('sound').get_static_pad('sink')
        if not sound.is_linked() and pad.link(sound) == self.gst.PadLinkReturn.OK:
            self.linked = True

    def on_no_more_pads(self, source):
        """GStreamer's thread: the file has no other tracks."""
        self.no_sound = not self.linked

    def on_select(self, source, pad, caps, factory):
        """GStreamer's thread: whether it may use this element; not one that would go online."""
        kind = factory.get_metadata('klass') or ''
        if any(word in kind for word in ONLINE):
            self.online = True
            return SKIP
        if 'Demuxer' in kind:
            self.opened = True
        return TRY

    def close(self) -> None:
        """Let go of the file."""
        if self.pipeline is not None:
            self.pipeline.set_state(self.gst.State.NULL)
            self.pipeline = None
