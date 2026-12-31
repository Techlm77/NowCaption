#!/usr/bin/env python3
"""GitHub's issue forms (.github/ISSUE_TEMPLATE): GitHub leaves out a form it cannot read without saying so,
and nowcaption.co.uk counts language requests by the language form's label, title and Language heading.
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

FORMS = Path(__file__).resolve().parents[2] / '.github/ISSUE_TEMPLATE'
# As the website reads a request (requestedLanguage in its scripts/fetch-data.mjs)
TITLE = re.compile(r'^\s*language request:\s*(.+?)\s*$', re.I)
HEADING = re.compile(r'^###[ \t]*language[ \t]*\r?\n(?:[ \t]*\r?\n)*[ \t]*(\S[^\r\n]*?)[ \t]*$', re.I | re.M)


@unittest.skipIf(yaml is None, 'needs PyYAML')
class IssueFormTests(unittest.TestCase):
    """The issue forms, as GitHub and the website read them."""

    def form(self, name):
        return yaml.safe_load((FORMS / name).read_text(encoding='utf-8'))

    def fields(self, form):
        return [part for part in form['body'] if part['type'] != 'markdown']

    def test_every_form_has_what_github_needs(self):
        forms = [path.name for path in sorted(FORMS.glob('*.yml')) if path.name != 'config.yml']
        self.assertIn('language-request.yml', forms)
        for name in forms:
            with self.subTest(form=name):
                form = self.form(name)
                self.assertTrue(form['name'] and form['description'])
                fields = self.fields(form)
                for key in ([f['id'] for f in fields], [f['attributes']['label'] for f in fields]):
                    self.assertEqual(len(key), len(set(key)), 'ids and labels must differ')
                for field in fields:
                    self.assertIn(field['type'], ('input', 'textarea', 'dropdown', 'checkboxes'))
                    if field['type'] == 'dropdown':  # an unquoted Yes or No is a boolean, which GitHub refuses
                        self.assertTrue(all(isinstance(o, str) for o in field['attributes']['options']))

    def test_the_website_can_count_a_language_request(self):
        form = self.form('language-request.yml')
        self.assertEqual(form['labels'], ['language request'])
        self.assertEqual(TITLE.match(form['title'] + 'Catalan').group(1), 'Catalan')
        # The issue GitHub writes from the form: each label as a heading, then its answer
        answers = {'language': 'Catalan'}
        body = '\n\n'.join(f"### {f['attributes']['label']}\n\n{answers.get(f['id'], '_No response_')}"
                           for f in self.fields(form))
        self.assertEqual(HEADING.findall(body), ['Catalan'])


if __name__ == '__main__':
    unittest.main()
