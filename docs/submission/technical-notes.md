# Technical notes

## Architecture

```
 Certificate Transparency logs ──▶ certstream feed ──▶ Hunter ──▶ SQLite (flagged domains)
                                                                     │
 Suspect URL ──▶ Scanner (headless Chromium, no clicks) ──▶ clone score + kit fingerprint
                                                                     │
                          Campaign grouping ◀──────────────────────────┤
                          Human review ──▶ Takedown evidence pack (PDF) │
                                                                     ▼
                                          shineeye sync ──▶ Supabase ──▶ Public dashboard (Next.js)

 WhatsApp user ──▶ Meta WhatsApp Cloud API ──▶ Bot webhook (FastAPI)
                                                 ├─ official links registry ──▶ SAFE
                                                 ├─ domain score + page scan (links)
                                                 ├─ scam-message rules (text, 5 languages)
                                                 └─ reply: voice note (recorded clips / MMS) + text
```

One Python package (`shineeye_hunter`) holds every backend part. One Docker image runs any of them.

## Components

### Domain scoring (`scorer.py`)
- **Score:** 0–100, the sum of explainable signals: the INEC brand in the name (+40), homoglyphs and typos
  such as `1nec` or Cyrillic `і` (+35), election keywords (+10 each, up to 30), cheap TLDs and free
  hosting (+15), edit distance to the official domains (+20 to +35), and an official domain copied into
  a foreign host (+25).
- **Flagging:** a score of 40 or more is flagged. Official INEC domains always score 0.

### Page scanning (`clone/`)
- **Capture:** headless Chromium takes a screenshot plus the page text, images, favicons and form fields.
- **Clone score (0–100):**
  - up to 50 for visual similarity to the real INEC pages (open_clip ViT-B-32 image embeddings),
  - up to 30 for INEC wording,
  - 20 for an INEC logo or favicon,
  - up to 15 for fields asking for BVN, NIN, card numbers, PINs or passwords.
- **Final risk:** 100 × (1 − (1 − domain/100)(1 − clone/100)), so either signal alone can raise the risk.
- **Safety:** the scanner never clicks, types or submits. Every outgoing request from the page is
  answered inside the browser with an empty 204, so nothing reaches the scam site.

### Campaigns (`campaigns/`)
- **Kit fingerprint, per scanned page:** the tag-only HTML structure, script and stylesheet hashes, a
  Shodan-style favicon hash, form fields and form targets.
- **Grouping:** sites sharing a strong signal (same favicon, same script, or HTML structure 90%+
  similar) are grouped into a campaign, with a confidence score and the shared signals listed as reasons.
- **Ignored:** anything also found on real INEC pages, because every clone copies those.

### WhatsApp bot (`bot/`)
- **Webhook:** a FastAPI webhook for the Meta WhatsApp Cloud API. It checks the `X-Hub-Signature-256`
  signature, answers within the time limit, and replies from a background task.
- **Per message:** up to 3 links. Links on the official registry are SAFE and are never scanned. Other
  links get the domain score and a cached page scan (6 hours, public IP addresses only).
- **Message text rules:**
  - payment 40, personal data 40, chain sharing 30, cash reward 25, unofficial link 25, fake portal
    20, urgency 15,
  - phrases in English, Pidgin, Hausa, Yoruba and Igbo,
  - 30+ is SUSPICIOUS and 60+ is DANGEROUS.
- **Replies:** in the detected language, as a voice note first, then text.
- **Voices:**
  - Recorded native-speaker clips come first: English and Hausa have all 25 sentences recorded, Efik/Ibibio 9.
    The speakers read the drafted sentences as written, with natural delivery; that was not a formal
    review of the wording.
  - Otherwise Meta's MMS text-to-speech runs locally (no outside API).
  - If speech fails, the reply is text only.

### Takedown evidence packs (`takedown/`)
- **Gate:** packs are only built for sites a named team member has confirmed as fake.
- **Contents:** a PDF, `pack.json` and the screenshot, with the scoring reasons, a fresh screenshot with its
  SHA-256, registration and hosting details from public records (abuse contacts only, never registrant
  personal data), the kit fingerprint, campaign siblings and where to report.
- **Sending:** nothing is sent automatically.

### Dashboard (`dashboard/`)
- **App:** Next.js on Vercel, reading Supabase Postgres with a read-only public key (row-level security).
- **Pages:** overview with a detections chart, campaigns, takedowns, official INEC links.
- **Delivery:** server-rendered and cached for 60 seconds, working without JavaScript. Fonts are
  self-hosted, there are no analytics, and a strict Content-Security-Policy applies.
- **Data:** `shineeye sync` mirrors flagged domains, sites, campaigns and takedown status from SQLite.
  It never reads the bot's tables, and it strips query strings and long numbers from URLs.

## Microsoft Azure

The backend is packaged for **Azure Container Apps** and described as code in `infra/main.bicep`.
Microsoft's compiler checks the template in CI.

| Azure service | Role in ShineEye |
| --- | --- |
| Container Apps | Runs the WhatsApp bot (always on, public HTTPS, health probes), the hunter (always on, no public access, with its certificate feed as a sidecar) and the dashboard |
| Container Registry | Stores the ShineEye image (one image, several roles) |
| Azure Files and Blob Storage | Working data (SQLite, screenshots, packs) and a private evidence container |
| Key Vault | Every secret (WhatsApp, Supabase, hashing salt), read by the apps through a managed identity |
| Log Analytics | Operational logs, kept 30 days, with no phone numbers or message text |

Step-by-step deployment, costs and the planned Azure AI features (Vision OCR for screenshots of scam
messages, AI Speech `en-NG` voices) are in [`docs/azure.md`](../azure.md).

**Deployment status:** deployed on 18 December 2026 to the hackathon's Azure resource group in
South Africa North, with Contributor rights only (`infra/limited.bicepparam`, see `docs/azure.md`
section 2.9). The dashboard is at https://shineeye-dashboard.yellowbeach-bbd459ab.southafricanorth.azurecontainerapps.io. The hunter
watches new certificates and syncs to Supabase every 10 minutes. The bot is deployed, but WhatsApp
is not connected because we have no Meta number yet, so it is still tested only on simulated
webhooks (see [testing](testing.md)). Screenshot reading is switched on in the Azure deployment
(Azure AI Document Intelligence, free F0 tier; `Microsoft.CognitiveServices` was registered on
21 December), and runs once its account and key are in place (`docs/HANDOVER.md`). Images are
capped at 4 MB, read in memory, and deleted from Azure right after reading; nothing is stored.
Voice-note transcription is built but switched off. The Vercel copy of the dashboard stays up.

## Running it

```bash
pip install -r requirements-dev.txt -r requirements-clone.txt && playwright install chromium
```
```bash
shineeye demo                              # whole pipeline, offline, on fabricated sites (about 20 s)
```
```bash
shineeye-hunter --test                     # 22 known fake and real domains
```
```bash
python eval/run_eval.py                    # accuracy on the frozen synthetic test sets
```
```bash
shineeye bot --simulate "Send your BVN to inec-pvc-verify.xyz"
```
```bash
pytest
```

The same commands run inside the Docker image (`docker build -t shineeye .`).
