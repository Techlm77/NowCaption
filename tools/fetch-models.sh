#!/bin/sh
# Download, verify and unpack the speech and punctuation models into ./models
# (for running from a checkout). Safe to re-run: it repairs partial downloads and
# unpacks into a temporary folder first, so ./models never holds half a model.
set -eu
cd "$(dirname "$0")/.."
mkdir -p models .cache
fetch() {  # url sha256 folder
    f=".cache/$(basename "$1")"
    if [ -f "$f" ] && ! echo "$2  $f" | sha256sum -c - >/dev/null 2>&1; then
        echo "Cached $f is damaged; downloading it again."; rm -f "$f"
    fi
    if [ ! -f "$f" ]; then
        curl -fL --retry 3 -o "$f.part" "$1"
        mv "$f.part" "$f"
    fi
    echo "$2  $f" | sha256sum -c -
    tmp=$(mktemp -d models/.unpack.XXXXXX)
    tar xjf "$f" -C "$tmp"
    rm -rf "models/$3"
    mv "$tmp/$3" "models/$3"
    rm -rf "$tmp"
}
# Use a locally built archive (tools/export-model.py) if there is one, else the GitHub release.
asr=nowcaption-fastconformer-en-80ms-cc-by-v4
if [ -f "dist/$asr.tar.bz2" ]; then cp "dist/$asr.tar.bz2" .cache/; fi
fetch "https://github.com/Techlm77/NowCaption/releases/download/models-v4/$asr.tar.bz2" \
      caad3a84b9547a4ec4143b668cd1d17acf769ada00fa964d80781c124d1598ef "$asr"
fetch https://github.com/k2-fsa/sherpa-onnx/releases/download/punctuation-models/sherpa-onnx-online-punct-en-2024-08-06.tar.bz2 \
      9f5e5a72c7d2829635bd074fce92b6bbd5b78da8a52e7ad8ed1be933f366b99d sherpa-onnx-online-punct-en-2024-08-06
# The sound model (sound labels): optional, so without it (no download, or a damaged one) only sound
# labels are off, and an older copy in ./models stays.
# TODO: not on a GitHub release yet (uploaded once approved); until then only dist/'s copy, made by
# tools/export-sound-model.py, is found.
sound=nowcaption-sound-ced-tiny-v1
sound_sha=c5b1da63b5f3432310598cba93acccadffea2f82b23460c813f1d36423f14ac7
sound_url=https://github.com/Techlm77/NowCaption/releases/download/models-sound-v1/$sound.tar.bz2
if [ -f "dist/$sound.tar.bz2" ]; then cp "dist/$sound.tar.bz2" .cache/; fi
if [ ! -f ".cache/$sound.tar.bz2" ]; then
    if curl -fL --retry 3 -o ".cache/$sound.tar.bz2.part" "$sound_url"; then
        mv ".cache/$sound.tar.bz2.part" ".cache/$sound.tar.bz2"
    else
        rm -f ".cache/$sound.tar.bz2.part"
    fi
fi
if [ -f ".cache/$sound.tar.bz2" ] && echo "$sound_sha  .cache/$sound.tar.bz2" | sha256sum -c - >/dev/null 2>&1; then
    fetch "$sound_url" "$sound_sha" "$sound"
else
    echo "No sound model: sound labels stay off."
fi
echo "Models are in ./models"
