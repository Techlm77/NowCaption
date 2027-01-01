"""The transcript as subtitles, SubRip (.srt) and WebVTT (.vtt), timed from when each line was
spoken. The rules are NowCaption Web's (web/js/subtitles.js), so both save the same files from the
same lines. Only the format and the timing: control/saving.py asks for the lines and writes the
file. Uses words only.

A line becomes one cue, or several where it is long: at most 2 rows of about 42 characters (Chinese
16, as subtitles for Chinese are made: by characters, two columns each, no spaces added). Rows and
cues break where the text does (after a full stop, then a comma) when that keeps them about even,
else between words. A cue starts when its line started (a long line's later cues part-way, at the
pace it was spoken) and ends when the next one starts: at most 7 s on screen, at least 1 s, and
never over the next one (which then waits). The last cue stays for as long as it takes to read.

While two apps are captioned (lanes.py; the desktop app only), each cue says whose words it has, a
long line's later cues too, in front of them ("Discord: Hang on."). WebVTT has a tag for the voice as
well ("<v Discord>Discord: Hang on.</v>"), which players don't show.
"""
from __future__ import annotations

import functools
import math
import re
import time
from collections.abc import Iterable
from typing import NamedTuple

from ..words import CJK, has_cjk, tagged, untagged

# two columns wide: Chinese characters, their marks (、。「」) and full-width forms (，！？)
WIDE = re.compile(f'[{CJK}\u3000-\u303f\uff01-\uff60\uffe0-\uffe6]')
# the text's words: each Chinese character a word of its own, anything else up to a space
TOKEN = re.compile(rf'(\s*)([{CJK}]|[^\s{CJK}]+)')
# marks that stay with the word before ("好。", French "Bonjour !") and after ("「你", "« Oui")
CLOSES = re.compile('[.,!?;:%)\\]}…’”»、。，．！？：；）］｝〉》」』】〕〗〙〛〞〟،؛؟।॥]')
OPENS = re.compile('[(\\[{‘“«¿¡（［｛〈《「『【〔〖〘〚〝]+')
SENTENCE_END = re.compile('[.?!…。？！؟।॥][\'"’”»」』）)]*\\Z')
CLAUSE_END = re.compile('[,;:，；：、—–،؛][\'"’”»」』）)]*\\Z')


class Kind(NamedTuple):
    """How a language's subtitles are laid out: cols, columns a row (2 rows a cue; a Chinese
    character is two columns); speak, columns a second as people speak (a long line's later cues
    start at this pace); read, columns a second as people read (how long the last cue stays)."""
    cols: int
    speak: float
    read: float


LATIN = Kind(cols=42, speak=15, read=15)
CHINESE = Kind(cols=32, speak=9, read=14)
# Japanese says more characters a second (5.6 on its YouTube test, Chinese 4.7), so a long line's
# later cues come at its own pace. A line with kana is Japanese; Chinese has none.
JAPANESE = Kind(cols=32, speak=11, read=14)
KANA = re.compile('[\u3041-\u30ff]')
MIN_MS, MAX_MS = 1000, 7000  # how long a cue is on screen
# A line's time is when its first words showed, about half a second after they were spoken (as in
# NowCaption Web, which measured 0.4 to 0.8 s): its cues start this much earlier.
LEAD_S = 0.5
# What a cut costs: each cue CUE (as few as can be, before anything else); a row or cue short of
# full, by its share left empty, squared (about even rows and cues); a break between words
# ROW_BREAK or CUE_BREAK, a third of that after a comma, nothing after a sentence.
CUE, ROW_BREAK, CUE_BREAK = 1000, 30, 60


class Cue(NamedTuple):
    """One subtitle: start and end in whole milliseconds from when the times count, its 1 or 2 rows
    of text, and while two apps are captioned, the name of the one whose words they are."""
    start: int
    end: int
    rows: list[str]
    name: str = ''


class Words(NamedTuple):
    """A line's words with running totals, so a row's width is a subtraction: widths[k], the
    widths of the first k words; gaps[k], how many of them have a space before them; ends[k], what
    a break after word k-1 costs (1, a third after a comma, 0 after a sentence)."""
    units: list[tuple[str, str]]  # (text, gap): gap ' ' where a space came before it, '' where none did
    widths: list[int]
    gaps: list[int]
    ends: list[float]


def width(text: str) -> int:
    """How many columns text takes: two for a Chinese character or full-width mark, one for the rest."""
    return len(text) + len(WIDE.findall(text))


def clean(text: str | None) -> str:
    """The text with each run of spaces and line breaks made one space, and none at either end."""
    return ' '.join((text or '').split())


def round_ms(ms: float) -> int:
    """Rounded to a whole millisecond, halves up, as NowCaption Web's Math.round does."""
    return math.floor(ms + 0.5)


def slack(w: float, cols: int) -> float:
    """What a row or cue this wide costs for the room it leaves empty."""
    return 100 * ((cols - min(w, cols)) / cols) ** 2


@functools.cache
def slacks(cols: int) -> tuple[float, ...]:
    """slack(w, cols) for every w up to cols, looked up rather than worked out again: a long
    session's subtitles try every way to cut each line."""
    return tuple(slack(w, cols) for w in range(cols + 1))


def words(text: str) -> Words:
    """A line's text as words, a mark kept with the word it belongs to (see Words)."""
    units = []
    for m in TOKEN.finditer(text):
        gap, word = (' ' if m.group(1) else ''), m.group(2)
        if units and (CLOSES.match(word) or OPENS.fullmatch(units[-1][0])):
            units[-1] = (units[-1][0] + gap + word, units[-1][1])
            continue
        units.append((word, gap))
    widths, gaps, ends = [0], [0], [0.0]
    for word, gap in units:
        widths.append(widths[-1] + width(word))
        gaps.append(gaps[-1] + (1 if gap else 0))
        ends.append(0.0 if SENTENCE_END.search(word) else 1 / 3 if CLAUSE_END.search(word) else 1.0)
    return Words(units, widths, gaps, ends)


def span(t: Words, a: int, b: int) -> int:
    """The width of words a..b-1 on one row: theirs, and a column for each space between them."""
    return t.widths[b] - t.widths[a] + t.gaps[b] - t.gaps[a + 1]


def row_text(t: Words, a: int, b: int) -> str:
    """Words a..b-1 as one row."""
    return ''.join((t.units[k][1] if k > a else '') + t.units[k][0] for k in range(a, b))


def row_limits(t: Words, cols: int, front: int = 0) -> tuple[list[int], list[int]]:
    """Where a cue's second row can start, so that both rows fit (a word wider than a row fits a row
    of its own): first[b], the earliest for a row that ends before word b; last[a], the latest after
    a row that starts at word a, and after a name front columns wide. Worked out once a line, not for
    every way of cutting it."""
    n = len(t.units)
    first, last = [0] * (n + 1), [0] * n
    m = 0
    for b in range(1, n + 1):  # a row ending later starts no earlier
        while m < b - 1 and span(t, m, b) > cols:
            m += 1
        first[b] = m
    m = 1
    for a in range(n):  # nor does a row starting later end earlier
        m = max(m, a + 1)
        while m < n and front + span(t, a, m + 1) <= cols:
            m += 1
        last[a] = m
    return first, last


def layout(t: Words, a: int, b: int, cols: int, limits: tuple[list[int], list[int]],
           front: int = 0) -> tuple[list[tuple[int, int]], float, int] | None:
    """Words a..b-1 as one row, or two about even ones broken after a mark where that keeps them
    even (a word wider than a row has one to itself): (rows, cost, width), or None if they do not
    fit. limits: the line's row_limits; front: the columns of a name in front of the first row."""
    w = front + span(t, a, b)
    if w <= cols or b - a == 1:
        return [(a, b)], 0, w
    widths, gaps, ends, room = t.widths, t.gaps, t.ends, slacks(cols)
    first, last = limits
    best = None
    for m in range(max(a + 1, first[b]), min(b - 1, last[a]) + 1):  # the second row starts at word m
        w1 = front + widths[m] - widths[a] + gaps[m] - gaps[a + 1]  # span(t, a, m): the loop every cut runs
        w2 = widths[b] - widths[m] + gaps[b] - gaps[m + 1]
        cost = (room[w1] if w1 < cols else 0.0) + (room[w2] if w2 < cols else 0.0) + ROW_BREAK * ends[m]
        if best is None or cost < best[1]:
            best = ([(a, m), (m, b)], cost, w)
    return best


def split(text: str, cols: int = LATIN.cols, front: int = 0) -> list[tuple[list[str], int]]:
    """A line's text as cues' rows, each (rows, width): the cheapest cut (see CUE), found by
    working out the cheapest for each count of its first words in turn. front: the columns to leave in
    each cue's first row for a name, which the width counts too."""
    t = words(clean(text))
    n = len(t.units)
    if not n:
        return []
    best, start, lays = [0.0] + [math.inf] * n, [0] * (n + 1), [None] * (n + 1)
    cue_room, limits = slacks(2 * cols), row_limits(t, cols, front)
    for k in range(1, n + 1):
        for a in range(k - 1, -1, -1):
            lay = layout(t, a, k, cols, limits, front)
            if lay is None:
                break  # more words only make it wider
            cost = best[a] + CUE + lay[1] + cue_room[min(lay[2], 2 * cols)] + (CUE_BREAK * t.ends[a] if a else 0)
            if cost < best[k]:
                best[k], start[k], lays[k] = cost, a, lay
    out, k = [], n
    while k > 0:
        rows, _, w = lays[k]
        out.append(([row_text(t, a, b) for a, b in rows], w))
        k = start[k]
    return out[::-1]


def cues(lines: list[tuple[float, str]], origin: float | None = None, lead: float = 0.0,
         names: Iterable[str] = ()) -> list[Cue]:
    """lines: (time, text), time in seconds since the epoch when the line began; origin: the time
    the cues count from (when captions started: by default the first line's); lead: seconds to
    start every cue earlier (the time a word takes to show). Gives the cues, in order and apart.
    Lines are put in time order (those with the same time in the order given); lines with no
    text or no time are left out. names: what the two apps captioned were called; a line with one of
    them in front gives cues that each have it as their name, not in their text, with room left for it
    in front of their first row (see named_rows)."""
    items = sorted((1000 * float(t), n, clean(text)) for n, (t, text) in enumerate(lines or [])
                   if t is not None and math.isfinite(float(t)) and clean(text))
    if not items:
        return []
    zero = 1000 * origin if origin is not None and math.isfinite(origin) and origin > 0 else items[0][0]

    def at(ms):
        return max(0.0, ms - zero - 1000 * lead)

    names = [clean(name) for name in names]
    planned = []  # (start, rows, how long it takes to read, name)
    for n, (ms, _, line) in enumerate(items):
        name, text = untagged(line, names)
        kind = (JAPANESE if KANA.search(text) else CHINESE) if has_cjk(text) else LATIN
        front = width(f'{name}: ') if name else 0  # it takes time to read, but none to say
        parts = split(text, kind.cols, front)
        total = sum(w - front for _, w in parts) or 1
        begin = at(ms)
        after = at(items[n + 1][0]) if n + 1 < len(items) else math.inf
        spoken = max(0.0, min(after - begin, 1000 * total / kind.speak))  # a long line's later cues part-way
        before = 0
        for rows, w in parts:
            planned.append((begin + spoken * before / total, rows,
                            min(MAX_MS, max(MIN_MS, 1000 + 1000 * w / kind.read)), name))
            before += w - front
    out, free = [], 0  # free: where the cue before ends; nothing starts before it
    for k, (begin, rows, read, name) in enumerate(planned):
        start = max(round_ms(begin), free)
        after = round_ms(planned[k + 1][0]) if k + 1 < len(planned) else None  # the next cue's start
        end = start + round_ms(read) if after is None else min(after, start + MAX_MS)
        end = max(end, start + MIN_MS)
        out.append(Cue(start, end, rows, name))
        free = end
    return out


def timestamp(ms: float, mark: str) -> str:
    """A cue's time as the files write it: 3723004 ms is 01:02:03,004 (SubRip, mark ',') or
    01:02:03.004 (WebVTT, mark '.')."""
    ms = max(0, round_ms(ms))
    return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{mark}{ms % 1000:03d}'


def named_rows(cue: Cue) -> list[str]:
    """A cue's rows as they show, with an app's name in front of its words, as in the transcript."""
    return tagged(cue.name, '\n'.join(cue.rows)).split('\n') if cue.name else cue.rows


def srt(cue_list: list[Cue]) -> str:
    """SubRip: numbered cues, blank lines between, and Windows line ends, which every player reads.
    No row may hold '-->', which would start a cue: an arrow takes its place."""
    return '\r\n'.join('\r\n'.join([str(i), f'{timestamp(c.start, ",")} --> {timestamp(c.end, ",")}',
                                    *(row.replace('-->', '→') for row in named_rows(c))]) + '\r\n'
                       for i, c in enumerate(cue_list, 1))


def vtt(cue_list: list[Cue], note: str = '') -> str:
    """WebVTT: the same, with the text's <, > and & written as the format needs; note: a comment at
    the top, on one line and without '-->', which the format does not allow there. An app's name is
    also the voice its words are in (<v Discord>), for styling: browsers and most players never show
    a voice, so the name is in the text too."""
    def escaped(row):
        return row.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

    def text(c):
        said = '\n'.join(map(escaped, named_rows(c)))
        return f'<v {escaped(c.name)}>{said}</v>' if c.name else said
    out = 'WEBVTT\n\n'
    if note:
        out += 'NOTE ' + clean(note).replace('-->', '→') + '\n\n'
    return out + '\n'.join('\n'.join([str(i), f'{timestamp(c.start, ".")} --> {timestamp(c.end, ".")}',
                                      text(c)]) + '\n'
                           for i, c in enumerate(cue_list, 1))


def subtitle_file(kind: str, lines: list[tuple[float, str]], origin: float, note: str = '',
                  names: Iterable[str] = ()) -> str:
    """lines as the text of a SubRip (kind 'srt') or WebVTT ('vtt') file, timed from origin and
    LEAD_S earlier, or '' when there is nothing to show. The SubRip text starts with a byte order
    mark, so players read it as UTF-8 (NowCaption Web's does too); note goes in a WebVTT file only.
    names: what the two apps captioned were called, if two were (see cues)."""
    found = cues(lines, origin=origin, lead=LEAD_S, names=names)
    if not found:
        return ''
    return vtt(found, note) if kind == 'vtt' else '\ufeff' + srt(found)


def times_note(origin: float, cleared: bool = False) -> str:
    """What the times of a session's subtitles count from, for the top of a WebVTT file."""
    when = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(origin))
    return f'NowCaption. Times count from {when}, when this session {"was cleared" if cleared else "started"}.'


STAMPED = re.compile(r'\[(\d\d):(\d\d):(\d\d)\] ?')


def kept_lines(text: str, started: float) -> list[tuple[float, str]]:
    """A kept session's lines, as its history file holds them ('[HH:MM:SS] text', see
    TranscriptStore), as (time, text) for cues().

    The file has each line's time to the second only, in local time, and the session's date only
    in its name (started). So each line is put in the middle of its second, which is never more
    than half a second out, on the day that keeps the lines in order: a time more than 12 hours
    before the line before it is on the next day (a session that ran past midnight). A gap of a
    whole day or more between two lines cannot be seen this way. A line without a time (NowCaption
    writes none, but the file is the user's to edit) is given the time of the line before it, or
    the session's start."""
    day = time.localtime(started)
    days, last, out = 0, started, []
    for line in text.splitlines():
        stamp = STAMPED.match(line)
        if not stamp:
            if line.strip():
                out.append((last, line))
            continue
        hour, minute, second = map(int, stamp.groups())
        when = local_time(day, days, hour, minute, second) + 0.5
        if when < last - 12 * 3600:
            days += 1
            when = local_time(day, days, hour, minute, second) + 0.5
        last = when
        out.append((when, line[stamp.end():]))
    return out


def local_time(day: time.struct_time, days: int, hour: int, minute: int, second: int) -> float:
    """Seconds since the epoch at this local time of the day that is `days` after day."""
    return time.mktime((day.tm_year, day.tm_mon, day.tm_mday + days, hour, minute, second, 0, 0, -1))
