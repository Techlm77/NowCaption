# NowCaption's RPM repositories

NowCaption's own repositories for **Fedora** (dnf) and **openSUSE Tumbleweed** (zypper), x86_64
and aarch64. They are not official Fedora or openSUSE repositories, not a COPR and not on the
Open Build Service.

**To install NowCaption,** follow the install guide for [Fedora](../../docs/INSTALL.md#fedora) or
[openSUSE Tumbleweed](../../docs/INSTALL.md#opensuse-tumbleweed). This page is for maintainers:
[what gets installed](#what-gets-installed) · [releasing](#releasing) ·
[why it is built this way](#why-it-is-built-this-way).

The install commands are in that guide and in each repository's release ([`fedora-repo/repodata`](https://github.com/Techlm77/NowCaption/releases/tag/fedora-repo/repodata),
[`opensuse-repo/repodata`](https://github.com/Techlm77/NowCaption/releases/tag/opensuse-repo/repodata)),
whose text is [fedora-release-notes.md](fedora-release-notes.md) or
[opensuse-release-notes.md](opensuse-release-notes.md). Both must give the same commands: the
tests check that.

| File | What it is |
|---|---|
| [nowcaption.spec](nowcaption.spec) | Builds the `nowcaption` package from a release, for Fedora or openSUSE (a few `%if 0%{?suse_version}`). |
| [nowcaption.sh](nowcaption.sh) | `/usr/bin/nowcaption` (the spec fills in `@LIBDIR@`). |
| [nowcaption.rpmlintrc](nowcaption.rpmlintrc) | rpmlint's findings that are expected here, each with its reason. |
| [fedora.repo](fedora.repo), [opensuse.repo](opensuse.repo) | What `dnf config-manager addrepo` / `zypper addrepo` add, published as `nowcaption.repo`. |
| [repo-files.py](repo-files.py) | Lists what a published repository holds, and checks one before it is published. |
| `*-release-notes.md` | The text of each repository's release. |

The smoke test is the pacman package's, [../arch/smoke-test.py](../arch/smoke-test.py), as the
release has it. The key is [../arch/nowcaption.asc](../arch/nowcaption.asc): fingerprint
`04FF7B3C2EDD17A3822799E34A42F3B1159445C2`, the key that signs the Flatpak repository too.
[`.github/workflows/rpm-repo.yml`](../../.github/workflows/rpm-repo.yml) builds, tests, signs and
publishes the packages.

## What gets installed

| Path | What |
|---|---|
| `/usr/bin/nowcaption` | Sets `PYTHONPATH` to the next two folders, for NowCaption alone, and runs `python3 -m nowcaption`. |
| `/usr/share/nowcaption/nowcaption` | The app, as in the Flatpak's `/app/share/nowcaption`, with bytecode for each Python the package is for. |
| `/usr/lib64/nowcaption/vendor` | NowCaption's own copy of sherpa-onnx 2.0.1 (ONNX Runtime 1.28.2 inside): upstream's wheels, unpacked, with the binding for CPython 3.14 and 3.15 (Fedora) or 3.13, 3.14 and 3.15 (Tumbleweed). Never in Python's site-packages. |
| `/usr/share/nowcaption/models`, `/usr/share/nowcaption/fonts` | The speech, punctuation and sound models, and the Chinese (Simplified and Traditional), Japanese and Devanagari fonts: the same as in the Flatpak. |
| `/usr/share/applications`, `metainfo`, `icons` | The desktop file, metainfo and icon from `data/`. |
| `/usr/share/licenses/nowcaption` | NowCaption's licence, MODEL-LICENSES.md, the font's OFL, ONNX Runtime's licence and third-party notices, the sound model's licences. |
| `/usr/share/doc/nowcaption` (openSUSE: `/usr/share/doc/packages/nowcaption`) | The README and the guides it links to, from `docs/`. |

Everything else comes from the distribution's own repositories. Language packs go in
`~/.local/share/nowcaption/models` as in any other NowCaption, so removing the package leaves them.

## Releasing

- A release changes `Version` in the spec and the first `%changelog` entry with it, along with the
  other version numbers (`tests/packaging/test_rpm_package.py` checks both). Pushing the `v*` tag
  builds that tag and publishes it, as the Flatpak, AppImage and pacman workflows do; the
  repositories' releases are never marked Latest.
- A rebuild of the same version (a spec fix): run the workflow by hand, *Actions > RPM
  repositories > Run workflow*, with `publish` ticked. Leave `tag` empty for the newest release
  and `release` empty for one more than the published one. Without `publish` it only builds,
  tests and signs.
- The workflow sets `Version`, `Release` and one `%changelog` entry itself, dated as the release's
  commit; `--define 'dist %{nil}'` leaves out the dist tag (`.fc44`), as one package is for every
  Fedora release.
- Each distribution goes through on its own: if Tumbleweed's build or tests fail, Fedora's
  repository is still published, and the run shows the failure.
- Every Monday the workflow checks that the newest Fedora and Tumbleweed have a `python3` in the
  spec's `pythons_fedora` / `pythons_opensuse`. When one does not: add that version there, its two
  `sherpa_onnx-2.0.1-cpXY-...` wheels as sources (x86_64 and aarch64, their sha256 from
  `https://pypi.org/pypi/sherpa-onnx/2.0.1/json`) and publish a rebuild. Drop a version when no
  supported release uses it any more.
- When a Fedora release comes or goes: the `test` and `verify` jobs list the Fedora releases the
  package is tried on (pinned containers); the build uses the oldest supported one.
- Versions stay numbers and dots, and the package has no `Epoch`. The previous build's packages
  and lists stay in the release until the next update, for anyone whose dnf (`metadata_expire=6h`)
  or zypper read the list just before; older files are deleted.
- **Python 3.13:** up to 1.2.13, NowCaption stopped recognising speech on Python 3.13,
  Tumbleweed's python3 (Python 3.13's `Thread.__init__` sets `self._handle`, which replaced the
  recognition worker's own `_handle` method; 3.14 renamed it). The spec's `%check` runs the core
  tests on it and failed, so nothing was published for Tumbleweed before 1.2.14, the first release
  with the fix.

To build it yourself in a clean container (no signing, nothing installed on the host):

```sh
docker run --rm -it -v "$PWD/packaging/rpm:/src:ro" fedora:44 bash -c '
  dnf -y install @buildsys-build rpmdevtools rpmlint "dnf5-command(builddep)" && useradd -m b &&
  runuser -u b -- rpmdev-setuptree && cp /src/nowcaption.{spec,sh,rpmlintrc} /home/b/rpmbuild/SOURCES/ && chown -R b /home/b/rpmbuild &&
  cd /home/b/rpmbuild/SOURCES && runuser -u b -- spectool -g nowcaption.spec && dnf -y builddep nowcaption.spec &&
  runuser -u b -- rpmbuild -ba --define "dist %{nil}" nowcaption.spec &&
  rpmlint -r nowcaption.rpmlintrc nowcaption.spec ../RPMS/*/*.rpm'
```

## Why it is built this way

Checked in December 2026 against the distributions' own documentation and tools, and tested in
Fedora 44, Fedora 45 and Tumbleweed containers and lab VMs (notes in the lab's
`results/rpm-repo-2026-12-13/NOTES.md`).

### Hosting on GitHub releases

- dnf and zypper read `<baseurl>/repodata/repomd.xml`, and the files it names, from
  `<baseurl>/repodata/`. A GitHub release's files are served at
  `releases/download/<tag>/<file>`, and a file name cannot hold `/`, but a tag can: the release
  whose tag is `fedora-repo/repodata` serves its files at `releases/download/fedora-repo/repodata/`,
  so the baseurl is `.../releases/download/fedora-repo`. The packages are files of the same
  release, and the list names them as `repodata/<package>` (`createrepo_c --location-prefix`).
  GitHub routes such addresses by the last `/` (as for OpenTelemetry's `cmd/builder/v0.167.0`
  releases), and answers each with a redirect to a new address, sent with `Cache-Control:
  no-cache`. A tag `fedora-repo` can then never exist (git refs cannot be both a file and a folder).
- Tested with a stand-in for GitHub's addresses and redirects: dnf5 (5.4.6, Fedora 44 and 45) and
  zypper (1.14.102 / libzypp 17.38.17, Tumbleweed) follow the redirects for the lists, their
  signature and the packages, with every signature check on. A changed `repomd.xml`, a missing
  `repomd.xml.asc`, an unsigned package and a package signed by another key are each refused.
- The other way, the lists on one host naming packages elsewhere with `xml:base`
  (`createrepo_c --baseurl`): dnf5 honours it (tested against github.com itself, with its real
  redirect), zypper does not (it asks for the package under the baseurl and gets a 404). So
  everything is on GitHub, in one release per repository.
- A repository's release is created once, by the first publishing run, and its tag goes on the
  default branch's newest commit: GITHUB_TOKEN may not tag an older commit whose workflow files
  differ from it (the first run, on 1.2.13, got 403 "Resource not accessible by integration"
  after main moved on during the run). Later runs only replace the release's files.
- GitHub Pages is not used: this repository's site serves the Flatpak repository.

### The repositories and the key

- `repo_gpgcheck=1` makes dnf and zypper refuse the package list unless the key signed
  `repomd.xml` (detached, armored `repomd.xml.asc`), and `gpgcheck=1` (dnf) / `pkg_gpgcheck=1`
  (zypper) the package. dnf imports the key from `gpgkey=` after showing its fingerprint and
  asking; zypper shows it with "trust always". The fingerprint is in both READMEs (this one and the top-level one) to compare with.
- `skip_if_unavailable=True` (as COPR's repositories have): if GitHub cannot be reached, dnf goes
  on with Fedora's own repositories instead of failing. `metadata_expire=6h`, as Fedora's updates
  repository. zypper's `autorefresh=1` reads the list before each update.
- One RSA 4096 key with SHA-512 self-signatures, no expiry and no subkeys: RPM 6's Sequoia-based
  checks on Fedora accept it, and so does Tumbleweed's RPM 4.20. The packages are signed with
  Fedora 44's `rpmsign` (RPM 6.0), in the RPM v4 header-signature form both RPMs read (checked).
  RPM 6 names an imported key `gpg-pubkey-<fingerprint>`, RPM 4 `gpg-pubkey-159445c2`.

### The package

- [Fedora's packaging guidelines](https://docs.fedoraproject.org/en-US/packaging-guidelines/):
  private architecture-specific files in `%{_libdir}/%{name}` (for a 64-bit package, not
  `/usr/lib`, which is only for multilib-exempt files), data in `%{_datadir}/%{name}`; the licence
  one SPDX expression; `%check` runs the tests; `desktop-file-validate` and `appstream-util
  validate-relax`. The guidelines' rules for Fedora's own packages, such as building from source
  and not bundling, are why this is not a Fedora package: sherpa-onnx is pinned to upstream's 2.0.1
  build on purpose (2.0.4 makes quiet English worse), the same files as every other NowCaption.
- sherpa-onnx's libraries stay as upstream built them: no stripping or debug package
  (`debug_package`, `__strip`, `__brp_strip*`), no `/usr/lib/.build-id` links (another package
  with the same library would clash), their sonames neither offered to other packages nor
  required from the system (`__provides_exclude_from`, `__requires_exclude`); they find each other
  through their own RPATH, which `check-rpaths` accepts. The packaged files are byte for byte the
  wheels'.
- One package for every Fedora release, as the pacman package is one for Arch: its Python code is
  the same everywhere, and its only native code is sherpa-onnx's upstream build (manylinux2014).
  The bytecode and sherpa-onnx's binding are included for each Python in `%pythons` (Python
  loads the one named for its own version), and `Requires: python3 >= first, python3 < after last`
  keeps it off a system whose python3 it has neither for. Built on the oldest supported Fedora
  (rpm 6.0.2), installed and tested on each one in the workflow.
- Fedora's tests run from a git repository (`%autosetup -S git`), as some of NowCaption's tests
  list files with git. NowCaption's core tests and the smoke test (two clips captioned at 6% word
  errors) run in `%check`, on the files in the build root, with this system's python3.
- Dependencies by name (Fedora) or by typelib (openSUSE, whose GObject libraries provide
  `typelib(Gtk) = 4.0` and so on), as the app loads GTK, libadwaita, GStreamer and
  gtk4-layer-shell through GObject introspection, and libpulse and fontconfig through ctypes:
  rpm's generators cannot see those. `pulseaudio-daemon` is the sound server (PipeWire's or
  PulseAudio), on both.
- rpmlint (Fedora 2.8, openSUSE 2.10): no errors, no warnings. The manual page is the Debian
  package's (`packaging/debian/debian/nowcaption.1`, in the release's files since 1.2.13).

### COPR or the Open Build Service instead

Either would host the same spec, but needs an account
of the owner's. COPR's rules ("What I can build in Copr") allow software under licences on
Fedora's allowed list (all of this package's are: CC-BY-4.0 for content, OFL-1.1
for fonts) and do not require Fedora's packaging guidelines. COPR builds without internet access
unless a build asks for it; only its source-package step downloads. This spec needs nothing more:
its sources are downloaded once (`spectool -g`, every one but the release's own checked by its
sha256 in `%prep`), and its source package (about 200 MB: the models and both architectures'
wheels) rebuilds with no network, as tested in a Fedora 45 container (`rpmbuild --rebuild
--define 'dist .fc45'`, `--network none`, `%check` included). The source-package step would be
COPR's "SCM" source with `packaging/rpm` as the subdirectory (the launcher is a file there), or a
source package the workflow makes and `copr-cli build` uploads (a COPR API token as a secret).
