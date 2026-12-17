# NowCaption

Live captions for Linux. NowCaption™ shows what is being said in videos, calls,
streams and games, or into your microphone, in a small window that floats over
your desktop. It is made for people who are deaf or hard of hearing.

**Website:** [nowcaption.co.uk](https://nowcaption.co.uk/) · **In a web browser:** [web.nowcaption.co.uk](https://web.nowcaption.co.uk/) · **For OBS Studio:** [NowCaption for OBS](https://github.com/Techlm77/nowcaption-obs) (Windows, macOS and Linux)

![NowCaption showing three lines of live captions](data/screenshots/captions.png)

- **Private.** Captions are made on your computer, offline. No account, and audio never leaves it.
  NowCaption only goes online when you ask it to download or update a language.
- **Accurate.** Punctuation and capital letters included. NowCaption's own speech model
  makes 2.7% word errors on clear speech, a third of upstream Live Captions' 8.1%, and
  13.0% on everyday speech from meetings, calls, podcasts, accents and noisy recordings
  ([benchmark](benchmark/)).
- **Light.** Runs on the CPU as speech arrives: since 1.2.2, about 7% of one CPU core for
  non-stop speech. No GPU needed.

## Install

```sh
flatpak install --user --from https://techlm77.github.io/NowCaption/nowcaption.flatpakref
```

Updates then arrive with `flatpak update` or your software centre. Works on x86_64
and ARM64. You can also download a `.flatpak` file from the
[latest release](https://github.com/Techlm77/NowCaption/releases/latest) and run
`flatpak install --user NowCaption-*.flatpak`.

To uninstall: `flatpak uninstall io.github.Techlm77.NowCaption`.

**AppImage:** download `NowCaption-*-x86_64.AppImage` (or `aarch64`) from the
[latest release](https://github.com/Techlm77/NowCaption/releases/latest), then run
`chmod +x NowCaption-*.AppImage` and `./NowCaption-*.AppImage`. It runs on Ubuntu 22.04,
Debian 12 and anything newer: on systems older than 2024 it brings its own C library.
Gear Lever or AppImageUpdate can keep it up to date.

### Arch Linux, CachyOS, EndeavourOS, Manjaro

NowCaption has its own pacman repository: not an official Arch Linux one, and not the AUR. It is
signed with the same key as NowCaption's Flatpak repository. Add it once and install:

```sh
curl -fsSL https://github.com/Techlm77/NowCaption/releases/download/arch-repo/nowcaption.asc | sudo pacman-key --add -
sudo pacman-key --lsign-key 04FF7B3C2EDD17A3822799E34A42F3B1159445C2
printf '\n[nowcaption]\nSigLevel = Required\nServer = https://github.com/Techlm77/NowCaption/releases/download/arch-repo\n' | sudo tee -a /etc/pacman.conf
sudo pacman -Syu nowcaption
```

The second line trusts only NowCaption's key, `04FF 7B3C 2EDD 17A3 8227 99E3 4A42 F3B1 1594 45C2`
([packaging/arch/nowcaption.asc](packaging/arch/nowcaption.asc)), and pacman then installs nothing
from this repository that the key did not sign. Updates come with the rest of the system:
`sudo pacman -Syu`. To uninstall: `sudo pacman -R nowcaption`. For x86_64; how the package is
built and published is in [packaging/arch](packaging/arch/).

### Debian, Ubuntu, Linux Mint, Pop!_OS, Zorin OS

NowCaption has its own apt repository for Debian 13, Ubuntu 24.04 and 26.04, and the systems built
on them, such as Linux Mint 22, Pop!_OS 24.04 and Zorin OS 18 (amd64 and arm64). It is not part of
Debian or Ubuntu, and it is signed with the same key as NowCaption's Flatpak repository. Add it
once and install:

```sh
sudo wget -qO /etc/apt/keyrings/nowcaption.asc https://github.com/Techlm77/NowCaption/releases/download/apt-repo/nowcaption.asc
printf 'Types: deb\nURIs: https://github.com/Techlm77/NowCaption/releases/download/apt-repo/\nSuites: ./\nSigned-By: /etc/apt/keyrings/nowcaption.asc 04FF7B3C2EDD17A3822799E34A42F3B1159445C2\n' | sudo tee /etc/apt/sources.list.d/nowcaption.sources
printf 'Package: *\nPin: origin github.com\nPin-Priority: 100\n' | sudo tee /etc/apt/preferences.d/nowcaption
sudo apt update
sudo apt install nowcaption
```

The second line trusts only NowCaption's key, `04FF 7B3C 2EDD 17A3 8227 99E3 4A42 F3B1 1594 45C2`
([packaging/debian/nowcaption.asc](packaging/debian/nowcaption.asc)), so apt installs nothing from
this repository that the key did not sign. The third keeps the repository from ever replacing one
of your system's own packages. Updates come with the rest of the system. To uninstall:
`sudo apt remove nowcaption`; to take the repository out as well:

```sh
sudo rm /etc/apt/sources.list.d/nowcaption.sources /etc/apt/preferences.d/nowcaption /etc/apt/keyrings/nowcaption.asc
sudo apt update
```

Debian 12, Ubuntu 22.04 and Linux Mint 21 are too old for it (their GTK and libadwaita): the
Flatpak and the AppImage work there. Where the system has no gtk4-layer-shell of its own (Ubuntu
24.04 and the systems built on it), the package brings one, so the captions dock there too: tested
on Pop!_OS's COSMIC, and the same goes for other desktops with layer shell, such as KDE Plasma. Tested with these commands on Debian 13, Ubuntu 24.04, Linux Mint 22.3 and Pop!_OS 24.04
on 13 December 2026. How the package is built and published is in [packaging/debian](packaging/debian/).

### Fedora

NowCaption has its own dnf repository: not an official Fedora one, and not a COPR. It is signed
with the same key as NowCaption's Flatpak repository. Add it once and install:

```sh
sudo dnf config-manager addrepo --from-repofile=https://github.com/Techlm77/NowCaption/releases/download/fedora-repo/repodata/nowcaption.repo
sudo dnf install nowcaption
```

dnf asks once whether to import NowCaption's key: answer `y` only if the fingerprint it shows is
`04FF 7B3C 2EDD 17A3 8227 99E3 4A42 F3B1 1594 45C2`. dnf then installs nothing from this
repository that the key did not sign. Updates come with the rest of the system: `sudo dnf upgrade`.
To uninstall: `sudo dnf remove nowcaption`. For Fedora 44 and 45, x86_64 and aarch64; how the
package is built and published is in [packaging/rpm](packaging/rpm/).

### openSUSE Tumbleweed

NowCaption has its own zypper repository: not an official openSUSE one, and not on the Open Build
Service. It is signed with the same key as NowCaption's Flatpak repository. Add it once and
install:

```sh
sudo zypper addrepo https://github.com/Techlm77/NowCaption/releases/download/opensuse-repo/repodata/nowcaption.repo
sudo zypper install nowcaption
```

zypper shows NowCaption's key and asks whether to trust it: answer `a` (trust always) only if its
fingerprint is `04FF 7B3C 2EDD 17A3 8227 99E3 4A42 F3B1 1594 45C2`. zypper then installs nothing
from this repository that the key did not sign. Updates come with the rest of the system:
`sudo zypper dup`. To uninstall: `sudo zypper remove nowcaption`. For x86_64 and aarch64; the same
[packaging/rpm](packaging/rpm/).

### NixOS

NowCaption is a Nix flake, built from this repository with the same speech engine (sherpa-onnx
2.0.1) and models as the packages above; it is not part of nixpkgs. Its commands need flakes, which
NixOS has but leaves off: add `nix.settings.experimental-features = [ "nix-command" "flakes" ];` to
`/etc/nixos/configuration.nix` and run `sudo nixos-rebuild switch` once. Then install it for your
user, with its entry in the app menu (listed there from your next login):

```sh
nix profile add github:Techlm77/NowCaption
```

`nix run github:Techlm77/NowCaption` starts it without installing it. Updates:
`nix profile upgrade NowCaption`. To uninstall: `nix profile remove NowCaption` (the menu entry goes
at your next login; your settings and downloaded languages stay in your home folder).

For the whole system, in a configuration that is a flake:

```nix
# flake.nix
inputs.nowcaption = {
  url = "github:Techlm77/NowCaption";
  inputs.nixpkgs.follows = "nixpkgs";
};
# your configuration (inputs passed in specialArgs)
environment.systemPackages = [ inputs.nowcaption.packages.${pkgs.stdenv.hostPlatform.system}.default ];
```

(or `nixpkgs.overlays = [ inputs.nowcaption.overlays.default ];` and `pkgs.nowcaption`). Without
flakes, a `configuration.nix` can build it from the source:

```nix
environment.systemPackages = [
  (pkgs.callPackage "${builtins.fetchTarball "https://github.com/Techlm77/NowCaption/archive/main.tar.gz"}/packaging/nix/package.nix" { })
];
```

Then `sudo nixos-rebuild switch`. For x86_64 and aarch64; the package is
[packaging/nix/package.nix](packaging/nix/package.nix). Tested with these commands on NixOS 26.05
(GNOME) on 13 December 2026.

## In a web browser

Not on Linux? [web.nowcaption.co.uk](https://web.nowcaption.co.uk/) runs the same speech models in
Chrome, Edge or Firefox, on Windows, ChromeOS, Android or Linux, in the same 22 languages.
Like the app, it makes the captions on your own device: the browser downloads a language's model
once and keeps it, there is no account, audio never leaves your device, and it works offline after
the first visit. It captions your microphone, the sound of a browser tab (Chrome and Edge) or your
whole computer's sound (Chrome and Edge on Windows), and can float the captions over other windows
(Chrome and Edge) or show them on a second screen.

I don't have any Apple devices to test it on, so Macs, iPhones and iPads (and Safari) are untested.
If something doesn't work there, or anywhere else, please
[open an issue](https://github.com/Techlm77/NowCaption/issues).

These browser captions started inside [chat.techlm77.co.uk](https://chat.techlm77.co.uk/), an
invite-only chat, where only its members could use them. Now they are free for everyone. The web
version's code is MIT licensed at [Techlm77/nowcaption-web](https://github.com/Techlm77/nowcaption-web),
and its [privacy page](https://web.nowcaption.co.uk/privacy.html) says exactly what it downloads.

## Languages

NowCaption understands English out of the box. Twenty-one more languages can be downloaded under
**More options… → Languages**, about 120 MB each:

Chinese (Mandarin), Croatian, Czech, Danish, Dutch, Finnish, French, German, Greek, Hungarian,
Italian, Japanese, Persian, Polish, Portuguese, Romanian, Russian, Slovak, Spanish, Swedish and
Ukrainian.

Japanese needs NowCaption 1.2.18 or later. It writes kanji and kana, and NowCaption brings its own
Japanese font for it, so it shows in Japanese shapes even on systems that have no Japanese font.
Since 1.2.19 it is written as Japanese is, with no space around numbers or English words (10月1日,
Tシャツ), and no row starts with a small kana or ー.

Persian needs NowCaption 1.2.16 or later, which shows right-to-left captions from the right.

Chinese (Mandarin) needs NowCaption 1.2.6 or later. It writes Simplified Chinese characters, and
NowCaption brings its own Chinese font, so they show even on systems that have none and look the
same on every system.

Choose the language being spoken under **Language spoken** and press **Apply**: captions switch
straight away, with no restart, and are written in that language with its own punctuation and
capital letters. Only that language's speech model is loaded, so NowCaption stays as light as
with English. **Check for updates** looks for newer versions of your languages, and **Remove** (the
bin button) frees a language's space. NowCaption goes online only when you press **Download**,
**Update** or **Check for updates**.

### Coming next

Every language has to pass the same four checks as English before it's released: fewer than 14
wrong words in every 100 on everyday speech, less than a fifth of one CPU core, under 380 MB of
memory and a download under 150 MB. Each one is trained only from freely licensed recordings
(CC0, CC BY or Apache-2.0).

- **Being trained:** Hebrew, then Turkish.
- **Planned, roughly in this order:** Bulgarian, Indonesian, Vietnamese, Catalan and Hindi.
- **To try after that:** Estonian, Latvian, Lithuanian, Slovenian, Norwegian (Bokmål) and Arabic.
- **Need a different accuracy check**, like Chinese, which counts wrong characters instead of
  wrong words: Korean and Thai.
- **Waiting for more freely licensed recordings:** Welsh, Irish and Maltese. Recordings
  donated to [Mozilla Common Voice](https://commonvoice.mozilla.org/) help most.

The order can change, and asking for a language moves it up. The live status and the full plan are
at [nowcaption.co.uk/languages](https://nowcaption.co.uk/languages/).

Is your language missing? [Ask for it on GitHub](https://github.com/Techlm77/NowCaption/issues/new?template=language-request.yml).

## Tested on

Every system below was installed fresh in a virtual machine, fully updated, and then tested
in November and December 2026 with both the Flatpak and the AppImage: installing them as above, captioning
speech played on the desktop (90–94% of words right on the test clips everywhere), the launch
options, the windows, and docking. All passed. **Docks** means the captions can dock along an
edge like a panel (see **Position** below); **Floats** means they are an ordinary window that
your desktop places, because it has no way for apps to dock (GNOME, Cinnamon and every X11
session).

| Distro | Desktop environment | Window manager | Session | Flatpak | AppImage | Before installing |
|---|---|---|---|---|---|---|
| Ubuntu 26.04 LTS | GNOME 50 | Mutter 50 | Wayland | Floats | Floats | Install Flatpak (see below) |
| Ubuntu 24.04 LTS | GNOME 46 | Mutter 46 | Wayland | Floats | Floats | Install Flatpak (see below) |
| Ubuntu 22.04 LTS | GNOME 42 | Mutter 42 | Wayland, X11 | Floats | Floats | Install Flatpak (see below) |
| Debian 13 | GNOME 48 | Mutter 48 | Wayland | Floats | Floats | Install Flatpak (see below) |
| Debian 12 | GNOME 43 | Mutter 43 | Wayland | Floats | Floats | Install Flatpak (see below) |
| Fedora Workstation 45 | GNOME 51 | Mutter 51 | Wayland | Floats | Floats | – |
| Fedora KDE 45 | KDE Plasma 6.8 | KWin 6.8 | Wayland | Docks | Docks | – |
| Linux Mint 22.3 | Cinnamon 6.6 | Muffin 6.6 | X11 | Floats | Floats | – |
| Zorin OS 18.1 Core | GNOME 46 | Mutter 46 | Wayland | Floats | Floats | – |
| Pop!_OS 24.04 LTS | COSMIC 1.11 | cosmic-comp | Wayland | Floats (see below) | Docks | – |
| Arch Linux | KDE Plasma 6.8 | KWin 6.8 | Wayland | Docks | Docks | – |
| Arch Linux | GNOME 51 | Mutter 51 | Wayland | Floats | Floats | – |
| Arch Linux | – | Hyprland 0.57 | Wayland | Floats (see below) | Docks | Install Flatpak (see below) |
| Arch Linux | – | Sway 1.12 | Wayland | Floats (see below) | Docks | Install Flatpak (see below) |
| Arch Linux | – | Mango 0.19 | Wayland | Docks | Docks | Install Flatpak (see below) |
| CachyOS | KDE Plasma 6.8 | KWin 6.8 | Wayland | Docks | Docks | Install Flatpak (see below) |
| EndeavourOS | KDE Plasma 6.8 | KWin 6.8 | Wayland | Docks | Docks | Install Flatpak (see below) |
| Manjaro 26.1 | KDE Plasma 6.7 | KWin 6.7 | Wayland | Docks | Docks | – |
| openSUSE Tumbleweed | KDE Plasma 6.8 | KWin 6.8 | Wayland | Docks | Docks | – |
| Bazzite 45 | KDE Plasma 6.8 | KWin 6.8 | Wayland | Docks | Docks | – |
| SteamOS 3.9 (Desktop Mode) | KDE Plasma 6.7 | KWin 6.7 | X11 | Floats | Floats | – |
| NixOS 26.05 | GNOME 50 | Mutter 50 | Wayland | Floats | Floats | See NixOS below |

**Docking on COSMIC, Hyprland and Sway.** These desktops keep docking from sandboxed apps, so
the Flatpak floats there. The AppImage docks there, and the Flatpak can too with one optional
command (see **Hyprland, Sway and COSMIC** below).

**Installing Flatpak.** Only needed for the Flatpak: `sudo apt install flatpak` on Ubuntu and
Debian, or `sudo pacman -S flatpak` on Arch, CachyOS and EndeavourOS; then log out and back in.

**NixOS.** NowCaption's own flake needs neither: with flakes on,
`nix profile add github:Techlm77/NowCaption` installs it (see [NixOS](#nixos) above). For the
Flatpak, add `services.flatpak.enable = true;` to your configuration; for the AppImage,
`programs.appimage = { enable = true; binfmt = true; };`. Then run `sudo nixos-rebuild switch`.

Rolling distros were tested as they were on 16 November 2026; Hyprland, Sway and Mango again
on 13 December 2026, with NowCaption 1.2.9.

## Use

Captions start straight away from whatever your computer is playing. Drag them to
move, drag an edge to resize. **Right-click** for the menu:

- **Pause captions:** stop listening until you press **Resume captions**
- **Open transcript:** everything captioned so far
- **Appearance:** text size, background and text colour
- **Position:** floating, or docked along an edge of the screen; reset the position and size
- **History:** keep history, or clear this session
- **More options…:** a window with a page for each kind of setting: **Captions** (desktop
  audio, your microphone or one app, the language spoken, and sound labels), **Languages** (download, update or
  remove languages), **Look** (the caption font and how new words appear), **Word fixes** (and
  the profanity filter),
  **Transcripts** (how long they are kept) and **Start and shortcuts** (starting when you
  log in, keyboard shortcuts). Changes show in the sample first; **Apply** uses them

On a touchscreen, touch and hold the captions for the menu, and right-click NowCaption in
your app launcher for **Open transcript**, **More options**, **Show or hide captions**,
**Pause or resume captions** and **Quit**.

**Transcript.** **Open transcript** shows everything captioned, in a window you can
scroll, select and copy from, and search with Ctrl+F. Earlier sessions are listed under
their date, and the current one updates as each line is finished. **Copy all** and
**Save** give the whole transcript; **Delete history** removes it. **Save** can also save a
session as a subtitle file, SubRip (.srt) or WebVTT (.vtt), timed from when each line was spoken,
to use with your own videos and stream recordings: upload it with a video on YouTube, for example,
or add it to a clip in a video editor. The captions and subtitle files are yours to use however
you like, on YouTube, Twitch, Kick or any other channel.
Their times count from when the session started, or from the last **Clear this session**, so
they line up with a recording started then. Earlier sessions are timed to the second, as
their history keeps them.

**History.** NowCaption keeps each session's transcript for 7 days, then deletes it,
so it never fills up your disk. Under **More options…**, **Keep transcripts for** can
make that 1, 30 or 90 days, or keep them until you delete them. It stays on your computer,
readable only by you, in
`~/.var/app/io.github.Techlm77.NowCaption/data/nowcaption/history` (Flatpak) or
`~/.local/share/nowcaption/history` (AppImage). Untick **Keep 7 days of history** under
**History** in the menu to stop keeping it. **Clear this session** also removes the current session
from the history.

**One app.** Under **More options…**, **Captions**, **One app** captions only the app you
choose, such as Discord or a web browser, so game sounds and music are left out. The apps
playing sound now are listed there; pick one and press **Apply**. NowCaption follows the app,
not one stream of it: when a call ends and another starts, or a new video plays, it listens
again by itself. While the app is quiet or closed, the captions say they are waiting for it and
listen to nothing else. Nothing is moved or rerouted: the app plays where it always does. This
works with PipeWire and PulseAudio, in the Flatpak and the AppImage alike.

**Sound labels.** Sounds that are not speech show in the captions in square brackets, as
subtitles show them: **[Laughter]**, **[Applause]**, **[Music]**, **[Doorbell]**, **[Phone ringing]**,
**[Dog barking]**, **[Siren]**, **[Smoke alarm]** and about 20 more. Each shows once, a second or a
few after it starts, after the words heard so far, and has a line of its own in the transcript and
the subtitles. Music under speech shows once, not on every line. The names are in the caption
language where NowCaption has them (20 languages besides English), else in English. A small sound
model (CED-Tiny, 6 MB) hears the same audio, on this computer, at a lower priority than the speech
model. Turn them off under **More options…**, **Captions**, **Sound labels**.

**Pause.** **Pause captions** in the menu stops listening altogether: nothing is
captured, captioned or kept until you press **Resume captions**. The words already heard stay in the
transcript.

**Word fixes.** The speech model sometimes mishears names it was never taught, such as
"Nvidia" written as "in video". Under **More options…**, **Word fixes** tells NowCaption
to show the right word whenever it writes the wrong one. Leave **When NowCaption writes**
empty to only set how a word is spelled, such as NVIDIA or KDE. A fix applies to
everything heard from then on, so pick words you would not otherwise say: a fix for
"in video" also changes "in video calls".

**Profanity filter.** Off unless you turn it on. Under **More options…**, **Word fixes**,
**Profanity filter** masks swear words keeping the first letter (f***), hides them (****) or
removes them, everywhere the captions go: the caption box, the transcript and its history, and
subtitle files. It works after word fixes, on whole words, from a list for the language spoken:
15 of the 22 languages have one; Chinese, Croatian, Greek, Japanese, Romanian, Slovak and Ukrainian do not,
so nothing is filtered in them.

**Font.** Captions use your desktop's font (Chinese and Japanese characters: NowCaption's own,
unless the font you pick has them). Under **More options…**, **Caption font** picks any installed
font, for example one made for easy reading; the sample caption shows it before you press
**Apply**.

**Start at login and shortcuts.** Under **More options…**, **Start when you log in**
starts NowCaption with your desktop. **Keyboard shortcuts** asks your desktop for two
keys that work in any app: Ctrl+Alt+C shows or hides the captions and Ctrl+Alt+P
pauses them (your desktop may let you pick others; KDE Plasma 6 and GNOME 48 or newer).
On any desktop you can also make your own shortcut that runs `nowcaption --toggle` or
`nowcaption --pause` (`flatpak run io.github.Techlm77.NowCaption --toggle` for the
Flatpak, or the AppImage's path followed by `--toggle`). Hidden captions keep captioning into the transcript; starting NowCaption again
also brings them back.

**Text colour.** Captions are white by default. If another colour is easier for you to
read, pick one of the dots under **Text colour**: yellow, lime, cyan, orange, pink,
lavender, brown or red. The captions change as soon as you click, so you can compare
colours before closing the menu. NowCaption remembers your choice, like your text size,
background and position, every time it starts and after updates.

**New words.** New words fade in by default. Under **More options…** they can appear at
once instead, or arrive as pixels: **Pixel assemble** flies them together from left to
right, **Pixel dissolve** switches them on bit by bit, **Mosaic sharpen** brings them into
focus from big blocks, and **Pixel rain** drops them into place, each at a fast, normal or
slow speed. A sample caption in that window shows each one as you pick it, and **Apply**
uses your choices for the captions.

**Motion.** New lines glide up instead of jumping. The captions
fade in when NowCaption starts and out when it quits, and "Listening…" gently pulses
while NowCaption waits for speech. For no motion at all, turn animations off for your
desktop (on Plasma, set **Animation speed** to **Instant**; on GNOME, turn on **Reduce
Animation**) and NowCaption follows.

Wherever the captions can dock (**Docks** in [Tested on](#tested-on)), they float above all
windows. On GNOME, press Alt+Space on the window and choose **Always on Top**.

**Position.** Wherever the captions can dock, the little screens under **Position** in
the menu choose where the captions go. **Floating**, they stay wherever you drag them, over
any window. **Docked** at the top, bottom, left or right, they take that strip of the
screen like a panel, next to any panels already there, and maximised or snapped windows
make room for them, so nothing is covered. Drag the edge between the captions and your
windows to resize both together. Choosing another position slides the captions into their
edge and out of the new one, and your windows move along with them. On KDE Plasma 5.27
and 6, while a fullscreen game or video is open on their screen, docked captions float
above it and dock again when it closes; elsewhere, choose **Floating** for fullscreen apps.
On KDE Plasma 6, a floating panel on the captions' edge stops floating while they're docked
against it, as it does when a window touches it, and floats again when they move away or
NowCaption quits. Plasma 5.27 has no way for apps to do that: there, turn off **Floating**
for that panel in Edit Mode, or dock the captions on another edge.
Floating captions keep their bottom edge in place when you change the text size.

**Hyprland, Sway and COSMIC.** The Flatpak can't dock there: these desktops keep docking from
sandboxed apps such as Flatpaks, as part of their security design, so it isn't a bug in
NowCaption. Its captions are an ordinary floating window, and the menu has no **Position**.
A way around it inside the sandbox was looked for, but every route hit the same wall. The
AppImage isn't sandboxed, and docks there out of the box. If you'd rather keep the Flatpak,
you can let it talk to the desktop directly, as the AppImage does, which also lets it see
the screen and type into other windows: run
`flatpak override --user --nosocket=wayland --filesystem=xdg-run/$WAYLAND_DISPLAY io.github.Techlm77.NowCaption`,
then log out and back in. `flatpak override --user --reset io.github.Techlm77.NowCaption`
undoes it, along with any other override you made for NowCaption, such as the KWin one below.

**Mango.** The Flatpak docks there too. If you turned on blur for layers (`blur_layer=1`),
Mango may fill the caption box with a blurred copy of your wallpaper instead of the windows
behind it, so it looks like a hole that follows the captions around. To turn blur, shadow
and animations off for the captions only, add this line to `~/.config/mango/config.conf`
and restart NowCaption:

```
layer_rule=no_animation:1,no_shadow:1,no_blur:1,layer_name:nowcaption
```

Add it to the config you already have: a config file of your own replaces Mango's default
one, rather than adding to it.

**KWin permission.** On KDE Plasma, the Flatpak may talk to KWin, so docked captions can
float over fullscreen apps. That lets it load a KWin script: NowCaption loads a small one
while the captions are docked, to learn when a fullscreen app opens on their screen. If
you'd rather not allow it, run
`flatpak override --user --no-talk-name=org.kde.KWin io.github.Techlm77.NowCaption`;
docked captions then stay docked under fullscreen apps.

**Plasma permission.** The Flatpak may also talk to Plasma, to turn a floating panel's
floating off while docked captions touch it (and back on after). If you'd rather not allow
it, run `flatpak override --user --no-talk-name=org.kde.plasmashell io.github.Techlm77.NowCaption`;
the panel then keeps floating next to docked captions.

**No captions?** Make sure sound plays through your default output device. After
switching to headphones, or after a problem, open **More options…** and press
**Restart**.

**First word missing?** When speech is hard to make out, such as strong accents or
unclear recordings, the first word after a pause is the one most often missed or misheard,
because the speech model has nothing yet to go on. Since 1.2.0 the speech model misses far
fewer of them than before, but it still happens most there. Clear speech is rarely affected.

## Run from source

Needs GTK 4.12+ and libadwaita 1.5+ (Debian 13, Ubuntu 24.04, Fedora 40, Arch).

```sh
# Arch
sudo pacman -S python-gobject python-cairo gtk4 libadwaita gst-plugins-base gst-plugins-good gtk4-layer-shell
# Debian / Ubuntu
sudo apt install python3-gi python3-gi-cairo python3-venv gir1.2-gtk-4.0 gir1.2-adw-1 \
    gir1.2-gstreamer-1.0 gir1.2-gst-plugins-base-1.0 gstreamer1.0-plugins-good gstreamer1.0-pulseaudio
# Fedora
sudo dnf install python3-gobject python3-cairo gtk4 libadwaita gstreamer1-plugins-base gstreamer1-plugins-good

./tools/run-dev.sh        # downloads the models on first run
./tools/build-flatpak.sh  # or build the Flatpak
```

Tests: `python3 tests/run.py` (fast, no models; `--gui` for the GTK tests under Xvfb);
[CONTRIBUTING.md](CONTRIBUTING.md#running-the-tests) says what is where in [`tests/`](tests/).

## Models

| Part | Model | License |
|---|---|---|
| Speech recognition | NowCaption's own, fine-tuned from NVIDIA's [FastConformer streaming](https://huggingface.co/nvidia/stt_en_fastconformer_hybrid_large_streaming_multi) | CC-BY-4.0 |
| Punctuation and capital letters | [Edge-Punct-Casing](https://github.com/frankyoujian/Edge-Punct-Casing) by frankyoujian | Apache-2.0 |
| Sound labels (such as [Laughter]) | CED-Tiny by Heinrich Dinkel, Yongqing Wang, Zhiyong Yan, Junbo Zhang, Yujun Wang (Xiaomi), [mispeech/ced-tiny](https://huggingface.co/mispeech/ced-tiny), converted to ONNX by NowCaption | Apache-2.0 |
| Sound names | AudioSet ontology by Google | CC BY-SA 4.0 |
| Profanity filter lists | [List of Dirty, Naughty, Obscene, and Otherwise Bad Words](https://github.com/LDNOOBW/List-of-Dirty-Naughty-Obscene-and-Otherwise-Bad-Words) by Shutterstock | CC-BY-4.0 |
| Other languages (downloaded) | NowCaption's own, one per language, trained from the same NVIDIA model; each writes its own punctuation and capital letters | CC-BY-4.0 |

NowCaption's own code is MIT licensed. Everything else it ships with, and the speech its model
was trained on, is listed in [MODEL-LICENSES.md](MODEL-LICENSES.md). Each language you download
lists its own sources and their licences in NowCaption's **About** window. How speech model v4 was trained,
chosen and exported is in its [model card](MODEL-CARD-v4.md). Speech model v3, used by 1.2.0 and
1.2.1, has its own card: [MODEL-CARD-v3.md](MODEL-CARD-v3.md).

All the speech models are also on Hugging Face at
[Techlm77/nowcaption-models](https://huggingface.co/Techlm77/nowcaption-models), one folder per
language (int8 ONNX for sherpa-onnx). The web version downloads them from there.

## Official NowCaption

NowCaption™ is a trademark of Techlm77, in use since [11 October 2026](https://github.com/Techlm77/NowCaption/releases/tag/v1.0.0).
The official NowCaption is only available from this GitHub repository,
[nowcaption.co.uk](https://nowcaption.co.uk/),
[web.nowcaption.co.uk](https://web.nowcaption.co.uk/) (the web version) and
[techlm77.co.uk/nowcaption](https://techlm77.co.uk/nowcaption/); its models are published at
[huggingface.co/Techlm77/nowcaption-models](https://huggingface.co/Techlm77/nowcaption-models). Other websites or apps using the
NowCaption name are not made by Techlm77 and are not connected to this project.

Anyone can use, change and share NowCaption's code under the MIT license, and forks are welcome.
Please just make clear that yours is a fork, and don't present it as the official NowCaption.

## Star History

<a href="https://www.star-history.com/">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=Techlm77/NowCaption&type=date&theme=dark&legend=top-left" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=Techlm77/NowCaption&type=date&legend=top-left" />
   <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=Techlm77/NowCaption&type=date&legend=top-left" />
 </picture>
</a>
