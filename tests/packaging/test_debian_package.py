#!/usr/bin/env python3
"""The Debian package (packaging/debian, built and published by .github/workflows/apt-repo.yml):
downloads.txt pins the same models and sherpa-onnx as the Flatpak, with sherpa-onnx's binding for
each Python debian/rules names on both architectures, which debian/control's python3 range
matches; debian/rules installs where the app looks; the launcher gives the app its own
sherpa-onnx; the install commands in README.md are the published ones, trust only the key in
packaging/debian/nowcaption.asc, and the uninstall commands take out every file they add; the
copyright file has every licence it names.

No network, models, GTK, dpkg or gpg needed.
"""
import importlib.util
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
# The pacman package's test has the helpers (loaded by path: "packaging" is also a PyPI module's name)
_spec = importlib.util.spec_from_file_location('test_arch_package', Path(__file__).with_name('test_arch_package.py'))
_arch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_arch)
install_commands, key_fingerprint, manifest_sha, pkgbuild = (_arch.install_commands, _arch.key_fingerprint,
                                                             _arch.manifest_sha, _arch.pkgbuild)
DEB = ROOT / 'packaging/debian'
MANIFEST = ROOT / 'io.github.Techlm77.NowCaption.yml'
BASE = 'https://github.com/Techlm77/NowCaption/releases/download/apt-repo'
ARCHES = {'amd64': 'x86_64', 'arm64': 'aarch64'}


def downloads():
    """downloads.txt as (architecture, sha256, url) lines."""
    lines = [line.split() for line in (DEB / 'downloads.txt').read_text().splitlines()
             if line.strip() and not line.startswith('#')]
    for fields in lines:
        assert len(fields) == 3, fields
    return [tuple(fields) for fields in lines]


def rules_var(name):
    return re.search(rf'^{name} = (.*)$', (DEB / 'debian/rules').read_text(), re.M).group(1).split()


def sh_blocks(text):
    return re.findall(r'^```sh\n(.*?)^```$', text, re.S | re.M)


class DebianPackageTests(unittest.TestCase):
    def test_every_download_is_pinned_and_saved_under_its_own_name(self):
        lines = downloads()
        names = [url.rsplit('/', 1)[1] for _, _, url in lines]
        for arch, sha, url in lines:
            self.assertIn(arch, ('all', *ARCHES), url)
            self.assertRegex(sha, r'^[0-9a-f]{64}$', url)
            self.assertTrue(url.startswith('https://'), url)
        for arch in ARCHES:  # build.sh puts one architecture's files (and 'all') in one folder
            mine = [name for (a, _, _), name in zip(lines, names) if a in ('all', arch)]
            self.assertEqual(len(mine), len(set(mine)), arch)

    def test_models_are_the_flatpaks(self):
        models = {url: sha for arch, sha, url in downloads() if url.endswith('.tar.bz2')}
        self.assertEqual(len(models), 3)
        for url, sha in models.items():
            self.assertEqual(sha, manifest_sha(url), url)
        for folder, var in ((engine.ASR_DIR, 'ASR'), (engine.PUNCT_DIR, 'PUNCT'), (engine.SOUND_DIR, 'SOUND')):
            self.assertTrue(any(url.endswith(f'/{folder}.tar.bz2') for url in models), folder)
            self.assertEqual(rules_var(var), [folder])

    def test_sherpa_onnx_has_a_binding_for_each_python_on_both_architectures(self):
        pinned = re.search(r'^sherpa-onnx==(\S+)$', (ROOT / 'requirements.txt').read_text(), re.M).group(1)
        pythons = rules_var('PYTHONS')
        arch_sums = dict(zip(pkgbuild()['source_x86_64'], pkgbuild()['sha256sums_x86_64']))
        for arch, machine in ARCHES.items():
            wheels = {url.rsplit('/', 1)[1]: (sha, url) for a, sha, url in downloads()
                      if a == arch and url.endswith('.whl')}
            self.assertEqual(len(wheels), len(pythons) + 1, arch)
            self.assertIn(f'sherpa_onnx_core-{pinned}-py3-none-manylinux2014_{machine}.whl', wheels)
            for py in pythons:
                name = f'sherpa_onnx-{pinned}-cp{py}-cp{py}-manylinux2014_{machine}.manylinux_2_17_{machine}.whl'
                self.assertIn(name, wheels, arch)
            for name, (sha, url) in wheels.items():
                self.assertRegex(url, r'^https://files\.pythonhosted\.org/packages/(py3|cp\d+)/s/sherpa-onnx(-core)?/')
                if 'cp314' in name or 'core' in name:  # the wheels the Flatpak uses too
                    self.assertIn(sha, MANIFEST.read_text(), name)
                if url in arch_sums:  # the same files as the pacman package
                    self.assertEqual(arch_sums[url], sha, name)
        control = (DEB / 'debian/control').read_text()
        low, high = min(map(int, pythons)), max(map(int, pythons))
        self.assertIn(f'python3 (>= 3.{low - 300}~),', control)
        self.assertIn(f'python3 (<< 3.{high - 300 + 1}),', control)
        self.assertEqual(sorted(int(p) for p in pythons), list(range(low, high + 1)))  # none missing between
        self.assertRegex(control, rf'(?m)^Architecture: {" ".join(ARCHES)}$')

    def test_installs_where_the_app_looks(self):
        self.assertIn(Path('/usr/share/nowcaption/models'), engine.built_in_dirs())
        fonts = (ROOT / 'src/nowcaption/desktop/fonts.py').read_text()  # desktop/ imports GTK
        self.assertIn("Path('/usr/share/nowcaption/fonts')", fonts)
        rules = (DEB / 'debian/rules').read_text()
        self.assertIn('SHARE = $(PKG)/usr/share/nowcaption\n', rules)
        self.assertIn('VENDOR = $(PKG)/usr/lib/nowcaption/vendor\n', rules)
        self.assertIn('install -Dm644 -t $(SHARE)/fonts data/fonts/NowCaptionSansSC.ttf', rules)
        for var in ('ASR', 'PUNCT', 'SOUND'):
            self.assertIn(f'install -Dm644 -t $(SHARE)/models/$({var})', rules)
        self.assertIn('install -Dm755 debian/nowcaption.sh $(PKG)/usr/bin/nowcaption', rules)
        launcher = (DEB / 'nowcaption.sh').read_text()
        self.assertIn('export PYTHONPATH=/usr/share/nowcaption:/usr/lib/nowcaption/vendor${PYTHONPATH:+:$PYTHONPATH}\n',
                      launcher)
        control = (DEB / 'debian/control').read_text()
        for dependency in ('python3-numpy', 'python3-gi,', 'gir1.2-gtk-4.0 (>= 4.12)', 'gir1.2-adw-1 (>= 1.5)',
                           'gstreamer1.0-pulseaudio', 'libpulse0', 'libfontconfig1'):
            self.assertIn(dependency, control.split('\nRecommends:')[0].split('\nPackage:')[1])

    def test_launcher_gives_the_app_its_own_sherpa_onnx(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        python3 = root / 'python3'
        python3.write_text('#!/bin/sh\nenv -0 > "$FAKE_OUT"\nprintf "%s\\n" "$@" > "$FAKE_ARGS"\n')
        python3.chmod(0o755)
        launcher = root / 'nowcaption'
        text = (DEB / 'nowcaption.sh').read_text()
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

    def test_readme_gives_the_published_commands_and_they_trust_the_key_in_the_repository(self):
        notes = (DEB / 'release-notes.md').read_text()
        readme = (ROOT / 'README.md').read_text()
        install, uninstall = sh_blocks(notes)
        self.assertEqual(install, install_commands(notes))
        for block in (install, uninstall):
            self.assertIn(block, readme)
        key = (DEB / 'nowcaption.asc').read_text()
        self.assertEqual(key, (ROOT / 'packaging/arch/nowcaption.asc').read_text())  # the Flatpak's key
        fingerprint = key_fingerprint(key)
        self.assertIn(f'KEY_FINGERPRINT: {fingerprint}\n', (ROOT / '.github/workflows/apt-repo.yml').read_text())
        spaced = ' '.join(fingerprint[i:i + 4] for i in range(0, 40, 4))
        for text in (notes, readme):  # in groups of four, for checking by eye
            self.assertIn(f'`{spaced}`', ' '.join(text.split()))
        lines = install.splitlines()
        self.assertEqual(lines[0], f'sudo wget -qO /etc/apt/keyrings/nowcaption.asc {BASE}/nowcaption.asc')
        # deb822, a flat repository, and only the key with this fingerprint, from that file
        self.assertEqual(lines[1], f"printf 'Types: deb\\nURIs: {BASE}/\\nSuites: ./\\nSigned-By: "
                         f"/etc/apt/keyrings/nowcaption.asc {fingerprint}\\n' | "
                         'sudo tee /etc/apt/sources.list.d/nowcaption.sources')
        # never above a distribution's own packages (Debian's advice for other repositories)
        self.assertEqual(lines[2], "printf 'Package: *\\nPin: origin github.com\\nPin-Priority: 100\\n' | "
                         'sudo tee /etc/apt/preferences.d/nowcaption')
        self.assertEqual(lines[3:], ['sudo apt update', 'sudo apt install nowcaption'])
        # sources.list(5): only letters, digits, '_', '-' and '.' in these file names
        for name in re.findall(r'/etc/apt/[a-z.]+\.d/(\S+)', install):
            self.assertRegex(name, r'^[A-Za-z0-9_.-]+$')

    def test_uninstall_takes_out_every_file_the_install_adds(self):
        install, uninstall = sh_blocks((DEB / 'release-notes.md').read_text())
        added = set(re.findall(r'sudo tee (/etc/\S+)', install)) | set(re.findall(r'-qO (/etc/\S+)', install))
        self.assertEqual(len(added), 3)
        first, second = uninstall.splitlines()
        self.assertEqual(first.split()[:2], ['sudo', 'rm'])
        self.assertEqual(set(first.split()[2:]), added)
        self.assertEqual(second, 'sudo apt update')

    def test_copyright_names_each_part_and_has_every_licence_text(self):
        text = (DEB / 'debian/copyright').read_text()
        self.assertTrue(text.startswith('Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\n'))
        paragraphs = text.split('\n\n')
        files = [p for p in paragraphs if p.startswith('Files: ')]
        used = {name for p in files for name in re.search(r'^License: (.*)$', p, re.M).group(1).split(' and ')}
        standalone = {p.split('\n', 1)[0][len('License: '):] for p in paragraphs if p.startswith('License: ')}
        self.assertEqual(used, standalone)
        globs = [p.split('\n', 1)[0][len('Files: '):] for p in files]
        for folder in (engine.ASR_DIR, engine.PUNCT_DIR, engine.SOUND_DIR):
            self.assertIn(f'debian/models/{folder}/*', globs)
        for path in ('*', 'data/fonts/*', 'src/nowcaption/engine/sounds.json', 'debian/vendor/sherpa_onnx/*',
                     'debian/vendor/sherpa_onnx/lib/libonnxruntime.so'):
            self.assertIn(path, globs)
        self.assertTrue((ROOT / 'src/nowcaption/engine/sounds.json').exists())
        for line in text.splitlines():  # a continuation line starts with a space; '.' stands for an empty one
            self.assertNotEqual(line, ' ')
            self.assertFalse(line.endswith(' '), line)

    def test_build_script_and_checks_use_the_files_here(self):
        build = (DEB / 'build.sh').read_text()
        for name in ('downloads.txt', 'nowcaption.sh', '../arch/smoke-test.py'):
            self.assertIn(f'$here/{name}', build)
        self.assertIn('lintian --fail-on error', build)
        rules = (DEB / 'debian/rules').read_text()
        self.assertIn('python3 debian/smoke-test.py tests/fixtures', rules)
        self.assertIn('--layer-shell-optional', rules)  # Ubuntu 24.04 has no gtk4-layer-shell
        check = (DEB / 'check-installed.sh').read_text()
        self.assertIn('$src/packaging/arch/smoke-test.py', check)


if __name__ == '__main__':
    unittest.main(verbosity=2)
