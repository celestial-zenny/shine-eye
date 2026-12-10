# ShineEye

AI shield against fake INEC portals and election impersonation scams, built for the
#AI4Elections Hackathon 2026 (Rise Networks with INEC, Google, Microsoft, Meta).
Team lead and sole developer: Zenny. Team: Nerissa (content/socials), Maryrose (writer),
Prince (designer).

## Hackathon facts that shape the work

- Judging: works and is new 25%, usefulness for elections 20%, privacy/security/responsible AI 20%,
  inclusion and accessibility 15%, scalability 15%, demo and docs 5%.
- A working prototype is required. Mockups alone are rejected.
- Build sprint Nov 28 to Dec 13, 2026. Demo day Dec 15 to 16 in Lagos.
- Submission needs: problem description, working prototype, technical notes, testing evidence
  with honest limitations, a privacy and safety note, and a 2-minute video.
- Microsoft Azure is required: the organisers said on a call that every team must use it, and
  they provide Azure credits. The credits are still pending, so the backend is prepared for Azure
  (`Dockerfile`, `infra/`, `docs/azure.md`) but not deployed yet.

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
- Voice notes are a core feature, not optional: every WhatsApp bot reply goes out as a voice
  note, then the same text. `SHINEEYE_BOT_REPLY` must keep defaulting to `voice+text` (`voice`
  and `text` exist only as operator overrides; text is still the fallback if speech fails).
  Speech runs locally with Meta MMS TTS (CC-BY-NC 4.0, no outside API) for en, pcm, ha, yo and
  ig (`facebook/mms-tts-ibo`), set by `about.voice` in translations.yaml; `VOICE_REQUIRED` in
  `bot/translations.py` makes `--check-translations` fail if any of these five loses its voice.
  Fulfulde and Efik/Ibibio are text-only while `english_backup` is on. No voice has been
  listened to by a native speaker yet.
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
  Pidgin, Yoruba and Igbo have no clips (MMS voice). Only add clips from speakers who agreed in
  writing.
- Azure readiness (not deployed; waiting for credits): one `Dockerfile` (Python 3.12, Chromium,
  ffmpeg, CPU CLIP; MMS packages only with `--build-arg INSTALL_VOICE=true`, no weights baked in)
  with roles from `docker/entrypoint.sh`: `bot`, `hunter` (runs `shineeye sync` every
  `SHINEEYE_SYNC_EVERY` s when Supabase secrets are set), `sync`, or any command. Working files on
  `/data`; `SHINEEYE_REFERENCES` / `SHINEEYE_VOICES_DIR` point at the image copies. `infra/main.bicep`:
  Container Apps (bot always on with public HTTPS and /health probes; hunter always on, no ingress,
  certstream-server-go sidecar on localhost; both exactly 1 replica), Azure Files share for /data,
  private Blob container `evidence` (not used yet; evidence still goes to Supabase Storage), Key Vault
  (RBAC, apps read secrets via a user-assigned identity), ACR Basic (no admin user), Log Analytics
  (30 days). Two passes: platform first, secrets into Key Vault, then `deployApps=true`. All names
  and the region are parameters; no secrets in the repo. The hunter is an app, not a job, because
  Container Apps jobs are for tasks that finish. Plans and costs for AI Vision OCR (screenshots of
  scam messages) and AI Speech (`en-NG` voices only; Azure has no TTS for ha/yo/ig/pcm) are in
  `docs/azure.md`.
- Tests run offline with local HTML fixtures; `--embedder thumbnail` avoids the 600 MB CLIP
  download in tests. CI runs Python 3.11 to 3.13.

Code map: `shineeye_hunter/scorer.py` (domain scoring), `stream.py` (certstream),
`db.py` (SQLite), `cli.py` (hunter CLI), `scan_cli.py` (scan and references commands),
`clone/` (capture, embedding, analysis), `campaigns/` (fingerprint, store, cluster),
`campaigns_cli.py` (campaigns commands), `bot/` (WhatsApp bot), `bot_cli.py` (bot command), `takedown/` (evidence packs),
`takedown_cli.py` (takedown command), `sync/` + `sync_cli.py` (Supabase sync), `dashboard/` (Next.js),
`Dockerfile` + `docker/entrypoint.sh` (container image), `infra/` (Azure Bicep), `docs/azure.md` (Azure guide).

## Open issues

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
  linked or mentioned there, so it stays unconfirmed (decide whether to drop it from the registry). Rate limit and duplicate-ID tracking are in memory
  (one worker only).
- Voice: MMS voices sound robotic with odd pronunciation (heard on a real English reply); the
  plan is recorded native-speaker clips for en, pcm, ha, yo and ig before the demo.
  Earlier note: no MMS model had been run on a real reply (huggingface.co is blocked in the build
  sandbox). Before the demo, render each of en/pcm/ha/yo/ig with `--voice-out` and have native
  speakers listen; for Igbo also check the log for "skips N unknown letters" (dotted vowels
  missing from the model's alphabet) and that tone-only word pairs are still understood.
- Takedown: no contact in `contacts.yaml` is verified yet; live RDAP/WHOIS lookups are untested
  (sandbox proxy blocks them; parsers tested on synthetic fixtures).

- Dashboard: live at https://dashboard-seven-xi-58.vercel.app (Vercel), reading Supabase project
  `shine-eye` (ref icpjoacrzfjwtedtzwjp, London, free plan: pauses after ~1 week idle, so wake it
  before the demo). Schema applied and matches the repo; security advisors clean. No data synced
  yet. WhatsApp button hidden until the bot has a number: no Meta test number yet (Zenny has no
  registered business). Hunter runs on Zenny's laptop against a self-hosted certstream-server-go
  in Docker (`--url ws://localhost:8080/domains-only`); the public calidog feed was silent. Sync mirrors the whole DB each run and never
  deletes old storage files. Pack PDFs (public) name the reviewer.

## Roadmap (in priority order)

1. Campaign grouping: fingerprint phishing kits (HTML structure, JS, favicon hash, hosting,
   registrar) and cluster sites run by the same operator. Done except hosting and registrar
   signals, which need WHOIS/IP lookups.
2. WhatsApp bot (WhatsApp Cloud API): forward a link or message, get a verdict in English,
   Pidgin, Hausa, Yoruba or Igbo. Includes a classifier for scam message text. Done; needs
   native-speaker review of translations and a live test against a Meta test number.
3. Takedown evidence packs: one PDF per confirmed fake with screenshots, WHOIS,
   kit fingerprint, and registrar, host and INEC contacts. Done; contacts in
   `takedown/data/contacts.yaml` are unverified and INEC's takedown contact is still missing.
4. Dashboard (Next.js on Vercel, Supabase Postgres): overview, campaign view, takedown
   status, and the official INEC links registry. Deployed (Vercel + Supabase); waiting for the
   first real sync. No threat map (hosting locations would need IP lookups).
5. Azure (required by the organisers; credits pending): deploy the bot and hunter to Azure
   Container Apps with `infra/main.bicep` following `docs/azure.md`, keeping Vercel and
   Supabase until we switch. Then, if time allows: AI Vision OCR so people can forward a
   screenshot of a scam message, and AI Speech `en-NG` as the English fallback voice (recorded
   clips first, MMS for the other languages).
6. Stretch only if everything above works: voice-note input, browser extension.
7. Before submission: run all historical fake sites through the full pipeline and record
   accuracy honestly.

## Working style

- Keep every change working and tested; add offline tests for new features.
- If a feature slips more than a day, cut it rather than ship it half-done.
- Prefer simple, explainable scoring the judges can follow in a 2-minute demo.
