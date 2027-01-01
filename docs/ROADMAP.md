# Plans

What is being worked on, and what may come later.

These are plans, not promises: dates and order can change. Anything marked **prototype** is an experiment: it may
change a lot, or not ship at all, if it does not work well enough. Features that come with a trade-off ship switched
off, with what they help and what they cost shown beside the switch.

## Coming soon

- **NowCaption 1.2.40:**
  - caption two apps at once, each on its own line, for example a game and a voice call (off by default);
  - closing the transcript no longer closes the Flatpak on some desktops;
  - Vietnamese captions are no longer cut off with some systems' fonts;
  - Chinese in Traditional characters.
- **A new English model (v5):** more accurate on everyday speech, and it writes its own punctuation.
- **New languages:** Korean, then Catalan and Thai. The full list and live status are in
  [Languages](LANGUAGES.md#coming-next) and at [nowcaption.co.uk/languages](https://nowcaption.co.uk/languages/).

## Better versions of existing languages

- **Japanese v2:** fewer dropped first characters.
- **Hebrew v2:** trained with a much stronger teacher model, with thanks to [ivrit.ai](https://www.ivrit.ai/).
- **New versions of Spanish, French, German, Portuguese, Italian, Dutch, Polish, Swedish, Czech, Danish and
  Ukrainian,** one at a time.

Each new version must pass the same checks as a new language ([what a language must pass](LANGUAGES.md#what-a-language-must-pass)),
and it is only released if it is not worse than the version it replaces.

## Planned app features

- **Your own microphone on its own line,** beside the app you are captioning (off by default).
- **Automatic input level:** brings quiet speech up to a normal level before it is captioned (off by default).
- **Choose which sounds are shown,** such as [music] or [laughter].
- **An outline around the caption text,** and a choice of what the caption box shows during silence.
- **Steam Deck:** captions over games in Game Mode, tested on SteamOS.

## Prototypes (experiments, not promised)

All of these would run on your own computer, offline, on the CPU, and would be off by default.

- **Live translation:** the captions in another language as they appear. First as a preview for Japanese and German
  with English. [How it will work](LANGUAGES.md#live-translation-planned).
- **Several people talking at once** in one app, such as a voice chat or a VR world: first a clear sign when two
  people talk at the same time, later one line per person. In games with 3D sound, such as VRChat, the direction of
  each voice may help tell people apart.
- **Captions in VR,** shown in your headset through an overlay.
- **A local caption feed** that other programs on your computer can read, for example for overlays, OBS or your own
  scripts. It would stay on your computer and be off unless you switch it on.

## How to help

- [Ask for a language](https://github.com/Techlm77/NowCaption/issues/new?template=language-request.yml): asking for a
  language moves it up.
- [Report a problem](https://github.com/Techlm77/NowCaption/issues/new?template=bug-report.yml) or
  [suggest a feature](https://github.com/Techlm77/NowCaption/issues/new?template=feature-request.yml).
- Donate your voice to [Mozilla Common Voice](https://commonvoice.mozilla.org/): freely licensed recordings are what
  new languages are made from.
