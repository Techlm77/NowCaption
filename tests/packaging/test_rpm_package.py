#!/usr/bin/env python3
"""The RPM package (packaging/rpm, built and published by .github/workflows/rpm-repo.yml): the spec
downloads the same models and sherpa-onnx as the Flatpak and the pacman package, has sherpa-onnx's
binding for each Python it names on both architectures, pins every source but the release's own,
installs where the app looks, and its launcher gives the app its own sherpa-onnx; the .repo files
check every signature; the install commands in docs/INSTALL.md are the published ones; repo-files.py
reads a repository's lists.

The spec is read as text (no rpm needed), with its few macros filled in here. No network, models,
GTK or gpg needed.
"""
import base64
import gzip
import hashlib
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
RPM = ROOT / 'packaging/rpm'
SPEC = (RPM / 'nowcaption.spec').read_text()
MANIFEST = (ROOT / 'io.github.Techlm77.NowCaption.yml').read_text()
RELEASES = 'https://github.com/Techlm77/NowCaption/releases/download'
FINGERPRINT = '04FF7B3C2EDD17A3822799E34A42F3B1159445C2'


def define(name):
    """A %global's value, as written."""
    return re.search(rf'^%global {name} (.+)$', SPEC, re.M).group(1)


def expand(text):
    """The spec's own macros in a Source line filled in."""
    values = {'url': re.search(r'^URL:\s+(\S+)', SPEC, re.M).group(1),
              'version': re.search(r'^Version:\s+(\S+)', SPEC, re.M).group(1)}
    values.update({name: define(name) for name in ('sherpa', 'ort', 'pypi', 'wheel_tag')})
    for _ in range(3):
        text = re.sub(r'%\{(\w+)\}', lambda m: values.get(m.group(1), m.group(0)), text)
    return text


def sources():
    """{number: URL or file name}, the part after #/ dropped."""
    return {int(n): expand(url).split('#/')[0] for n, url in re.findall(r'^Source(\d+):\s+(\S+)$', SPEC, re.M)}


def pinned():
    """{source number: sha256}, from the sha256sum list in %prep."""
    block = re.search(r'^sha256sum .*<<EOF\n(.*?)^EOF$', SPEC, re.S | re.M).group(1)
    return {int(n): sha for sha, n in re.findall(r'^([0-9a-f]{64})  %\{SOURCE(\d+)\}$', block, re.M)}


def manifest_sha(url):
    """The sha256 the Flatpak manifest gives a URL."""
    m = re.search(re.escape(f'url: {url}') + r'\n\s+sha256: ([0-9a-f]{64})', MANIFEST)
    return m and m.group(1)


def key_fingerprint(armored):
    """An OpenPGP v4 key's fingerprint: SHA-1 of its first (public key) packet, as RFC 4880 12.2 says."""
    lines = armored.split('\n\n', 1)[1].splitlines()
    data = base64.b64decode(''.join(line for line in lines if line and not line.startswith(('=', '-'))))
    tag = data[0]
    if tag & 0x40:
        length, start = (data[1], 2) if data[1] < 192 else (((data[1] - 192) << 8) + data[2] + 192, 3)
    else:
        size = (1, 2, 4)[tag & 3]
        length, start = int.from_bytes(data[1:1 + size], 'big'), 1 + size
    packet = data[start:start + length]
    return hashlib.sha1(b'\x99' + len(packet).to_bytes(2, 'big') + packet).hexdigest().upper()


def repo_file(name):
    """A .repo file's [nowcaption] section as a dict."""
    text = (RPM / name).read_text()
    assert text.startswith('[nowcaption]\n'), name
    return dict(line.split('=', 1) for line in text.splitlines()[1:] if line)


def install_commands(text):
    """The commands in the first ```sh block."""
    return re.search(r'^```sh\n(.*?)^```$', text, re.S | re.M).group(1)


class SpecTests(unittest.TestCase):
    def test_version_is_this_one(self):
        pyproject = re.search(r'^version = "(.+)"', (ROOT / 'pyproject.toml').read_text(), re.M).group(1)
        self.assertEqual(re.search(r'^Version:\s+(\S+)$', SPEC, re.M).group(1), pyproject,
                         "packaging/rpm/nowcaption.spec's Version is not this version")
        self.assertRegex(SPEC, re.compile(r'^Release:\s+1%\{\?dist\}$', re.M))
        entry = SPEC.split('\n%changelog\n', 1)[1].splitlines()[0]
        self.assertTrue(entry.endswith(f' - {pyproject}-1'), f'the first %changelog entry is not {pyproject}-1')

    def test_models_are_the_flatpaks(self):
        src, sums = sources(), pinned()
        models = {n: url for n, url in src.items() if url.endswith('.tar.bz2')}
        self.assertEqual(len(models), 3)
        for n, url in models.items():
            self.assertEqual(sums[n], manifest_sha(url), url)
        for folder in (engine.ASR_DIR, engine.PUNCT_DIR, engine.SOUND_DIR):
            self.assertTrue(any(url.endswith(f'/{folder}.tar.bz2') for url in models.values()), folder)
            self.assertIn(f'model={folder}\n', SPEC)

    def test_sherpa_onnx_is_the_flatpaks_with_a_binding_for_each_python_on_both_architectures(self):
        pin = re.search(r'^sherpa-onnx==(\S+)$', (ROOT / 'requirements.txt').read_text(), re.M).group(1)
        self.assertEqual(define('sherpa'), pin)
        src, sums = sources(), pinned()
        wheels = {n: url for n, url in src.items() if url.endswith('.whl')}
        pythons = set(define('pythons_fedora').split()) | set(define('pythons_opensuse').split())
        for arch in ('x86_64', 'aarch64'):
            names = [url.rsplit('/', 1)[1] for url in wheels.values() if url.endswith(f'_{arch}.whl')]
            self.assertIn(f'sherpa_onnx_core-{pin}-py3-none-manylinux2014_{arch}.whl', names)
            tags = {m.group(1) for name in names if (m := re.match(r'sherpa_onnx-[\d.]+-cp(\d+)-cp\1-', name))}
            self.assertEqual(tags, {p.replace('.', '') for p in pythons}, arch)
        for n, url in wheels.items():
            # PyPI's stable addresses, by Python tag and name; the Flatpak's wheels (CPython 3.14) the same files
            self.assertRegex(url, r'^https://files\.pythonhosted\.org/packages/(py3|cp\d+)/s/sherpa-onnx(-core)?/')
            name = url.rsplit('/', 1)[1]
            if 'cp314' in name or 'core' in name:
                self.assertIn(f'/{name}\n        sha256: {sums[n]}', MANIFEST, name)
        # the x86_64 wheels the pacman package uses too, with the same sums
        pkgbuild = (ROOT / 'packaging/arch/PKGBUILD').read_text()
        for n, url in wheels.items():
            if url.endswith('_x86_64.whl') and ('cp314' in url or 'cp315' in url or 'core' in url):
                self.assertIn(f"'{sums[n]}'", pkgbuild, url)

    def test_everything_but_the_release_and_the_launcher_is_pinned(self):
        src, sums = sources(), pinned()
        self.assertEqual(sorted(set(src) - set(sums)), [0, 6])
        self.assertEqual(src[0], 'https://github.com/Techlm77/NowCaption/archive/v{0}/NowCaption-{0}.tar.gz'.format(
            re.search(r'^Version:\s+(\S+)$', SPEC, re.M).group(1)))
        self.assertEqual(src[6], 'nowcaption.sh')
        for n, url in src.items():
            if n not in (0, 6):
                self.assertTrue(url.startswith('https://'), url)

    def test_python_range_and_bytecode_follow_the_lists(self):
        for name in ('pythons_fedora', 'pythons_opensuse'):
            versions = define(name).split()
            self.assertEqual(versions, sorted(versions, key=lambda v: tuple(map(int, v.split('.')))), name)
        self.assertIn('Requires:       python3 >= %{python_min}\n', SPEC)
        self.assertIn('Requires:       python3 < %{python_max}\n', SPEC)
        self.assertIn('for py in %{pythons}; do\n  /usr/bin/python$py -m compileall', SPEC)
        self.assertIn('"vendor/sherpa_onnx/lib/_sherpa_onnx.cpython-${py/./}-%{_arch}-linux-gnu.so"', SPEC)

    def test_installs_where_the_app_looks(self):
        self.assertIn(Path('/usr/share/nowcaption/models'), engine.built_in_dirs())
        fonts = (ROOT / 'src/nowcaption/desktop/fonts.py').read_text()  # desktop/ imports GTK
        self.assertIn("Path('/usr/share/nowcaption/fonts')", fonts)
        self.assertIn('share=%{buildroot}%{_datadir}/%{name}\n', SPEC)
        self.assertIn('models=$share/models\n', SPEC)
        self.assertIn('install -Dpm644 -t "$share/fonts" data/fonts/NowCaptionSansSC.ttf', SPEC)
        self.assertIn('NowCaptionSansSC.ttf data/fonts/NowCaptionSansJP.ttf', SPEC)
        self.assertIn('%global vendor %{_libdir}/%{name}/vendor\n', SPEC)
        self.assertIn('ExclusiveArch:  x86_64 aarch64\n', SPEC)
        # the smoke test %check runs is in the release's own files
        self.assertIn('packaging/arch/smoke-test.py tests/fixtures', SPEC)
        self.assertTrue((ROOT / 'packaging/arch/smoke-test.py').is_file())

    def test_installs_the_guides_the_readme_links_to(self):
        # the folder itself, so the README's links to docs/ work where it is installed
        self.assertIn('\n%doc README.md docs\n', SPEC)
        guides = set(re.findall(r'\]\((docs/\w+\.md)', (ROOT / 'README.md').read_text()))
        self.assertTrue(guides)
        for guide in guides:
            self.assertTrue((ROOT / guide).is_file(), guide)

    def test_launcher_gives_the_app_its_own_sherpa_onnx(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        python3 = root / 'python3'
        python3.write_text('#!/bin/sh\nenv -0 > "$FAKE_OUT"\nprintf "%s\\n" "$@" > "$FAKE_ARGS"\n')
        python3.chmod(0o755)
        text = (RPM / 'nowcaption.sh').read_text()
        self.assertEqual(text.count('/usr/bin/python3'), 1)
        self.assertIn("sed 's|@LIBDIR@|%{_libdir}|g' %{SOURCE6} > %{buildroot}%{_bindir}/%{name}", SPEC)
        launcher = root / 'nowcaption'
        launcher.write_text(text.replace('@LIBDIR@', '/usr/lib64').replace('/usr/bin/python3', str(python3)))
        expected = '/usr/share/nowcaption:/usr/lib64/nowcaption/vendor'
        for before, after in (('', expected), ('/elsewhere', expected + ':/elsewhere')):
            env = {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'PYTHONSAFEPATH')}
            env.update(FAKE_OUT=str(root / 'env'), FAKE_ARGS=str(root / 'args'))
            if before:
                env['PYTHONPATH'] = before
            subprocess.run(['sh', str(launcher), '--options', 'two words'], env=env, check=True, timeout=10)
            seen = dict(item.split('=', 1) for item in (root / 'env').read_text().split('\0') if item)
            self.assertEqual(seen['PYTHONPATH'], after)
            self.assertEqual(seen['PYTHONSAFEPATH'], '1')
            self.assertEqual((root / 'args').read_text().splitlines(), ['-m', 'nowcaption', '--options', 'two words'])


class RepositoryTests(unittest.TestCase):
    def test_repo_files_check_every_signature(self):
        for distro in ('fedora', 'opensuse'):
            repo = repo_file(f'{distro}.repo')
            base = f'{RELEASES}/{distro}-repo'
            self.assertEqual(repo['baseurl'], base)
            # the release's tag is "<distro>-repo/repodata": its files are served at <baseurl>/repodata/
            self.assertEqual(repo['gpgkey'], f'{base}/repodata/nowcaption.asc')
            self.assertEqual((repo['gpgcheck'], repo['repo_gpgcheck'], repo['enabled'], repo['type']),
                             ('1', '1', '1', 'rpm-md'))
        self.assertEqual(repo_file('fedora.repo')['skip_if_unavailable'], 'True')
        self.assertEqual(repo_file('opensuse.repo')['pkg_gpgcheck'], '1')
        self.assertEqual(repo_file('opensuse.repo')['autorefresh'], '1')

    def test_the_key_is_the_flatpak_repositorys(self):
        self.assertEqual(key_fingerprint((ROOT / 'packaging/arch/nowcaption.asc').read_text()), FINGERPRINT)
        self.assertIn(f'KEY_FINGERPRINT: {FINGERPRINT}\n', (ROOT / '.github/workflows/rpm-repo.yml').read_text())

    def test_release_notes_give_the_commands_and_the_fingerprint(self):
        spaced = ' '.join(FINGERPRINT[i:i + 4] for i in range(0, 40, 4))
        guide = (ROOT / 'docs/INSTALL.md').read_text()
        fedora = install_commands((RPM / 'fedora-release-notes.md').read_text())
        self.assertEqual(fedora, 'sudo dnf config-manager addrepo '
                                 f'--from-repofile={RELEASES}/fedora-repo/repodata/nowcaption.repo\n'
                                 'sudo dnf install nowcaption\n')
        suse = install_commands((RPM / 'opensuse-release-notes.md').read_text())
        self.assertEqual(suse, f'sudo zypper addrepo {RELEASES}/opensuse-repo/repodata/nowcaption.repo\n'
                               'sudo zypper install nowcaption\n')
        for distro in ('fedora', 'opensuse'):
            self.assertIn(f'`{spaced}`', (RPM / f'{distro}-release-notes.md').read_text(), distro)
        self.assertIn(fedora, guide)
        self.assertIn(suse, guide)
        for text in (guide, (ROOT / 'README.md').read_text()):
            self.assertIn(f'`{spaced}`', text)


class RepoFilesTests(unittest.TestCase):
    """packaging/rpm/repo-files.py on a small repository made here."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('repo_files', RPM / 'repo-files.py')
        cls.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.tool)

    def make(self, folder, package=b'an rpm'):
        pkg_sha = hashlib.sha256(package).hexdigest()
        primary = gzip.compress(
            ('<?xml version="1.0"?><metadata xmlns="http://linux.duke.edu/metadata/common" packages="1">'
             '<package type="rpm"><name>nowcaption</name><arch>x86_64</arch>'
             '<version epoch="0" ver="1.2.12" rel="2"/>'
             f'<checksum type="sha256" pkgid="YES">{pkg_sha}</checksum>'
             '<location href="repodata/nowcaption-1.2.12-2.x86_64.rpm"/></package></metadata>').encode(), mtime=0)
        name = hashlib.sha256(primary).hexdigest() + '-primary.xml.gz'
        repomd = ('<?xml version="1.0"?><repomd xmlns="http://linux.duke.edu/metadata/repo">'
                  f'<data type="primary"><checksum type="sha256">{hashlib.sha256(primary).hexdigest()}</checksum>'
                  f'<location href="repodata/{name}"/></data></repomd>').encode()
        (folder / name).write_bytes(primary)
        (folder / 'repomd.xml').write_bytes(repomd)
        (folder / 'nowcaption-1.2.12-2.x86_64.rpm').write_bytes(package)
        return name

    def test_lists_the_files_and_packages_a_repository_names(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        name = self.make(folder)
        lines = self.tool.listing((folder / 'repomd.xml').read_bytes(),
                                  lambda href: (folder / href.rsplit('/', 1)[1]).read_bytes())
        self.assertEqual(lines, ['file repomd.xml', f'file {name}', 'package nowcaption-1.2.12-2.x86_64.rpm 1.2.12-2'])

    def test_check_finds_missing_and_changed_files(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        self.make(folder)
        self.assertEqual(self.tool.check(folder), [])
        (folder / 'nowcaption-1.2.12-2.x86_64.rpm').write_bytes(b'another rpm')
        self.assertEqual(self.tool.check(folder),
                         ['nowcaption-1.2.12-2.x86_64.rpm does not match its sha256 in the list'])
        (folder / 'nowcaption-1.2.12-2.x86_64.rpm').unlink()
        self.assertEqual(self.tool.check(folder), ['nowcaption-1.2.12-2.x86_64.rpm is missing'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
