"""The list of languages that can be downloaded (languages-5.json, "the catalogue"): each language's
newest pack, its file, size, SHA-256 and test results. A copy comes with NowCaption, so More options
lists the languages without going online; installer.py fetches the live one only when the user
presses Download, Update or Check for updates, and the last one fetched is kept in the cache folder.

Only the file's name is taken from a catalogue, never an address: installer.py adds it to its own
fixed one. No threads, no network. Depends on transcript.py (the cache folder) only.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from .transcript import cache_dir

LOG = logging.getLogger(__name__)

# The catalogue format this NowCaption reads, and the newest it understands. Format 2 (1.2.6) adds
# languages written without spaces (Chinese), which older versions would show as one long word:
# they read format 1's languages.json, which leaves those languages out, and never see this one.
# Format 3 (1.2.16) adds languages written right to left (Persian), which 1.2.6 to 1.2.15 would
# show against the left edge and, with some word effects, back to front: they read languages-2.json.
# Format 4 (1.2.18) adds Japanese, which needs the Japanese font 1.2.18 brings (the Chinese one
# lacks a third of its characters): 1.2.16 and 1.2.17 read languages-3.json.
# Format 5 (1.2.27) adds Hindi, written in Devanagari, which needs the Devanagari font 1.2.27 brings
# (Debian and openSUSE install none, and Hindi would show as boxes): 1.2.18 to 1.2.26 read languages-4.json.
VERSION = 5
FILE_NAME = f'languages-{VERSION}.json'
MAX_BYTES = 256 * 1024
MAX_PACK = 1_000_000_000  # bytes, download or unpacked: packs are about 130 MB
FILE = re.compile(r'^nowcaption-[a-z]{2,3}-v[0-9]+\.tar(\.gz)?$')
LANGUAGE = re.compile(r'^[a-z]{2,3}$')
SHA256 = re.compile(r'^[0-9a-f]{64}$')
BUILT_IN = Path(__file__).with_name('languages.json')


class CatalogueError(ValueError):
    """A catalogue that cannot be used, in plain words."""


@dataclass(frozen=True)
class Offer:
    """One language's newest pack in the catalogue."""
    id: str                  # nowcaption-fr-v4
    language: str            # fr
    name: str                # French
    native: str              # Français
    version: int
    file: str                # nowcaption-fr-v4.tar.gz
    bytes: int               # of the download
    sha256: str              # of the download
    unpacked_bytes: int
    licence: str = ''
    wer_youtube: float | None = None  # word error rate on the held-out YouTube test, %
    cer_youtube: float | None = None  # or character error rate, for a language without spaces
    cpu_cores: float | None = None
    ram_mb: int | None = None

    @property
    def title(self) -> str:
        """'French (Français)', or just the name when it is the same in the language itself."""
        return title(self.name, self.native)


@dataclass(frozen=True)
class Catalogue:
    """A parsed catalogue: when it was made, and the offers, one per language."""
    updated: str
    offers: dict[str, Offer]


def title(name: str, native: str) -> str:
    """A language as More options names it: its English name, then its own in brackets. An English
    name with brackets of its own gives way to the language's own name there: "Chinese (Mandarin)"
    is "Chinese (普通话)", which still fits the Language spoken box."""
    if not native or native == name:
        return name
    if name.endswith(')') and ' (' in name:
        name = name[:name.index(' (')]
    return f'{name} ({native})'


def _number(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _offer(p: object) -> Offer:
    """One entry of the catalogue's packs, checked; raises CatalogueError."""
    if not isinstance(p, dict):
        raise CatalogueError('an entry is not a pack')
    language, version, file = p.get('language'), p.get('version'), p.get('file')
    if not isinstance(language, str) or not LANGUAGE.match(language):
        raise CatalogueError(f'bad language {language!r}')
    if not isinstance(version, int) or isinstance(version, bool) or not 0 < version < 1_000_000:
        raise CatalogueError(f'bad version {version!r}')
    pack_id = f'nowcaption-{language}-v{version}'
    if p.get('id') != pack_id:
        raise CatalogueError(f'id {p.get("id")!r} does not match {pack_id}')
    if not isinstance(file, str) or not FILE.match(file) or file.split('.tar')[0] != pack_id:
        raise CatalogueError(f'bad file name {file!r}')
    sizes = p.get('bytes'), p.get('unpacked_bytes')
    if not all(isinstance(n, int) and not isinstance(n, bool) and 0 < n <= MAX_PACK for n in sizes):
        raise CatalogueError(f'bad size for {pack_id}')
    if not isinstance(p.get('sha256'), str) or not SHA256.match(p['sha256']):
        raise CatalogueError(f'bad SHA-256 for {pack_id}')
    name = ' '.join(p['name'].split())[:60] if isinstance(p.get('name'), str) else ''
    native = ' '.join(p['native'].split())[:60] if isinstance(p.get('native'), str) else ''
    if not name:
        raise CatalogueError(f'no name for {pack_id}')
    ram = _number(p.get('ram_mb'))
    return Offer(pack_id, language, name, native or name, version, file, sizes[0], p['sha256'], sizes[1],
                 licence=p['licence'][:80] if isinstance(p.get('licence'), str) else '',
                 wer_youtube=_number(p.get('wer_youtube')), cer_youtube=_number(p.get('cer_youtube')),
                 cpu_cores=_number(p.get('cpu_cores')),
                 ram_mb=None if ram is None else round(ram))


def parse(data: bytes) -> Catalogue:
    """A catalogue from languages.json's bytes. Raises CatalogueError if it is not one this
    NowCaption can read; a single bad entry is left out (and logged), the others kept."""
    if len(data) > MAX_BYTES:
        raise CatalogueError('it is too large')
    try:
        c = json.loads(data.decode('utf-8'))
    except (UnicodeDecodeError, ValueError) as e:
        raise CatalogueError('it is not a list of languages') from e
    if not isinstance(c, dict) or not isinstance(c.get('packs'), list):
        raise CatalogueError('it is not a list of languages')
    form = c.get('catalogue')
    if not isinstance(form, int) or isinstance(form, bool) or form < 1:
        raise CatalogueError('it is not a list of languages')
    if form > VERSION:
        raise CatalogueError('it needs a newer NowCaption')
    offers: dict[str, Offer] = {}
    for p in c['packs']:
        try:
            offer = _offer(p)
        except CatalogueError as e:
            LOG.warning('Leaving out a language from the list: %s', e)
            continue
        if offer.version > getattr(offers.get(offer.language), 'version', 0):
            offers[offer.language] = offer
    updated = c.get('updated') if isinstance(c.get('updated'), str) else ''
    return Catalogue(updated[:10], offers)


def built_in() -> Catalogue:
    """The copy that comes with NowCaption (empty if it cannot be read, which tests catch)."""
    try:
        return parse(BUILT_IN.read_bytes())
    except (OSError, CatalogueError) as e:
        LOG.warning('The built-in list of languages cannot be read: %s', e)
        return Catalogue('', {})


def cache_file() -> Path:
    """The last catalogue fetched: $XDG_CACHE_HOME/nowcaption/languages-5.json (older versions
    keep theirs in languages-4.json, languages-3.json, languages-2.json or languages.json)."""
    return cache_dir() / FILE_NAME


def save(data: bytes) -> None:
    """Keep a catalogue just fetched (and parsed), for the next start. Best effort."""
    path = cache_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + '.part')
        part.write_bytes(data)
        part.replace(path)
    except OSError as e:
        LOG.warning('Could not keep the list of languages: %s', e)


def current() -> Catalogue:
    """The newest catalogue known without going online: the last one fetched, if it is at least as
    new as the copy that comes with NowCaption, or that copy."""
    copy = built_in()
    try:
        fetched = parse(cache_file().read_bytes()[:MAX_BYTES + 1])
    except FileNotFoundError:
        return copy
    except (OSError, CatalogueError) as e:
        LOG.warning('Ignoring the list of languages kept from last time: %s', e)
        return copy
    return fetched if fetched.updated >= copy.updated else copy
