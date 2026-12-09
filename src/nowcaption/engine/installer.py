"""Downloading, checking, installing and removing language packs. This is the only part of NowCaption
that goes online, and only when the user asks: More options' Download, Update and Check for
updates. Nothing is sent but the requests for the list of languages and the pack files; audio
never leaves the computer.

Addresses are always BASE_URL plus a file name from the catalogue, which catalogue.py has checked
against nowcaption-<language>-v<N>.tar(.gz): an address is never taken from the catalogue.
Redirects are followed only to https addresses (GitHub sends release downloads on to another one),
and a download is cut off at the size the catalogue gives. A pack is installed only if
  1. the download's SHA-256 is the one in the catalogue;
  2. the archive holds just one folder, named like the pack, with only regular files in it, each
     named in the pack's manifest (or the manifest itself, or SHA256SUMS), which tarfile's 'data'
     filter extracts into a temporary folder beside the installed packs;
  3. every file has the size and SHA-256 the manifest gives;
and then the folder is renamed into place in one step and the download deleted. Anything else
leaves everything as it was, and raises InstallError with the reason in plain words.

Every function here blocks: the caller runs it on a thread of its own. Depends on catalogue.py and
packs.py.
"""
from __future__ import annotations

import hashlib
import http.client
import logging
import os
import secrets
import shutil
import ssl
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections.abc import Callable
from pathlib import Path

from .. import __version__
from . import catalogue, packs
from .catalogue import Catalogue, CatalogueError, Offer
from .packs import CHECKSUMS, MANIFEST, ManifestError, Pack

LOG = logging.getLogger(__name__)

BASE_URL = 'https://github.com/Techlm77/NowCaption/releases/download/language-packs/'
CATALOGUE_FILE = catalogue.FILE_NAME  # languages-2.json: see catalogue.VERSION
TIMEOUT_S = 30  # seconds without an answer before a download is given up
CHUNK = 256 * 1024
SPARE = 20_000_000  # bytes still free once a pack is installed
LEFTOVERS = ('.install-', '.old-', '.remove-')  # and .nowcaption-*.part: what an interrupted install leaves

Progress = Callable[[str, float], None]  # (stage: 'download' or 'install', fraction done)


class InstallError(Exception):
    """Why a pack was not installed or removed, in plain words. Nothing was changed."""


class Cancelled(InstallError):
    """The user cancelled. Nothing was changed."""


class HttpsRedirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only to an https address."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """Refuse a redirect to anything but https; otherwise as urllib does."""
        if urllib.parse.urlsplit(newurl).scheme != 'https':
            raise urllib.error.HTTPError(newurl, code, 'a redirect away from https was refused', headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


# Where Linux systems keep the certificates of the authorities https trusts. The AppImage's
# OpenSSL comes from Ubuntu and only looks in Ubuntu's place (/usr/lib/ssl), which Arch, Fedora,
# openSUSE and others don't have, so without these every download there would fail.
CA_BUNDLES = (
    '/etc/ssl/certs/ca-certificates.crt',  # Debian, Ubuntu, Mint, Arch, Gentoo, Void, the Flatpak runtime
    '/etc/pki/tls/certs/ca-bundle.crt',  # Fedora, RHEL
    '/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem',  # Fedora, RHEL, CentOS
    '/etc/ssl/ca-bundle.pem',  # openSUSE
    '/var/lib/ca-certificates/ca-bundle.pem',  # openSUSE
    '/etc/ssl/cert.pem',  # Alpine, Arch
)


def tls_context(bundles: tuple[str, ...] = CA_BUNDLES) -> ssl.SSLContext:
    """A verifying https context: OpenSSL's own defaults (and SSL_CERT_FILE / SSL_CERT_DIR), plus
    the system's certificate bundle from the first place in bundles that has one."""
    context = ssl.create_default_context()
    for path in bundles:
        if os.path.isfile(path):
            try:
                context.load_verify_locations(cafile=path)
                break
            except (OSError, ssl.SSLError):
                LOG.warning('Could not read the certificates in %s', path)
    return context


def opener(url: str) -> urllib.request.OpenerDirector:
    """An opener for url with only what downloads need: https that checks certificates (and plain
    http only for an http address, which only tests give), proxies, and redirects to https only."""
    o = urllib.request.OpenerDirector()
    handlers = [urllib.request.ProxyHandler(), urllib.request.HTTPSHandler(context=tls_context()),
                HttpsRedirects(), urllib.request.HTTPDefaultErrorHandler(), urllib.request.HTTPErrorProcessor()]
    if urllib.parse.urlsplit(url).scheme == 'http':
        handlers.append(urllib.request.HTTPHandler())
    for handler in handlers:
        o.add_handler(handler)
    return o


def why(e: BaseException, timeout: float) -> str:
    """What went wrong with a download, in plain words."""
    reason = getattr(e, 'reason', None) if isinstance(e, urllib.error.URLError) else None
    if isinstance(e, urllib.error.HTTPError):
        return 'it was not found' if e.code == 404 else f'the answer was an error ({e.code})'
    if isinstance(e, TimeoutError) or isinstance(reason, TimeoutError):
        return f'there was no answer for {timeout:g} seconds'
    if isinstance(e, ssl.SSLError) or isinstance(reason, ssl.SSLError):
        return 'the secure connection failed'
    if isinstance(e, urllib.error.URLError):
        return 'NowCaption could not connect. Check your internet connection'
    if isinstance(e, (ConnectionError, http.client.HTTPException)):
        return 'the connection was lost'
    return getattr(e, 'strerror', None) or str(e) or type(e).__name__


def _open(url: str, timeout: float):
    request = urllib.request.Request(url, headers={'User-Agent': f'NowCaption/{__version__}'})
    return opener(url).open(request, timeout=timeout)


def fetch_catalogue(base: str = BASE_URL, timeout: float = TIMEOUT_S) -> Catalogue:
    """The live catalogue, which is also kept for the next start. Raises InstallError."""
    try:
        with _open(base + CATALOGUE_FILE, timeout) as response:
            data = response.read(catalogue.MAX_BYTES + 1)
    except (OSError, ValueError, http.client.HTTPException) as e:  # URLError is an OSError
        raise InstallError(f'Could not get the list of languages: {why(e, timeout)}.') from e
    try:
        c = catalogue.parse(data)
    except CatalogueError as e:
        raise InstallError(f'Could not read the list of languages: {e}.') from e
    catalogue.save(data)
    return c


def megabytes(n: int) -> str:
    """'118 MB'."""
    return f'{max(1, round(n / 1e6))} MB'


def clean_leftovers(folder: Path) -> None:
    """Delete what an install that was interrupted (NowCaption quit, the computer stopped) left
    in folder. Only while no install is running."""
    try:
        entries = list(folder.iterdir())
    except OSError:
        return
    for entry in entries:
        name = entry.name
        if name.startswith(LEFTOVERS) or (name.startswith('.nowcaption-') and name.endswith('.part')):
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink(missing_ok=True)


def install(offer: Offer, progress: Progress | None = None, cancelled: Callable[[], bool] = lambda: False,
            folder: Path | None = None, base: str = BASE_URL, timeout: float = TIMEOUT_S) -> Pack:
    """Download, check and install offer's pack into folder (the user's, by default), beside any
    other version of it. progress(stage, fraction) is called as it goes; cancelled() is asked
    between pieces. Returns the installed Pack. Raises Cancelled, or InstallError for anything
    else: either way nothing was changed."""
    progress = progress or (lambda stage, fraction: None)
    folder = Path(folder or packs.user_models_dir())
    try:
        folder.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(folder).free
    except OSError as e:
        raise InstallError(f'Could not make the folder for languages: {e.strerror or e}.') from e
    clean_leftovers(folder)
    need = offer.bytes + offer.unpacked_bytes + SPARE
    if free < need:
        raise InstallError(f'Not enough free space: {offer.name} needs {megabytes(need)}, '
                           f'and {megabytes(free)} is free.')
    part = folder / f'.{offer.file}.part'
    try:
        digest = _download(offer, base + offer.file, part, progress, cancelled, timeout)
        if digest != offer.sha256:
            raise InstallError(f'The {offer.name} download was damaged on the way. Try again.')
        return _unpack(offer, part, folder, progress, cancelled)
    finally:
        part.unlink(missing_ok=True)


def _download(offer, url, part, progress, cancelled, timeout):
    """Stream url into part, at most offer.bytes; returns its SHA-256."""
    size, done, h = offer.bytes, 0, hashlib.sha256()
    failed = f'Could not download {offer.name}'
    try:
        out = open(part, 'wb')  # noqa: SIM115 - closed by the with below, once the download is open
    except OSError as e:
        raise InstallError(f'Could not save the {offer.name} download: {e.strerror or e}.') from e
    with out:
        try:
            response = _open(url, timeout)
        except (OSError, ValueError, http.client.HTTPException) as e:  # URLError is an OSError
            raise InstallError(f'{failed}: {why(e, timeout)}.') from e
        with response:
            length = response.headers.get('Content-Length')
            if length and length.isdigit() and int(length) != size:
                raise InstallError(f'The {offer.name} download is not the size the list of languages gives. '
                                   'Press Check for updates, then try again.')
            progress('download', 0.0)
            while True:
                if cancelled():
                    raise Cancelled('Cancelled.')
                try:
                    chunk = response.read(min(CHUNK, size + 1 - done))
                except (OSError, ValueError, http.client.HTTPException) as e:
                    raise InstallError(f'{failed}: {why(e, timeout)}.') from e
                if not chunk:
                    break
                done += len(chunk)
                if done > size:
                    raise InstallError(f'The {offer.name} download is larger than the list of languages says.')
                h.update(chunk)
                try:
                    out.write(chunk)
                except OSError as e:
                    raise InstallError(f'Could not save the {offer.name} download: {e.strerror or e}.') from e
                progress('download', done / size)
    if done != size:
        raise InstallError(f'The {offer.name} download stopped before the end. Try again.')
    return h.hexdigest()


def members(tar: tarfile.TarFile, pack_id: str) -> dict[str, tarfile.TarInfo]:
    """The archive's files by name, refused unless the archive is one folder named pack_id holding
    only regular files with plain names: no links, devices, other folders, or paths elsewhere."""
    files: dict[str, tarfile.TarInfo] = {}
    for m in tar.getmembers():
        if m.isdir() and m.name.rstrip('/') == pack_id:
            continue
        top, _, name = m.name.partition('/')
        if not m.isreg() or top != pack_id or not packs.FILE_NAME.match(name) or name in files:
            raise InstallError(f'The archive holds something a language pack never has ({m.name[:80]}).')
        files[name] = m
    return files


def _unpack(offer, part, folder, progress, cancelled):
    """Check part's archive, extract it beside the packs and rename it into place."""
    tmp = Path(tempfile.mkdtemp(prefix='.install-', dir=folder))
    try:
        with tarfile.open(part, 'r:*') as tar:
            files = members(tar, offer.id)
            if MANIFEST not in files or files[MANIFEST].size > packs.MAX_MANIFEST:
                raise InstallError(f'The {offer.name} archive has no manifest.')
            manifest = packs.parse_manifest(tar.extractfile(files[MANIFEST]).read(), offer.id)
            listed = {name: size for name, size, _ in manifest['files']}
            unexpected = set(files) - set(listed) - {MANIFEST, CHECKSUMS}
            missing = set(listed) - set(files)
            if unexpected or missing:
                raise InstallError(f'The {offer.name} archive does not match its manifest '
                                   f'({sorted(unexpected or missing)[0]}).')
            if any(files[name].size != size for name, size in listed.items()):
                raise InstallError(f'The {offer.name} archive does not match its manifest.')
            total = sum(m.size for m in files.values())
            if total > offer.unpacked_bytes:
                raise InstallError(f'The {offer.name} archive is larger than the list of languages says.')
            done = 0
            for m in files.values():
                if cancelled():
                    raise Cancelled('Cancelled.')
                if hasattr(tarfile, 'data_filter'):
                    tar.extract(m, tmp, filter='data')
                else:  # Python 3.10 before 3.10.12: members() has already refused all but plain files
                    tar.extract(m, tmp)
                done += m.size
                progress('install', done / max(1, total) / 2)
        unpacked = tmp / offer.id
        checked, to_check = 0, max(1, sum(listed.values()))
        for name, size, digest in manifest['files']:
            path = unpacked / name
            if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
                raise InstallError(f'The {offer.name} archive does not match its manifest ({name}).')
            h = hashlib.sha256()
            with open(path, 'rb') as f:
                while chunk := f.read(1 << 20):
                    if cancelled():
                        raise Cancelled('Cancelled.')
                    h.update(chunk)
                    checked += len(chunk)
                    progress('install', 0.5 + min(1.0, checked / to_check) / 2)
            if h.hexdigest() != digest:
                raise InstallError(f'The {offer.name} archive is damaged ({name}). Try again.')
        progress('install', 1.0)
        final = folder / offer.id
        aside = None
        if final.exists() or final.is_symlink():  # the same version again, to repair it
            aside = folder / f'.old-{offer.id}-{secrets.token_hex(4)}'
            final.rename(aside)
        try:
            unpacked.rename(final)
        except OSError:
            if aside:
                aside.rename(final)
            raise
        if aside:
            shutil.rmtree(aside, ignore_errors=True)
    except (InstallError, ManifestError) as e:
        if isinstance(e, ManifestError):
            raise InstallError(f'The {offer.name} archive is not a language pack: {e}.') from e
        raise
    except (tarfile.TarError, EOFError, zlib.error) as e:
        raise InstallError(f'The {offer.name} archive is damaged. Try again.') from e
    except OSError as e:
        raise InstallError(f'Could not install {offer.name}: {e.strerror or e}.') from e
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    pack = packs.read_pack(final)
    if pack is None:
        raise InstallError(f'{offer.name} was installed but cannot be read.')
    return pack


def remove(pack: Pack) -> None:
    """Delete a pack installed from More options, in one step: its folder is renamed out of the
    way first, so it is either there and whole or gone. Raises InstallError."""
    if not pack.removable:
        raise InstallError(f'{pack.name} came with this copy of NowCaption, so it cannot be removed here.')
    gone = pack.folder.with_name(f'.remove-{pack.id}-{secrets.token_hex(4)}')
    try:
        pack.folder.rename(gone)
    except FileNotFoundError:
        return
    except OSError as e:
        raise InstallError(f'Could not remove {pack.name}: {e.strerror or e}.') from e
    shutil.rmtree(gone, ignore_errors=True)
