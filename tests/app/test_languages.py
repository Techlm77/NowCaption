#!/usr/bin/env python3
"""Languages (control/languages.py): the language spoken at start and when it is chosen, live
switches and their failures, and More options' Download, Update, Cancel, Check for updates and
Remove, with tiny fake packs from a local web server. A fake worker and windows; the real
installer. Needs PyGObject (GLib), not a display.
"""
import os
import queue
import tempfile
import threading
import time
import unittest
from functools import partial
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine
from nowcaption.engine import catalogue, installer, packs
from support import fake_packs
from support.gtk import SKIP, nc

if nc:  # GTK is there
    from nowcaption.control import languages


class Settings(dict):
    def get(self, key):
        return self[key]

    def set(self, key, value):
        self[key] = value


class Action:
    def __init__(self):
        self.state = None

    def set_state(self, value):
        self.state = value.get_string()


class Window:
    def __init__(self):
        self.statuses, self.failures = [], []

    def show_status(self, message, seconds=None, sticky=False):
        self.statuses.append(message)

    def show_failure(self, kind, message):
        self.failures.append((kind, message))


class Options:
    def __init__(self):
        self.shown, self.picked = 0, []

    def show_languages(self):
        self.shown += 1

    def pick_language(self, code):
        self.picked.append(code)


class Worker:
    def __init__(self):
        self.languages = []

    def set_language(self, pack):
        self.languages.append(pack)


@unittest.skipIf(nc is None, SKIP)
class LanguagesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.site, self.built_in = self.root / 'site', self.root / 'built-in'
        self.site.mkdir()
        self.server = fake_packs.Server(self.site)
        self.addCleanup(self.server.close)
        self.ran = queue.Queue()  # what the download and check threads hand to the GTK thread
        for patcher in (
                patch.dict(os.environ, XDG_DATA_HOME=str(self.root / 'data'), XDG_CACHE_HOME=str(self.root / 'cache'),
                           NOWCAPTION_MODELS=''),
                patch.object(packs, 'built_in_dirs', lambda: (self.built_in,)),
                patch.object(engine, 'fetch_catalogue', partial(installer.fetch_catalogue, self.server.base, 5)),
                patch.object(engine, 'install_pack', partial(installer.install, base=self.server.base, timeout=5)),
                patch.object(languages, 'GLib', NS(idle_add=lambda f, *a: self.ran.put((f, a)),
                                                   Variant=nc.GLib.Variant))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.user = engine.user_models_dir()
        self.entries = {}
        self.action, self.window, self.options, self.worker = Action(), Window(), Options(), Worker()
        self.app = NS(settings=Settings(language='en'), lookup_action=lambda name: self.action,
                      listening=NS(worker=None, ready=True, cancel_recognition_retry=lambda reset: None),
                      window=self.window, options=self.options, closing=False, quitting=NS(quit_requested=False))

    def offer(self, language, version):
        """Put a pack on the server and in its list of languages."""
        data = fake_packs.archive(language, version)
        entry = fake_packs.offer(data, language, version)
        (self.site / entry['file']).write_bytes(data)
        self.entries[language] = entry
        (self.site / catalogue.FILE_NAME).write_bytes(fake_packs.catalogue(*self.entries.values()))

    def make(self):
        self.languages = languages.Languages(self.app)
        return self.languages

    def pump(self, until, timeout=10):
        """Run what the threads handed over, on this (the GTK) thread, until until() is true."""
        end = time.monotonic() + timeout
        while not until():
            f, args = self.ran.get(timeout=max(0.01, end - time.monotonic()))
            f(*args)

    def installed(self):
        return sorted(p.name for p in self.user.iterdir()) if self.user.exists() else []

    # --- the language spoken ----------------------------------------------------------------

    def test_the_saved_language_is_used_at_start_and_a_missing_one_falls_back_to_english(self):
        fake_packs.write_pack(self.user, 'fr', 4)
        self.app.settings['language'] = 'fr'
        pack = self.make().start_pack()
        self.assertEqual((pack.language, self.languages.in_use), ('fr', pack))
        self.app.settings['language'] = 'de'
        self.assertIsNone(self.make().start_pack())
        self.assertEqual((self.app.settings['language'], self.action.state), ('en', 'en'))
        self.languages.on_ready()
        self.assertEqual(self.window.statuses, ['German is not installed any more, so captions are in English.'])

    def test_choosing_a_language_switches_the_worker_live(self):
        fr = packs.read_pack(fake_packs.write_pack(self.user, 'fr', 4))
        lang = self.make()
        lang.start_pack()
        self.app.listening.worker = self.worker
        lang.on_language(None, nc.GLib.Variant('s', 'fr'))
        self.assertEqual(self.worker.languages, [fr])
        self.assertEqual(self.app.settings['language'], 'fr')
        self.assertEqual(self.window.statuses, ['Loading the French speech model…'])
        self.assertTrue(lang.rows()[[r.language for r in lang.rows()].index('fr')].in_use)
        lang.on_switched(fr)
        self.assertEqual(self.window.statuses[-1], 'Captions are now in French.')
        self.assertEqual((lang.in_use, lang.switching), (fr, False))
        lang.on_language(None, nc.GLib.Variant('s', 'fr'))  # the same again: nothing to do
        self.assertEqual(self.worker.languages, [fr])
        lang.on_language(None, nc.GLib.Variant('s', 'de'))
        self.assertEqual(lang.message, 'German is not installed.')
        self.assertEqual(self.worker.languages, [fr])

    def test_a_language_that_will_not_load_leaves_the_one_before(self):
        fr = packs.read_pack(fake_packs.write_pack(self.user, 'fr', 4))
        lang = self.make()
        lang.start_pack()
        self.app.listening.worker = self.worker
        lang.on_language(None, nc.GLib.Variant('s', 'fr'))
        lang.on_switch_failed(fr, 'Could not load the French speech model: damaged.')
        self.assertEqual((self.app.settings['language'], self.action.state, lang.target), ('en', 'en', None))
        self.assertEqual(self.window.statuses[-1], 'Could not load the French speech model: damaged.')
        self.assertEqual(self.installed(), ['nowcaption-fr-v4'])  # a pack that was there stays

    def test_the_spoken_list_is_english_then_the_installed_languages_by_name(self):
        fake_packs.write_pack(self.user, 'pl', 5)
        fake_packs.write_pack(self.built_in, 'de', 4)
        self.assertEqual(self.make().spoken(), [('en', 'English', 'Comes with NowCaption'),
                                                ('de', 'German (Deutsch)', 'Version 4'),
                                                ('pl', 'Polish (Polski)', 'Version 5')])

    # --- downloads --------------------------------------------------------------------------

    def test_a_download_installs_the_language_and_offers_it(self):
        self.offer('fr', 4)
        lang = self.make()
        lang.download('fr')
        self.assertEqual(lang.job.language, 'fr')
        lang.download('de')  # one at a time
        self.assertEqual(lang.job.language, 'fr')
        stages = []
        def done():
            if lang.job is None:
                return True
            stages.append((lang.job.stage, lang.job.fraction))
            return False
        self.pump(done)
        self.assertIn('fr', lang.installed)
        self.assertEqual(lang.message, 'French is ready: choose it under Language spoken, then press Apply.')
        self.assertEqual(self.options.picked, ['fr'])
        self.assertEqual(self.installed(), ['nowcaption-fr-v4'])
        self.assertIn(('install', 1.0), stages)
        row = {r.language: r for r in lang.rows()}['fr']
        self.assertEqual((row.installed, row.offered, row.update, row.removable, row.busy), (4, 4, False, True, False))

    def test_an_update_of_the_language_in_use_switches_live_then_removes_the_old_version(self):
        old = packs.read_pack(fake_packs.write_pack(self.user, 'fr', 4))
        self.offer('fr', 5)
        self.app.settings['language'] = 'fr'
        lang = self.make()
        lang.start_pack()
        self.app.listening.worker = self.worker
        lang.download('fr')
        self.pump(lambda: lang.job is None)
        new = lang.installed['fr']
        self.assertEqual(new.version, 5)
        self.assertEqual(self.worker.languages, [new])
        self.assertEqual(self.installed(), ['nowcaption-fr-v4', 'nowcaption-fr-v5'])  # v4 still captions
        lang.on_switched(new)
        self.assertEqual(self.installed(), ['nowcaption-fr-v5'])
        self.assertEqual(lang.message, 'French is updated to version 5.')
        self.assertNotEqual(old, new)

    def test_an_update_that_will_not_load_is_removed_and_the_old_version_carries_on(self):
        old = packs.read_pack(fake_packs.write_pack(self.user, 'fr', 4))
        self.offer('fr', 5)
        self.app.settings['language'] = 'fr'
        lang = self.make()
        lang.start_pack()
        self.app.listening.worker = self.worker
        lang.download('fr')
        self.pump(lambda: lang.job is None)
        lang.on_switch_failed(lang.installed['fr'], 'Could not load the French speech model: damaged.')
        self.assertEqual(self.installed(), ['nowcaption-fr-v4'])
        self.assertEqual(self.window.statuses[-1],
                         'Could not load the French speech model: damaged. French stays at the version before.')
        self.assertEqual((lang.in_use, lang.target, self.app.settings['language']), (old, old, 'fr'))

    def test_a_failed_download_changes_nothing_and_says_why(self):
        self.offer('fr', 4)
        lang = self.make()
        (self.site / self.entries['fr']['file']).write_bytes(b'damaged')
        lang.download('fr')
        self.pump(lambda: lang.job is None)
        self.assertEqual(lang.message, 'The French download is not the size the list of languages gives. '
                                       'Press Check for updates, then try again.')
        self.assertEqual(self.installed(), [])
        self.server.close()
        lang.download('fr')
        self.pump(lambda: lang.job is None)
        self.assertEqual(lang.message, 'Could not get the list of languages: NowCaption could not connect. '
                                       'Check your internet connection.')

    def test_a_cancel_stops_the_download(self):
        self.offer('fr', 4)
        lang = self.make()
        started = threading.Event()
        real = engine.install_pack

        def install(offer, progress, cancelled):
            started.wait(5)
            return real(offer, progress, cancelled)
        with patch.object(engine, 'install_pack', install):
            lang.download('fr')
            lang.cancel()
            started.set()
            self.pump(lambda: lang.job is None)
        self.assertEqual(lang.message, 'Download cancelled.')
        self.assertEqual(self.installed(), [])

    def test_check_for_updates_names_the_languages_with_one(self):
        fake_packs.write_pack(self.user, 'fr', 4)
        self.offer('fr', 5)
        self.offer('de', 4)
        lang = self.make()
        lang.check()
        self.assertTrue(lang.rows()[0].busy)
        self.pump(lambda: not lang.checking)
        self.assertEqual(lang.message, 'Updates: French v5.')
        row = {r.language: r for r in lang.rows()}['fr']
        self.assertTrue(row.update)
        self.server.close()
        lang.check()
        self.pump(lambda: not lang.checking)
        self.assertTrue(lang.message.startswith('Could not get the list of languages'))

    # --- removing ---------------------------------------------------------------------------

    def test_remove_frees_the_space_and_the_language_in_use_switches_to_english_first(self):
        fake_packs.write_pack(self.user, 'pl', 5)
        fr = packs.read_pack(fake_packs.write_pack(self.user, 'fr', 4))
        self.app.settings['language'] = 'fr'
        lang = self.make()
        lang.start_pack()
        self.app.listening.worker = self.worker
        lang.remove('pl')
        self.assertEqual((lang.message, self.installed()), ('Polish is removed.', ['nowcaption-fr-v4']))
        lang.remove('fr')
        self.assertEqual(self.worker.languages, [None])
        self.assertEqual(self.app.settings['language'], 'en')
        self.assertEqual(self.installed(), ['nowcaption-fr-v4'])  # still captioning
        lang.on_switched(None)
        self.assertEqual((lang.message, self.installed()), ('French is removed.', []))
        self.assertNotIn('fr', lang.installed)
        self.assertIsNotNone(fr)

    def test_a_language_that_came_with_nowcaption_is_not_removed(self):
        fake_packs.write_pack(self.built_in, 'de', 4)
        lang = self.make()
        lang.remove('de')
        self.assertEqual(lang.message, 'German came with this copy of NowCaption, so it cannot be removed here.')
        self.assertTrue((self.built_in / 'nowcaption-de-v4').is_dir())


@unittest.skipIf(nc is None, SKIP)
class AboutTests(unittest.TestCase):
    def test_the_about_window_credits_each_language_installed(self):
        sections = []

        class About:
            def __init__(self, **kw):
                pass

            def add_legal_section(self, title, by, licence, terms):
                sections.append((title, by, terms))

            def present(self, parent):
                pass
        with tempfile.TemporaryDirectory() as tmp:
            fr = packs.read_pack(fake_packs.write_pack(tmp, 'fr', 4, sources=[
                {'use': 'Starting model', 'name': 'Model <one> & two', 'licence': 'CC-BY-4.0'}]))
            with patch.object(nc, 'Adw', NS(AboutDialog=About)), \
                    patch.object(nc.engine, 'sound_model_dir', lambda: None):  # no sound model
                nc.NowCaption.about(NS(languages=NS(installed={'fr': fr})))
        titles = [title for title, _, _ in sections]
        self.assertEqual(titles, ['Speech model', 'Punctuation model', 'French speech model', 'sherpa-onnx'])
        _, by, terms = sections[2]  # as markup, which the About window shows
        self.assertEqual(by, 'Trained by NowCaption from Model &lt;one&gt; &amp; two')
        self.assertEqual(terms, 'Creative Commons Attribution 4.0 International (CC-BY-4.0). Version 4. '
                                'Sources: Starting model: Model &lt;one&gt; &amp; two (CC-BY-4.0).')

    def test_with_the_sound_model_the_about_window_credits_it_and_the_sound_names(self):
        sections = []

        class About:
            def __init__(self, **kw):
                pass

            def add_legal_section(self, title, by, licence, terms):
                sections.append((title, by, licence, terms))

            def present(self, parent):
                pass
        with patch.object(nc, 'Adw', NS(AboutDialog=About)), \
                patch.object(nc.engine, 'sound_model_dir', lambda: Path('/sound-model')):
            nc.NowCaption.about(NS(languages=NS(installed={})))
        self.assertEqual([s[0] for s in sections],
                         ['Speech model', 'Punctuation model', 'Sound model', 'Sound names', 'sherpa-onnx'])
        _, by, licence, _ = sections[2]
        self.assertIn('CED-Tiny by Heinrich Dinkel, Yongqing Wang, Zhiyong Yan, Junbo Zhang, Yujun Wang (Xiaomi)', by)
        self.assertEqual(licence, nc.Gtk.License.APACHE_2_0)
        _, by, _, terms = sections[3]
        self.assertEqual(by, 'AudioSet ontology by Google')
        self.assertIn('CC BY-SA 4.0', terms)


if __name__ == '__main__':
    unittest.main()
