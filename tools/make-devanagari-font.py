#!/usr/bin/env python3
"""Make data/fonts/NowCaptionSansDevanagari.ttf, the Devanagari font NowCaption ships for Hindi, from
Noto Sans Devanagari, and the same font as WOFF2 for NowCaption Web.

    pip install fonttools==4.62.1 brotli
    make-devanagari-font.py 'NotoSansDevanagari[wdth,wght].ttf' [TOKENS.txt ...] \
        -o data/fonts/NowCaptionSansDevanagari.ttf [--woff2 web/fonts/nowcaption-devanagari.woff2]

1.2.27's font was made from ofl/notosansdevanagari/NotoSansDevanagari[wdth,wght].ttf of google/fonts
at commit 2bc5d431b584 (version 2.007, SHA-256
14ec4af41f27482216d1c2229f417ff9b1425e1babb014e57d1d40d03229853e).

Many systems install no font with Devanagari at all (Debian 12 and 13 and openSUSE Tumbleweed, tested
in December 2026), and Hindi captions then show as boxes. So NowCaption brings one: Noto Sans
Devanagari (https://github.com/google/fonts/tree/main/ofl/notosansdevanagari, SIL Open Font License
1.1) cut down to the Devanagari blocks (with its digits and the danda), the joiners and the dotted
circle that shaping needs, the rupee sign, every non-Latin character in the given speech models'
tokens.txt, and the space (Pango draws a space in the font of the characters around it). Latin
letters and digits are left out, so English words and numbers stay in the desktop's font. The
conjunct and vowel-sign rules (the layout tables) are kept whole. The weight axis is kept; the width
axis is fixed at normal width. As a modified version it is renamed, as the Chinese and Japanese ones
are. The source font's own date is kept, so the same source gives the same file.
"""
import argparse
import io
import sys
import unicodedata
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

FAMILY = "NowCaption Sans Devanagari"
PS = "NowCaptionSansDevanagari"
SOURCE_FAMILY, SOURCE_PS = "Noto Sans Devanagari", "NotoSansDevanagari"

BLOCKS = ((0x0900, 0x097F),   # Devanagari, with its digits and the danda
          (0x1CD0, 0x1CFF),   # Vedic Extensions
          (0xA8E0, 0xA8FF))   # Devanagari Extended
EXTRA = ("\u200c\u200d"       # zero-width non-joiner and joiner: they choose half forms and conjuncts
         "\u25cc"             # the dotted circle shaping puts under a vowel sign with no letter
         "\u20b9"             # the rupee sign
         " \u00a0")           # Pango draws a space with the font of the characters around it


def characters(token_files):
    chars = set(EXTRA)
    for first, last in BLOCKS:
        chars.update(chr(c) for c in range(first, last + 1))
    for path in token_files:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            token = line.rsplit(" ", 1)[0]
            chars.update(c for c in token if ord(c) > 0x024F)  # past Latin: Latin stays in the desktop's font
    return {c for c in chars if unicodedata.category(c) not in ("Cn", "Cs", "Co") or c in EXTRA}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("tokens", nargs="*")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--woff2", help="also write the same font as WOFF2 (for NowCaption Web)")
    a = ap.parse_args()
    keep = characters(a.tokens)
    font = TTFont(a.source, recalcTimestamp=False)  # the same file every time from the same source
    if "fvar" in font and any(axis.axisTag == "wdth" for axis in font["fvar"].axes):
        narrowed = io.BytesIO()  # written out and read back: the subsetter needs a font as from a file
        instancer.instantiateVariableFont(font, {"wdth": 100}, updateFontNames=False).save(narrowed)
        narrowed.seek(0)
        font = TTFont(narrowed, recalcTimestamp=False)
    options = subset.Options()
    options.layout_features = ["*"]
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    options.notdef_outline = True
    sub = subset.Subsetter(options)
    sub.populate(unicodes=sorted(ord(c) for c in keep))
    sub.subset(font)
    cmap = font.getBestCmap()
    missing = sorted(c for c in keep if ord(c) not in cmap and unicodedata.category(c) != "Cn")
    name = font["name"]
    for rec in name.names:
        text = rec.toUnicode()
        if rec.nameID in (1, 4, 16, 21):
            rec.string = text.replace(SOURCE_FAMILY, FAMILY)
        elif rec.nameID in (6, 20, 25):
            rec.string = text.replace(SOURCE_PS, PS)
        elif rec.nameID == 3:
            rec.string = f"{PS};NowCaption subset of {SOURCE_FAMILY}"
    if "fvar" in font:
        for inst in font["fvar"].instances:
            if inst.postscriptNameID not in (0xFFFF, None):
                rec = name.getName(inst.postscriptNameID, 3, 1, 0x409)
                if rec:
                    name.setName(rec.toUnicode().replace(SOURCE_PS, PS), inst.postscriptNameID, 3, 1, 0x409)
    font.save(a.output)
    size = Path(a.output).stat().st_size
    print(f"{a.output}: {len(cmap)} characters, {size / 1e3:.0f} kB; "
          f"{len(missing)} asked for but not in {SOURCE_FAMILY}: {''.join(missing)}")
    if a.woff2:
        web = TTFont(a.output, recalcTimestamp=False)
        web.flavor = "woff2"
        web.save(a.woff2)
        print(f"{a.woff2}: {Path(a.woff2).stat().st_size / 1e3:.0f} kB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
