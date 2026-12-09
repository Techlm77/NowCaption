#!/usr/bin/env python3
"""Installing language packs from a local web server, with tiny fake packs: a good pack installs
beside the others and its download is deleted; a damaged download, an archive holding links,
paths elsewhere or files its manifest does not name, a cancel, a full disk, a slow or missing
server and a redirect away from https each leave everything as it was, with a plain reason.
"""
import io
import os
import socket
import tarfile
import tempfile
import time
import unittest
from collections import namedtuple
from pathlib import Path
from unittest.mock import patch

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine
from nowcaption.engine import catalogue, installer, packs
from support import fake_packs

Usage = namedtuple('Usage', 'total used free')


def offer_for(data, **kw):
    return catalogue._offer(fake_packs.offer(data, **kw))


def member(name, kind=tarfile.REGTYPE, data=b'x', link=''):
    info = tarfile.TarInfo(name)
    info.type, info.linkname, info.mode = kind, link, 0o644
    info.size = len(data) if kind == tarfile.REGTYPE else 0
    return info, data if kind == tarfile.REGTYPE else None


class InstallerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.site = self.root / 'site'
        self.site.mkdir()
        patcher = patch.dict(os.environ, XDG_DATA_HOME=str(self.root / 'data'), NOWCAPTION_MODELS='')
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch.object(packs, 'built_in_dirs', lambda: ())
        patcher.start()
        self.addCleanup(patcher.stop)
        self.folder = engine.user_models_dir()
        self.server = fake_packs.Server(self.site)
        self.addCleanup(self.server.close)

    def publish(self, data, language='fr', version=4, gz=True, **kw):
        """Put an archive on the server; returns its Offer."""
        offer = offer_for(data, language=language, version=version, gz=gz, **kw)
        (self.site / offer.file).write_bytes(data)
        return offer

    def install(self, offer, **kw):
        seen = []
        kw.setdefault('progress', lambda stage, fraction: seen.append((stage, fraction)))
        pack = engine.install_pack(offer, folder=self.folder, base=self.server.base, timeout=5, **kw)
        return pack, seen

    def assert_unchanged(self, before=()):
        """Nothing new in the models folder: no pack, no download, no temporary folder."""
        names = sorted(p.name for p in self.folder.iterdir()) if self.folder.exists() else []
        self.assertEqual(names, sorted(before))

    def refused(self, data, why, **kw):
        offer = self.publish(data, **kw)
        with self.assertRaises(engine.InstallError) as e:
            self.install(offer)
        self.assertIn(why, str(e.exception))
        self.assert_unchanged()
        return str(e.exception)

    def test_a_good_pack_installs_and_its_download_is_deleted(self):
        for gz in (True, False):
            with self.subTest(gz=gz):
                offer = self.publish(fake_packs.archive('fr', 4, gz=gz), gz=gz)
                pack, seen = self.install(offer)
                self.assertEqual(pack.folder, self.folder / 'nowcaption-fr-v4')
                self.assertTrue(pack.removable)
                self.assertEqual(engine.find_pack('fr'), pack)
                self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ['nowcaption-fr-v4'])
                self.assertEqual(sorted(p.name for p in pack.folder.iterdir()),
                                 sorted([*fake_packs.contents('fr', 4), 'manifest.json', 'SHA256SUMS']))
                self.assertEqual(seen[0], ('download', 0.0))
                self.assertIn(('download', 1.0), seen)
                self.assertEqual(seen[-1], ('install', 1.0))
                engine.remove_pack(pack)
                self.assertEqual(list(self.folder.iterdir()), [])

    def test_the_list_of_languages_is_fetched_and_kept(self):
        offer = fake_packs.offer(b'pack', language='de')
        (self.site / catalogue.FILE_NAME).write_bytes(fake_packs.catalogue(offer, updated='2099-01-01'))
        c = engine.fetch_catalogue(self.server.base, timeout=5)
        self.assertEqual(list(c.offers), ['de'])
        self.assertEqual(engine.current_catalogue(), c)
        catalogue.cache_file().unlink()

    def test_a_list_too_large_or_missing_is_refused_in_plain_words(self):
        (self.site / catalogue.FILE_NAME).write_bytes(b' ' * (catalogue.MAX_BYTES + 1))
        with self.assertRaisesRegex(engine.InstallError, 'Could not read the list of languages: it is too large'):
            engine.fetch_catalogue(self.server.base, timeout=5)
        (self.site / catalogue.FILE_NAME).unlink()
        with self.assertRaisesRegex(engine.InstallError, 'Could not get the list of languages: it was not found'):
            engine.fetch_catalogue(self.server.base, timeout=5)
        self.assertFalse(catalogue.cache_file().exists())

    def test_a_download_damaged_on_the_way_is_refused(self):
        data = fake_packs.archive()
        offer = offer_for(data)
        (self.site / offer.file).write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
        with self.assertRaisesRegex(engine.InstallError, 'The French download was damaged on the way. Try again.'):
            self.install(offer)
        self.assert_unchanged()

    def test_a_file_that_does_not_match_its_manifest_is_refused(self):
        files = fake_packs.contents('fr', 4)
        manifest = fake_packs.manifest('fr', 4, files)
        damaged = dict(files, **{'joiner.int8.onnx': files['joiner.int8.onnx'].upper()})  # same size
        self.refused(fake_packs.archive(files=damaged, manifest_data=manifest), 'is damaged (joiner.int8.onnx)')
        longer = dict(files, **{'tokens.txt': files['tokens.txt'] + b'more'})
        self.refused(fake_packs.archive(files=longer, manifest_data=manifest), 'does not match its manifest')
        missing = {k: v for k, v in files.items() if k != 'README.txt'}
        self.refused(fake_packs.archive(files=missing, manifest_data=manifest),
                     'does not match its manifest (README.txt)')
        self.refused(fake_packs.archive(members=[member('nowcaption-fr-v4/extra.bin')]),
                     'does not match its manifest (extra.bin)')

    def test_an_archive_without_its_own_manifest_is_refused(self):
        self.refused(fake_packs.archive(manifest_data=fake_packs.manifest('de', 4, fake_packs.contents('fr', 4))),
                     'is not a language pack: its manifest is for another pack')
        self.refused(fake_packs.archive(manifest_data=b'{'), 'is not a language pack')
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode='w:gz') as tar:
            for info, data in [member('nowcaption-fr-v4/tokens.txt')]:
                tar.addfile(info, io.BytesIO(data))
        self.refused(out.getvalue(), 'has no manifest')

    def test_links_devices_and_paths_outside_the_pack_are_refused(self):
        top = 'nowcaption-fr-v4'
        bad = {
            'a symlink': member(f'{top}/link', tarfile.SYMTYPE, link='/etc/passwd'),
            'a hard link': member(f'{top}/hard', tarfile.LNKTYPE, link=f'{top}/tokens.txt'),
            'a link named like a model file': member(f'{top}/x.onnx', tarfile.SYMTYPE, link='../../x'),
            'a device': member(f'{top}/dev', tarfile.CHRTYPE),
            'a fifo': member(f'{top}/fifo', tarfile.FIFOTYPE),
            'a folder inside': member(f'{top}/sub', tarfile.DIRTYPE),
            'a file in a folder inside': member(f'{top}/sub/x'),
            'a path upwards': member(f'{top}/../escape'),
            'a path from the root': member('/tmp/escape'),
            'another folder': member('nowcaption-de-v4/tokens.txt'),
            'a file at the top': member('escape'),
            'a hidden file': member(f'{top}/.hidden'),
            'a file twice': member(f'{top}/tokens.txt', data=b'tokens.txt fr v4\n'),
        }
        for why, extra in bad.items():
            with self.subTest(why):
                self.refused(fake_packs.archive(members=[extra]), 'holds something a language pack never has')
        self.assertFalse((self.root / 'escape').exists())

    def test_an_archive_that_is_not_one_is_refused(self):
        self.refused(b'not an archive at all', 'archive is damaged')
        self.refused(fake_packs.archive()[:-200], 'archive is damaged')

    def test_files_larger_than_the_list_says_are_refused(self):
        self.refused(fake_packs.archive(), 'archive is larger than the list of languages says', unpacked=50)

    def test_a_cancel_during_the_download_or_the_install_changes_nothing(self):
        offer = self.publish(fake_packs.archive())
        for stage in ('download', 'install'):
            with self.subTest(stage):
                seen = []
                with self.assertRaises(engine.Cancelled):
                    self.install(offer, progress=lambda s, f, seen=seen: seen.append(s),
                                 cancelled=lambda stage=stage, seen=seen: stage in seen)
                self.assert_unchanged()

    def test_not_enough_free_space_is_said_before_anything_is_downloaded(self):
        offer = self.publish(fake_packs.archive(), unpacked=118_000_000)
        with patch.object(installer.shutil, 'disk_usage', return_value=Usage(10**9, 10**9, 50_000_000)), \
                self.assertRaises(engine.InstallError) as e:
            self.install(offer)
        self.assertEqual(str(e.exception), 'Not enough free space: French needs 138 MB, and 50 MB is free.')
        self.assert_unchanged()

    def test_a_download_of_another_size_is_refused(self):
        data = fake_packs.archive()
        bigger = offer_for(data, bytes=len(data) - 1)
        (self.site / bigger.file).write_bytes(data)
        with self.assertRaisesRegex(engine.InstallError, 'not the size the list of languages gives'):
            self.install(bigger)
        self.assert_unchanged()

    def test_a_server_that_sends_more_or_less_than_it_said_is_refused(self):
        data = fake_packs.archive()

        class NoLength(fake_packs.Quiet):
            def send_header(self, name, value):
                if name != 'Content-Length':
                    super().send_header(name, value)

        server = fake_packs.Server(self.site, NoLength)
        self.addCleanup(server.close)
        self.server = server
        for size, why in ((len(data) - 10, 'larger than the list of languages says'),
                          (len(data) + 10, 'stopped before the end')):
            with self.subTest(why):
                offer = offer_for(data, bytes=size)
                (self.site / offer.file).write_bytes(data)
                with self.assertRaisesRegex(engine.InstallError, why):
                    self.install(offer)
                self.assert_unchanged()

    def test_a_missing_file_a_silent_server_and_no_server_are_said_in_plain_words(self):
        offer = offer_for(fake_packs.archive())
        with self.assertRaisesRegex(engine.InstallError, '^Could not download French: it was not found.$'):
            self.install(offer)

        class Silent(fake_packs.Quiet):
            def do_GET(self):
                time.sleep(2)

        silent = fake_packs.Server(self.site, Silent)
        self.addCleanup(silent.close)
        with self.assertRaisesRegex(engine.InstallError, 'there was no answer for 0.5 seconds'):
            engine.install_pack(offer, folder=self.folder, base=silent.base, timeout=0.5)
        with socket.socket() as s:  # a port nothing listens on
            s.bind(('127.0.0.1', 0))
            base = f'http://127.0.0.1:{s.getsockname()[1]}/'
        with self.assertRaisesRegex(engine.InstallError, 'could not connect. Check your internet connection'):
            engine.install_pack(offer, folder=self.folder, base=base, timeout=5)
        self.assert_unchanged()

    def test_a_redirect_away_from_https_is_not_followed(self):
        data = fake_packs.archive()
        offer = self.publish(data)
        target = self.server.base + offer.file

        class Redirect(fake_packs.Quiet):
            def do_GET(self):
                self.send_response(302)
                self.send_header('Location', target)
                self.end_headers()

        redirect = fake_packs.Server(self.site, Redirect)
        self.addCleanup(redirect.close)
        with self.assertRaisesRegex(engine.InstallError, 'Could not download French'):
            engine.install_pack(offer, folder=self.folder, base=redirect.base, timeout=5)
        self.assert_unchanged()
        with self.assertRaisesRegex(Exception, 'a redirect away from https was refused'):
            installer.HttpsRedirects().redirect_request(None, None, 302, 'Found', {}, 'http://example.org/x')

    def test_an_update_installs_beside_the_old_version_and_a_repair_replaces_it(self):
        old, _ = self.install(self.publish(fake_packs.archive('fr', 4)))
        new_offer = self.publish(fake_packs.archive('fr', 5), version=5)
        new, _ = self.install(new_offer)
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ['nowcaption-fr-v4', 'nowcaption-fr-v5'])
        self.assertEqual(engine.find_pack('fr'), new)
        (new.folder / 'encoder.int8.onnx').write_bytes(b'cut')
        self.assertEqual(engine.find_pack('fr'), old)
        repaired, _ = self.install(new_offer)
        self.assertEqual(engine.find_pack('fr'), repaired)
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ['nowcaption-fr-v4', 'nowcaption-fr-v5'])
        engine.remove_pack(old)
        self.assertEqual(engine.find_pack('fr'), repaired)
        self.assertEqual([p.name for p in self.folder.iterdir()], ['nowcaption-fr-v5'])

    def test_a_failed_repair_keeps_the_pack_that_was_there(self):
        pack, _ = self.install(self.publish(fake_packs.archive('fr', 4)))
        data = fake_packs.archive(members=[member('nowcaption-fr-v4/link', tarfile.SYMTYPE, link='x')])
        offer = offer_for(data)
        (self.site / offer.file).write_bytes(data)
        with self.assertRaises(engine.InstallError):
            self.install(offer)
        self.assertEqual(engine.find_pack('fr'), pack)
        self.assert_unchanged(['nowcaption-fr-v4'])

    def test_what_an_interrupted_install_left_is_cleared_and_a_pack_that_came_with_nowcaption_stays(self):
        self.folder.mkdir(parents=True)
        (self.folder / '.install-abc').mkdir()
        (self.folder / '.install-abc' / 'big').write_bytes(b'x' * 1000)
        (self.folder / '.nowcaption-de-v4.tar.gz.part').write_bytes(b'x')
        (self.folder / '.remove-nowcaption-pl-v5-1234').mkdir()
        (self.folder / 'keep.txt').write_text('not ours')
        self.install(self.publish(fake_packs.archive()))
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ['keep.txt', 'nowcaption-fr-v4'])
        built_in = packs.read_pack(fake_packs.write_pack(self.root / 'built-in', 'de', 4))
        self.assertFalse(built_in.removable)
        with self.assertRaisesRegex(engine.InstallError, 'came with this copy of NowCaption'):
            engine.remove_pack(built_in)
        self.assertTrue(built_in.folder.is_dir())



class CertificateTests(unittest.TestCase):
    """The AppImage's OpenSSL (Ubuntu's) only looks for certificates in /usr/lib/ssl, which most
    other systems don't have: https must also use the system's own bundle, or every download fails."""

    def system_bundle(self):
        for path in installer.CA_BUNDLES:
            if os.path.isfile(path):
                return path
        self.skipTest('no certificate bundle on this system')

    def test_the_system_bundle_is_loaded_even_when_openssl_has_no_certificates(self):
        bundle = self.system_bundle()
        with patch.dict(os.environ, {'SSL_CERT_FILE': '/nonexistent.pem', 'SSL_CERT_DIR': '/nonexistent'}):
            self.assertEqual(installer.tls_context(()).cert_store_stats()['x509_ca'], 0)  # the AppImage's case
            context = installer.tls_context(('/nonexistent/one.pem', bundle))
        self.assertGreater(context.cert_store_stats()['x509_ca'], 0)
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, installer.ssl.CERT_REQUIRED)

    def test_an_unreadable_bundle_is_skipped(self):
        with tempfile.NamedTemporaryFile('w', suffix='.pem') as bad:
            bad.write('not a certificate')
            bad.flush()
            context = installer.tls_context((bad.name,))
        self.assertTrue(context.check_hostname)

    def test_downloads_use_it(self):
        with patch.object(installer, 'tls_context', wraps=installer.tls_context) as made:
            installer.opener('https://example.invalid/')
        made.assert_called_once()


if __name__ == '__main__':
    unittest.main()
