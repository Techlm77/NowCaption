"""Every GTK widget and window: the caption box, More options, the transcript, Subtitles from a file
and About.
Uses engine, desktop, settings, style and words only, never control or app (CONTRIBUTING.md)."""
from .about import about_window
from .caption_window import CaptionWindow
from .file_window import FileWindow
from .options import OptionsWindow
from .transcript_window import TranscriptWindow

__all__ = ['CaptionWindow', 'FileWindow', 'OptionsWindow', 'TranscriptWindow', 'about_window']
