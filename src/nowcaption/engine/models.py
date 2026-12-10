"""Finding and loading the speech models: English's streaming transducer and its punctuation model,
or a language pack's transducer (packs.py finds those).

sherpa-onnx is imported only when a model loads, so tests and tools can import the engine
without it. Depends on tokens.py only (a pack is only named in annotations).
"""
from __future__ import annotations

import logging
import os
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from .tokens import join_tokens

if TYPE_CHECKING:  # for annotations only
    from .packs import Pack

LOG = logging.getLogger(__name__)

ASR_DIR = 'nowcaption-fastconformer-en-80ms-cc-by-v4'
ASR_FILES = ('tokens.txt', 'encoder.int8.onnx', 'decoder.int8.onnx', 'joiner.int8.onnx')
PUNCT_DIR = 'sherpa-onnx-online-punct-en-2024-08-06'
PUNCT_FILES = ('model.int8.onnx', 'bpe.vocab')
# Languages whose model decodes with beam search, and how many guesses (paths) it keeps; the others
# decode greedily. Chinese's model writes a sound-alike character for the right one more often than
# any other mistake, and keeping 2 guesses until the next characters are heard puts some of those
# right: on its test clips (YouTube half b, FLEURS, Common Voice, as one stream) 18.57% -> 17.61%
# characters wrong, for about 8% more CPU on one thread. A pack that lists the common words of its
# training transcripts (hotwords.txt, from zh2) takes it further: zh1 with such a list, 17.34%.
# English gained nothing. Beam search can change words already shown; the Captioner holds them
# steady (steady.py).
BEAM_PATHS = {'zh': 2}
BEAM_ENV = 'NOWCAPTION_BEAM_PATHS'  # "4" for every language, or "zh=2,en=4"; 1 is greedy search
HOTWORD_LANGUAGES = {'zh'}  # one token per character: sherpa-onnx's cjkchar hotwords
HOTWORDS_SCORE = 0.5  # boost per character, chosen for 2 paths on dev clips, unless the pack gives its own
HOTWORDS_ENV = 'NOWCAPTION_HOTWORDS'  # for trying out: "FILE", "FILE:SCORE", or "off"


def complete(folder: Path, names: Iterable[str]) -> bool:
    """All named files exist in folder and are not empty (a cut-off download leaves empty or missing files)."""
    return all((folder / n).is_file() and (folder / n).stat().st_size > 0 for n in names)


def built_in_dirs() -> tuple[Path, ...]:
    """Where the models that come with NowCaption are: ./models in a checkout, then the Flatpak's
    and the system's installs."""
    return (Path(__file__).resolve().parents[3] / 'models', Path('/app/share/nowcaption/models'),
            Path('/usr/local/share/nowcaption/models'), Path('/usr/share/nowcaption/models'))


def models_dir() -> Path:
    """$NOWCAPTION_MODELS, the Flatpak/system install, or ./models in a checkout."""
    explicit = os.environ.get('NOWCAPTION_MODELS')
    if explicit:
        if not complete(Path(explicit) / ASR_DIR, ASR_FILES):
            raise FileNotFoundError(f'NOWCAPTION_MODELS={explicit} does not contain a complete {ASR_DIR}')
        return Path(explicit)
    for c in built_in_dirs():
        if complete(c / ASR_DIR, ASR_FILES):
            return c
    raise FileNotFoundError('Speech model not found or incomplete. Run tools/fetch-models.sh '
                            'or set NOWCAPTION_MODELS.')


def beam_paths(language: str) -> int:
    """How many paths the beam search keeps for a language's model (1: greedy search): as
    $NOWCAPTION_BEAM_PATHS says ("4" for every language, or "zh=2,en=4", for trying it out), or
    else BEAM_PATHS. A value that cannot be read is ignored."""
    paths = BEAM_PATHS.get(language, 1)
    for part in os.environ.get(BEAM_ENV, '').split(','):
        key, _, value = part.strip().rpartition('=')
        if key in ('', language) and value.strip().isdigit():
            paths = int(value)
    return max(1, min(paths, 16))


def hotwords_for(pack: Pack | None) -> tuple[Path | None, float]:
    """The words a pack's beam search favours, and the boost per character: the pack's own list
    (its manifest's "decoding" entry) and score, else HOTWORDS_SCORE; $NOWCAPTION_HOTWORDS
    ("FILE", "FILE:SCORE" or "off") overrides them for trying out. Chinese only (HOTWORD_LANGUAGES)."""
    if pack is None or pack.language not in HOTWORD_LANGUAGES:
        return None, HOTWORDS_SCORE
    value = os.environ.get(HOTWORDS_ENV, '').strip()
    if value.lower() == 'off':
        return None, HOTWORDS_SCORE
    if value:
        path, _, score = value.rpartition(':')
        if not score.replace('.', '', 1).isdigit():  # no score given
            return Path(value), pack.hotwords_score or HOTWORDS_SCORE
        return Path(path), float(score)
    if not pack.hotwords:
        return None, HOTWORDS_SCORE
    return pack.folder / pack.hotwords, pack.hotwords_score or HOTWORDS_SCORE


def load_recognizer(threads: int = 1, folder: Path | None = None, paths: int = 1,
                    hotwords: Path | None = None, hotwords_score: float = 0.0):
    """NowCaption's streaming transducer as a sherpa-onnx OnlineRecognizer on this many threads:
    English's, or the one in folder (a language pack's). It decodes greedily, or with beam search
    keeping this many paths if paths > 1; then its rewrites attribute is true, since beam search
    can change words it has already given (the Captioner holds them steady). A beam search can
    favour the words in hotwords (one per line, Chinese characters only: each character of a word
    it spells adds hotwords_score to that path). Raises FileNotFoundError if the model is missing
    (see models_dir)."""
    p = Path(folder) if folder else models_dir() / ASR_DIR
    if not complete(p, ASR_FILES):
        raise FileNotFoundError(f'the speech model in {p.name} is missing or incomplete')
    import sherpa_onnx as so  # imported here so that tests and tools can import this module without it

    class Recognizer(so.OnlineRecognizer):
        rewrites = paths > 1

        def create_stream(self, *args):
            s = super().create_stream(*args)
            # sherpa-onnx 2.0.2 and later drop a mark a result starts with ("." or "，"), from its
            # tokens too, unless the stream keeps it (this option, 2.0.4; 2.0.1 drops it from
            # result.text only, which is never read here, and ignores the option). A pack's model
            # often writes the full stop of a sentence only once the next one begins, and the
            # Captioner moves it back to the line it ends (see LATE_MARKS), also when the stream
            # has just been reset; 1.13.8 kept it.
            s.set_option('keep_leading_punct', '1')
            return s

        def get_result(self, s):
            # sherpa-onnx's result.text leaks a copy of the whole text on every read (1.13.8 to
            # 2.0.4: py::str(PyUnicode_DecodeUTF8(...)) keeps an extra reference): about 800 MB
            # per hour of speech at 25 reads a second. Its C++ result text is the tokens joined,
            # and the tokens and their times convert without leaking (100,000 reads of the
            # times: no growth). join_tokens also drops the copies of a word the model repeats
            # on one frame.
            result = self.recognizer.get_result(s)
            return join_tokens(result.tokens, result.timestamps)

    search = (dict(decoding_method='modified_beam_search', max_active_paths=paths) if paths > 1
              else dict(decoding_method='greedy_search'))
    if paths > 1 and hotwords is not None:
        search.update(hotwords_file=str(hotwords), hotwords_score=hotwords_score, modeling_unit='cjkchar')
    return Recognizer.from_transducer(
        tokens=str(p / 'tokens.txt'), encoder=str(p / 'encoder.int8.onnx'),
        decoder=str(p / 'decoder.int8.onnx'), joiner=str(p / 'joiner.int8.onnx'),
        num_threads=threads, **search)


def load_punctuation():
    """Small CNN-BiLSTM that restores punctuation and casing (about 4 ms per line)."""
    import sherpa_onnx as so
    p = models_dir() / PUNCT_DIR
    if not complete(p, PUNCT_FILES):
        raise FileNotFoundError(f'{PUNCT_DIR} is missing or incomplete')
    return so.OnlinePunctuation(so.OnlinePunctuationConfig(model_config=so.OnlinePunctuationModelConfig(
        cnn_bilstm=str(p / 'model.int8.onnx'), bpe_vocab=str(p / 'bpe.vocab'), num_threads=1)))


def load_models(on_warning: Callable[[str], None] | None = None, pack: Pack | None = None):
    """The recognizer (required) and the punctuation model (optional: without it, captions are
    sentence-cased but not punctuated, and on_warning says why). With a language pack, its
    recognizer and no punctuation model: the punctuation model is English's, and a pack's model
    writes its own capitals and punctuation. Each language decodes as beam_paths says."""
    if pack is not None:
        hotwords, score = hotwords_for(pack)
        return load_recognizer(folder=pack.folder, paths=beam_paths(pack.language), **(
            dict(hotwords=hotwords, hotwords_score=score) if hotwords else {})), None
    rec = load_recognizer(paths=beam_paths('en'))
    try:
        punct = load_punctuation()
    except Exception as e:
        LOG.exception('Punctuation model unavailable')
        punct = None
        if on_warning:
            on_warning(f'Punctuation is off: {e}')
    return rec, punct
