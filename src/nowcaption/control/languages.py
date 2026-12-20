"""Languages: the language the captions are in, and the language packs that More options downloads,
updates and removes. Only one language's speech model is loaded at a time: choosing another swaps
it live (RecognitionWorker.set_language). Downloads run on a thread of their own, one at a time,
and NowCaption goes online only when the user presses Download, Update or Check for updates.
Uses the app's settings, window, worker and More options; never imports the windows (ui), and
app.py only for annotations."""
from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from gi.repository import GLib

from .. import engine

if TYPE_CHECKING:  # for annotations only
    from ..app import NowCaption

LOG = logging.getLogger(__name__)
ENGLISH = engine.ENGLISH


@dataclass
class Job:
    """A download that is running: its language, what it is doing and how far it is."""
    language: str
    name: str
    update: bool = False       # a newer version of a language already installed
    stage: str = 'download'    # 'download', then 'install' (checking and unpacking)
    fraction: float = 0.0
    cancel: threading.Event = field(default_factory=threading.Event)


@dataclass(frozen=True)
class LanguageRow:
    """One language as More options lists it."""
    language: str
    title: str                 # French (Français)
    installed: int | None      # the version installed, if any
    offered: int | None        # the newest version that can be downloaded, if any
    download_bytes: int        # of that version
    pack_bytes: int            # of the version installed, on disk
    in_use: bool               # the language spoken (or being switched to)
    removable: bool            # installed from More options
    job: Job | None            # its download, while it runs
    busy: bool                 # some download or check is running

    @property
    def update(self) -> bool:
        """A newer version can be downloaded."""
        return self.installed is not None and self.offered is not None and self.offered > self.installed


def lower_priority() -> None:
    """Run this thread at a low CPU priority, so checking a download never slows a game or the captions."""
    try:
        os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
    except (AttributeError, OSError):
        pass


class Languages:
    """The language actions (see actions.add_actions) and what More options shows of them. All
    methods run on the GTK thread; the download and check threads report back with GLib.idle_add."""

    def __init__(self, app: NowCaption) -> None:
        self.app = app
        self.catalogue = engine.current_catalogue()  # no network: NowCaption's own copy, or the last fetched
        self.installed = engine.installed_packs()
        self.listed = [code for code, _, _ in self.spoken()]  # in the captions' menu, under Language
        self.in_use = None     # the pack the captions use, None for English
        self.target = None     # the pack asked for last, None for English
        self.switching = False  # the worker is loading target's model
        self.job = None        # the download that is running
        self.checking = False  # Check for updates is running
        self.message = ''      # what happened last, for More options
        self.start_warning = ''  # shown once captions are ready
        self.retire = []       # older versions to remove once the newer one is in use
        self.fresh = None      # an update just installed: if it will not load, it goes again
        self.remove_after = None  # a pack to remove once the captions no longer use it

    # --- names --------------------------------------------------------------------------

    def name(self, code: str) -> str:
        """A language's English name."""
        if code == ENGLISH:
            return 'English'
        offer, pack = self.catalogue.offers.get(code), self.installed.get(code)
        return offer.name if offer else pack.name if pack else code

    def title(self, code: str) -> str:
        """'French (Français)'."""
        offer = self.catalogue.offers.get(code)
        return offer.title if offer else self.name(code)

    def refresh(self) -> None:
        """Look again at the packs installed (reads only their manifests and file sizes)."""
        self.installed = engine.installed_packs()

    # --- the language spoken ------------------------------------------------------------

    def start_pack(self) -> engine.Pack | None:
        """The pack to start captioning with: the saved language's, or None for English, also when
        that language's pack is missing (a warning says so once captions are ready)."""
        code = self.app.settings.get('language')
        pack = self.installed.get(code) if code != ENGLISH else None
        if code != ENGLISH and pack is None:
            self.start_warning = f'{self.name(code)} is not installed any more, so captions are in English.'
            self.set_choice(ENGLISH)
        self.in_use = self.target = pack
        return pack

    def set_choice(self, code: str) -> None:
        """Remember code as the language spoken, and show it as chosen."""
        self.app.settings.set('language', code)
        action = self.app.lookup_action('language')
        if action:
            action.set_state(GLib.Variant('s', code))

    def on_language(self, action, value):
        """The 'language' action (Language, in the captions' menu): caption in that language from now
        on, if its pack is installed."""
        code = value.get_string()
        if self.app.closing or self.app.quitting.quit_requested:
            return
        pack = None
        if code != ENGLISH:
            self.refresh()
            pack = self.installed.get(code)
            if pack is None:
                self.message = f'{self.name(code)} is not installed.'
                self.changed()
                return
        self.set_choice(code)
        self.switch(pack)

    def switch(self, pack: engine.Pack | None) -> None:
        """Have the worker caption with pack (None: English), unless it already does or will."""
        if pack == self.target:
            return
        self.target, self.switching = pack, True
        worker = self.app.listening.worker
        if worker is None:  # not started yet: start_pack reads the setting
            self.in_use, self.switching = pack, False
            return self.changed()
        worker.set_language(pack)
        window, message = self.app.window, f'Loading the {engine.language_name(pack)} speech model…'
        if window and self.app.listening.ready:
            window.show_status(message, sticky=True)
        elif window:  # the last model failed to load: this one replaces its error, or gets its own
            self.app.listening.cancel_recognition_retry(reset=True)
            window.show_failure('model', message)
        self.changed()

    def on_ready(self) -> None:
        """Captions are ready: say why they are not in the language chosen, if that happened."""
        if self.start_warning and self.app.window:
            self.app.window.show_status(self.start_warning, seconds=8)
        self.start_warning = ''

    def on_switched(self, pack: engine.Pack | None) -> None:
        """The worker's 'language' event: pack's model captions now."""
        self.in_use = pack
        if pack == self.target and self.switching:
            self.switching = False
            if self.app.window:
                self.app.window.show_status(f'Captions are now in {engine.language_name(pack)}.', seconds=3)
        if not self.switching:
            self.fresh = None
            self.tidy_up()
        self.changed()

    def on_switch_failed(self, pack: engine.Pack | None, message: str) -> None:
        """The worker's 'language-error' event: pack's model would not load, so the language before
        it carries on (English, if it was the one to start with)."""
        if self.in_use == pack:  # at start: the worker falls back to English
            self.in_use = None
        if pack == self.target:
            self.switching = False
            self.target = self.in_use
            self.set_choice(self.in_use.language if self.in_use else ENGLISH)
        if pack is not None and pack == self.fresh:  # an update that will not load goes again
            self.fresh = None
            self.retire = [p for p in self.retire if p.language != pack.language]
            self.remove_quietly(pack)
            message += f' {pack.name} stays at the version before.'
        self.remove_after = None
        self.refresh()
        if self.app.listening.ready and self.app.window:
            self.app.window.show_status(message, seconds=8)
        else:
            self.start_warning = message
        self.changed()

    # --- downloads ----------------------------------------------------------------------

    def download(self, code: str) -> None:
        """Download and install code's newest pack (Download, or Update), on a thread."""
        if self.job or self.checking or self.app.closing or code == ENGLISH:
            return
        self.job = Job(code, self.name(code), update=code in self.installed)
        self.message = ''
        threading.Thread(target=self.download_thread, args=(self.job,), name='nowcaption-download',
                         daemon=True).start()
        self.changed()

    def cancel(self) -> None:
        """Cancel the download that is running; nothing it did stays."""
        if self.job:
            self.job.cancel.set()

    def stop(self) -> None:
        """NowCaption is quitting: stop the download (an interrupted one is cleaned up next time)."""
        self.cancel()

    def download_thread(self, job: Job) -> None:
        """The download's thread: fetch the live list of languages, then download and install."""
        lower_priority()
        shown = [None]

        def progress(stage, fraction):
            step = (stage, int(fraction * 100))
            if step != shown[0]:  # whole per cents only, not every piece
                shown[0] = step
                GLib.idle_add(self.on_progress, job, stage, fraction)
        try:
            catalogue = engine.fetch_catalogue()
            GLib.idle_add(self.on_catalogue, catalogue)
            offer = catalogue.offers.get(job.language)
            if offer is None:
                raise engine.InstallError(f'{job.name} cannot be downloaded any more.')
            have = engine.find_pack(job.language)
            if have and have.version >= offer.version:
                GLib.idle_add(self.on_downloaded, job, None, f'{job.name} is up to date.')
                return
            pack = engine.install_pack(offer, progress, job.cancel.is_set)
        except engine.Cancelled:
            GLib.idle_add(self.on_downloaded, job, None, 'Download cancelled.')
        except engine.InstallError as e:
            GLib.idle_add(self.on_downloaded, job, None, str(e))
        except Exception as e:  # never leave the row downloading for ever
            LOG.exception('Installing %s failed', job.name)
            GLib.idle_add(self.on_downloaded, job, None, f'Could not install {job.name}: {e}.')
        else:
            GLib.idle_add(self.on_downloaded, job, pack, '')

    def on_progress(self, job, stage, fraction):
        """The download's progress, on the GTK thread."""
        job.stage, job.fraction = stage, fraction
        if self.job is job:
            self.changed()
        return False

    def on_catalogue(self, catalogue):
        """A live list of languages arrived: use it from now on."""
        self.catalogue = catalogue
        self.changed()
        return False

    def on_downloaded(self, job, pack, message):
        """The download ended: installed (pack), or not (message says why)."""
        if self.job is job:
            self.job = None
        self.refresh()
        if pack is None:
            self.message = message
        else:
            older = [p for p in engine.all_packs()
                     if p.language == pack.language and p.version < pack.version and p.removable]
            updated = f'{pack.name} is updated to version {pack.version}.'
            if self.target is not None and self.target.language == pack.language:  # the language in use
                self.retire += older
                self.fresh = pack
                self.message = updated
                self.switch(pack)  # the old version goes once the new one captions
                self.tidy_up()  # at once, if nothing is listening yet
            else:
                for old in older:
                    self.remove_quietly(old)
                self.message = updated if job.update else (f'{pack.name} is ready: right-click the captions, then '
                                                           'choose it under Language.')
            self.refresh()
        self.changed()
        return False

    def check(self) -> None:
        """Check for updates: fetch the live list of languages, on a thread."""
        if self.checking or self.job or self.app.closing:
            return
        self.checking = True
        self.message = 'Checking for updates…'

        def run():
            lower_priority()
            try:
                catalogue = engine.fetch_catalogue()
            except engine.InstallError as e:
                GLib.idle_add(self.on_checked, None, str(e))
            except Exception as e:
                LOG.exception('Checking for updates failed')
                GLib.idle_add(self.on_checked, None, f'Could not check for updates: {e}.')
            else:
                GLib.idle_add(self.on_checked, catalogue, '')
        threading.Thread(target=run, name='nowcaption-check', daemon=True).start()
        self.changed()

    def on_checked(self, catalogue, error):
        """Check for updates is done: say which languages have one."""
        self.checking = False
        if catalogue is None:
            self.message = error
        else:
            self.catalogue = catalogue
            self.refresh()
            updates = [f'{self.name(code)} v{catalogue.offers[code].version}' for code, pack in self.installed.items()
                       if code in catalogue.offers and catalogue.offers[code].version > pack.version]
            self.message = (f'Updates: {", ".join(sorted(updates))}.' if updates else
                            'Your languages are up to date.' if self.installed else
                            'The list of languages is up to date.')
        self.changed()
        return False

    # --- removing -----------------------------------------------------------------------

    def remove(self, code: str) -> None:
        """Remove code's pack to free the space. The language in use is switched to English first."""
        self.refresh()
        pack = self.installed.get(code)
        if pack is None or (self.job and self.job.language == code):
            return
        if not pack.removable:
            self.message = f'{pack.name} came with this copy of NowCaption, so it cannot be removed here.'
        elif self.target is not None and self.target.language == code:
            self.remove_after = pack
            self.message = f'Switching to English, then removing {pack.name}…'
            self.set_choice(ENGLISH)
            self.switch(None)
            self.tidy_up()  # at once, if nothing was listening
        else:
            self.remove_now(pack)
        self.changed()

    def remove_now(self, pack: engine.Pack) -> None:
        """Remove every version of pack's language installed from More options."""
        try:
            for p in engine.all_packs():
                if p.language == pack.language and p.removable:
                    engine.remove_pack(p)
        except engine.InstallError as e:
            self.message = str(e)
        else:
            self.message = f'{pack.name} is removed.'
        self.refresh()

    def remove_quietly(self, pack: engine.Pack) -> None:
        """Remove one version, an old one; a failure is only logged (it is tried again next time)."""
        try:
            engine.remove_pack(pack)
        except engine.InstallError as e:
            LOG.warning('Could not remove %s: %s', pack.id, e)

    def tidy_up(self) -> None:
        """Once no switch is pending, remove the old versions and the pack waiting for it."""
        if self.switching:
            return
        for pack in self.retire:
            if self.in_use is None or self.in_use.id != pack.id:
                self.remove_quietly(pack)
        self.retire = []
        if self.remove_after and (self.in_use is None or self.in_use.language != self.remove_after.language):
            pack, self.remove_after = self.remove_after, None
            self.remove_now(pack)
        self.refresh()

    # --- what More options shows --------------------------------------------------------

    def changed(self) -> None:
        """Something More options shows changed: it shows it again, if it is open, and so do the
        lists of languages in the captions' menu, Subtitles from a file and the teleprompter."""
        listed = [code for code, _, _ in self.spoken()]
        if listed != self.listed:  # not at every step of a download: a menu that is open closes
            self.listed = listed
            if self.app.window:
                self.app.window.refresh_menu()
        if self.app.options:
            self.app.options.show_languages()
        if self.app.file_window:
            self.app.file_window.list_languages()
        if self.app.prompter_window:
            self.app.prompter_window.list_languages()

    def spoken(self) -> list[tuple[str, str, str]]:
        """The languages that can be chosen: (code, title, subtitle), English first."""
        packs = sorted(self.installed.values(), key=lambda p: self.title(p.language).casefold())
        return [(ENGLISH, 'English', 'Comes with NowCaption')] + [
            (p.language, self.title(p.language), f'Version {p.version}') for p in packs]

    def rows(self) -> list[LanguageRow]:
        """Every language that can be downloaded or is installed, by English name."""
        rows = []
        for code in set(self.catalogue.offers) | set(self.installed):
            offer, pack = self.catalogue.offers.get(code), self.installed.get(code)
            rows.append(LanguageRow(
                code, self.title(code), pack.version if pack else None, offer.version if offer else None,
                offer.bytes if offer else 0, pack.size if pack else 0,
                self.target is not None and self.target.language == code,
                bool(pack and pack.removable), self.job if self.job and self.job.language == code else None,
                bool(self.job or self.checking)))
        return sorted(rows, key=lambda row: row.title.casefold())
