# How things are measured

How the [benchmark](README.md) counts words wrong, delay and CPU, and why the same model can give
different numbers in different tables. How to run the tests yourself is in
[Running it](README.md#running-it).

## Words wrong (WER)

- In `bench.py`, `pipeline.py` and `e2e.py`, **WER** is word error rate after lower-casing and
  removing punctuation ("mr" counts as "mister"; digits are not expanded).
- `stream.py` and `compare.py` use the Whisper English normaliser instead (as the Open ASR
  Leaderboard does), which also treats British and American spellings and written numbers as the
  same word.
- Punctuation never changes the words.
- **Substitutions, deletions and insertions** come from the same alignment as the word error rate
  (jiwer, after the Whisper normaliser), pooled over the sets.

## Delay (lag)

- In `bench.py`, `pipeline.py` and `e2e.py`, **lag** is when a word first appeared correctly,
  including compute time, minus when the word ends in the audio.
- `stream.py` reports both that ("first") and when the word stopped changing ("settled", its final
  form); NowCaption never rewrites a word, so the two are the same for it.
- Word end times come from offline Parakeet TDT 0.6B v2 timestamps (`word_times.py`), used only
  where that model heard the word correctly.
- Changes in lag are compared on the words both models got right.
- **Delay percentiles** in `stream.py`'s tables are taken over every timed word of the sets together
  ("pooled", as in `compare.py` and the benchmark page); the engine comparison averages each set's
  percentile over the sets instead. Both are given where they differ. Changes in delay are compared
  on the words both models got right.

## CPU

**CPU** is CPU seconds per second of audio. In `bench.py` it includes 1.5 s of silence after each
clip; in `pipeline.py` it is the recognition thread's CPU time; in `stream.py` the whole process's.

## Machines

Word errors don't depend on the machine or its load: the 7800X3D and a Ryzen 9 7900X with the same
sherpa-onnx, model files and caption code produced identical transcripts on 18,784 clips (v3 and
v4). Delay, CPU and memory do, so they come only from the 7800X3D, with one job per physical core
and nothing else heavy running; `results/1.2.2/performance` has the temperature and load log of
v4's runs.

## Why the tables differ

The same model gives different numbers on different clips and in different modes. Compare numbers
only within one table.

- **Different clips.** The LibriSpeech tables use the 160 and 132 clips of `get-data.py`, the
  everyday tables 400 other LibriSpeech clips from ESB.
- **Different modes.** A fresh stream per clip avoids the words lost after pauses, so v2 makes 13.5%
  errors fresh and 17.3% in continuous use on the same clips.
- **Different normalisers.** The two normalisers count some words differently.
- **Different scoring.** 1.1.6 reported 13.7% for v2 on the same 400 ESB clips per set, scored by the
  training scripts with 1 s of silence before each clip and no caption pipeline; `stream.py` gives
  13.51% for v2 fresh, through the app's own pipeline.
