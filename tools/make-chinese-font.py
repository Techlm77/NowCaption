#!/usr/bin/env python3
"""Make data/fonts/NowCaptionSansSC.ttf, the Chinese font NowCaption ships, from Noto Sans SC; and with
--traditional, data/fonts/NowCaptionSansTC.ttf, the one for Chinese in Traditional characters, from Noto
Sans TC.

    pip install fonttools==4.62.1
    make-chinese-font.py NotoSansSC[wght].ttf [TOKENS.txt ...] -o data/fonts/NowCaptionSansSC.ttf
    make-chinese-font.py --traditional NotoSansTC[wght].ttf [TOKENS.txt ...] -o data/fonts/NowCaptionSansTC.ttf

1.2.6's font was made from ofl/notosanssc/NotoSansSC[wght].ttf of google/fonts at commit
2894aab31764 (SHA-256 a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da) and the
tokens.txt of nowcaption-zh-v1, giving SHA-256 976232a6b6b30bd363e884a0a07a6f7a514f7a6576f8ecf56e80f523e824b140.
The Traditional one was made from ofl/notosanstc/NotoSansTC[wght].ttf of google/fonts at commit
b950a7257470 (SHA-256 864727d210d54f2537bbe23b3a839436c3992af72de9322af5270897246bd44f), the same
tokens.txt (nowcaption-zh-v2's and v3's are the same file) and OpenCC 1.4.2's tables, giving SHA-256
7acb64d90c36a9ccc2fc767ce96ed462f7c3088ead0fa64f29c5861c184fa46a.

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

The Traditional font is for those who have Chinese written in Taiwan's or Hong Kong's characters
(engine/chinese_script.py): the Simplified font lacks most of them, and draws the ones the two share
in their Simplified shapes. It is Noto Sans TC (https://github.com/google/fonts/tree/main/ofl/notosanstc,
the same licence) cut down to every character OpenCC's tables (src/nowcaption/engine/opencc/) can write
for the characters the Simplified font has (GB2312's and the models'), for Taiwan and for Hong Kong
(their Chinese characters: Latin letters stay in the desktop's font), to Big5's 5,401 common
characters (for words written into the word list), and to the same punctuation, with the space;
renamed NowCaption Sans TC in the same way. Hong Kong's text is drawn in
it too: the characters Hong Kong writes differently are in it, in Taiwan's shapes.
"""
import argparse
import sys
import unicodedata
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

FAMILY = "NowCaption Sans SC"
PS = "NowCaptionSansSC"
SOURCE_FAMILY, SOURCE_PS = "Noto Sans SC", "NotoSansSC"
TRADITIONAL = ("NowCaption Sans TC", "NowCaptionSansTC", "Noto Sans TC", "NotoSansTC")
TABLES = Path(__file__).resolve().parents[1] / "src/nowcaption/engine/opencc"
# The tables of OpenCC's s2twp and s2hkp (engine/chinese_script.py's CONFIGS): the first step's, whose keys
# are Simplified, and the second step's, whose keys are what the first one writes
FIRST_STEP = ("STPhrases", "STPhrases_GeneratedFromRegionalPhrases", "STCharacters")
SECOND_STEP = ("TWPhrases", "TWVariantsPhrases", "TWVariants", "HKPhrases", "HKVariantsPhrases", "HKVariants")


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


def table(name):
    """An OpenCC table's keys and their first values (the ones the converter writes)."""
    for line in (TABLES / f"{name}.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            key, values = line.split("\t")
            yield key, values.split(" ")[0]


def traditional_characters(token_files):
    """What Chinese in Traditional characters needs: what the converter can write for the Simplified
    font's characters, Big5's common characters, and the Simplified font's punctuation."""
    simplified = characters(token_files)
    written = {c for c in simplified if c not in dict(table("STCharacters"))}  # the same in both
    # Their Chinese characters only: a few values have Latin letters (D型肝炎), which stay in the desktop's font
    for name in FIRST_STEP:
        written.update(c for key, value in table(name) if set(key) <= simplified for c in value if ord(c) > 0x2E7F)
    for name in SECOND_STEP:
        written.update(c for _, value in table(name) for c in value if ord(c) > 0x2E7F)
    for hi in range(0xA4, 0xC7):  # Big5's level 1: its 5,401 common characters, A440 to C67E
        for lo in [*range(0x40, 0x7F), *range(0xA1, 0xFF)]:
            if (hi, lo) <= (0xC6, 0x7E):
                try:
                    written.add(bytes([hi, lo]).decode("big5"))
                except UnicodeDecodeError:
                    pass
    written.update("‧")  # Taiwan's middle dot, between the parts of a foreign name
    return {c for c in written if unicodedata.category(c)[0] != "C"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("tokens", nargs="*")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--traditional", action="store_true", help="NowCaption Sans TC from Noto Sans TC")
    a = ap.parse_args()
    family, ps, source_family, source_ps = (TRADITIONAL if a.traditional
                                            else (FAMILY, PS, SOURCE_FAMILY, SOURCE_PS))
    keep = traditional_characters(a.tokens) if a.traditional else characters(a.tokens)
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
            rec.string = text.replace(source_family, family)
        elif rec.nameID in (6, 20, 25):
            rec.string = text.replace(source_ps, ps)
        elif rec.nameID == 3:
            rec.string = f"{ps};NowCaption subset of {source_family}"
    if "fvar" in font:
        for inst in font["fvar"].instances:
            if inst.postscriptNameID not in (0xFFFF, None):
                rec = name.getName(inst.postscriptNameID, 3, 1, 0x409)
                if rec:
                    name.setName(rec.toUnicode().replace(source_ps, ps), inst.postscriptNameID, 3, 1, 0x409)
    font.save(a.output)
    size = Path(a.output).stat().st_size
    print(f"{a.output}: {len(font.getBestCmap())} characters, {size / 1e6:.1f} MB; "
          f"{len(missing)} asked for but not in {source_family}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
