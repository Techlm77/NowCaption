#!/usr/bin/env python3
"""Checks a NowCaption package without a display, audio devices or the network: run by the
PKGBUILD's check() on the files about to be packaged, and on the installed package by
.github/workflows/arch-repo.yml; the Debian package (packaging/debian) uses it in the same way.

    smoke-test.py FIXTURES [--version V] [--app DIR] [--vendor DIR] [--models DIR]
                  [--layer-shell-optional]

FIXTURES is tests/fixtures of NowCaption's source (two LibriSpeech clips and their words). With
PYTHONPATH and NOWCAPTION_MODELS as the launcher (or check()) sets them, it checks that the app,
its own sherpa-onnx and the models are the ones given, captions the clips through the app's
caption pipeline and again through its recognition thread, failing above 15% of words wrong
either way, runs the sound model, finds NowCaption's
Chinese font, and loads every typelib, GStreamer element and library NowCaption uses. Nothing
is played or recorded. With --layer-shell-optional, gtk4-layer-shell is checked only if it is
installed (Ubuntu 24.04 has no package of it, and NowCaption then floats its captions).
"""
import argparse
import ctypes
import json
import queue
import re
import sys
import time
import wave
from pathlib import Path

BLOCK = 1280  # bytes: 40 ms of 16 kHz mono int16, as the app's capture delivers it
MAX_WER = 0.15


def words(text):
    """Lower-case words, with the abbreviations the punctuation model writes spelt out."""
    abbr = {'mr': 'mister', 'mrs': 'missus', 'dr': 'doctor', 'st': 'saint'}
    text = re.sub(r'^\[\d\d:\d\d:\d\d\]\s*', '', text, flags=re.MULTILINE)  # transcript times
    return [abbr.get(w, w) for w in re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?", text.lower())]


def wer(ref, hyp):
    """Word error rate: the edit distance between the word lists, over the reference's length."""
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        new = [i]
        for j, h in enumerate(hyp, 1):
            new.append(min(new[-1] + 1, row[j] + 1, row[j - 1] + (r != h)))
        row = new
    return row[-1] / len(ref)


def check(ok, message):
    print(('ok    ' if ok else 'FAIL  ') + message)
    if not ok:
        sys.exit(1)


def inside(path, folder):
    return folder is None or Path(path).resolve().is_relative_to(Path(folder).resolve())


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('fixtures', type=Path)
    parser.add_argument('--version', help='the version NowCaption must say it is')
    parser.add_argument('--app', help='the folder nowcaption must be imported from')
    parser.add_argument('--vendor', help='the folder sherpa_onnx must be imported from')
    parser.add_argument('--models', help='the folder the models must be found in')
    parser.add_argument('--layer-shell-optional', action='store_true',
                        help='check gtk4-layer-shell only if it is installed')
    args = parser.parse_args()

    import numpy as np
    import sherpa_onnx

    import nowcaption
    from nowcaption import engine
    from nowcaption.desktop import fonts

    check(args.version is None or nowcaption.__version__ == args.version,
          f'NowCaption {nowcaption.__version__} from {Path(nowcaption.__file__).parent}')
    check(inside(nowcaption.__file__, args.app), f'nowcaption is in {args.app}')
    binding = Path(sherpa_onnx.lib._sherpa_onnx.__file__)
    abi = f'cpython-{sys.version_info.major}{sys.version_info.minor}-'
    check(abi in binding.name and inside(binding, args.vendor),
          f'Python {sys.version.split()[0]} loads {binding}')
    models = engine.models_dir()
    check(inside(models, args.models), f'speech model in {models}')

    recognizer, punctuation = engine.load_models()
    check(punctuation is not None, 'punctuation model loads')
    captioner = engine.Captioner(recognizer, punctuation)
    refs = json.loads((args.fixtures / 'refs.json').read_text())
    pause = bytes(int(engine.RATE * 2) * 2)  # 2 s of digital silence after each clip, as between videos
    for ref in refs:
        with wave.open(str(args.fixtures / ref['audio'])) as clip:
            check((clip.getframerate(), clip.getnchannels(), clip.getsampwidth()) == (engine.RATE, 1, 2),
                  f'{ref["audio"]} is 16 kHz mono 16-bit')
            pcm = clip.readframes(clip.getnframes()) + pause
        for i in range(0, len(pcm) - BLOCK + 1, BLOCK):
            captioner.feed(pcm[i:i + BLOCK])
    captioner.flush()
    transcript = captioner.transcript()
    print(transcript)
    reference = [w for ref in refs for w in words(ref['text'])]
    score = wer(reference, words(transcript))
    check(score <= MAX_WER, f'captions: {score:.1%} of words wrong (at most {MAX_WER:.0%})')

    # The same clips through the app's own recognition thread, as the app sends it audio and
    # commands: this Python can break that thread where the captioner alone still works (1.2.13
    # on Python 3.13, whose Thread has a _handle of its own)
    events = queue.Queue()
    worker = engine.RecognitionWorker(lambda kind, value: events.put((kind, value)))
    worker.start()

    def wait_for(kinds, seconds):
        seen = []
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            try:
                kind, value = events.get(timeout=0.5)
            except queue.Empty:
                continue
            seen.append((kind, value))
            if kind in kinds:
                return kind, value, seen
        return None, None, seen

    kind, value, seen = wait_for(('ready', 'load-error'), 120)
    check(kind == 'ready', f'recognition thread loads the models ({kind}: {value})')
    worker.set_source(1)
    for ref in refs:
        with wave.open(str(args.fixtures / ref['audio'])) as clip:
            pcm = clip.readframes(clip.getnframes()) + pause
        for i in range(0, len(pcm) - BLOCK + 1, BLOCK):
            while worker.backlog >= worker.MAX_BACKLOG // 2:  # as fast as it recognises, never dropped
                time.sleep(0.005)
            worker.feed(1, pcm[i:i + BLOCK])
    worker.snapshot(None)
    kind, value, more = wait_for(('snapshot', 'snapshot-error', 'error'), 300)
    worker.stop()
    problems = [(k, v) for k, v in seen + more if k in ('error', 'load-error', 'overload', 'snapshot-error')]
    check(kind == 'snapshot' and not problems, f'recognition thread answers ({kind}; {problems or "no errors"})')
    text = value[1] if isinstance(value[1], str) else '\n'.join(map(str, value[1]))
    score = wer(reference, words(text))
    check(score <= MAX_WER, f'captions from the recognition thread: {score:.1%} of words wrong')

    sound_dir = engine.sound_model_dir()
    check(sound_dir is not None and inside(sound_dir, args.models), f'sound model in {sound_dir}')
    probabilities = engine.SoundModel().probabilities(np.zeros(engine.RATE, np.float32))
    check(probabilities.ndim == 1 and probabilities.size > 100, f'sound model gives {probabilities.size} classes')

    found = fonts.own_fonts()
    check(len(found) == len(fonts.FONTS), f'Chinese font: {", ".join(map(str, found))}')

    import gi
    layer_shell = True
    if args.layer_shell_optional:
        try:
            gi.require_version('Gtk4LayerShell', '1.0')
        except ValueError:
            layer_shell = False
            print('skip  gtk4-layer-shell is not installed: captions float')
    namespaces = [('Gtk', '4.0'), ('Adw', '1'), ('Gst', '1.0'), ('GstApp', '1.0'), ('Pango', '1.0'),
                  ('PangoCairo', '1.0'), ('Graphene', '1.0'), ('GLibUnix', '2.0'),
                  ('GdkX11', '4.0')]  # with libX11, keeps the captions on top on GNOME
    libraries = ['libpulse.so.0', 'libfontconfig.so.1', 'libX11.so.6']
    if layer_shell:
        namespaces.append(('Gtk4LayerShell', '1.0'))
        libraries.append('libgtk4-layer-shell.so.0')
    for namespace, version in namespaces:
        gi.require_version(namespace, version)
        __import__('gi.repository', fromlist=[namespace])
    import cairo  # noqa: F401 - the caption box draws with it
    from gi.repository import Gst
    Gst.init(None)
    elements = re.findall(r'(?:^|! )([\w-]+)(?=\s|$)', engine.capture.PIPELINE)  # not the caps
    missing = [e for e in elements if Gst.ElementFactory.find(e) is None]
    check(not missing, f'GStreamer elements {", ".join(elements)}' + (f' (missing {missing})' if missing else ''))
    for library in libraries:
        ctypes.CDLL(library)
    shell = ' and gtk4-layer-shell' if layer_shell else ''
    check(True, f'typelibs, PyCairo, libpulse, fontconfig, libX11{shell} load')
    print('PASS')


if __name__ == '__main__':
    main()
