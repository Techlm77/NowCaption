#!/usr/bin/env python3
"""The Nix package (packaging/nix/package.nix, built by flake.nix and .github/workflows/nix.yml):
it downloads the same models and sherpa-onnx as the Flatpak and the Debian package, with
sherpa-onnx's binding for each Python on both architectures the flake offers; the sources it
changes still have what it changes; it installs where the app looks; its launcher's gtk4-layer-shell
part does what the Debian launcher's does; the flake's nixpkgs is pinned; docs/INSTALL.md
gives the flake's commands. The workflow is test_nix_workflow.py's.

package.nix is read as text. No network, Nix, models or GTK needed.
"""
import base64
import importlib.util
import json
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
NIX = ROOT / 'packaging/nix/package.nix'
FLAKE = ROOT / 'flake.nix'
# The Debian package's test has downloads.txt's reader (loaded by path, as that test loads the Arch one's)
_spec = importlib.util.spec_from_file_location('test_debian_package',
                                               Path(__file__).with_name('test_debian_package.py'))
_deb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_deb)
downloads, manifest_sha = _deb.downloads, _deb.manifest_sha
SYSTEMS = {'x86_64-linux': 'x86_64', 'aarch64-linux': 'aarch64'}


def hex_of(sri):
    """A Nix hash ("sha256-<base64>") as the hexadecimal sha256 the other packages use."""
    assert sri.startswith('sha256-'), sri
    return base64.b64decode(sri[len('sha256-'):]).hex()


def nix_string(name, text):
    """The value of `name = "...";` in Nix text."""
    return re.search(rf'^\s*{re.escape(name)} = "([^"]*)";', text, re.M).group(1)


def fetches(text):
    """Each fetchurl's url and hash: {url: hex sha256}."""
    pairs = re.findall(r'fetchurl \{\s*url = "([^"]+)";\s*hash\s*=\s*(.+?);\s*\}', text, re.S)
    return {url: hash_.strip().strip('"') for url, hash_ in pairs}


class NixPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = NIX.read_text()

    def wheel_table(self):
        """The wheels table: {system: {'arch': ..., 'core': sri, '3.13': sri, ...}}."""
        block = re.search(r'^  wheels = \{\n(.*?)^  \};', self.text, re.S | re.M).group(1)
        table = {}
        for system, body in re.findall(r'^    ([\w-]+) = \{\n(.*?)^    \};', block, re.S | re.M):
            table[system] = dict(re.findall(r'^\s+"?([\w.]+)"? = "([^"]+)";', body, re.M))
        return table

    def test_models_are_the_flatpaks(self):
        models = {url: hex_of(sri) for url, sri in fetches(self.text).items() if url.endswith('.tar.bz2')}
        self.assertEqual(len(models), 3)
        for url, sha in models.items():
            self.assertEqual(sha, manifest_sha(url), url)
        for folder in (engine.ASR_DIR, engine.PUNCT_DIR, engine.SOUND_DIR):
            self.assertTrue(any(url.endswith(f'/{folder}.tar.bz2') for url in models), folder)
            self.assertIn(f'    {folder} = fetchurl {{', self.text)  # each unpacked into the folder the app loads
            self.assertIn(f'model={folder}\n', self.text)

    def test_sherpa_onnx_is_the_pinned_one_with_a_binding_for_each_python_on_both_architectures(self):
        pinned = re.search(r'^sherpa-onnx==(\S+)$', (ROOT / 'requirements.txt').read_text(), re.M).group(1)
        self.assertEqual(nix_string('sherpaVersion', self.text), pinned)
        sums = {name: sha for arch, sha, _url, name in downloads() if name.endswith('.whl')}
        table = self.wheel_table()
        self.assertEqual(set(table), set(SYSTEMS))
        for system, arch in SYSTEMS.items():
            entry = table[system]
            self.assertEqual(entry.pop('arch'), arch)
            core = f'sherpa_onnx_core-{pinned}-py3-none-manylinux2014_{arch}.whl'
            self.assertEqual(hex_of(entry.pop('core')), sums[core])
            self.assertEqual(set(entry), {'3.12', '3.13', '3.14', '3.15'}, system)  # as the Debian package
            for version, sri in entry.items():
                tag = 'cp' + version.replace('.', '')
                name = f'sherpa_onnx-{pinned}-{tag}-{tag}-manylinux2014_{arch}.manylinux_2_17_{arch}.whl'
                self.assertEqual(hex_of(sri), sums[name], name)
        # PyPI's stable addresses, by Python tag and name, built as the Debian package's are
        self.assertIn('url = "${pypi}/py3/s/sherpa-onnx-core/sherpa_onnx_core-${sherpaVersion}-py3-none-'
                      'manylinux2014_${platformWheels.arch}.whl";', self.text)
        self.assertIn('url = "${pypi}/${pyTag}/s/sherpa-onnx/sherpa_onnx-${sherpaVersion}-${pyTag}-${pyTag}-'
                      'manylinux2014_${platformWheels.arch}.manylinux_2_17_${platformWheels.arch}.whl";', self.text)
        self.assertIn('pypi = "https://files.pythonhosted.org/packages";', self.text)

    def test_everything_downloaded_is_pinned(self):
        urls = fetches(self.text)
        self.assertEqual(len(urls), 7)  # three models, two wheels, ONNX Runtime's licence and notices
        for url, sri in urls.items():
            self.assertTrue(url.startswith(('https://', '${pypi}/')), url)
            self.assertRegex(sri, r'^(sha256-[A-Za-z0-9+/]{43}=|platformWheels\.)', url)
        ort = nix_string('onnxruntimeVersion', self.text)
        self.assertIn(f'_ort={ort} ', (ROOT / 'packaging/arch/PKGBUILD').read_text())
        licence = next(sri for url, sri in urls.items() if url.endswith('/LICENSE'))
        self.assertIn(f"'{hex_of(licence)}'", (ROOT / 'packaging/arch/PKGBUILD').read_text())
        notices = next(sri for url, sri in urls.items() if url.endswith('/ThirdPartyNotices.txt'))
        self.assertIn(hex_of(notices), (ROOT / 'packaging/debian/downloads.txt').read_text())

    def test_what_it_changes_in_the_sources_is_still_there(self):
        # in the installed app: libraries NowCaption loads through ctypes, by their store paths
        changed = re.findall(r'substituteInPlace "\$share/(\S+)" \\\n\s+--replace-fail "([^"]+)"', self.text)
        self.assertEqual([path for path, _ in changed], ['nowcaption/engine/pulse.py', 'nowcaption/desktop/fonts.py'])
        for path, needle in changed:
            self.assertEqual((ROOT / 'src' / path).read_text().count(needle), 1, (path, needle))
        # the manual page's folder, and the bundled alsa-lib the binding names
        self.assertIn('/usr/share/nowcaption/', (ROOT / 'packaging/debian/debian/nowcaption.1').read_text())
        self.assertIn("grep '^libasound-'", self.text)

    def test_installs_where_the_app_looks(self):
        # the launcher points NOWCAPTION_MODELS at the models; the fonts are found next to them
        self.assertIn('"NOWCAPTION_MODELS"\n    "${out}/share/nowcaption/models"', self.text)
        fonts = (ROOT / 'src/nowcaption/desktop/fonts.py').read_text()  # desktop/ imports GTK
        self.assertIn("dirs.append(Path(models).parent / 'fonts')", fonts)
        self.assertIn('install -Dm644 -t "$share/fonts" data/fonts/NowCaptionSansSC.ttf', self.text)
        self.assertIn('NowCaptionSansSC.ttf data/fonts/NowCaptionSansJP.ttf', self.text)
        self.assertIn('share=$out/share/nowcaption vendor=$out/lib/nowcaption/vendor', self.text)
        self.assertIn('install -Dm644 -t "$share/models/$model"', self.text)
        self.assertIn('"${out}/share/nowcaption:${out}/lib/nowcaption/vendor"', self.text)
        self.assertIn('--add-flags "-m nowcaption"', self.text)
        for folder, name in (('applications', 'data/io.github.Techlm77.NowCaption.desktop'),
                             ('metainfo', 'data/io.github.Techlm77.NowCaption.metainfo.xml'),
                             ('icons/hicolor/scalable/apps', 'data/icons/io.github.Techlm77.NowCaption.svg')):
            self.assertIn(f'install -Dm644 -t $out/share/{folder} {name}', self.text)
        self.assertIn('installManPage', self.text)
        # its checks: the core tests, then the smoke test on the installed files
        self.assertIn('tests/run.py', self.text)
        self.assertIn('packaging/arch/smoke-test.py tests/fixtures', self.text)

    def test_launcher_preloads_gtk4_layer_shell_on_wayland_as_the_debian_launcher_does(self):
        script = re.search(r'^    "--run"\n    \'\'\n(.*?)\'\'\n  \];', self.text, re.S | re.M).group(1)
        lib = '/store/gtk4-layer-shell/lib/libgtk4-layer-shell.so.0'
        script = script.replace("''${", '${').replace('${layerShell}', lib)
        self.assertNotIn("''", script)
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        (root / 'launcher').write_text(script + '\nenv -0 > "$FAKE_OUT"\n')

        def launch(wayland=True, **env):
            base = {k: v for k, v in os.environ.items()
                    if k not in ('WAYLAND_DISPLAY', 'LD_PRELOAD', 'NOWCAPTION_REEXEC', 'NOWCAPTION_HOST_LD_PRELOAD')}
            base.update(FAKE_OUT=str(root / 'env'), **env)
            if wayland:
                base['WAYLAND_DISPLAY'] = 'wayland-1'
            subprocess.run(['sh', str(root / 'launcher')], env=base, check=True, timeout=10)
            return dict(item.split('=', 1) for item in (root / 'env').read_text().split('\0') if item)

        seen = launch()
        self.assertEqual((seen['LD_PRELOAD'], seen['NOWCAPTION_REEXEC'], seen['NOWCAPTION_HOST_LD_PRELOAD']),
                         (lib, '1', ''))
        seen = launch(LD_PRELOAD='/x/libmine.so')
        self.assertEqual((seen['LD_PRELOAD'], seen['NOWCAPTION_HOST_LD_PRELOAD']),
                         (f'{lib} /x/libmine.so', '/x/libmine.so'))
        for case in ({'wayland': False}, {'LD_PRELOAD': '/elsewhere/libgtk4-layer-shell.so.0'}):
            seen = launch(**case)
            self.assertNotIn('NOWCAPTION_REEXEC', seen, case)
            self.assertNotIn(lib, seen.get('LD_PRELOAD', ''), case)

    def test_flake_offers_the_package_for_the_systems_it_has_wheels_for_with_nixpkgs_pinned(self):
        flake = FLAKE.read_text()
        systems = re.search(r'systems = \[(.*?)\];', flake, re.S).group(1).split()
        self.assertEqual({s.strip('"') for s in systems}, set(SYSTEMS))
        self.assertIn('platforms = lib.attrNames wheels;', self.text)
        for output in ('overlays.default', 'packages = ', 'default = self.packages', 'apps = ', 'checks = '):
            self.assertIn(output, flake)
        self.assertEqual(flake.count('./packaging/nix/package.nix'), 2)  # the overlay's and the packages'
        branch = re.search(r'inputs\.nixpkgs\.url = "github:NixOS/nixpkgs/([\w.-]+)";', flake).group(1)
        self.assertRegex(branch, r'^nixos-(\d\d\.\d\d|unstable)$')
        lock = json.loads((ROOT / 'flake.lock').read_text())
        self.assertEqual(lock['nodes']['root']['inputs'], {'nixpkgs': 'nixpkgs'})
        nixpkgs = lock['nodes']['nixpkgs']
        self.assertEqual(nixpkgs['original'], {'owner': 'NixOS', 'ref': branch, 'repo': 'nixpkgs', 'type': 'github'})
        self.assertRegex(nixpkgs['locked']['rev'], r'^[0-9a-f]{40}$')
        self.assertRegex(nixpkgs['locked']['narHash'], r'^sha256-[A-Za-z0-9+/]{43}=$')

    def test_install_guide_gives_the_flakes_commands(self):
        guide = (ROOT / 'docs/INSTALL.md').read_text()
        section = re.search(r'^### NixOS\n(.*?)^## ', guide, re.S | re.M).group(1)
        flat = ' '.join(section.split())
        self.assertIn('```sh\nnix profile add github:Techlm77/NowCaption\n```', section)
        for command in ('nix run github:Techlm77/NowCaption', 'nix profile upgrade NowCaption',
                        'nix profile remove NowCaption', 'sudo nixos-rebuild switch',
                        'nix.settings.experimental-features = [ "nix-command" "flakes" ];',
                        'inputs.nixpkgs.follows = "nixpkgs";', 'inputs.nowcaption.overlays.default',
                        'inputs.nowcaption.packages.${pkgs.stdenv.hostPlatform.system}.default',
                        '/archive/main.tar.gz"}/packaging/nix/package.nix" { })'):
            self.assertIn(command, flat)
        self.assertIn('nowcaption = final.callPackage ./packaging/nix/package.nix { };', FLAKE.read_text())
        # the table's NixOS row points here
        self.assertIn('| NixOS 26.05 |', guide)
        self.assertIn('[NixOS](#nixos)', guide)


if __name__ == '__main__':
    unittest.main(verbosity=2)
