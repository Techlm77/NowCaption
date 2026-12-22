#!/usr/bin/env python3
"""Build NowCaption's language-pack release files from finished pack folders.

    make-language-packs.py PACKS_DIR OUT_DIR [--updated YYYY-MM-DD]

For every PACKS_DIR/nowcaption-<lang>-v<N>/ (the newest version per language only; give it the
public copies of the packs, whose README.txt and manifest.json hold only public text) this checks
the pack against its own manifest.json (sizes and SHA-256s), writes a reproducible
OUT_DIR/nowcaption-<lang>-v<N>.tar.gz (one top folder named like the pack, regular files only,
owner 0, mode 0644, fixed times) and then the catalogues the app reads from
https://github.com/Techlm77/NowCaption/releases/download/language-packs/:
OUT_DIR/languages-5.json (format 5, every language: NowCaption 1.2.27 and later),
OUT_DIR/languages-4.json (format 4, for 1.2.18 to 1.2.26: without Hindi, which needs the Devanagari
font that 1.2.27 brings),
OUT_DIR/languages-3.json (format 3, for 1.2.16 and 1.2.17: without Japanese, which needs the
Japanese font that 1.2.18 brings),
OUT_DIR/languages-2.json (format 2, for 1.2.6 to 1.2.15: also without the languages written right to
left, such as Persian, which they would show left-aligned and some word effects back to front) and
OUT_DIR/languages.json (format 1, for 1.2.5: also without the languages written without spaces,
such as Chinese, which 1.2.5 would show as one long word).

A pack whose manifest says its requirements are not all met is refused.
"""
import argparse
import datetime
import gzip
import hashlib
import io
import json
import re
import sys
import tarfile
from pathlib import Path

NATIVE = {
    "cs": "Čeština", "da": "Dansk", "de": "Deutsch", "el": "Ελληνικά", "es": "Español",
    "fi": "Suomi", "fr": "Français", "he": "עברית", "hu": "Magyar", "it": "Italiano",
    "nl": "Nederlands", "pl": "Polski", "pt": "Português", "ro": "Română", "ru": "Русский",
    "sv": "Svenska", "uk": "Українська", "zh": "普通话",
    "hr": "Hrvatski", "sk": "Slovenčina",
    # the next languages (the server's queue), so their packs show their own names too
    "ar": "العربية", "bg": "Български", "ca": "Català", "et": "Eesti", "fa": "فارسی", "hi": "हिन्दी",
    "id": "Bahasa Indonesia", "ja": "日本語", "ko": "한국어", "lt": "Lietuvių", "lv": "Latviešu",
    "nb": "Norsk bokmål", "sl": "Slovenščina", "th": "ไทย", "tr": "Türkçe", "vi": "Tiếng Việt",
}
# The catalogue format a language needs: 2 for those written without spaces (NowCaption 1.2.6),
# 3 for those written right to left (NowCaption 1.2.16), 4 for Japanese (NowCaption 1.2.18 brings a
# Japanese font: a third of the characters it writes are missing from the Chinese one, ー among them).
FORMAT = {"zh": 2, "ar": 3, "fa": 3, "he": 3, "ur": 3, "ja": 4, "hi": 5}
PACK_RE = re.compile(r"^nowcaption-([a-z]{2,3})-v([0-9]+)$")
MTIME = 1764547200  # 2025-12-01 00:00 UTC: fixed, so the same pack always gives the same file


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def check_pack(folder):
    m = json.loads((folder / "manifest.json").read_text())
    if m["id"] != folder.name:
        raise SystemExit(f"{folder.name}: manifest id is {m['id']}")
    if not m.get("requirements", {}).get("all_met"):
        raise SystemExit(f"{folder.name}: requirements not all met, not publishing it")
    names = [f["name"] for f in m["files"]]
    for f in m["files"]:
        p = folder / f["name"]
        if "/" in f["name"] or not p.is_file() or p.is_symlink():
            raise SystemExit(f"{folder.name}: {f['name']} missing or not a plain file")
        if p.stat().st_size != f["bytes"] or sha256(p) != f["sha256"]:
            raise SystemExit(f"{folder.name}: {f['name']} does not match the manifest")
    return m, names + ["manifest.json"] + (["SHA256SUMS"] if (folder / "SHA256SUMS").is_file() else [])


def error_rate(m):
    """The pack's error rate on the held-out YouTube test: words, or characters for a language
    written without spaces."""
    test = m["test"]
    if "cer_youtube" in test:
        return {"cer_youtube": test["cer_youtube"]}
    return {"wer_youtube": test["wer_youtube"]}


def write_tar(folder, names, out):
    with (open(out, "wb") as raw,
          gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, compresslevel=6) as gz,
          tarfile.open(fileobj=gz, mode="w|", format=tarfile.PAX_FORMAT) as tar):
        top = tarfile.TarInfo(folder.name)
        top.type, top.mode, top.mtime = tarfile.DIRTYPE, 0o755, MTIME
        tar.addfile(top)
        for name in sorted(names):
            data = (folder / name).read_bytes()
            info = tarfile.TarInfo(f"{folder.name}/{name}")
            info.size, info.mode, info.mtime = len(data), 0o644, MTIME
            tar.addfile(info, io.BytesIO(data))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("packs", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--updated", default=datetime.date.today().isoformat())
    a = ap.parse_args()
    newest = {}
    for d in a.packs.iterdir():
        m = PACK_RE.match(d.name)
        if d.is_dir() and m:
            lang, ver = m.group(1), int(m.group(2))
            if ver > newest.get(lang, (0, None))[0]:
                newest[lang] = (ver, d)
    a.out.mkdir(parents=True, exist_ok=True)
    packs = []
    for lang, (ver, d) in sorted(newest.items()):
        m, names = check_pack(d)
        tar = a.out / f"{d.name}.tar.gz"
        write_tar(d, names, tar)
        packs.append({
            "id": d.name, "language": lang, "name": m["language_name"], "native": NATIVE.get(lang, m["language_name"]),
            "version": ver, "file": tar.name, "bytes": tar.stat().st_size, "sha256": sha256(tar),
            "unpacked_bytes": sum((d / n).stat().st_size for n in names),
            **error_rate(m), "cpu_cores": m["footprint"]["cpu_cores"],
            "ram_mb": m["footprint"]["ram_mb"], "licence": m["licence"],
        })
        print(f"{d.name}: {tar.stat().st_size / 1e6:.1f} MB", flush=True)
    packs.sort(key=lambda p: p["name"])
    for form, name in ((5, "languages-5.json"), (4, "languages-4.json"), (3, "languages-3.json"),
                       (2, "languages-2.json"), (1, "languages.json")):
        listed = [p for p in packs if FORMAT.get(p["language"], 1) <= form]
        cat = {"catalogue": form, "updated": a.updated, "packs": listed}
        (a.out / name).write_text(json.dumps(cat, ensure_ascii=False, indent=1) + "\n")
        print(f"{name}: {len(listed)} packs")


if __name__ == "__main__":
    sys.exit(main())
