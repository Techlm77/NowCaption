"""Language packs on this computer. English comes with NowCaption; every other language is a speech
model in a folder of its own, nowcaption-<language>-v<version>/, whose manifest.json says what it
is: its language, version, files and credits. Packs are looked for in $NOWCAPTION_MODELS, next to
the English model and in the user's data folder, where More options installs them (installer.py).

A pack counts as installed only when every file its manifest names is there at the size the
manifest gives. Their SHA-256s are checked once, when the pack is installed, not at every start.
No threads, no network. Depends on models.py only.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path

from .models import ASR_FILES, built_in_dirs

LOG = logging.getLogger(__name__)

ENGLISH = 'en'  # built in: not a pack
MANIFEST = 'manifest.json'
CHECKSUMS = 'SHA256SUMS'  # optional, for checking a pack by hand; not in the manifest's files
PACK_ID = re.compile(r'^nowcaption-([a-z]{2,3})-v([0-9]{1,6})$')
LANGUAGE = re.compile(r'^[a-z]{2,3}$')
FILE_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$')  # a plain name, inside the pack's folder
SHA256 = re.compile(r'^[0-9a-f]{64}$')
MAX_MANIFEST = 256 * 1024
MAX_FILE = 2_000_000_000
LICENCE_NAMES = {'CC-BY-4.0': 'Creative Commons Attribution 4.0 International (CC-BY-4.0)'}


class ManifestError(ValueError):
    """A manifest that is not a NowCaption language pack's, in plain words."""


@dataclass(frozen=True)
class Pack:
    """An installed language pack, as its manifest describes it."""
    id: str                                    # nowcaption-fr-v4, also its folder's name
    language: str                              # fr
    name: str                                  # French
    version: int
    folder: Path
    files: tuple[tuple[str, int, str], ...]    # (name, bytes, sha256) of every file but the manifest
    writes: str = ''                           # what the model writes besides words, e.g. capitals, punctuation
    licence: str = ''
    sources: tuple[tuple[str, str, str], ...] = ()  # (use, name, licence)
    hotwords: str = ''                         # a listed file of words its beam search favours (zh2 on)
    hotwords_score: float | None = None        # the boost per character the pack asks for

    @property
    def cased(self) -> bool:
        """The model writes its own capitals or punctuation, so its words are shown as written.
        Chinese has no capitals: its pack says it writes "full-width punctuation" (1.2.6)."""
        writes = self.writes.lower()
        return 'capital' in writes or 'punctuation' in writes

    @property
    def size(self) -> int:
        """Bytes on disk, about."""
        return sum(size for _, size, _ in self.files)

    @property
    def removable(self) -> bool:
        """Installed from More options, in the user's data folder (not one that came with NowCaption)."""
        return self.folder.parent == user_models_dir()


def user_models_dir() -> Path:
    """$XDG_DATA_HOME/nowcaption/models, where More options installs packs (in the Flatpak,
    ~/.var/app/<app id>/data/nowcaption/models, so it needs no access to other folders)."""
    base = os.environ.get('XDG_DATA_HOME') or os.path.join(os.path.expanduser('~'), '.local', 'share')
    return Path(base) / 'nowcaption' / 'models'


def search_dirs() -> list[Path]:
    """Where packs are looked for, in order: $NOWCAPTION_MODELS, the folders of the models that come
    with NowCaption, then the user's data folder."""
    explicit = os.environ.get('NOWCAPTION_MODELS')
    return ([Path(explicit)] if explicit else []) + [*built_in_dirs(), user_models_dir()]


def _text(value: object, limit: int = 200) -> str:
    """A short single-line string from a manifest, or '' for anything else."""
    return ' '.join(value.split())[:limit] if isinstance(value, str) else ''


def parse_manifest(data: bytes, folder_name: str) -> dict:
    """A pack's manifest.json, checked, as {'id', 'language', 'name', 'version', 'files', 'writes',
    'licence', 'sources'}. folder_name is the folder it is in, which must be its id. Raises
    ManifestError."""
    if len(data) > MAX_MANIFEST:
        raise ManifestError('its manifest is too large')
    try:
        m = json.loads(data.decode('utf-8'))
    except (UnicodeDecodeError, ValueError) as e:
        raise ManifestError(f'its manifest cannot be read ({e})') from e
    if not isinstance(m, dict):
        raise ManifestError('its manifest cannot be read')
    found = PACK_ID.match(m.get('id') if isinstance(m.get('id'), str) else '')
    if not found or m['id'] != folder_name:
        raise ManifestError('its manifest is for another pack')
    language, version = found.group(1), int(found.group(2))
    if m.get('language') != language or m.get('version') != version or isinstance(m.get('version'), bool):
        raise ManifestError('its manifest does not match its name')
    name = _text(m.get('language_name'), 60)
    if not name:
        raise ManifestError('its manifest has no language name')
    files, seen = [], set()
    for f in m.get('files') if isinstance(m.get('files'), list) else ():
        if not isinstance(f, dict):
            raise ManifestError('its manifest lists a file it does not describe')
        file, size, digest = f.get('name'), f.get('bytes'), f.get('sha256')
        if (not isinstance(file, str) or not FILE_NAME.match(file) or file in (MANIFEST, CHECKSUMS)
                or file in seen or not isinstance(size, int) or isinstance(size, bool)
                or not 0 <= size <= MAX_FILE or not isinstance(digest, str) or not SHA256.match(digest)):
            raise ManifestError('its manifest lists a file it does not describe')
        seen.add(file)
        files.append((file, size, digest))
    missing = [file for file in ASR_FILES if file not in seen]
    if missing:
        raise ManifestError(f'its manifest has no {missing[0]}')
    sources = []
    for s in m.get('sources') if isinstance(m.get('sources'), list) else ():
        if isinstance(s, dict):
            source = (_text(s.get('use'), 60), _text(s.get('name')), _text(s.get('licence'), 80))
            if source[1] and source not in sources:  # the same source can be listed for two passes
                sources.append(source)
    return {'id': m['id'], 'language': language, 'name': name, 'version': version, 'files': tuple(files),
            'writes': _text(m.get('writes')), 'licence': _text(m.get('licence'), 80), 'sources': tuple(sources),
            **_decoding(m.get('decoding'), seen)}


def _decoding(d: object, files: set[str]) -> dict:
    """A manifest's "decoding" entry (zh2 on): {"hotwords": a file the manifest lists, so its
    SHA-256 was checked at install, "hotwords_score": 0 < number <= 10}. Anything else in it, or
    a bad entry, is ignored: it is a hint for the beam search, and the pack works without it
    (NowCaption 1.2.6 and older ignore the whole entry and the file)."""
    if not isinstance(d, dict) or d.get('hotwords') not in files:
        return {}
    score = d.get('hotwords_score')
    ok = isinstance(score, (int, float)) and not isinstance(score, bool) and 0 < score <= 10
    return {'hotwords': d['hotwords'], 'hotwords_score': float(score) if ok else None}


def read_pack(folder: Path) -> Pack | None:
    """The pack in folder, or None if it is not a complete pack: no readable manifest, or a file
    the manifest names missing or of another size (a download cut off, or a file deleted)."""
    folder = Path(folder)
    try:
        m = parse_manifest((folder / MANIFEST).read_bytes()[:MAX_MANIFEST + 1], folder.name)
    except FileNotFoundError:
        return None
    except (OSError, ManifestError) as e:
        LOG.warning('Ignoring the language pack in %s: %s', folder, e)
        return None
    for name, size, _ in m['files']:
        path = folder / name
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
                return None
        except OSError:
            return None
    return Pack(folder=folder, **m)


def all_packs() -> list[Pack]:
    """Every complete pack found, in the order of search_dirs()."""
    found = []
    for base in search_dirs():
        try:
            folders = sorted(p for p in base.iterdir() if PACK_ID.match(p.name) and p.is_dir())
        except OSError:  # no such folder
            continue
        found += [pack for pack in map(read_pack, folders) if pack]
    return found


def installed_packs() -> dict[str, Pack]:
    """The newest complete pack of each language (its code -> Pack); of two with the same
    version, the one found first."""
    newest = {}
    for pack in all_packs():
        if pack.language != ENGLISH and pack.version > getattr(newest.get(pack.language), 'version', -1):
            newest[pack.language] = pack
    return newest


def find_pack(language: str) -> Pack | None:
    """The newest complete pack of a language, or None (also for English, which is not a pack)."""
    return installed_packs().get(language)


def credit(pack: Pack) -> tuple[str, str]:
    """What the About window says of a pack: (who made it, its licence and sources)."""
    starts = [name for use, name, _ in pack.sources if use.lower() in ('starting model', 'starting point')]
    by = f'Trained by NowCaption from {starts[0]}' if starts else 'Trained by NowCaption'
    licence = LICENCE_NAMES.get(pack.licence, pack.licence or 'See the pack\'s README.txt')
    uses: dict[str, list[str]] = {}
    for use, name, terms in pack.sources:
        uses.setdefault(use or 'Source', []).append(f'{name} ({terms})' if terms else name)
    sources = '; '.join(f'{use}: {", ".join(names)}' for use, names in uses.items())
    return by, f'{licence}. Version {pack.version}.' + (f' Sources: {sources}.' if sources else '')
