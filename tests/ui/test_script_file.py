#!/usr/bin/env python3
"""Scripts from text files: which files are text, and Markdown as it is read aloud (issue #18)."""
import tempfile
import time
import unittest
from pathlib import Path

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from support.gtk import SKIP, nc

if nc:  # GTK is there
    from gi.repository import Gio

    from nowcaption.ui import script_file


@unittest.skipIf(nc is None, SKIP)
class ScriptFileTests(unittest.TestCase):
    def test_text_files_are_told_from_videos_and_sound(self):
        folder = tempfile.mkdtemp()

        def is_text(name, data=None):
            if data is not None:
                Path(folder, name).write_bytes(data)
            return script_file.is_text(Gio.File.new_for_path(f'{folder}/{name}'))
        for name in ('a.txt', 'A.TXT', 'talk.md', 'talk.markdown', 'متن.txt'):
            self.assertTrue(is_text(name), name)
        self.assertTrue(is_text('speech', b'Good evening, and welcome.\n'), 'no name ending')
        for name in ('a.mp4', 'a.flac', 'a.txt.mkv', 'nothing'):
            self.assertFalse(is_text(name), name)
        self.assertFalse(is_text('video.ts', (b'\x47\x1f\xff\x10' + b'\xff' * 184) * 20), 'a video, not Qt\'s .ts')

    def test_markdown_loses_its_marks_and_keeps_its_words(self):
        markdown = """---
title: hidden
---
# Good evening #

Welcome to the **museum**, and to _its_ [garden](https://example.org "x").
<!-- pause here -->
> Art is ***long***,
> life is `short`.

Agenda
------
- [x] Doors
* Paintings
1. First
2. Second

***
![A boat](boat.png) ~~Old~~ <b>New</b> \\*as written\\*

```
code stays
```
[1]: https://example.org
"""
        self.assertEqual(script_file.without_marks(markdown), """Good evening

Welcome to the museum, and to its garden.

Art is long,
life is short.

Agenda
Doors
Paintings
1. First
2. Second

A boat Old New *as written*

code stays""")

    def test_words_that_only_look_like_marks_stay(self):
        for text in ('snake_case_name and 2 * 3 * 4', 'a - b, 5 > 3 and #1', 'One.\nTwo - three.', 'It costs $5_000.',
                     'سلام، این یک *متن* است'.replace('*', '')):
            self.assertEqual(script_file.without_marks(text), text)

    def test_a_huge_file_of_marks_does_not_hang(self):
        """The first version did, for minutes."""
        for piece in ('*', '_a', '[', '[a', '![', '`', '<', '<a', '<!--', '**a ', '- ', ' ', '# ', '~~a', '> ', '(',
                      '\\'):
            started = time.monotonic()
            script_file.without_marks(piece * (200_000 // len(piece)))
            self.assertLess(time.monotonic() - started, 3, piece)


if __name__ == '__main__':
    unittest.main(verbosity=2)
