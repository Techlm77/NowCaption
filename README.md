# NowCaption

Live captions for Linux. NowCaption™ shows what is being said in videos, calls,
streams and games, or into your microphone, in a small window that floats over
your desktop. It is made for people who are deaf or hard of hearing.

**Website:** [nowcaption.co.uk](https://nowcaption.co.uk/) · **In a web browser:** [web.nowcaption.co.uk](https://web.nowcaption.co.uk/) · **For OBS Studio:** [NowCaption for OBS](https://github.com/Techlm77/nowcaption-obs) (Windows, macOS and Linux)

![NowCaption showing three lines of live captions](data/screenshots/captions.png)

- **Private.** Captions are made on your computer, offline. No account, and audio never leaves it.
  NowCaption only goes online when you ask it to download or update a language.
- **Accurate.** Punctuation and capital letters included. NowCaption's own speech model makes 2.7%
  word errors on clear speech, a third of upstream Live Captions' 8.1%, and 13.0% on everyday speech
  from meetings, calls, podcasts, accents and noisy recordings ([benchmark](benchmark/)).
- **Light.** Runs on the CPU as speech arrives, with no GPU: since 1.2.2, about 7% of one CPU core
  for non-stop speech. A Raspberry Pi 5 keeps up too, with about a fifth of one core and the same
  accuracy as a PC ([measured](https://nowcaption.co.uk/#models-pi5)).
- **30 languages.** English is built in, and [29 more](#languages) can be downloaded.

**Guides:** [Installing](docs/INSTALL.md) · [User guide](docs/GUIDE.md) · [Languages](docs/LANGUAGES.md) · [Plans](docs/ROADMAP.md) · [Contributing](CONTRIBUTING.md)

## Install

The Flatpak works on any distro. A package from [your distro's list](#your-distros-package-manager)
updates with the rest of your system.

### Flatpak

```sh
flatpak install --user --from https://techlm77.github.io/NowCaption/nowcaption.flatpakref
```

For x86_64 and ARM64. Update with `flatpak update` or your software centre.
[No Flatpak yet, installing from a file, or uninstalling](docs/INSTALL.md#flatpak).

### AppImage

Download `NowCaption-*-x86_64.AppImage` (or `aarch64`) from the
[latest release](https://github.com/Techlm77/NowCaption/releases/latest), then run
`chmod +x NowCaption-*.AppImage` and `./NowCaption-*.AppImage`. It runs on Ubuntu 22.04, Debian 12
and newer. [Keeping it up to date](docs/INSTALL.md#appimage).

### Your distro's package manager

Choose your system for the commands:

| Your system | Package manager | Architectures |
|---|---|---|
| <a id="arch-linux-cachyos-endeavouros-manjaro"></a>[Arch Linux, CachyOS, EndeavourOS, Manjaro](docs/INSTALL.md#arch-linux-cachyos-endeavouros-manjaro) | pacman | x86_64 |
| <a id="debian-ubuntu-linux-mint-pop_os-zorin-os"></a>[Debian 13, Ubuntu 24.04 and 26.04, Linux Mint 22, Pop!_OS 24.04, Zorin OS 18](docs/INSTALL.md#debian-ubuntu-linux-mint-pop_os-zorin-os) | apt | amd64, arm64 |
| <a id="fedora"></a>[Fedora 44 and 45](docs/INSTALL.md#fedora) | dnf | x86_64, aarch64 |
| <a id="opensuse-tumbleweed"></a>[openSUSE Tumbleweed](docs/INSTALL.md#opensuse-tumbleweed) | zypper | x86_64, aarch64 |
| <a id="nixos"></a>[NixOS](docs/INSTALL.md#nixos) | Nix flake | x86_64, aarch64 |

These are NowCaption's own repositories, not the AUR, a COPR or the Open Build Service. Each is
signed with the same key as the Flatpak repository,
`04FF 7B3C 2EDD 17A3 8227 99E3 4A42 F3B1 1594 45C2`, and installs nothing that key didn't sign.

## Use

Captions start straight away from whatever your computer is playing. Drag them to move, drag an edge
to resize, and <a id="the-menu"></a>**right-click** (or touch and hold) for
[the menu](docs/GUIDE.md#the-menu).

The [user guide](docs/GUIDE.md) explains everything NowCaption can do:

- <a id="captions"></a>**[Captions](docs/GUIDE.md#captions):** from your desktop's sound, your
  microphone or just one app, with sound labels such as **[Laughter]** and **[Doorbell]**, word fixes
  for names, and an optional profanity filter. Two apps, such as a voice chat and a game, can each have captions of
  their own, with the app's name. That is off by default: it only helps when the voices come from different apps, and
  uses about twice the processor time.
- <a id="transcript-and-history"></a>**[Transcript](docs/GUIDE.md#transcript-and-history):** everything
  captioned so far, to search, copy or save as text or subtitles. Kept on your computer for 7 days,
  or as long as you choose.
- **[Subtitles from a file](docs/GUIDE.md#subtitles-from-a-file):** subtitles for a video or sound
  file, made on your computer.
- <a id="teleprompter"></a>**[Teleprompter](docs/GUIDE.md#teleprompter):** a script in large text that
  scrolls as you speak, or at a steady speed.
- <a id="look-and-position"></a>**[Look and position](docs/GUIDE.md#look-and-position):** text size,
  colours, font and animations, floating or docked along an edge of the screen.
- <a id="start-at-login-and-shortcuts"></a>**[Start at login and shortcuts](docs/GUIDE.md#start-at-login-and-shortcuts):**
  Ctrl+Alt+C shows or hides the captions and Ctrl+Alt+P pauses them (KDE Plasma 6 and GNOME 48 or
  newer), or set your own.

<a id="more-options"></a>Every setting is under **More options…** in the menu
([page by page](docs/GUIDE.md#more-options)).

<a id="troubleshooting"></a>**No captions?** Make sure sound plays through your default output device,
then see [Troubleshooting](docs/GUIDE.md#troubleshooting).

## Languages

English is built in. Twenty-nine more languages can be downloaded under
**More options… → Languages**, about 120 MB each:

Arabic, Bulgarian, Chinese (Mandarin), Croatian, Czech, Danish, Dutch, Finnish, French, German, Greek,
Hebrew, Hindi, Hungarian, Indonesian, Italian, Japanese, Lithuanian, Persian, Polish, Portuguese, Romanian,
Russian, Slovak, Spanish, Swedish, Turkish, Ukrainian and Vietnamese.

Then right-click the captions and choose one under **Language**: captions switch straight away. Some
languages need a recent version of NowCaption: see the
[notes on each](docs/LANGUAGES.md#notes-on-some-languages).

### Coming next

A new English model (v5) is being trained, with Catalan, Korean and Thai planned after it. See
[the full list](docs/LANGUAGES.md#coming-next), [what a language must pass](docs/LANGUAGES.md#what-a-language-must-pass)
before it's released, and the live status at [nowcaption.co.uk/languages](https://nowcaption.co.uk/languages/).

Is your language missing?
[Ask for it on GitHub](https://github.com/Techlm77/NowCaption/issues/new?template=language-request.yml):
asking for a language moves it up.

### Live translation (planned)

NowCaption will also show the captions in another language as they appear, on your own computer, on the
CPU, offline ([asked for in #16](https://github.com/Techlm77/NowCaption/issues/16)). Japanese ↔ English
and German ↔ English come first, as a preview. [How it will work](docs/LANGUAGES.md#live-translation-planned).

Everything else that is planned, including experiments that are not promised yet, is in [Plans](docs/ROADMAP.md).

## Tested on

NowCaption was tested in November and December 2026 on 22 fresh, fully updated installs, from Ubuntu and
Fedora to SteamOS and NixOS. All passed: the [full table](docs/INSTALL.md#tested-on) lists each one.

Whether the captions can dock along an edge of the screen, like a panel, or float as an ordinary
window depends on your desktop:

| Desktop | Flatpak | AppImage |
|---|---|---|
| KDE Plasma (Wayland), Mango | Docks | Docks |
| COSMIC, Hyprland, Sway | Floats, or docks after [one optional command](docs/GUIDE.md#hyprland-sway-cosmic-and-labwc) | Docks |
| GNOME, Cinnamon, and every X11 session (such as SteamOS's Desktop Mode) | Floats | Floats |

<a id="desktop-notes"></a>The user guide's [desktop notes](docs/GUIDE.md#desktop-notes) cover GNOME's
**x11** permission, KDE Plasma's permissions, Hyprland, Sway, COSMIC, labwc and Mango.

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

It started inside [chat.techlm77.co.uk](https://chat.techlm77.co.uk/), an invite-only chat, and is now
free for everyone. Its code is MIT licensed at
[Techlm77/nowcaption-web](https://github.com/Techlm77/nowcaption-web).

## Run from source

```sh
./tools/run-dev.sh        # downloads the models on first run
./tools/build-flatpak.sh  # or build the Flatpak
```

[CONTRIBUTING.md](CONTRIBUTING.md#run-from-source) lists the packages to install first, how to run the
tests, and how the code is laid out.

## Models

| Part | Model | Licence |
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
