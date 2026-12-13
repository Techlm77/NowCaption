#!/usr/bin/env python3
"""The release workflows (1.1.16) check the tag against pyproject.toml, and either may create
the release first. Their steps' scripts run with sh and a fake gh. Needs PyYAML.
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


@unittest.skipIf(yaml is None, 'needs PyYAML')
class ReleaseWorkflowTests(unittest.TestCase):
    """The workflow steps' scripts, run with sh and a fake gh."""

    def steps(self, workflow):
        jobs = yaml.safe_load((ROOT / '.github/workflows' / workflow).read_text())['jobs']
        return jobs, [step for job in jobs.values() for step in job['steps']]

    def run_step(self, script, env):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        # The release does not exist yet, and creating it fails: the other workflow just did.
        executable(root / 'bin/gh', '#!/bin/sh\necho "$*" >> "$GH_LOG"\n'
                   'case "$*" in "release view"*) [ -e "$GH_RELEASE" ] ;;\n'
                   '"release create"*) touch "$GH_RELEASE"; exit 1 ;; esac\n')
        env = dict(env, PATH=f'{root / "bin"}:{os.environ["PATH"]}', GH_LOG=str(root / 'gh.log'),
                   GH_RELEASE=str(root / 'release'))
        result = subprocess.run(['sh', '-e', '-c', script], cwd=ROOT, env=env, capture_output=True,
                                text=True, timeout=10)
        log = (root / 'gh.log').read_text().splitlines() if (root / 'gh.log').exists() else []
        return result, log

    def test_both_workflows_fail_early_on_a_tag_that_is_not_the_version(self):
        version = next(line.split('"')[1] for line in (ROOT / 'pyproject.toml').read_text().splitlines()
                       if line.startswith('version = '))
        for workflow, name in (('flatpak-repo.yml', 'GITHUB_REF_NAME'), ('appimage.yml', 'TAG')):
            jobs, steps = self.steps(workflow)
            check = next(s for s in steps if s.get('name') == 'Check the tag matches the version')
            build = jobs['build']['steps']
            first_build = next(i for i, s in enumerate(build)
                               if 'build' in (s.get('run', '') + s.get('name', '')).lower())
            self.assertLess(build.index(check), first_build, workflow)
            for tag, ok in (('v' + version, True), ('v0.0.1', False), (version, False)):
                result, _ = self.run_step(check['run'], {name: tag})
                self.assertEqual(result.returncode == 0, ok, (workflow, tag, result.stdout))

    def test_either_workflow_may_create_the_release_first(self):
        for workflow, files in (('flatpak-repo.yml', 'NowCaption-*.flatpak'),
                                ('appimage.yml', 'NowCaption-*.AppImage')):
            _, steps = self.steps(workflow)
            script = next(s['run'] for s in steps if 'gh release create' in s.get('run', ''))
            result, log = self.run_step(script, {'TAG': 'v9.9.9'})
            self.assertEqual(result.returncode, 0, (workflow, result.stderr))
            self.assertTrue(log[-1].startswith('release upload v9.9.9 ' + files), log)

    def test_containers_with_the_signing_key_are_pinned(self):
        jobs, _ = self.steps('flatpak-repo.yml')
        images = [job['container']['image'] for job in jobs.values() if 'container' in job]
        self.assertEqual(len(images), 2)
        for image in images:
            self.assertRegex(image, r'@sha256:[0-9a-f]{64}$')

    def test_a_model_release_hands_latest_back_to_the_newest_app_release(self):
        workflow = yaml.safe_load((ROOT / '.github/workflows/keep-latest.yml').read_text())
        on = workflow.get('on', workflow.get(True))  # YAML 1.1 reads a bare on as true
        self.assertEqual(on, {'release': {'types': ['published']}})
        [job] = workflow['jobs'].values()
        self.assertIn("!startsWith(github.event.release.tag_name, 'v')", job['if'])  # never for app releases
        [step] = job['steps']
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        tags = 'models-v3\nv1.1.16\nmodels-v2\nv1.1.9\nv1.1.10\n'
        executable(root / 'bin/gh', '#!/bin/sh\necho "$*" >> "$GH_LOG"\n'
                   f'case "$*" in "release list"*) printf \'{tags}\' ;; esac\n')
        env = dict(os.environ, PATH=f'{root / "bin"}:{os.environ["PATH"]}', GH_LOG=str(root / 'gh.log'))
        result = subprocess.run(['bash', '-e', '-o', 'pipefail', '-c', step['run']], env=env,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        log = (root / 'gh.log').read_text().splitlines()
        self.assertEqual(log[-1], 'release edit v1.1.16 --latest')  # by version, not by list order


    def test_arch_repository_keeps_the_key_apart_and_never_takes_latest(self):
        workflow = yaml.safe_load((ROOT / '.github/workflows/arch-repo.yml').read_text())
        on = workflow.get('on', workflow.get(True))  # YAML 1.1 reads a bare on as true
        self.assertEqual(on['push'], {'tags': ['v*']})
        self.assertEqual(workflow['permissions'], {'contents': 'read'})
        jobs = workflow['jobs']
        self.assertEqual([name for name, job in jobs.items() if 'secrets.' in repr(job)], ['sign'])
        self.assertEqual([name for name, job in jobs.items() if job.get('permissions', {}).get('contents') == 'write'],
                         ['publish'])
        for name, job in jobs.items():
            if 'container' in job:
                self.assertRegex(job['container']['image'], r'@sha256:[0-9a-f]{64}$', name)
            for step in job['steps']:
                # inputs and event data reach the scripts only through env, never pasted into them
                self.assertNotIn('${{', step.get('run', ''), name)
                if step.get('uses', '').startswith('actions/'):
                    self.assertRegex(step['uses'], r'@[0-9a-f]{40}$', name)
                if step.get('uses', '').startswith('actions/checkout'):
                    self.assertIs(step['with']['persist-credentials'], False, name)
        self.assertEqual(jobs['publish']['if'], "needs.plan.outputs.publish == 'true'")
        self.assertEqual(jobs['publish']['needs'], ['plan', 'sign'])

    def test_arch_repository_publishes_the_package_before_its_list_and_drops_old_ones(self):
        jobs = yaml.safe_load((ROOT / '.github/workflows/arch-repo.yml').read_text())['jobs']
        script = next(s['run'] for s in jobs['publish']['steps'] if 'gh release create' in s.get('run', ''))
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
        new = ['nowcaption-1.2.12-1-x86_64.pkg.tar.zst', 'nowcaption-1.2.12-1-x86_64.pkg.tar.zst.sig',
               'nowcaption.asc', 'nowcaption.db', 'nowcaption.db.sig', 'nowcaption.files', 'nowcaption.files.sig']
        (root / 'repo').mkdir()
        for name in new:
            (root / 'repo' / name).touch()
        (root / 'packaging/arch').mkdir(parents=True)
        (root / 'packaging/arch/release-notes.md').write_text('notes')
        env = dict(os.environ, PATH=f'{root / "bin"}:{os.environ["PATH"]}', STATE=str(root),
                   RELEASE_TAG='arch-repo', GITHUB_SHA='abc')
        for first in (True, False):
            old = [] if first else ['nowcaption-1.2.11-1-x86_64.pkg.tar.zst', 'nowcaption.db', 'nowcaption.asc',
                                    'nowcaption-1.2.11-1-x86_64.pkg.tar.zst.sig', 'NowCaption-1.2.11-x86_64.AppImage']
            (root / 'assets').write_text(''.join(f'{name}\n' for name in sorted(old)))
            (root / 'log').write_text('')
            if not first:
                (root / 'exists').touch()
            result = subprocess.run(['bash', '-e', '-o', 'pipefail', '-c', script], cwd=root, env=env,
                                    capture_output=True, text=True, timeout=20)
            kept = [name for name in old if not name.startswith('nowcaption')]
            self.assertEqual(result.returncode == 0, not kept, (result.stderr, (root / 'log').read_text()))
            log = (root / 'log').read_text().splitlines()
            if first:
                self.assertIn('--latest=false', next(line for line in log if line.startswith('release create')))
            self.assertFalse(any(line.startswith('release create') for line in log[1:] if not first))
            uploads = [i for i, line in enumerate(log) if line.startswith('release upload')]
            self.assertIn('nowcaption-1.2.12-1-x86_64.pkg.tar.zst ', log[uploads[0]])
            self.assertIn('nowcaption.db ', log[uploads[1]])
            deletes = [i for i, line in enumerate(log) if line.startswith('release delete-asset')]
            self.assertTrue(all(i > uploads[1] for i in deletes), log)
            self.assertEqual(sorted((root / 'assets').read_text().split()), sorted(new + kept))


    def test_apt_repository_keeps_the_key_apart_and_never_takes_latest(self):
        workflow = yaml.safe_load((ROOT / '.github/workflows/apt-repo.yml').read_text())
        on = workflow.get('on', workflow.get(True))  # YAML 1.1 reads a bare on as true
        self.assertEqual(on['push'], {'tags': ['v*']})
        self.assertEqual(workflow['permissions'], {'contents': 'read'})
        jobs = workflow['jobs']
        self.assertEqual([name for name, job in jobs.items() if 'secrets.' in repr(job)], ['sign'])
        self.assertEqual([name for name, job in jobs.items() if job.get('permissions', {}).get('contents') == 'write'],
                         ['publish'])
        for name, job in jobs.items():
            images = []
            if 'container' in job:
                image = job['container']['image']
                images = job['strategy']['matrix']['image'] if image == '${{ matrix.image }}' else [image]
            for image in images:
                self.assertRegex(image, r'@sha256:[0-9a-f]{64}$', name)
            for step in job['steps']:
                # inputs and event data reach the scripts only through env, never pasted into them
                self.assertNotIn('${{', step.get('run', ''), name)
                if step.get('uses', '').startswith('actions/'):
                    self.assertRegex(step['uses'], r'@[0-9a-f]{40}$', name)
                if step.get('uses', '').startswith('actions/checkout'):
                    self.assertIs(step['with']['persist-credentials'], False, name)
        self.assertEqual(jobs['publish']['if'], "needs.plan.outputs.publish == 'true'")
        self.assertEqual(jobs['publish']['needs'], ['plan', 'sign'])
        self.assertEqual(jobs['sign']['needs'], ['plan', 'test'])  # nothing is signed before it was tested
        # built on the oldest release it is for, tested and verified on each, on both architectures
        build_image = jobs['build']['container']['image']
        self.assertTrue(build_image.startswith('ubuntu:24.04@'), build_image)
        for name in ('test', 'verify'):
            matrix = jobs[name]['strategy']['matrix']
            self.assertEqual(matrix['arch'], ['amd64', 'arm64'], name)
            self.assertEqual([i.split('@')[0] for i in matrix['image']], ['debian:13', 'ubuntu:24.04', 'ubuntu:26.04'])
            self.assertIn(build_image, matrix['image'])

    def test_apt_repository_publishes_packages_before_lists_and_drops_old_ones(self):
        jobs = yaml.safe_load((ROOT / '.github/workflows/apt-repo.yml').read_text())['jobs']
        script = next(s['run'] for s in jobs['publish']['steps'] if 'gh release create' in s.get('run', ''))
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
        new = ['nowcaption_1.2.13-1_amd64.deb', 'nowcaption_1.2.13-1_arm64.deb', 'nowcaption.asc', 'Packages',
               'Packages.gz', 'Packages.xz', 'Release', 'Release.gpg', 'InRelease']
        (root / 'repo').mkdir()
        for name in new:
            (root / 'repo' / name).touch()
        (root / 'packaging/debian').mkdir(parents=True)
        (root / 'packaging/debian/release-notes.md').write_text('notes')
        env = dict(os.environ, PATH=f'{root / "bin"}:{os.environ["PATH"]}', STATE=str(root),
                   RELEASE_TAG='apt-repo', GITHUB_SHA='abc')
        for first in (True, False):
            old = [] if first else ['nowcaption_1.2.12-1_amd64.deb', 'nowcaption_1.2.12-1_arm64.deb', 'Packages',
                                    'InRelease', 'NowCaption-1.2.12-x86_64.AppImage']
            (root / 'assets').write_text(''.join(f'{name}\n' for name in sorted(old)))
            (root / 'log').write_text('')
            if not first:
                (root / 'exists').touch()
            result = subprocess.run(['bash', '-e', '-o', 'pipefail', '-c', script], cwd=root, env=env,
                                    capture_output=True, text=True, timeout=20)
            kept = [name for name in old if not name.startswith(('nowcaption', 'Packages', 'InRelease'))]
            self.assertEqual(result.returncode == 0, not kept, (result.stderr, (root / 'log').read_text()))
            log = (root / 'log').read_text().splitlines()
            if first:
                self.assertIn('--latest=false', next(line for line in log if line.startswith('release create')))
            self.assertFalse(any(line.startswith('release create') for line in log[1:] if not first))
            uploads = [line.split()[3:] for line in log if line.startswith('release upload')]
            order = [name for names in uploads for name in names if name != '--clobber']
            # the packages, then the lists that name them, then Release, InRelease (read first by apt) last
            self.assertGreater(order.index('Packages.xz'), order.index('nowcaption_1.2.13-1_arm64.deb'))
            self.assertLess(order.index('Packages.xz'), order.index('Release'))
            self.assertEqual(order[-1], 'InRelease')
            self.assertEqual(len(uploads[-1]), 2, uploads)  # InRelease alone, after the others are up
            last_upload = max(i for i, line in enumerate(log) if line.startswith('release upload'))
            deletes = [i for i, line in enumerate(log) if line.startswith('release delete-asset')]
            self.assertTrue(all(i > last_upload for i in deletes), log)
            self.assertEqual(sorted((root / 'assets').read_text().split()), sorted(new + kept))

    def test_apt_verify_runs_both_blocks_of_the_published_commands(self):
        jobs = yaml.safe_load((ROOT / '.github/workflows/apt-repo.yml').read_text())['jobs']
        notes = (ROOT / 'packaging/debian/release-notes.md').read_text()
        blocks = re.findall(r'^```sh\n(.*?)^```$', notes, re.S | re.M)
        self.assertEqual(len(blocks), 2)
        scripts = '\n'.join(s.get('run', '') for s in jobs['verify']['steps'])
        awks = re.findall(r"awk '(/\^```sh\$/ \{n\+\+; inside = 1; next\} /\^```\$/ \{inside = 0\} "
                          r"inside && n == (\d))'", scripts)
        self.assertEqual([n for _, n in awks], ['1', '2'])
        for program, n in awks:
            out = subprocess.run(['awk', program, str(ROOT / 'packaging/debian/release-notes.md')],
                                 capture_output=True, text=True, check=True).stdout
            self.assertEqual(out, blocks[int(n) - 1])


if __name__ == '__main__':
    unittest.main(verbosity=2)
