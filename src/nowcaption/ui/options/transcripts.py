"""More options' Transcripts page: how long finished sessions are kept, a choice that waits for
Apply, since a shorter time deletes older sessions."""
from __future__ import annotations

import gi

gi.require_version('Adw', '1')
from gi.repository import Adw

from ... import engine
from .page import OptionsPage
from .rows import ChoiceRow

EXPLANATION = ('Finished sessions stay in the transcript this long. A shorter time deletes the older ones '
               'when you press Apply.')


class TranscriptsPage(OptionsPage):
    """Transcripts: Keep transcripts for 1, 7, 30 or 90 days, or until you delete them."""

    NAME, TITLE = 'transcripts', 'Transcripts'
    SETTINGS = {'history-days': 'history_days'}

    def __init__(self, app, chosen, on_change) -> None:
        """See OptionsPage."""
        super().__init__(app, chosen, on_change)
        group = Adw.PreferencesGroup()
        self.keep = ChoiceRow('Keep transcripts for', chosen.lookup_action('history-days'),
                              ((str(days), engine.history_span(days) or 'Until you delete them', None)
                               for days in engine.HISTORY_CHOICES))
        group.add(self.keep)
        self.add(group)
        self.add(Adw.PreferencesGroup(description=EXPLANATION))
