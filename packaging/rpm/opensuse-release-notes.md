This release is NowCaption's own zypper repository for **openSUSE Tumbleweed** (x86_64 and
aarch64). It is not an official openSUSE repository and not on the Open Build Service: NowCaption
builds it from each release and signs it with the same key as its Flatpak repository.

## Add it once

```sh
sudo zypper addrepo https://github.com/Techlm77/NowCaption/releases/download/opensuse-repo/repodata/nowcaption.repo
sudo zypper install nowcaption
```

The first line adds the repository ([nowcaption.repo](https://github.com/Techlm77/NowCaption/blob/main/packaging/rpm/opensuse.repo)).
The second installs NowCaption. zypper first shows NowCaption's key and asks whether to trust it:
answer `a` (trust always) only if its fingerprint is `04FF 7B3C 2EDD 17A3 8227 99E3 4A42 F3B1 1594 45C2`
(the same as in NowCaption's README and in
[packaging/arch/nowcaption.asc](https://github.com/Techlm77/NowCaption/blob/main/packaging/arch/nowcaption.asc)).
zypper then refuses both the package list (`repo_gpgcheck`) and the package (`pkg_gpgcheck`)
unless that key signed them.

Updates then come with the rest of the system: `sudo zypper dup`.

To uninstall: `sudo zypper remove nowcaption` (your settings, history and downloaded languages stay
in your home folder). To remove the repository as well: `sudo zypper removerepo nowcaption` and
`sudo rpm -e gpg-pubkey-159445c2-6acc3058`.

## What is here

- `repomd.xml` and its signature `repomd.xml.asc`, and the lists it names (`*-primary.xml.zst`
  and so on): the package list zypper reads. They are in this release, whose tag ends in
  `/repodata`, because zypper reads them from `<repository>/repodata/`.
- `nowcaption-<version>-<release>.x86_64.rpm` and `.aarch64.rpm`: the newest package, and for a
  few hours after an update the one before.
- `nowcaption.repo`, and the public key as `nowcaption.asc` and `repomd.xml.key`.

How the package is built: [packaging/rpm](https://github.com/Techlm77/NowCaption/tree/main/packaging/rpm).
