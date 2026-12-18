# ShineEye

AI shield against fake INEC portals and election impersonation scams, built for the
#AI4Elections Hackathon 2026 (Rise Networks with INEC, Google, Microsoft, Meta).
Team lead and sole developer: Zenny. Team: Nerissa (content/socials), Maryrose (writer),
Prince (designer).

## Handoff (2026-12-10, 21:40 WAT): read this first

**Deadline: Monday 14 Dec 2026, 12:00 noon WAT.** Submit the **repo URL plus an Azure deployment
URL**; where to submit is still to be announced by the organisers. The 2-minute video is only for
winners (Grand Finale, 19 Dec). Docs to submit: `docs/submission/` (four places marked TO FILL).

Waiting on:
- **Azure invite:** organisers said on 10 Dec that each team lead gets an invitation link to the
  hackathon's Azure "with necessary cloud resources"; on 11 Dec still "exercise a little patience".
  It is access to their Azure, not credits, and teams already hosted elsewhere must rehost there, so
  the submitted URL must be the Azure one (the dashboard Container App, `dashboardUrl`). If role
  assignments are not allowed, deploy with `infra/limited.bicepparam` (docs/azure.md 2.9); if
  `az acr build` is refused, use the GHCR images from `.github/workflows/images.yml` (2.10). Then fill
  the TO FILLs.
- **Supabase** (`shine-eye`, ref icpjoacrzfjwtedtzwjp): it had paused (free plan) and was restored on
  10 Dec. The keep-alive workflow (#20) is merged, and the repo secrets `SUPABASE_URL` and
  `SUPABASE_ANON_KEY` are set. Run it once by hand (Actions, keep-alive) to confirm. The last
  successful sync is still 22 Nov: Zenny must run `shineeye sync --allow-empty` with `SUPABASE_URL`
  and `SUPABASE_SERVICE_ROLE_KEY` exported in the same terminal, so the dashboard shows the
  confirmed official links.
- **Efik voice clips:** 6 must-have (tips_SAFE/SUSPICIOUS/DANGEROUS/NO_SIGNS, messages_footer,
  verdict_NO_SIGNS) plus 3 nice-to-have (reasons_unofficial_link, reasons_fake_portal,
  reasons_lookalike_domain, which needs translating from English). The list was sent to the speaker.
- **Meta WhatsApp test number:** not obtained yet, so the bot has never run live.
- **Dashboard data:** on 11 Dec Zenny loaded the official links by SQL (`sync_runs` id
  `manual-sql-2026-12-11`); flagged sites still need `shineeye sync` from the laptop.
- **Slack questions unanswered:** whether RDAP/WHOIS lookups are OK, and how to book the
  legal/data-protection mentor clinic. Answered: teams submit their own repo, no fork needed.

Zenny's laptop (Parrot, `~/shine-eye`, `.venv`):
- The hunter runs against self-hosted certstream-server-go in Docker
  (`--url ws://localhost:8080/domains-only`).
- Bot tests passed there: 22/22 self-test, English and Hausa recorded voice notes play, the Pidgin
  chain message is DANGEROUS, the CVR link is SAFE.
- The scanner deps (playwright, about 54 MB) were not installed: the café Wi-Fi was too slow.

How to work in this repo from a cloud session (learned the hard way):
- **GitHub:** the MCP GitHub tools are retired; use `gh api` REST. `gh` porcelain and the Actions
  secrets API are blocked.
- **PR descriptions:** the server appends an automated footer to every body written
  through the API. Zenny deletes it by hand. Merge with
  `gh api -X PUT .../pulls/N/merge -f merge_method=squash` and an explicit commit title and message,
  so no footer lands on `main`.
- **Git identity:** each fresh container resets it. Run `git config --local user.name
  celestial-zenny` and `git config --local user.email
  218161642+celestial-zenny@users.noreply.github.com`. Never add AI attribution.
- **The cloud environment `shine-eye`** allows learn.microsoft.com, prices.azure.com and
  inecnigeria.org.
- **Uploads:** voice zips Zenny sends land in the session's uploads folder. Unzip into the
  scratchpad, map names to `shineeye bot --clips-script <lang>` output, copy to `voices/<lang>/`, then
  run `--clips-check` and `--simulate ... --voice-out`.

## Hackathon facts that shape the work

- Judging: works and is new 25%, usefulness for elections 20%, privacy/security/responsible AI 20%,
  inclusion and accessibility 15%, scalability 15%, demo and docs 5%.
- A working prototype is required. Mockups alone are rejected.
- Build sprint Nov 28 to Dec 13, 2026. Submission deadline Mon 14 Dec 2026, 12:00 noon WAT.
  Grand Finale 19 Dec 2026.
- Submission needs: problem description, working prototype, technical notes, testing evidence
  with honest limitations, a privacy and safety note, and a 2-minute video.
- Microsoft Azure is required: the organisers said on a call that every team must use it, and
  they provide Azure credits. Deployed on 18 Dec 2026 to `rg-ai4elections-team-ShineEye`
  (South Africa North, Contributor only, `infra/limited.bicepparam`).

## Hard rules (never break these)

- Strictly defensive. Never build voter persuasion, microtargeting or anything partisan.
- Only public, synthetic or approved data. Never probe, scan or test live INEC systems.
  Reading INEC's public pages to make reference screenshots is fine.
- The scanner never submits forms, clicks or types on suspect sites. Any outgoing data
  request is answered inside the browser with an empty 204 so nothing reaches the site.
- Store no personal data from people who check links. Hash anything that must be kept.
- Never overstate accuracy. Report real test numbers and known limits.
- A human reviews flagged sites before any takedown request is sent.

## What exists now (main)

- `shineeye-hunter` / `python -m shineeye_hunter`: watches certstream for new certificate
  domains, scores each for INEC impersonation risk (brand match, homoglyphs/typos, election
  keywords, suspicious TLDs and free hosts, edit distance to official domains), saves hits of
  40+ to SQLite. `--test` scores known fakes and real domains (22/22 pass).
- `shineeye backfill` (`backfill.py`, 2026-12-14): asks crt.sh (public CT log index, only host contacted) for
  certificates with names containing ~26 narrow lookalike words (bare "inec" times out; empty answers count as failures), scores each name, saves 40+ hits with the
  cert's first log date as first_seen. `--dry-run`, `--days`, `--term`. Offline tests in `tests/test_backfill.py`.
- `shineeye scan <url>`: headless Chromium screenshot plus page text, images, favicons and
  form fields. clone_score 0 to 100 = up to 50 visual similarity (open_clip ViT-B-32) + up to
  30 INEC wording + 20 INEC logo/favicon + up to 15 for NIN/BVN/card/PIN/password fields.
  Combined with the domain score into a final risk score. Official INEC domains score 0.
- `shineeye references add <url> --name <name>`: saves a reference screenshot of a genuine
  INEC page into `references/`. Refuses non-INEC domains unless `--force`.
- `shineeye campaigns list` / `show <id>`: every scan stores a kit fingerprint (tag-only HTML
  structure, script/stylesheet hashes, Shodan-style mmh3 favicon hash, form fields and action
  paths, title) in the `fingerprints` table. Sites sharing a strong signal (favicon, script,
  or HTML structure 90%+ similar) are grouped into campaigns with a confidence score and the
  shared signals as reasons. Values also seen on official INEC pages are ignored.
  Hosting/registrar (2026-12-14, `campaigns/infra.py`, `infrastructure` table): `shineeye campaigns
  enrich` (manual; rdap.org/WHOIS/DNS, never the site) and every takedown pack save registrar, created
  date, name servers, IPs and network ranges. Weak signals only (same IP 20, name servers 15, registrar
  within 7 days 15, network 10): they add confidence/reasons, never link sites alone; free hosts and
  official INEC values ignored.
- `shineeye bot` (`shineeye_hunter/bot/`): FastAPI webhook for the WhatsApp Cloud API
  (verify-token handshake, X-Hub-Signature-256 check, 200 at once and reply from a background
  task). Per message: up to 3 links; official registry links (`bot/data/official_links.yaml`)
  are SAFE and never scanned; others get the domain score plus `scan` (cached by URL SHA-256
  for 6 h, only public-IP hosts). Text is scored by rules in `bot/data/scam_rules.yaml`
  (payment 40, personal_data 40, chain_share 30, cash_reward 25, unofficial_link 25,
  fake_portal 20, urgency 15; 30+ suspicious, 60+ dangerous) with phrases in en/pcm/ha/yo/ig.
  Verdict SAFE / SUSPICIOUS / DANGEROUS, or NO_SIGNS when nothing is found (never "safe" for
  an unknown link). Reply in the detected language with 2 reasons and a tip; templates in
  `bot/data/translations.yaml` (en, pcm, ha, yo, ig, plus rough ff Fulfulde and efi
  Efik/Ibibio drafts that also show the English verdict via `english_backup`). Sending
  `language` shows a menu, a language name pins replies to it (stored by sender hash),
  `auto` clears it. New languages are YAML-only. Stores no phone numbers or text: only HMAC-hashed sender IDs
  per day and verdict counts. `--simulate "msg"`, `--serve`, `--stats`, `--check-translations`.
  Credentials from env vars only (see README).
- `shineeye takedown` (`shineeye_hunter/takedown/`): `list` flagged sites, `review <id>
  --confirm|--reject --reviewer NAME`, `pack <id>` (refuses unconfirmed sites unless `--draft`,
  always refuses official INEC domains), `mark <id> reported|down`. A pack is PDF + pack.json +
  screenshot: summary and scoring reasons, fresh screenshot with SHA-256, RDAP/WHOIS
  registration (registrar, dates, abuse contacts; never registrant data), hosting IPs and
  network abuse contacts, kit fingerprint, campaign siblings, and where to report
  (`takedown/data/contacts.yaml`). PDF printed by Chromium from our own escaped HTML, JS off,
  all requests aborted. Nothing is sent automatically.
- `shineeye sync` (`shineeye_hunter/sync/`): mirrors hits, scanned sites, campaigns, takedown
  status and the official links registry from SQLite to Supabase (PostgREST + Storage, httpx).
  `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` from env only. Leaves out rejected sites and their
  domain, official domains, reviewer names and notes; URLs lose query/fragment and 7+ digit runs.
  Never reads bot tables. Uploads screenshots (plus 640x400 WebP thumbnails) and pack PDFs named by
  SHA-256 (a pack whose hash changed is skipped), upserts rows with a `sync_id`, then prunes older
  rows only if everything succeeded. Refuses an empty DB unless `--allow-empty`; `--dry-run --json`.
  `shineeye scan` now keeps `screenshots/<site id>.png` for it.
- `dashboard/`: Next.js 16 app for Vercel (root dir `dashboard`), Supabase schema in
  `dashboard/supabase/migrations/` (RLS: anon read-only, views `dashboard_counts` and
  `detections_daily` in Lagos time, public `evidence` bucket). Pages: overview, campaigns + detail,
  takedowns, official links. "Check a link on WhatsApp" wa.me button on every page
  (`SHINEEYE_WHATSAPP_NUMBER`), no web form. Server-rendered with 60 s ISR, anon key server-side
  only, suspect domains defanged and never linked, self-hosted Noto Sans, no analytics, strict CSP,
  plain `globals.css` with tokens for the designer. Never show anything about bot users.
  Design (2026-12-12 pass, see `dashboard/README.md` Design): the overview centrepiece is a letter-box
  "comb" of the newest flagged address under the real INEC address, one column per letter pair, forged
  letters in violet (`compareToOfficial` `pairs` in `lib/format.ts`), plus "How to tell a real INEC
  website" and "How ShineEye finds a fake" sections. SEO: per-page titles/descriptions, canonical,
  sitemap and robots from `SHINEEYE_SITE_URL` (Bicep `dashboardSiteUrl`), OG image, JSON-LD; no
  analytics; Noto Sans condensed headings, Atkinson Hyperlegible Mono for
  domains; violet (`--examiner`) only for examiner findings; guilloche strip under the header.
- Voice notes are a core feature, not optional: every WhatsApp bot reply goes out as a voice
  note, then the same text. `SHINEEYE_BOT_REPLY` must keep defaulting to `voice+text` (`voice`
  and `text` exist only as operator overrides; text is still the fallback if speech fails).
  Speech runs locally with Meta MMS TTS (CC-BY-NC 4.0, no outside API) for en, pcm, ha, yo and
  ig (`facebook/mms-tts-ibo`), set by `about.voice` in translations.yaml; `VOICE_REQUIRED` in
  `bot/translations.py` makes `--check-translations` fail if any of these five loses its voice.
  Fulfulde and Efik/Ibibio are text-only while `english_backup` is on. No MMS voice has been
  listened to by a native speaker yet. The recorded en/ha/efi clips were read by native speakers as
  written, with natural intonation, no errors flagged; docs call that "not a formal review" (2026-12-11).
- Recorded human voices come first (`ClipLibrary` in `bot/voice.py`): native speakers record each
  fixed reply sentence once into `voices/<lang>/<section>_<key>.<ext>` (any phone format).
  `shineeye bot --clips-script <lang>` writes the script (25 clips per language; templates with a
  {placeholder} are recorded from their generic `spoken` wording in translations.yaml), and
  `--clips-check` lists recorded, missing, too long or too quiet clips. A reply whose clips
  (`Translations.speech_clips`: verdict, up to 2 reasons, tip, footer) are all recorded is
  stitched with ffmpeg (trim, loudnorm, 0.3 s gaps) without loading any model; otherwise MMS
  speaks it, then text. Recorded so far (2026-12-10): English 25/25 and Hausa 25/25 (all their
  replies play as recorded voice notes); Efik/Ibibio 9/25 (verdicts SAFE/SUSPICIOUS/DANGEROUS, five
  reasons, rate_limited), but no tips or footer yet, so every Efik reply is still text only.
  Igala (`igl`, 2026-12-14): 21/25 clips (missing verdict_SAFE, reasons_fake_portal, reasons_chain_share,
  tips_NO_SIGNS), translated aloud by a native speaker who doesn't write Igala, consent given; the YAML
  block has only `about` with `text_language: en`, so text replies are English and `problems()` skips
  its missing lines. Igala is chosen from the language menu only (no detection markers).
  Pidgin, Yoruba and Igbo have no clips (MMS voice). Only add clips from speakers who agreed in
  writing.
- Azure (deployed 18 Dec 2026; WhatsApp not connected): one `Dockerfile` (Python 3.12, Chromium,
  ffmpeg, CPU CLIP; MMS packages only with `--build-arg INSTALL_VOICE=true`, no weights baked in)
  with roles from `docker/entrypoint.sh`: `bot`, `hunter` (runs `shineeye sync` every
  `SHINEEYE_SYNC_EVERY` s when Supabase secrets are set), `sync`, or any command. Working files on
  `/data`; `SHINEEYE_REFERENCES` / `SHINEEYE_VOICES_DIR` point at the image copies. `infra/main.bicep`:
  Container Apps (bot always on with public HTTPS and /health probes; hunter always on, no ingress,
  certstream-server-go sidecar on localhost; both exactly 1 replica), Azure Files share for /data,
  private Blob container `evidence` (not used yet; evidence still goes to Supabase Storage), Key Vault
  (RBAC, apps read secrets via a user-assigned identity), ACR Basic (no admin user), Log Analytics
  (30 days). Two passes: platform first, secrets into Key Vault, then `deployApps=true`.
  `deployDashboard=true` adds the dashboard as a third Container App (`dashboard/Dockerfile`, Next.js
  standalone only when `NEXT_OUTPUT=standalone` so Vercel is unaffected; `SUPABASE_URL` is a build arg
  for the CSP, the anon key is runtime only). `accessMode`: `keyVaultRbac` (default), `keyVaultPolicies`
  (Contributor only: KV access policies + ACR admin login, no role assignments; `infra/limited.bicepparam`)
  or `appSecrets` (no Key Vault; secure params into Container App secrets). `createRegistry=false` plus
  `backendImage`/`dashboardImage`/`externalRegistry*` pulls from GHCR (`images.yml` pushes on main; the
  repo is private, so a read:packages token is needed). The Docker images were never built in a cloud
  session (no Docker daemon); CI job `dashboard-docker` builds and smoke-tests the dashboard image. All names
  and the region are parameters; no secrets in the repo. The hunter is an app, not a job, because
  Container Apps jobs are for tasks that finish. Plans and costs for AI Vision OCR (screenshots of
  scam messages) and AI Speech (`en-NG` voices only; Azure has no TTS for ha/yo/ig/pcm) are in
  `docs/azure.md`.
- `shineeye demo` (`demo_cli.py`, `shineeye_hunter/demo/`): the whole pipeline offline in ~20 s on
  fabricated sites (`demo/sites/<host>/`, 2 kits + a visual clone + a fabricated reference page):
  synthetic cert feed (22 domains, 9 flagged) -> 5 offline scans -> 1 campaign -> 5 bot replies -> demo
  reviewer confirms 2 -> 2 packs (fabricated RDAP on RFC 5737 IPs), 3 unreviewed refused. Offline mode
  is `capture(..., offline_sites=DIR)`: every request is fulfilled from files (never `route.continue_`),
  Chromium gets `--host-resolver-rules=MAP * ~NOTFOUND`, and `no_network()` blocks Python inet sockets.
  `tests/test_demo.py` fails if a request is passed through. Output in `demo_out/` (gitignored).
- Browser extension (`extension/`, branch `feature/browser-extension`, 2026-12-14): Chromium MV3. `scorer.js`
  is a line-by-line port of `scorer.py` (own Levenshtein, rapidfuzz-style partial_ratio, punycode decoder);
  word lists in `rules.js`, generated by `python extension/build_rules.py`. `tests/test_extension.py`:
  rules.js up to date, manifest permissions (`webNavigation`, `storage`, `activeTab` only; no host
  permissions, CSP `connect-src 'none'`), exact score+reason parity with Python on eval/domains.csv +
  1,500 generated near-misses, and `node --test extension/test`. 60+ -> warning page before load
  (`warning.html`, "Open it anyway" kept in `storage.session`), 40-59 amber badge, official green ✓.
  Plain-language reasons via `explain()`. Address only, never the page. Checked in real Chromium
  (Playwright `channel: 'chromium'`; the headless shell can't load extensions). Not in the Web Store.
- Egress guard (`clone/egress.py`, 2026-12-11): `capture(public_only=True)` starts a threaded local
  HTTP/CONNECT proxy and launches Chromium with it (`--proxy-bypass-list=<-loopback>`, WebRTC UDP off).
  It resolves each host, refuses unless every address is public, connects to the checked address, and
  forces `Connection: close` upstream. Refusals land in `PageCapture.refused_connections` and scan notes;
  a refused final page raises CaptureError. `tests/test_egress.py` uses an "internal" server on 127.0.0.2.
- `eval/` (2026-12-11): frozen synthetic test sets committed before the first run (commit `00095e2`,
  `SHA256SUMS`, builders reproduce them byte for byte): 319 domains, 88 messages (non-English rows are
  unreviewed AI drafts). `python eval/run_eval.py` writes `results.md`/`results.json`. Results: domain
  score precision 98.7% recall 94.3% (misses 11/12 lookalikes without "inec", flags inec.cr/inec.gob.pa);
  bot verdict (scan off) precision 95.3% recall 91.1%, 2/43 false alarms (both "pay you back"); first
  run before negation handling was 89.1%, 5/43; then 4/43, 3/43, 2/43 after each text-rule fix. `negation.csv` (38 rows, frozen in `62e3c18` before the negation code): warnings
  flagged 4/21 old rules, 1/21 first run, 0/21 after a digit-comma fix made after seeing it; 3/17
  scams missed (yo/ig phrase gaps). `condemnation.csv` (40 rows, frozen in `289bda1` before the code):
  warnings flagged 11/22 -> 0/22, scams missed 7/18 -> 5/18 on the only run, no scam lost.
  `quoted.csv` (38 rows, frozen in `4db545a`): warnings flagged 11/22 -> 5/22; first run lost 1 scam
  (q027), fixed by the `self_offers` guard after seeing it (disclosed); scams missed 5/16 as before. Do not tune rules against this set; if rules change, rerun and commit the new results.
- Submission docs added 2026-12-11: `docs/submission/threat-model.md` (STRIDE, residual risks, privacy
  metrics), `MODEL_CARD.md`, `SAFETY_AND_LIMITATIONS.md` (signature line for Zenny to fill),
  `DATASHEET.md`, following the official templates (paraphrased; check against the template repo).
- Tests run offline with local HTML fixtures; `--embedder thumbnail` avoids the 600 MB CLIP
  download in tests. CI runs Python 3.11 to 3.13. In a cloud session, `pip install playwright` can
  pull a newer Playwright than the preinstalled browser; then browser tests silently skip. Export
  `SHINEEYE_CHROMIUM_PATH=/opt/pw-browsers/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell`.

Code map: `shineeye_hunter/scorer.py` (domain scoring), `stream.py` (certstream),
`db.py` (SQLite), `cli.py` (hunter CLI), `scan_cli.py` (scan and references commands),
`clone/` (capture, embedding, analysis), `campaigns/` (fingerprint, store, cluster),
`campaigns_cli.py` (campaigns commands), `bot/` (WhatsApp bot), `bot_cli.py` (bot command), `takedown/` (evidence packs),
`takedown_cli.py` (takedown command), `sync/` + `sync_cli.py` (Supabase sync), `demo/` + `demo_cli.py` (offline demo), `eval/` (evaluation), `dashboard/` (Next.js),
`Dockerfile` + `docker/entrypoint.sh` (container image), `infra/` (Azure Bicep), `docs/azure.md` (Azure guide).

- Screenshot checking (branch `feature/screenshot-ocr`, 2026-12-11): `bot/ocr.py` `DocumentReader` calls
  Azure AI Document Intelligence `prebuilt-read` (REST 2024-11-30; AI Vision Image Analysis 4.0 is
  deprecated and not in South Africa North), polls, then DELETEs the analyze result so Azure drops the
  picture at once. Key only sent to the configured host. `WhatsAppClient.download_media` (Graph media ID ->
  URL -> bytes, size-capped). `Bot.read_image` runs after the rate limit; caption + OCR text are checked as
  one message; failures fall back to the caption or the `unsupported` reply. Env
  `AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT`/`_KEY`; `shineeye bot --simulate-image FILE`; Bicep `enableOcr`,
  `ocrSku` (F0/S0). Tested only against fakes (`tests/test_ocr.py`); never run against the real service.
- Voice-note input (branch `feature/voice-input`, on top of screenshot-ocr, 2026-12-14): `bot/transcribe.py`
  `SpeechTranscriber` posts the OGG/Opus note to Azure AI Speech `transcriptions:transcribe`
  (api 2025-10-15, `enhancedMode` LLM Speech; locales en-NG/ha-NG/yo-NG/ig-NG as hints from a picked
  language, pcm auto). Max 2 MB. `Bot.transcribe` after the rate limit; the reply starts with
  `🎙️ “transcript”` (300 chars, domains defanged); the voice note speaks only the verdict. Env
  `AZURE_SPEECH_ENDPOINT`/`_KEY`; Bicep `enableTranscription`, `speechSku`. Tested only against fakes
  (`tests/test_transcribe.py`); real accuracy on Nigerian voice notes unmeasured.

## Open issues

- Security (from the threat model): SSRF fixed 2026-12-11 with `clone/egress.py`, a local proxy that
  is Chromium's only way out in `public_only` mode (default for the bot, `shineeye scan` and takedown
  packs; `--allow-private` for local fixture pages; `PageScanner(egress_allow=...)` in tests). Scans
  can run apart from the bot (2026-12-14): `shineeye scanner` (`scanner_service.py`, POST /scan, /health)
  and `RemoteScanner` in `bot/checker.py` when `SHINEEYE_SCANNER_URL` is set; Bicep `separateScanner`
  (on in main.bicepparam) adds `shineeye-scanner`, internal ingress, no secrets/volume, own AcrPull-only
  identity; skipped when the registry login is ACR admin (could push). Tests: `tests/test_scanner_service.py`.
  Also: scanning a tokenised link tells the scammer it was opened; pack PDFs name the reviewer publicly.
  Retention (2026-12-14): `bot_senders` hashes are folded into `bot_sender_counts` after
  30 days and `bot_language_choice` rows expire 90 days after last use (`BotStore.expire`).
- Text rules: negation is clause-scoped and looks back up to 6 words (`_negated` in `bot/classifier.py`,
  `negations`/`non_negating` in scam_rules.yaml); a sentence with an opener before a match and a
  condemning predicate after it is a warning (`_condemned`, `reported_requests` in the YAML); a negation
  right after an opener is a condition ("anybody who doesn't send BVN..." is a threat); a clause with a
  scam word then a reporting verb before a match describes a scam (`_described`, `described_scams`,
  "a fake link asking for a form fee"), unless the message points to "our agent" (`self_offers`).
  Still flagged: descriptions with no scam word before the request ("some people are going round
  asking voters to pay"), condemnation without an opener. Build a new held-out set before any further
  fix; do not tune against messages.csv, negation.csv, condemnation.csv or quoted.csv.

- Voices: Efik/Ibibio needs tips_SAFE/SUSPICIOUS/DANGEROUS/NO_SIGNS, messages_footer and
  verdict_NO_SIGNS recorded before any Efik reply can be a voice note (plus lookalike_domain,
  unofficial_link and fake_portal for common link replies). Pidgin, Yoruba and Igbo need speakers.

- `references/` now has inec_home, cvr_portal and irev, so the visual check runs. The CLIP
  thresholds in `clone/embedding.py` (0.78 unrelated, 0.95 same page) are still untested
  guesses. Calibrate against real clones and unrelated sites.
- gvly.xyz is only caught by a hardcoded known-bad list; clone detection should catch
  such domains on its own.
- Bot: all non-English templates and keywords are a first draft; a native speaker must
  review them, especially Fulfulde (ff) and Efik/Ibibio (efi), then set
  `english_backup: false`. Tiv and Kanuri need a speaker to write their blocks. Rule points and thresholds are tuned only on test examples;
  measure on approved real scam messages. Registry: inecnigeria.org, cvr.inecnigeria.org and
  inecelectionresults.ng confirmed 2026-11-27 (linked from INEC's homepage); inec.gov.ng is not
  linked or mentioned there, so it was dropped from the registry on 2026-12-11 (still in the scorer
  WHITELIST; the bot answers NO_SIGNS for it and never scans it). Rate limit and duplicate-ID tracking are in memory
  (one worker only).
- Voice: MMS voices sound robotic with odd pronunciation (heard on a real English reply); the
  plan is recorded native-speaker clips for en, pcm, ha, yo and ig before the demo.
  Earlier note: no MMS model had been run on a real reply (huggingface.co is blocked in the build
  sandbox). Before the demo, render each of en/pcm/ha/yo/ig with `--voice-out` and have native
  speakers listen; for Igbo also check the log for "skips N unknown letters" (dotted vowels
  missing from the model's alphabet) and that tone-only word pairs are still understood.
- Takedown: no contact in `contacts.yaml` is verified yet; live RDAP/WHOIS lookups are untested
  (sandbox proxy blocks them; parsers tested on synthetic fixtures).

- Dashboard: live at https://shine-eye-ng.vercel.app (Vercel project `shine-eye`, team klin-onchain; the old
  https://dashboard-seven-xi-58.vercel.app still works; set `SHINEEYE_SITE_URL` to the new one), reading Supabase project
  `shine-eye` (ref icpjoacrzfjwtedtzwjp, London, free plan: pauses after ~1 week idle, so wake it
  before the demo). Schema applied and matches the repo; security advisors clean. No data synced
  yet. WhatsApp button hidden until the bot has a number: no Meta test number yet (Zenny has no
  registered business). Hunter runs on Zenny's laptop against a self-hosted certstream-server-go
  in Docker (`--url ws://localhost:8080/domains-only`); the public calidog feed was silent. Sync mirrors the whole DB each run and never
  deletes old storage files. Pack PDFs (public) name the reviewer.

## Roadmap (in priority order)

1. Campaign grouping: fingerprint phishing kits (HTML structure, JS, favicon hash, hosting,
   registrar) and cluster sites run by the same operator. Done; hosting and registrar signals
   added 2026-12-14 (live lookups untested in the sandbox, like the pack lookups).
2. WhatsApp bot (WhatsApp Cloud API): forward a link or message, get a verdict in English,
   Pidgin, Hausa, Yoruba or Igbo. Includes a classifier for scam message text. Done; needs
   native-speaker review of translations and a live test against a Meta test number.
3. Takedown evidence packs: one PDF per confirmed fake with screenshots, WHOIS,
   kit fingerprint, and registrar, host and INEC contacts. Done; contacts in
   `takedown/data/contacts.yaml` are unverified and INEC's takedown contact is still missing.
4. Dashboard (Next.js on Vercel, Supabase Postgres): overview, campaign view, takedown
   status, and the official INEC links registry. Deployed (Vercel + Supabase); waiting for the
   first real sync. No threat map (hosting locations would need IP lookups).
5. Azure (required by the organisers; deployed 18 Dec 2026): the bot, hunter and dashboard run on Azure
   Container Apps (`infra/main.bicep`, `docs/azure.md`); Vercel and Supabase stay. Still to do:
   connect a WhatsApp number. Then, if time allows: AI Vision OCR so people can forward a
   screenshot of a scam message, and AI Speech `en-NG` as the English fallback voice (recorded
   clips first, MMS for the other languages).
6. Stretch only if everything above works: voice-note input (branch `feature/voice-input`), browser
   extension (branch `feature/browser-extension`). Both built 2026-12-14, not merged.
7. Before submission: run all historical fake sites through the full pipeline and record
   accuracy honestly. Synthetic evaluation done (`eval/`); real data still needed.

## Working style

- Keep every change working and tested; add offline tests for new features.
- If a feature slips more than a day, cut it rather than ship it half-done.
- Prefer simple, explainable scoring the judges can follow in a 2-minute demo.
