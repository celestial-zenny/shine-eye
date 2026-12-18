# Feature briefs

One page per feature, written so any developer or coding assistant can build it without
background. Build them one at a time, each on its own branch, in this order:

1. [Review page](01-review-page.md): dismiss flagged addresses in the browser.
2. [Weekly summary picture](02-weekly-summary.md): the week's numbers as a picture to share.
3. [Forwarding board](03-forwarding-board.md): which kinds of scam message people check most.
4. [Voter Q&A](04-voter-qa.md): answers to common voter questions, only from INEC's own pages.
5. [Old-photo check](05-old-photo-check.md): spot old pictures passed off as new.

## Before starting any of them

Read `docs/HANDOVER.md`, `docs/PROJECT_NOTES.md` and the README first. The rules that apply to
every feature:

- Defensive only. Nothing that persuades voters or takes a side.
- Never open, probe or test INEC's live systems (CVR portal, IReV). INEC's public website pages are
  fine to read.
- Store nothing that identifies a person: no phone numbers, no message text, no pictures.
  Hash anything that must be kept.
- Never overstate accuracy. Report real test numbers and known limits in the README.
- A person reviews every flagged site before any takedown request.
- No keys in code, chat or commits. Keys come from environment variables, entered with `read -rs`.
- Commits as `celestial-zenny` with no AI attribution lines. Merge with squash and an explicit
  commit message.

## Done means

- `python -m pytest -q` passes, and `npm test` and `npm run build` pass in `dashboard/`.
- New code has tests, including the privacy rules above.
- The README and `docs/azure.md` say what the feature does and what it can't do.
- It has been tried for real (in the browser, or with `shineeye bot --simulate`) and the result
  is written in the pull request.
