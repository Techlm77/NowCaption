#!/usr/bin/env python3
"""Check Chinese in Traditional characters (src/nowcaption/engine/chinese_script.py) on real text: is it
OpenCC's, and how fast is it. The numbers in the branch's notes come from this script.

    pip install opencc==1.4.2      (parity only; speed needs nothing)
    check-chinese-script.py parity [--official-zip opencc-v1.4.2-resources.zip] TEXTS...
    check-chinese-script.py speed TEXTS...
    check-chinese-script.py words TEXTS...

TEXTS: files of real Chinese text in Simplified, as the model writes it: .json (an evaluation's
hypotheses: {name: [{"text": ...}, ...]}), .jsonl (one object a line, its "text", "ref" or "sentence")
or .txt (one text a line). Each file is counted on its own, then all together without repeats.

parity: NowCaption's converter against OpenCC's own (the opencc package), in the three forms the
Captioner uses (convert(), a line as people read it, the spaced passage on screen), for Taiwan
(s2twp) and Hong Kong (s2hkp), and back (tw2sp and hk2sp, as the word list reads a word typed in
Traditional, of the Traditional texts), on the real texts and on 30,000 random strings
(make-chinese-script-cases.py's, seed 2). Twice: OpenCC's converter given NowCaption's tables (the
code: this must be 0), and OpenCC's own tables (what people get compared with OpenCC as it comes).
With --official-zip (OpenCC's release asset), also 30,000 random strings rich in the phrases
NowCaption's STPhrases.txt leaves out, against OpenCC's own tables.

speed: load time and memory of the tables, one line uncached, and each update of the passage on
screen in a session of 400 lines growing a character at a time (60 lines kept), with the real lines
as they are, without their punctuation (one clause: the slowest case), and with a word list.

words: the word list's writing is kept as typed only where the list wrote it (Converter.for_words),
the text going as the Captioner takes it (the list's heard(), then apply(), as a line and as the
passage). For each of SHARED and each script, on every real text: a list with an entry that writes
the word, for a word heard that is not in the text, and one that only spells it, must leave the text
as OpenCC converts it (0 differ); with the word heard put in at a seeded place, the word must be
there as typed and the text either side as OpenCC converts it. Then every Traditional word in
OpenCC's TWPhrases or HKPhrases values, written by the list into a real text: how many are not
shown as typed.
"""
import argparse
import ctypes
import glob
import importlib.util
import json
import random
import statistics
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))

from nowcaption.engine import chinese_script as cs  # noqa: E402
from nowcaption.words import WordFixes, spaced, unspaced  # noqa: E402

SCRIPTS = {'taiwan': ('s2twp', 'tw2sp'), 'hong-kong': ('s2hkp', 'hk2sp')}
MARKS = set(cs.CUTS) - {' ', '\n'}


def texts_of(path):
    path = Path(path)
    out = []
    if path.suffix == '.json':
        for value in json.loads(path.read_text(encoding='utf-8')).values():
            if isinstance(value, list):
                out += [x['text'] for x in value if isinstance(x, dict) and x.get('text')]
    elif path.suffix == '.jsonl':
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                row = json.loads(line)
                text = row.get('text') or row.get('ref') or row.get('sentence')
                if text:
                    out.append(text)
    else:
        out = [line for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
    return out


def real_texts(patterns):
    """All the texts, without repeats, and what each file gave (its texts, and those not in a file before)."""
    seen, report = {}, []
    for pattern in patterns:
        for path in sorted(glob.glob(pattern)) or [pattern]:
            found = texts_of(path)
            new = [t for t in dict.fromkeys(found) if t not in seen]
            seen.update(dict.fromkeys(new))
            report.append((path, len(found), len(new)))
    return list(seen), report


def cases_tool():
    spec = importlib.util.spec_from_file_location('cases', ROOT / 'tools/make-chinese-script-cases.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def differ(mine, theirs, texts):
    """How many texts differ in each form: convert(), a line as read, the spaced passage."""
    a = b = c = 0
    for t in texts:
        want = theirs.convert(t)
        a += mine.convert(t) != want
        b += mine.apply(unspaced(spaced(t))) != unspaced(spaced(want))
        c += mine.apply(spaced(t), spaced_form=True) != spaced(want)
    return a, b, c


def parity(args):
    import opencc
    texts, report = real_texts(args.texts)
    for path, found, new in report:
        print(f'  {Path(path).name}: {found} texts, {new} new')
    print(f'real texts: {len(texts)} different, {sum(map(len, texts)):,} characters')
    tool = cases_tool()
    randoms = tool.random_strings(30000, seed=2)
    with tempfile.TemporaryDirectory() as folder:
        same = tool.configs(folder)
        official = {name: opencc.OpenCC(name, include_tofu_risk_dictionaries=not name.endswith('2sp'))
                    for name in tool.CONFIGS}
        for script, (there, back) in SCRIPTS.items():
            mine, mine_back = cs.script_converter('zh', script), cs.back_converter(script)
            for corpus, items in (('real', texts), ('random', randoms)):
                traditional = [mine.convert(t) for t in items]
                for label, ref in (('same tables', same), ('OpenCC\'s tables', official)):
                    print(f'{there} {corpus}, OpenCC with {label}: {len(items)} texts, differ in convert/line/spaced: '
                          f'{"/".join(map(str, differ(mine, ref[there], items)))}; {back} of their Traditional: '
                          f'{"/".join(map(str, differ(mine_back, ref[back], traditional)))}')
            t0 = time.perf_counter()
            for t in texts:
                mine.convert(t)
            t_mine = time.perf_counter() - t0
            t0 = time.perf_counter()
            for t in texts:
                official[there].convert(t)
            t_ref = time.perf_counter() - t0
            chars = sum(map(len, texts))
            print(f'{there} raw speed, uncached: {t_mine * 1e6 / chars:.2f} us a character '
                  f'(OpenCC\'s C++ {t_ref * 1e6 / chars:.2f})')
        if args.official_zip:
            with zipfile.ZipFile(args.official_zip) as z:
                theirs = z.read('STPhrases.txt').decode('utf-8').splitlines()
            ours = set((cs.TABLES / 'STPhrases.txt').read_text(encoding='utf-8').splitlines())
            left = [line.split('\t', 1)[0] for line in theirs if line and line not in ours]
            keys = list(cs._table(cs._PHRASES).values) + left * 50 + list(cs._table(('STCharacters',)).values)
            gb = [c for c in (bytes([h, lo]).decode('gb2312', 'ignore') for h in range(0xB0, 0xF8)
                              for lo in range(0xA1, 0xFF)) if c]
            alone = {}
            for script, (there, _) in SCRIPTS.items():
                mine = cs.script_converter('zh', script)
                alone[there] = sum(mine.convert(k) != official[there].convert(k) for k in left)
                rng = random.Random(7)
                strings = [''.join(rng.choice(keys) if rng.random() < 0.6 else rng.choice(gb)
                                   for _ in range(rng.randint(1, 10))) for _ in range(30000)]
                bad = sum(mine.convert(t) != official[there].convert(t) for t in strings)
                with_them = sum(any(k in t for k in left) for t in texts)
                print(f'{there}: {len(left)} phrases left out; each alone converts differently from OpenCC: '
                      f'{alone[there]}; real texts with one of them: {with_them}; 30,000 random strings rich in '
                      f'them: {bad} differ from OpenCC\'s tables')
    return 0


def rss():
    with open('/proc/self/status') as f:
        return next(int(line.split()[1]) for line in f if line.startswith('VmRSS')) / 1024


def trim():
    ctypes.CDLL('libc.so.6').malloc_trim(0)


def session(converter, lines, fixes=None):
    """The passage on screen growing a character at a time over lines (the last 60 kept), spaced as
    the Captioner keeps it (fixes: through the word list's heard(), as the Captioner's are): each
    update's time, and the last passage."""
    def heard(text):
        return fixes.heard(spaced(text)) if fixes else spaced(text)
    times, shown, passage = [], [], ''
    for line in lines:
        for n in range(1, len(line) + 1):
            passage = ' '.join(shown + [heard(line[:n])])
            t0 = time.perf_counter()
            converter.apply(passage, spaced_form=True)
            times.append(time.perf_counter() - t0)
        shown = (shown + [heard(line)])[-60:]
    times.sort()
    return times, passage


def describe(times, passage, converter):
    converter.clause.cache_clear()
    converter.spaced_clause.cache_clear()
    t0 = time.perf_counter()
    converter.apply(passage, spaced_form=True)
    cold = time.perf_counter() - t0
    return (f'{len(times)} updates, passage up to {len(passage):,} characters spaced: median '
            f'{times[len(times) // 2] * 1e6:.0f} us, 99th percentile {times[int(len(times) * 0.99)] * 1e6:.0f} us, '
            f'max {times[-1] * 1e6:.0f} us; the last passage with no clause cached {cold * 1e3:.1f} ms')


def loads():
    """Load the tables as the app does, a step at a time: [(what, seconds, RSS in MB after malloc_trim)]."""
    trim()
    out = [('nothing', 0.0, rss())]
    for what, load in (('Taiwan', lambda: cs.script_converter('zh', 'taiwan')),
                       ('then Hong Kong', lambda: cs.script_converter('zh', 'hong-kong')),
                       ('then the way back for a word list', lambda: (cs.back_converter('taiwan'),
                                                                     cs.simplified_only('taiwan')))):
        t0 = time.perf_counter()
        load()
        took = time.perf_counter() - t0
        trim()
        out.append((what, took, rss()))
    return out


def heap(args):
    """In a process of its own (tracemalloc slows loading): the Python heap the tables take."""
    import tracemalloc
    tracemalloc.start()
    sizes = []
    for load in (lambda: cs.script_converter('zh', 'taiwan'), lambda: cs.script_converter('zh', 'hong-kong'),
                 lambda: (cs.back_converter('taiwan'), cs.simplified_only('taiwan'))):
        load()
        sizes.append(tracemalloc.get_traced_memory()[0] / 1e6)
    print(json.dumps(sizes))
    return 0


def speed(args):
    import subprocess
    texts, _ = real_texts(args.texts)
    steps = loads()
    sizes = json.loads(subprocess.run([sys.executable, '-I', __file__, 'heap'], capture_output=True, text=True,
                                      check=True).stdout)
    base = steps[0][2]
    for (what, took, mb), size in zip(steps[1:], sizes):
        print(f'load {what}: {took * 1e3:.0f} ms; RSS +{mb - base:.1f} MB after malloc_trim (Python heap '
              f'{size:.1f} MB)')
    tw = cs.script_converter('zh', 'taiwan')
    lines = [p + '。' for t in texts for p in t.split('。') if p][:5000]
    tw.clause.cache_clear()
    t0 = time.perf_counter()
    for line in lines:
        tw.convert(line)
    per = (time.perf_counter() - t0) / len(lines)
    print(f'one line, uncached: {per * 1e6:.0f} us on average ({len(lines)} real lines, '
          f'{statistics.mean(map(len, lines)):.0f} characters on average)')
    session_lines = lines[:400]
    times, passage = session(tw, session_lines)
    print('per caption update, real lines: ' + describe(times, passage, tw))
    bare = [''.join(c for c in line if c not in MARKS) for line in session_lines]
    times, passage = session(tw, bare)
    print('per caption update, the same lines without punctuation (one clause): ' + describe(times, passage, tw))
    words = WordFixes([('資訊', '訊息'), ('台湾', '台灣'), ('軟體', '程式'), ('里面', '裏面'), ('in video', 'Nvidia')])
    fixes = tw.for_words(words)
    times, passage = session(tw, session_lines, fixes)
    print(f'per caption update, real lines, with a word list whose writing is kept '
          f'({passage.count(cs.KEEP_OPEN)} kept in the last passage): '
          + describe(times, passage, tw))
    return 0


# Written the same in both scripts, and converted otherwise in some words (以后 is 以後, 面包 麵包)
SHARED = ('以后', '里面', '后台', '面包', '后', '干', '台', '里')
HEARD = 'qxq'  # the word heard: Latin, never in the real texts (checked)


def captioned(converter, fixes, text):
    """text as the Captioner shows it: through the list's heard(), then as a line and as the passage."""
    raw = fixes.heard(spaced(text)) if fixes else spaced(text)
    return converter.apply(unspaced(raw)), converter.apply(raw, spaced_form=True)


def words(args):
    texts, _ = real_texts(args.texts)
    assert not any(HEARD in t.lower() for t in texts)
    print(f'real texts: {len(texts)}')
    keys = [line.split('\t', 1)[0] for line in (cs.TABLES / 'STCharacters.txt').read_text(encoding='utf-8')
            .splitlines() if line and not line.startswith('#')]
    for script, (there, _) in SCRIPTS.items():
        conv = cs.script_converter('zh', script)
        print(f'{there}: characters only Simplified writes (simplified_only): {len(cs.simplified_only(script))} '
              f'of STCharacters\' {len(keys)} keys; without {script}\'s own variants: '
              f'{len(cs.simplified_only(cs.SIMPLIFIED))}')
        want = [conv.apply(unspaced(spaced(t))) for t in texts]
        for word in SHARED:
            bad = {'not heard': 0, 'spelling': 0, 'line and passage': 0}
            for label, entry in (('not heard', (HEARD, word)), ('spelling', ('', word))):
                fixes = conv.for_words(WordFixes([entry]))
                for t, w in zip(texts, want):
                    line, passage = captioned(conv, fixes, t)
                    bad[label] += line != w
                    bad['line and passage'] += passage != spaced(line)
            fixes = conv.for_words(WordFixes([(HEARD, word)]))
            rng, placed = random.Random(11), 0
            for t in texts:
                at = rng.randint(0, len(t))
                line, passage = captioned(conv, fixes, t[:at] + ' ' + HEARD + ' ' + t[at:])
                either = [conv.plain(unspaced(spaced(part), tight=True)) for part in (t[:at], t[at:])]
                placed += line == unspaced(spaced(either[0] + word + either[1]))
                bad['line and passage'] += passage != spaced(line)
            print(f'{there} {word}: differ from OpenCC with an entry not heard {bad["not heard"]}, spelling only '
                  f'{bad["spelling"]}; heard in each text, as typed there and OpenCC either side: {placed} of '
                  f'{len(texts)}; line and passage differ: {bad["line and passage"]}')
        values = sorted({v for line in (cs.TABLES / f'{"TW" if script == "taiwan" else "HK"}Phrases.txt')
                         .read_text(encoding='utf-8').splitlines() if line and not line.startswith('#')
                         for v in line.split('\t', 1)[1].split(' ')})
        rng, changed = random.Random(13), []
        for v in values:
            t = rng.choice(texts)
            at = rng.randint(0, len(t))
            line, _ = captioned(conv, conv.for_words(WordFixes([(HEARD, v)])), t[:at] + ' ' + HEARD + ' ' + t[at:])
            if unspaced(spaced(v)) not in line:  # as read: a space between a Latin letter and Chinese
                changed.append(v)
        print(f'{there}: Traditional words of OpenCC\'s {"TW" if script == "taiwan" else "HK"}Phrases written by '
              f'the list into a real text: {len(changed)} of {len(values)} not shown as typed {" ".join(changed)}')
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='what', required=True)
    p = sub.add_parser('parity')
    p.add_argument('--official-zip', help="OpenCC's opencc-v1.4.2-resources.zip")
    p.add_argument('texts', nargs='+')
    s = sub.add_parser('speed')
    s.add_argument('texts', nargs='+')
    w = sub.add_parser('words')
    w.add_argument('texts', nargs='+')
    sub.add_parser('heap', help='(speed runs it)')
    a = ap.parse_args()
    return {'parity': parity, 'speed': speed, 'words': words, 'heap': heap}[a.what](a)


if __name__ == '__main__':
    sys.exit(main())
