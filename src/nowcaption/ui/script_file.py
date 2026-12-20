"""A script for the teleprompter from a text file: .txt in the encodings people have, and Markdown
without the marks that nobody reads aloud. No widgets."""
from __future__ import annotations

import re

from gi.repository import Gio, GLib

LARGEST = 2_000_000  # bytes of a text file: far more than anyone reads aloud
MARKDOWN = ('.md', '.markdown', '.mdown', '.mkd')
# What Markdown adds to a text, in this order, and what is left of it. Nothing here looks further than
# the {…} in it, so no file, however odd, takes long.
MARKS = tuple((re.compile(pattern, re.M), left) for pattern, left in (
    (r'\A---\n[\s\S]{0,5000}?\n---\n', ''),                       # the header some editors put on top
    (r'<!--[\s\S]{0,2000}?-->', ''),
    (r'^[ \t]{0,20}(```|~~~)[^\n]*\n', ''),                         # the fences of a block of code
    (r'^ {0,3}\[[^\]\n]{1,500}\]:[ \t]*\S[^\n]*\n?', ''),          # the address of a link, given apart
    (r'!\[([^\[\]\n]{0,500})\](\([^()\n]{0,2000}\)|\[[^\[\]\n]{0,500}\])', r'\1'),  # a picture: what it shows
    (r'\[([^\[\]\n]{1,500})\](\([^()\n]{0,2000}\)|\[[^\[\]\n]{0,500}\])', r'\1'),   # a link: its text
    (r'<((?:https?://|mailto:)[^<>\s]{1,2000})>', r'\1'),
    (r'</?[a-zA-Z][^<>\n]{0,500}>', ''),
    (r'^(=+|-+)[ \t]*$\n?', ''),                                    # under a heading
    (r'^ {0,3}([-*_])([ \t]{0,5}\1){2,}[ \t]*$', ''),                # a line across
    (r'^ {0,3}#{1,6}[ \t]+', ''),                                   # a heading
    (r'[ \t]{1,20}#{1,20}[ \t]{0,20}$', ''),                        # and what may close it
    (r'^[ \t]{0,20}(>[ \t]?)+', ''),
    (r'^[ \t]{0,20}[-*+][ \t]{1,20}(\[[ xX]\][ \t]{1,20})?', ''),   # a bullet, or a box to tick
    *[(r'(?<![\\*])(\*{1,3})(?=[^\s*])([^*\n]{1,500})(?<=[^\s\\])\1(?!\*)', r'\2')] * 3,  # inner ones first
    *[(r'(?<![\w\\])(_{1,3})(?=[^\s_])([^_\n]{1,500})(?<=[^\s\\])\1(?!\w)', r'\2')] * 3,
    (r'~~(?=\S)([^~\n]{1,500})(?<=\S)~~', r'\1'),
    (r'(?<!`)(`{1,3})([^`\n]{1,500})\1(?!`)', r'\2'),
    (r'\\([\\`*_{}\[\]()#+\-.!>~|])', r'\1'),
    (r'\n{3,}', '\n\n'),
))


class NoScript(Exception):
    """A file that cannot be a script; its text says why, for the user."""


def without_marks(markdown: str) -> str:
    """Markdown as it is read aloud: the words, the lines and the numbers of a list."""
    for pattern, left in MARKS:
        markdown = pattern.sub(left, markdown)
    return markdown.strip('\n')


def is_text(f: Gio.File) -> bool:
    """Whether this is a text file, and so a script, not a video or sound file. It looks into the file:
    .ts, for one, is a kind of video and a kind of text."""
    name = (f.get_basename() or '').lower()
    if name.endswith(('.txt', *MARKDOWN)):
        return True
    try:
        kind = f.query_info('standard::content-type', Gio.FileQueryInfoFlags.NONE, None).get_content_type()
    except GLib.Error:
        return False  # not there, or not readable: Subtitles from a file says so
    return bool(kind) and Gio.content_type_is_a(kind, 'text/plain')


def read_script(f: Gio.File) -> str:
    """The file's text. Raises NoScript if it is not text, GLib.Error if it cannot be read."""
    size = f.query_info('standard::size', Gio.FileQueryInfoFlags.NONE, None).get_size()
    if size > LARGEST:
        raise NoScript('That file is too large to be a script')
    data = f.load_contents(None)[1]
    for encoding in ('utf-8-sig', 'utf-16' if data[:2] in (b'\xff\xfe', b'\xfe\xff') else 'cp1252'):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if '\0' not in text:
            text = text.replace('\r\n', '\n')
            return without_marks(text) if (f.get_basename() or '').lower().endswith(MARKDOWN) else text
    raise NoScript('That is not a text file. Copy the text and paste it here instead')
