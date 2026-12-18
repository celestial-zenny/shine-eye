# 5. Old-photo check

## Why
Old photos of violence, ballot snatching or burnt materials are reposted as "happening now".
If the bot can say "this picture was online in 2019", the post loses its force.

## What it does
When someone sends a picture, the bot checks it against a library of known election photos.
If it matches one first seen before this election, it replies with when and where it was
first seen. If there is no match, it says it found nothing, which does **not** mean the picture
is new.

## How it should work
- A library of known photos: perceptual hashes (for example `imagehash` pHash) with first-seen
  date, source URL and a one-line description. Only hashes are stored, never the pictures.
- The library is built from public fact-checks (Dubawa, Africa Check, FactCheckHub) that already
  traced an old photo. Store their URL as the source. Use only what their terms allow.
- Matching: Hamming distance on pHash. Pick the threshold from a test set of cropped,
  recompressed and screenshotted copies, and write the measured miss and false-match rates in the
  README.
- The sent picture is hashed in memory and thrown away, like screenshot reading
  (`bot/ocr.py`).
- No reverse image search on outside services unless the team agrees and the privacy notes are
  updated: it would send people's pictures to a third party.

## Files
- `shineeye_hunter/bot/photos.py` (new), `shineeye_hunter/bot/data/known_photos.json` (new).
- `bot/service.py` image branch, after OCR.
- `shineeye_hunter/photos_cli.py`: `shineeye photos add URL --date --source --note`.
- Replies in `translations.yaml`.

## Tests
- A cropped, resized and recompressed copy of a library photo matches.
- 100 unrelated photos produce no match (or the measured false-match rate is written down).
- Nothing of the sent picture is written to disk.

## Watch out for
- This is the hardest of the five. A false "this is old" about a real new event is harmful, so
  only say "matches a photo first seen on <date>" with the source link, and let people judge.
- Small library at first: say how many photos it holds.
