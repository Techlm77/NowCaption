#!/usr/bin/env python3
"""The pacman package (packaging/arch, built and published by .github/workflows/arch-repo.yml):
the PKGBUILD downloads the same models and sherpa-onnx as the Flatpak, has sherpa-onnx's binding
for each Python it names, pins its own files, installs where the app looks, and its launcher
gives the app its own sherpa-onnx; the install commands in docs/INSTALL.md are the published ones
and trust the key in packaging/arch/nowcaption.asc.

The PKGBUILD is read with bash, as makepkg reads it. No network, models, GTK or gpg needed.
"""
import base64
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine

ROOT = Path(__file__).resolve().parents[2]  # the repository
ARCH = ROOT / 'packaging/arch'
MANIFEST = ROOT / 'io.github.Techlm77.NowCaption.yml'
VARIABLES = ('pkgver', 'source', 'sha256sums', 'source_x86_64', 'sha256sums_x86_64', 'noextract',
             '_wheels', '_pythons', '_sherpa', 'depends', 'arch', 'license')


def pkgbuild():
    """The PKGBUILD's variables for x86_64, each as a list of strings."""
    script = 'CARCH=x86_64; source PKGBUILD; ' + ''.join(
        f'printf "%s\\0" {name}; printf "%s\\1" "${{{name}[@]}}"; printf "\\0"; ' for name in VARIABLES)
    out = subprocess.run(['bash', '-c', script], cwd=ARCH, capture_output=True, text=True, check=True).stdout
    fields = out.split('\0')
    return {fields[i]: [v for v in fields[i + 1].split('\1') if v] for i in range(0, len(fields) - 1, 2)}


def manifest_sha(url):
    """The sha256 the Flatpak manifest gives a URL."""
    m = re.search(re.escape(f'url: {url}') + r'\n\s+sha256: ([0-9a-f]{64})', MANIFEST.read_text())
    return m and m.group(1)


def key_fingerprint(armored):
    """An OpenPGP v4 key's fingerprint: SHA-1 of its first (public key) packet, as RFC 4880 12.2 says."""
    lines = armored.split('\n\n', 1)[1].splitlines()  # after the armor's headers
    body = ''.join(line for line in lines if line and not line.startswith(('=', '-')))  # not its checksum or end
    data = base64.b64decode(body)
    tag = data[0]
    if tag & 0x40:  # new packet format
        length, start = (data[1], 2) if data[1] < 192 else (((data[1] - 192) << 8) + data[2] + 192, 3)
    else:  # old format: the length's size is in the tag's low bits
        size = (1, 2, 4)[tag & 3]
        length, start = int.from_bytes(data[1:1 + size], 'big'), 1 + size
    packet = data[start:start + length]
    assert packet[0] == 4, 'not a v4 key'
    return hashlib.sha1(b'\x99' + len(packet).to_bytes(2, 'big') + packet).hexdigest().upper()


def install_commands(text):
    """The commands in the first ```sh block."""
    return re.search(r'^```sh\n(.*?)^```$', text, re.S | re.M).group(1)


class ArchPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = pkgbuild()

    def sums(self):
        """Each source URL (the part after ::) with its sha256."""
        pairs = list(zip(self.p['source'], self.p['sha256sums'])) + list(
            zip(self.p['source_x86_64'], self.p['sha256sums_x86_64']))
        self.assertEqual(len(pairs), len(self.p['source']) + len(self.p['source_x86_64']))
        self.assertEqual(len(self.p['source']), len(self.p['sha256sums']))
        self.assertEqual(len(self.p['source_x86_64']), len(self.p['sha256sums_x86_64']))
        return {source.split('::')[-1]: sha for source, sha in pairs}

    def test_models_are_the_flatpaks(self):
        models = {url: sha for url, sha in self.sums().items() if url.endswith('.tar.bz2')}
        self.assertEqual(len(models), 3)
        for url, sha in models.items():
            self.assertEqual(sha, manifest_sha(url), url)
        for folder in (engine.ASR_DIR, engine.PUNCT_DIR, engine.SOUND_DIR):
            self.assertTrue(any(url.endswith(f'/{folder}.tar.bz2') for url in models), folder)

    def test_sherpa_onnx_is_the_flatpaks_and_has_a_binding_for_each_python(self):
        pinned = re.search(r'^sherpa-onnx==(\S+)$', (ROOT / 'requirements.txt').read_text(), re.M).group(1)
        self.assertEqual(self.p['_sherpa'], [pinned])
        sums = self.sums()
        wheels = {url.rsplit('/', 1)[1]: sha for url, sha in sums.items() if url.endswith('.whl')}
        self.assertEqual(set(wheels), set(self.p['_wheels']))
        self.assertEqual(set(self.p['noextract']), set(wheels))  # makepkg must not unpack them over each other
        for name, sha in wheels.items():
            self.assertTrue(name.startswith(f'sherpa_onnx_core-{pinned}-py3-none-')
                            or name.startswith(f'sherpa_onnx-{pinned}-cp'), name)
            if 'cp314' in name or 'core' in name:  # the wheels the Flatpak uses too
                self.assertIn(sha, MANIFEST.read_text(), name)
        tags = {m.group(1) for name in wheels if (m := re.match(r'sherpa_onnx-[\d.]+-cp(\d+)-cp\1-', name))}
        self.assertEqual(tags, set(self.p['_pythons']))
        for url in sums:
            if url.endswith('.whl'):  # PyPI's stable addresses, by Python tag and name
                self.assertRegex(url, r'^https://files\.pythonhosted\.org/packages/(py3|cp\d+)/s/sherpa-onnx(-core)?/')

    def test_everything_but_the_tagged_source_is_pinned(self):
        sums = self.sums()
        skipped = [url for url, sha in sums.items() if sha == 'SKIP']
        self.assertEqual(skipped, [f'git+https://github.com/Techlm77/NowCaption.git#tag=v{self.p["pkgver"][0]}'])
        for name in ('nowcaption.sh', 'smoke-test.py'):  # change one, and its sum must change too
            self.assertEqual(sums[name], hashlib.sha256((ARCH / name).read_bytes()).hexdigest(), name)
        for url in sums:
            self.assertTrue(url.startswith(('https://', 'git+https://')) or '/' not in url, url)

    def test_installs_where_the_app_looks(self):
        self.assertIn(Path('/usr/share/nowcaption/models'), engine.built_in_dirs())
        fonts = (ROOT / 'src/nowcaption/desktop/fonts.py').read_text()  # desktop/ imports GTK
        self.assertIn("Path('/usr/share/nowcaption/fonts')", fonts)
        text = (ARCH / 'PKGBUILD').read_text()
        self.assertIn('local share="$pkgdir/usr/share/nowcaption"', text)
        self.assertIn('install -Dm644 -t "$share/fonts" data/fonts/NowCaptionSansSC.ttf', text)
        self.assertIn('NowCaptionSansSC.ttf data/fonts/NowCaptionSansJP.ttf', text)
        self.assertIn('local models="$share/models"', text)
        for folder in (engine.ASR_DIR, engine.PUNCT_DIR, engine.SOUND_DIR):
            self.assertIn(f'model={folder}\n', text)
        self.assertIn('install -Dm755 "$srcdir/nowcaption.sh" "$pkgdir/usr/bin/nowcaption"', text)
        self.assertEqual(self.p['arch'], ['x86_64'])
        self.assertIn('python-numpy', self.p['depends'])

    def test_launcher_gives_the_app_its_own_sherpa_onnx(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        python3 = root / 'python3'
        python3.write_text('#!/bin/sh\nenv -0 > "$FAKE_OUT"\nprintf "%s\\n" "$@" > "$FAKE_ARGS"\n')
        python3.chmod(0o755)
        launcher = root / 'nowcaption'
        text = (ARCH / 'nowcaption.sh').read_text()
        self.assertEqual(text.count('/usr/bin/python3'), 1)
        launcher.write_text(text.replace('/usr/bin/python3', str(python3)))
        for before, expected in (('', '/usr/share/nowcaption:/usr/lib/nowcaption/vendor'),
                                 ('/elsewhere', '/usr/share/nowcaption:/usr/lib/nowcaption/vendor:/elsewhere')):
            env = {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'PYTHONSAFEPATH')}
            env.update(FAKE_OUT=str(root / 'env'), FAKE_ARGS=str(root / 'args'))
            if before:
                env['PYTHONPATH'] = before
            subprocess.run(['sh', str(launcher), '--options', 'two words'], env=env, check=True, timeout=10)
            seen = dict(item.split('=', 1) for item in (root / 'env').read_text().split('\0') if item)
            self.assertEqual(seen['PYTHONPATH'], expected)
            self.assertEqual(seen['PYTHONSAFEPATH'], '1')
            self.assertEqual((root / 'args').read_text().splitlines(), ['-m', 'nowcaption', '--options', 'two words'])

    def test_install_guide_gives_the_published_commands_and_they_trust_the_key_in_the_repository(self):
        notes = (ARCH / 'release-notes.md').read_text()
        commands = install_commands(notes)
        guide = (ROOT / 'docs/INSTALL.md').read_text()
        self.assertIn(commands, guide)
        fingerprint = key_fingerprint((ARCH / 'nowcaption.asc').read_text())
        self.assertIn(f'sudo pacman-key --lsign-key {fingerprint}\n', commands)
        self.assertIn(f'KEY_FINGERPRINT: {fingerprint}\n', (ROOT / '.github/workflows/arch-repo.yml').read_text())
        spaced = ' '.join(fingerprint[i:i + 4] for i in range(0, 40, 4))
        for text in (notes, guide, (ROOT / 'README.md').read_text()):  # in groups of four, for checking by eye
            self.assertIn(f'`{spaced}`', text)
        base = 'https://github.com/Techlm77/NowCaption/releases/download/arch-repo'
        self.assertIn(f'curl -fsSL {base}/nowcaption.asc | sudo pacman-key --add -\n', commands)
        self.assertIn(f"\\n[nowcaption]\\nSigLevel = Required\\nServer = {base}\\n'", commands)
        self.assertTrue(commands.endswith('sudo pacman -Syu nowcaption\n'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
