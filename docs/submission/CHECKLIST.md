# Final verification (D4)

Run on 22 December 2026, 00:40 WAT, on branch `sprint/d3-handover` (main at `9740b05` plus this
pull request's changes). CI on this pull request repeats everything on GitHub.

| Check | Result |
| --- | --- |
| `python -m pytest -q` (Python 3.12 here; CI runs 3.11 to 3.13) | 653 passed, 0 failed, 56 skipped |
| `python -m shineeye_hunter --test` | 22/22 passed |
| `python eval/run_eval.py` | ran; results unchanged from main (`eval/results.*` identical) |
| `pytest tests/test_ledger.py` (chain, signatures, key rotation, tampering, git checkpoints) | 19 passed |
| Dashboard `npm test` | 36 passed |
| Dashboard `npm run typecheck` | passed |
| Dashboard `npm run build` | passed |
| `pip-audit -r requirements.txt` | no known vulnerabilities |
| Relative links in every Markdown file (README, CHANGELOG, docs/) | 0 broken |

Found and fixed during this check: the screenshot check counted the phone's own date chip as a
"changed detail" between midnight and 01:00 Nigerian time, because the server uses UTC. It now
treats both the UTC and the WAT date as "today" (`bot/statements.py`, with a regression test).

## Not verified here

- `shineeye demo` and the browser-based tests: the headless browser can't be downloaded in this
  environment. CI installs it and runs them on every pull request.
- gitleaks and `npm audit`: run by the `security` workflow on this pull request.
- `az bicep build` and the Docker builds: run by CI (`azure-infra`, `docker`, `dashboard-docker`).
- Anything on the live Azure deployment: today's merges are not deployed yet. Follow
  "Deploy everything, in order" in `docs/HANDOVER.md`, which has a check for every part.
- `shineeye ledger verify` against the live hunter database: do it after the deploy (HANDOVER,
  "Every day").
