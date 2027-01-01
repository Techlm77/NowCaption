# Languages

[Back to the README](../README.md), which lists all 30 languages.

## Downloading and choosing a language

1. Open **More options… → Languages** and press **Download** beside the language (about 120 MB each).
   English is built in.
2. Right-click the captions and choose it under **Language**. Up to 1.2.23, this was **Language
   spoken** in More options, then **Apply**.

Captions switch straight away, with no restart. Only that language's model is loaded, so NowCaption
stays as light as with English. It goes online only when you press **Download**, **Update** or
**Check for updates**.

## Notes on some languages

| Language | Needs | Notes |
|---|---|---|
| Chinese (Mandarin) | 1.2.6 or later | Simplified Chinese characters, in NowCaption's own Chinese font. NowCaption 1.2.40 or later can also write it in Traditional characters, as Taiwan or Hong Kong write it (軟體, 資訊), in its own Traditional font: **More options… → Captions → Write Chinese in** |
| Persian | 1.2.16 or later | Right-to-left captions, from the right |
| Hebrew | 1.2.16 or later | Right-to-left captions, from the right. A first version: about 1 word in 9 wrong on everyday speech, more on read speech |
| Arabic | 1.2.16 or later | Right-to-left captions, from the right; Modern Standard Arabic and everyday online speech, written without short-vowel marks |
| Japanese | 1.2.18 or later | Kanji and kana, in NowCaption's own Japanese font; written without spaces around numbers and English words since 1.2.19 (10月1日, Tシャツ) |
| Hindi | 1.2.27 or later | Devanagari, in NowCaption's own Devanagari font unless the font you pick has it; English words said in Hindi are written in Devanagari too |
| Vietnamese | 1.2.5 or later | Tone marks as Vietnamese writes them; capitals with two marks (Ỗ, Ễ) show both from 1.2.35 (earlier versions cut off the upper one) |

## What a language must pass

Every language must pass the same checks as English before it's released:

| Check | Limit |
|---|---|
| Everyday speech | Under 14 wrong words in 100 |
| Processor | Under a fifth of one CPU core |
| Memory | Under 380 MB |
| Download | Under 150 MB |

Since 29 December 2026 a new pack must also average under 25 wrong words in 100 on speech that people
transcribed (such as FLEURS and Common Voice), and a new version must never do worse there than the
one it replaces.

Each language is trained only from freely licensed speech (CC0, CC BY or Apache-2.0).

## Coming next

- **Being trained:** a new English model (v5), trained afresh from freely licensed speech only.
- **Planned after that, roughly in this order:** Catalan, Korean and Thai (Korean and Thai are checked
  by counting wrong characters, like Chinese).
- **To try after that:** Filipino, Norwegian (Bokmål), Cantonese, Malay, Serbian, Estonian, Latvian and
  Slovenian.
- **Waiting for more freely licensed recordings:** Welsh, Irish and Maltese. Recordings donated to
  [Mozilla Common Voice](https://commonvoice.mozilla.org/) help most.

The order can change, and asking for a language moves it up. Live status and the full plan:
[nowcaption.co.uk/languages](https://nowcaption.co.uk/languages/). Is your language missing?
[Ask for it on GitHub](https://github.com/Techlm77/NowCaption/issues/new?template=language-request.yml).

## Live translation (planned)

NowCaption will also show the captions in another language as they appear, so you can follow speech in
a language you don't understand without stopping to use a translator app
([asked for in #16](https://github.com/Techlm77/NowCaption/issues/16)). Like the captions, it will run
on your own computer, on the CPU, offline.

- **How it works:** each language gets two small translation models, one into English and one out of
  English. Every other pair goes through English: Japanese captions in German are Japanese → English →
  German. Each language is a separate download, like the speech languages.
- **First:** Japanese ↔ English and German ↔ English (so Japanese ↔ German too), as a preview. Then
  more languages, one at a time, each released as soon as it passes its checks.
- **Checks:** each direction must keep at least 90% of its teacher model's quality on FLEURS, make
  sense on real captions, translate a line in at most 50 ms on one CPU thread, and stay under 200 MB
  of memory and a 60 MB download.
- **Freely licensed:** the models learn from freely licensed caption text (YODAS, CC BY) and a freely
  licensed teacher model (Tencent's Hy-MT3, Apache-2.0). They will be CC BY 4.0, published on Hugging
  Face as `Techlm77/nowcaption-translator`.

Machine translation makes mistakes: names, jokes and words with several meanings can come out wrong,
and a wrong word in the captions carries over into the translation. The preview label stays until it
has been widely used.
