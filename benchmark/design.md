# Design choices and how the model was chosen

Why NowCaption's caption pipeline works the way it does, and how speech models v3 and v4 were
chosen. The headline results are in the [benchmark summary](README.md).

- [Why NowCaption works the way it does](#why-nowcaption-works-the-way-it-does)
- [How the model was chosen](#how-the-model-was-chosen)
  - [v4 (1.2.2)](#v4-122)
  - [The base model, and v3 (1.2.0)](#the-base-model-and-v3-120)
  - [Why only int8](#why-only-int8)

## Why NowCaption works the way it does

- **The stream is never reset at pauses.** On 30 clips joined by 0.4 s gaps
  (`endpoint_test.py`), resetting at every pause raised WER from 4.0% to 8.4%. Pauses only
  start a new caption line. Speech models v3 and v4 were trained for this, on items that join
  clips with pauses between them.
- **40 ms capture blocks.** Smaller blocks reach the model sooner, down to 40 ms. Measured
  with NVIDIA's model, median lag on test-clean / test-other is 0.306 / 0.366 s with 100 ms
  blocks, 0.267 / 0.345 s with 60 ms, 0.227 / 0.306 s with 40 ms and 0.228 / 0.306 s with
  20 ms, with the same WER and CPU (`bench.py --chunk-ms`).
- **0.96 s of silence before a new stream.** Without it, when speech starts on a stream's
  first sample, speech model v2 showed words 80 ms later (median 0.305 / 0.385 s). 0.95 s would
  line the blocks up with the model's decodes, 10 ms sooner, but made 0.1 points more errors
  on test-other in 5 of 6 continuous runs.
- **Greedy search.** sherpa-onnx supports only greedy search for streaming NeMo transducers.
- **No music filter.** Live speech-enhancement filters were tried on a 3 min 50 s pop song
  (244 sung words, not included here): without a filter 86.1% of the words were wrong; the
  best live filter, DPDFNet2, got that to 69.3% for 0.096 extra CPU but made clear speech
  worse (2.73% → 3.17%). RNNoise and WebRTC noise suppression let most music through, and
  vocal separators (Spleeter, UVR MDX-NET) cannot run live. Robustness to music has to come
  from the speech model.
- **Memory stays flat.** Over minutes 50–140 of looped speech the caption pipeline grows
  0.3 KB per minute; `tests/test_memory.py 30` fails above 1 MB per audio minute.

## How the model was chosen

### v4 (1.2.2)

**The goal**, set on 27 October 2026 before v4's training, was to bring the faster encoder export
back to v3's accuracy or better, ideally to 13.0% or fewer words wrong on the eight everyday sets,
while keeping its CPU savings, delay and memory, and to confirm it on clips never used to choose it.

**Where the remaining errors came from:**

- **int8 rounding is noise, not a loss.** On the dev slice the standard and the faster export give
  identical words at full precision (10.61%). int8 changes about 2.6–2.9% of the words, as many for the
  better as for the worse (10.39% and 10.45%), and keeping any group of layers in float32 changed
  nothing that could be measured. So no int8 variant was picked on test scores.
- **The first and last words of a clip are wrong far more often** than the rest (19.7% and 14.1%,
  against 10.2% in the middle). Parakeet TDT 0.6B v2, run offline on the same clips, shows the same
  pattern, so most of it comes from how the test clips are cut. But Granary's machine labels, which
  most of the training speech has, often leave out words at a clip's edges, which teaches a model to
  drop them.

**New transcripts.** So v4 learned from new transcripts: Parakeet TDT 0.6B v2 transcribed all
1,387,393 training clips, and its text replaced Granary's label wherever it was plausible for the
clip's length; human transcripts were kept. The [model card](../MODEL-CARD-v4.md) has the two 8-hour
training stages. A delay penalty was added halfway through the first: without it, words showed about
30 ms later.

**How the save was picked.** Every save was scored on the held-back dev slice through the app's own
caption pipeline, and v4 is the save with the fewest errors there (9.33%; v3 9.72% with the faster
encoder) whose words show as soon as v3's. The test sets, the other clips, the accents and the hard
cases were run on it only after that choice (and on two earlier saves of the same runs, to follow
progress); none of them decided it.

**Tried for v4** on stage 1's final save and rejected on the dev slice:

- **A blank penalty** (sherpa-onnx's `blank_penalty`, which makes the decoder less ready to emit
  nothing): every value from 0.5 to 3.0 made more errors (9.41% to 15.51%, against 9.38% without).
  Fewer words went missing, but more were wrong or added.
- **Averaging the last saves in weight space** (as v3 blended two): 9.49% (4 saves) and 9.44% (6), against
  9.38% for the last save alone.
- **Beam search:** sherpa-onnx 1.13.8 supports only greedy search for streaming NeMo transducers.

### The base model, and v3 (1.2.0)

NVIDIA's streaming FastConformer (80 ms lookahead, CC-BY-4.0) was chosen from a first screen of 73
LibriSpeech dev-clean clips from one speaker (`get-data.py` with no options; "noisy" adds white
noise at 10 dB SNR): 6.1% WER clean and 10.2% noisy, 0.35 s median lag, 0.16 CPU and 277 MB,
against April's 12.6% and 24.1%. Also screened:

- **Nemotron Speech Streaming 0.6B:** more accurate at 560 ms (4.7% / 8.4%) but 0.61 s
  median lag and about 1 GB of memory; at 160 ms it needed 1.03 CPU cores.
- **FastConformer 80 ms under NVIDIA's NGC terms:** about the same, but not redistributable.
- **Parakeet unified 0.6B, 240 ms:** slower than real time on 2 threads.
- **Kroko streaming Zipformer:** about 1 s of lag.
- **Nemotron 3.5 multilingual, 320 ms:** 7.1% WER on a 6-clip screen.

In 1.1.6 the chosen model was fine-tuned into NowCaption's own speech model v2. For 1.2.0, v2
was trained further on one GPU (an RTX 5060 Ti, 16 GB) in three runs of the same recipe,
changing one thing at a time and scoring a held-back dev slice every two hours. Each run's pass
and fail rules were written down before its first score:

- **Run 1** cut the words lost after pauses, but words showed later the longer it trained. Its
  SpecAugment time masks hid whole words in long training items; shorter masks stopped the
  drift but did not undo it.
- **Run 2** added more single short sentences to the training mix. That made words later still
  and did not help Common Voice.
- **Run 3**, with run 1's mix, short masks and FastEmit 0.02, kept the accuracy gains with
  words as soon as v2's. Its accuracy stopped improving after 4 hours, while the time a word
  takes to show swung by 20–40 ms from one save to the next.

The released v3 blends two of run 3's saves in weight space: three quarters of the save after
4 hours and one quarter of the save after 8 hours. That kept the 4-hour save's speed with more
of the 8-hour save's accuracy, and on the eight test sets it is better than the 4-hour save
beyond chance (−0.34 points continuous, −0.19 fresh) for 5–8 ms of delay. It was then
confirmed on the accent set and on 400 other clips per set that played no part in the choice.
The [model card](../MODEL-CARD-v3.md) (the same text as `README.md` in the release archive) lists the
training data, how the model was trained and chosen, the two saves and the export, with checksums.

### Why only int8

The same blended weights were also exported in three other number formats and measured on the same
eight sets (continuous use, against the shipped int8):

| Format | Download | Words wrong | Time until a word shows, median | CPU | Peak memory |
|---|---|---|---|---|---|
| **int8, per channel (shipped)** | 127 MB | 13.31% | 0.210 s | 0.191 | 348 MB |
| int4 matrices, int8 convolutions | 88 MB | 13.90% (+0.60, worse beyond chance) | 0.221 s | 0.220 | 274 MB |
| float16 | 229 MB | 13.27% (within chance) | 0.230 s | 0.350 | 853 MB |
| float32 | 456 MB | 13.32% (within chance) | 0.230 s | 0.344 | 928 MB |

Full precision made no measurable difference to accuracy but showed words 20 ms later, with about
80% more CPU and 2.5 times the memory; int4 saved 74 MB of memory but made more mistakes, beyond
chance on Common Voice, AMI and Earnings-22. So 1.2.0 ships int8 only, and the app has no
setting to change it.
