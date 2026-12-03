#!/usr/bin/env python3
"""Language packs with their real models, through the same worker the app uses: start in English,
switch to each pack live, caption its audio, switch back, and check that memory holds one model at
a time. Audio is fed to the worker directly; nothing is played. Run by hand:

    NOWCAPTION_MODELS=models NOWCAPTION_PACKS=<folder of nowcaption-xx-vN packs> \\
        PYTHONPATH=src .venv/bin/python tests/test_packs_live.py [language ...]

NOWCAPTION_PACK_AUDIO, if set, is a folder of 16 kHz mono WAV files for the packs: <language>.wav,
or any .wav in a <language>/ folder (up to 5). Without it each pack hears the English test clips.
Prints, for each language, the captions' start, the CPU time per second of audio and the memory
in use; exits 1 if a check fails, and 0 without trying if NOWCAPTION_PACKS is not set.
"""
import os
import queue
import re
import struct
import sys
import time
from pathlib import Path

import numpy as np

from nowcaption import engine
from nowcaption.engine import packs

HERE = Path(__file__).parent / 'fixtures'
BLOCK = 640  # 40 ms, as the capture sends
GROWTH_MB = 150  # memory allowed above English's after a pack has come and gone


def read_wav(path):
    """A 16 kHz WAV's samples as int16 (16-bit or 32-bit float, mono or not)."""
    data = Path(path).read_bytes()
    if data[:4] != b'RIFF' or data[8:12] != b'WAVE':
        raise ValueError(f'{path} is not a WAV file')
    pos, fmt, samples = 12, None, b''
    while pos + 8 <= len(data):
        cid, size = data[pos:pos + 4], struct.unpack('<I', data[pos + 4:pos + 8])[0]
        body = data[pos + 8:pos + 8 + size]
        if cid == b'fmt ':
            fmt = struct.unpack('<HHIIHH', body[:16])
        elif cid == b'data':
            samples = body
        pos += 8 + size + (size & 1)
    tag, channels, rate, _, _, bits = fmt
    if rate != engine.RATE:
        raise ValueError(f'{path} is not 16 kHz')
    x = (np.frombuffer(samples, np.float32) if tag == 3 and bits == 32 else
         np.frombuffer(samples, np.int16).astype(np.float32) / 32768)
    if channels > 1:
        x = x.reshape(-1, channels).mean(axis=1)
    return (np.clip(x, -1, 1) * 32767).astype(np.int16)


def rss_mb():
    for line in Path('/proc/self/status').read_text().splitlines():
        if line.startswith('VmRSS:'):
            return int(line.split()[1]) / 1024
    return float('nan')


def clips(language):
    folder = os.environ.get('NOWCAPTION_PACK_AUDIO')
    if folder:
        one, many = Path(folder) / f'{language}.wav', sorted((Path(folder) / language).glob('*.wav'))[:5]
        if one.is_file() or many:
            return [read_wav(p) for p in ([one] if one.is_file() else many)]
    return [read_wav(p) for p in sorted(HERE.glob('*.wav'))]


class Run:
    def __init__(self):
        self.events = queue.Queue()
        self.worker = engine.RecognitionWorker(lambda kind, value: self.events.put((kind, value)))
        self.worker.start()
        self.wait('ready', 120)
        self.gen = 1
        self.worker.set_source(self.gen)

    def wait(self, kind, timeout=60):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            k, v = self.events.get(timeout=max(0.01, end - time.monotonic()))
            if k == kind:
                return v
            if k in ('load-error', 'language-error', 'error'):
                raise RuntimeError(f'{k}: {v}')
        raise TimeoutError(kind)

    def hear(self, audio):
        """Feed clips with a pause after each, as fast as they are recognised; returns
        (CPU seconds per second of audio, the session's text)."""
        pause = np.zeros(engine.RATE * 2, np.int16)
        seconds, cpu = 0.0, time.process_time()
        for clip in audio:
            for x in (clip, pause):
                for i in range(0, len(x), BLOCK):
                    while self.worker.backlog > 10:  # never drop audio: wait for the worker
                        time.sleep(0.002)
                    self.worker.feed(self.gen, x[i:i + BLOCK].tobytes())
                seconds += len(x) / engine.RATE
        box = []
        self.worker.snapshot(box.append)
        fn, text = self.wait('snapshot')
        fn(text)
        return (time.process_time() - cpu) / seconds, box[0]

    def switch(self, pack):
        start = time.monotonic()
        self.worker.set_language(pack)
        got = self.wait('language', 120)
        assert got == pack, (got, pack)
        self.gen += 1
        self.worker.set_source(self.gen)  # a fresh stream for the next audio
        return time.monotonic() - start

    def stop(self):
        self.worker.stop()
        self.worker.join(10)


def main():
    folder = os.environ.get('NOWCAPTION_PACKS')
    if not folder:
        print('NOWCAPTION_PACKS is not set: nothing to test.')
        return 0
    found = sorted((packs.read_pack(p) for p in Path(folder).iterdir() if packs.PACK_ID.match(p.name)),
                   key=lambda p: p.language if p else '')
    wanted = set(sys.argv[1:])
    found = [p for p in found if p and (not wanted or p.language in wanted)]
    if not found:
        print(f'No complete packs in {folder}.')
        return 1
    failures = []
    run = Run()
    try:
        cpu, text = run.hear(clips('en')[:2])
        english = rss_mb()
        print(f'English: {cpu:.3f} s CPU per s of audio, {english:.0f} MB  {text.splitlines()[-1][11:70]!r}')
        for pack in found:
            took = run.switch(pack)
            loaded = rss_mb()
            cpu, text = run.hear(clips(pack.language))
            last = ' '.join(line.split('] ', 1)[-1] for line in text.splitlines()[-3:])
            print(f'{pack.id}: switched in {took:.1f} s, {cpu:.3f} s CPU per s of audio, {loaded:.0f} MB loaded, '
                  f'{rss_mb():.0f} MB after  {last[-70:]!r}')
            if re.search(r'\S[¿¡]', text):
                failures.append(f'{pack.id}: an opening mark straight after the word before')
            if not any(c.isupper() for c in last):
                failures.append(f'{pack.id}: no capitals in {last[-60:]!r}')
            run.switch(None)
            back = rss_mb()
            if back > english + GROWTH_MB:
                failures.append(f'{pack.id}: {back:.0f} MB in English after it, was {english:.0f} MB')
        print(f'English again: {rss_mb():.0f} MB')
    finally:
        run.stop()
    for f in failures:
        print('FAIL', f)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
