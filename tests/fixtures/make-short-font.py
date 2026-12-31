#!/usr/bin/env python3
"""Make tests/fixtures/ShortLatin.ttf, the font of tests/ui/test_vietnamese_captions.py.

    pip install fonttools==4.69.1
    make-short-font.py -o ShortLatin.ttf

It stands in for Ubuntu's font (Linux Mint has it too), whatever fonts the computer running the tests has:

- its rows are short: any other font's are taller;
- it has the letters of English and Western Europe, but not Vietnamese's, except the ones below. Pango
  borrows the others from another font, so a caption row with ả or ợ in it is taller than one without;
- its Ỗ, Ễ and Ẫ reach well above a row and its ỵ well below, as Ubuntu's do when Pango puts their
  marks on by itself (Ubuntu 26.04).

Every letter is a box, narrower for some letters than for others, with a box for each mark. Drawn for
NowCaption, so it has NowCaption's own licence. The same script gives the same file.
"""
import argparse
import unicodedata

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

FAMILY, PS = "ShortLatin", "ShortLatin-Regular"
UNITS, ASCENT, DESCENT = 1000, 760, 200  # a row 0.96 of the text size tall
CAPITAL, SMALL, TAIL = 620, 460, -190
OWN = "ỖỄẪỵ"  # the only letters of Vietnamese's own
DATE = 3_880_000_000  # seconds since 1904, fixed, so the file stays the same


def boxes(char):
    """The boxes (left, bottom, right, top) of a character, and its width."""
    marks = unicodedata.normalize("NFD", char)
    base, marks = marks[0], marks[1:]
    if base == " ":
        return [], 260
    if not base.isalnum():  # punctuation: a small box
        return [(60, 0, 180, 120)], 240
    width = 300 + 40 * (ord(base) % 7)
    top = CAPITAL if base.isupper() or base.isdigit() or base in "bdfhklt" else SMALL
    found = [(50, TAIL if base in "gjpqyQ" else 0, width - 50, top)]
    rise = 130
    for mark in marks:
        if unicodedata.combining(mark) < 220:  # attached, such as the tail of ç
            found.append((width // 2 - 40, -160, width // 2 + 40, -30))
        elif unicodedata.combining(mark) == 220:  # below: the dot of ỵ, under its tail
            found.append((width // 2 - 40, TAIL - 130, width // 2 + 40, TAIL - 40))
        else:  # above; the second one, over the first, is the one that leaves the row
            top, rise = top + rise, 310
            found.append((70, top - 80, width - 70, top))
    return found, width


def glyph(rectangles):
    pen = TTGlyphPen(None)
    for left, bottom, right, top in rectangles:
        pen.moveTo((left, bottom))
        for point in ((left, top), (right, top), (right, bottom)):
            pen.lineTo(point)
        pen.closePath()
    return pen.glyph()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("-o", "--out", required=True)
    args = ap.parse_args()
    chars = [chr(c) for c in (*range(0x20, 0x7F), *range(0xA0, 0x100), *map(ord, sorted(OWN)))]
    names = {ord(c): f"uni{ord(c):04X}" for c in chars}
    drawn = {names[ord(c)]: boxes(c) for c in chars}
    drawn[".notdef"] = [(50, 0, 350, CAPITAL)], 400
    fb = FontBuilder(UNITS, isTTF=True)
    fb.setupGlyphOrder([".notdef", *names.values()])
    fb.setupCharacterMap(names)
    fb.setupGlyf({name: glyph(found) for name, (found, _) in drawn.items()})
    glyf = fb.font["glyf"]
    fb.setupHorizontalMetrics({name: (width, glyf[name].xMin if found else 0)
                               for name, (found, width) in drawn.items()})
    fb.setupHorizontalHeader(ascent=ASCENT, descent=-DESCENT)
    fb.setupNameTable({"familyName": FAMILY, "styleName": "Regular", "psName": PS, "fullName": FAMILY,
                       "uniqueFontIdentifier": f"{PS} 1.0", "version": "Version 1.0",
                       "copyright": "Part of NowCaption, for its tests"})
    fb.setupOS2(sTypoAscender=ASCENT, sTypoDescender=-DESCENT, sTypoLineGap=0, usWinAscent=ASCENT,
                usWinDescent=DESCENT, sxHeight=SMALL, sCapHeight=CAPITAL, fsSelection=0x40)  # Regular
    fb.setupPost(keepGlyphNames=False)
    fb.font["head"].created = fb.font["head"].modified = DATE
    fb.font.recalcTimestamp = False
    fb.save(args.out)


if __name__ == "__main__":
    main()
