#!/usr/bin/env python3
"""Sound labels (engine/sounds.py): how often each sound is labelled when it plays, and how many labels
show that should not, from files only (nothing is played).

    PYTHONPATH=src python3 benchmark/sound-labels.py --ref DIR --musan DIR --speech DIR [--commons DIR]
        [--extra DIR] [--model DIR] [--cache .cache/sound-probs.npz] [--json results/sound-labels.json]

Each item is fed as NowCaption feeds the sound model (SoundTagger): every EVERY_S, the last WINDOW_S,
nothing asked of the model when the window is quiet; SoundLabels decides what shows. The model's
probabilities are cached (--cache), so trying other tuning costs no model time.

Items (each is "played" on its own, after 1 s of silence):
- --ref: sherpa-onnx's 13 audio tagging test clips (test_wavs/1.wav ... 13.wav), with what each is;
- --musan: MUSAN's sound-bible noises (each with its expected sound, or none), and 40 of its music
  tracks (30 s from the middle; vocals Y: singing or music);
- --commons: sound files in folders named after the sound they are (laughter/, doorbell/...);
- --extra: the same, for other files (the desktop's own sounds, for example);
- --speech: folders of speech clips (the ESB eval sets), each set one long stream of clips 0.3 s apart:
  any label there is counted as false (some sets have real laughter or music in them: those are listed);
- mixtures: speech (librispeech-clean) with a sound in its middle at 0 and -10 dB (laughter, applause,
  doorbell, knocking, phone, dog), and with music under all of it at -10, -15 and -20 dB.
A hit: the expected sound shows while it plays (or within 3 s after). False: any other label, except
the ones an item allows (a fire truck may be a siren or an alarm).
"""
import argparse, json, re, subprocess, sys, time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from nowcaption.engine import sounds as S  # noqa: E402

RATE = S.RATE
REF = {1: ('cat', ()), 2: ('whistling', ('music',)), 3: ('singing', ('music',)), 4: ('laughter', ()), 5: (None, ()),
       6: ('baby_crying', ('crying',)), 7: ('smoke_alarm', ('alarm',)), 8: ('siren', ('alarm',)), 9: ('siren', ('alarm',)),
       10: (None, ()), 11: ('cat', ()), 12: ('dog', ()), 13: (None, ())}
# MUSAN sound-bible: number -> (expected, also allowed); unlisted ones expect nothing
BIBLE = {3: ('applause', ('cheering',)), 46: ('gunshots', ('explosion',)), 34: ('gunshots', ('explosion',)),
         83: ('gunshots', ('explosion',)), 65: ('explosion', ('gunshots',)), 78: ('thunder', ('explosion',)),
         79: ('thunder', ('explosion',)), 54: ('phone', ('alarm',)), 55: ('phone', ('alarm',)), 76: ('phone', ('alarm',)),
         38: ('phone', ('alarm',)), 30: ('siren', ('alarm', 'horn')), 59: ('siren', ('alarm', 'horn')), 47: ('dog', ()),
         13: ('cat', ()), 67: ('smoke_alarm', ('alarm', 'bells')), 7: (None, ('siren', 'alarm')), 32: ('footsteps', ()),
         31: ('cheering', ('applause',)), 82: ('birds', ()), 12: ('birds', ()),
         # no single right answer: allowed, not expected
         27: (None, ('birds',)), 22: (None, ('birds',)), 11: (None, ('birds',)), 41: (None, ('birds',)),
         60: (None, ('alarm', 'bells')), 77: (None, ('bells',)), 80: (None, ('bells', 'doorbell')),
         75: (None, ('bells', 'singing', 'music')), 85: (None, ('siren', 'alarm')), 44: (None, ('phone', 'alarm')),
         1: (None, ('phone', 'alarm')), 8: (None, ('phone',)), 9: (None, ('alarm',)), 45: (None, ('alarm',)),
         57: (None, ('music', 'glass')), 15: (None, ('horn', 'siren')), 16: (None, ('horn',)),
         81: (None, ('horn',)), 42: (None, ('bells',)), 61: (None, ('thunder',)), 48: (None, ('thunder',)),
         62: (None, ('thunder',)), 36: (None, ('explosion',)), 64: (None, ('explosion', 'thunder')),
         29: (None, ('applause',)), 6: (None, ('applause',)), 26: (None, ('applause',)), 71: (None, ())}
MIXES = ('laughter', 'applause', 'doorbell', 'knocking', 'phone', 'dog')
# the sound put into speech for each mixture: the item whose name has this in it, if there is one
MIX_SOURCE = {'laughter': 'laughter-only', 'applause': 'musan-noise/0003', 'doorbell': 'classic-dingdong',
              'knocking': 'Knock_on_door', 'phone': 'musan-noise/0055', 'dog': 'musan-noise/0047'}


def audio(path, start=None, seconds=None):
    """A sound file as 16 kHz mono float32, through ffmpeg."""
    cmd = ['ffmpeg', '-v', 'error', '-nostdin'] + (['-ss', str(start)] if start else []) + ['-i', str(path)]
    cmd += (['-t', str(seconds)] if seconds else []) + ['-ac', '1', '-ar', str(RATE), '-f', 's16le', '-']
    return np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.int16).astype(np.float32) / 32768


def rms(x):
    return float(np.sqrt(np.mean(x * x))) if len(x) else 0.0


def active_rms(x):
    """RMS over the loudest half of 50 ms frames: a sound's level while it sounds, not its silences."""
    f = x[:len(x) // 800 * 800].reshape(-1, 800)
    e = np.sort((f * f).mean(1))[len(f) // 2:]
    return float(np.sqrt(e.mean())) if len(e) else rms(x)


def item(name, x, expect=None, allow=(), group='sound', span=None):
    pad = np.zeros(RATE, np.float32)
    x = np.concatenate([pad, x.astype(np.float32), pad])
    span = (1.0, 1.0 + (len(x) - 2 * RATE) / RATE) if span is None else (span[0] + 1.0, span[1] + 1.0)
    return dict(name=name, x=x, expect=expect, allow=set(allow), group=group, span=span)


def items(args):
    out = []
    if args.ref:
        for n, (e, a) in REF.items():
            out.append(item(f'ref/{n}', audio(Path(args.ref) / f'{n}.wav'), e, a, 'ref'))
    if args.musan:
        bible = Path(args.musan) / 'noise' / 'sound-bible'
        for f in sorted(bible.glob('*.wav')):
            n = int(f.stem[-4:])
            e, a = BIBLE.get(n, (None, ()))
            out.append(item(f'musan-noise/{n:04d}', audio(f), e, a, 'musan-noise'))
        rng = np.random.default_rng(0)
        notes = []
        for d in ('fma', 'jamendo', 'rfm', 'hd-classical', 'fma-western-art'):
            for line in (Path(args.musan) / 'music' / d / 'ANNOTATIONS').read_text().splitlines():
                p = line.split()
                if len(p) >= 3:
                    notes.append((d, p[0], p[2] == 'Y'))
        for i in rng.choice(len(notes), 40, replace=False):
            d, stem, vocals = notes[i]
            f = Path(args.musan) / 'music' / d / f'{stem}.wav'
            length = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(f)],
                                          capture_output=True, text=True).stdout or 60)
            out.append(item(f'musan-music/{stem}' + ('+vocals' if vocals else ''), audio(f, max(0, length / 2 - 15), 30),
                            'music', ('singing',) if vocals else (), 'musan-music'))
    for folder, group in ((args.commons, 'commons'), (args.extra, 'extra')):
        if folder:
            for d in sorted(p for p in Path(folder).iterdir() if p.is_dir()):
                for f in sorted(d.iterdir()):
                    expect = d.name if d.name in S.by_key() else None
                    out.append(item(f'{group}/{d.name}/{f.name}', audio(f), expect, (), group))
    if args.speech:
        for d in sorted(p for p in Path(args.speech).iterdir() if p.is_dir()):
            clips = sorted(d.glob('*.wav'))[:args.clips]
            gap = np.zeros(int(0.3 * RATE), np.float32)
            # loaded when its turn comes, and let go after: all eight sets at once are gigabytes
            out.append(dict(name=f'speech/{d.name}', expect=None, allow=set(), group='speech', span=(0, 0),
                            key=f'speech_{d.name}_{len(clips)}',
                            load=lambda clips=clips, gap=gap: np.concatenate([np.concatenate([audio(f), gap]) for f in clips])))
        out += mixtures(args, out)
    return out


def speech(clips, k, seconds):
    """seconds of speech: clips from number k on, one after another."""
    parts, n = [], 0
    while n < seconds * RATE:
        parts.append(audio(clips[k % len(clips)]))
        n, k = n + len(parts[-1]), k + 1
    return np.concatenate(parts)[:seconds * RATE]


def mixtures(args, have):
    """Speech with a sound in its middle, and speech over music."""
    speech_dir = Path(args.speech) / 'librispeech-clean'
    clips = sorted(speech_dir.glob('*.wav'))
    sources = {}
    for it in sorted(have, key=lambda it: MIX_SOURCE.get(it['expect'], '?') not in it['name']):
        e = it['expect']
        if e in MIXES and it['group'] in ('commons', 'musan-noise', 'ref', 'extra') and e not in sources:
            sources[e] = it['x'][RATE:-RATE][:6 * RATE]
    out, rng = [], np.random.default_rng(1)
    for key in MIXES:
        if key not in sources:
            continue
        for snr in (0, -10):
            sp = speech(clips, int(rng.integers(0, len(clips))), 20)
            snd = sources[key]
            gain = active_rms(sp) / max(active_rms(snd), 1e-6) * 10 ** (snr / 20)
            at = 8 * RATE
            x = sp.copy()
            x[at:at + len(snd)] += gain * snd[:len(x) - at]
            out.append(item(f'mix/{key}@{snr}dB', np.clip(x, -1, 1), key, (), 'mix', (8.0, 8.0 + len(snd) / RATE)))
    music = [it for it in have if it['group'] == 'musan-music' and '+vocals' not in it['name']][:3]
    for m, snr in zip(music, (-10, -15, -20)):
        sp = speech(clips, int(rng.integers(0, len(clips))), 30)
        bed = m['x'][RATE:-RATE][:len(sp)]
        gain = active_rms(sp) / max(active_rms(bed), 1e-6) * 10 ** (snr / 20)
        out.append(item(f'mix/music-bed@{snr}dB', np.clip(sp[:len(bed)] + gain * bed, -1, 1), 'music', (), 'mix'))
    return out


def window_probs(model, x):
    """(times, probabilities) as SoundTagger hears x: every EVERY_S, the last WINDOW_S; zeros when quiet."""
    size, hop = int(S.WINDOW_S * RATE), int(S.EVERY_S * RATE)
    times, out = [], []
    for end in range(hop, len(x) + 1, hop):
        w = x[max(0, end - size):end]
        times.append(end / RATE)
        if len(w) < RATE // 2 or rms(w) < S.QUIET:
            out.append(np.zeros(S.CLASSES, np.float16))
        else:
            out.append(model.probabilities(np.ascontiguousarray(w)).astype(np.float16))
    return np.array(times), np.array(out)


def run(times, probs):
    labels = S.SoundLabels()
    return [(t, k) for t, p in zip(times, probs) for k in labels.update(p.astype(np.float32), t)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    for a in ('ref', 'musan', 'speech', 'commons', 'extra', 'model', 'json'):
        ap.add_argument('--' + a)
    ap.add_argument('--cache', default=str(ROOT / '.cache' / 'sound-probs.npz'))
    ap.add_argument('--clips', type=int, default=400, help='speech clips per set')
    args = ap.parse_args()
    its = items(args)
    cache = Path(args.cache)
    stored = dict(np.load(cache, allow_pickle=False)) if cache.exists() else {}
    model, cpu, heard = None, 0.0, 0.0
    for it in its:
        key = it.get('key') or re.sub(r'[^A-Za-z0-9]+', '_', it['name']) + f'_{len(it["x"])}'
        if key + '_p' not in stored:
            model = model or S.SoundModel(args.model)
            x = it.pop('load')() if 'load' in it else it['x']
            c = time.process_time()
            stored[key + '_t'], stored[key + '_p'] = window_probs(model, x)
            cpu += time.process_time() - c
            heard += len(x) / RATE
            del x
        it.pop('load', None)
        it['key'] = key
        it['seconds'] = float(stored[key + '_t'][-1]) if len(stored[key + '_t']) else 0.0
        it['shown'] = run(stored[key + '_t'], stored[key + '_p'])
    if model:
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(cache, **stored)
        print(f'model: {cpu:.1f} s CPU for {heard / 3600:.2f} h of sound ({cpu / heard:.4f} of a core)')
    report(its, args.json)


def report(its, json_path):
    table = {}
    falses = []
    for it in its:
        e, lo, hi = it['expect'], it['span'][0], it['span'][1] + 3
        if e:
            row = table.setdefault(e, dict(plays=0, hits=0, missed=[]))
            row['plays'] += 1
            if any(k == e and lo <= t <= hi for t, k in it['shown']):
                row['hits'] += 1
            else:
                row['missed'].append(it['name'])
        for t, k in it['shown']:
            if k != e and k not in it['allow']:
                falses.append((it['group'], it['name'], round(t, 1), k))
            elif k == e and e == 'music' and sum(1 for _, k2 in it['shown'] if k2 == 'music') > 1:
                pass
    repeats = [(it['name'], sum(1 for _, k in it['shown'] if k == it['expect'])) for it in its
               if it['expect'] and sum(1 for _, k in it['shown'] if k == it['expect']) > 1]
    print(f'\n{"sound":14s} plays hits  missed')
    for k in [s.key for s in S.sounds()]:
        if k in table:
            r = table[k]
            print(f'{k:14s} {r["plays"]:5d} {r["hits"]:4d}  {", ".join(r["missed"])}')
    per = {}
    for _, n, t, k in falses:
        per.setdefault(k, []).append(f'{n}@{t}')
    print(f'\nfalse labels: {len(falses)}')
    for k, where in sorted(per.items(), key=lambda kv: -len(kv[1])):
        print(f'  {k:14s} {len(where):3d}  {", ".join(where[:12])}{" ..." if len(where) > 12 else ""}')
    speech = [it for it in its if it['group'] == 'speech']
    if speech:
        print('\nspeech alone (any label is false):')
        for it in speech:
            print(f'  {it["name"]:28s} {it["seconds"] / 60:6.1f} min  labels: {len(it["shown"])}  '
                  + ', '.join(f'{k}@{t:.0f}s' for t, k in it['shown'][:10]))
    print('\nshown more than once for one play:', repeats or 'none')
    if json_path:
        Path(json_path).write_text(json.dumps(dict(table=table, false=falses, repeats=repeats, items={
            it['name']: dict(shown=it['shown'], expect=it['expect'], allow=sorted(it['allow']), group=it['group'],
                             span=it['span'], key=it['key']) for it in its}), indent=1))


if __name__ == '__main__':
    main()
