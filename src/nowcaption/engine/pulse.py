"""The sound server's playback streams, and recording just one of them, through the PulseAudio
client library (libpulse) with ctypes.

It works with PulseAudio and with PipeWire (through pipewire-pulse), over the socket pulsesrc
already uses: the Flatpak's --socket=pulseaudio needs nothing more, and the AppImage bundles
libpulse for pulsesrc. One stream is recorded the way PulseAudio itself offers
(pa_stream_set_monitor_stream, which pavucontrol's level meters use): a record stream on the
monitor of the stream's output that hears that stream only. pipewire-pulse links it straight to
the app's stream. Nothing is moved, muted or rerouted, and nothing else playing is heard.

A Connection runs its own main loop and is used by one thread only (see run). Only app_audio.py
and the capture use this module; it depends on nothing else in NowCaption.
"""
from __future__ import annotations

import ctypes
import time
from typing import NamedTuple

LIBRARY = 'libpulse.so.0'
APP_ID = 'io.github.Techlm77.NowCaption'
RATE = 16000
FRAGMENT = 640  # bytes of 16 kHz PCM16 the server sends at a time: 20 ms, as pulsesrc's latency-time
INVALID = 0xFFFFFFFF  # PA_INVALID_INDEX, and "the server's choice" in a buffer size
S16LE = 3  # PA_SAMPLE_S16LE
NOAUTOSPAWN = 0x1  # PA_CONTEXT_NOAUTOSPAWN: never start a PulseAudio daemon of our own
CONTEXT_READY, CONTEXT_FAILED, CONTEXT_TERMINATED = 4, 5, 6
STREAM_READY, STREAM_FAILED, STREAM_TERMINATED = 2, 3, 4
OPERATION_RUNNING = 0
WATCH = 0x0001 | 0x0004  # PA_SUBSCRIPTION_MASK_SINK | PA_SUBSCRIPTION_MASK_SINK_INPUT
# PA_STREAM_DONT_MOVE (a stream that moves to another output ends this one: it is found again),
# PA_STREAM_ADJUST_LATENCY (FRAGMENT is the latency), PA_STREAM_DONT_INHIBIT_AUTO_SUSPEND
RECORD_FLAGS = 0x0200 | 0x2000 | 0x8000
# The record stream never falls back to another source (the microphone) if the app's stream goes
# away: pipewire-pulse gives these to PipeWire as they are. PulseAudio ends it then anyway.
RECORD_PROPS = {'media.role': 'accessibility', 'application.icon_name': APP_ID,
                'node.dont-fallback': 'true', 'node.dont-reconnect': 'true'}


class PulseError(Exception):
    """No libpulse, no sound server, or the server refused."""


class PlaybackStream(NamedTuple):
    """A sink input: one stream of an app's sound, playing on an output (a sink)."""
    index: int
    sink: int
    monitor: str | None  # the output's monitor source, which recording it connects to
    corked: bool  # paused by the app
    name: str  # application.name
    binary: str  # application.process.binary
    icon: str  # application.icon_name
    media: str  # media.name


class SampleSpec(ctypes.Structure):
    _fields_ = [('format', ctypes.c_int), ('rate', ctypes.c_uint32), ('channels', ctypes.c_uint8)]


class ChannelMap(ctypes.Structure):
    _fields_ = [('channels', ctypes.c_uint8), ('map', ctypes.c_int * 32)]  # PA_CHANNELS_MAX, fixed by the ABI


class CVolume(ctypes.Structure):
    _fields_ = [('channels', ctypes.c_uint8), ('values', ctypes.c_uint32 * 32)]


class BufferAttr(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint32) for name in ('maxlength', 'tlength', 'prebuf', 'minreq', 'fragsize')]


class SinkInfo(ctypes.Structure):
    """pa_sink_info, as far as monitor_source_name (later fields are never read)."""
    _fields_ = [('name', ctypes.c_char_p), ('index', ctypes.c_uint32), ('description', ctypes.c_char_p),
                ('sample_spec', SampleSpec), ('channel_map', ChannelMap), ('owner_module', ctypes.c_uint32),
                ('volume', CVolume), ('mute', ctypes.c_int), ('monitor_source', ctypes.c_uint32),
                ('monitor_source_name', ctypes.c_char_p)]


class SinkInputInfo(ctypes.Structure):
    """pa_sink_input_info, as far as corked (later fields are never read)."""
    _fields_ = [('index', ctypes.c_uint32), ('name', ctypes.c_char_p), ('owner_module', ctypes.c_uint32),
                ('client', ctypes.c_uint32), ('sink', ctypes.c_uint32), ('sample_spec', SampleSpec),
                ('channel_map', ChannelMap), ('volume', CVolume), ('buffer_usec', ctypes.c_uint64),
                ('sink_usec', ctypes.c_uint64), ('resample_method', ctypes.c_char_p),
                ('driver', ctypes.c_char_p), ('mute', ctypes.c_int), ('proplist', ctypes.c_void_p),
                ('corked', ctypes.c_int)]


_P, _I, _U32, _S = ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32, ctypes.c_char_p
SINK_CB = ctypes.CFUNCTYPE(None, _P, ctypes.POINTER(SinkInfo), _I, _P)
SINK_INPUT_CB = ctypes.CFUNCTYPE(None, _P, ctypes.POINTER(SinkInputInfo), _I, _P)
EVENT_CB = ctypes.CFUNCTYPE(None, _P, _I, _U32, _P)
FUNCTIONS = {  # name: (result, arguments)
    'pa_mainloop_new': (_P, []), 'pa_mainloop_get_api': (_P, [_P]), 'pa_mainloop_free': (None, [_P]),
    'pa_mainloop_prepare': (_I, [_P, _I]), 'pa_mainloop_poll': (_I, [_P]), 'pa_mainloop_dispatch': (_I, [_P]),
    'pa_proplist_new': (_P, []), 'pa_proplist_free': (None, [_P]),
    'pa_proplist_sets': (_I, [_P, _S, _S]), 'pa_proplist_gets': (_S, [_P, _S]),
    'pa_strerror': (_S, [_I]),
    'pa_context_new_with_proplist': (_P, [_P, _S, _P]), 'pa_context_connect': (_I, [_P, _S, _I, _P]),
    'pa_context_get_state': (_I, [_P]), 'pa_context_errno': (_I, [_P]),
    'pa_context_disconnect': (None, [_P]), 'pa_context_unref': (None, [_P]),
    'pa_context_set_subscribe_callback': (None, [_P, EVENT_CB, _P]),
    'pa_context_subscribe': (_P, [_P, _U32, _P, _P]),
    'pa_context_get_sink_info_list': (_P, [_P, SINK_CB, _P]),
    'pa_context_get_sink_input_info_list': (_P, [_P, SINK_INPUT_CB, _P]),
    'pa_operation_get_state': (_I, [_P]), 'pa_operation_unref': (None, [_P]),
    'pa_stream_new_with_proplist': (_P, [_P, _S, ctypes.POINTER(SampleSpec), _P, _P]),
    'pa_stream_set_monitor_stream': (_I, [_P, _U32]),
    'pa_stream_connect_record': (_I, [_P, _S, ctypes.POINTER(BufferAttr), _I]),
    'pa_stream_get_state': (_I, [_P]), 'pa_stream_readable_size': (ctypes.c_size_t, [_P]),
    'pa_stream_peek': (_I, [_P, ctypes.POINTER(_P), ctypes.POINTER(ctypes.c_size_t)]),
    'pa_stream_drop': (_I, [_P]), 'pa_stream_disconnect': (_I, [_P]), 'pa_stream_unref': (None, [_P]),
}
NO_SIZE = ctypes.c_size_t(-1).value  # pa_stream_readable_size's error
_LIBRARY = []


def library():
    """libpulse, loaded once, its functions declared; PulseError when it cannot be loaded."""
    if not _LIBRARY:
        try:
            lib = ctypes.CDLL(LIBRARY)
            for name, (result, arguments) in FUNCTIONS.items():
                function = getattr(lib, name)
                function.restype, function.argtypes = result, arguments
        except (OSError, AttributeError) as e:
            raise PulseError(f'the PulseAudio client library could not be loaded ({e})') from e
        _LIBRARY.append(lib)
    return _LIBRARY[0]


def text(value: bytes | None) -> str:
    """A C string from libpulse as text ('' for none)."""
    return value.decode('utf-8', 'replace') if value else ''


def new_proplist(lib, props: dict[str, str]):
    """A pa_proplist with props; the caller frees it."""
    proplist = lib.pa_proplist_new()
    for key, value in props.items():
        lib.pa_proplist_sets(proplist, key.encode(), value.encode())
    return proplist


class Connection:
    """A connection to the sound server with a main loop of its own, run by the one thread that
    uses it (run). watch() and refresh() keep the list of playback streams (streams);
    record() records one of them."""

    def __init__(self, name: str = 'NowCaption') -> None:
        self.lib = lib = library()
        self.loop = lib.pa_mainloop_new()
        props = new_proplist(lib, {'application.id': APP_ID, 'application.icon_name': APP_ID})
        self.context = lib.pa_context_new_with_proplist(lib.pa_mainloop_get_api(self.loop), name.encode(), props)
        lib.pa_proplist_free(props)
        if not self.loop or not self.context:
            self.close()
            raise PulseError('could not start a sound server connection')
        self.changed = False  # the server said an output or a playback stream changed (see watch)
        self.recordings = []
        self._sinks, self._inputs, self._asking = {}, [], []
        self._callbacks = (SINK_CB(self._on_sink), SINK_INPUT_CB(self._on_input), EVENT_CB(self._on_event))

    def error(self) -> str:
        """The server's last error, in words."""
        return text(self.lib.pa_strerror(self.lib.pa_context_errno(self.context)))

    def connect(self, timeout: float = 2) -> None:
        """Connect to the sound server; PulseError if there is none or it does not answer in time."""
        if self.lib.pa_context_connect(self.context, None, NOAUTOSPAWN, None) < 0:
            raise PulseError(f'no sound server ({self.error()})')
        end = time.monotonic() + timeout
        while not self.ready():
            if time.monotonic() >= end:
                raise PulseError('the sound server did not answer')
            self.run(end - time.monotonic())

    def ready(self) -> bool:
        """Connected; PulseError once the connection has failed or ended."""
        state = self.lib.pa_context_get_state(self.context)
        if state in (CONTEXT_FAILED, CONTEXT_TERMINATED):
            raise PulseError(f'the sound server connection ended ({self.error()})')
        return state == CONTEXT_READY

    def run(self, timeout: float) -> None:
        """Wait up to timeout seconds for the sound server, then handle what it sent."""
        lib = self.lib
        if (lib.pa_mainloop_prepare(self.loop, int(max(0, timeout) * 1e6)) < 0 or
                lib.pa_mainloop_poll(self.loop) < 0 or lib.pa_mainloop_dispatch(self.loop) < 0):
            raise PulseError('the sound server connection stopped')

    def watch(self) -> None:
        """Set changed whenever an output or a playback stream comes, changes or goes."""
        self.lib.pa_context_set_subscribe_callback(self.context, self._callbacks[2], None)
        self._done(self.lib.pa_context_subscribe(self.context, WATCH, None, None))

    def refresh(self) -> None:
        """Ask for the outputs and playback streams; streams() gives them once the answer is in.
        Does nothing while an answer is still on its way."""
        if self._asking:
            return
        self.changed = False
        self._sinks, self._inputs = {}, []
        self._asking = [self.lib.pa_context_get_sink_info_list(self.context, self._callbacks[0], None),
                        self.lib.pa_context_get_sink_input_info_list(self.context, self._callbacks[1], None)]
        if not all(self._asking):
            raise PulseError(f'the sound server would not list its streams ({self.error()})')

    def streams(self) -> list[PlaybackStream] | None:
        """The playback streams, once, when the answer to refresh() is in; None until then."""
        if not self._asking or any(self.lib.pa_operation_get_state(op) == OPERATION_RUNNING for op in self._asking):
            return None
        for op in self._asking:
            self.lib.pa_operation_unref(op)
        self._asking = []
        return [stream._replace(monitor=self._sinks.get(stream.sink)) for stream in self._inputs]

    def list_streams(self, timeout: float = 2) -> list[PlaybackStream]:
        """The playback streams now (refresh, and wait for the answer)."""
        self.refresh()
        end = time.monotonic() + timeout
        while (streams := self.streams()) is None:
            if time.monotonic() >= end:
                raise PulseError('the sound server did not list its streams')
            self.run(end - time.monotonic())
        return streams

    def record(self, stream: PlaybackStream) -> Recording:
        """Record this playback stream alone (see Recording)."""
        recording = Recording(self, stream)
        self.recordings.append(recording)
        return recording

    def close(self) -> None:
        """Stop every recording and disconnect."""
        lib = self.lib
        for recording in self.recordings:
            recording.close()
        self.recordings = []
        for op in self._asking:
            lib.pa_operation_unref(op)
        self._asking = []
        if self.context:
            lib.pa_context_disconnect(self.context)
            lib.pa_context_unref(self.context)
            self.context = None
        if self.loop:
            lib.pa_mainloop_free(self.loop)
            self.loop = None

    def _done(self, op):
        """Let go of an operation whose answer is not needed."""
        if not op:
            raise PulseError(f'the sound server refused ({self.error()})')
        self.lib.pa_operation_unref(op)

    def _on_sink(self, context, info, eol, userdata):
        if not eol and info:
            sink = info.contents
            self._sinks[sink.index] = text(sink.monitor_source_name) or None

    def _on_input(self, context, info, eol, userdata):
        if eol or not info:
            return
        i, get = info.contents, self.lib.pa_proplist_gets
        props = [text(get(i.proplist, key)) if i.proplist else '' for key in
                 (b'application.name', b'application.process.binary', b'application.icon_name', b'media.name')]
        self._inputs.append(PlaybackStream(i.index, i.sink, None, bool(i.corked), *props))

    def _on_event(self, context, event, index, userdata):
        self.changed = True


class Recording:
    """A record stream that hears one playback stream only: 16 kHz mono PCM16, mixed down and
    resampled by the sound server."""

    def __init__(self, connection: Connection, stream: PlaybackStream, name: str = 'Captions') -> None:
        self.lib = lib = connection.lib
        spec = SampleSpec(S16LE, RATE, 1)
        props = new_proplist(lib, RECORD_PROPS)
        self.stream = lib.pa_stream_new_with_proplist(connection.context, name.encode(), ctypes.byref(spec),
                                                      None, props)
        lib.pa_proplist_free(props)
        if not self.stream:
            raise PulseError(f'could not make a record stream ({connection.error()})')
        attr = BufferAttr(INVALID, INVALID, INVALID, INVALID, FRAGMENT)
        monitor = stream.monitor.encode() if stream.monitor else None
        if (lib.pa_stream_set_monitor_stream(self.stream, stream.index) < 0 or
                lib.pa_stream_connect_record(self.stream, monitor, ctypes.byref(attr), RECORD_FLAGS) < 0):
            error = connection.error()
            self.close()
            raise PulseError(f'could not record the stream ({error})')

    def ended(self) -> bool:
        """The server ended it: the stream it hears went away or moved, or it was refused."""
        return self.stream is None or self.lib.pa_stream_get_state(self.stream) in (STREAM_FAILED, STREAM_TERMINATED)

    def read(self) -> bytes:
        """The audio received since the last read (b'' for none)."""
        lib, chunks = self.lib, []
        if self.stream is None or lib.pa_stream_get_state(self.stream) != STREAM_READY:
            return b''
        data, size = ctypes.c_void_p(), ctypes.c_size_t()
        while lib.pa_stream_readable_size(self.stream) not in (0, NO_SIZE):
            if lib.pa_stream_peek(self.stream, ctypes.byref(data), ctypes.byref(size)) < 0 or not size.value:
                break
            if data.value:  # no data with a size is a hole: nothing was heard there
                chunks.append(ctypes.string_at(data.value, size.value))
            lib.pa_stream_drop(self.stream)
        return b''.join(chunks)

    def close(self) -> None:
        """Stop recording."""
        if self.stream is not None:
            self.lib.pa_stream_disconnect(self.stream)
            self.lib.pa_stream_unref(self.stream)
            self.stream = None
