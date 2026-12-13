This release is NowCaption's own apt repository for **Debian 13, Ubuntu 24.04 and 26.04, Linux
Mint 22, Pop!_OS 24.04 and Zorin OS 18** (amd64 and arm64), and other systems built on them. It is
not part of Debian or Ubuntu: NowCaption builds it from each release and signs it with the same key
as its Flatpak repository.

## Add it once

```sh
sudo wget -qO /etc/apt/keyrings/nowcaption.asc https://github.com/Techlm77/NowCaption/releases/download/apt-repo/nowcaption.asc
printf 'Types: deb\nURIs: https://github.com/Techlm77/NowCaption/releases/download/apt-repo/\nSuites: ./\nSigned-By: /etc/apt/keyrings/nowcaption.asc 04FF7B3C2EDD17A3822799E34A42F3B1159445C2\n' | sudo tee /etc/apt/sources.list.d/nowcaption.sources
printf 'Package: *\nPin: origin github.com\nPin-Priority: 100\n' | sudo tee /etc/apt/preferences.d/nowcaption
sudo apt update
sudo apt install nowcaption
```

The first line saves NowCaption's public key. The second adds the repository, and lets apt accept
it only when it is signed by the key with this fingerprint, `04FF 7B3C 2EDD 17A3 8227 99E3 4A42
F3B1 1594 45C2` (the same as in NowCaption's README and in
[packaging/debian/nowcaption.asc](https://github.com/Techlm77/NowCaption/blob/main/packaging/debian/nowcaption.asc)):
apt refuses the package list, and so the package, unless that key signed them. The third keeps
this repository from ever replacing one of your system's own packages, as Debian recommends for
repositories from elsewhere; NowCaption itself still installs and updates as usual.

Updates then come with the rest of the system: `sudo apt update && sudo apt upgrade`, or your
Software Updater.

Debian 12 and Ubuntu 22.04 (and Linux Mint 21) are not supported: their GTK and libadwaita are
older than NowCaption needs. The Flatpak and the AppImage work there.

## Uninstall

`sudo apt remove nowcaption` (your settings, history and downloaded languages stay in your home
folder). To take the repository out as well:

```sh
sudo rm /etc/apt/sources.list.d/nowcaption.sources /etc/apt/preferences.d/nowcaption /etc/apt/keyrings/nowcaption.asc
sudo apt update
```

## What is here

- `InRelease`, and `Release` with its signature `Release.gpg`: what apt reads first, signed.
- `Packages`, `Packages.gz` and `Packages.xz`: the package list.
- `nowcaption_<version>-<revision>_amd64.deb` and `_arm64.deb`: the newest packages only.
- `nowcaption.asc`: the public key.

How the package is built: [packaging/debian](https://github.com/Techlm77/NowCaption/tree/main/packaging/debian).
