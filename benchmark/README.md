# Benchmark

How NowCaption 1.2.2 performs, and why it works the way it does. 1.2.2 changes the speech model:
NowCaption's own v4 (`nowcaption-fastconformer-en-80ms-cc-by-v4`) replaces v3.

Everything was measured on one machine, a Ryzen 7 7800X3D (Arch Linux, kernel 7.2, `amd-pstate-epp`
with the balanced performance preference, boost on), on the CPU through sherpa-onnx 1.13.8 (its own
ONNX Runtime) with one thread. Where a table compares the two models, v3's numbers are the ones
published for 1.2.0 (measured on 26 and 27 October 2026) and v4's were measured on 28 and 29 October
2026 with the same scripts, settings and clips. v3 was not measured again.

## At a glance

Speech model v4 against v3:

- **Fewer words wrong:** through the app's own caption pipeline on the eight everyday test sets,
  13.04% against 13.31% in continuous use, and 12.89% against 13.18% with a fresh stream per clip;
  both changes are beyond chance.
- **Less than half the CPU:** 0.073 CPU seconds per second of audio against 0.161 (−55%) for
  NowCaption alone on 78 min of speeches, and 7.2% of one core for the speech model when fed in real
  time for 10 minutes against 17.7%.
- **Words show a little sooner:** 0.204 s against 0.210 s at the median in continuous use on the
  eight everyday test sets.
- **Less memory, smaller download:** 331 MB against 352 MB peak memory (caption process alone, 78 min
  of speeches), and a 111 MB download against 127 MB.

Against other engines:

- **Upstream Live Captions (April):** about two-thirds fewer errors (2.7% / 6.7% against 8.1% / 17.9%
  on LibriSpeech test-clean / test-other), words shown sooner, less than a third of the CPU and a
  third of the memory. See [Against Live Captions](#against-live-captions-engine-only).
- **Other offline engines on everyday speech:** about as accurate as Moonshine Streaming Medium
  (13.04% against 13.64%), which shows words about four times later with more than three times the
  CPU; Vosk and April make 28.46% to 32.37%. See
  [Against other offline engines](#against-other-offline-engines-streaming).

## More detail

This page has the results that matter most. The rest is on linked pages in this folder:

| Page | What it has |
|---|---|
| [Detailed results](detailed-results.md) | The 400 other everyday clips per set, every accent region, words wrong by type, real audio capture, and where the CPU time goes |
| [Design choices and how the model was chosen](design.md) | Why the caption pipeline works the way it does, and how speech models v3 and v4 were chosen |
| [How things are measured](methods.md) | How words wrong, delay and CPU are counted, and why the tables differ |
| [`results/`](results/) | The result files and `compare.py`'s tables (see [Running it](#running-it)) |

## How the tests work

There are four kinds of measurement:

| Kind | Script | What it does |
|---|---|---|
| **Engine-only** | `bench.py` | Feeds WAV audio straight into each speech engine, with a fresh stream for every clip. This compares engines. |
| **Streaming** | `stream.py` | Runs the app's own caption pipeline over a whole test set as one live stream, either continuously (as the app runs) or with a fresh stream for every clip. Used for everyday speech, accents and hard cases, and for the engines other Linux apps use. |
| **Continuous use** | `pipeline.py` | Runs the caption pipeline on one stream of LibriSpeech clips, and can time each stage. |
| **Real audio capture** | `e2e.py` | Plays clips into a private PipeWire sink and captures them as the app does, through to the caption event. |

**LibriSpeech sets.** A fixed random sample of 3–15 s utterances (`get-data.py --set test-clean /
test-other`): 4 per speaker, from 40 test-clean speakers (160 clips, 3,151 words) and 33 test-other
speakers (132 clips, 2,369 words). test-other is the harder half. LibriSpeech is read-aloud audiobook
speech, so calls, games, music, overlapping voices and strong accents do worse; the
[everyday speech](#everyday-speech-streaming), [accent](#accents-streaming) and
[hard-case](#hard-cases-streaming) sets cover those.

## What's new in 1.2.2: speech model v4

v4 continues v3's training on the same 3,300 hours of CC0 and CC-BY speech, with new transcripts:
NVIDIA's Parakeet TDT 0.6B v2 transcribed every training clip again, because the machine labels most
of that speech came with often leave out the words at a clip's start and end. Its encoder is
exported in an equivalent but faster form that doesn't redo, at every step, work that doesn't depend
on the new audio ([how it was made](design.md#how-the-model-was-chosen)). Through the app's own
caption pipeline, on the everyday test sets below unless noted:

![Words wrong with v3 and v4 on six groups of test clips](results/1.2.2/charts/accuracy.svg)

| | v3 (1.2.0, 1.2.1) | **v4 (1.2.2)** | Change, with its 95% range |
|---|---|---|---|
| Words wrong, continuous use | 13.31% | **13.04%** | −0.27 (−0.47 to −0.07) points |
| Words wrong, fresh stream per clip | 13.18% | **12.89%** | −0.28 (−0.49 to −0.08) |
| The same, on 400 other clips per set never used to choose the model: continuous / fresh | 12.43% / 12.19% | **12.33% / 11.94%** | −0.10 (−0.30 to +0.11) / −0.26 (−0.47 to −0.06) |
| Accent test set (2,992 clips, 20 regions), continuous use: all clips / average of the regions | 13.78% / 12.04% | **13.47% / 11.53%** | average −0.51 (−0.85 to −0.11) |
| Hard cases (370 YouTube clips: gaming, names, numbers, live streams), continuous use: all clips / average of the 4 kinds | 9.07% / 9.11% | **8.82% / 8.86%** | average −0.26 (−0.59 to +0.07) |
| First two words after a pause, continuous use | 17.4% wrong | **16.9%** wrong | |
| Time until a word shows, continuous use: median / 90% / 95% / 99% | 0.210 / 0.406 / 0.472 / 0.619 s | **0.204 / 0.403 / 0.468** / 0.620 s | median −6 (−8 to −6) ms, 90% −4 (−6 to −3) ms, on the words both got right |
| Time until a word shows, fresh stream: median / 90% / 95% / 99% | 0.235 / 0.448 / 0.513 / 0.658 s | **0.226 / 0.435 / 0.501 / 0.646 s** | median −9 (−10 to −8) ms |
| CPU seconds per second of audio, NowCaption alone (78 min of speeches) | 0.161 | **0.073** | −55% |
| CPU fed in real time for 10 minutes, speech model only (share of one core) | 17.7% | **7.2%** | 7.0–7.2% in four runs |
| One model step (160 ms of audio), median / slowest 1%, same runs | 28.1 / 37.0 ms | **11.1 / 13.4 ms** | |
| Peak memory of the caption process, alone / eight at once | 352 / 348 MB | **331 / 333 MB** | |
| Download | 127 MB | **111 MB** | |
| Words printed over 60 noise clips / 40 instrumental music clips | 0 / 35 | **0 / 27** | the same two music clips |

Notes on this table:

- **Beyond chance.** A change counts as beyond chance when its whole 95% range lies on one side of
  zero: the clips of each set are drawn again 2,000 times (the same draw for both models), and the
  range covers the middle 95% of the changes (`compare.py`, as for 1.2.0).
- **Delays** are percentiles over every timed word of the eight sets together, as in 1.2.0's tables.
  Each set's percentile averaged over the sets gives 0.222 / 0.416 / 0.601 s for v3 and 0.215 /
  0.411 / 0.604 s for v4 (median / 90% / 99%, continuous use).
- **A second machine.** v4's 400 other clips per set and hard cases were captioned on a second
  machine (Ryzen 9 7900X, the same sherpa-onnx, model files and caption code). Its transcripts are
  identical to the 7800X3D's (3,200 of 3,200 everyday clips and 2,992 of 2,992 accent clips for v4,
  12,592 clips for v3), so only their word errors are used.
- **Words wrong by type** (substituted, missed and extra words, for every group in this table) are in
  [Detailed results](detailed-results.md#words-wrong-by-type).

![Caption delay percentiles in continuous use, v3 and v4](results/1.2.2/charts/latency.svg)

![CPU time per second of audio in four measurements, v3 and v4](results/1.2.2/charts/cpu.svg)

![Peak resident memory in four measurements, v3 and v4](results/1.2.2/charts/memory.svg)

### Known limitations of v4

All in continuous use unless noted:

- **Repeated words.** In 4 of 9,762 clips v4 printed a word four or more times in a row, more often
  than it was said: twice for a word said once ("sir sir sir sir sir sir sird" for the name Sigurd in
  LibriSpeech, "fall fall fall fall falls" in a Scottish accent clip) and twice one or two copies too
  many of a word said two or three times. v3 did it once ("yeah" 13 times for 3). With a fresh stream
  per clip neither model did it.
- **LibriSpeech test-other in `pipeline.py`** (132 clips, six pause patterns): 6.70% against 6.42%,
  worse in all six patterns. On the 400 ESB test-other clips it is 0.09 points worse (within chance), on
  400 others 0.19 better, and engine-only 6.7% against 6.9%.
- **Short sentences straight after a pause:** Common Voice's first two words after a pause show 17 ms
  later at the median (0.421 against 0.404 s), though fewer of them are wrong (18.0% against 19.0%).
- **Small changes within chance:** on the 400 other clips per set, AMI (+0.22) and Earnings-22 (+0.16)
  in continuous use; of the accent regions with at least 100 clips, England North (+0.43, 171 clips);
  live-stream talk in the hard cases (+0.21). The slowest 1% of words show 1 ms later.
- **Accents with a fresh stream** are about the same as with v3 (all clips 14.10% → 14.06%): as for v3,
  the accent gains come in continuous use, which is how the app runs.
- The **hard-case references** are the text two NVIDIA models agreed on, one of them the model that
  wrote v4's transcripts, which may favour v4 on that set.

### The goals for v4 and how it did

They were set on 27 October 2026, before its training:

| Goal | v4 | Met? |
|---|---|---|
| About 13.0% or fewer words wrong on the eight sets | 13.04% continuous, 12.89% fresh (v3: 13.31%, 13.18%) | **Yes**, to within 0.04 points |
| Keep the faster encoder's CPU savings | 0.073 CPU seconds per second of audio alone (v3 0.161); 7.2% of a core in real time (v3 17.7%) | **Yes** |
| Delay and memory no worse than v3 | median 6 ms sooner, 90% 3 ms sooner, 99% 1 ms later; 21 MB less memory | **Yes**, apart from the 1 ms |
| Reliable across pauses, accents and hard recordings | first two words after a pause 16.9% wrong (v3 17.4%); accents −0.51 points on average, no region worse beyond chance; hard cases −0.26 (within chance); no new words over noise | **Yes**, with the limitations above |
| Confirmed on clips never used to choose it | 400 other clips per set: −0.10 continuous (within chance), −0.26 fresh (beyond chance) | **Partly**: lower, but only the fresh-stream change is beyond chance |

The 1.2.0 targets that v3 missed:

- CPU at most 15% of one 7800X3D core: now **met** (7.2%).
- At most 12.5% words wrong on the eight sets: still not met (13.04% / 12.89%; 12.33% / 11.94% on the
  other clips).
- A median / 90% delay of at most 0.20 / 0.35 s in continuous use: still not met (0.204 / 0.403 s).

The comparison of v3 with v2 for 1.2.0 is in [`results/1.2.0/`](results/1.2.0/) and this page's
history.

## Against Live Captions (engine-only)

| Engine | WER test-clean | WER test-other | Median lag | p90 lag | CPU | RAM |
|---|---|---|---|---|---|---|
| April English (upstream Live Captions) | 8.1% | 17.9% | 0.42 s | 0.52–0.54 s | 0.21 | 895 MB |
| NowCaption 1.2.0 (speech model v3) | 2.7% | 6.9% | 0.15–0.23 s | 0.31–0.39 s | 0.15 | 307–311 MB |
| **NowCaption 1.2.2 (speech model v4)** | **2.7%** | **6.7%** | **0.13–0.21 s** | **0.29–0.37 s** | **0.06** | **291–296 MB** |

NowCaption makes about two-thirds fewer errors than April, shows words sooner and uses less than a
third of the CPU and a third of the memory. On test-clean v4 makes 1 more error than v3 (85 against
84 in 3,151 words); on test-other 4 fewer (159 against 163).

How it was run:

- **NowCaption** gets audio in 40 ms blocks as the app captures it, with 0.96 s of silence before
  each new stream as the app primes it (`--warmup-ms 960`).
- **April** is measured as upstream Live Captions by abb128 ships it: abb128/april-asr at commit
  `8b52f65` (the one Live Captions pins), built against ONNX Runtime 1.14.1 as in its Flatpak
  manifest, with the `april-english-dev-01110_en.april` model it downloads (`build-april.sh`
  reproduces this). It was fed 100 ms blocks; fed 100 ms blocks, NowCaption's 1.1.5 model had a
  median lag of 0.31–0.37 s.
- Like every engine here, April runs in sync mode on one thread; the Live Captions app itself runs
  April in its asynchronous real-time mode.

## Against other offline engines (streaming)

The 3,200 clips of the eight everyday test sets (described under
[Everyday speech](#everyday-speech-streaming) below), captioned in continuous use by each engine through `stream.py`, which also runs the engines other Linux caption apps use (its
docstring shows how each is run). Delays here are "shown" (on screen and lined up with the final
text), each set's median and 90% averaged over the sets; CPU is the whole process's.

| Engine | What it is | Words wrong | Shown: median / 90% | CPU (cores) | Peak memory |
|---|---|---|---|---|---|
| **NowCaption 1.2.2** (28 Oct) | This app; speech model v4, CC-BY-4.0 | **13.04%** | 0.21 / 0.41 s | **0.140** | 333 MB |
| NowCaption 1.2.0 (26 Oct) | Speech model v3 | 13.31% | 0.22 / 0.41 s | 0.191 | 348 MB |
| NowCaption 1.1.x (26 Oct) | Speech model v2 | 17.31% | 0.22 / 0.41 s | 0.187 | 319 MB |
| Moonshine Streaming Medium | Engine (MIT) | 13.64% | 0.91 / 1.47 s | 0.515 | 926 MB |
| Moonshine Streaming Small | Engine (MIT) | 15.23% | 0.80 / 1.22 s | 0.378 | 577 MB |
| Parakeet Realtime EOU 120M | Engine (NVIDIA Open Model License); no punctuation or capitals | 16.46% | 0.15 / 0.39 s | 0.228 | 309 MB |
| NowCaption 1.1.x (25 Oct) | Speech model v2 | 17.31% | 0.23 / 0.42 s | 0.240 | 314 MB |
| Vosk en-us 0.22 (large) | Engine (Apache 2.0) | 28.46% | 0.56 / 1.13 s | 0.349 | 7,296 MB |
| Vosk small-en-us 0.15 | Engine (Apache 2.0) | 31.53% | 0.24 / 0.48 s | 0.063 | 523 MB |
| April english-dev-01110 | LiveCaptions' engine and model | 32.37% | 0.29 / 0.43 s | 0.382 | 733 MB |

What the table shows:

- With 3,200 clips, differences under about 0.7 points between engines can be luck, so 1.2.2 and
  Moonshine Medium are about as accurate, and Moonshine shows words about four times later with more
  than three times the CPU.
- Vosk publishes 9.85% (small) and 5.69% (large) on LibriSpeech test-clean; here they make 10.3% and
  8.1% on LibriSpeech clean, and far more on everyday speech.

**Comparing dates.** Words wrong don't depend on the machine's load: NowCaption 1.1.x made 17.31% on
both 25 and 26 October. Delay and CPU do: on 25 October the engines ran side by side, and 1.1.x
measured 0.23 s and 0.240 cores; with only NowCaption's eight sets at once on the 26th, 0.22 s and
0.187 cores. So compare NowCaption 1.2.0's and 1.2.2's delay and CPU (both measured the second way)
with 1.1.x's from the 26th.

**Whisper** (faster-whisper small.en, INT8, 4 threads, LocalAgreement-2 with 1 s minimum chunks) ran
only the first 100 clips of each set: 20.59% words wrong, words shown 3.06 s after they end at the
median (90% within 9.95 s), 3.24 CPU cores and 1,190 MB. NowCaption 1.2.2 makes 13.26% on the same
clips (1.2.0: 13.43%, 1.1.x: 17.14%).

**Hard cases.** On the [hard cases](#hard-cases-streaming), measured on 25 October with 1.1.x,
Moonshine (6.6–7.1%) and Parakeet (8.6%) made fewer mistakes than NowCaption 1.1.x (12.6%);
NowCaption 1.2.0 makes 9.07% and 1.2.2 8.82% there (all clips together). The other engines weren't
measured again.

Every engine's per-set results: [`results/1.2.0/engines.md`](results/1.2.0/engines.md) and
`engines.json`.

## Everyday speech (streaming)

The [ESB](https://huggingface.co/datasets/hf-audio/esb-datasets-test-only-sorted) English test
sets, a fixed random sample of 400 clips from each (`get-esb.py`), joined into one session per set
with 2.0–2.1 s of silence between clips and fed in 40 ms blocks through the app's caption
pipeline on one thread (`stream.py`). Words are counted after the Whisper English normaliser, so
British and American spellings count as the same word. Words wrong:

![Words wrong per everyday test set in continuous use, v3 and v4](results/1.2.2/charts/accuracy-sets.svg)

| Test set | v3, continuous | **v4, continuous** | Change (95% range) | v3, fresh | **v4, fresh** | Change (95% range) |
|---|---|---|---|---|---|---|
| AMI (meetings) | 16.4% | **15.5%** | −0.90 (−1.74 to −0.06) | 16.5% | **15.2%** | −1.36 (−2.29 to −0.48) |
| Common Voice (cheap microphones, accents) | 17.5% | **17.5%** | +0.00 (−0.81 to +0.86) | 17.2% | **17.5%** | +0.36 (−0.48 to +1.20) |
| URGENT 2024 (noisy speech) | 22.1% | **21.5%** | −0.66 (−1.33 to −0.03) | 21.6% | **21.0%** | −0.62 (−1.26 to +0.03) |
| Earnings-22 (business calls, accents) | 16.8% | **16.3%** | −0.51 (−1.09 to +0.04) | 16.6% | **16.5%** | −0.07 (−0.62 to +0.46) |
| GigaSpeech (podcasts, YouTube) | 14.0% | **14.0%** | −0.01 (−0.47 to +0.48) | 13.6% | **13.6%** | +0.05 (−0.37 to +0.46) |
| VoxPopuli (speeches, accents) | 9.0% | **8.9%** | −0.06 (−0.32 to +0.22) | 9.2% | **8.9%** | −0.27 (−0.58 to +0.02) |
| LibriSpeech test-other | 7.3% | **7.4%** | +0.09 (−0.29 to +0.51) | 7.5% | **7.4%** | −0.11 (−0.49 to +0.28) |
| LibriSpeech test-clean | 3.4% | **3.3%** | −0.13 (−0.38 to +0.13) | 3.3% | **3.1%** | −0.24 (−0.46 to −0.01) |
| **Average** | **13.31%** | **13.04%** | **−0.27 (−0.47 to −0.07)** | **13.18%** | **12.89%** | **−0.28 (−0.49 to −0.08)** |

Continuous use is how the app runs: one stream, never reset. v4 is better beyond chance on average
in both modes, on AMI in both, on URGENT 2024 in continuous use and on LibriSpeech test-clean with a
fresh stream; no set is worse beyond chance.

400 other clips from each set (`get-esb.py --fresh`), never used to choose the model, give the same
picture with smaller gains: on average 12.43% → 12.33% in continuous use (−0.10, −0.30 to +0.11) and
12.19% → 11.94% fresh (−0.26, −0.47 to −0.06). Every set is in
[Detailed results](detailed-results.md#everyday-speech-400-other-clips-per-set). Full tables,
including the first words after a pause, are in [`results/1.2.2/`](results/1.2.2/) (`esb.md`,
`esb-fresh.md`).

## Accents (streaming)

2,992 clips in 20 regions, from Common Voice 22's accent tags (CC0), the Edinburgh International
Accents of English Corpus (CC-BY-SA-4.0), Google's British Isles recordings (OpenSLR 83,
CC-BY-SA-4.0) and CORAAL for African-American English (CC-BY-NC-SA-4.0), used only for testing.
v3 → v4, in continuous use unless noted:

- **Words wrong, all 2,992 clips:** 13.78% → 13.47%.
- **Words wrong, average of the 20 regions:** 0.51 points lower, beyond chance (−0.85 to −0.11); 14 regions are
  lower, and none is better or worse beyond chance on its own.
- **Delay:** words show 6 ms sooner at the median (0.242 against 0.248 s; 7 ms on the words both got
  right).
- **Fresh stream per clip:** about the same as with v3 (all clips: 14.10% → 14.06%).

Every region is in [Detailed results](detailed-results.md#accents-by-region).

## Hard cases (streaming)

370 clips of YouTube speech (YODAS2, Creative Commons videos), chosen where gaming talk, names,
numbers or casual live-stream talk are dense, captioned in continuous use like the everyday sets.
Their references are the text two NVIDIA models agreed on (Parakeet TDT 0.6B v2 and Canary-Qwen-2.5B,
with Whisper large-v3-turbo as a third check for most): one of them wrote v4's training transcripts,
which may favour v4 here. None of these videos were used for training. The set itself is not published.

| Kind | Clips | v3 | **v4** | Change (95% range) |
|---|---|---|---|---|
| Gaming (game titles, gameplay talk) | 100 | 8.8% | **8.2%** | −0.59 (−1.26 to +0.10) |
| Names (people, places, products) | 90 | 8.6% | **8.2%** | −0.42 (−1.07 to +0.20) |
| Numbers (prices, times, years, scores) | 90 | 10.2% | **10.0%** | −0.24 (−0.91 to +0.40) |
| Live streams (casual talk) | 90 | 8.8% | **9.0%** | +0.21 (−0.45 to +0.86) |
| **All 370 clips** | 370 | **9.07%** | **8.82%** | average of the kinds −0.26 (−0.59 to +0.07) |

## Noise and music

A check that the model doesn't invent words when nobody is speaking: 60 clips of MUSAN noise and 40 of
MUSAN instrumental music, 10 s each at a speech-like level, scored with a placeholder reference so that
every printed word counts. MUSAN is also what both models' training mixed in under speech, so these
are not unseen sounds.

| | Clips | v3: words printed | **v4: words printed** | Clips with any word (v3 / v4) |
|---|---|---|---|---|
| MUSAN noise, 10 s each | 60 | 0 | **0** | 0 / 0 |
| MUSAN instrumental music, 10 s each | 40 | 35 | **27** | 2 / 2 (0036.wav, 0039.wav) |

Both models printed words over music in the same two clips only.

## Continuous use (caption pipeline)

`pipeline.py`: the LibriSpeech clips joined by 2.0–2.1 s of digital silence, three random gap
patterns for test-clean and six for test-other (`--seed`), audio fed in 40 ms blocks:

| | Runs | WER | Mean lag | Median lag | p90 lag | CPU (recognition thread) |
|---|---|---|---|---|---|---|
| test-clean, v3 | 3 | 2.74% | 0.137 s | 0.162 s | 0.315 s | 0.174 |
| **test-clean, v4** | 3 | **2.54%** | 0.121 s | 0.147 s | 0.299 s | 0.073 |
| test-other, v3 | 6 | 6.42% | 0.186 s | 0.211 s | 0.380 s | 0.170 |
| **test-other, v4** | 6 | **6.70%** | 0.170 s | 0.195 s | 0.363 s | 0.072 |

WER varies by up to 0.9 points with the gap pattern alone. v4 makes fewer errors than v3 on
test-clean in all three patterns, and more on test-other in all six (by 4 to 16 of 2,369 words; see the
[known limitations](#known-limitations-of-v4)). The first two words after a pause are wrong
about twice as often as the rest (on the everyday sets, 16.9% against 9.8% with v4): the model has
heard nothing yet to go on.

## Real audio capture

`e2e.py` plays one clip from each speaker in real time into a private sink and captures it as the
app does. With v4, words showed 0.192 s (test-clean) and 0.226 s (test-other) after they ended at the
median (v3: 0.201 s and 0.240 s), using 0.093 core while a clip plays (v3: 0.195 and 0.191). In
v4's runs the worker's audio queue stayed empty and no audio was dropped.

The full table (p90 to p99, first words, timed words recognised correctly, CPU after each clip and
during digital silence, memory, audio blocks) and what the timing
includes are in [Detailed results](detailed-results.md#real-audio-capture).

## Where the time goes

The speech model is most of the work. With v4 it takes 57.8 / 57.5 ms of CPU per second of audio
(test-clean / test-other) against 155.6 / 154.8 ms with v3; punctuation and casing take about 11 ms.
One model step covers 160 ms of audio and takes 11.1 ms at the median with v4, so captions never
fall behind. Most of the caption delay comes from the model's design (its 160 ms steps), not from
compute time.

The stage-by-stage table, why v4's encoder is faster, why the app uses one thread and where the
caption delay comes from are in [Detailed results](detailed-results.md#where-the-time-goes).

## Improvements by version

| Version | Change | Measured effect |
|---|---|---|
| 1.0.9 | Audio reaches the model in 40 ms blocks instead of 100 ms | Median lag 0.31 → 0.23 s (test-clean, engine-only), same accuracy |
| 1.1.3 | sherpa-onnx's text leak worked around | Whole app +7.7 → +0.08 MB per minute of speech (sessions had reached 7.5 GB after 13 hours) |
| 1.1.4 | Finished transcript lines go to an unnamed temporary file; freed memory goes back to the system | Whole app after 17 min of speech 279 → 238 MB |
| 1.1.6 | NowCaption's own speech model | Everyday speech 15.0% → 13.7% words wrong, meetings 24.5% → 21.1%; slowest tenth of words 80 ms sooner |
| 1.1.6 | Background filter removed | It made clear speech worse when on (2.73% → 3.17%) and still missed most sung words |
| 1.1.7 | Punctuation runs a quarter less often | 15.6 → 11.7 ms of CPU per second of audio (test-clean), finished text identical |
| 1.2.0 | Speech model v3 | Everyday speech in continuous use 17.3% → 13.3% words wrong, meetings 25.8% → 16.4%; first words after a pause 28% → 17% wrong; words show 13 ms sooner (median) |
| 1.2.2 | Speech model v4 | Everyday speech in continuous use 13.3% → 13.0% words wrong, meetings 16.4% → 15.5%; speech model CPU 17.7% → 7.2% of a core; words show 6 ms sooner (median) |

## Why NowCaption works the way it does

Most of these choices were measured; the numbers are in
[Design choices](design.md#why-nowcaption-works-the-way-it-does):

- **The stream is never reset at pauses:** on 30 clips joined by 0.4 s gaps, resetting at every
  pause raised WER from 4.0% to 8.4%. Pauses only start a new caption line.
- **40 ms capture blocks:** smaller blocks reach the model sooner, down to 40 ms.
- **0.96 s of silence before a new stream:** without it, words that start on a stream's first
  sample showed 80 ms later with speech model v2.
- **Greedy search:** sherpa-onnx supports only greedy search for streaming NeMo transducers.
- **No music filter:** the filters that run live made clear speech worse or let most music through.
  Robustness to music has to come from the speech model.
- **Memory stays flat:** `tests/test_memory.py 30` fails above 1 MB per audio minute.

## How the model was chosen

NVIDIA's streaming FastConformer (80 ms lookahead, CC-BY-4.0) was chosen as the base after a screen
of several streaming engines, then fine-tuned into NowCaption's own speech model v2 in 1.1.6 and
trained further into v3 for 1.2.0. v4 learned from new machine transcripts, which replaced the old
machine labels wherever they were plausible for the clip's length (human transcripts were kept), and
was picked on a held-back dev slice; none of the test sets decided it. Only int8 is shipped: full
precision was no more accurate but showed words 20 ms later, with about 80% more CPU and 2.5 times
the memory, and int4 made more mistakes, beyond chance.

The whole story, with every run, rejected idea and number format, is in
[Design choices](design.md#how-the-model-was-chosen). The model cards
([v3](../MODEL-CARD-v3.md), [v4](../MODEL-CARD-v4.md)) have more on how each model was trained.

## How things are measured

In short: words wrong are counted after a text normaliser, so punctuation never changes the words;
delay is when a word first appears correctly minus when it ends in the audio; CPU is CPU seconds per
second of audio. The same model gives different numbers on different clips and in different modes,
so compare numbers only within one table. The details are in [How things are measured](methods.md).

## Running it

Install `huggingface_hub pyarrow soundfile soxr numpy sherpa-onnx jiwer whisper-normalizer
rapidfuzz` in a virtual environment. `word_times.py` also needs the
`sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8` model from the sherpa-onnx `asr-models` release.
For April, `build-april.sh` builds upstream april-asr with ONNX Runtime 1.14.1 and downloads
the model into `april/` (needs git, curl, cmake and a C compiler).

```sh
python get-data.py --set test-clean        # also: --set test-other, or no option for the 73-clip set
python word_times.py --data data/test-clean
python bench.py sherpa --model ../models/nowcaption-fastconformer-en-80ms-cc-by-v4 \
    --name nowcaption-v4 --threads 1 --warmup-ms 960 --data data/test-clean
./build-april.sh
APRIL_LIB=april/build/libaprilasr.so python bench.py april --model april/april-english-dev-01110_en.april \
    --name april-upstream --threads 1 --chunk-ms 100 --data data/test-clean   # as published
PYTHONPATH=../src python pipeline.py --data data/test-clean --seed 0 --stages
PYTHONPATH=../src python e2e.py --data data/test-clean     # needs pactl and paplay

# everyday speech: the eight ESB sets, continuous use and a fresh stream per clip
python get-esb.py                          # --fresh for the 400 other clips per set
for s in data/esb/*/; do python word_times.py --data $s; done
for s in data/esb/*/; do
  python stream.py app:../models/nowcaption-fastconformer-en-80ms-cc-by-v4 --data $s --name v4-cont
  python stream.py appreset:../models/nowcaption-fastconformer-en-80ms-cc-by-v4 --data $s --name v4-fresh
done                                       # the same with the v3 folder and --name v3-cont / v3-fresh
python compare.py --models v4 v3 --base v3
# other engines: stream.py moonshine:, april:, vosk: and whisper: (see stream.py's docstring)
```

**Where results go.** Results are written to `results/`:

- `pipeline-<data>-s<seed>.json` from `pipeline.py`;
- `e2e-v3-*.json` from `e2e.py` (scorer version 3);
- `stream/` from `stream.py`;
- the rest from `bench.py` (`*-dummy-*` from the one-speaker screen).

`results/1.2.2/` has `compare.py`'s tables for the 1.2.2 release (and `results/1.2.0/` for 1.2.0).

**Per-clip results** for 1.2.2 are attached to the GitHub release as
`nowcaption-1.2.2-benchmark-results.tar.xz`: every clip's word errors and word times, and what
NowCaption recognised for the sets whose licence allows passing on text from them (LibriSpeech, AMI,
Common Voice and VoxPopuli). Reference transcripts are left out, as some test sets' licences don't
allow passing them on.

**Older runs**, such as `e2e-test-*.json` from a first scorer that could credit a word to the wrong
clip, are kept for reference; earlier versions' results are in the git history.
