#!/usr/bin/env python3
"""Draw the README's language history chart: how many languages NowCaption has, by date.

    make-language-chart.py [--check]

Reads data/language-history/language-history.json (each language's code, name, the date its first
speech model finished training, and the date it was released, that is, could be downloaded in the
app) and writes light.svg and dark.svg beside it, for GitHub's light and dark themes. Two step
lines: released (solid) and finished training (dashed). English is built in, so both start at one.
The same list always gives the same files; --check only says whether the files are up to date.
Uses only the standard library.
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "data" / "language-history"
WIDTH, HEIGHT = 820, 500
LEFT, RIGHT, TOP, BOTTOM = 58, 30, 78, 48
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
THEMES = {
    "light": {"bg": "#ffffff", "text": "#1f2328", "muted": "#59636e", "grid": "#d1d9e0",
              "released": "#d01030", "trained": "#7a1a9c"},
    "dark": {"bg": "#0d1117", "text": "#e6edf3", "muted": "#9198a1", "grid": "#30363d",
             "released": "#ff5470", "trained": "#c47ae6"},
}


def day(text):
    return dt.date.fromisoformat(text)


def steps(dates):
    """[(date, count)] where the count goes up, in date order."""
    out = []
    for i, d in enumerate(sorted(dates), 1):
        if out and out[-1][0] == d:
            out[-1] = (d, i)
        else:
            out.append((d, i))
    return out


def label(names):
    """What a released step is called: its languages, or how many when there are more than two."""
    return " and ".join(names) if len(names) <= 2 else f"+{len(names)} languages"


def draw(languages, theme):
    c = THEMES[theme]
    built_in = min(day(lang["released"]) for lang in languages)
    later = [lang for lang in languages if day(lang["released"]) > built_in]
    first = min(day(lang["trained"]) for lang in later)
    start = dt.date(first.year, first.month, 1)  # the chart opens on the month training began
    last = max(day(lang["released"]) for lang in languages)
    end = last + dt.timedelta(days=4)
    total = len(languages)
    top = (total // 5 + 1) * 5
    plot_w, plot_h = WIDTH - LEFT - RIGHT, HEIGHT - TOP - BOTTOM

    def x(d):
        return LEFT + plot_w * (max(d, start) - start).days / (end - start).days

    def y(n):
        return TOP + plot_h * (1 - n / top)

    def path(dates):
        out, n = [f"M{x(start):.1f},{y(1):.1f}"], 1
        for d, count in steps(dates):
            if d <= start:
                n = count
                out = [f"M{x(start):.1f},{y(n):.1f}"]
                continue
            out.append(f"H{x(d):.1f}V{y(count):.1f}")
            n = count
        out.append(f"H{x(end):.1f}")
        return "".join(out)

    released = [day(lang["released"]) for lang in languages]
    trained = [day(lang["trained"]) if day(lang["released"]) > built_in else built_in for lang in languages]
    e = []
    e.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
             f'viewBox="0 0 {WIDTH} {HEIGHT}" font-family="{FONT}" role="img" aria-labelledby="t d">')
    e.append('<title id="t">NowCaption languages over time</title>')
    e.append(f'<desc id="d">{total} languages by {last:%-d %B %Y}: English built in, and each other '
             f'language shown when its first speech model finished training and when it was released.</desc>')
    e.append(f'<rect width="{WIDTH}" height="{HEIGHT}" rx="8" fill="{c["bg"]}"/>')
    e.append(f'<text x="{LEFT}" y="30" font-size="18" font-weight="600" fill="{c["text"]}">'
             f'NowCaption languages</text>')
    e.append(f'<text x="{LEFT}" y="50" font-size="12" fill="{c["muted"]}">{total} languages by '
             f'{last:%-d %B %Y}, English built in since {built_in:%-d %B %Y}</text>')
    # legend, top right
    lx = WIDTH - RIGHT - 300
    e.append(f'<line x1="{lx}" y1="26" x2="{lx + 22}" y2="26" stroke="{c["released"]}" stroke-width="3"/>')
    e.append(f'<text x="{lx + 28}" y="30" font-size="12" fill="{c["text"]}">Released in the app</text>')
    e.append(f'<line x1="{lx + 150}" y1="26" x2="{lx + 172}" y2="26" stroke="{c["trained"]}" '
             f'stroke-width="2.5" stroke-dasharray="6 4"/>')
    e.append(f'<text x="{lx + 178}" y="30" font-size="12" fill="{c["text"]}">Finished training</text>')
    # grid and axes
    for n in range(0, top + 1, 5):
        e.append(f'<line x1="{LEFT}" y1="{y(n):.1f}" x2="{WIDTH - RIGHT}" y2="{y(n):.1f}" '
                 f'stroke="{c["grid"]}" stroke-width="1"/>')
        e.append(f'<text x="{LEFT - 10}" y="{y(n) + 4:.1f}" font-size="11" text-anchor="end" '
                 f'fill="{c["muted"]}">{n}</text>')
    d = start
    while d <= end:
        if d.day in (1, 15):
            e.append(f'<line x1="{x(d):.1f}" y1="{y(0):.1f}" x2="{x(d):.1f}" y2="{y(0) + 5:.1f}" '
                     f'stroke="{c["grid"]}" stroke-width="1"/>')
            text = f"{d:%-d %b}" if d.day == 1 or d == start else f"{d.day}"
            e.append(f'<text x="{x(d):.1f}" y="{y(0) + 20:.1f}" font-size="11" text-anchor="middle" '
                     f'fill="{c["muted"]}">{text}</text>')
        d += dt.timedelta(days=1)
    # the two lines
    e.append(f'<path d="{path(trained)}" fill="none" stroke="{c["trained"]}" stroke-width="2.5" '
             f'stroke-dasharray="6 4" stroke-linejoin="round"/>')
    e.append(f'<path d="{path(released)}" fill="none" stroke="{c["released"]}" stroke-width="3" '
             f'stroke-linejoin="round"/>')
    # each release: a dot, and what came, to the right of the dot on its new level
    by_day = {}
    for lang in later:
        by_day.setdefault(day(lang["released"]), []).append(lang["name"])
    for d, count in steps(released):
        if d == built_in:
            continue
        e.append(f'<circle cx="{x(d):.1f}" cy="{y(count):.1f}" r="4" fill="{c["released"]}" '
                 f'stroke="{c["bg"]}" stroke-width="1.5"/>')
        e.append(f'<text x="{x(d) - 8:.1f}" y="{y(count) + 4:.1f}" font-size="11" text-anchor="end" '
                 f'fill="{c["text"]}" stroke="{c["bg"]}" stroke-width="4" stroke-linejoin="round" '
                 f'paint-order="stroke">{label(by_day[d])}</text>')  # an outline keeps it clear of the lines
    e.append("</svg>")
    return "\n".join(e) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="only say whether the SVG files are up to date")
    a = ap.parse_args()
    languages = json.loads((HERE / "language-history.json").read_text())["languages"]
    stale = []
    for theme in THEMES:
        out, svg = HERE / f"{theme}.svg", draw(languages, theme)
        if a.check:
            if not out.is_file() or out.read_text() != svg:
                stale.append(out.name)
        else:
            out.write_text(svg)
    if stale:
        print("out of date: " + ", ".join(stale) + " (run tools/make-language-chart.py)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
