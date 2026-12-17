#!/usr/bin/env python3
"""Make data/fonts/NowCaptionSansJP.ttf, the Japanese font NowCaption ships, from Noto Sans JP.

    pip install fonttools==4.62.1
    make-japanese-font.py NotoSansJP[wght].ttf [TOKENS.txt ...] -o data/fonts/NowCaptionSansJP.ttf

1.2.18's font was made from ofl/notosansjp/NotoSansJP[wght].ttf of google/fonts at commit
66a36c8c94b1 (SHA-256 c2f3b4d463500a2ddcd3849cded1fceeb9fd6d1c32e6cbecd568453ba50fc68f) and the
tokens.txt of nowcaption-ja-v1.

The Chinese font NowCaption brings (make-chinese-font.py) lacks a third of the characters Japanese
captions use, ー among them, and draws the kanji it shares with Chinese in their Chinese shapes. So
Japanese captions get their own: Noto Sans JP (https://github.com/google/fonts/tree/main/ofl/notosansjp,
SIL Open Font License 1.1, the same OFL.txt as the Chinese font's) cut down to JIS X 0208 (its kana,
6,355 kanji, symbols and punctuation), every character in the given speech models' tokens.txt,
Japanese punctuation, full-width forms and the space (Pango draws a space in the font of the
characters around it). The weight axis is kept. As a modified version it is renamed, as the
Chinese one is: the licence reserves the name "Source". The source font's own date is kept, so the
same source gives the same file.
"""
import argparse
import sys
import unicodedata
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

FAMILY = "NowCaption Sans JP"
PS = "NowCaptionSansJP"


def characters(token_files):
    chars = set()
    for hi in range(0xA1, 0xFF):  # JIS X 0208 through EUC-JP: rows 1 to 84
        for lo in range(0xA1, 0xFF):
            try:
                chars.add(bytes([hi, lo]).decode("euc_jp"))
            except UnicodeDecodeError:
                pass
    for path in token_files:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            token = line.rsplit(" ", 1)[0]
            chars.update(c for c in token if ord(c) > 0x2E7F)
    chars.update(chr(c) for c in range(0x3000, 0x3100))  # CJK punctuation, hiragana, katakana
    chars.update(chr(c) for c in range(0xFF01, 0xFF5F))  # full-width forms
    chars.update("“”‘’…—・")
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
            rec.string = text.replace("Noto Sans JP", FAMILY)
        elif rec.nameID in (6, 20, 25):
            rec.string = text.replace("NotoSansJP", PS)
        elif rec.nameID == 3:
            rec.string = f"{PS};NowCaption subset of Noto Sans JP"
    if "fvar" in font:
        for inst in font["fvar"].instances:
            if inst.postscriptNameID not in (0xFFFF, None):
                rec = name.getName(inst.postscriptNameID, 3, 1, 0x409)
                if rec:
                    name.setName(rec.toUnicode().replace("NotoSansJP", PS), inst.postscriptNameID, 3, 1, 0x409)
    font.save(a.output)
    size = Path(a.output).stat().st_size
    print(f"{a.output}: {len(font.getBestCmap())} characters, {size / 1e6:.1f} MB; "
          f"{len(missing)} asked for but not in Noto Sans JP: {''.join(missing)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
