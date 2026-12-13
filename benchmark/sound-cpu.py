#!/usr/bin/env python3
"""CPU and memory of NowCaption's caption engine with and without sound labels, fed in real time.

    NOWCAPTION_MODELS=../models PYTHONPATH=src python3 benchmark/sound-cpu.py WAV... [--minutes 5] [--sounds on|off]

The files (any sound ffmpeg reads) are joined and fed as the capture feeds the app: 40 ms blocks of
16 kHz audio, each when its time comes, to a RecognitionWorker with the English models on one thread,
with sound labels on or off. Measured over the whole run: the process's CPU time per second of wall
time (share of one core), the CPU time of each of its threads (the speech worker, the sound thread),
and peak memory. The GTK window's own drawing is not part of it. Nothing is played.
"""
import argparse, os, resource, subprocess, sys, time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from nowcaption import engine  # noqa: E402

BLOCK = 640  # samples: 40 ms


def audio(path):
    out = subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-i', str(path), '-ac', '1', '-ar', '16000', '-f', 's16le', '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(out, np.int16)


def thread_cpu():
    """CPU seconds of each thread of this process, by name."""
    out = {}
    for task in Path('/proc/self/task').iterdir():
        try:
            name = (task / 'comm').read_text().strip()
            fields = (task / 'stat').read_text().rsplit(')', 1)[1].split()
            out[f'{name}#{task.name}'] = (int(fields[11]) + int(fields[12])) / os.sysconf('SC_CLK_TCK')
        except OSError:
            pass
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('wav', nargs='+')
    ap.add_argument('--minutes', type=float, default=5)
    ap.add_argument('--sounds', choices=('on', 'off'), default='on')
    args = ap.parse_args()
    x = np.concatenate([audio(p) for p in args.wav])
    n = int(args.minutes * 60 * 16000)
    x = np.tile(x, n // len(x) + 1)[:n]
    events, captions, labels = [], [0], []

    def on_event(kind, value):
        if kind == 'caption':
            captions[0] += 1
            text = value[1]
            if text.endswith(']'):
                labels.append(text[text.rfind('['):])
        elif kind in ('ready', 'warning', 'error', 'load-error'):
            events.append((kind, value))

    worker = engine.RecognitionWorker(on_event)
    on = worker.set_sounds(args.sounds == 'on')
    worker.start()
    while not any(k in ('ready', 'load-error') for k, _ in events):
        time.sleep(0.05)
    time.sleep(1.0)  # the sound model loads on its own thread meanwhile
    rss_loaded = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    cpu0, t0, threads0 = time.process_time(), time.monotonic(), thread_cpu()
    for i, k in enumerate(range(0, len(x), BLOCK)):
        due = t0 + i * BLOCK / 16000
        wait = due - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        worker.feed(0, x[k:k + BLOCK].tobytes())
    time.sleep(1.0)
    wall, cpu = time.monotonic() - t0, time.process_time() - cpu0
    threads = {k: v - threads0.get(k, 0.0) for k, v in thread_cpu().items()}
    worker.stop()
    worker.join(5)
    print(f'sound labels {"on" if on else "off"}: {wall:.0f} s fed in real time, {captions[0]} caption updates')
    print(f'process CPU: {cpu / wall:.4f} of one core ({cpu:.1f} s)')
    for name, used in sorted(threads.items(), key=lambda kv: -kv[1]):
        if used > 0.05:
            print(f'  thread {name:28s} {used / wall:.4f} of a core')
    print(f'peak memory: {rss_loaded:.0f} MB with the models loaded, '
          f'{resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB at the end')
    print('labels shown:', len(labels), ' '.join(labels[:30]))
    print('events:', [e for e in events if e[0] != 'ready'])


if __name__ == '__main__':
    main()
