# Final verification (D4)

Run on 22 December 2026 between 00:55 and 01:15 WAT, on `main` at commit `63eb756` (after D2, #84), in
a Linux cloud container with Python 3.13 and Node 22. Every pull request also runs CI on GitHub
(tests on Python 3.11, 3.12 and 3.13, Docker builds, Bicep, gitleaks, pip-audit, npm audit, SBOM).

| Check | Command | Result |
| --- | --- | --- |
| Python tests | `python -m pytest -q` | 683 passed, 0 failed, 29 skipped (skipped: need ffmpeg, the CLIP model or a non-root database; see the next row and CI) |
| Database schema and access rules | `pytest tests/test_dashboard_schema.py`, run as a non-root user against a local PostgreSQL | 27 passed |
| Domain self-test | `python -m shineeye_hunter --test` | 22/22 passed |
| Azure infrastructure | `bicep build infra/main.bicep` and `bicep build-params infra/limited.bicepparam` (Bicep CLI 0.50.24) | both build |
| End-to-end demo, offline | `shineeye demo` | 22 domains, 8 flagged, 5 scanned, 1 campaign, 2 packs after human review; nothing left the machine |
| Evaluation | `python eval/run_eval.py` | ran; `eval/results.*` and `dashboard/lib/accuracy.json` unchanged |
| Evidence ledger | `shineeye ledger verify --db <demo database>` | 14 entries verify. After one entry's score was edited by hand, verify reported "payload edited" and exited with code 1 |
| Secrets, full git history | `gitleaks detect` (8.30.0) with `.gitleaks.toml` | no leaks found |
| Python dependencies | `pip-audit -r requirements.txt` (2.10.1) | no known vulnerabilities |
| Dashboard dependencies | `npm audit --omit=dev` in `dashboard/` | 0 vulnerabilities |
| Extension dependencies | `npm audit` in `extension/` | 0 vulnerabilities |
| Dashboard | `npm test`, `npm run typecheck`, `npm run build` | 48 passed; typecheck clean; build OK |
| Browser extension scorer | `node --test test/scorer.test.mjs` in `extension/` | 7 passed |
| Accessibility | axe-core 4 (WCAG 2.0, 2.1 and 2.2 A and AA rules) on `/tour`, `/accuracy` and `/week`, light and dark, 390 px wide | no violations |
| Markdown links | every relative link in the 41 tracked Markdown files | 50 links, 0 broken |
| Bot in every reply language | `shineeye bot --simulate "Pay N2,500 at inec-pvc-portal.example to collect your PVC" --no-scan --language <code>` | DANGEROUS in all seven: `en`, `pcm`, `ha`, `yo`, `ig`, `ff`, `efi` |

Found and fixed during the last day's checks: between midnight and 01:00 WAT, a screenshot's own date
chip was counted as a "changed detail", because the server runs on UTC (#82, with a regression test).

## Not verified here

- **Anything on the live Azure deployment.** Nothing merged on 21 and 22 December is deployed yet.
  Follow "Deploy everything merged on 21 December, in order" in `docs/HANDOVER.md`; each step has a
  check.
- **Against the real Supabase project.** The migrations were applied to a local PostgreSQL with
  Supabase's roles stubbed, not to the live project. The pages were checked with no data and with
  made-up rows from a local stand-in.
- **Screenshot reading against Azure Document Intelligence.** `--simulate-image` needs the key; the
  OCR code is tested with a fake reader only.
- **WhatsApp and Telegram end to end.** Neither is connected to a live number or bot account yet.
- **Docker image builds.** Not run here (no Docker); CI builds both images on every pull request.
- **`shineeye ledger verify` on the live hunter's database**, and signed checkpoints: the signing key
  doesn't exist yet (HANDOVER, deploy step 2).
- **Igala** has recorded voice clips but is not a reply language (`--language` has no `igl`), so it
  was not part of the language check.
- **A real screen reader.** Accessibility was checked with axe rules and keyboard tests only.
