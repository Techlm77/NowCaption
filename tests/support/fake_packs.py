"""Tiny language packs for the tests: a folder or an archive laid out like a real pack (a manifest,
four model files of a few bytes and a README), a catalogue entry for it, and a local web server
to download them from. Nothing here is a real speech model.
"""
import hashlib
import io
import json
import tarfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from nowcaption import engine
from nowcaption.engine.packs import MANIFEST

NAMES = {'fr': ('French', 'Français'), 'de': ('German', 'Deutsch'), 'es': ('Spanish', 'Español'),
         'pl': ('Polish', 'Polski')}


def contents(language, version):
    """The files of a fake pack: name -> bytes."""
    files = {name: f'{name} {language} v{version}\n'.encode() for name in engine.ASR_FILES}
    files['README.txt'] = f'A fake {language} pack, version {version}.\n'.encode()
    return files


def manifest(language, version, files, **extra):
    """A manifest.json for files (name -> bytes), as the real packs have it."""
    m = {'manifest_version': 1, 'id': f'nowcaption-{language}-v{version}', 'language': language,
         'language_name': NAMES.get(language, ('Test',))[0], 'version': version,
         'writes': 'capitals, punctuation and digits', 'licence': 'CC-BY-4.0',
         'files': [{'name': name, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
                   for name, data in files.items()],
         'sources': [{'use': 'Starting model', 'name': 'A starting model', 'licence': 'CC-BY-4.0'},
                     {'use': 'Audio', 'name': 'Some audio', 'licence': 'CC-BY-4.0'},
                     {'use': 'Audio', 'name': 'Some audio', 'licence': 'CC-BY-4.0'}]}
    m.update(extra)
    return json.dumps(m).encode()


def write_pack(base, language='fr', version=4, files=None, **extra):
    """A complete pack folder in base; returns its path."""
    files = contents(language, version) if files is None else files
    folder = Path(base) / f'nowcaption-{language}-v{version}'
    folder.mkdir(parents=True)
    for name, data in files.items():
        (folder / name).write_bytes(data)
    (folder / MANIFEST).write_bytes(manifest(language, version, files, **extra))
    return folder


def archive(language='fr', version=4, files=None, members=None, gz=True, manifest_data=None):
    """A pack's .tar(.gz) as bytes. members: extra TarInfo and data pairs, added at the end."""
    pack_id = f'nowcaption-{language}-v{version}'
    files = contents(language, version) if files is None else files
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode='w:gz' if gz else 'w') as tar:
        top = tarfile.TarInfo(pack_id)
        top.type, top.mode = tarfile.DIRTYPE, 0o755
        tar.addfile(top)
        listed = {**files, MANIFEST: manifest_data or manifest(language, version, files),
                  'SHA256SUMS': b''.join(f'{hashlib.sha256(d).hexdigest()}  {n}\n'.encode()
                                         for n, d in files.items())}
        for name, data in listed.items():
            info = tarfile.TarInfo(f'{pack_id}/{name}')
            info.size, info.mode = len(data), 0o644
            tar.addfile(info, io.BytesIO(data))
        for info, data in members or ():
            tar.addfile(info, io.BytesIO(data) if data is not None else None)
    return out.getvalue()


def offer(data, language='fr', version=4, gz=True, unpacked=None, **change):
    """The catalogue entry for an archive's bytes."""
    pack_id = f'nowcaption-{language}-v{version}'
    name, native = NAMES.get(language, ('Test', 'Test'))
    entry = {'id': pack_id, 'language': language, 'name': name, 'native': native, 'version': version,
             'file': pack_id + ('.tar.gz' if gz else '.tar'), 'bytes': len(data),
             'sha256': hashlib.sha256(data).hexdigest(), 'unpacked_bytes': unpacked or 100_000,
             'wer_youtube': 12.5, 'cpu_cores': 0.08, 'ram_mb': 300, 'licence': 'CC-BY-4.0'}
    entry.update(change)
    return entry


def catalogue(*entries, updated='2026-12-03'):
    """languages.json's bytes."""
    return json.dumps({'catalogue': 1, 'updated': updated, 'packs': list(entries)}).encode()


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Server:
    """A local web server for a folder, on a free port: base is its address, ending in /."""

    def __init__(self, folder, handler=Quiet):
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), partial(handler, directory=str(folder)))
        self.base = f'http://127.0.0.1:{self.httpd.server_address[1]}/'
        self.thread = threading.Thread(target=self.httpd.serve_forever, args=(0.05,), daemon=True)
        self.thread.start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(5)
