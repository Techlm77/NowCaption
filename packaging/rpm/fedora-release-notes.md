This release is NowCaption's own dnf repository for **Fedora** (x86_64 and aarch64; one package
for every supported Fedora release, 44 and 45 now). It is not an official Fedora repository and
not a COPR: NowCaption builds it from each release and signs it with the same key as its Flatpak
repository.

## Add it once

```sh
sudo dnf config-manager addrepo --from-repofile=https://github.com/Techlm77/NowCaption/releases/download/fedora-repo/repodata/nowcaption.repo
sudo dnf install nowcaption
```

The first line adds the repository ([nowcaption.repo](https://github.com/Techlm77/NowCaption/blob/main/packaging/rpm/fedora.repo)).
The second installs NowCaption. dnf first asks whether to import NowCaption's key: answer `y`
only if the fingerprint it shows is `04FF 7B3C 2EDD 17A3 8227 99E3 4A42 F3B1 1594 45C2` (the same
as in NowCaption's README and in
[packaging/arch/nowcaption.asc](https://github.com/Techlm77/NowCaption/blob/main/packaging/arch/nowcaption.asc)).
dnf then refuses both the package list (`repo_gpgcheck`) and the package (`gpgcheck`) unless that
key signed them.

Updates then come with the rest of the system: `sudo dnf upgrade`, or GNOME Software / Discover.

To uninstall: `sudo dnf remove nowcaption` (your settings, history and downloaded languages stay in
your home folder). To remove the repository as well: `sudo rm /etc/yum.repos.d/nowcaption.repo`
and `sudo rpmkeys --delete 4a42f3b1159445c2`.

## What is here

- `repomd.xml` and its signature `repomd.xml.asc`, and the lists it names (`*-primary.xml.zst`
  and so on): the package list dnf reads. They are in this release, whose tag ends in
  `/repodata`, because dnf reads them from `<repository>/repodata/`.
- `nowcaption-<version>-<release>.x86_64.rpm` and `.aarch64.rpm`: the newest package, and for a
  few hours after an update the one before.
- `nowcaption.repo`, and the public key as `nowcaption.asc` (and `repomd.xml.key`).

How the package is built: [packaging/rpm](https://github.com/Techlm77/NowCaption/tree/main/packaging/rpm).
