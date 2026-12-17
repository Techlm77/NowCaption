#!/usr/bin/env python3
"""The README's language history chart (data/language-history): its SVG files are what
tools/make-language-chart.py draws from the list, and the list has every language the app offers,
each finished training no later than it was released.
"""
import datetime as dt
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # the repository
HISTORY = ROOT / 'data' / 'language-history'


class LanguageChartTests(unittest.TestCase):
    def setUp(self):
        self.languages = json.loads((HISTORY / 'language-history.json').read_text())['languages']

    def test_the_svg_files_are_up_to_date(self):
        run = subprocess.run([sys.executable, str(ROOT / 'tools' / 'make-language-chart.py'), '--check'],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_every_language_the_app_offers_is_on_the_chart(self):
        catalogue = json.loads((ROOT / 'src' / 'nowcaption' / 'engine' / 'languages.json').read_text())
        offered = {p['language'] for p in catalogue['packs']} | {'en'}
        self.assertEqual({lang['code'] for lang in self.languages}, offered)

    def test_each_language_finished_training_before_it_was_released(self):
        # English shipped first with NVIDIA's model (its v1): its own training came after, and is shown
        for lang in self.languages:
            trained = dt.date.fromisoformat(lang['trained'])
            if 'own_training_started' in lang:
                self.assertLessEqual(dt.date.fromisoformat(lang['own_training_started']), trained, lang['code'])
                versions = [dt.date.fromisoformat(v['released']) for v in lang['versions']]
                self.assertEqual(min(versions), dt.date.fromisoformat(lang['released']), lang['code'])
                continue
            self.assertLessEqual(trained, dt.date.fromisoformat(lang['released']), lang['code'])

    def test_the_readme_shows_both_themes(self):
        readme = (ROOT / 'README.md').read_text()
        for theme in ('light', 'dark'):
            self.assertIn(f'data/language-history/{theme}.svg', readme)


if __name__ == '__main__':
    unittest.main(verbosity=2)
