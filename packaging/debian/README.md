# NowCaption's apt repository

NowCaption's own apt repository for Debian 13, Ubuntu 24.04 and 26.04, and the systems built on them
(Linux Mint 22, Pop!_OS 24.04, Zorin OS 18, ...), for amd64 and arm64. It is not part of Debian or
Ubuntu.

**To install NowCaption,** follow the [install guide](../../docs/INSTALL.md#debian-ubuntu-linux-mint-pop_os-zorin-os).
This page is for maintainers: [which systems](#which-systems) · [what gets installed](#what-gets-installed) ·
[releasing](#releasing) · [why it is built this way](#why-it-is-built-this-way) ·
[tested on desktops](#tested-on-desktops).

The install commands are in that guide and in the
[`apt-repo` release](https://github.com/Techlm77/NowCaption/releases/tag/apt-repo), whose text is
[release-notes.md](release-notes.md). Both must give the same commands: the tests check that.

| File | What it is |
|---|---|
| [debian/](debian/) | The `debian/` folder of a Debian package (debhelper 13): control, rules, copyright, the man page, lintian's overrides. |
| [build.sh](build.sh) | Builds the package from a release's source: downloads and checks what [downloads.txt](downloads.txt) lists, writes `debian/changelog` for the version, runs `dpkg-buildpackage` (with the tests) and lintian. |
| [downloads.txt](downloads.txt) | The models and sherpa-onnx's wheels for each architecture, each with its sha256. |
| [nowcaption.sh](nowcaption.sh) | `/usr/bin/nowcaption`. |
| [check-layer-shell.py](check-layer-shell.py) | Run by check-installed.sh: which gtk4-layer-shell loads, the system's or NowCaption's own. |
| [check-installed.sh](check-installed.sh) | Checks an installed package: [the pacman package's smoke test](../arch/smoke-test.py) with the launcher's paths (two clips captioned through the captioner and through the app's recognition thread), `--help`, `dpkg --verify`, the bytecode, the libraries. |
| [nowcaption.asc](nowcaption.asc) | The public key. Fingerprint `04FF7B3C2EDD17A3822799E34A42F3B1159445C2`, the key that signs the Flatpak repository and the pacman repository too. |
| [release-notes.md](release-notes.md) | The text of the `apt-repo` release. |

[`.github/workflows/apt-repo.yml`](../../.github/workflows/apt-repo.yml) builds, tests, signs and
publishes the package.

## Which systems

The package needs what NowCaption itself needs from the system: GTK 4.12 and libadwaita 1.5 (the
app checks both when it starts), Python 3.12 or newer, PyGObject and NumPy. Checked against each
release's own archive in December 2026:

| Release | GTK | libadwaita | Python | gtk4-layer-shell | Package |
|---|---|---|---|---|---|
| Debian 13 | 4.18.6 | 1.7.6 | 3.13.5 | 1.0.4 | yes |
| Ubuntu 26.04 | 4.22.4 | 1.9.1 | 3.14.3 | 1.3.0 | yes |
| Ubuntu 24.04 (Linux Mint 22, Pop!_OS 24.04, Zorin OS 18) | 4.14.5 | 1.5.0 | 3.12.3 | none | yes, with NowCaption's own gtk4-layer-shell |
| Debian 12 | 4.8.3 | 1.2.2 | 3.11.2 | none | no |
| Ubuntu 22.04 (Linux Mint 21) | 4.6.9 | 1.1.7 | 3.10.6 | none | no |

Debian 12 and Ubuntu 22.04 would need newer GTK and libadwaita than they have, so they are left
out: the Flatpak (with its own runtime) and the AppImage (which brings GTK, libadwaita and, before
glibc 2.39, its own C library) work there.

### gtk4-layer-shell

It docks the captions on desktops with layer shell (KDE Plasma, COSMIC, Sway, Hyprland, ...).

- **Which copy:** the system's wherever there is one (Debian 13: 1.0.4, Ubuntu 26.04: 1.3.0; the package
  recommends it), else NowCaption's own.
- **NowCaption's own:** Ubuntu 24.04 has no package of it, so the package brings gtk4-layer-shell
  1.3.0, built from its tag's source (sha256 in [downloads.txt](downloads.txt)) with the AppImage's
  options, in `/usr/lib/nowcaption/gtk4-layer-shell` (the library and its typelib).
- **How it is chosen:** on Wayland, when neither ldconfig's cache nor the folders launch.py searches
  have a `libgtk4-layer-shell.so.0`, [nowcaption.sh](nowcaption.sh) preloads NowCaption's own and puts
  its typelib first on `GI_TYPELIB_PATH`, as the AppImage's AppRun does. It also sets
  `NOWCAPTION_REEXEC` and `NOWCAPTION_HOST_LD_PRELOAD`, which launch.py already reads: it then does not
  preload again, and takes the library out of `LD_PRELOAD` for programs NowCaption starts (a browser
  opened from About).
- **Elsewhere** it changes nothing, and launch.py finds the system's copy as in every other package.
  launch.py itself is unchanged, so the Flatpak, the AppImage and the pacman and RPM packages behave as
  before. `GI_TYPELIB_PATH` stays set for programs NowCaption starts; it only adds a folder with this
  one typelib.
- **Tested in containers** ([check-layer-shell.py](check-layer-shell.py), run by check-installed.sh
  through the installed launcher): Ubuntu 24.04 loads NowCaption's 1.3.0, Debian 13 the system's 1.0.4,
  Ubuntu 26.04 the system's 1.3.0, one copy each time.

### Architectures

Both amd64 and arm64: sherpa-onnx has wheels for both, and GitHub has runners for both, so each
package is built and tested on its own architecture. 32-bit ARM (armhf) is left out for now:
sherpa-onnx has wheels for it, but GitHub has no runner that runs 32-bit ARM code to build and test
the package on.

## What gets installed

| Path | What |
|---|---|
| `/usr/bin/nowcaption` | Sets `PYTHONPATH` to the next two folders, for NowCaption alone, and runs `python3 -m nowcaption`. |
| `/usr/share/nowcaption/nowcaption` | The app, as in the Flatpak's `/app/share/nowcaption`. Its bytecode is made when the package is installed, for the system's Python, and again when that Python changes. |
| `/usr/lib/nowcaption/gtk4-layer-shell` | NowCaption's own gtk4-layer-shell 1.3.0 and its typelib, used only where the system has none (see above). |
| `/usr/lib/nowcaption/vendor` | NowCaption's own copy of sherpa-onnx 2.0.1 (ONNX Runtime 1.28.2 inside): upstream's wheels, unpacked, with the binding for CPython 3.12, 3.13, 3.14 and 3.15. Never in Python's own folders. |
| `/usr/share/nowcaption/models`, `/usr/share/nowcaption/fonts` | The speech, punctuation and sound models, and the Chinese (Simplified and Traditional), Japanese and Devanagari fonts: the same as in the Flatpak. |
| `/usr/share/applications`, `metainfo`, `icons`, `man/man1` | The desktop file, metainfo and icon from `data/`, and a man page. |
| `/usr/share/doc/nowcaption` | `copyright` (every part and its licence, with the licence texts), MODEL-LICENSES.md, ONNX Runtime's third-party notices. |

Everything else comes from the system's own archive (`Depends` in [debian/control](debian/control)).
Language packs go in `~/.local/share/nowcaption/models` as in any other NowCaption, so removing
the package leaves them.

## Releasing

- Nothing here holds the version: `build.sh` takes it from the tag (and checks it against
  `pyproject.toml`) and writes `debian/changelog` itself. Pushing the `v*` tag builds that tag,
  tests it and publishes it as `<version>-1`, as the Flatpak, AppImage and pacman workflows do;
  the `apt-repo` release is never marked Latest.
- A rebuild of the same version (a packaging fix): run the workflow by hand, *Actions > Debian and
  Ubuntu repository > Run workflow*, with `publish` ticked. Leave `tag` empty for the newest
  release and `revision` empty for one more than the published one. Without `publish` it only
  builds, tests, signs and checks.
- Every Monday the workflow installs the published package from the repository, with the install guide's
  commands, on each release and architecture, and fails if anything in those releases broke it.
- When a supported release moves to a Python newer than 3.15 (or a new release is added): add
  that CPython's wheels to downloads.txt (sha256 from `https://pypi.org/pypi/sherpa-onnx/2.0.1/json`),
  to `PYTHONS` in debian/rules and to the `python3` range in debian/control. The tests check that
  the three agree.
- Versions stay numbers and dots: no epoch, `~` or `+`, which GitHub would rename in a file name.
- Only the newest packages are kept, as the package list names only them. Someone who refreshed the
  list before an update and installs after it gets a "404 Not Found" from apt until they run
  `sudo apt update` again.

To build it yourself in a clean container (no signing, nothing installed on the host):

```sh
docker run --rm -it -v "$PWD:/src:ro" ubuntu:24.04 bash -c '
  apt-get update && apt-get install -y --no-install-recommends ca-certificates curl git lintian dpkg-dev &&
  apt-get build-dep -y /src/packaging/debian && useradd -m b && cd /home/b &&
  runuser -u b -- git clone -q --depth 1 --branch v1.2.12 https://github.com/Techlm77/NowCaption.git nc &&
  runuser -u b -- /src/packaging/debian/build.sh nc 1.2.12 1 && ls -l *.deb'
```

## Why it is built this way

Checked in December 2026 against apt's and Debian's own documentation (the manual pages of apt 3.0
in Debian 13, the Debian wiki, Debian Policy and the tools' manuals) and tested with apt 2.8
(Ubuntu 24.04, gpgv), 3.0 (Debian 13, sqv) and 3.2 (Ubuntu 26.04).

### The repository on a GitHub release

- A release's files have names without folders, so this is a
  [flat repository](https://wiki.debian.org/DebianRepository/Format#Flat_Repository_Format):
  `Packages`, `Release` and the packages side by side, written `Suites: ./` with no `Components`, as
  [sources.list(5)](https://manpages.debian.org/trixie/apt/sources.list.5.en.html) says for a suite
  that is an exact path. One `Packages` lists both architectures; apt takes its own. The
  conventional `dists/` and `pool/` layout, and `Acquire-By-Hash` (which makes apt fetch lists from
  `by-hash/SHA256/<sum>` so a list being replaced never mismatches its `InRelease`), both need
  folders, so they would need a web host instead of a release. The cost: during the few seconds a
  publish takes, an `apt update` can see the new list with the old `InRelease` and report a hash
  mismatch; the next `apt update` is fine. The workflow uploads in the order that keeps this window
  short (packages, lists, `Release`, `InRelease` last, old packages only then).
- `Release` has `Origin`, `Label`, `Suite` and `Codename` (all `NowCaption`/`nowcaption`, never
  `stable`, so pins on Debian's suites cannot match it), `Architectures`, `Date` and SHA256 sums, as
  the [repository format](https://wiki.debian.org/DebianRepository/Format#A.22Release.22_files)
  asks; it is signed both inline (`InRelease`) and detached (`Release.gpg`), with SHA-512, as
  [apt-secure(8)](https://manpages.debian.org/trixie/apt/apt-secure.8.en.html) describes. No
  `Valid-Until`: a repository that changes only with releases would need re-signing on a timer, and a
  missed one would stop every user's `apt update`.
- apt asks for `.../apt-repo/./InRelease` (the `./` is the suite) and follows GitHub's redirect to
  its file host, a new address each time with `Cache-Control: no-cache`; GitHub drops the `./`.
  Tested against the live `arch-repo` release, and in containers against a stand-in that redirects
  the same way: install, an update to a new revision, and refusals of a changed list, a list signed
  by another key, and a key file swapped for another key.
- GitHub renames release files whose names have characters other than letters, digits, `.`, `_`
  and `-`; the workflow refuses to publish such a name. The repository's files are replaced in place,
  so the `apt-repo` release must stay editable (not one of GitHub's immutable releases).

### The key and the `.sources` file

- [sources.list(5)](https://manpages.debian.org/trixie/apt/sources.list.5.en.html): third-party
  repositories go in `/etc/apt/sources.list.d` (deb822 `.sources` files; names only of letters,
  digits, `_`, `-` and `.`), and keyrings the administrator adds go in `/etc/apt/keyrings`.
  `Signed-By` takes keyring files and fingerprints that select keys from them: the install commands give both,
  so apt accepts this repository only when it is signed by `04FF...45C2`, even if the file had
  another key in it (tested: refused), as `pacman-key --lsign-key` does for the pacman repository.
  `apt-key` and `trusted.gpg.d` are not used (the
  [Debian wiki](https://wiki.debian.org/DebianRepository/UseThirdParty) says a third-party key must
  not go there).
- [apt-secure(8)](https://manpages.debian.org/trixie/apt/apt-secure.8.en.html) in apt 3.0: an
  ASCII-armored key must end in `.asc`. The key is that file as published, so nothing is needed to
  convert it (the Debian wiki still asks for a binary keyring, from before apt read `.asc` files;
  apt 2.8, 3.0 and 3.2 all read it, and sqv in Debian 13 accepts the key: RSA 4096, self-signed
  with SHA-512). `wget` writes it: fresh desktop installs of Debian 13, Ubuntu 24.04, Linux Mint
  22.3 and Pop!_OS 24.04 all have wget, while Debian and Ubuntu have no curl.
- The key could also be put in the `.sources` file itself (apt 2.4 and newer, which apt-secure(8)
  suggests), but then a user could not easily see which key it is; a separate file and its
  fingerprint in the `.sources` file are as safe and easy to check.
- [Debian wiki: UseThirdParty](https://wiki.debian.org/DebianRepository/UseThirdParty) asks for a
  pin with a user-controlled origin and `Pin-Priority` 100: `/etc/apt/preferences.d/nowcaption`
  gives `origin github.com` priority 100, so nothing from this repository can ever replace a package
  of Debian's or Ubuntu's (their 500 wins), while `nowcaption` itself, found only here, installs and
  updates as usual (tested). It would also lower other apt repositories served from github.com
  itself to 100; those are rare, and GitHub Pages (`*.github.io`) is another host.
- **No keyring package, for now** (the wiki and apt-secure(8) suggest one, for key changes): as for
  the pacman repository, the key is RSA 4096 with no expiry and no subkeys. If it ever has to
  change, a `nowcaption-archive-keyring` package signed by the old key is the way to move people
  across.

### The package

- A real `debian/` folder with debhelper 13 (`dh`), so the parts Debian's tools know are done the
  usual way: `dh_python3` makes the app's bytecode in `postinst` for the system's Python (and
  `rtupdate` again when that Python changes; [Python Policy](https://www.debian.org/doc/packaging-manuals/python-policy/):
  no `.pyc` files in packages), `py3clean` removes it in `prerm`, so removing the package leaves no
  folder behind (tested); `dh_shlibdeps` works out the C++ and C libraries sherpa-onnx's files need;
  `dh_installman`, `dh_compress`, `dh_fixperms`, `dh_md5sums` (for `dpkg --verify`).
- **sherpa-onnx's bindings.** The wheels' binding for each CPython from 3.12 to 3.15 sits in one
  private folder (Python loads the one named for itself), and `Depends: python3 (>= 3.12~), python3
  (<< 3.16)` keeps the package from being installed where none would load. So one package serves
  Debian 13's 3.13, Ubuntu 24.04's 3.12 and 26.04's 3.14, and an upgrade from one release to the next
  keeps working: Debian and Ubuntu never change Python's minor version within a release, and the
  next ones (3.14, 3.15) are already there. sherpa-onnx's own six Python files are not
  byte-compiled at install: `dh_python3` would tie them to the build's Python (it added
  `python3.12`), and Python compiles them in 7 ms at start.
- **Two changes to upstream's files**, both what Debian's tools would do: the libraries are
  stripped (symbol tables only, as `dh_strip` does; before patchelf, since strip can break a file
  patchelf changed), and each binding's own copy of alsa-lib (5.5 MB, with debug information; only
  sherpa-onnx's microphone examples use it) is replaced by the system's `libasound.so.2`
  (`patchelf --replace-needed`, the reverse of what the wheels' auditwheel did). Debian Policy 4.13
  asks for the system's libraries instead of copies, and it leaves no LGPL library copy in the package.
- **One package for all three releases**, built on the oldest (Ubuntu 24.04), so the versions
  `dh_shlibdeps` asks for are in all of them. Every name in `Depends` is in all three archives
  (checked); the tests install it on each with apt. The system's gtk4-layer-shell is `Recommends`,
  since Ubuntu 24.04 has none and apt skips a recommendation it cannot find (the package's own copy
  is used there); the sound server
  (`pipewire-pulse | pulseaudio`) too, as Debian Policy 7.2 suggests for what all but unusual
  installations have. Compressed with xz.
- [debian/copyright](debian/copyright) is in the
  [machine-readable format](https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/),
  with each model, the font, sherpa-onnx (and what its binding contains: kaldi-native-fbank,
  kaldi-decoder, OpenFst, simple-sentencepiece, pybind11, nlohmann/json, utf8proc, fastcluster, as
  its `CMakeLists.txt` builds them), ONNX Runtime and gtk4-layer-shell (with the layer shell
  protocol's HPND licence). Licence texts are included in full except
  Apache-2.0, which every one of these systems has in `/usr/share/common-licenses` (Debian 13 has
  the CC ones too, Ubuntu does not). sherpa-onnx 2.0 no longer contains espeak-ng (GPL).
- [lintian](https://lintian.debian.org/) 2.117 (Ubuntu 24.04), 2.122 (Debian 13) and 2.129 (Ubuntu
  26.04): no errors or warnings. The overrides, each with its reason in
  [debian/nowcaption.lintian-overrides](debian/nowcaption.lintian-overrides), are for sherpa-onnx
  being upstream's build, the app's own font, the notices kept beside each model, and the
  repository not being Debian's archive.
- The build runs as a user of its own; `dpkg-buildpackage` runs NowCaption's core tests and the
  smoke test against the files about to be packaged (`override_dh_auto_test`), and the workflow
  then installs the package with apt on Debian 13, Ubuntu 24.04 and 26.04, on both architectures,
  and runs [check-installed.sh](check-installed.sh) before anything is signed. `SOURCE_DATE_EPOCH`
  is the release commit's date.

### GitHub Actions

The workflow follows GitHub's [security hardening guide](https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions),
as the pacman workflow does: actions pinned by commit, containers by digest; read-only permissions
except the publishing job; inputs reach scripts only through environment variables; checkouts keep
no credentials; the signing key exists only in the job that signs, which runs only Debian's tools
(gpg, apt-ftparchive, apt), and is never printed. The tests check these rules.

## Tested on desktops

On 13 December 2026, in fresh, fully updated VMs, with the install commands as written against the live
repository (1.2.14-1): Debian 13 (GNOME 48), Ubuntu 24.04 (GNOME 46), Linux Mint 22.3 (Cinnamon 6.6,
with i386 enabled) and Pop!_OS 24.04 (COSMIC 1.12).

**On each:**

- no warning from `apt update`, and the app found in the desktop's own launcher;
- 93 to 95 words in 100 right on the test clips (from the desktop's sound);
- the launch options, More options, and sound labels on screen and in the history;
- a language downloaded into `~/.local/share/nowcaption/models`;
- `apt remove` plus the repository's removal leaving nothing behind.

**Docking:**

- The captions float on GNOME and on Cinnamon (X11), which have no layer shell.
- On Pop!_OS's COSMIC they floated with 1.2.14-1. With 1.2.14-2, which brings its own
  gtk4-layer-shell, they **dock** there (the lab's dock check: "Docked at the bottom" gives a full-width
  strip above COSMIC's dock, 94 words in 100 right, all other checks passed).
- Docking with the system's copy (Debian 13 or Ubuntu 26.04 with KDE Plasma, Sway or Hyprland) is
  untested on a desktop; the containers check that it is the copy that loads there.
