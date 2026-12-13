#!/usr/bin/env python3
"""The Nix flake's workflow (.github/workflows/nix.yml) only builds: it reads the repository and
nothing more, uses no secrets, publishes, tags or caches nothing, and runs only pinned actions.
Needs PyYAML.
"""
import re
import unittest
from pathlib import Path

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process

try:
    import yaml
except ImportError:
    yaml = None

ROOT = Path(__file__).resolve().parents[2]  # the repository
WORKFLOW = ROOT / '.github/workflows/nix.yml'


@unittest.skipIf(yaml is None, 'needs PyYAML')
class NixWorkflowTests(unittest.TestCase):
    def test_workflow_only_builds_and_pins_what_it_runs(self):
        workflow = yaml.safe_load(WORKFLOW.read_text())
        self.assertEqual(workflow['permissions'], {'contents': 'read'})
        text = WORKFLOW.read_text()
        self.assertNotRegex(text, r'\$\{\{\s*secrets\.')
        steps = [step for job in workflow['jobs'].values() for step in job['steps']]
        self.assertEqual({step['uses'].split('@')[0] for step in steps if 'uses' in step},
                         {'actions/checkout', 'cachix/install-nix-action'})  # nothing that uploads or caches
        scripts = '\n'.join(step.get('run', '') for step in steps)
        for word in (r'\bgh\b', r'\bgit\b', r'\bcachix\b', r'\bcurl\b', r'\bpush\b'):
            self.assertNotRegex(scripts, word)
        for job in workflow['jobs'].values():
            self.assertNotIn('permissions', job)
            self.assertEqual(set(job['strategy']['matrix']['runner']), {'ubuntu-24.04', 'ubuntu-24.04-arm'})
            for step in job['steps']:
                if 'uses' in step:  # a full commit, with its version beside it
                    self.assertRegex(step['uses'], r'^[\w-]+/[\w-]+@[0-9a-f]{40}$')
                    self.assertRegex(text, re.escape(step['uses']) + r'  # v\d+(\.\d+)*\n')
                if step.get('uses', '').startswith('actions/checkout'):
                    self.assertIs(step['with']['persist-credentials'], False)
                self.assertNotIn('${{', step.get('run', ''))


if __name__ == '__main__':
    unittest.main(verbosity=2)
