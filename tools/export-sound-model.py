#!/usr/bin/env python3
"""Make NowCaption's sound model (the sound labels in captions, engine/sounds.py): CED-Tiny, the
audio tagger by Heinrich Dinkel, Yongqing Wang, Zhiyong Yan, Junbo Zhang and Yujun Wang (Xiaomi),
from the authors' Apache-2.0 release on Hugging Face (mispeech/ced-tiny), exported to ONNX for
sherpa-onnx's AudioTagging (its CED model) and quantized to int8.

    python3 tools/export-sound-model.py [--src FOLDER] [--out dist]
    python3 tools/export-sound-model.py --from models/nowcaption-sound-ced-tiny-v1   # no torch: see --from

Needs torch, torchaudio, transformers (4.x), safetensors, onnx and onnxruntime, in a venv of its
own (not NowCaption's). Without --src it downloads the files of mispeech/ced-tiny at REVISION and
the Apache-2.0 text, each checked against its SHA-256 here. Writes dist/<NAME>.tar.bz2, holding
<NAME>/: model.int8.onnx, class_labels_indices.csv, LICENSE (Apache-2.0, the model's) and README.md.

class_labels_indices.csv (since v2): one placeholder name per class ("class 137"), written here, as
sherpa-onnx's AudioTagging wants a label file. NowCaption reads only the classes' numbers and shows
its own names (engine/sounds.json), so no AudioSet text (the ontology's names are CC BY-SA 4.0) is
shipped any more. v1 carried Google's list; the model file is the same in both.

--from FOLDER_OR_ARCHIVE makes <NAME> from an earlier version's files (model.int8.onnx and LICENSE,
unchanged), with the placeholder names and this README: no torch, nothing exported or trained again.

What sherpa-onnx gives the model: 64 log-mel bands of 16 kHz sound, as decibels (its own
kaldi-native-fbank front end for CED), shape (batch, 64, frames); what it reads back: the 527
AudioSet classes' probabilities ("prob"). The Hugging Face model takes the same bands
(its CedFeatureExtractor: torchaudio's MelSpectrogram and AmplitudeToDB) and gives the same
probabilities, so the export is the model as published, with an input named and shaped for
sherpa-onnx. Its own feature extractor is not exported: sherpa-onnx computes the bands.

The model's position embedding knows 63 time steps of 16 frames (10.1 s); input longer than
that is cut to its first 1012 frames here (NowCaption gives it 3 s at a time). The published
model splits longer input into 10 s pieces instead, which sherpa-onnx's single forward pass
cannot do.

--positions stretched writes the variant whose time positions are stretched (bilinear) to 187
steps, as the prebuilt sherpa-onnx CED models are: only to check this export against those
(tools/compare-sound-models.py). NowCaption ships the trained positions.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import tarfile
import tempfile
import urllib.request
from pathlib import Path

NAME = 'nowcaption-sound-ced-tiny-v2'
HF_REPO = 'mispeech/ced-tiny'
REVISION = 'ace276d29dd0bb3f3517b0fa8cf300738c409019'  # the repository's commit on Hugging Face
HF_FILES = {  # file: SHA-256 at REVISION
    'config.json': '3a060c57c28b8138cf66bbab2c0dcab79f07c871b600f52a06f2652bf3cad2bd',
    'configuration_ced.py': '147ac3602c1b35c3309d68575e3f19eb22cc2afe088897397991613e68a82a64',
    'feature_extraction_ced.py': 'd2eff0a8cbc563196f8ccef4180d9e9299d643bfee087a545e97e9c4a9e64cb4',
    'modeling_ced.py': 'c8a8e8b865e4e3dcebffefb40215d6778bfa380ecea388f11806e33521a29327',
    'model.safetensors': '0e086f0cd62814c6def89001f3f25193f75955696f6975ef6800af31d00d6dd7',
    'preprocessor_config.json': '668fbf4f00f9e3915de04fc07a621434ef1746b933662840623a9701291ca55a',
    'README.md': 'a9775d7177ed3c12a1b836aa8d544c485dd37c694f49f4fdb2f5c85255fef7f6',
}
CLASSES = 527  # the model's outputs: AudioSet's classes, by number
APACHE_URL = 'https://www.apache.org/licenses/LICENSE-2.0.txt'
APACHE_SHA = 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30'
MAX_FRAMES = 1012  # the model's config: target_length
OPSET = 17

README = f"""# NowCaption sound model: CED-Tiny, int8 ONNX for sherpa-onnx

NowCaption's sound labels ("[Laughter]", "[Applause]", "[Doorbell]"…) come from this model.

- Model: **CED-Tiny** (audio tagging, the 527 AudioSet classes) by Heinrich Dinkel, Yongqing Wang,
  Zhiyong Yan, Junbo Zhang and Yujun Wang (Xiaomi), from the paper "CED: Consistent Ensemble
  Distillation for Audio Tagging" (ICASSP 2024, https://arxiv.org/abs/2308.11957).
- Source: the authors' release on Hugging Face, https://huggingface.co/{HF_REPO}
  (commit {REVISION}), licensed under the **Apache License 2.0** (LICENSE, beside this file).
- Changes: converted to ONNX by NowCaption (tools/export-sound-model.py in NowCaption's source,
  MIT): the classifier as published, with its input named `feats` (batch, 64 mel bands, frames;
  the decibel bands sherpa-onnx computes for CED models) and cut to its first {MAX_FRAMES} frames,
  and its output named `prob`; then its weights quantized to 8 bits with ONNX Runtime's dynamic
  quantization. Nothing was trained again.
- Training data: AudioSet (Google), as described by the authors.
- class_labels_indices.csv: a placeholder name for each of the model's {CLASSES} outputs ("class 137"),
  written by NowCaption (MIT), because sherpa-onnx wants a label file. The classes are AudioSet's;
  NowCaption shows its own names for the sounds it labels.
"""


def labels_csv() -> str:
    """The placeholder label file sherpa-onnx's AudioTagging reads: index, mid, display_name."""
    return 'index,mid,display_name\n' + ''.join(f'{i},/nowcaption/{i},"class {i}"\n' for i in range(CLASSES))


def sha256(path: Path) -> str:
    """The file's SHA-256, in hex."""
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def fetch(url: str, sha: str, path: Path) -> Path:
    """Download url to path (unless it is there already), and check its SHA-256."""
    if not path.is_file() or sha256(path) != sha:
        path.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=60) as r, open(path, 'wb') as f:
            shutil.copyfileobj(r, f)
    if sha256(path) != sha:
        raise SystemExit(f'{path.name}: SHA-256 is not the expected {sha}')
    return path


def source(folder: Path | None, cache: Path) -> Path:
    """The Hugging Face files, checked: in folder, or downloaded into cache at REVISION."""
    if folder is None:
        folder = cache / f'ced-tiny-{REVISION[:12]}'
        for name, sha in HF_FILES.items():
            fetch(f'https://huggingface.co/{HF_REPO}/resolve/{REVISION}/{name}', sha, folder / name)
    for name, sha in HF_FILES.items():
        if sha256(folder / name) != sha:
            raise SystemExit(f'{folder / name}: not the file of {HF_REPO} at {REVISION}')
    return folder


def export(src: Path, out: Path, positions: str) -> None:
    """The model as fp32 ONNX: feats (batch, 64, frames) -> prob (batch, 527)."""
    import torch
    import torch.nn.functional as F
    from transformers import AutoModelForAudioClassification

    model = AutoModelForAudioClassification.from_pretrained(str(src), trust_remote_code=True).eval()
    if positions == 'stretched':  # see the module's docstring: only to compare
        encoder = model.encoder
        with torch.no_grad():
            stretched = F.interpolate(encoder.time_pos_embed, size=(1, 187), mode='bilinear', align_corners=False)
        encoder.time_pos_embed = torch.nn.Parameter(stretched)
        encoder.maximal_allowed_length = 187 * 16

    class Tagger(torch.nn.Module):
        def __init__(self, model, frames):
            super().__init__()
            self.model, self.frames = model, frames

        def forward(self, feats):
            return self.model(input_values=feats[:, :, :self.frames]).logits

    tagger = Tagger(model, model.encoder.maximal_allowed_length).eval()
    feats = torch.randn(1, 64, 301) * 10 - 40
    torch.onnx.export(tagger, (feats,), str(out), input_names=['feats'], output_names=['prob'],
                      dynamic_axes={'feats': {0: 'batch_size', 2: 'time_dim'}, 'prob': {0: 'batch_size'}},
                      opset_version=OPSET, dynamo=False)


def finish(fp32: Path, int8: Path) -> None:
    """Quantize the weights to 8 bits, and say in the file where the model is from."""
    import onnx
    from onnxruntime.quantization import QuantType, quantize_dynamic

    # Per channel: each output's weights get a scale of their own. On the 13 test clips the
    # probabilities then stay within 0.04 of the fp32 model's (one scale per tensor: 0.11).
    quantize_dynamic(str(fp32), str(int8), weight_type=QuantType.QUInt8, per_channel=True)
    model = onnx.load(str(int8))
    meta = {'model_type': 'CED', 'model_name': 'CED-Tiny', 'source': f'https://huggingface.co/{HF_REPO}',
            'source_revision': REVISION, 'licence': 'Apache-2.0',
            'authors': 'Heinrich Dinkel, Yongqing Wang, Zhiyong Yan, Junbo Zhang, Yujun Wang (Xiaomi)',
            'converted_by': 'NowCaption, tools/export-sound-model.py'}
    del model.metadata_props[:]
    for key, value in meta.items():
        model.metadata_props.add(key=key, value=value)
    onnx.save(model, str(int8))


def pack(work: Path, out: Path) -> Path:
    """dist/<NAME>.tar.bz2 from the folder work: the same archive each time from the same files."""
    out.mkdir(parents=True, exist_ok=True)
    archive = out / f'{NAME}.tar.bz2'

    def entry(info):  # the same owner and times each time
        info.uid = info.gid = 0
        info.uname = info.gname = ''
        info.mtime = 0
        info.mode = 0o755 if info.isdir() else 0o644
        return info

    with tarfile.open(archive, 'w:bz2') as tar:
        tar.addfile(entry(tar.gettarinfo(str(work), NAME)))
        for path in sorted(work.iterdir()):
            with open(path, 'rb') as f:
                tar.addfile(entry(tar.gettarinfo(str(path), f'{NAME}/{path.name}')), f)
    return archive


def relabel(earlier: Path, out: Path) -> Path:
    """<NAME> from an earlier version's model.int8.onnx and LICENSE (a folder, or its .tar.bz2)."""
    with tempfile.TemporaryDirectory() as tmp:
        if earlier.is_file():
            with tarfile.open(earlier) as tar:
                tar.extractall(tmp, filter='data')
            earlier = next(Path(tmp).iterdir())
        work = Path(tmp) / 'out' / NAME
        work.mkdir(parents=True)
        for name in ('model.int8.onnx', 'LICENSE'):
            shutil.copy(earlier / name, work / name)
        (work / 'class_labels_indices.csv').write_text(labels_csv())
        (work / 'README.md').write_text(README)
        return pack(work, out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--src', type=Path, help='a folder with the files of mispeech/ced-tiny (else downloaded)')
    parser.add_argument('--out', type=Path, default=Path('dist'), help='where the archive goes (dist)')
    parser.add_argument('--cache', type=Path, default=Path('.cache'), help='downloads (.cache)')
    parser.add_argument('--positions', choices=('trained', 'stretched'), default='trained')
    parser.add_argument('--keep', type=Path, help='also keep the fp32 and int8 models in this folder')
    parser.add_argument('--from', dest='earlier', type=Path, help="an earlier version's folder or archive: relabel it")
    args = parser.parse_args()
    if args.earlier:
        archive = relabel(args.earlier, args.out)
        print(f'{archive}  sha256 {sha256(archive)}')
        return
    src = source(args.src, args.cache)
    apache = fetch(APACHE_URL, APACHE_SHA, args.cache / 'Apache-LICENSE-2.0.txt')
    import json
    if len(json.loads((src / 'config.json').read_text())['id2label']) != CLASSES:
        raise SystemExit(f'The model does not give {CLASSES} classes')
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / NAME
        work.mkdir()
        fp32 = Path(tmp) / 'model.fp32.onnx'
        export(src, fp32, args.positions)
        finish(fp32, work / 'model.int8.onnx')
        (work / 'class_labels_indices.csv').write_text(labels_csv())
        shutil.copy(apache, work / 'LICENSE')
        (work / 'README.md').write_text(README)
        if args.keep:
            args.keep.mkdir(parents=True, exist_ok=True)
            shutil.copy(fp32, args.keep / f'{args.positions}.fp32.onnx')
            shutil.copy(work / 'model.int8.onnx', args.keep / f'{args.positions}.int8.onnx')
        if args.positions != 'trained':
            print('Not packed: the stretched variant is only for comparing (see --keep).')
            return
        archive = pack(work, args.out)
    print(f'{archive}  sha256 {sha256(archive)}')


if __name__ == '__main__':
    main()
