"""The speech pipeline and transcript storage: audio capture (the desktop's sound, the microphone
or one app's sound), speech recognition (a sherpa-onnx streaming transducer plus a punctuation
model, or a language pack's transducer), sound labels (a small sound model beside it), caption text
with its profanity filter and Chinese in Traditional characters, the history files and the
transcript as subtitles; and the language packs: finding them, the list of those that can be
downloaded, and installing them (installer.py, the only module that goes online).

Uses words only, and no gi but capture.py's GStreamer, imported when a Capture is made, so the
engine imports with NumPy alone (CONTRIBUTING.md). libpulse (pulse.py, for one app's sound) loads
only when the apps are listed or one is captioned.
"""
from .app_audio import App, app_title, playing_apps
from .captioner import MAX_LINE, PAUSE_S, RATE, WARMUP_S, Captioner
from .capture import APP, DESKTOP, MICROPHONE, Capture, app_device
from .catalogue import Catalogue, CatalogueError, Offer
from .catalogue import current as current_catalogue
from .chinese_script import SCRIPTS as CHINESE_SCRIPTS
from .chinese_script import script_converter
from .file_transcriber import FileTranscriber, file_subtitles, turbo_pieces
from .history import (
    HISTORY_CHOICES,
    HISTORY_DAYS,
    history_cutoff,
    history_dir,
    history_file,
    history_files,
    history_span,
    history_title,
    prune_history,
    session_heading,
)
from .installer import Cancelled, InstallError, fetch_catalogue, megabytes
from .installer import install as install_pack
from .installer import remove as remove_pack
from .lanes import lane_names
from .memory import release_free_memory
from .models import (
    ASR_DIR,
    ASR_FILES,
    PUNCT_DIR,
    PUNCT_FILES,
    built_in_dirs,
    complete,
    load_models,
    load_punctuation,
    load_recognizer,
    models_dir,
)
from .packs import ENGLISH, Pack, all_packs, find_pack, installed_packs, user_models_dir
from .packs import credit as pack_credit
from .profanity import MODES as PROFANITY_MODES
from .profanity import ProfanityFilter, has_profanity_list, profanity_filter
from .pulse import PulseError
from .script_follower import ScriptFollower
from .sounds import SOUND_DIR, SOUND_FILES, SoundLabels, SoundModel, SoundTagger, sound_model_dir
from .sounds import label as sound_label
from .steady_pace import SteadyPace
from .subtitles import kept_lines, subtitle_file, times_note
from .tokens import join_tokens
from .transcript import TranscriptStore, cache_dir, stamp
from .worker import RecognitionWorker, language_name

__all__ = [
    'MAX_LINE', 'PAUSE_S', 'RATE', 'WARMUP_S', 'Captioner',
    'App', 'app_title', 'playing_apps', 'PulseError',
    'APP', 'DESKTOP', 'MICROPHONE', 'Capture', 'app_device',
    'Catalogue', 'CatalogueError', 'Offer', 'current_catalogue',
    'CHINESE_SCRIPTS', 'script_converter',
    'FileTranscriber', 'file_subtitles', 'turbo_pieces',
    'HISTORY_CHOICES', 'HISTORY_DAYS', 'history_cutoff', 'history_dir', 'history_file',
    'history_files', 'history_span', 'history_title', 'prune_history', 'session_heading',
    'Cancelled', 'InstallError', 'fetch_catalogue', 'install_pack', 'megabytes', 'remove_pack',
    'lane_names', 'release_free_memory',
    'ASR_DIR', 'ASR_FILES', 'PUNCT_DIR', 'PUNCT_FILES', 'built_in_dirs', 'complete', 'load_models',
    'load_punctuation', 'load_recognizer', 'models_dir',
    'ENGLISH', 'Pack', 'all_packs', 'find_pack', 'installed_packs', 'user_models_dir', 'pack_credit',
    'PROFANITY_MODES', 'ProfanityFilter', 'has_profanity_list', 'profanity_filter',
    'ScriptFollower', 'SteadyPace',
    'SOUND_DIR', 'SOUND_FILES', 'SoundLabels', 'SoundModel', 'SoundTagger', 'sound_label', 'sound_model_dir',
    'kept_lines', 'subtitle_file', 'times_note',
    'join_tokens',
    'TranscriptStore', 'cache_dir', 'stamp',
    'RecognitionWorker', 'language_name',
]
