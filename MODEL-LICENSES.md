# Licenses

NowCaption's own code is MIT licensed ([LICENSE](LICENSE)). The Flatpak and the AppImage also
contain the models and libraries below, each under its own license. This file lists each of them
with the credit it asks for, and the data and tools the models were made with.

## At a glance

| Part | License | Details |
|---|---|---|
| NowCaption's own code, and the names it gives sounds | MIT | [LICENSE](LICENSE), [Sound model](#sound-model) |
| English speech model | CC-BY-4.0 | [English speech model](#english-speech-model) |
| Punctuation and capital letters model | Apache-2.0 | [Models](#models) |
| Sound model | Apache-2.0 | [Sound model](#sound-model) |
| Speech models for the languages you download (downloaded separately) | CC-BY-4.0 | [Languages you download](#languages-you-download) |
| Speech engine and other libraries | each its own, such as Apache-2.0, MIT, BSD-2-Clause, BSD-3-Clause, MPL-2.0, LGPL-2.1-or-later and, in the AppImage, Python's PSF license | [Libraries](#libraries) |
| Profanity filter lists | CC-BY-4.0 | [Profanity filter lists](#profanity-filter-lists) |
| Tables for Chinese in Traditional characters | Apache-2.0 | [Chinese in Traditional characters](#chinese-in-traditional-characters) |
| Fonts | SIL Open Font License 1.1 | [Font](#font) |
| Speech and tools used for training (not part of NowCaption) | each its own | [Speech the model was trained on](#speech-the-model-was-trained-on), [Tools the models were trained with](#tools-the-models-were-trained-with) |

## Models

| Model | By | License |
|---|---|---|
| Speech recognition: [`nowcaption-fastconformer-en-80ms-cc-by-v4`](https://github.com/Techlm77/NowCaption/releases/tag/models-v4) ([model card](MODEL-CARD-v4.md)) | NowCaption, fine-tuned from NVIDIA's [FastConformer streaming](https://huggingface.co/nvidia/stt_en_fastconformer_hybrid_large_streaming_multi) (NeMo team) | CC-BY-4.0 |
| Punctuation and capital letters: `sherpa-onnx-online-punct-en-2024-08-06` | [Edge-Punct-Casing](https://github.com/frankyoujian/Edge-Punct-Casing) by frankyoujian, packaged by k2-fsa | Apache-2.0 |
| Sound model (sound labels such as [Laughter]): `nowcaption-sound-ced-tiny-v2` | CED-Tiny by Heinrich Dinkel, Yongqing Wang, Zhiyong Yan, Junbo Zhang, Yujun Wang (Xiaomi), https://huggingface.co/mispeech/ced-tiny, converted to ONNX by NowCaption | Apache-2.0 |

Every NowCaption speech model, English and every language pack, builds on NVIDIA's
[stt_en_fastconformer_hybrid_large_streaming_multi](https://huggingface.co/nvidia/stt_en_fastconformer_hybrid_large_streaming_multi),
which NVIDIA releases under CC-BY-4.0. NVIDIA trained it on its NeMo ASRSET collection, which includes
openly licensed speech and also corpora that are not (Fisher, Switchboard and WSJ, from the Linguistic
Data Consortium).

NowCaption's own training adds only openly licensed speech. English v2 to v4 and the packs made before
26 December 2026 also mixed in all of MUSAN ([see below](#speech-the-model-was-trained-on)); the packs made since then mix in only its CC0,
CC-BY and public-domain files.

### English speech model

The speech model is NowCaption's fourth fine-tune:

- **Version 2** was trained with the text NVIDIA's Parakeet TDT 0.6B v2 (CC-BY-4.0) heard in each
  recording.
- **Version 3** continued from it on the recordings listed under
  [Speech the model was trained on](#speech-the-model-was-trained-on), with their own transcripts, or
  NVIDIA's Granary labels (CC-BY-4.0) for the YODAS videos. Version 3, used by NowCaption 1.2.0 and
  1.2.1, stays available from the
  [models-v3](https://github.com/Techlm77/NowCaption/releases/tag/models-v3) release
  ([model card](MODEL-CARD-v3.md)).
- **Version 4**, the one in the table above, continued from version 3 on the same recordings, with
  Parakeet TDT 0.6B v2's transcripts in place of Granary labels that leave out words at a clip's edges.

It is exported to ONNX with an 80 ms lookahead and quantized to int8, with an export script adapted
from k2-fsa's sherpa-onnx (for version 4, rewritten into an equivalent but faster form). Its README.md,
in the model archive, has the details; it is the same text as [MODEL-CARD-v4.md](MODEL-CARD-v4.md).

### Sound model

The sound model is the authors' own release of CED-Tiny ("CED: Consistent Ensemble Distillation
for Audio Tagging", ICASSP 2024), trained on Google's AudioSet. NowCaption exported it to ONNX for
sherpa-onnx and quantized its weights to 8 bits (`tools/export-sound-model.py`); nothing was trained
again. The Apache-2.0 text is its `LICENSE`, beside the model file, and its `README.md` there says
what was changed.

NowCaption names the sounds it labels itself: the names and their translations, in
`src/nowcaption/engine/sounds.json`, are NowCaption's own (MIT), and the model's label file
(`class_labels_indices.csv`) holds only placeholder names ("class 137"), as sherpa-onnx wants one. The
sound classes are those of Google's AudioSet. (Version 1 of the sound model also carried AudioSet's
own class names, CC BY-SA 4.0; version 2 has the same model file without them.)

### Languages you download

The other languages are not part of the Flatpak or the AppImage: More options downloads them,
one pack per language, from the
[language-packs](https://github.com/Techlm77/NowCaption/releases/tag/language-packs) release.
Each is NowCaption's own speech model for that language, trained from the same NVIDIA model and
licensed CC-BY-4.0. NowCaption's About window lists, for every language installed, the speech and
labels it was trained on, each with its licence (from the pack's `manifest.json`).

For every pack below:

- Its transcripts were written by other speech models, none of whose weights are in the pack.
- Background sound was mixed into part of the speech while training, as it was for English:
  [MUSAN](https://www.openslr.org/17) and [RIRS_NOISES](https://www.openslr.org/28), listed
  under [Speech the model was trained on](#speech-the-model-was-trained-on). None of it is in the packs.

| Language | Which NowCaption has it | Starts from |
|---|---|---|
| [Chinese (Mandarin)](#chinese-mandarin) | from 1.2.6 | NowCaption's Italian model |
| [Persian](#persian) | from 1.2.16 | NowCaption's Italian model |
| [Japanese](#japanese) | from 1.2.18 | NowCaption's Chinese model (zh-v2) |
| [Hebrew](#hebrew) | 1.2.16 and later can download it | NowCaption's Italian model |
| [Turkish](#turkish) | every NowCaption with language packs (1.2.5 and later) can download it | NowCaption's Italian model |
| [Hindi](#hindi) | 1.2.27 and later can download it (it needs the Devanagari font they bring) | NowCaption's Italian model |
| [Arabic](#arabic) | 1.2.16 and later can download it | NowCaption's Persian model (fa-v1, itself started from NowCaption's Italian model) |
| [Indonesian](#indonesian) | every NowCaption with language packs (1.2.5 and later) can download it | NowCaption's Italian model |
| [Bulgarian](#bulgarian) | every NowCaption with language packs (1.2.5 and later) can download it | NowCaption's Russian model (ru-v3, itself trained from the NVIDIA model on [espnet/yodas-granary](https://huggingface.co/datasets/espnet/yodas-granary)) |
| [Lithuanian](#lithuanian) | every NowCaption with language packs (1.2.5 and later) can download it | NowCaption's Polish model (pl-v5, itself trained from the NVIDIA model on [espnet/yodas-granary](https://huggingface.co/datasets/espnet/yodas-granary)) |
| [Vietnamese](#vietnamese) | every NowCaption with language packs (1.2.5 and later) can download it | NowCaption's Italian model (it-v4) |

In this column, "from" gives the version a language arrived in, and "and later can download it"
the oldest version that can download its pack.

Each language was trained on the speech in its table.

#### Chinese (Mandarin)

| Used for | Data or model | By | License |
|---|---|---|---|
| Speech | [YODAS2](https://huggingface.co/datasets/espnet/yodas2) and [YODAS3](https://huggingface.co/datasets/espnet/yodas3), Chinese videos | ESPnet / WAVLab | CC-BY-4.0, original content CC-BY-3.0 |
| Speech | [Common Voice](https://commonvoice.mozilla.org) 22, zh-CN and zh-TW | Mozilla | CC0-1.0 |
| Speech | [AISHELL-3](https://www.openslr.org/93/), train part | AISHELL | Apache-2.0 |
| Speech | [FLEURS](https://huggingface.co/datasets/google/fleurs), Mandarin training split | Google | CC-BY-4.0 |
| Cutting videos into clips | [FireRedVAD](https://huggingface.co/FireRedTeam/FireRedVAD) | FireRedTeam | Apache-2.0 |
| Transcripts | [Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B) | Qwen team | Apache-2.0 |
| Checking the transcripts and the language spoken | [FireRedASR2-AED](https://huggingface.co/FireRedTeam/FireRedASR2-AED) and [FireRedLID](https://huggingface.co/FireRedTeam/FireRedLID) | FireRedTeam | Apache-2.0 |

#### Persian

| Used for | Data or model | By | License |
|---|---|---|---|
| Speech | [YODAS2](https://huggingface.co/datasets/espnet/yodas2) and [YODAS3](https://huggingface.co/datasets/espnet/yodas3), Persian videos | ESPnet / WAVLab | CC-BY-4.0, original content CC-BY-3.0 |
| Speech | [Common Voice](https://commonvoice.mozilla.org) 28.0, Persian, from the [Mozilla Data Collective](https://mozilladatacollective.com) | Mozilla | CC0-1.0 |
| Speech | [ManaTTS](https://huggingface.co/datasets/MahtaFetrat/Mana-TTS) | Mahta Fetrat et al. | CC0-1.0 |
| Speech | [FLEURS](https://huggingface.co/datasets/google/fleurs), Persian training split | Google | CC-BY-4.0 |
| Cutting videos into clips | [FireRedVAD](https://huggingface.co/FireRedTeam/FireRedVAD) | FireRedTeam | Apache-2.0 |
| Transcripts | [Whisper large-v3](https://huggingface.co/openai/whisper-large-v3) | OpenAI | Apache-2.0 |
| Checking the transcripts and the language spoken | [Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B) | Qwen team | Apache-2.0 |

#### Japanese

| Used for | Data or model | By | License |
|---|---|---|---|
| Speech | [YODAS2](https://huggingface.co/datasets/espnet/yodas2) and [YODAS3](https://huggingface.co/datasets/espnet/yodas3), Japanese videos | ESPnet / WAVLab | CC-BY-4.0, original content CC-BY-3.0 |
| Speech | [Common Voice](https://commonvoice.mozilla.org) 28.0, Japanese, from the [Mozilla Data Collective](https://mozilladatacollective.com) | Mozilla | CC0-1.0 |
| Speech | [FLEURS](https://huggingface.co/datasets/google/fleurs), Japanese training split | Google | CC-BY-4.0 |
| Cutting videos into clips | [FireRedVAD](https://huggingface.co/FireRedTeam/FireRedVAD) | FireRedTeam | Apache-2.0 |
| Transcripts | [Cohere Transcribe 2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0) | Cohere Labs | Apache-2.0 |
| Checking the transcripts and the language spoken | [Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B) | Qwen team | Apache-2.0 |

#### Hebrew

| Used for | Data or model | By | License |
|---|---|---|---|
| Speech | [YODAS2](https://huggingface.co/datasets/espnet/yodas2) and [YODAS3](https://huggingface.co/datasets/espnet/yodas3), Hebrew videos | ESPnet / WAVLab | CC-BY-4.0, original content CC-BY-3.0 |
| Speech | [Common Voice](https://commonvoice.mozilla.org) 28.0, Hebrew, from the [Mozilla Data Collective](https://mozilladatacollective.com) | Mozilla | CC0-1.0 |
| Speech | [FLEURS](https://huggingface.co/datasets/google/fleurs), Hebrew training split | Google | CC-BY-4.0 |
| Cutting videos into clips | [FireRedVAD](https://huggingface.co/FireRedTeam/FireRedVAD) | FireRedTeam | Apache-2.0 |
| Transcripts | [Whisper large-v3](https://huggingface.co/openai/whisper-large-v3) | OpenAI | Apache-2.0 |
| Checking the transcripts and the language spoken | [Whisper large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo) | OpenAI | MIT |

#### Turkish

| Used for | Data or model | By | License |
|---|---|---|---|
| Speech | [YODAS2](https://huggingface.co/datasets/espnet/yodas2) and [YODAS3](https://huggingface.co/datasets/espnet/yodas3), Turkish videos | ESPnet / WAVLab | CC-BY-4.0, original content CC-BY-3.0 |
| Speech | [Common Voice](https://commonvoice.mozilla.org) 28.0, Turkish, from the [Mozilla Data Collective](https://mozilladatacollective.com) | Mozilla | CC0-1.0 |
| Speech | [FLEURS](https://huggingface.co/datasets/google/fleurs), Turkish training split | Google | CC-BY-4.0 |
| Cutting videos into clips | [FireRedVAD](https://huggingface.co/FireRedTeam/FireRedVAD) | FireRedTeam | Apache-2.0 |
| Transcripts | [Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B) | Qwen team | Apache-2.0 |
| Checking the transcripts | [Whisper large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo) | OpenAI | MIT |

#### Hindi

| Used for | Data or model | By | License |
|---|---|---|---|
| Speech | [YODAS2](https://huggingface.co/datasets/espnet/yodas2) and [YODAS3](https://huggingface.co/datasets/espnet/yodas3), Hindi videos | ESPnet / WAVLab | CC-BY-4.0, original content CC-BY-3.0 |
| Speech | [Common Voice](https://commonvoice.mozilla.org) 28.0, Hindi, from the [Mozilla Data Collective](https://mozilladatacollective.com) | Mozilla | CC0-1.0 |
| Speech | [FLEURS](https://huggingface.co/datasets/google/fleurs), Hindi training split | Google | CC-BY-4.0 |
| Cutting videos into clips | [FireRedVAD](https://huggingface.co/FireRedTeam/FireRedVAD) | FireRedTeam | Apache-2.0 |
| Transcripts | [Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B) | Qwen team | Apache-2.0 |
| Checking the transcripts | [Whisper large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo) | OpenAI | MIT |

#### Arabic

| Used for | Data or model | By | License |
|---|---|---|---|
| Speech | [YODAS2](https://huggingface.co/datasets/espnet/yodas2), Arabic videos | ESPnet / WAVLab | CC-BY-4.0, original content CC-BY-3.0 |
| Speech | [Common Voice](https://commonvoice.mozilla.org) 28.0, Arabic, from the [Mozilla Data Collective](https://mozilladatacollective.com) | Mozilla | CC0-1.0 |
| Speech | [FLEURS](https://huggingface.co/datasets/google/fleurs), Arabic (Egyptian) training split | Google | CC-BY-4.0 |
| Cutting videos into clips | [FireRedVAD](https://huggingface.co/FireRedTeam/FireRedVAD) | FireRedTeam | Apache-2.0 |
| Transcripts | [Cohere Transcribe 2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0) | Cohere Labs | Apache-2.0 |
| Checking the transcripts and the language spoken | [Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B) | Qwen team | Apache-2.0 |

#### Indonesian

| Used for | Data or model | By | License |
|---|---|---|---|
| Speech | [YODAS2](https://huggingface.co/datasets/espnet/yodas2), Indonesian videos | ESPnet / WAVLab | CC-BY-4.0, original content CC-BY-3.0 |
| Speech | [Common Voice](https://commonvoice.mozilla.org) 28.0, Indonesian, from the [Mozilla Data Collective](https://mozilladatacollective.com) | Mozilla | CC0-1.0 |
| Speech | [FLEURS](https://huggingface.co/datasets/google/fleurs), Indonesian training split | Google | CC-BY-4.0 |
| Cutting videos into clips | [FireRedVAD](https://huggingface.co/FireRedTeam/FireRedVAD) | FireRedTeam | Apache-2.0 |
| Transcripts | [Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B) | Qwen team | Apache-2.0 |
| Checking the transcripts | [Whisper large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo) | OpenAI | MIT |

#### Bulgarian

| Used for | Data or model | By | License |
|---|---|---|---|
| Speech | [YODAS2](https://huggingface.co/datasets/espnet/yodas2) and [YODAS3](https://huggingface.co/datasets/espnet/yodas3), Bulgarian videos | ESPnet / WAVLab | CC-BY-4.0, original content CC-BY-3.0 |
| Speech | [VoxPopuli](https://huggingface.co/datasets/facebook/voxpopuli), Bulgarian (European Parliament recordings) | Meta AI | CC0-1.0 |
| Speech | [Common Voice](https://commonvoice.mozilla.org) 28.0, Bulgarian, from the [Mozilla Data Collective](https://mozilladatacollective.com) | Mozilla | CC0-1.0 |
| Speech | [FLEURS](https://huggingface.co/datasets/google/fleurs), Bulgarian training split | Google | CC-BY-4.0 |
| Cutting videos into clips | [FireRedVAD](https://huggingface.co/FireRedTeam/FireRedVAD) | FireRedTeam | Apache-2.0 |
| Transcripts of the videos | [Canary-1b-v2](https://huggingface.co/nvidia/canary-1b-v2) | NVIDIA NeMo team | CC-BY-4.0 |
| Transcripts of the parliament and read speech, and checking the videos' | [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) | NVIDIA NeMo team | CC-BY-4.0 |
| Checking the parliament transcripts | [Granary](https://huggingface.co/datasets/nvidia/Granary), Bulgarian VoxPopuli part | NVIDIA | CC-BY-4.0 |

#### Lithuanian

Trained on an AMD Radeon AI PRO R9700. Its read speech is labelled with the sentence that was read.

| Used for | Data or model | By | License |
|---|---|---|---|
| Speech | [YODAS2](https://huggingface.co/datasets/espnet/yodas2) and [YODAS3](https://huggingface.co/datasets/espnet/yodas3), Lithuanian videos | ESPnet / WAVLab | CC-BY-4.0, original content CC-BY-3.0 |
| Speech | [VoxPopuli](https://huggingface.co/datasets/facebook/voxpopuli), Lithuanian (European Parliament recordings) | Meta AI | CC0-1.0 |
| Speech | [Common Voice](https://commonvoice.mozilla.org) 28.0, Lithuanian, from the [Mozilla Data Collective](https://mozilladatacollective.com) | Mozilla | CC0-1.0 |
| Speech | [FLEURS](https://huggingface.co/datasets/google/fleurs), Lithuanian training split | Google | CC-BY-4.0 |
| Cutting videos into clips | [FireRedVAD](https://huggingface.co/FireRedTeam/FireRedVAD) | FireRedTeam | Apache-2.0 |
| Transcripts of the videos | [Canary-1b-v2](https://huggingface.co/nvidia/canary-1b-v2) | NVIDIA NeMo team | CC-BY-4.0 |
| Transcripts of the parliament speech, and checking the videos' and the read speech | [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) | NVIDIA NeMo team | CC-BY-4.0 |
| Checking the parliament transcripts | [Granary](https://huggingface.co/datasets/nvidia/Granary), Lithuanian VoxPopuli part | NVIDIA | CC-BY-4.0 |

#### Vietnamese

Trained on an NVIDIA GeForce RTX 5060 Ti. Its read speech is labelled with the sentence that was read.

| Used for | Data or model | By | License |
|---|---|---|---|
| Speech | [YODAS2](https://huggingface.co/datasets/espnet/yodas2), Vietnamese videos | ESPnet / WAVLab | CC-BY-4.0, original content CC-BY-3.0 |
| Speech | [Common Voice](https://commonvoice.mozilla.org) 28.0, Vietnamese, from the [Mozilla Data Collective](https://mozilladatacollective.com) | Mozilla | CC0-1.0 |
| Speech | [FLEURS](https://huggingface.co/datasets/google/fleurs), Vietnamese training split | Google | CC-BY-4.0 |
| Cutting videos into clips | [FireRedVAD](https://huggingface.co/FireRedTeam/FireRedVAD) | FireRedTeam | Apache-2.0 |
| Transcripts | [Cohere Transcribe 2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0) | Cohere Labs | Apache-2.0 |
| Checking the transcripts, and punctuation where the transcripts had none | [Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B) | Qwen team | Apache-2.0 |

## Libraries

The copyright notices and license texts of the libraries in the two tables below are in
[THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt), which every package contains.
`onnxruntime-ThirdPartyNotices.txt`, beside it there, is ONNX Runtime's own list for the code
inside it.

### The speech engine, in every package

| Library | By | License |
|---|---|---|
| [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) | k2-fsa, Xiaomi | Apache-2.0 |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime), inside sherpa-onnx | Microsoft | MIT |
| [ALSA library](https://www.alsa-project.org), beside sherpa-onnx (the Debian package uses the system's) | ALSA project | LGPL-2.1-or-later |
| [Darts-clone](https://github.com/s-yata/darts-clone), inside sherpa-onnx | Susumu Yata | BSD-2-Clause |
| [Eigen](https://eigen.tuxfamily.org), inside sherpa-onnx | Eigen authors | MPL-2.0 |
| [fastcluster](https://github.com/csukuangfj/hclust-cpp), inside sherpa-onnx | Daniel Müllner, Christoph Dalitz | BSD-2-Clause |
| [JSON for Modern C++](https://github.com/nlohmann/json), inside sherpa-onnx | Niels Lohmann | MIT |
| [kaldi-decoder](https://github.com/k2-fsa/kaldi-decoder), inside sherpa-onnx | k2-fsa | Apache-2.0 |
| [kaldi-native-fbank](https://github.com/csukuangfj/kaldi-native-fbank), inside sherpa-onnx | Fangjun Kuang | Apache-2.0 |
| [kaldifst](https://github.com/k2-fsa/kaldifst), inside sherpa-onnx | k2-fsa | Apache-2.0 |
| [KISS FFT](https://github.com/mborgerding/kissfft), inside sherpa-onnx | Mark Borgerding | BSD-3-Clause |
| [OpenFst](https://www.openfst.org), inside sherpa-onnx | Google | Apache-2.0 |
| [pybind11](https://github.com/pybind/pybind11), inside sherpa-onnx | Wenzel Jakob | BSD-3-Clause |
| [simple-sentencepiece](https://github.com/pkufool/simple-sentencepiece), inside sherpa-onnx | Wei Kang | Apache-2.0 |
| [utf8proc](https://github.com/JuliaStrings/utf8proc), inside sherpa-onnx | Julia developers | MIT |

### In the Flatpak and the AppImage

| Library | By | License |
|---|---|---|
| [NumPy](https://numpy.org) | NumPy developers | BSD-3-Clause |
| [gtk4-layer-shell](https://github.com/wmww/gtk4-layer-shell) | Sophie Winter | MIT |
| [FFmpeg](https://ffmpeg.org)'s sound decoders, in the AppImage, with GStreamer's plugin for them ([gst-libav](https://gstreamer.freedesktop.org/modules/gst-libav.html)) | FFmpeg developers; GStreamer developers | LGPL-2.1-or-later |

### The rest of the AppImage

The AppImage also contains Python 3.12, GTK 4, libadwaita, GStreamer, PyGObject, the Adwaita
icons and the libraries they need, taken from Ubuntu 24.04. Each keeps its own license, such as
Python's PSF license and the LGPL for GLib, GTK, libadwaita and GStreamer; their source is
available from [Ubuntu](https://packages.ubuntu.com/noble/). The Flatpak gets these from the
GNOME runtime instead.

Inside the AppImage (see it with `./NowCaption-*.AppImage --appimage-extract`),
`usr/share/licenses/<package>/copyright` has the copyright and license notice of each Ubuntu
package it contains files from, `usr/share/licenses/ubuntu-packages.txt` lists those packages
with their exact versions and source packages, `usr/share/licenses/gtk4-layer-shell` has
gtk4-layer-shell's license, and `usr/share/licenses/ffmpeg` has FFmpeg's, with where its source is
and how it was built.

## Profanity filter lists

| Lists | By | License |
|---|---|---|
| The profanity filter's lists for Czech, Danish, Dutch, English, Finnish, French, German, Hungarian, Italian, Persian, Polish, Portuguese, Russian, Spanish and Swedish (`src/nowcaption/engine/profanity-lists/`): [List of Dirty, Naughty, Obscene, and Otherwise Bad Words](https://github.com/LDNOOBW/List-of-Dirty-Naughty-Obscene-and-Otherwise-Bad-Words) (commit 5faf2ba), unchanged | Shutterstock | CC-BY-4.0 |

The filter leaves some of their entries alone, everyday words in speech such as the Italian for
fish and the Portuguese for to eat: `left-out.txt`, beside the lists, names them. `NOTICE.txt` there
gives the same credit.

## Chinese in Traditional characters

| Tables | By | License |
|---|---|---|
| The tables that write Chinese in Taiwan's and Hong Kong's Traditional characters and words, and read a word typed in them back as Simplified (`src/nowcaption/engine/opencc/`): [Open Chinese Convert (OpenCC)](https://github.com/BYVoid/OpenCC) 1.4.2's CJK_Compatibility_Ideographs, STPhrases, STPhrases_GeneratedFromRegionalPhrases, STCharacters, TWPhrases, TWVariantsPhrases, TWVariants, HKPhrases, HKVariantsPhrases, HKVariants, TSPhrases, TSCharacters, TWPhrasesRev, TWVariantsRevPhrases, TWVariantsRev, HKPhrasesRev, HKVariantsRevPhrases and HKVariantsRev; unchanged, but for 30 of STPhrases' 49,238 entries, which NowCaption leaves out | Carbo Kuo and contributors | Apache-2.0 (`LICENSE`, beside them) |

NowCaption's own code reads them (`src/nowcaption/engine/chinese_script.py`, MIT) and converts in the
way of OpenCC's configurations s2twp and s2hkp, and tw2sp and hk2sp for the word list, each with its
normalisation of CJK compatibility ideographs. `NOTICE.txt`, beside the tables, gives their source,
the change and SHA-256 sums.

## Font

| Font | By | License |
|---|---|---|
| NowCaption Sans SC (`data/fonts/NowCaptionSansSC.ttf`): [Noto Sans SC](https://github.com/google/fonts/tree/main/ofl/notosanssc) cut down to the characters Chinese captions need, by [`tools/make-chinese-font.py`](tools/make-chinese-font.py) | Adobe, for Google's Noto project | SIL Open Font License 1.1 ([OFL.txt](data/fonts/OFL.txt)) |
| NowCaption Sans JP (`data/fonts/NowCaptionSansJP.ttf`): [Noto Sans JP](https://github.com/google/fonts/tree/main/ofl/notosansjp) cut down to the characters Japanese captions need, by [`tools/make-japanese-font.py`](tools/make-japanese-font.py) | Adobe, for Google's Noto project | SIL Open Font License 1.1 ([OFL.txt](data/fonts/OFL.txt), the same license text) |
| NowCaption Sans TC (`data/fonts/NowCaptionSansTC.ttf`): [Noto Sans TC](https://github.com/google/fonts/tree/main/ofl/notosanstc) cut down to the characters Chinese in Traditional characters needs, by [`tools/make-chinese-font.py`](tools/make-chinese-font.py) | Adobe, for Google's Noto project | SIL Open Font License 1.1 ([OFL.txt](data/fonts/OFL.txt), the same license text) |
| NowCaption Sans Devanagari (`data/fonts/NowCaptionSansDevanagari.ttf`): [Noto Sans Devanagari](https://github.com/google/fonts/tree/main/ofl/notosansdevanagari) cut down to the Devanagari Hindi captions need, by [`tools/make-devanagari-font.py`](tools/make-devanagari-font.py) | The Noto Project Authors | SIL Open Font License 1.1 ([OFL.txt](data/fonts/OFL.txt), the same license text) |

NowCaption puts them first for Chinese, Japanese and Hindi captions, so they show on systems with no
such font and look the same on every system, Japanese and Traditional Chinese in their own shapes. As modified versions they have
names of their own, as the license asks.

## Speech the model was trained on

None of these recordings are bundled.

| Data | By | License |
|---|---|---|
| [People's Speech](https://huggingface.co/datasets/MLCommons/peoples_speech), `clean` subset | MLCommons | CC-BY 2.0–4.0 |
| [YODAS2](https://huggingface.co/datasets/espnet/yodas2), English videos with human subtitles | ESPnet / WAVLab | CC-BY-3.0 |
| [AMI Meeting Corpus](https://huggingface.co/datasets/edinburghcstr/ami) | University of Edinburgh | CC-BY-4.0 |
| [VoxPopuli](https://huggingface.co/datasets/facebook/voxpopuli), English | Meta AI | CC0-1.0 |
| [LibriSpeech](https://www.openslr.org/12) train-clean-100, train-clean-360 and train-other-500 | Vassil Panayotov et al. | CC-BY-4.0 |
| [Common Voice](https://commonvoice.mozilla.org) 22, English | Mozilla | CC0-1.0 |
| [Granary](https://huggingface.co/datasets/nvidia/Granary), English YODAS part (NVIDIA's labels for YODAS2 videos, as packaged in [espnet/yodas-granary](https://huggingface.co/datasets/espnet/yodas-granary)) | NVIDIA; audio ESPnet / WAVLab | CC-BY-4.0 (labels), CC-BY-3.0 (audio) |
| [MUSAN](https://www.openslr.org/17): music, noise and babble mixed into the audio | David Snyder, Guoguo Chen and Daniel Povey | CC-BY-4.0 as a collection; each file is under its own Creative Commons license (some of the music ShareAlike or NoDerivs) or in the public domain, credited in the LICENSE files it comes with |
| [RIRS_NOISES](https://www.openslr.org/28): room echo | Tom Ko et al. | Apache-2.0 |
| Transcripts of the recordings above by [Parakeet TDT 0.6B v2](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2) (`nvidia/parakeet-tdt-0.6b-v2`), used to train version 4; none of its weights are in the speech model | NVIDIA NeMo team | CC-BY-4.0 |

## Tools the models were trained with

None of these are part of the models or of NowCaption, and none of their licenses apply to the
models.

| Tool | Used for | By | License |
|---|---|---|---|
| [NeMo](https://github.com/NVIDIA-NeMo/Speech) | the model's code and training | NVIDIA | Apache-2.0 |
| [PyTorch](https://pytorch.org) | training | PyTorch Foundation | BSD-3-Clause |
| [SentencePiece](https://github.com/google/sentencepiece) | the tokenizers | Google | Apache-2.0 |
| [Numba](https://numba.pydata.org) | part of the training loss | Anaconda and contributors | BSD-2-Clause |
| [ONNX](https://onnx.ai) | exporting the models | ONNX contributors | Apache-2.0 |
| [Transformers](https://github.com/huggingface/transformers) and [qwen-asr](https://github.com/QwenLM/Qwen3-ASR) | running the models that wrote transcripts | Hugging Face; Qwen team | Apache-2.0 |
| [OpenCC (Python)](https://github.com/yichen0831/opencc-python) and [cn2an](https://github.com/Ailln/cn2an) | Chinese text: Simplified characters, numbers | yichen0831; Ailln | Apache-2.0; MIT |
| CUDA and cuDNN | the GPU | NVIDIA | NVIDIA's own licenses |

The training loss is NowCaption's own implementation of the pruned RNN-T loss (Kuang et al., 2022,
the method of k2 and icefall).
