#!/usr/bin/env python3
"""The Debian package (packaging/debian, built and published by .github/workflows/apt-repo.yml):
downloads.txt pins the same models and sherpa-onnx as the Flatpak, with sherpa-onnx's binding for
each Python debian/rules names on both architectures, which debian/control's python3 range
matches; debian/rules installs where the app looks; the launcher gives the app its own
sherpa-onnx; the install commands in docs/INSTALL.md are the published ones, trust only the key in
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
    """downloads.txt as (architecture, sha256, url, file name) lines; the name is the URL's last part
    unless a fourth field gives it."""
    lines = [line.split() for line in (DEB / 'downloads.txt').read_text().splitlines()
             if line.strip() and not line.startswith('#')]
    for fields in lines:
        assert len(fields) in (3, 4), fields
    return [(f[0], f[1], f[2], f[3] if len(f) == 4 else f[2].rsplit('/', 1)[1]) for f in lines]


def rules_var(name):
    return re.search(rf'^{name} = (.*)$', (DEB / 'debian/rules').read_text(), re.M).group(1).split()


def sh_blocks(text):
    return re.findall(r'^```sh\n(.*?)^```$', text, re.S | re.M)


class DebianPackageTests(unittest.TestCase):
    def test_every_download_is_pinned_and_saved_under_its_own_name(self):
        lines = downloads()
        for arch, sha, url, _ in lines:
            self.assertIn(arch, ('all', *ARCHES), url)
            self.assertRegex(sha, r'^[0-9a-f]{64}$', url)
            self.assertTrue(url.startswith('https://'), url)
        for arch in ARCHES:  # build.sh puts one architecture's files (and 'all') in one folder
            mine = [name for a, _, _, name in lines if a in ('all', arch)]
            self.assertEqual(len(mine), len(set(mine)), arch)

    def test_models_are_the_flatpaks(self):
        models = {url: sha for arch, sha, url, _ in downloads() if url.endswith('.tar.bz2')}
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
            wheels = {name: (sha, url) for a, sha, url, name in downloads()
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
        self.assertIn('NowCaptionSansSC.ttf data/fonts/NowCaptionSansJP.ttf', rules)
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

    def test_install_guide_gives_the_published_commands_and_they_trust_the_key_in_the_repository(self):
        notes = (DEB / 'release-notes.md').read_text()
        guide = (ROOT / 'docs/INSTALL.md').read_text()
        install, uninstall = sh_blocks(notes)
        self.assertEqual(install, install_commands(notes))
        for block in (install, uninstall):
            self.assertIn(block, guide)
        key = (DEB / 'nowcaption.asc').read_text()
        self.assertEqual(key, (ROOT / 'packaging/arch/nowcaption.asc').read_text())  # the Flatpak's key
        fingerprint = key_fingerprint(key)
        self.assertIn(f'KEY_FINGERPRINT: {fingerprint}\n', (ROOT / '.github/workflows/apt-repo.yml').read_text())
        spaced = ' '.join(fingerprint[i:i + 4] for i in range(0, 40, 4))
        for text in (notes, guide, (ROOT / 'README.md').read_text()):  # in groups of four, for checking by eye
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
        for path in ('*', 'data/fonts/*', 'debian/vendor/sherpa_onnx/*',
                     'debian/vendor/sherpa_onnx/lib/libonnxruntime.so'):
            self.assertIn(path, globs)
        # since sound model v2 the sound names (sounds.json) and the placeholder labels are NowCaption's own,
        # under its MIT licence, and nothing in the package is share-alike
        licence = dict(zip(globs, (re.search(r'^License: (.*)$', p, re.M).group(1) for p in files)))
        self.assertEqual(licence['*'], 'MIT')
        self.assertTrue((ROOT / 'src/nowcaption/engine/sounds.json').exists())
        self.assertFalse([g for g in globs if 'sounds.json' in g])  # so Files: * (MIT) covers it
        self.assertEqual(licence[f'debian/models/{engine.SOUND_DIR}/class_labels_indices.csv'], 'MIT')
        self.assertNotRegex(text, r'(?i)by-sa|share-?alike')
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
        # the smoke test loads the gtk4-layer-shell just built, preloaded as the launcher does
        self.assertNotIn('--layer-shell-optional', rules)
        self.assertIn('LD_PRELOAD=$(CURDIR)/debian/layer-shell/libgtk4-layer-shell.so.0', rules)
        self.assertIn('GI_TYPELIB_PATH=$(CURDIR)/debian/layer-shell/girepository-1.0', rules)
        check = (DEB / 'check-installed.sh').read_text()
        self.assertIn('$src/packaging/arch/smoke-test.py', check)
        self.assertIn('$src/packaging/debian/check-layer-shell.py', check)
        # check-installed.sh runs them through the launcher with its last line swapped: that line must be this
        self.assertTrue((DEB / 'nowcaption.sh').read_text().endswith('\nexec /usr/bin/python3 -m nowcaption "$@"\n'))

    def test_gtk4_layer_shell_is_the_appimages_and_installed_where_the_launcher_looks(self):
        [(arch, _, url, name)] = [line for line in downloads() if 'gtk4-layer-shell' in line[2]]
        self.assertEqual(arch, 'all')
        tag = re.fullmatch(r'https://github\.com/wmww/gtk4-layer-shell/archive/refs/tags/(v[\d.]+)\.tar\.gz', url)[1]
        appimage = (ROOT / 'tools/build-appimage.sh').read_text()
        self.assertIn(f'--branch {tag} ', appimage.replace('\\\n', ' '))  # the same version as the AppImage
        commit = re.search(r'rev-parse HEAD\)" = ([0-9a-f]{40}) ', appimage)[1]
        self.assertIn(commit, (DEB / 'downloads.txt').read_text())
        self.assertEqual(name, f'gtk4-layer-shell-{tag[1:]}.tar.gz')
        self.assertEqual(rules_var('GLS'), [name.removesuffix('.tar.gz')])
        self.assertEqual(rules_var('LAYER_SHELL'), ['$(PKG)/usr/lib/nowcaption/gtk4-layer-shell'])
        rules = (DEB / 'debian/rules').read_text()
        self.assertIn('install -Dm644 -t $(LAYER_SHELL) debian/layer-shell/libgtk4-layer-shell.so.0', rules)
        self.assertIn('install -Dm644 -t $(LAYER_SHELL)/girepository-1.0 '
                      'debian/layer-shell/girepository-1.0/Gtk4LayerShell-1.0.typelib', rules)
        self.assertIn('own=/usr/lib/nowcaption/gtk4-layer-shell\n', (DEB / 'nowcaption.sh').read_text())
        copyright_ = (DEB / 'debian/copyright').read_text()
        self.assertIn('Files: debian/gtk4-layer-shell/*\nCopyright: 2023 Sophie Winter\nLicense: MIT\n', copyright_)

    def test_launcher_prefers_the_systems_gtk4_layer_shell_and_falls_back_to_its_own(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        python3 = root / 'python3'
        python3.write_text('#!/bin/sh\nenv -0 > "$FAKE_OUT"\n')
        python3.chmod(0o755)
        ldconfig = root / 'ldconfig'  # ldconfig -p: what the fake system's cache lists
        ldconfig.write_text('#!/bin/sh\ncat "$FAKE_CACHE" 2>/dev/null\n')
        ldconfig.chmod(0o755)
        own, system = root / 'own', root / 'system'
        (own / 'girepository-1.0').mkdir(parents=True)
        (own / 'libgtk4-layer-shell.so.0').touch()
        system.mkdir()
        text = (DEB / 'nowcaption.sh').read_text()
        dirs = '/usr/lib /usr/local/lib /usr/lib64 /usr/lib/x86_64-linux-gnu /usr/lib/aarch64-linux-gnu'
        for part in ('/usr/bin/python3', '/sbin/ldconfig', 'own=/usr/lib/nowcaption/gtk4-layer-shell', dirs):
            self.assertEqual(text.count(part), 1, part)
        launcher = root / 'nowcaption'
        launcher.write_text(text.replace('/usr/bin/python3', str(python3))
                            .replace('/sbin/ldconfig', str(ldconfig))
                            .replace('own=/usr/lib/nowcaption/gtk4-layer-shell', f'own={own}')
                            .replace(dirs, str(system)))
        lib = f'{own}/libgtk4-layer-shell.so.0'

        def launch(wayland=True, system_lib=False, cache=False, **env):
            (system / 'libgtk4-layer-shell.so.0').unlink(missing_ok=True)
            if system_lib:
                (system / 'libgtk4-layer-shell.so.0').touch()
            listed = '\tlibgtk4-layer-shell.so.0 (libc6,x86-64) => /usr/lib/x.so.0\n'
            (root / 'cache').write_text(listed if cache else '')
            base = {k: v for k, v in os.environ.items() if k not in (
                'WAYLAND_DISPLAY', 'LD_PRELOAD', 'GI_TYPELIB_PATH', 'NOWCAPTION_REEXEC', 'NOWCAPTION_HOST_LD_PRELOAD')}
            base.update(FAKE_OUT=str(root / 'env'), FAKE_CACHE=str(root / 'cache'), **env)
            if wayland:
                base['WAYLAND_DISPLAY'] = 'wayland-1'
            subprocess.run(['sh', str(launcher)], env=base, check=True, timeout=10)
            return dict(item.split('=', 1) for item in (root / 'env').read_text().split('\0') if item)

        # no system copy, on Wayland: NowCaption's own, preloaded, its typelib first, launch.py told
        seen = launch()
        self.assertEqual((seen['LD_PRELOAD'], seen['NOWCAPTION_REEXEC'], seen['NOWCAPTION_HOST_LD_PRELOAD']),
                         (lib, '1', ''))
        self.assertEqual(seen['GI_TYPELIB_PATH'], f'{own}/girepository-1.0')
        seen = launch(LD_PRELOAD='/x/libmine.so', GI_TYPELIB_PATH='/x/typelibs')
        self.assertEqual((seen['LD_PRELOAD'], seen['NOWCAPTION_HOST_LD_PRELOAD']),
                         (f'{lib} /x/libmine.so', '/x/libmine.so'))
        self.assertEqual(seen['GI_TYPELIB_PATH'], f'{own}/girepository-1.0:/x/typelibs')
        # the system's copy, in its folders or in ldconfig's cache, X11, or one preloaded already: launch.py decides
        for case in ({'system_lib': True}, {'cache': True}, {'wayland': False},
                     {'LD_PRELOAD': '/elsewhere/libgtk4-layer-shell.so.0'}):
            seen = launch(**case)
            self.assertNotIn('NOWCAPTION_REEXEC', seen, case)
            self.assertNotIn(str(own), seen.get('LD_PRELOAD', '') + seen.get('GI_TYPELIB_PATH', ''), case)


if __name__ == '__main__':
    unittest.main(verbosity=2)
