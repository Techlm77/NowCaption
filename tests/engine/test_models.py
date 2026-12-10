#!/usr/bin/env python3
"""Finding the speech models: incomplete model folders are never used, and a missing punctuation
model only turns punctuation off (the reliability review, finding 8). BeamSearchOptionTests: which
languages decode with beam search, and how (the beam-search prototype, 2026-12-10).
"""
import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import support.sandbox  # noqa: F401 - private XDG folders and a quiet log for this process
from nowcaption import engine
from support.fakes import FakeRecognizer


class ModelFileTests(unittest.TestCase):
    """Finding 8: incomplete model folders are never used."""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.old = os.environ.get('NOWCAPTION_MODELS')

    def tearDown(self):
        if self.old is None:
            os.environ.pop('NOWCAPTION_MODELS', None)
        else:
            os.environ['NOWCAPTION_MODELS'] = self.old
        self.tmp.cleanup()

    def make(self, sizes):
        d = self.root / engine.ASR_DIR
        d.mkdir(parents=True, exist_ok=True)
        for name, size in zip(engine.ASR_FILES, sizes, strict=True):
            (d / name).write_bytes(b'x' * size)

    def test_incomplete_explicit_model_folder_is_rejected(self):
        self.make([10, 10, 0, 10])  # a cut-off download
        os.environ['NOWCAPTION_MODELS'] = str(self.root)
        with self.assertRaises(FileNotFoundError):
            engine.models_dir()

    def test_complete_explicit_model_folder_is_used(self):
        self.make([10, 10, 10, 10])
        os.environ['NOWCAPTION_MODELS'] = str(self.root)
        self.assertEqual(engine.models_dir(), self.root)

    def test_missing_punctuation_model_still_loads_with_a_warning(self):
        warnings = []
        real = (engine.models.load_recognizer, engine.models.load_punctuation)
        def no_punct():
            raise FileNotFoundError('punctuation model is missing')
        try:
            engine.models.load_recognizer, engine.models.load_punctuation = (lambda **kw: FakeRecognizer()), no_punct
            rec, punct = engine.load_models(warnings.append)
        finally:
            engine.models.load_recognizer, engine.models.load_punctuation = real
        self.assertIsInstance(rec, FakeRecognizer)
        self.assertIsNone(punct)
        self.assertIn('Punctuation is off', warnings[0])

    def test_a_language_pack_loads_its_own_model_and_no_punctuation_model(self):
        folder = self.root / 'nowcaption-fr-v4'
        pack = engine.Pack('nowcaption-fr-v4', 'fr', 'French', 4, folder, ())
        with patch.object(engine.models, 'load_recognizer', return_value=FakeRecognizer()) as rec, \
                patch.object(engine.models, 'load_punctuation') as punct:
            self.assertEqual(engine.load_models(pack=pack), (rec.return_value, None))
        rec.assert_called_once_with(folder=folder, paths=1)
        punct.assert_not_called()

    def test_a_pack_folder_missing_a_model_file_is_not_loaded(self):
        folder = self.root / 'nowcaption-fr-v4'
        folder.mkdir()
        (folder / 'tokens.txt').write_text('x')
        with self.assertRaisesRegex(FileNotFoundError, 'the speech model in nowcaption-fr-v4 is missing'):
            engine.models.load_recognizer(folder=folder)



class BeamSearchOptionTests(unittest.TestCase):
    """Chinese decodes with beam search, 2 paths (its sound-alike characters: 18.57% -> 17.61%
    characters wrong on its test clips), favouring the words its pack lists if it lists any (zh2 on);
    every other language greedily, as before. $NOWCAPTION_BEAM_PATHS and $NOWCAPTION_HOTWORDS
    override that for trying out. sherpa-onnx is faked."""

    def setUp(self):
        self.env = patch.dict(os.environ)
        self.env.start()
        self.addCleanup(self.env.stop)
        os.environ.pop(engine.models.BEAM_ENV, None)
        os.environ.pop(engine.models.HOTWORDS_ENV, None)

    def test_chinese_keeps_two_paths_and_the_others_decode_greedily(self):
        self.assertEqual([engine.models.beam_paths(x) for x in ('zh', 'en', 'fr')], [2, 1, 1])

    def test_the_environment_can_set_every_language_or_some(self):
        os.environ[engine.models.BEAM_ENV] = '2'
        self.assertEqual([engine.models.beam_paths(x) for x in ('zh', 'en')], [2, 2])
        os.environ[engine.models.BEAM_ENV] = 'zh=1, en=4'
        self.assertEqual([engine.models.beam_paths(x) for x in ('zh', 'en', 'de')], [1, 4, 1])
        os.environ[engine.models.BEAM_ENV] = 'zh=many,en=99,de=0'
        self.assertEqual([engine.models.beam_paths(x) for x in ('zh', 'en', 'de')], [2, 16, 1])

    def test_a_chinese_pack_loads_with_beam_search(self):
        folder = Path('/nowhere/nowcaption-zh-v1')
        pack = engine.Pack('nowcaption-zh-v1', 'zh', 'Chinese', 1, folder, ())
        with patch.object(engine.models, 'load_recognizer', return_value=FakeRecognizer()) as rec:
            engine.load_models(pack=pack)
        rec.assert_called_once_with(folder=folder, paths=2)  # zh-v1 has no word list
        with patch.object(engine.models, 'load_recognizer', return_value=FakeRecognizer()) as rec, \
                patch.object(engine.models, 'load_punctuation'):
            engine.load_models()
        rec.assert_called_once_with(paths=1)

    def test_the_recognizer_is_built_for_the_search_asked_for(self):
        class OnlineRecognizer:  # the part of sherpa_onnx.OnlineRecognizer used here
            @classmethod
            def from_transducer(cls, **config):
                self = cls.__new__(cls)
                self.config = config
                return self

        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for name in engine.ASR_FILES:
                (Path(d) / name).write_text('x')
            with patch.dict(sys.modules, sherpa_onnx=types.SimpleNamespace(OnlineRecognizer=OnlineRecognizer)):
                greedy = engine.load_recognizer(folder=Path(d))
                beam = engine.load_recognizer(folder=Path(d), paths=4)
        self.assertEqual(greedy.config['decoding_method'], 'greedy_search')
        self.assertNotIn('max_active_paths', greedy.config)
        self.assertFalse(greedy.rewrites)
        self.assertEqual((beam.config['decoding_method'], beam.config['max_active_paths']), ('modified_beam_search', 4))
        self.assertTrue(beam.rewrites)  # so the Captioner holds its words steady

    def test_hotwords_go_to_a_beam_search_only_and_only_when_asked_for(self):
        class OnlineRecognizer:
            @classmethod
            def from_transducer(cls, **config):
                self = cls.__new__(cls)
                self.config = config
                return self

        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for name in engine.ASR_FILES:
                (Path(d) / name).write_text('x')
            words = Path(d) / 'hotwords.txt'
            with patch.dict(sys.modules, sherpa_onnx=types.SimpleNamespace(OnlineRecognizer=OnlineRecognizer)):
                beam = engine.load_recognizer(folder=Path(d), paths=4, hotwords=words, hotwords_score=0.75)
                greedy = engine.load_recognizer(folder=Path(d), hotwords=words, hotwords_score=0.75)
                plain = engine.load_recognizer(folder=Path(d), paths=4)
        self.assertEqual((beam.config['hotwords_file'], beam.config['hotwords_score'], beam.config['modeling_unit']),
                         (str(words), 0.75, 'cjkchar'))  # Chinese words, one token per character
        self.assertNotIn('hotwords_file', greedy.config)
        self.assertNotIn('hotwords_file', plain.config)

    def test_a_chinese_pack_brings_its_word_list_and_score(self):
        folder = Path('/nowhere/nowcaption-zh-v2')
        pack = engine.Pack('nowcaption-zh-v2', 'zh', 'Chinese', 2, folder, (), hotwords='hotwords.txt',
                           hotwords_score=0.4)
        self.assertEqual(engine.models.hotwords_for(pack), (folder / 'hotwords.txt', 0.4))
        no_score = engine.Pack('nowcaption-zh-v2', 'zh', 'Chinese', 2, folder, (), hotwords='hotwords.txt')
        self.assertEqual(engine.models.hotwords_for(no_score), (folder / 'hotwords.txt', engine.models.HOTWORDS_SCORE))
        with patch.object(engine.models, 'load_recognizer', return_value=FakeRecognizer()) as rec:
            engine.load_models(pack=pack)
        rec.assert_called_once_with(folder=folder, paths=2, hotwords=folder / 'hotwords.txt', hotwords_score=0.4)

    def test_only_chinese_uses_a_word_list(self):
        # sherpa-onnx is given one token per character (cjkchar), which only fits Chinese
        fr = engine.Pack('nowcaption-fr-v5', 'fr', 'French', 5, Path('/nowhere/fr'), (), hotwords='hotwords.txt')
        self.assertEqual(engine.models.hotwords_for(fr)[0], None)
        self.assertEqual(engine.models.hotwords_for(None)[0], None)  # English

    def test_the_environment_overrides_the_word_list_for_trying_out(self):
        folder = Path('/nowhere/nowcaption-zh-v2')
        pack = engine.Pack('nowcaption-zh-v2', 'zh', 'Chinese', 2, folder, (), hotwords='hotwords.txt',
                           hotwords_score=0.4)
        os.environ[engine.models.HOTWORDS_ENV] = '/x/words.txt:0.75'
        self.assertEqual(engine.models.hotwords_for(pack), (Path('/x/words.txt'), 0.75))
        os.environ[engine.models.HOTWORDS_ENV] = '/x/words.txt'
        self.assertEqual(engine.models.hotwords_for(pack), (Path('/x/words.txt'), 0.4))
        os.environ[engine.models.HOTWORDS_ENV] = 'off'
        self.assertEqual(engine.models.hotwords_for(pack)[0], None)
        with patch.object(engine.models, 'load_recognizer', return_value=FakeRecognizer()) as rec:
            engine.load_models(pack=pack)
        rec.assert_called_once_with(folder=folder, paths=2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
