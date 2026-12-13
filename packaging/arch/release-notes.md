This release is NowCaption's own pacman repository for **Arch Linux, CachyOS, EndeavourOS and
Manjaro** (x86_64). It is not an official Arch Linux repository and not the AUR: NowCaption
builds it from each release and signs it with the same key as its Flatpak repository.

## Add it once

```sh
curl -fsSL https://github.com/Techlm77/NowCaption/releases/download/arch-repo/nowcaption.asc | sudo pacman-key --add -
sudo pacman-key --lsign-key 04FF7B3C2EDD17A3822799E34A42F3B1159445C2
printf '\n[nowcaption]\nSigLevel = Required\nServer = https://github.com/Techlm77/NowCaption/releases/download/arch-repo\n' | sudo tee -a /etc/pacman.conf
sudo pacman -Syu nowcaption
```

The first line adds NowCaption's public key to pacman's keyring. The second trusts only the key
with this fingerprint, `04FF 7B3C 2EDD 17A3 8227 99E3 4A42 F3B1 1594 45C2` (the same as in
NowCaption's README and in
[packaging/arch/nowcaption.asc](https://github.com/Techlm77/NowCaption/blob/main/packaging/arch/nowcaption.asc)),
so a different key would not be trusted. `SigLevel = Required` makes pacman refuse both the
package list and the package unless that key signed them.

Updates then come with the rest of the system: `sudo pacman -Syu`.

To uninstall: `sudo pacman -R nowcaption` (your settings, history and downloaded languages stay
in your home folder). To remove the repository as well, delete the `[nowcaption]` lines from
`/etc/pacman.conf` and run `sudo pacman-key --delete 04FF7B3C2EDD17A3822799E34A42F3B1159445C2`.

## What is here

- `nowcaption.db`, `nowcaption.files` and their `.sig` files: the package list pacman reads.
- `nowcaption-<version>-<release>-x86_64.pkg.tar.zst` and its `.sig`: the newest package only.
- `nowcaption.asc`: the public key.

How the package is built: [packaging/arch](https://github.com/Techlm77/NowCaption/tree/main/packaging/arch).
