# Recorded voices

Real Nigerian voices for the WhatsApp bot's voice notes, one folder per
language: `en/`, `pcm/`, `ha/`, `yo/`, `ig/` (also `ff/`, `efi/`, `igl/`).

`igl/` (Igala) was recorded by a native speaker who translated the English
script aloud; there is no written Igala, so Igala text replies are in English
(`text_language: en` in translations.yaml). Not yet recorded:
`verdict_SAFE`, `reasons_fake_portal`, `reasons_chain_share`, `tips_NO_SIGNS`.

1. Make a recording script: `shineeye bot --clips-script ha` writes
   `recording-scripts/ha.md` (for the speaker) and `ha.csv`.
2. The speaker records one sentence per file on their phone and names each
   file exactly as the script says, e.g. `verdict_DANGEROUS.m4a`. Any audio
   format works (m4a, ogg, opus, mp3, wav, aac, amr, webm).
3. Put the files in this language's folder and run `shineeye bot --clips-check`.

A reply uses the recordings only when every sentence in it is recorded for
that language; otherwise it falls back to the model voice, then to text.
Clips are trimmed and loudness-normalised automatically.

Recordings are voice data: only add clips from speakers who agreed, in
writing, to their voice being used in ShineEye voice notes.
