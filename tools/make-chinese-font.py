#!/usr/bin/env python3
"""Make data/fonts/NowCaptionSansSC.ttf, the Chinese font NowCaption ships, from Noto Sans SC.

    pip install fonttools==4.62.1
    make-chinese-font.py NotoSansSC[wght].ttf [TOKENS.txt ...] -o data/fonts/NowCaptionSansSC.ttf

1.2.6's font was made from ofl/notosanssc/NotoSansSC[wght].ttf of google/fonts at commit
2894aab31764 (SHA-256 a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da) and the
tokens.txt of nowcaption-zh-v1, giving SHA-256 976232a6b6b30bd363e884a0a07a6f7a514f7a6576f8ecf56e80f523e824b140.

Many systems have no font with Chinese characters until one is installed, and then Chinese captions
show as boxes; and the fonts systems do have differ: Korean or Traditional Chinese forms, a full stop
in the middle of the line, rows of other heights. NowCaption brings this one and puts it first for
Chinese captions, so they look the same everywhere. It is Noto Sans SC
(https://github.com/google/fonts/tree/main/ofl/notosanssc, SIL Open Font License 1.1, see OFL.txt
next to it) cut down to the characters Chinese captions need: GB2312 (its 6,763 common Simplified
Chinese characters, with its symbols and punctuation), every character in the given speech models'
tokens.txt, Chinese punctuation, and the space (Pango draws a space in the font of the characters
around it, and without one it counted as a character no font has). The weight axis is kept
(captions use weight 500, headings bold). As a modified version it is renamed: the licence reserves the name
"Source", and a font with Noto Sans SC's own name but fewer characters would confuse a system that
has the full one. The source font's own date is kept, so the same source gives the same file.
"""
import argparse
import sys
import unicodedata
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

FAMILY = "NowCaption Sans SC"
PS = "NowCaptionSansSC"


def characters(token_files):
    chars = set()
    for hi in range(0xA1, 0xF8):  # GB2312: its symbols and punctuation, then levels 1 and 2
        for lo in range(0xA1, 0xFF):
            try:
                chars.add(bytes([hi, lo]).decode("gb2312"))
            except UnicodeDecodeError:
                pass
    for path in token_files:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            token = line.rsplit(" ", 1)[0]
            chars.update(c for c in token if ord(c) > 0x2E7F)
    chars.update(chr(c) for c in range(0x3000, 0x3040))  # CJK symbols and punctuation
    chars.update(chr(c) for c in range(0xFF01, 0xFF5F))  # full-width forms
    chars.update("“”‘’…—·")
    chars.update(" \u00a0")  # Pango draws a space with the font of the characters around it
    return {c for c in chars if unicodedata.category(c)[0] != "C"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("tokens", nargs="*")
    ap.add_argument("-o", "--output", required=True)
    a = ap.parse_args()
    keep = characters(a.tokens)
    font = TTFont(a.source, recalcTimestamp=False)  # the same file every time from the same source
    options = subset.Options()
    options.layout_features = ["*"]
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    options.notdef_outline = True
    sub = subset.Subsetter(options)
    sub.populate(unicodes=sorted(ord(c) for c in keep))
    sub.subset(font)
    missing = sorted(c for c in keep if ord(c) not in font.getBestCmap())
    name = font["name"]
    for rec in name.names:
        text = rec.toUnicode()
        if rec.nameID in (1, 4, 16, 21):
            rec.string = text.replace("Noto Sans SC", FAMILY)
        elif rec.nameID in (6, 20, 25):
            rec.string = text.replace("NotoSansSC", PS)
        elif rec.nameID == 3:
            rec.string = f"{PS};NowCaption subset of Noto Sans SC"
    if "fvar" in font:
        for inst in font["fvar"].instances:
            if inst.postscriptNameID not in (0xFFFF, None):
                rec = name.getName(inst.postscriptNameID, 3, 1, 0x409)
                if rec:
                    name.setName(rec.toUnicode().replace("NotoSansSC", PS), inst.postscriptNameID, 3, 1, 0x409)
    font.save(a.output)
    size = Path(a.output).stat().st_size
    print(f"{a.output}: {len(font.getBestCmap())} characters, {size / 1e6:.1f} MB; "
          f"{len(missing)} asked for but not in Noto Sans SC")
    return 0


if __name__ == "__main__":
    sys.exit(main())
