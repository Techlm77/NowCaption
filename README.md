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
  non-stop speech. No GPU needed. A Raspberry Pi 5 keeps up too, with about a fifth of one core
  and the same accuracy as a PC ([measured](https://nowcaption.co.uk/#models-pi5)).

## Install

The Flatpak works on any distro. A package from your distro's list below updates with the rest of
your system.

### Flatpak

```sh
flatpak install --user --from https://techlm77.github.io/NowCaption/nowcaption.flatpakref
```

- **Updates:** `flatpak update`, or your software centre. For x86_64 and ARM64.
- **Or a file:** download a `.flatpak` from the [latest release](https://github.com/Techlm77/NowCaption/releases/latest)
  and run `flatpak install --user NowCaption-*.flatpak`.
- **Uninstall:** `flatpak uninstall io.github.Techlm77.NowCaption`.

### AppImage

Download `NowCaption-*-x86_64.AppImage` (or `aarch64`) from the
[latest release](https://github.com/Techlm77/NowCaption/releases/latest), then run
`chmod +x NowCaption-*.AppImage` and `./NowCaption-*.AppImage`. Runs on Ubuntu 22.04, Debian 12
and newer. Gear Lever or AppImageUpdate can keep it up to date.

### Your distro's package manager

| Distro | Package manager | Architectures |
|---|---|---|
| [Arch Linux, CachyOS, EndeavourOS, Manjaro](#arch-linux-cachyos-endeavouros-manjaro) | pacman | x86_64 |
| [Debian 13, Ubuntu 24.04 and 26.04, Linux Mint 22, Pop!_OS 24.04, Zorin OS 18](#debian-ubuntu-linux-mint-pop_os-zorin-os) | apt | amd64, arm64 |
| [Fedora 44 and 45](#fedora) | dnf | x86_64, aarch64 |
| [openSUSE Tumbleweed](#opensuse-tumbleweed) | zypper | x86_64, aarch64 |
| [NixOS](#nixos) | Nix flake | x86_64, aarch64 |

These are NowCaption's own repositories, not the AUR, a COPR or the Open Build Service. Each is
signed with the same key as the Flatpak repository, `04FF 7B3C 2EDD 17A3 8227 99E3 4A42 F3B1 1594 45C2`, and installs nothing that key didn't
sign. Updates come with the rest of your system.

### Arch Linux, CachyOS, EndeavourOS, Manjaro

```sh
curl -fsSL https://github.com/Techlm77/NowCaption/releases/download/arch-repo/nowcaption.asc | sudo pacman-key --add -
sudo pacman-key --lsign-key 04FF7B3C2EDD17A3822799E34A42F3B1159445C2
printf '\n[nowcaption]\nSigLevel = Required\nServer = https://github.com/Techlm77/NowCaption/releases/download/arch-repo\n' | sudo tee -a /etc/pacman.conf
sudo pacman -Syu nowcaption
```

- **Updates:** `sudo pacman -Syu`. **Uninstall:** `sudo pacman -R nowcaption`.
- The second line trusts only NowCaption's key ([packaging/arch/nowcaption.asc](packaging/arch/nowcaption.asc)).
  How the package is built: [packaging/arch](packaging/arch/).

### Debian, Ubuntu, Linux Mint, Pop!_OS, Zorin OS

```sh
sudo wget -qO /etc/apt/keyrings/nowcaption.asc https://github.com/Techlm77/NowCaption/releases/download/apt-repo/nowcaption.asc
printf 'Types: deb\nURIs: https://github.com/Techlm77/NowCaption/releases/download/apt-repo/\nSuites: ./\nSigned-By: /etc/apt/keyrings/nowcaption.asc 04FF7B3C2EDD17A3822799E34A42F3B1159445C2\n' | sudo tee /etc/apt/sources.list.d/nowcaption.sources
printf 'Package: *\nPin: origin github.com\nPin-Priority: 100\n' | sudo tee /etc/apt/preferences.d/nowcaption
sudo apt update
sudo apt install nowcaption
```

- The second line trusts only NowCaption's key ([packaging/debian/nowcaption.asc](packaging/debian/nowcaption.asc)),
  and the third stops the repository from ever replacing one of your system's own packages.
- **Uninstall:** `sudo apt remove nowcaption`. To take the repository out as well:

```sh
sudo rm /etc/apt/sources.list.d/nowcaption.sources /etc/apt/preferences.d/nowcaption /etc/apt/keyrings/nowcaption.asc
sudo apt update
```

- Debian 12, Ubuntu 22.04 and Linux Mint 21 are too old for it: use the Flatpak or the AppImage.
- On Ubuntu 24.04 and the systems built on it, the package brings its own gtk4-layer-shell, so the
  captions can dock (on COSMIC and KDE Plasma, for example).
- Tested on Debian 13, Ubuntu 24.04, Linux Mint 22.3 and Pop!_OS 24.04 on 13 December 2026. How the
  package is built: [packaging/debian](packaging/debian/).

### Fedora

```sh
sudo dnf config-manager addrepo --from-repofile=https://github.com/Techlm77/NowCaption/releases/download/fedora-repo/repodata/nowcaption.repo
sudo dnf install nowcaption
```

- dnf asks once whether to import NowCaption's key: answer `y` only if it shows `04FF 7B3C 2EDD 17A3 8227 99E3 4A42 F3B1 1594 45C2`.
- **Updates:** `sudo dnf upgrade`. **Uninstall:** `sudo dnf remove nowcaption`.
- How the package is built: [packaging/rpm](packaging/rpm/).

### openSUSE Tumbleweed

```sh
sudo zypper addrepo https://github.com/Techlm77/NowCaption/releases/download/opensuse-repo/repodata/nowcaption.repo
sudo zypper install nowcaption
```

- zypper asks whether to trust NowCaption's key: answer `a` (trust always) only if it shows `04FF 7B3C 2EDD 17A3 8227 99E3 4A42 F3B1 1594 45C2`.
- **Updates:** `sudo zypper dup`. **Uninstall:** `sudo zypper remove nowcaption`.

### NixOS

NowCaption is a Nix flake (not part of nixpkgs), with the same speech engine and models as the
packages above. Flakes are off by default: turn them on once by adding
`nix.settings.experimental-features = [ "nix-command" "flakes" ];` to `/etc/nixos/configuration.nix`
and running `sudo nixos-rebuild switch`. Then install it for your user:

```sh
nix profile add github:Techlm77/NowCaption
```

- **Try it without installing:** `nix run github:Techlm77/NowCaption`.
- **Updates:** `nix profile upgrade NowCaption`. **Uninstall:** `nix profile remove NowCaption`
  (your settings and languages stay in your home folder).
- **For the whole system**, in a configuration that is a flake (or use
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

- **Without flakes**, in `configuration.nix`, then `sudo nixos-rebuild switch`:

```nix
environment.systemPackages = [
  (pkgs.callPackage "${builtins.fetchTarball "https://github.com/Techlm77/NowCaption/archive/main.tar.gz"}/packaging/nix/package.nix" { })
];
```

Tested on NixOS 26.05 (GNOME) on 13 December 2026. The package is
[packaging/nix/package.nix](packaging/nix/package.nix).

## In a web browser

Not on Linux? [web.nowcaption.co.uk](https://web.nowcaption.co.uk/) runs the same speech models in
Chrome, Edge or Firefox, on Windows, ChromeOS, Android or Linux, in the same 30 languages.

- **Private:** captions are made on your own device, with no account, and it works offline after
  the first visit. The [privacy page](https://web.nowcaption.co.uk/privacy.html) says exactly what it downloads.
- **Listens to:** your microphone, a browser tab (Chrome and Edge), or your whole computer's sound
  (Chrome and Edge on Windows).
- **Shows captions:** in the page, floating over other windows (Chrome and Edge), or on a second screen.
- **Untested:** Macs, iPhones and iPads (and Safari), as I don't have any Apple devices. If
  something doesn't work, please [open an issue](https://github.com/Techlm77/NowCaption/issues).

It started inside [chat.techlm77.co.uk](https://chat.techlm77.co.uk/), an invite-only chat, and
is now free for everyone. Its code is MIT licensed at
[Techlm77/nowcaption-web](https://github.com/Techlm77/nowcaption-web).

## Languages

English is built in. Twenty-nine more languages can be downloaded under
**More options… → Languages**, about 120 MB each:

Arabic, Bulgarian, Chinese (Mandarin), Croatian, Czech, Danish, Dutch, Finnish, French, German, Greek,
Hebrew, Hindi, Hungarian, Indonesian, Italian, Japanese, Lithuanian, Persian, Polish, Portuguese, Romanian,
Russian, Slovak, Spanish, Swedish, Turkish, Ukrainian and Vietnamese.

| Language | Needs | Notes |
|---|---|---|
| Chinese (Mandarin) | 1.2.6 or later | Simplified Chinese characters, in NowCaption's own Chinese font |
| Persian | 1.2.16 or later | Right-to-left captions, from the right |
| Hebrew | 1.2.16 or later | Right-to-left captions, from the right. A first version: about 1 word in 9 wrong on everyday speech, more on read speech |
| Arabic | 1.2.16 or later | Right-to-left captions, from the right; Modern Standard Arabic and everyday online speech, written without short-vowel marks |
| Japanese | 1.2.18 or later | Kanji and kana, in NowCaption's own Japanese font; written without spaces around numbers and English words since 1.2.19 (10月1日, Tシャツ) |
| Hindi | 1.2.27 or later | Devanagari, in NowCaption's own Devanagari font unless the font you pick has it; English words said in Hindi are written in Devanagari too |
| Vietnamese | 1.2.5 or later | Tone marks as Vietnamese writes them; capitals with two marks (Ỗ, Ễ) show both from 1.2.35 (earlier versions cut off the upper one) |

Once a language is downloaded, right-click the captions and choose it under **Language** (up to 1.2.23:
**Language spoken** in More options, then **Apply**). Captions switch straight away, with no restart.
Only that language's model is loaded, so NowCaption stays as light
as with English. It goes online only when you press **Download**, **Update** or **Check for updates**.

### Coming next

Every language must pass the same checks as English before it's released: under 14 wrong
words in 100 on everyday speech, under a fifth of one CPU core, under 380 MB of memory and a
download under 150 MB. Since 29 December 2026 a new pack must also average under 25 wrong words
in 100 on speech that people transcribed (such as FLEURS and Common Voice), and a new version must
never do worse there than the one it replaces. Each is trained only from freely licensed speech
(CC0, CC BY or Apache-2.0).

- **Being trained:** a new English model (v5), trained afresh from freely licensed speech only.
- **Planned after that, roughly in this order:** Catalan, Korean and Thai (Korean and Thai are checked by
  counting wrong characters, like Chinese).
- **To try after that:** Filipino, Norwegian (Bokmål), Cantonese, Malay, Serbian, Estonian, Latvian and Slovenian.
- **Waiting for more freely licensed recordings:** Welsh, Irish and Maltese. Recordings
  donated to [Mozilla Common Voice](https://commonvoice.mozilla.org/) help most.

The order can change, and asking for a language moves it up. Live status and the full plan:
[nowcaption.co.uk/languages](https://nowcaption.co.uk/languages/). Is your language missing?
[Ask for it on GitHub](https://github.com/Techlm77/NowCaption/issues/new?template=language-request.yml).

### Live translation (planned)

NowCaption will also show the captions in another language as they appear, so you can follow speech in a
language you don't understand without stopping to use a translator app
([asked for in #16](https://github.com/Techlm77/NowCaption/issues/16)). Like the captions, it will run on your
own computer, on the CPU, offline.

- **How it works:** each language gets two small translation models, one into English and one out of English.
  Every other pair goes through English: Japanese captions in German are Japanese → English → German. Each
  language is a separate download, like the speech languages.
- **First:** Japanese ↔ English and German ↔ English (so Japanese ↔ German too), as a preview. Then more
  languages, one at a time, each released as soon as it passes its checks.
- **Checks:** each direction must keep at least 90 % of its teacher model's quality on FLEURS, make sense on
  real captions, translate a line in at most 50 ms on one CPU thread, and stay under 200 MB of memory and a
  60 MB download.
- **Freely licensed:** the models learn from freely licensed caption text (YODAS, CC BY) and a freely licensed
  teacher model (Tencent's Hy-MT3, Apache-2.0). They will be CC BY 4.0, published on Hugging Face as
  `Techlm77/nowcaption-translator`.

Machine translation makes mistakes: names, jokes and words with several meanings can come out wrong, and a
wrong word in the captions carries over into the translation. The preview label stays until it has been
widely used.

## Tested on

Every system below was installed fresh in a virtual machine, fully updated, and tested in November
and December 2026 with both the Flatpak and the AppImage: installing, captioning speech played on
the desktop (90–94% of words right everywhere), the launch options, the windows and docking. All
passed. **Docks**: the captions can dock along an edge like a panel. **Floats**: they're an ordinary
window, because the desktop has no way for apps to dock (GNOME, Cinnamon and every X11 session).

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

- **COSMIC, Hyprland and Sway:** the Flatpak floats there, as these desktops keep docking from
  sandboxed apps. The AppImage docks, and the Flatpak can too with one optional command (see
  [Desktop notes](#desktop-notes)).
- **Installing Flatpak** (only for the Flatpak): `sudo apt install flatpak` on Ubuntu and Debian, or
  `sudo pacman -S flatpak` on Arch, CachyOS and EndeavourOS, then log out and back in.
- **NixOS:** NowCaption's own flake needs neither (see [NixOS](#nixos)). For the Flatpak, add
  `services.flatpak.enable = true;` to your configuration; for the AppImage,
  `programs.appimage = { enable = true; binfmt = true; };`. Then run `sudo nixos-rebuild switch`.

## Use

Captions start straight away from whatever your computer is playing. Drag them to move,
drag an edge to resize, and **right-click** (or touch and hold) for the menu.

### The menu

| Item | What it does |
|---|---|
| **Pause captions** | Stops listening until you press **Resume captions** |
| **Open transcript** | Everything captioned so far |
| **Appearance** | Text size, background and text colour |
| **Position** | Floating, or docked along an edge of the screen; reset the position and size |
| **History** | Keep history, or clear this session |
| **More options…** | Every other setting, one page each (below) |

Right-clicking NowCaption in your app launcher also gives **Open transcript**, **More options**,
**Show or hide captions**, **Pause or resume captions** and **Quit**.

### More options

| Page | Settings |
|---|---|
| **Captions** | Desktop audio, your microphone or one app; sound labels |
| **Languages** | Download, update or remove languages |
| **Look** | The caption font and how new words appear |
| **Word fixes** | Word fixes and the profanity filter |
| **Transcripts** | How long transcripts are kept |
| **Tools** | The [teleprompter](#teleprompter), and subtitles from a file (in the menu itself in 1.2.22) |
| **Start and shortcuts** | Start when you log in, and keyboard shortcuts |

Changes show in the sample first, and **Apply** uses them.

### Captions

- **One app:** captions only the app you choose, such as Discord or a browser, so game sounds
  and music are left out. It follows the app from call to call and video to video, and nothing
  is rerouted. Works with PipeWire and PulseAudio.
- **Sound labels:** sounds that aren't speech show in brackets, such as **[Laughter]**,
  **[Applause]**, **[Music]**, **[Doorbell]** and **[Smoke alarm]**, about 30 in all, named in
  the caption language where NowCaption has the name (20 languages besides English). A small
  sound model (CED-Tiny, 6 MB) listens on your computer at a lower priority than speech.
- **Word fixes:** for names the speech model mishears, such as "in video" for Nvidia, or just to
  set a spelling (NVIDIA, KDE). A fix applies to everything heard after it, so pick words you
  wouldn't otherwise say.
- **Profanity filter:** off unless you turn it on. Masks (f\*\*\*), hides (\*\*\*\*) or removes
  swear words everywhere the captions go. 15 of the 30 languages have a list; Arabic, Bulgarian,
  Chinese, Croatian, Greek, Hebrew, Hindi, Indonesian, Japanese, Lithuanian, Romanian, Slovak, Turkish,
  Ukrainian and Vietnamese don't yet.
- **Pause:** nothing is captured, captioned or kept until you resume. The transcript keeps what
  was already heard.

### Transcript and history

- **Transcript:** scroll, select, copy and search it (Ctrl+F). Earlier sessions are listed by
  date. **Copy all** and **Save** give the whole transcript, and **Delete history** removes it.
- **Subtitle files:** **Save** can also save a session as SubRip (.srt) or WebVTT (.vtt), timed
  from when each line was spoken, for your own videos and stream recordings. Times count from
  the start of the session, or from the last **Clear this session**. The captions and subtitle
  files are yours to use however you like.
- **Subtitles from a file** (under **More options… → Tools**): choose a video or sound file (MP4,
  MKV, MP3 and others), or drop it on the window, and save its subtitles as SRT or WebVTT. It isn't
  played, and it never leaves your computer. An hour of English takes about 4 minutes on one
  processor core, or about a minute with **Turbo**, which uses up to 6 cores (measured on a Ryzen 7);
  leave Turbo off while you play a game. The subtitles come from the same live models as the captions, so
  they're about as accurate as live captions: good for following a video, not a finished transcript.
  Check them before you share them.
- **From your file manager** (from 1.2.24): right-click a file, then **Open with**, and choose
  NowCaption from the list of other apps. A video or sound file opens in Subtitles from a file, and a
  text file (TXT or Markdown) in the teleprompter. Most file managers then keep NowCaption in that
  menu. In KDE's Dolphin, the packages from NowCaption's own repositories add **Make subtitles with
  NowCaption** to the right-click menu instead, and **Open in NowCaption's teleprompter** under
  **Actions**. NowCaption never makes itself the app that opens your files.
- **History:** kept for 7 days, then deleted (or 1, 30 or 90 days, or until you delete it, under
  **More options… → Transcripts**). It stays on your computer, readable only by you, in
  `~/.var/app/io.github.Techlm77.NowCaption/data/nowcaption/history` (Flatpak) or
  `~/.local/share/nowcaption/history` (AppImage). Untick **Keep 7 days of history** in the menu
  to stop keeping it.

### Teleprompter

From 1.2.23, **More options… → Tools → Teleprompter** shows a script in large text and scrolls it for
you:

- **Follow my voice:** it scrolls as you speak, in every language NowCaption has. It stops when you
  stop, finds your place again when you skip or repeat a sentence, and stays where it is while you
  talk about something else.
- **Steady speed:** it scrolls by itself at 40 to 300 words a minute, in any language, and your
  microphone stays off. For when it can't follow your voice, or the room is loud. The left and right
  arrow keys change the speed as you go.
- **Your script:** type it, paste it or open a text file (Markdown loses its marks). It is kept on your
  computer for next time.
- **Made to be read:** text size and colour, full screen (F11), and **Mirrored** for teleprompter
  glass. Space pauses, and the up and down arrow keys or a click choose another place.
- **Private:** it listens to your microphone only while it follows you (not while paused), and keeps
  nothing of what it hears. The captions hide meanwhile, unless you want them.

### Look and position

- **Text colour:** white by default, or yellow, lime, cyan, orange, pink, lavender, brown or
  red. NowCaption remembers it, with your text size, background and position.
- **Font:** your desktop's font, or any installed font, such as one made for easy reading.
  Chinese, Japanese and Hindi use NowCaption's own fonts unless the font you pick has their characters.
- **New words:** fade in by default, or appear at once, or arrive as pixels (**Pixel assemble**,
  **Pixel dissolve**, **Mosaic sharpen** or **Pixel rain**), at a fast, normal or slow speed.
- **Motion:** new lines glide up, and "Listening…" gently pulses. Turn animations off for your
  desktop (Plasma: **Animation speed** → **Instant**; GNOME: **Reduce Animation**) and NowCaption
  follows.
- **Floating:** the captions stay wherever you drag them, above all windows, fullscreen ones too.
  On COSMIC, and in KDE Plasma's X11 session (SteamOS's Desktop Mode), a fullscreen window still
  covers them.
- **Docked:** at the top, bottom, left or right, the captions take that strip of the screen like
  a panel, and maximised windows make room for them. Drag the edge between them to resize both.
  Where the captions can dock is under **Docks** in [Tested on](#tested-on).
- **Fullscreen apps:** on KDE Plasma 5.27 and 6, docked captions float above a fullscreen game or
  video and dock again when it closes. Elsewhere, choose **Floating** for fullscreen apps.
- **Floating panels:** on KDE Plasma 6, a floating panel on the captions' edge stops floating
  while they're docked against it. On Plasma 5.27, turn off **Floating** for that panel in Edit
  Mode, or dock the captions on another edge.

### Start at login and shortcuts

- **Start when you log in:** under **More options… → Start and shortcuts**.
- **Keyboard shortcuts:** Ctrl+Alt+C shows or hides the captions and Ctrl+Alt+P pauses them, in
  any app (KDE Plasma 6 and GNOME 48 or newer; your desktop may let you pick other keys).
- **Your own shortcut**, on any desktop: run `nowcaption --toggle` or `nowcaption --pause`
  (Flatpak: `flatpak run io.github.Techlm77.NowCaption --toggle`; AppImage: its path followed by
  `--toggle`). Hidden captions keep captioning into the transcript.

### Desktop notes

**GNOME.** GNOME lets no Wayland app keep its window above others, only X11 apps that ask, so there
NowCaption runs through XWayland, GNOME's support for X11 apps. That is the only reason the Flatpak
has the **x11** permission ("legacy windowing system" in GNOME Software): NowCaption uses it to ask
for its own window to stay on top and to place it, and other desktops don't need it. X11 gives its
apps less protection from each other than Wayland does, so you can take the permission away:

```
flatpak override --user --nosocket=x11 --socket=fallback-x11 io.github.Techlm77.NowCaption
```

On GNOME the captions then go behind the window you click, unless you press Alt+Space on them and
choose **Always on Top** each time they appear. For the AppImage and the packages, starting
NowCaption with `GDK_BACKEND=wayland` does the same.

**Hyprland, Sway, COSMIC and labwc.** These desktops don't let sandboxed apps such as Flatpaks dock, by
design, so there the Flatpak's captions float and the menu has no **Position**. On labwc they also go
behind the window you click. The AppImage docks out of the box. To let the Flatpak dock and stay on
top, run this, then log out and back in (it also lets NowCaption see the screen and type into other
windows, as the AppImage can):

```
flatpak override --user --nosocket=wayland --filesystem=xdg-run/$WAYLAND_DISPLAY io.github.Techlm77.NowCaption
```

`flatpak override --user --reset io.github.Techlm77.NowCaption` undoes it, along with any other
override you made for NowCaption.

**Mango.** The Flatpak docks there too. With blur for layers on (`blur_layer=1`), the caption box
may show a blurred copy of your wallpaper. Add this line to your own
`~/.config/mango/config.conf` (it replaces Mango's default config rather than adding to it) and
restart NowCaption:

```
layer_rule=no_animation:1,no_shadow:1,no_blur:1,layer_name:nowcaption
```

**KDE Plasma permissions (Flatpak).** NowCaption talks to KWin, loading a small script while
docked to notice fullscreen apps, and to Plasma, to stop a floating panel floating next to docked
captions. To turn either off:

```
flatpak override --user --no-talk-name=org.kde.KWin io.github.Techlm77.NowCaption
flatpak override --user --no-talk-name=org.kde.plasmashell io.github.Techlm77.NowCaption
```

Docked captions then stay under fullscreen apps, or the panel keeps floating.

### Troubleshooting

- **No captions?** Make sure sound plays through your default output device. After switching to
  headphones, or after a problem, open **More options…** and press **Restart**.
- **First word missing?** With hard-to-hear speech, such as strong accents or unclear
  recordings, the first word after a pause is the one most often missed, as the speech model has
  nothing to go on yet. It has been much rarer since 1.2.0, and clear speech is rarely affected.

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
| Profanity filter lists | [List of Dirty, Naughty, Obscene, and Otherwise Bad Words](https://github.com/LDNOOBW/List-of-Dirty-Naughty-Obscene-and-Otherwise-Bad-Words) by Shutterstock | CC-BY-4.0 |
| Other languages (downloaded) | NowCaption's own, one per language, trained from the same NVIDIA model; each writes its own punctuation and capital letters | CC-BY-4.0 |

- **Code:** MIT licensed. Everything NowCaption ships with, and the speech its model was trained
  on, is listed in [MODEL-LICENSES.md](MODEL-LICENSES.md); each downloaded language lists its own
  sources in NowCaption's **About** window.
- **Model cards:** how speech model v4 was trained, chosen and exported is in
  [MODEL-CARD-v4.md](MODEL-CARD-v4.md) (v3, used by 1.2.0 and 1.2.1: [MODEL-CARD-v3.md](MODEL-CARD-v3.md)).
- **Hugging Face:** every speech model is also at
  [Techlm77/nowcaption-models](https://huggingface.co/Techlm77/nowcaption-models), one folder per
  language (int8 ONNX for sherpa-onnx). The web version downloads them from there.

## Thanks

NowCaption is shaped by the people who use it. These people asked for the features and languages below, or tested
them, and each one is in NowCaption today or on its way:

**Features**
- [rafamadriz](https://github.com/rafamadriz): the transcript and its history ([#1](https://github.com/Techlm77/NowCaption/issues/1)), and languages beyond English ([#2](https://github.com/Techlm77/NowCaption/issues/2))
- [tea0112](https://github.com/tea0112): how long transcripts are kept, pausing captions, and keyboard shortcuts ([#5](https://github.com/Techlm77/NowCaption/issues/5))
- [22soylent](https://github.com/22soylent): captions that stay on top on GNOME ([#13](https://github.com/Techlm77/NowCaption/issues/13))
- [xmha97](https://github.com/xmha97): the teleprompter ([#14](https://github.com/Techlm77/NowCaption/issues/14)), subtitles from a file ([#15](https://github.com/Techlm77/NowCaption/issues/15)), Open with for audio, video and text files ([#17](https://github.com/Techlm77/NowCaption/issues/17), [#18](https://github.com/Techlm77/NowCaption/issues/18)), choosing the language from the captions' menu ([#19](https://github.com/Techlm77/NowCaption/issues/19)), and live translation, which is being built ([#16](https://github.com/Techlm77/NowCaption/issues/16))
- [alpalbayrak91-boop](https://github.com/alpalbayrak91-boop): the transcript's new-lines button ([#24](https://github.com/Techlm77/NowCaption/issues/24))

**Languages**
- [Krystallbo](https://github.com/Krystallbo): French ([#8](https://github.com/Techlm77/NowCaption/issues/8))
- [JSGRD22](https://github.com/JSGRD22): Chinese (Mandarin), and the first feedback on it ([#10](https://github.com/Techlm77/NowCaption/issues/10))
- [xmha97](https://github.com/xmha97): Persian ([#11](https://github.com/Techlm77/NowCaption/issues/11)), and the Persian guide for NowCaption for OBS ([nowcaption-obs#1](https://github.com/Techlm77/nowcaption-obs/issues/1))
- [jossgamerYT156](https://github.com/jossgamerYT156): Japanese ([#12](https://github.com/Techlm77/NowCaption/issues/12))
- [bbb651](https://github.com/bbb651): Hebrew ([#2](https://github.com/Techlm77/NowCaption/issues/2))
- [arsapentester](https://github.com/arsapentester): Hindi ([#22](https://github.com/Techlm77/NowCaption/issues/22))
- [Youssefassoul](https://github.com/Youssefassoul): Arabic ([#23](https://github.com/Techlm77/NowCaption/issues/23))

Would you like your idea or language here too? [Ask for a language](https://github.com/Techlm77/NowCaption/issues/new?template=language-request.yml)
or [suggest a feature](https://github.com/Techlm77/NowCaption/issues/new). Every request counts the same, whoever sends it.
Rather not be listed, or listed differently? Say so on your issue, or [open a new one](https://github.com/Techlm77/NowCaption/issues/new), and it's changed.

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

## Language History

When each language finished training, and when it was released in the app.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="data/language-history/dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="data/language-history/light.svg" />
  <img alt="Language history chart: how many languages NowCaption has, by date, when each finished training and when it was released" src="data/language-history/light.svg" />
</picture>

## Star History

<a href="https://www.star-history.com/">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=Techlm77/NowCaption&type=date&theme=dark&legend=top-left" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=Techlm77/NowCaption&type=date&legend=top-left" />
   <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=Techlm77/NowCaption&type=date&legend=top-left" />
 </picture>
</a>
