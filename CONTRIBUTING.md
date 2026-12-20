# Contributing to NowCaption

NowCaption is a GTK 4 / libadwaita app in Python. To run it from a checkout, see
"Run from source" in [README.md](README.md).

## Package layout

```
src/nowcaption/
  __init__.py  __main__.py  launch.py  app.py      # app.py = the Adw.Application, wiring only
  settings.py  style.py  words.py                  # plain data/config, no GTK imports at module level
  control/     # what the app does, one collaborator per job: Listening, History, Saving, Quitting,
               # Appearance, Languages, FileSubtitles (media.py reads its files), Prompter, the actions and menu (actions.py) and launch options (commands.py)
  engine/      # speech pipeline + transcript storage, and the language packs: finding them (packs.py),
               # the list of languages (catalogue.py) and installing them (installer.py).
               # No GTK/Adw (GStreamer only in capture.py)
  ui/          # every GTK widget and window
  desktop/     # desktop integration: XDG portals, autostart, KDE Plasma/KWin
```

Dependencies go one way, with no modules importing each other in a circle:

- `app` uses `control`, `ui`, `desktop`, `engine`, `settings` and `words`: it makes the
  collaborators and the windows and wires them together;
- `control` uses `engine`, `words` and `style`. Each collaborator holds the app and reaches the
  windows, the settings and the other collaborators through it;
- `ui` uses `engine`, `desktop`, `settings`, `style` and `words` (how Chinese is split into words
  and joined for reading), never `control` or `app`. A window holds the
  app and uses only: the methods app.py groups under "what the windows ask of the app"
  (`history_days()`, `save_transcript()`, `worker`…), short forwarders to a collaborator, and
  `set_words()`; its start-at-login and shortcut methods (`starts_at_login()`, `set_autostart()`,
  `set_shortcuts()`); its actions (`app.colour`, `lookup_action()`); and the attributes `settings`,
  `word_list`, `shortcuts`, `fullscreen_watch`, `panel_float`, `prompter`, `closing` and `started`;
- `desktop` uses nothing else in NowCaption;
- `engine` uses `words` only, and never gi: `engine/capture.py` imports GStreamer inside
  `Capture.__init__`, when a Capture is made, so the engine imports with NumPy alone;
- `settings` uses `style` and `engine` (the history constants and `ENGLISH`); `style` and `words` use nothing else
  in NowCaption. None of the three imports GTK at module level (`settings` keeps its file with
  GLib's key file);
- only `launch` imports `app`, inside `main()` once gtk4-layer-shell is loaded, and `__main__` imports
  only `launch`. The package's own `__init__.py` holds the version and imports nothing.

Imports under `if TYPE_CHECKING:` never run, so they may name a type against these directions:
`control` names `NowCaption` that way, and `desktop` names `Settings`. The windows leave the app
unannotated (their tests pass fakes). Imports inside functions do run, so they follow the rules.

`tests/layout/test_architecture.py` checks these rules. It reads the source with `ast` and imports
nothing, so it needs only the standard library, and each failure names the file, the line and the
rule broken. A new top-level module or package goes in the layout above and in the test's `MAY_USE`
table.

A package's `__init__.py` states its public API (explicit imports and `__all__`), so other
code can write `engine.RecognitionWorker`. It stays short, with no logic in it.

## Conventions

- One clear responsibility per module and per class. Each module starts with a short
  docstring saying what it does. The dependency rules live here, under "Package layout", where
  `tests/layout/test_architecture.py` checks them, and each package's `__init__.py` docstring repeats its
  own rule in a line.
- No GTK or Adw in `engine/`: it must import with NumPy alone, so its tests run anywhere.
- Only `engine/installer.py` goes online, and only when the user presses Download, Update or
  Check for updates in More options: never at start or in the background. Its addresses are its
  fixed `BASE_URL` plus a file name that `catalogue.py` has checked, never an address from the
  list of languages. Tests point it at a local web server by passing `base=`.
- Only one speech model is loaded at a time for live captions: another language is swapped in by
  `RecognitionWorker.set_language`, which lets the old model go before the new one loads. Subtitles
  from a file load one of their own while they are made (`engine/file_transcriber.py`), and so does
  the teleprompter while it is read (`control/prompter.py`).
- `control/media.py` reads files on this computer only. It refuses GStreamer's elements that fetch
  what a file merely names (a playlist's addresses), so opening a file never goes online.
- Comments explain *why*, not what the next line does. Plain English, British spelling.
- Public classes, functions and methods have a docstring (a class's covers its `__init__`), GTK
  signal handlers and virtual methods (`on_*`, `do_*`) included. Most also have type hints
  (Python 3.10 syntax, `X | None`). Those without are mostly callbacks whose arguments GTK, GLib,
  D-Bus or GStreamer pass in (the `on_*` and `do_*` methods, timers, D-Bus signals),
  sherpa-onnx's model objects, and the app the windows take, which their tests replace with
  fakes. Modules with annotations start with `from __future__ import annotations`, so
  annotations cost nothing at run time. `Callable` and `Iterable` come from `collections.abc`
  (the standard library has loaded it already); anything else needed only for annotations is
  imported under `if TYPE_CHECKING:`.
- Python 3.10 is the oldest supported version; CI also runs 3.12 and 3.14.
- Tests are never weakened: don't loosen an assertion or delete a test to make a change pass.
  When code moves, point the test at its new place (a monkeypatch must target the module where
  the name is looked up).

## Running the tests

`tests/run.py` runs the tests the way CI does, each test module in a process of its own:

```sh
python3 tests/run.py                  # the core tests: Python 3.10+ and NumPy are enough
/usr/bin/python3 tests/run.py --gui   # the GUI tests, each module under xvfb-run
/usr/bin/python3 tests/run.py --all   # everything CI runs
python3 tests/run.py tests/engine     # one folder, or name test modules
```

A module is a GUI test when it imports `gi`, `cairo` or `yaml`, itself or through
`tests/support`: it needs the system's Python with PyGObject (GTK 4, libadwaita) and PyYAML,
and `xvfb-run`. The runner gives GUI tests `NOWCAPTION_REQUIRE_GUI_TESTS=1`, so a missing GTK
fails them instead of skipping them; `--list` shows which group each module is in. CI's
`reliability` job runs the core tests on Python 3.10, 3.12 and 3.14, and its `app` job the GUI
tests. A test module also runs on its own, from the repository root:

```sh
PYTHONPATH=src:tests python3 tests/engine/test_worker.py
```

The tests are grouped by what they test, mirroring `src/nowcaption/`:

```
tests/
  run.py       # the runner
  support/     # what test modules share: fakes, the private XDG folders, GTK and the display
  engine/      # engine/ and words.py: worker, Captioner, punctuation, capture, history, models,
               # language packs, the list of languages and installing them
  app/         # app.py, control/ and settings.py: listening, saving, quitting, commands, languages
  ui/          # the windows: caption window, docking, pointer, animations, options, transcript
  desktop/     # desktop/: KDE Plasma's panels, autostart
  layout/      # the package layout's dependency rules, read from the source
  packaging/   # the version, the speech model's files, the AppImage, the Flatpak's launcher, the release workflows
  tools/       # the scripts in tools/ and tests/, and the benchmark's scoring
```

A new test goes in the module named after what it tests (`ui/caption_window/docking.py` is
tested in `ui/test_docking.py`), as a `unittest.TestCase` whose docstring says why it exists.
Every test module that imports NowCaption imports `support.sandbox` among its first imports: it
gives the process private XDG folders (no test may touch the user's settings, transcript or
history). Fakes and helpers that
more than one module needs go in `tests/support/`, never in a test module: test modules never
import each other. Tests that build the real application use `support.gtk` (and
`support.windows` for windows); those that need only NumPy run the application's own methods
through `support.app_loader`.

The scripts at the top of `tests/` are run by hand. `tests/test_live.py` and
`tests/test_memory.py` need the downloaded models and sherpa-onnx (the `.venv` that
`tools/run-dev.sh` sets up), and `test_live.py` also a PulseAudio or PipeWire server.
`tests/test_packs_live.py` runs real language packs through the worker (set `NOWCAPTION_PACKS`
to a folder of them; its docstring says more).
`tests/test_flatpak.sh` tests an installed Flatpak, with `capture_print.py`, `transcript_check.py`
and the clips in `tests/fixtures/`. Also check that everything compiles:

```sh
python3 -m compileall -q src tests benchmark tools
```

## Lint

The rules are in `pyproject.toml` under `[tool.ruff]`, each ignored rule with its reason. CI
runs Ruff 0.17.4 (`pip install ruff==0.17.4`; other versions may differ slightly):

```sh
ruff check src benchmark tools tests
```

There is no formatter: don't
reformat code you are not otherwise changing. When a finding is a false positive, add
`# noqa: <code>` with a comment saying why, rather than rewriting working code to please it.

## Releases

The version is written in three places that must agree (`tests/test_version.py` checks):
`pyproject.toml`, `src/nowcaption/__init__.py` and the newest `<release>` in
`data/io.github.Techlm77.NowCaption.metainfo.xml`. Push `main` and wait for CI to pass before
pushing the `v*` tag; the tag builds the Flatpak and AppImage release files.
The Debian package ([packaging/debian](packaging/debian/)) has no version of its own to change: its
workflow takes it from the tag.
