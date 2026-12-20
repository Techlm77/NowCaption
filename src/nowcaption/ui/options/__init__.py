"""More options: the window (window.py) and its pages, one module each, in the sidebar's order:
captions.py, languages.py, look.py, word_fixes.py, transcripts.py, tools.py and start.py. What every
page has in common is in page.py, and the rows they share in rows.py."""
from .window import OptionsWindow

__all__ = ['OptionsWindow']
