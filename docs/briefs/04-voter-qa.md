# 4. Voter Q&A in local languages

## Why
People ask the same few questions before every election: where to collect a PVC, how to check
registration, what to bring on election day. Wrong answers spread on WhatsApp. The bot can answer,
but only with what INEC itself has published.

## What it does
- The bot recognises a short list of common questions (about 10 to start), in English, Pidgin,
  Hausa, Yoruba and Igbo.
- It answers with a short text taken from an INEC public page, plus the link to that page.
- For anything it doesn't recognise, it says it doesn't know and links to INEC's official contact
  page. It never makes up an answer.

## How it should work
- A file `shineeye_hunter/bot/data/voter_qa.yaml`. Each entry: `id`, example questions per language,
  the answer per language, the INEC source URL, and the date the source was read.
- Answers are written by a person from the INEC page, not generated. Translations are done by
  the same speakers who did the voice clips, and marked untranslated until then (as
  `about.untranslated` works in `translations.yaml`).
- Matching: word overlap, the same approach as `bot/statements.py` `topic_score`. Only answer
  above a clear threshold; otherwise "I don't know".
- Only check a question after the scam checks find nothing. A scam message that asks a question
  still gets the scam verdict.
- A command `shineeye qa check` that reads each source page and warns if it changed or
  disappeared, so answers don't go stale. Only INEC's public website, never the CVR portal or
  IReV.

## Files
- `shineeye_hunter/bot/qa.py` (new), `bot/checker.py` or `bot/service.py` to call it.
- `shineeye_hunter/bot/data/voter_qa.yaml` (new), `translations.yaml` for the "don't know" reply.
- `shineeye_hunter/qa_cli.py` (new), routed in `cli.py`.

## Tests
- Each example question gets its own answer; questions that are close but different get
  "I don't know".
- Every answer has a source URL on an INEC domain from `shineeye_hunter/data/official_domains.yaml`.
- A scam message with a question in it still gets the scam verdict.

## Watch out for
- Dates and places change every election. Each answer shows "from INEC's page, read on <date>".
- No polling-unit lookup: that needs INEC's live systems.
