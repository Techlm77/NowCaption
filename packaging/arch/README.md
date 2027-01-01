# NowCaption's pacman repository

NowCaption's own pacman repository for Arch Linux, CachyOS, EndeavourOS and Manjaro (x86_64). It
is not an official Arch Linux repository and not the AUR.

**To install NowCaption,** follow the [install guide](../../docs/INSTALL.md#arch-linux-cachyos-endeavouros-manjaro).
This page is for maintainers: [what gets installed](#what-gets-installed) · [releasing](#releasing) ·
[why it is built this way](#why-it-is-built-this-way).

The install commands are in that guide and in the
[`arch-repo` release](https://github.com/Techlm77/NowCaption/releases/tag/arch-repo), whose text is
[release-notes.md](release-notes.md). Both must give the same commands: the tests check that.

| File | What it is |
|---|---|
| [PKGBUILD](PKGBUILD) | Builds the `nowcaption` package from a release tag. |
| [nowcaption.sh](nowcaption.sh) | `/usr/bin/nowcaption`. |
| [smoke-test.py](smoke-test.py) | Checks a build without a display, audio devices or the network: captions two test clips, runs the sound model, finds the font, loads every library. |
| [nowcaption.asc](nowcaption.asc) | The public key. Fingerprint `04FF7B3C2EDD17A3822799E34A42F3B1159445C2`, the key that signs the Flatpak repository too. |
| [release-notes.md](release-notes.md) | The text of the `arch-repo` release. |

[`.github/workflows/arch-repo.yml`](../../.github/workflows/arch-repo.yml) builds, signs and
publishes the package.

## What gets installed

| Path | What |
|---|---|
| `/usr/bin/nowcaption` | Sets `PYTHONPATH` to the next two folders, for NowCaption alone, and runs `python3 -m nowcaption`. |
| `/usr/share/nowcaption/nowcaption` | The app, as in the Flatpak's `/app/share/nowcaption`, with bytecode. |
| `/usr/lib/nowcaption/vendor` | NowCaption's own copy of sherpa-onnx 2.0.1 (ONNX Runtime 1.28.2 inside): upstream's wheels, unpacked, with the binding for CPython 3.14 and 3.15. Never in Python's site-packages. |
| `/usr/share/nowcaption/models`, `/usr/share/nowcaption/fonts` | The speech, punctuation and sound models, and the Chinese (Simplified and Traditional), Japanese and Devanagari fonts: the same as in the Flatpak. |
| `/usr/share/applications`, `metainfo`, `icons` | The desktop file, metainfo and icon from `data/`. |
| `/usr/share/licenses/nowcaption` | NowCaption's licence, MODEL-LICENSES.md, the font's OFL, ONNX Runtime's licence and third-party notices, the sound model's licences. |

Everything else comes from Arch's repositories (the `depends` list). Language packs go in
`~/.local/share/nowcaption/models` as in any other NowCaption, so removing the package leaves them.

## Releasing

- A release changes `pkgver` here along with the other version numbers (`tests/packaging/test_version.py`
  checks it). Pushing the `v*` tag builds that tag and publishes it, as the Flatpak and AppImage
  workflows do; the `arch-repo` release is never marked Latest.
- A rebuild of the same version (a PKGBUILD fix, or Arch's Python moved on): run the workflow by
  hand, *Actions > Arch Linux repository > Run workflow*, with `publish` ticked. Leave `tag` empty
  for the newest release and `pkgrel` empty for one more than the published one. Without `publish`
  it only builds, signs and checks.
- Every Monday the workflow compares Arch's Python with the one the published package was built
  with. When they differ, it rebuilds (`pkgrel` + 1) and publishes, so the bytecode matches.
  When Arch's Python has no sherpa-onnx binding in `_pythons`, the run fails and says so: add that
  CPython's wheel (its sha256 from `https://pypi.org/pypi/sherpa-onnx/2.0.1/json`) to `_wheels`,
  `source_x86_64` and `sha256sums_x86_64`. Keep the previous Python's wheel until Manjaro's stable
  branch has moved too (it follows Arch a few weeks later).
- Versions stay numbers and dots, and the package never gets an `epoch`: pacman's file name would
  then have a `:`, which GitHub renames in release files.
- Only the newest package is kept, as the package list names only it. Someone who refreshed the
  list before an update and installs after it gets a "not found" from pacman until they run
  `sudo pacman -Syu` again.

To build it yourself in a clean Arch container (no signing, nothing installed on the host):

```sh
docker run --rm -it -v "$PWD/packaging/arch:/src:ro" archlinux:base-devel bash -c '
  pacman -Syu --noconfirm git namcap && useradd -m b && cp -r /src /home/b/arch && chown -R b /home/b/arch &&
  cd /home/b/arch && pacman -S --noconfirm --needed $(runuser -u b -- makepkg --printsrcinfo |
  sed -n "s/^\t\(make\)\{0,1\}depends = //p") && runuser -u b -- makepkg && namcap *.pkg.tar.zst'
```

## Why it is built this way

Checked in December 2026 against Arch's own documentation (the ArchWiki read offline from the
`arch-wiki-docs` package, snapshot 2026-11-01, and the pacman 7.1 manual pages) and against other
projects that run their own pacman repositories.

### The repository and its key

- [Unofficial user repositories](https://wiki.archlinux.org/index.php?title=Unofficial_user_repositories&oldid=888941):
  signed repositories give the key's full ID (the wiki flags Sublime Text's 8-digit ID as "not
  secure"), and users add the repository to `pacman.conf` and the key with
  [pacman/Package signing](https://wiki.archlinux.org/index.php?title=Pacman/Package_signing&oldid=866946)
  § Adding unofficial keys: `pacman-key --add` a key file, then `pacman-key --lsign-key`. The
  instructions use the full fingerprint, so `--lsign-key` trusts only that key even if the
  downloaded file held another.
- Pacman's default `SigLevel = Required DatabaseOptional` checks packages but lets an unsigned
  package list through. The repository's own `SigLevel = Required` requires the list's signature
  too, as [ArchZFS](https://github.com/archzfs/archzfs/releases/tag/experimental) does. Tested: a
  changed list, or one without its `.sig`, is refused.
- [repo-add(8)](https://man.archlinux.org/man/repo-add.8) (pacman 7.1): `--sign` signs the package
  list (`.db`) and the file list (`.files`); package signatures are no longer put in the list unless
  `--include-sigs`, so each package's `.sig` is published beside it, as pacman fetches it.
- The `[nowcaption]` section goes at the end of `pacman.conf`: pacman takes a package from the
  first repository that has it, so this repository can never replace one of Arch's own packages.
- Other projects: Sublime Text publishes a key file, `pacman-key --add` and `--lsign-key`, and a
  `pacman.conf` section ([its instructions](https://www.sublimetext.com/docs/linux_repositories.html));
  QOwnNotes a key file and the full key ID; ArchZFS serves its repository from a permanent GitHub
  release with signed packages and lists, the lists as real files (not links), and only the newest
  packages; archlinuxcn and chaotic-aur ship keyring packages (such as
  [archlinuxcn-keyring](https://github.com/archlinuxcn/archlinuxcn-keyring)), and ArchZFS is
  making one.
- **No keyring package, for now.** Keyring packages exist for many packagers' keys, revocations
  and rotations. NowCaption has one key, RSA 4096 with no expiry and no subkeys, so a user's one
  `--lsign-key` stays valid, and a keyring package would still need that first trust step. If the
  key ever has to change: sign the new key with the old one, publish both here for a time, and then
  a small `nowcaption-keyring` package (signed with the old key) is the way to move people across.
- The key is not on a keyserver: keys.openpgp.org publishes a key's name only after a mail to its
  address, and this key's address is GitHub's no-reply one. The key file in the release, the same
  file in this folder, and the fingerprint in both READMEs (this one and the top-level one) are how users get and check it.

### The package

- [Arch package guidelines](https://wiki.archlinux.org/index.php?title=Arch_package_guidelines&oldid=872747):
  private libraries in `/usr/lib/$pkgname`, data in `/usr/share/$pkgname`; HTTPS sources; tags
  can be moved, so the workflow checks that the source it built is the commit the tag named when
  the run started; every direct dependency listed (namcap's suggestions were added: `graphene`,
  `glibc`, `libgcc`, `libstdc++`); reproducible builds with `SOURCE_DATE_EPOCH`. Two builds of
  1.2.11 with the same date gave the same files.
- [PKGBUILD](https://wiki.archlinux.org/index.php?title=PKGBUILD&oldid=882712) and PKGBUILD(5):
  the licence is one SPDX expression (`MIT AND Apache-2.0 AND BSD-2-Clause AND BSD-3-Clause AND
  CC-BY-4.0 AND LGPL-2.1-or-later AND MPL-2.0 AND OFL-1.1`); the MIT, BSD and OFL texts are installed since only common licences come
  with Arch's `licenses` package; architecture-specific downloads go in `source_x86_64`; the wheels
  are in `noextract`, as makepkg would otherwise unpack them over each other.
- Python package guidelines (the English page is missing from the offline snapshot; read in its
  [Portuguese translation](https://wiki.archlinux.org/index.php?title=Python_package_guidelines_(Portugu%C3%AAs)&oldid=884309)):
  an application is named after itself, not `python-…`; a package with C extensions is
  architecture-specific; PyPI files come from its stable `files.pythonhosted.org/packages/<python
  tag>/<letter>/<name>/` addresses; the Python version is never written into the build steps.
  Wheels as sources are for software that cannot reasonably be built from source: sherpa-onnx is
  pinned to upstream's 2.0.1 build on purpose (2.0.4 makes quiet English worse), the same files as
  the Flatpak and the AppImage, and Arch has no sherpa-onnx package. Python loads the extension
  named for its own version (`_sherpa_onnx.cpython-314-…so` or `…-315-…so`), so both live in one
  folder: tested with Python 3.14.10 and 3.15.3.
- [makepkg](https://wiki.archlinux.org/index.php?title=Makepkg&oldid=886871): never as root (the
  workflow builds as its own user); `PACKAGER` set for packages given to others; signing after the
  build with `gpg --detach-sign` and `repo-add --sign`. `options=(!strip !debug)`: sherpa-onnx's
  libraries are upstream's builds and stay as they are.
- [namcap](https://wiki.archlinux.org/index.php?title=Namcap&oldid=888908): no errors. Its
  remaining warnings are expected: sherpa-onnx's own libraries (not stripped, no full RELRO, links
  to libraries glibc now contains), optional modules of sherpa-onnx's `utils.py` that NowCaption
  never calls, `sherpa_onnx` itself (namcap does not look in the private folder), and dependencies
  it cannot see used (fontconfig and libpulse through ctypes, `pulsesrc` from gst-plugins-good, the
  sound server, `sh` for the launcher).
- A clean chroot (devtools' `extra-x86_64-build`, see DeveloperWiki:Building in a clean chroot)
  needs systemd-nspawn, which an unprivileged container cannot run. Each workflow run starts from a
  fresh `archlinux:base-devel` container and installs only the PKGBUILD's dependencies, which
  catches a missing dependency in the same way; `check()` runs NowCaption's core tests and the smoke
  test against the files about to be packaged.

### GitHub

- A release file's address redirects to a new address for every upload, sent with
  `Cache-Control: no-cache`, so pacman gets a new list as soon as it is uploaded. pacman follows the
  redirect (as with ArchZFS's repository).
- GitHub renames release files whose names have characters other than letters, digits, `.`, `_`
  and `-`; the workflow refuses to publish such a name.
- The repository's files are replaced in place on each update, so the `arch-repo` release must stay
  editable: if GitHub's immutable releases are ever turned on for this repository, updates to it
  would fail.
- `workflow_dispatch` only works for a workflow that is on the default branch, so a change to the
  workflow is tried out by running it from `main` with `publish` off.
- The workflow follows GitHub's [security hardening for GitHub Actions](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions):
  actions pinned by commit, containers by digest; read-only permissions except the publishing job;
  inputs reach scripts only through environment variables (no `${{ }}` in scripts); checkouts keep
  no credentials; the signing key exists only in the job that signs, which runs nothing from the
  source, and is never printed. The tests check these rules.
