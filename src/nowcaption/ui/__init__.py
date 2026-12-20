"""Every GTK widget and window: the caption box, More options, the transcript, Subtitles from a file,
the teleprompter and About.
Uses engine, desktop, settings, style and words only, never control or app (CONTRIBUTING.md)."""
from .about import about_window
from .caption_window import CaptionWindow
from .file_window import FileWindow
from .options import OptionsWindow
from .prompter_window import PrompterWindow
from .script_file import is_text
from .transcript_window import TranscriptWindow

__all__ = ['CaptionWindow', 'FileWindow', 'OptionsWindow', 'PrompterWindow', 'TranscriptWindow',
           'about_window', 'is_text']
