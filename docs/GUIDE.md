# User guide

[Back to the README](../README.md)

Captions start straight away from whatever your computer is playing. Drag them to move, drag an edge
to resize, and **right-click** (or touch and hold) for the menu.

**On this page:** [The menu](#the-menu) · [More options](#more-options) · [Captions](#captions) ·
[Transcript and history](#transcript-and-history) · [Subtitles from a file](#subtitles-from-a-file) ·
[Teleprompter](#teleprompter) · [From your file manager](#from-your-file-manager) ·
[Look and position](#look-and-position) ·
[Start at login and shortcuts](#start-at-login-and-shortcuts) · [Desktop notes](#desktop-notes) ·
[Troubleshooting](#troubleshooting)

## The menu

| Item | What it does |
|---|---|
| **Pause captions** | Stops listening until you press **Resume captions** |
| **Open transcript** | Everything captioned so far |
| **Language** | Switch between the languages you have downloaded; shown once you have one besides English (see [Languages](LANGUAGES.md)) |
| **Appearance** | Text size, background and text colour |
| **Position** | Floating, or docked along an edge of the screen; reset the position and size |
| **History** | Keep history, or clear this session |
| **More options…** | Every other setting, one page each (below) |

Right-clicking NowCaption in your app launcher also gives **Open transcript**, **More options**,
**Show or hide captions**, **Pause or resume captions** and **Quit**.

## More options

| Page | Settings |
|---|---|
| **Captions** | Desktop audio, your microphone, one app or two kept apart; sound labels |
| **Languages** | Download, update or remove languages |
| **Look** | The caption font and how new words appear |
| **Word fixes** | Word fixes and the profanity filter |
| **Transcripts** | How long transcripts are kept |
| **Tools** | The [teleprompter](#teleprompter), and [subtitles from a file](#subtitles-from-a-file) (in the menu itself in 1.2.22) |
| **Start and shortcuts** | Start when you log in, and keyboard shortcuts |

Changes show in the sample first, and **Apply** uses them.

## Captions

- **One app:** captions only the app you choose, such as Discord or a browser, so game sounds and
  music are left out. It follows the app from call to call and video to video, and nothing is
  rerouted. Works with PipeWire and PulseAudio.
- **Two apps, kept apart:** when the voices come from two different apps, such as a voice chat and a game, their
  words can mix in one line. Choose **One app**, turn on **Caption a second app separately** below it and choose the
  second app: each app's captions then show with its name, an app that goes quiet takes no space, and the transcript,
  saved text and SubRip subtitles name the app in front of each line. It is off by default because it only helps when
  the voices come from different apps (it can't separate people in the same one) and uses about twice the processor
  time.
- **Sound labels:** sounds that aren't speech show in brackets, such as **[Laughter]**,
  **[Applause]**, **[Music]**, **[Doorbell]** and **[Smoke alarm]**, about 30 in all. They are named
  in the caption language where NowCaption has the name (20 languages besides English). A small sound
  model (CED-Tiny, 6 MB) listens on your computer at a lower priority than speech.
- **Word fixes:** for names the speech model mishears, such as "in video" for Nvidia, or just to set
  a spelling (NVIDIA, KDE). A fix applies to everything heard after it, so pick words you wouldn't
  otherwise say.
- **Profanity filter:** off unless you turn it on. Masks (f\*\*\*), hides (\*\*\*\*) or removes swear
  words everywhere the captions go. 15 of the 30 languages have a list; Arabic, Bulgarian, Chinese,
  Croatian, Greek, Hebrew, Hindi, Indonesian, Japanese, Lithuanian, Romanian, Slovak, Turkish,
  Ukrainian and Vietnamese don't yet.
- **Pause:** nothing is captured, captioned or kept until you resume. The transcript keeps what was
  already heard.

## Transcript and history

- **Transcript:** scroll, select, copy and search it (Ctrl+F). Earlier sessions are listed by date.
  **Copy all** and **Save** give the whole transcript, and **Delete history** removes it.
- **Subtitle files:** **Save** can also save a session as SubRip (.srt) or WebVTT (.vtt), timed from
  when each line was spoken, for your own videos and stream recordings. Times count from the start of
  the session, or from the last **Clear this session**. With two apps captioned, SubRip files have the
  app's name in front of its words; WebVTT files mark it as the voice, which some players don't show.
  The captions and subtitle files are yours to use however you like.
- **History:** kept for 7 days, then deleted. Choose 1, 30 or 90 days, or until you delete it, under
  **More options… → Transcripts**. Untick **Keep 7 days of history** in the menu to stop keeping it.
- **Where it is kept:** on your computer, readable only by you, in
  `~/.var/app/io.github.Techlm77.NowCaption/data/nowcaption/history` (Flatpak) or
  `~/.local/share/nowcaption/history` (AppImage).

## Subtitles from a file

Under **More options… → Tools**, choose a video or sound file (MP4, MKV, MP3 and others), or drop it
on the window, and save its subtitles as SRT or WebVTT. The file isn't played, and it never leaves
your computer. You can also open one [from your file manager](#from-your-file-manager).

- **Speed:** an hour of English takes about 4 minutes on one processor core, or about a minute with
  **Turbo**, which uses up to 6 cores (measured on a Ryzen 7). Leave Turbo off while you play a game.
- **Accuracy:** the subtitles come from the same live models as the captions, so they're about as
  accurate as live captions: good for following a video, not a finished transcript. Check them before
  you share them.

## Teleprompter

From 1.2.23, **More options… → Tools → Teleprompter** shows a script in large text and scrolls it for
you:

- **Follow my voice:** it scrolls as you speak, in every language NowCaption has. It stops when you
  stop, finds your place again when you skip or repeat a sentence, and stays where it is while you
  talk about something else.
- **Steady speed:** it scrolls by itself at 40 to 300 words a minute, in any language, and your
  microphone stays off. For when it can't follow your voice, or the room is loud. The left and right
  arrow keys change the speed as you go.
- **Your script:** type it, paste it or open a text file, here or
  [from your file manager](#from-your-file-manager) (Markdown loses its marks). It is kept on your
  computer for next time.
- **Made to be read:** text size and colour, full screen (F11), and **Mirrored** for teleprompter
  glass. Space pauses, and the up and down arrow keys or a click choose another place.
- **Private:** it listens to your microphone only while it follows you (not while paused), and keeps
  nothing of what it hears. The captions hide meanwhile, unless you want them.

## From your file manager

From 1.2.24, right-click a file, then **Open with**, and choose NowCaption from the list of other
apps. A video or sound file opens in [Subtitles from a file](#subtitles-from-a-file), and a text file
(TXT or Markdown) in the [teleprompter](#teleprompter). Most file managers then keep NowCaption in
that menu.

In KDE's Dolphin, the packages from NowCaption's own repositories add **Make subtitles with
NowCaption** to the right-click menu instead, and **Open in NowCaption's teleprompter** under
**Actions**.

NowCaption never makes itself the app that opens your files.

## Look and position

### Text and motion

- **Text colour:** white by default, or yellow, lime, cyan, orange, pink, lavender, brown or red.
  NowCaption remembers it, with your text size, background and position.
- **Font:** your desktop's font, or any installed font, such as one made for easy reading. Chinese,
  Japanese and Hindi use NowCaption's own fonts unless the font you pick has their characters.
- **New words:** fade in by default, or appear at once, or arrive as pixels (**Pixel assemble**,
  **Pixel dissolve**, **Mosaic sharpen** or **Pixel rain**), at a fast, normal or slow speed.
- **Motion:** new lines glide up, and "Listening…" gently pulses. Turn animations off for your
  desktop (Plasma: **Animation speed** → **Instant**; GNOME: **Reduce Animation**) and NowCaption
  follows.

### Floating and docked

- **Floating:** the captions stay wherever you drag them, above all windows, fullscreen ones too. On
  COSMIC, and in KDE Plasma's X11 session (SteamOS's Desktop Mode), a fullscreen window still covers
  them.
- **Docked:** at the top, bottom, left or right, the captions take that strip of the screen like a
  panel, and maximised windows make room for them. Drag the edge between them to resize both. Where
  the captions can dock is under **Docks** in [Tested on](INSTALL.md#tested-on).
- **Fullscreen apps:** on KDE Plasma 5.27 and 6, docked captions float above a fullscreen game or
  video and dock again when it closes. Elsewhere, choose **Floating** for fullscreen apps.
- **Floating panels:** on KDE Plasma 6, a floating panel on the captions' edge stops floating while
  they're docked against it. On Plasma 5.27, turn off **Floating** for that panel in Edit Mode, or
  dock the captions on another edge.

## Start at login and shortcuts

- **Start when you log in:** under **More options… → Start and shortcuts**.
- **Keyboard shortcuts**, in any app (KDE Plasma 6 and GNOME 48 or newer; your desktop may let you
  pick other keys): Ctrl+Alt+C shows or hides the captions, and Ctrl+Alt+P pauses them.
- **Your own shortcut**, on any desktop: set it to run one of these commands.

| Installed as | Show or hide | Pause |
|---|---|---|
| Package or Nix | `nowcaption --toggle` | `nowcaption --pause` |
| Flatpak | `flatpak run io.github.Techlm77.NowCaption --toggle` | `flatpak run io.github.Techlm77.NowCaption --pause` |
| AppImage | its path followed by `--toggle` | its path followed by `--pause` |

Hidden captions keep captioning into the transcript.

## Desktop notes

How NowCaption works with particular desktops, and how to change what it may do there.

### GNOME

GNOME lets no Wayland app keep its window above others, only X11 apps that ask, so there NowCaption
runs through XWayland, GNOME's support for X11 apps. That is the only reason the Flatpak has the
**x11** permission ("legacy windowing system" in GNOME Software): NowCaption uses it to ask for its
own window to stay on top and to place it, and other desktops don't need it.

X11 gives its apps less protection from each other than Wayland does, so you can take the permission
away:

```sh
flatpak override --user --nosocket=x11 --socket=fallback-x11 io.github.Techlm77.NowCaption
```

On GNOME the captions then go behind the window you click, unless you press Alt+Space on them and
choose **Always on Top** each time they appear. For the AppImage and the packages, starting
NowCaption with `GDK_BACKEND=wayland` does the same.

### Hyprland, Sway, COSMIC and labwc

These desktops don't let sandboxed apps such as Flatpaks dock, by design, so there the Flatpak's
captions float and the menu has no **Position**. On labwc they also go behind the window you click.
The AppImage docks out of the box.

To let the Flatpak dock and stay on top, run this, then log out and back in (it also lets NowCaption
see the screen and type into other windows, as the AppImage can):

```sh
flatpak override --user --nosocket=wayland --filesystem=xdg-run/$WAYLAND_DISPLAY io.github.Techlm77.NowCaption
```

To undo it, along with any other override you made for NowCaption:

```sh
flatpak override --user --reset io.github.Techlm77.NowCaption
```

### Mango

The Flatpak docks there too. With blur for layers on (`blur_layer=1`), the caption box may show a
blurred copy of your wallpaper. Add this line to your own `~/.config/mango/config.conf` (it replaces
Mango's default config rather than adding to it) and restart NowCaption:

```
layer_rule=no_animation:1,no_shadow:1,no_blur:1,layer_name:nowcaption
```

### KDE Plasma permissions (Flatpak)

NowCaption talks to KWin, loading a small script while docked to notice fullscreen apps, and to
Plasma, to stop a floating panel floating next to docked captions. To turn either off:

```sh
flatpak override --user --no-talk-name=org.kde.KWin io.github.Techlm77.NowCaption
flatpak override --user --no-talk-name=org.kde.plasmashell io.github.Techlm77.NowCaption
```

Docked captions then stay under fullscreen apps, or the panel keeps floating.

## Troubleshooting

- **No captions?** Make sure sound plays through your default output device. After switching to
  headphones, or after a problem, open **More options…** and press **Restart**.
- **First word missing?** With hard-to-hear speech, such as strong accents or unclear recordings, the
  first word after a pause is the one most often missed, as the speech model has nothing to go on
  yet. It has been much rarer since 1.2.0, and clear speech is rarely affected.

Something else? [Open an issue](https://github.com/Techlm77/NowCaption/issues).
