# Accessibility

NowCaption is made for people who are deaf or hard of hearing. If something in it is hard for you to read, reach
or use, that is a bug, and I'd like to hear about it.

This page says what NowCaption does today and what is known not to work yet. It hasn't been tested against an
accessibility standard, so it doesn't claim to meet one.

## Reading the captions

- **Text size:** from 18 to 60 pixels.
- **Colours:** nine text colours, on a black background you can make more solid or more see-through. The chosen
  colour is marked with a ring and a tick, not by colour alone.
- **Font:** your desktop's font or any other you have installed, such as one made for easy reading.
- **Room:** drag an edge for wider captions or more rows.
- **Place:** drag the captions anywhere, or dock them along an edge of the screen where your desktop allows it. They
  stay above other windows on most desktops. The exceptions known: a fullscreen window covers them on COSMIC and in KDE
  Plasma's X11 session, and on labwc the Flatpak's captions go behind the window you click.
- **Movement:** if animations are turned off for your desktop, words and rows appear at once. You can also choose
  how new words arrive under **More options… → Look**.
- **Sounds:** about 30 sounds that aren't speech show in brackets, such as [Doorbell], [Laughter] and [Smoke alarm].
  Please don't rely on NowCaption for alarms.

## Reading back

- The **transcript** keeps what was said, so you can scroll back, select, copy and save it.
- **Find** (Ctrl+F) searches it.
- If you scroll up to re-read something, the transcript stays where you are. A button such as "3 new lines" shows
  that people are still talking, and takes you back to the newest line.

## Keyboard and touch

- **In any app:** Ctrl+Alt+C shows or hides the captions and Ctrl+Alt+P pauses them, once you turn on
  **Keyboard shortcuts** under **More options… → Start and shortcuts** (KDE Plasma 6 and GNOME 48 or newer). On any other
  desktop, set up a shortcut of your own that runs `nowcaption --toggle` or `nowcaption --pause`.
- **Where the captions are an ordinary window** (GNOME and Cinnamon, for example), while they have the keyboard:

  | Keys | What they do |
  |---|---|
  | Ctrl and + or − | Larger or smaller text |
  | Ctrl+T | Open the transcript |
  | Ctrl+, | Open More options |
  | Ctrl+S | Save the transcript |
  | Ctrl+Q | Quit |

- **In the transcript:** Ctrl+F finds, Enter goes to the next match, Shift with the arrow keys selects, and Ctrl+W
  closes the window.
- **In the teleprompter:** Space pauses, the arrow keys move through the script or change a steady speed, and F11 is
  full screen.
- **On a touchscreen:** touch and hold the captions for the menu.

For the `nowcaption` commands on this page, the Flatpak uses `flatpak run io.github.Techlm77.NowCaption` in place of
`nowcaption`, and the AppImage its own path.

## Screen readers

- Buttons that show only an icon or a colour have a name for screen readers to read.
- The captions are real text, marked as a status message.
- While two apps are captioned separately, each app has a status message of its own, with the app's name before its
  words. Those messages are labels for a screen reader to read out, not text you can move through; the transcript is
  text, with the names too. I haven't tried two apps with Orca or a braille display yet.
- The transcript has a text cursor, so you can move through it with the keyboard.
- When you have scrolled up in the transcript, new lines are announced politely ("3 new lines below"): when the button
  first appears, then at most every 30 seconds.

## Offline and private

Captions are made on your own computer. English works offline from the start, and other languages do once they are
downloaded. There is no account, and your audio never leaves your computer.

## Known problems

- **The captions' menu needs a mouse or a touchscreen.** No key opens it, so there is no keyboard way to change the
  text colour, the background, the language or the position from the captions. Moving and resizing them needs a
  pointer too.
- **Where the captions can dock** (KDE Plasma on Wayland, for example), they take the keyboard only while their menu is open, so the keys in
  the table above don't work, and changing the text size needs the menu. **Open transcript**, **More options** and
  **Quit** are also in the menu of NowCaption's icon in your app launcher, or run `nowcaption --transcript`,
  `nowcaption --options` or `nowcaption --quit`.
- **Screen readers and braille displays haven't been tested yet.** The names and announcements above are in the app,
  but I haven't checked how well they work in daily use, for example with Orca. If you try it, please say how it went.
- **High contrast hasn't been tested**, and the captions keep their own colours whatever your desktop's setting. For the
  strongest contrast, use white or yellow text and set the background to 100%.
- **Menus and windows are in English only**, whichever language you caption.
- **Captions can be wrong**, more so with noise, strong accents or several people talking at once, and they don't say
  who is speaking.

## Tell me about a problem

- [Open a bug report](https://github.com/Techlm77/NowCaption/issues/new?template=bug-report.yml) and tick the
  accessibility box, or [suggest an improvement](https://github.com/Techlm77/NowCaption/issues/new?template=feature-request.yml).
- To write privately, email [techlm77@nowcaption.co.uk](mailto:techlm77@nowcaption.co.uk).

Say what you were trying to do and what got in the way. You don't need to know the cause, or to share anything about
yourself.
