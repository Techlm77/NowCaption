# Installing NowCaption

[Back to the README](../README.md)

Find your system, then follow its section. The Flatpak works on any distro; a package from your
distro's list updates with the rest of your system.

| Your system | How to install | Architectures |
|---|---|---|
| Any distro | [Flatpak](#flatpak) | x86_64, ARM64 |
| Ubuntu 22.04, Debian 12 and newer | [AppImage](#appimage) | x86_64, aarch64 |
| Arch Linux, CachyOS, EndeavourOS, Manjaro | [pacman](#arch-linux-cachyos-endeavouros-manjaro) | x86_64 |
| Debian 13, Ubuntu 24.04 and 26.04, Linux Mint 22, Pop!_OS 24.04, Zorin OS 18 | [apt](#debian-ubuntu-linux-mint-pop_os-zorin-os) | amd64, arm64 |
| Fedora 44 and 45 | [dnf](#fedora) | x86_64, aarch64 |
| openSUSE Tumbleweed | [zypper](#opensuse-tumbleweed) | x86_64, aarch64 |
| NixOS | Nix flake, see [NixOS](#nixos) | x86_64, aarch64 |

Debian 12, Ubuntu 22.04 and Linux Mint 21 are too old for the apt package: use the Flatpak or the
AppImage. [Tested on](#tested-on) lists every system NowCaption was tried on.

## Flatpak

```sh
flatpak install --user --from https://techlm77.github.io/NowCaption/nowcaption.flatpakref
```

- **Updates:** `flatpak update`, or your software centre.
- **Uninstall:** `flatpak uninstall io.github.Techlm77.NowCaption`.
- **From a file instead:** download a `.flatpak` from the
  [latest release](https://github.com/Techlm77/NowCaption/releases/latest) and run
  `flatpak install --user NowCaption-*.flatpak`.

**No Flatpak on your system yet?** Install it first:

- Ubuntu and Debian: `sudo apt install flatpak`, then log out and back in
- Arch, CachyOS and EndeavourOS: `sudo pacman -S flatpak`, then log out and back in
- NixOS: add `services.flatpak.enable = true;` to your configuration, then run
  `sudo nixos-rebuild switch`

## AppImage

1. Download `NowCaption-*-x86_64.AppImage` (or `aarch64`) from the
   [latest release](https://github.com/Techlm77/NowCaption/releases/latest).
2. Run `chmod +x NowCaption-*.AppImage`, then `./NowCaption-*.AppImage`.

It runs on Ubuntu 22.04, Debian 12 and newer. Gear Lever or AppImageUpdate can keep it up to date.
On NixOS, first add `programs.appimage = { enable = true; binfmt = true; };` to your configuration
and run `sudo nixos-rebuild switch`.

## Your distro's package manager

These are NowCaption's own repositories, not the AUR, a COPR or the Open Build Service. Updates come
with the rest of your system.

Each repository is signed with the same key as the Flatpak repository, and installs nothing that key
didn't sign. The key's fingerprint is `04FF 7B3C 2EDD 17A3 8227 99E3 4A42 F3B1 1594 45C2`.

### Arch Linux, CachyOS, EndeavourOS, Manjaro

```sh
curl -fsSL https://github.com/Techlm77/NowCaption/releases/download/arch-repo/nowcaption.asc | sudo pacman-key --add -
sudo pacman-key --lsign-key 04FF7B3C2EDD17A3822799E34A42F3B1159445C2
printf '\n[nowcaption]\nSigLevel = Required\nServer = https://github.com/Techlm77/NowCaption/releases/download/arch-repo\n' | sudo tee -a /etc/pacman.conf
sudo pacman -Syu nowcaption
```

- **Updates:** `sudo pacman -Syu`.
- **Uninstall:** `sudo pacman -R nowcaption`.
- **The key:** the second line trusts only NowCaption's key
  ([packaging/arch/nowcaption.asc](../packaging/arch/nowcaption.asc)).
- **How the package is built:** [packaging/arch](../packaging/arch/).

### Debian, Ubuntu, Linux Mint, Pop!_OS, Zorin OS

```sh
sudo wget -qO /etc/apt/keyrings/nowcaption.asc https://github.com/Techlm77/NowCaption/releases/download/apt-repo/nowcaption.asc
printf 'Types: deb\nURIs: https://github.com/Techlm77/NowCaption/releases/download/apt-repo/\nSuites: ./\nSigned-By: /etc/apt/keyrings/nowcaption.asc 04FF7B3C2EDD17A3822799E34A42F3B1159445C2\n' | sudo tee /etc/apt/sources.list.d/nowcaption.sources
printf 'Package: *\nPin: origin github.com\nPin-Priority: 100\n' | sudo tee /etc/apt/preferences.d/nowcaption
sudo apt update
sudo apt install nowcaption
```

- **Uninstall:** `sudo apt remove nowcaption`. To take the repository out as well:

```sh
sudo rm /etc/apt/sources.list.d/nowcaption.sources /etc/apt/preferences.d/nowcaption /etc/apt/keyrings/nowcaption.asc
sudo apt update
```

- **The key:** the second line trusts only NowCaption's key
  ([packaging/debian/nowcaption.asc](../packaging/debian/nowcaption.asc)). The third stops the
  repository from ever replacing one of your system's own packages.
- **Docking on Ubuntu 24.04** and the systems built on it: the package brings its own
  gtk4-layer-shell, so the captions can dock (on COSMIC and KDE Plasma, for example).
- **Tested** on Debian 13, Ubuntu 24.04, Linux Mint 22.3 and Pop!_OS 24.04 on 13 December 2026.
- **How the package is built:** [packaging/debian](../packaging/debian/).

### Fedora

```sh
sudo dnf config-manager addrepo --from-repofile=https://github.com/Techlm77/NowCaption/releases/download/fedora-repo/repodata/nowcaption.repo
sudo dnf install nowcaption
```

- **The key:** dnf asks once whether to import NowCaption's key. Answer `y` only if it shows
  `04FF 7B3C 2EDD 17A3 8227 99E3 4A42 F3B1 1594 45C2`.
- **Updates:** `sudo dnf upgrade`.
- **Uninstall:** `sudo dnf remove nowcaption`.
- **How the package is built:** [packaging/rpm](../packaging/rpm/).

### openSUSE Tumbleweed

```sh
sudo zypper addrepo https://github.com/Techlm77/NowCaption/releases/download/opensuse-repo/repodata/nowcaption.repo
sudo zypper install nowcaption
```

- **The key:** zypper asks whether to trust NowCaption's key. Answer `a` (trust always) only if it
  shows `04FF 7B3C 2EDD 17A3 8227 99E3 4A42 F3B1 1594 45C2`.
- **Updates:** `sudo zypper dup`.
- **Uninstall:** `sudo zypper remove nowcaption`.
- **How the package is built:** [packaging/rpm](../packaging/rpm/).

### NixOS

NowCaption is a Nix flake (not part of nixpkgs), with the same speech engine and models as the
packages above. Flakes are off by default. To turn them on, once, add this to
`/etc/nixos/configuration.nix` and run `sudo nixos-rebuild switch`:

```nix
nix.settings.experimental-features = [ "nix-command" "flakes" ];
```

Then install NowCaption for your user:

```sh
nix profile add github:Techlm77/NowCaption
```

- **Try it without installing:** `nix run github:Techlm77/NowCaption`.
- **Updates:** `nix profile upgrade NowCaption`.
- **Uninstall:** `nix profile remove NowCaption` (your settings and languages stay in your home folder).

**For the whole system**, in a configuration that is a flake (or use
`nixpkgs.overlays = [ inputs.nowcaption.overlays.default ];` and `pkgs.nowcaption`):

```nix
# flake.nix
inputs.nowcaption = {
  url = "github:Techlm77/NowCaption";
  inputs.nixpkgs.follows = "nixpkgs";
};
# your configuration (inputs passed in specialArgs)
environment.systemPackages = [ inputs.nowcaption.packages.${pkgs.stdenv.hostPlatform.system}.default ];
```

**Without flakes**, in `configuration.nix`, then `sudo nixos-rebuild switch`:

```nix
environment.systemPackages = [
  (pkgs.callPackage "${builtins.fetchTarball "https://github.com/Techlm77/NowCaption/archive/main.tar.gz"}/packaging/nix/package.nix" { })
];
```

The flake needs neither Flatpak nor AppImage support; to use those on NixOS, see
[Flatpak](#flatpak) and [AppImage](#appimage). Tested on NixOS 26.05 (GNOME) on 13 December 2026.
The package is [packaging/nix/package.nix](../packaging/nix/package.nix).

## Tested on

Every system below was installed fresh in a virtual machine, fully updated, and tested in November
and December 2026 with both the Flatpak and the AppImage. The tests covered installing, captioning
speech played on the desktop (90–94% of words right everywhere), the launch options, the windows and
docking. All passed.

- **Docks:** the captions can dock along an edge like a panel.
- **Floats:** they're an ordinary window, because the desktop has no way for apps to dock (GNOME,
  Cinnamon and every X11 session).

| Distro | Desktop environment | Window manager | Session | Flatpak | AppImage | Before installing |
|---|---|---|---|---|---|---|
| Ubuntu 26.04 LTS | GNOME 50 | Mutter 50 | Wayland | Floats | Floats | [Install Flatpak](#flatpak) |
| Ubuntu 24.04 LTS | GNOME 46 | Mutter 46 | Wayland | Floats | Floats | [Install Flatpak](#flatpak) |
| Ubuntu 22.04 LTS | GNOME 42 | Mutter 42 | Wayland, X11 | Floats | Floats | [Install Flatpak](#flatpak) |
| Debian 13 | GNOME 48 | Mutter 48 | Wayland | Floats | Floats | [Install Flatpak](#flatpak) |
| Debian 12 | GNOME 43 | Mutter 43 | Wayland | Floats | Floats | [Install Flatpak](#flatpak) |
| Fedora Workstation 45 | GNOME 51 | Mutter 51 | Wayland | Floats | Floats | – |
| Fedora KDE 45 | KDE Plasma 6.8 | KWin 6.8 | Wayland | Docks | Docks | – |
| Linux Mint 22.3 | Cinnamon 6.6 | Muffin 6.6 | X11 | Floats | Floats | – |
| Zorin OS 18.1 Core | GNOME 46 | Mutter 46 | Wayland | Floats | Floats | – |
| Pop!_OS 24.04 LTS | COSMIC 1.11 | cosmic-comp | Wayland | Floats (see below) | Docks | – |
| Arch Linux | KDE Plasma 6.8 | KWin 6.8 | Wayland | Docks | Docks | – |
| Arch Linux | GNOME 51 | Mutter 51 | Wayland | Floats | Floats | – |
| Arch Linux | – | Hyprland 0.57 | Wayland | Floats (see below) | Docks | [Install Flatpak](#flatpak) |
| Arch Linux | – | Sway 1.12 | Wayland | Floats (see below) | Docks | [Install Flatpak](#flatpak) |
| Arch Linux | – | Mango 0.19 | Wayland | Docks | Docks | [Install Flatpak](#flatpak) |
| CachyOS | KDE Plasma 6.8 | KWin 6.8 | Wayland | Docks | Docks | [Install Flatpak](#flatpak) |
| EndeavourOS | KDE Plasma 6.8 | KWin 6.8 | Wayland | Docks | Docks | [Install Flatpak](#flatpak) |
| Manjaro 26.1 | KDE Plasma 6.7 | KWin 6.7 | Wayland | Docks | Docks | – |
| openSUSE Tumbleweed | KDE Plasma 6.8 | KWin 6.8 | Wayland | Docks | Docks | – |
| Bazzite 45 | KDE Plasma 6.8 | KWin 6.8 | Wayland | Docks | Docks | – |
| SteamOS 3.9 (Desktop Mode) | KDE Plasma 6.7 | KWin 6.7 | X11 | Floats | Floats | – |
| NixOS 26.05 | GNOME 50 | Mutter 50 | Wayland | Floats | Floats | See [NixOS](#nixos) |

Installing Flatpak first is only needed for the Flatpak, not for the AppImage.

**COSMIC, Hyprland and Sway:** the Flatpak floats there, as these desktops keep docking from sandboxed
apps. The AppImage docks, and the Flatpak can too with one optional command: see
[Desktop notes](GUIDE.md#hyprland-sway-cosmic-and-labwc) in the user guide.
