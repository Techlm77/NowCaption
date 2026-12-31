# Detailed results

The per-test detail behind the [benchmark summary](README.md): the same machine, versions and
clips as described there. How words wrong, delay and CPU are counted is in [How things are measured](methods.md).

- [Everyday speech: 400 other clips per set](#everyday-speech-400-other-clips-per-set)
- [Accents by region](#accents-by-region)
- [Words wrong by type](#words-wrong-by-type)
- [Real audio capture](#real-audio-capture)
- [Where the time goes](#where-the-time-goes)

## Everyday speech: 400 other clips per set

400 other clips from each [everyday set](README.md#everyday-speech-streaming) (`get-esb.py --fresh`),
never used to choose the model, give the same picture with smaller gains. Words wrong:

| Test set (400 other clips) | v3, continuous | **v4, continuous** | Change (95% range) | v3, fresh | **v4, fresh** | Change (95% range) |
|---|---|---|---|---|---|---|
| AMI (meetings) | 15.9% | **16.1%** | +0.22 (−0.68 to +1.11) | 14.8% | **14.2%** | −0.67 (−1.57 to +0.18) |
| Common Voice (cheap microphones, accents) | 15.9% | **15.7%** | −0.26 (−1.17 to +0.53) | 15.5% | **15.3%** | −0.21 (−0.93 to +0.49) |
| URGENT 2024 (noisy speech) | 20.3% | **19.8%** | −0.50 (−1.08 to +0.05) | 19.8% | **19.4%** | −0.41 (−0.99 to +0.15) |
| Earnings-22 (business calls, accents) | 15.7% | **15.9%** | +0.16 (−0.43 to +0.74) | 16.2% | **15.6%** | −0.56 (−1.25 to +0.05) |
| GigaSpeech (podcasts, YouTube) | 13.1% | **13.0%** | −0.09 (−0.54 to +0.35) | 13.0% | **12.9%** | −0.14 (−0.55 to +0.26) |
| VoxPopuli (speeches, accents) | 8.2% | **8.3%** | +0.05 (−0.23 to +0.36) | 8.1% | **8.1%** | −0.04 (−0.29 to +0.20) |
| LibriSpeech test-other | 7.1% | **6.9%** | −0.19 (−0.54 to +0.17) | 6.8% | **6.8%** | +0.00 (−0.32 to +0.32) |
| LibriSpeech test-clean | 3.1% | **2.9%** | −0.16 (−0.37 to +0.04) | 3.2% | **3.2%** | −0.01 (−0.16 to +0.15) |
| **Average** | **12.43%** | **12.33%** | **−0.10 (−0.30 to +0.11)** | **12.19%** | **11.94%** | **−0.26 (−0.47 to −0.06)** |

Full tables, including the first words after a pause, are in [`results/1.2.2/`](results/1.2.2/)
(`esb.md`, `esb-fresh.md`).

## Accents by region

2,992 clips in 20 regions, from Common Voice 22's accent tags (CC0), the Edinburgh International
Accents of English Corpus (CC-BY-SA-4.0), Google's British Isles recordings (OpenSLR 83,
CC-BY-SA-4.0) and CORAAL for African-American English (CC-BY-NC-SA-4.0), used only for testing
(`results/1.2.2/accents.md`; the script that builds this set is not in this repository yet).
Words wrong in continuous use, v3 → v4:

| Region | Clips | v3 | **v4** | Change (95% range) | |
|---|---|---|---|---|---|
| Africa | 159 | 23.0% | **22.8%** | −0.24 (−1.20 to +0.75) | within chance |
| Australia and New Zealand | 122 | 9.5% | **8.9%** | −0.55 (−1.77 to +0.62) | within chance |
| Canada | 102 | 7.6% | **7.3%** | −0.30 (−1.05 to +0.32) | within chance |
| England, Midlands | 44 | 6.2% | **6.2%** | +0.00 (−0.99 to +1.07) | within chance |
| England, North | 171 | 6.0% | **6.5%** | +0.43 (−0.17 to +1.05) | within chance |
| England, South | 300 | 10.4% | **9.8%** | −0.54 (−1.42 to +0.20) | within chance |
| India and South Asia | 300 | 17.7% | **16.9%** | −0.83 (−1.73 to +0.03) | within chance |
| Ireland | 106 | 20.2% | **20.2%** | −0.05 (−1.05 to +0.93) | within chance |
| Northern Ireland | 5 | 1.9% | **3.9%** | +1.92 (+0.00 to +5.66) | within chance |
| Other second-language English | 300 | 17.7% | **17.0%** | −0.71 (−1.66 to +0.18) | within chance |
| Scotland | 213 | 10.6% | **10.7%** | +0.13 (−0.62 to +0.90) | within chance |
| UK general | 300 | 13.0% | **13.0%** | −0.03 (−0.88 to +0.79) | within chance |
| US African-American English | 300 | 19.9% | **19.4%** | −0.50 (−1.35 to +0.36) | within chance |
| US Hispanic | 5 | 15.0% | **10.0%** | −5.00 (−9.30 to +0.00) | within chance |
| US Midwest | 35 | 14.2% | **14.2%** | +0.00 (−0.81 to +0.83) | within chance |
| US Northeast | 15 | 11.0% | **9.2%** | −1.84 (−4.57 to +0.00) | within chance |
| US South | 12 | 12.6% | **10.9%** | −1.68 (−4.50 to +0.00) | within chance |
| US West | 29 | 4.8% | **4.8%** | +0.00 (−0.78 to +0.84) | within chance |
| US general | 300 | 12.1% | **11.9%** | −0.26 (−0.97 to +0.45) | within chance |
| Wales | 174 | 7.1% | **6.9%** | −0.13 (−0.74 to +0.44) | within chance |
| **All 2,992 clips** | 2,992 | **13.78%** | **13.47%** | average of the regions −0.51 (−0.85 to −0.11) | |

The average of the 20 regions is 0.51 points lower, beyond chance (−0.85 to −0.11); 14 regions are
lower, and none is better or worse beyond chance on its own. Words show 6 ms sooner at the median
(0.242 against 0.248 s; 7 ms on the words both got right). With a fresh stream per clip the accent
set is about the same as with v3 (all clips: 14.10% → 14.06%).

## Words wrong by type

Words wrong split into substituted, missed and extra words (Whisper normaliser, every set pooled):

| | Words | Substituted | Deleted (missed) | Inserted (extra) | Words wrong |
|---|---|---|---|---|---|
| 8 everyday sets, continuous, v3 | 54,033 | 3,590 (6.64%) | 2,234 (4.13%) | 904 (1.67%) | 12.45% |
| 8 everyday sets, continuous, v4 | 54,033 | 3,535 (6.54%) | 2,194 (4.06%) | 879 (1.63%) | 12.23% |
| 8 everyday sets, fresh stream, v3 | 54,033 | 3,537 (6.55%) | 2,263 (4.19%) | 858 (1.59%) | 12.32% |
| 8 everyday sets, fresh stream, v4 | 54,033 | 3,520 (6.51%) | 2,161 (4.00%) | 851 (1.57%) | 12.09% |
| 400 other clips per set, continuous, v3 | 54,279 | 3,368 (6.20%) | 2,205 (4.06%) | 728 (1.34%) | 11.61% |
| 400 other clips per set, continuous, v4 | 54,279 | 3,378 (6.22%) | 2,123 (3.91%) | 741 (1.37%) | 11.50% |
| 400 other clips per set, fresh, v3 | 54,279 | 3,360 (6.19%) | 2,141 (3.94%) | 730 (1.34%) | 11.48% |
| 400 other clips per set, fresh, v4 | 54,279 | 3,294 (6.07%) | 2,102 (3.87%) | 720 (1.33%) | 11.27% |
| Accents, continuous, v3 | 37,310 | 3,101 (8.31%) | 1,618 (4.34%) | 421 (1.13%) | 13.78% |
| Accents, continuous, v4 | 37,310 | 3,062 (8.21%) | 1,550 (4.15%) | 412 (1.10%) | 13.47% |
| Hard cases, continuous, v3 | 13,610 | 723 (5.31%) | 335 (2.46%) | 177 (1.30%) | 9.07% |
| Hard cases, continuous, v4 | 13,610 | 704 (5.17%) | 315 (2.31%) | 182 (1.34%) | 8.82% |

## Real audio capture

Measured with `e2e.py` (scorer version 3): one clip from each speaker, played in real time into a
private sink with 3 s gaps, captured by GStreamer in 40 ms blocks as in the app, then recognised
and punctuated by the app's worker. v4's runs (29 October) went through a wrapper that also watched
the worker's audio queue; `e2e.py` itself is unchanged and stops a run on any dropped audio.

| | test-clean, v3 | **test-clean, v4** | test-other, v3 | **test-other, v4** |
|---|---|---|---|---|
| Median lag | 0.201 s | **0.192 s** | 0.240 s | **0.226 s** |
| p90 lag | 0.364 s | **0.353 s** | 0.402 s | **0.385 s** |
| p95 lag | not reported | **0.400 s** | not reported | **0.437 s** |
| p99 lag | 0.534 s | **0.491 s** | 0.588 s | **0.586 s** |
| First word of each clip: median / 90% lag | not reported | **0.320 / 0.471 s** | not reported | **0.356 / 0.586 s** |
| Timed words recognised correctly | 678 of 687 (98.7%) | **680 of 687 (99.0%)** | 574 of 598 (96.0%) | **579 of 598 (96.8%)** |
| CPU while a clip plays | 0.195 core | **0.093 core** | 0.191 core | **0.093 core** |
| CPU in the 3 s after each clip | 0.110 core | **0.048 core** | 0.108 core | **0.048 core** |
| CPU during digital silence | 0.008 core | **0.005 core** | 0.008 core | **0.005 core** |
| Peak memory | 353 MB | **336 MB** | 350 MB | **334 MB** |
| Audio blocks fed / most waiting at once / dropped | not recorded | **10,087 / 1 / 0 s** | not recorded | **8,415 / 1 / 0 s** |

What the timing includes:

- The clock starts just before `paplay` launches, so the player's start-up is included (the first
  audio reaches the app about 50 ms later), and it is not a hardware-synchronised audio clock.
- GTK drawing and the screen are not included.
- The scorer reads the worker's complete session trace, never credits a clip with words from the
  next one, and reports percentiles over the words recognised correctly.
- The trace adds some copying, so CPU and memory include that instrumentation.
- Capture failures, recognition errors and overload abort a run.

**The audio queue stayed empty.** The worker holds at most 50 blocks (2 s) of audio waiting to be
recognised and drops it all if more arrives, which the app reports as "Falling behind". In v4's runs
(18,502 blocks, 12.3 minutes of audio) a block never had to wait for another: every block was taken
before the next one came, and no audio was dropped. PipeWire hands GStreamer audio in 21.3 ms periods,
so blocks reach the worker 42.7 ms apart, now and then 32 ms (40.0 ms on average).

**The first word after a pause** shows 0.32 s (test-clean) and 0.36 s (test-other) after it ends at the
median, later than the other words, because the model holds it back until it has heard a little more.

## Where the time goes

Measured with `pipeline.py --stages` (seed 0) in continuous use. CPU time per second of audio,
test-clean / test-other:

| Stage (ms of CPU per second of audio) | v3 test-clean / test-other | **v4 test-clean / test-other** |
|---|---|---|
| speech model (decode_stream: encoder and greedy search) | 155.6 / 154.8 | **57.8 / 57.5** |
| punctuation and casing | 11.6 / 11.0 | **11.2 / 10.9** |
| reading the recognised text (get_result) | 2.4 / 1.7 | **2.2 / 1.6** |
| audio features (accept_waveform) | 1.1 / 1.1 | **1.1 / 1.1** |
| is_ready | 0.1 / 0.1 | **0.0 / 0.1** |
| new stream | 0.0 / 0.0 | **0.0 / 0.0** |
| everything else (Python) | 0.5 / 0.4 | **0.4 / 0.4** |

**Why v4's encoder is faster.** The speech model is still most of the work, but v4's encoder needs
58 ms of CPU per second of audio instead of 155. Its export keeps each layer's attention keys and
values instead of working them out again over the whole 5.6 s cache at every step, works out the
position-encoding projection once, and runs the pointwise convolutions as matrix multiplies, with the
same maths.

**Why one thread.** A second ONNX Runtime thread cuts a decode from 27 to 18 ms with v3 but costs
0.57 CPU seconds per second of audio instead of 0.17 (its threads keep spinning between decodes), so
the app uses one. Fed in real time for 10 minutes of continuous speech, one model step takes 11.1 ms
at the median and 13.4 ms at the slowest 1% with v4 (28.1 and 37.0 ms with v3): each covers 160 ms
of audio, so captions never fall behind.

**Model time and caption delay are different things.** The time from the end of a word to the
caption event is mostly the model's design, the same for v3 and v4:

- It decodes 160 ms of audio at a time and needs 110 ms past each step (its 80 ms lookahead plus
  audio features), which averages about 157 ms per word.
- The decode then takes about 11 ms with v4 (26 ms with v3), and the 40 ms capture blocks add 10 ms.
- Punctuation adds about 5 ms when it runs, PipeWire up to one 21 ms period, and the screen one or
  two frames.
- The worker queue and the hand-over to GTK take well under a millisecond.

So v4's faster encoder shows words 6–16 ms sooner at the median, depending on the test, while the
model's step size sets most of the delay.
