#!/usr/bin/env python3
"""The RPM repositories' workflow (.github/workflows/rpm-repo.yml) keeps the signing key apart,
pins what it runs, never takes Latest, keeps each distribution apart, and publishes a repository
before deleting the files of the one before. Its publish script runs with a fake gh. Needs PyYAML.
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from support.fakes import executable

try:
    import yaml
except ImportError:
    yaml = None

ROOT = Path(__file__).resolve().parents[2]  # the repository
WORKFLOW = ROOT / '.github/workflows/rpm-repo.yml'


@unittest.skipIf(yaml is None, 'needs PyYAML')
class RpmWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = yaml.safe_load(WORKFLOW.read_text())
        cls.jobs = cls.workflow['jobs']

    def test_keeps_the_key_apart_and_pins_what_it_runs(self):
        on = self.workflow.get('on', self.workflow.get(True))  # YAML 1.1 reads a bare on as true
        self.assertEqual(on['push'], {'tags': ['v*']})
        self.assertEqual(self.workflow['permissions'], {'contents': 'read'})
        self.assertEqual([name for name, job in self.jobs.items() if 'secrets.' in repr(job)], ['sign'])
        self.assertEqual([name for name, job in self.jobs.items()
                          if job.get('permissions', {}).get('contents') == 'write'], ['publish'])
        for name, job in self.jobs.items():
            images = [job['container']['image']] if 'container' in job else []
            images += [entry['image'] for entry in job.get('strategy', {}).get('matrix', {}).get('include', [])
                       if 'image' in entry]
            for image in images:
                if image.startswith('${{'):  # the matrix's, checked as such
                    continue
                if name == 'pythons':  # the newest releases on purpose: no key, nothing written
                    self.assertRegex(image, r':latest$')
                else:
                    self.assertRegex(image, r'@sha256:[0-9a-f]{64}$', name)
            for step in job['steps']:
                # inputs and event data reach the scripts only through env, never pasted into them
                self.assertNotIn('${{', step.get('run', ''), name)
                if step.get('uses', '').startswith('actions/'):
                    self.assertRegex(step['uses'], r'@[0-9a-f]{40}$', name)
                if step.get('uses', '').startswith('actions/checkout'):
                    self.assertIs(step['with']['persist-credentials'], False, name)
        # the job with the key installs its tools before the key is there, and runs nothing from the source
        sign = self.jobs['sign']['steps']
        names = [step.get('name', step.get('uses', '')) for step in sign]
        self.assertLess(names.index('Install the signing tools (before the key is there)'),
                        names.index('Import the signing key'))
        for step in sign:
            self.assertNotRegex(step.get('run', ''), r'\b(python3?|bash|sh|source) +\S*packaging/')

    def test_each_distribution_goes_through_on_its_own(self):
        for name in ('test', 'sign', 'publish', 'verify'):
            self.assertIn('!cancelled()', self.jobs[name]['if'], name)
            self.assertIs(self.jobs[name]['strategy']['fail-fast'], False, name)
        self.assertEqual(self.jobs['sign']['needs'], ['plan', 'test'])
        self.assertEqual(self.jobs['publish']['needs'], ['plan', 'sign'])
        self.assertIn("needs.plan.outputs.publish == 'true'", self.jobs['publish']['if'])
        # "sign" takes a distribution's packages only when every test of them passed
        tests = self.jobs['test']['strategy']['matrix']
        targets = {e['target']: e['distro'] for e in tests['include'] if 'target' in e}
        for entry in self.jobs['sign']['strategy']['matrix']['include']:
            expected = {f'{t}-{a}' for t, d in targets.items() if d == entry['distro'] for a in tests['arch']}
            self.assertEqual(set(entry['tested'].split()), expected, entry['distro'])
        builds = {(e['distro'], e['arch']) for e in self.jobs['build']['strategy']['matrix']['include']}
        self.assertEqual(builds, {(d, a) for d in ('fedora', 'opensuse') for a in ('x86_64', 'aarch64')})

    def test_the_same_images_everywhere(self):
        text = WORKFLOW.read_text()
        pins = {}
        for name, digest in re.findall(r'image: ([\w/]+:?\w*)@(sha256:[0-9a-f]{64})', text):
            pins.setdefault(name, set()).add(digest)
        self.assertEqual(set(pins), {'fedora:44', 'fedora:45', 'opensuse/tumbleweed'})
        for name, digests in pins.items():
            self.assertEqual(len(digests), 1, name)

    def test_publish_uploads_the_list_last_and_keeps_the_last_lists_files(self):
        script = next(s['run'] for s in self.jobs['publish']['steps'] if 'gh release create' in s.get('run', ''))
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        # A fake gh keeping the release's file names in "assets"
        executable(root / 'bin/gh', '#!/bin/bash\necho "$*" >> "$STATE/log"\n'
                   'case "$1 $2" in\n'
                   '"release view") [ -e "$STATE/exists" ] || exit 1\n'
                   '  if [ "$4" = --json ]; then cat "$STATE/assets"; fi ;;\n'
                   '"release create") touch "$STATE/exists" ;;\n'
                   '"release upload") for f in "${@:4}"; do [ "$f" = --clobber ] || basename "$f"; done |\n'
                   '  sort -u - "$STATE/assets" -o "$STATE/assets" ;;\n'
                   '"release delete-asset") grep -vxF "$4" "$STATE/assets" > "$STATE/a"\n'
                   '  mv "$STATE/a" "$STATE/assets" ;;\n'
                   'esac\n')
        # What the published repository's list names (repo-files.py reads it from GitHub)
        executable(root / 'bin/python3', '#!/bin/sh\ncat "$STATE/previous"\n')
        new = ['nowcaption-1.2.13-1.x86_64.rpm', 'nowcaption-1.2.13-1.aarch64.rpm', 'aaa-primary.xml.zst',
               'bbb-filelists.xml.zst', 'repomd.xml', 'repomd.xml.asc', 'nowcaption.asc', 'repomd.xml.key',
               'nowcaption.repo']
        (root / 'repo').mkdir()
        for name in new:
            (root / 'repo' / name).touch()
        (root / 'packaging/rpm').mkdir(parents=True)
        (root / 'packaging/rpm/fedora-release-notes.md').write_text('notes')
        env = dict(os.environ, PATH=f'{root / "bin"}:{os.environ["PATH"]}', STATE=str(root), DISTRO='fedora',
                   TITLE='Fedora repository (dnf)', GH_REPO='Techlm77/NowCaption', GITHUB_SHA='abc')
        last = ['nowcaption-1.2.12-1.x86_64.rpm', 'nowcaption-1.2.12-1.aarch64.rpm', 'zzz-primary.xml.zst',
                'repomd.xml']
        older = ['nowcaption-1.2.11-1.x86_64.rpm', 'yyy-primary.xml.zst']
        for first in (True, False):
            old = [] if first else last + older + ['repomd.xml.asc', 'nowcaption.asc']
            (root / 'assets').write_text(''.join(f'{name}\n' for name in sorted(old)))
            (root / 'previous').write_text('' if first else ''.join(
                f'{"package" if n.endswith(".rpm") else "file"} {n}\n' for n in last))
            (root / 'log').write_text('')
            if not first:
                (root / 'exists').touch()
            result = subprocess.run(['bash', '-e', '-o', 'pipefail', '-c', script], cwd=root, env=env,
                                    capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, (result.stderr, (root / 'log').read_text()))
            log = (root / 'log').read_text().splitlines()
            if first:
                create = next(line for line in log if line.startswith('release create'))
                self.assertIn('release create fedora-repo/repodata ', create)
                self.assertIn('--latest=false', create)
            uploads = [line for line in log if line.startswith('release upload')]
            self.assertEqual(len(uploads), 2)
            self.assertNotIn('repomd.xml ', uploads[0] + ' ')
            self.assertTrue(uploads[1].startswith('release upload fedora-repo/repodata repomd.xml.asc repomd.xml'))
            deletes = [line.split()[3] for line in log if line.startswith('release delete-asset')]
            after = log.index(uploads[1])
            self.assertTrue(all(log.index(f'release delete-asset fedora-repo/repodata {d} --yes') > after
                                for d in deletes))
            kept = [] if first else last
            self.assertEqual(sorted((root / 'assets').read_text().split()), sorted(set(new + kept)))


if __name__ == '__main__':
    unittest.main(verbosity=2)
