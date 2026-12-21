# Handover: running ShineEye on your own

Written 18 December 2026, updated 22 December after the one-day build. Everything below works from the laptop (`~/shine-eye`, `.venv`
active) or from Azure Cloud Shell (https://shell.azure.com, already signed in). The longer
explanations are in `docs/azure.md` and the README; this page is the short version.

## Links

| What | Where |
|---|---|
| Dashboard on Azure (the URL to submit) | https://shineeye-dashboard.yellowbeach-bbd459ab.southafricanorth.azurecontainerapps.io |
| Dashboard copy on Vercel | https://shine-eye-ng.vercel.app |
| Repo (the other URL to submit) | https://github.com/celestial-zenny/shine-eye |
| Repo homepage (GitHub, About, the gear, Website) | https://shineeye-dashboard.yellowbeach-bbd459ab.southafricanorth.azurecontainerapps.io (it still shows the old Vercel URL until you change it) |
| Azure portal | https://portal.azure.com, resource group `rg-ai4elections-team-ShineEye` |
| Azure Cloud Shell | https://shell.azure.com |
| Supabase project | `shine-eye`, ref `icpjoacrzfjwtedtzwjp` |

From a phone: the dashboard shows new flags and whether the certificate feed is live. In the
Azure portal, open `shineeye-hunter` or `shineeye-bot`, then **Log stream** for logs and
**Revisions and replicas** to see whether it is Healthy.

## What runs where

- **shineeye-hunter** (Azure): reads new HTTPS certificates, scores each address against INEC's
  name, keeps the ones scoring 40 or more, and copies them to Supabase every 10 minutes.
- **shineeye-bot** (Azure): the WhatsApp and Telegram checker, and the "spot the fake" quiz. It
  answers once its WhatsApp secrets ("WhatsApp" below) or Telegram secrets (C4) are in Key Vault.
- **shineeye-dashboard** (Azure, plus the Vercel copy): the public page. It reads Supabase.
- **Supabase**: holds what the dashboard shows. The free plan pauses after a week without use;
  the keep-alive GitHub Action stops that.

## Your plan from 22 December to 8 January

Claude help ends on 22 December, so this page is written for doing everything alone. Work down this
list; each step links to its details.

| When | What | Where |
|---|---|---|
| 22 to 23 Dec | Make the keys and bots: ledger key, registry key, Telegram bot, WhatsApp test number | "Keys and channels first" below |
| 23 Dec | Run the Supabase migrations, then one deploy with everything on | "Deploy everything, in order" below |
| 23 Dec | Check each part works | the checks in the same section |
| 24 Dec to 6 Jan | Review flags every day, collect voice clips, practise the demo | "Every day" below |
| By 6 Jan | Fill in the runbook rota, sign the safety document | `docs/runbooks/election-week.md`, `docs/submission/SAFETY_AND_LIMITATIONS.md` |
| 7 Jan | Submit (deadline Fri 8 Jan) | "Submitting" below |
| 16 Jan | Presidential and National Assembly elections: run the election-week routine | `docs/runbooks/election-week.md` |
| 18 to 19 Jan | Live judging (virtual) | `docs/submission/demo-script.md` |

Words used in the commands: `$RG` is the resource group, `$KV` the Key Vault, `$ACR` the container
registry, `$OCR` the Document Intelligence account. "Start of every terminal session" below sets all
four. `<bot address>` is the bot's web address:
`az containerapp show -g "$RG" -n shineeye-bot --query properties.configuration.ingress.fqdn -o tsv`.

## Keys and channels first

Do these before the big deploy, so it switches everything on at once. Keys are typed with `read -rs`
(nothing shows on screen) and never go into chat, a file in the repo or a screenshot.

1. **Ledger signing key:** B1 steps 2 and 3. Commit the `.pub` file it writes.
2. **Official-list signing key:** C2 step 3. Commit `registry/keys` and the signed `registry.json`.
3. **Telegram bot:** C4 steps 1 and 2.
4. **WhatsApp test number:** "WhatsApp" below, steps 1 to 4.
5. **Screenshot reading:** "Screenshot reading (OCR)" steps 1 to 3 (make the free account, put its key
   in Key Vault).
6. Copy both `.key` files to a USB stick, then delete them from the laptop.

## WhatsApp: connect the Meta test number

Meta's test number can message 5 phones you add yourself, free. That is enough for the demo and for
judges you add by number.

1. developers.facebook.com, **My Apps**, the ShineEye app (create it with the WhatsApp "Connect with
   customers" use case if it isn't there), then **WhatsApp**, **API Setup**. Meta makes the test number
   for you. Write down the **Phone number ID** (not the phone number itself).
2. On the same page, **To**, **Manage phone number list**: add up to 5 numbers (yours, teammates',
   judges'). Each gets a WhatsApp code to confirm.
3. A token that doesn't expire: **business.facebook.com**, **Settings**, **Users**, **System users**,
   **Add** (admin), then **Add assets**, the ShineEye app, full control. **Generate new token**, pick the
   app, tick `whatsapp_business_messaging` and `whatsapp_business_management`. (The token on the API
   Setup page expires in about a day; use it only for a quick test.) The **App secret** is under
   **App settings**, **Basic**.
4. Put the four values in Key Vault. Paste each one when the prompt waits, then press Enter:

   ```bash
   read -rs T && az keyvault secret set --vault-name "$KV" -n whatsapp-access-token --value "$T" -o none; unset T
   read -rs T && az keyvault secret set --vault-name "$KV" -n whatsapp-phone-number-id --value "$T" -o none; unset T
   read -rs T && az keyvault secret set --vault-name "$KV" -n whatsapp-app-secret --value "$T" -o none; unset T
   az keyvault secret set --vault-name "$KV" -n whatsapp-verify-token --value "$(openssl rand -hex 16)" -o none
   ```
5. Deploy (next section), then in Meta: **WhatsApp**, **Configuration**, **Edit**. Callback URL
   `https://<bot address>/webhook`. Verify token: the value from
   `az keyvault secret show --vault-name "$KV" -n whatsapp-verify-token --query value -o tsv`.
   **Verify and save**, then under **Webhook fields** subscribe to **messages**.
6. Check: from one of the 5 phones, send the test number "hi", then a made-up scam such as
   "Pay N2,000 make dem release your PVC. Share to 5 groups". Expected: a voice note, then the text,
   "DANGEROUS: likely scam". Then add `whatsappNumber=<the test number, digits only>` to the deploy
   command so the dashboard shows the WhatsApp button.

## Deploy everything, in order

Run "Start of every terminal session" first. Each numbered step has a check; don't go on until it
passes.

1. **Supabase migrations.** Supabase, SQL editor. Paste and run each file in
   `dashboard/supabase/migrations/` dated `20261221…`, in name order (six files: public views, ledger
   checkpoints, review, check trends, trainer results, official cert alerts). Check: A3 step 1.
2. **Reviewers.** B2 steps 2 to 4 (add yourself as R1 and a second reviewer as R2, invite both, edit
   the Magic Link email).
3. **Build both images:**

   ```bash
   export TAG=$(git rev-parse --short HEAD)
   az acr build --registry "$ACR" --image shineeye:"$TAG" .
   az acr build --registry "$ACR" --image shineeye-dashboard:"$TAG" --build-arg SUPABASE_URL=https://icpjoacrzfjwtedtzwjp.supabase.co dashboard
   ```
4. **One deploy with everything on.** Drop any part you haven't set up yet: `signLedger=true` needs
   the ledger key, `enableTelegram=true` the Telegram secrets, `ocrAccountName` the OCR account,
   `whatsappNumber` the WhatsApp number.

   ```bash
   az deployment group create --resource-group "$RG" --name shineeye --template-file infra/main.bicep --parameters infra/limited.bicepparam --parameters location="$LOCATION" deployApps=true imageTag="$TAG" ocrAccountName="$OCR" signLedger=true enableTelegram=true telegramUsername=<bot username> whatsappNumber=<digits>
   ```
   Check: `az deployment group show -g "$RG" -n shineeye --query properties.provisioningState -o tsv`
   says `Succeeded`.
5. **Telegram webhook** (once): C4 step 4.
6. **WhatsApp webhook** (once): "WhatsApp" steps 5 and 6.
7. **Checks, one by one:**

   | Part | Check | Expected |
   |---|---|---|
   | Hunter | `az containerapp revision list -g "$RG" -n shineeye-hunter --query "[].properties.healthState" -o tsv` | `Healthy` |
   | Bot | `curl -s https://<bot address>/health` | `{"status":"ok"}` |
   | Bot safe mode | bot log stream (Azure portal, `shineeye-bot`, Log stream) | the line `SHINEEYE_LIVE_FETCH=0` |
   | Dashboard | open the Azure dashboard URL | masked addresses (`ine•••.org`), "Made-up example" in the letter boxes |
   | Ledger | `/verify` on the dashboard, 10 minutes after the deploy | a checkpoint with a time from the last hour |
   | Official list | `shineeye registry verify https://<dashboard>/registry.json` | `signature OK` |
   | Quiz | send `quiz` to the bot, or open `/learn` | 5 questions, a score at the end |
   | Link checker | `/check`, paste `inec-pvc-portal.xyz` | DANGEROUS or SUSPICIOUS, with reasons |
   | Screenshots | "Screenshot reading (OCR)" step 5 | the DANGEROUS reply shown there |
   | Review page | `/review`, signed out, then signed in | a sign-in form, then the flag list |

8. **GitHub settings** (once): A4 step 2 (private vulnerability reporting and Dependabot alerts).

## Every day until the elections

About 15 minutes:

1. Dashboard: does "Certificate feed" look live, and is "New addresses checked" going up?
2. `/review`: dismiss what isn't a fake; confirm what is, and ask the second reviewer to confirm it too.
   Never open a flagged site outside the page's warning, and never type into one.
3. `/verify`: is the newest checkpoint less than 6 hours old?
4. Slack and email from the organisers.

Once a week: `git pull`, then `python -m pytest -q` on the laptop, and `shineeye ledger verify` on a
copy of the hunter's database (Azure portal, Storage, the file share, download `shineeye_hits.db`).

## If something breaks

| What you see | Do this |
|---|---|
| Dashboard says the certificate feed is stopped, or "New addresses checked" stays at 0 | Hunter log (`az containerapp logs show -g "$RG" -n shineeye-hunter --container hunter --tail 50`). If it shows connection errors, check the certstream container's log the same way with `--container certstream`. Restart: `az containerapp revision restart -g "$RG" -n shineeye-hunter --revision $(az containerapp revision list -g "$RG" -n shineeye-hunter --query "[0].name" -o tsv)` |
| Dashboard shows "unavailable" | Supabase may have paused (free plan, a week without use). Supabase, the project, **Restore**. Then check the keep-alive workflow is green on GitHub, **Actions** |
| Sync fails (hunter log says `sync` and `401` or `403`) | The Supabase secret key changed or expired. Put the current one in Key Vault (`read -rs`, `az keyvault secret set ... -n supabase-service-role-key`), then restart the hunter as above |
| The bot doesn't answer on WhatsApp | Bot log. `401` from Meta: the token expired, make a system-user token ("WhatsApp" step 3) and put it in Key Vault, then restart the bot. Meta reports `403` on its webhook deliveries (the bot answers "bad signature"): the app secret in Key Vault is wrong. Nothing in the log at all: Meta's webhook isn't saved or isn't subscribed to **messages** ("WhatsApp" step 5) |
| Telegram says the webhook was rejected, or the bot ignores Telegram | Run C4 step 4 again. A `401` in the bot log means the webhook secret in Key Vault and the one Telegram has differ; running step 4 again sets them equal |
| Bot log shows "database is locked" | B4 step 1: `SHINEEYE_BOT_WAL=0` |
| CI fails on a pull request you didn't touch | Usually a Dependabot update. Close it; don't merge a major version (like Node 25 or `actions/checkout` 7) before 8 January |

## Submitting (7 January, deadline Fri 8 January)

1. `git pull`, `python -m pytest -q`, `shineeye demo`: all pass.
2. Check that the Azure dashboard opens, and that the bot answers on WhatsApp or Telegram.
3. Use the organisers' submission link when they send it. If it asks for a description, paste this:

   > ShineEye finds fake INEC websites soon after they go online and helps voters check a link before
   > they trust it. A hunter reads public certificate logs and scores every new address for INEC
   > lookalikes. Two different people must confirm a fake before any takedown evidence is made, and
   > every step is written to a hash-chained, signed ledger anyone can verify. Voters check links on
   > WhatsApp or Telegram and get a voice note in their language (7 Nigerian languages, recorded by
   > native speakers where we have them), or in the browser at /check, which sends nothing anywhere.
   > A "spot the fake" quiz trains voters, ad-hoc staff applicants, corps members and polling staff on
   > made-up examples. Nothing personal is stored, no unreviewed address is shown in public, and
   > nothing touches INEC's own systems. Built on Microsoft Azure (Container Apps, Container
   > Registry, Key Vault, Document Intelligence, Log Analytics).

   Repository: https://github.com/celestial-zenny/shine-eye
   Deployment: https://shineeye-dashboard.yellowbeach-bbd459ab.southafricanorth.azurecontainerapps.io
4. If they ask for a demo video, follow `docs/submission/demo-script.md`.

## Start of every terminal session

```bash
cd ~/shine-eye && source .venv/bin/activate && git pull origin main
```
```bash
export RG=rg-ai4elections-team-ShineEye LOCATION=southafricanorth
```
```bash
export ACR=$(az deployment group show -g "$RG" -n shineeye --query properties.outputs.registryName.value -o tsv)
```

```bash
export KV=$(az deployment group show -g "$RG" -n shineeye --query properties.outputs.keyVaultName.value -o tsv)
```
```bash
export OCR=$(az cognitiveservices account list -g "$RG" --query "[?kind=='FormRecognizer'].name | [0]" -o tsv)
```

`OCR` is empty until the Document Intelligence account exists (see "Screenshot reading" below).
If `az` says the token expired, run `az login` again.

## Reviewing flags

From any browser, phone included: `/review` on the dashboard (sign in with your email; set up in
"B2" below). A site is a confirmed fake only after **two different reviewers** confirm it; one
reviewer can reject it. Actions on the page are applied by the hunter's next sync (10 minutes).

From the laptop, the same rules: `shineeye takedown review 7 --confirm --reviewer R1`, and a second
person runs it with `--reviewer R2`. The terminal route for dismissing still works:

Load the Supabase key without it showing on screen (paste it, press Enter):

```bash
read -rs SUPABASE_SERVICE_ROLE_KEY && export SUPABASE_SERVICE_ROLE_KEY SUPABASE_URL=https://icpjoacrzfjwtedtzwjp.supabase.co
```
```bash
shineeye hits list --remote
```
```bash
shineeye hits dismiss --remote ineco2.example --reviewer R1 --note "why it is not a fake"
```

Look at each address before dismissing it. Open it only in a browser you don't mind, never
type anything into it. Waiting for review on 18 Dec: `inecnacional[.]org`,
`lotbigpen-inecr4you5[.]net[.]ph`, `www[.]inecsa[.]com[.]ph` and the `ineco2` address on the dashboard.

## Updating Azure after a change

```bash
export TAG=$(git rev-parse --short HEAD)
```
```bash
az acr build --registry "$ACR" --image shineeye:"$TAG" .
```
```bash
az acr build --registry "$ACR" --image shineeye-dashboard:"$TAG" --build-arg SUPABASE_URL=https://icpjoacrzfjwtedtzwjp.supabase.co dashboard
```
```bash
az deployment group create --resource-group "$RG" --name shineeye --template-file infra/main.bicep --parameters infra/limited.bicepparam --parameters location="$LOCATION" deployApps=true imageTag="$TAG" ocrAccountName="$OCR"
```

Screenshot reading is on by default (`enableOcr`). The bot reads its key and endpoint from Key
Vault, so do the "Screenshot reading" steps below once before the first deploy with it. To turn it
off for a deploy, add `enableOcr=false` and drop `ocrAccountName`.

Did a deploy finish?

```bash
az deployment group show -g "$RG" -n shineeye --query properties.provisioningState -o tsv
```

Is the hunter healthy?

```bash
az containerapp revision list -g "$RG" -n shineeye-hunter --query "[].{name:name,health:properties.healthState,active:properties.active}" -o table
```

Live logs (Ctrl+C to stop; run `stty sane` if the terminal stops showing what you type):

```bash
az containerapp logs show -g "$RG" -n shineeye-hunter --container hunter --follow
```

## Adding voice clips

Only from speakers who agreed in writing. To get the list of sentences for a language
(`yo`, `ig`, `pcm`, `ha`, `efi`, `igl`):

```bash
shineeye bot --clips-script yo
```

The speaker records each line on their phone. The files go in `voices/<language>/` with the names
the script gives. Strip the recording metadata, then check them with the bot's tests:

```bash
python -m pytest -q
```

Commit, push, and redeploy (the steps above). `voices/README.md` has the details.

## Still to do

The build plan for 21 December and the status of each item are in
[`docs/SPRINT_PLAN.md`](SPRINT_PLAN.md). The deploy steps for what was merged that day are added
below as each item lands.

## Deploy steps for what was merged on 21 December

Run these in order once everything is merged. Each step has a check.

### A2: official domains from one list

Nothing to configure: the new list ships in the image. After the next image build and deploy (see
"Updating Azure after a change" above), check the bot's answer from Cloud Shell or the laptop:

```bash
shineeye bot --simulate "https://pres.inecnigeria.org" --no-scan
```

Expected: `SAFE: official INEC link` and "INEC never charges to apply".

If you find `inecpres-app.com` named on an inecnigeria.org page, add it to
`shineeye_hunter/data/official_domains.yaml` with `kind: download`, that page as `source_url` and the
date, then run `python extension/build_rules.py` and `python -m pytest -q`. The English speaker can
record one new clip, `reasons_official_adhoc` (`shineeye bot --clips-script en` lists it).

### A3: judging-safe mode (nothing unreviewed in public, the bot opens nothing)

1. Apply the new migration in Supabase: SQL editor, paste the whole of
   `dashboard/supabase/migrations/20261221000000_public_views.sql`, Run. Check, in the same editor:

   ```sql
   set role anon; select domain, masked from public_domains limit 5; reset role;
   ```

   Expected: unreviewed addresses look like `ine•••.org` with `masked` = true. Then
   `set role anon; select count(*) from domains;` must fail with "permission denied".
2. Rebuild and redeploy the dashboard image (the `az acr build ... dashboard` and
   `az deployment group create` commands above). Check: the overview shows "Made-up example" in the
   letter boxes until a fake is confirmed, and the flagged list shows masked addresses.
3. The bot's `liveFetch` Bicep parameter defaults to `false`, so the next deploy turns live fetching
   off with no extra flag. Check in the bot's log stream for the line
   `SHINEEYE_LIVE_FETCH=0: no page is opened`.
4. On the laptop, `shineeye scan`, `shineeye takedown pack` and `shineeye campaigns enrich` now print
   a warning; add `--live` when you really mean to open a suspect site or look it up.
### A4: publish-ready repo (and the end of Phase A)

The full git history was scanned with gitleaks on 21 Dec 2026: **clean** (73 commits, every branch;
the only match was a public Azure role ID, allowlisted in `.gitleaks.toml`). CI job
`security / gitleaks` repeats the scan on every pull request.

1. Make the repo public: GitHub, the repo, **Settings**, **General**, scroll to **Danger Zone**,
   **Change repository visibility**, **Make public**. Before you click, open the **Actions** tab and
   check that the newest `security` run on `main` is green.
2. Turn on private vulnerability reporting: **Settings**, **Code security**, **Private vulnerability
   reporting**, **Enable** (SECURITY.md points people there). Turn on **Dependabot alerts** on the same
   page.
3. Set the repo homepage to the Azure dashboard: on the repo's front page, the gear next to
   **About**, **Website**:
   `https://shineeye-dashboard.yellowbeach-bbd459ab.southafricanorth.azurecontainerapps.io`, Save.
4. Redeploy so the pinned images are used (the commands in "Updating Azure after a change").
   The certstream sidecar is now pinned by digest; check it still starts:

   ```bash
   az containerapp logs show -g "$RG" -n shineeye-hunter --container certstream --tail 20
   ```

   Expected: log lines about connected CT logs, no "image pull" errors. (If the container is named
   differently, `az containerapp show -g "$RG" -n shineeye-hunter --query "properties.template.containers[].name"`
   lists the names.)

### B1: evidence ledger

The hunter now keeps a hash-chained ledger of every flag, review, pack and status change in its own
SQLite file. It works with no setup; these steps add the signatures.

1. Supabase SQL editor: run `dashboard/supabase/migrations/20261221010000_ledger_checkpoints.sql`.
2. On the laptop, make the signing key (it prints only the public key id):

   ```bash
   shineeye ledger keygen --private-out ~/shineeye-ledger.key
   ```

   This writes `ledger/keys/<key_id>.pub`. Commit that file (`git add ledger/keys && git commit -m
   "Ledger: public key" && git push`, or through a pull request).
3. Put the private key in Key Vault, then keep the laptop copy somewhere offline (a USB stick), not in
   the repo folder:

   ```bash
   export KV=$(az deployment group show -g "$RG" -n shineeye --query properties.outputs.keyVaultName.value -o tsv)
   ```
   ```bash
   az keyvault secret set --vault-name "$KV" --name shineeye-ledger-signing-key --file ~/shineeye-ledger.key --output none
   ```
4. Deploy with `signLedger=true` added to the `az deployment group create` line in "Updating Azure
   after a change". Check after the next sync (10 minutes) that the dashboard's `/verify` page shows a
   checkpoint.
5. The `ledger-anchor` workflow runs daily at 07:41 Lagos time with the `SUPABASE_URL` and
   `SUPABASE_ANON_KEY` repository secrets the keep-alive workflow already uses. To try it now:
   **Actions**, **ledger-anchor**, **Run workflow**. A new file appears in `ledger/checkpoints/`.
6. Reviewers: from now on pass `--reviewer R1` (or your name, which is turned into `R1` and kept only
   in `reviewers.local.json` next to the database). Keep that file private.

Rotating the key: run step 2 again with a new file name, commit the new `.pub`, replace the Key Vault
secret, redeploy. Keep the old `.pub` file: old checkpoints are checked with it.

### B2: review page with two-person confirmation

1. Supabase SQL editor: run `dashboard/supabase/migrations/20261221020000_review.sql`.
2. Add yourself as lead, and each reviewer (SQL editor; use your real emails, R-numbers in order):

   ```sql
   insert into reviewers (email, pseudonym, role) values ('lead-email-here', 'R1', 'lead');
   insert into reviewers (email, pseudonym, role) values ('second-reviewer-email', 'R2', 'reviewer');
   ```

   Use the same R-number a person already uses with `--reviewer` on the laptop.
3. Supabase, **Authentication**, **Users**, **Add user**, **Send invitation**, for each reviewer email.
   The page never creates accounts, so only invited people can get a sign-in code.
4. Supabase, **Authentication**, **Emails**, **Magic Link** template: add the line
   `Your ShineEye sign-in code: {{ .Token }}` and save. (The page asks for this code; it never
   uses the link.)
5. Deploy the dashboard and the hunter (the commands in "Updating Azure after a change").
6. Check: open `/review` signed out (a sign-in form, no data). Sign in, confirm a test site, wait for
   the hunter's sync, and see "1 of 2". `shineeye ledger verify` on the laptop's copy, or the hunter's
   log line `review page: R1 confirmed site #N (1 of 2)`.

Sites that one person confirmed before today go back to "1 of 2" the first time the new hunter opens
its database; sites already reported or taken down keep their status. The change is in the ledger.

### B4: election-week resilience

1. Deploy the bot as usual. Nothing else is needed: the bot's database gains two tables on start, and
   `botMaxQueue` (200) and `botNotice` (empty) have safe defaults.
   After the deploy, check the bot's log for "database is locked" or "disk I/O error". The bot's
   database is on the Azure file share, and WAL mode needs its shared-memory file to behave there. If
   either error shows, turn WAL off and restart:

   ```bash
   az containerapp update -g "$RG" -n shineeye-bot --set-env-vars SHINEEYE_BOT_WAL=0
   ```
2. Read `docs/runbooks/election-week.md` and fill in the rota names before the election week.
3. To put a line under every reply (only INEC's own news), add `botNotice="..."` to the deploy command,
   or for a quick change see the runbook's "The switches".
4. Optional, on the laptop: `python eval/load_test.py` (local process only, about 40 seconds) rewrites
   `eval/load_test.md`.

### B3: what people are checking

1. Supabase SQL editor: run `dashboard/supabase/migrations/20261221030000_check_trends.sql`.
2. Deploy the bot and the hunter as usual. The bot writes `trends.json` next to its database within a
   minute of the first check; the hunter's sync picks it up from `$SHINEEYE_BOT_DB`'s folder. Nothing
   to set.
3. Until the bot is on WhatsApp, `/trends` says there is nothing to show yet. Don't fill it with test
   data.
4. Optional: `python eval/privacy_metrics.py` rewrites `eval/privacy_metrics.md` (offline, seconds).

### C4: Telegram channel (optional, off by default)

1. On your phone, open Telegram, message @BotFather, send `/newbot`, and pick a username ending in `bot`.
   Keep the token it gives you out of chat and screenshots.
2. Put the two secrets in Key Vault (the token typed, never pasted into a file):

   ```bash
   read -rs TG_TOKEN
   az keyvault secret set --vault-name "$KV" -n shineeye-telegram-bot-token --value "$TG_TOKEN" -o none
   az keyvault secret set --vault-name "$KV" -n shineeye-telegram-webhook-secret --value "$(openssl rand -hex 32)" -o none
   unset TG_TOKEN
   ```
3. Deploy with `enableTelegram=true telegramUsername=<the bot username>` added to the usual deploy command.
4. Point Telegram at the bot (once). On the laptop:

   ```bash
   read -rs TELEGRAM_BOT_TOKEN && export TELEGRAM_BOT_TOKEN
   export TELEGRAM_WEBHOOK_SECRET=$(az keyvault secret show --vault-name "$KV" -n shineeye-telegram-webhook-secret --query value -o tsv)
   shineeye bot --set-telegram-webhook "https://$(az containerapp show -g "$RG" -n shineeye-bot --query properties.configuration.ingress.fqdn -o tsv)/telegram"
   unset TELEGRAM_BOT_TOKEN TELEGRAM_WEBHOOK_SECRET
   ```
5. Send the bot `/start`, then a fabricated scam message. You should get a voice note and a text reply.

### C1: "Spot the fake" trainer

1. Supabase SQL editor: run `dashboard/supabase/migrations/20261221040000_trainer_results.sql`.
2. Deploy the bot, the hunter and the dashboard as usual. Nothing to set: `quiz` works in the bot at once,
   `/learn` is a static page, and the sync publishes `trainer.json` when the bot has written one.
3. Try it: send `quiz` to the bot and answer five questions, or on the laptop
   `shineeye bot --simulate quiz --answers 1,2,2,1,2`.
4. For a workshop, print a kit: `shineeye trainer kit --audience corps_member --out corps-kit.pdf`.
5. To change a lesson: edit `shineeye_hunter/trainer/data/lessons.yaml`, run `shineeye trainer check`
   and `shineeye trainer export`, and commit both files. Keep every example made up, and never name a
   party or candidate.

### C5: check a link in the browser (`/check`)

1. Deploy the dashboard as usual. Nothing to set.
2. After any change to the scorer or the official list, run `python extension/build_rules.py`. It rewrites
   the extension's rules and copies the scorer into `dashboard/lib/linkcheck/`; the tests fail if you forget.

### C2: signed official list and the official-domain watch

1. Supabase SQL editor: run `dashboard/supabase/migrations/20261221050000_official_cert_alerts.sql`.
2. Deploy the hunter and the dashboard as usual. `/registry.json` is live at once (unsigned), and the
   hunter starts recording certificates for INEC names. Alerts show on `/review` after the next sync.
3. Sign the list, once, on the laptop. The private key stays on the laptop (or a USB stick), never in
   the repository or on Azure:

   ```bash
   shineeye registry keygen --private-out ~/shineeye-registry.key
   export SHINEEYE_REGISTRY_SIGNING_KEY=$(cat ~/shineeye-registry.key)
   shineeye registry sign
   unset SHINEEYE_REGISTRY_SIGNING_KEY
   git add registry/keys dashboard/public/registry.json dashboard/public/registry.json.sig
   git commit -m "Sign the official list"
   ```
   After every change to `official_domains.yaml`, run `shineeye registry build`, then sign again; CI
   fails until you do.
4. Check it: `shineeye registry verify https://<dashboard>/registry.json` should say "signature OK".
5. An alert on `/review` is not proof of anything. Look at it, and if a name or issuer looks wrong, email
   iccc@inec.gov.ng with the name and time. Never open or test the address.

### C3: lookalike watchlist and fewer false alarms

No migration and no new setting. The scorer changed, so all three places that score need the new
build: the hunter and bot image, the dashboard image (`/check`) and the browser extension.

1. Build both images and deploy as in "Updating Azure after a change".
2. Extension: `extension/rules.js` is already rebuilt in the repo. Reload it in the browser
   (`chrome://extensions`, the reload arrow), or zip `extension/` again for the store.
3. Check it on the laptop:

   ```bash
   shineeye --score inec.cr inec-news.com vaccinecentre-portal.xyz
   ```
   Expect `inec.cr` 30 (not flagged), `inec-news.com` 100 with a "watchlist" reason, and
   `vaccinecentre-portal.xyz` under 40.
4. See which lookalikes the hunter has already seen (reads the database only, looks nothing up):

   ```bash
   shineeye watchlist report --db /data/shineeye_hits.db
   ```
   On Azure, run it in the hunter's console (Azure portal, `shineeye-hunter`, Console). Each name it
   lists still needs a person to review it, like any other flag.

### Screenshot reading (OCR): unblocked on 21 December

The organisers registered `Microsoft.CognitiveServices` on our subscription (confirmed in Slack,
21 Dec, 13:19), so the bot can now read the text in screenshots people forward. Images are capped
at 4 MB, the free F0 tier's limit (WhatsApp allows 5 MB): a bigger picture is not sent to Azure,
and the bot answers as it does for a picture with no text. Nothing is stored: the bot holds the picture in memory, and asks Azure to
delete the picture and the result as soon as the text is read, instead of after 24 hours.

1. Check the provider (expect `Registered`):

   ```bash
   az provider show -n Microsoft.CognitiveServices --query registrationState -o tsv
   ```
2. Create the Document Intelligence account, free F0 tier, in our resource group. The name must be
   unused anywhere in Azure; the random part sees to that.

   ```bash
   export OCR=shineeye-ocr-$(openssl rand -hex 3)
   az cognitiveservices account create -g "$RG" -n "$OCR" -l "$LOCATION" --kind FormRecognizer --sku F0 --custom-domain "$OCR" --yes
   ```
   Only one F0 account is allowed per subscription. If it says one exists, use that one
   (`az cognitiveservices account list -g "$RG" -o table`), or use `--sku S0` (about $1.50 per
   1,000 pages) and pass `ocrSku=S0` to the deploy.
3. Put its key and endpoint in Key Vault. The key goes straight from Azure into the vault and is
   never shown on screen:

   ```bash
   az keyvault secret set --vault-name "$KV" -n shineeye-ocr-key -o none --value "$(az cognitiveservices account keys list -g "$RG" -n "$OCR" --query key1 -o tsv)"
   az keyvault secret set --vault-name "$KV" -n shineeye-ocr-endpoint -o none --value "$(az cognitiveservices account show -g "$RG" -n "$OCR" --query properties.endpoint -o tsv)"
   ```
4. Deploy with the usual command in "Updating Azure after a change" (no `enableOcr=false`; it
   passes `ocrAccountName="$OCR"`, so the template uses this account instead of making another).
5. Check it works, from the laptop, with the fabricated screenshot in the repo. Take the key from
   Key Vault into the shell without printing it:

   ```bash
   export AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT=$(az keyvault secret show --vault-name "$KV" -n shineeye-ocr-endpoint --query value -o tsv)
   export AZURE_DOCUMENT_INTELLIGENCE_KEY=$(az keyvault secret show --vault-name "$KV" -n shineeye-ocr-key --query value -o tsv)
   shineeye bot --simulate-image docs/examples/fabricated-scam-screenshot.png
   unset AZURE_DOCUMENT_INTELLIGENCE_KEY
   ```
   Expected reply (the text in the picture is made up and names only a `.example` address):

   ```
   *🛑 DANGEROUS: likely scam*
   • inec-pvc-verify[.]example looks like INEC but is not an official INEC website.
   • I can't find this in INEC's press releases ...
   ```
   Once WhatsApp or Telegram is connected, send the same picture to the live bot: the reply should
   be the same. The bot logs nothing about a picture it read; if reading fails, the log says
`screenshot not read:` and why (never the text).

### Phase A deploy order (kept for reference; use "Deploy everything, in order" above)

1. Supabase SQL editor: run `dashboard/supabase/migrations/20261221000000_public_views.sql` (A3).
2. Build both images and deploy (the four commands in "Updating Azure after a change"). `liveFetch`
   defaults to `false`, so the bot stops opening links with no extra flag (A3).
3. Check the bot log for `SHINEEYE_LIVE_FETCH=0`, and the dashboard for masked addresses (A3).
4. Make the repo public and set the homepage (A4, steps 1 to 3 above).

## Only Ekuma can do these

Do 2 and 4 first: the build work wires these keys in, and uses fakes until they exist.

- [ ] 1. Rotate the Supabase secret key (Supabase, Project Settings, API keys), then set the new one
  in Key Vault and restart the hunter (`docs/azure.md` 2.3 and 2.7).
- [ ] 2. Generate the ledger and registry signing keys on the laptop and put them in Key Vault with
  `read -rs`. Commit only the public keys.
- [x] 3. Make the repo public (done 21 Dec). Still to do: set the repo homepage to
  https://shineeye-dashboard.yellowbeach-bbd459ab.southafricanorth.azurecontainerapps.io
- [ ] 4. Create the Telegram bot with @BotFather, put the token and webhook secret in Key Vault,
  then set the webhook.
- [ ] 5. Keep trying the Meta business portfolio and test number. WhatsApp stays the main channel.
- [ ] 6. Ask in writing (Slack thread, comms@risenetworks.org, and the mentor from 22 Dec): is
  passive certificate-log monitoring of public data acceptable under the Track 4 rules? Is optional
  RDAP allowed? Keep the answers in `docs/submission/`. (`Microsoft.CognitiveServices` is
  done: registered, confirmed in Slack on 21 Dec at 13:19.)
- [ ] 7. Add reviewer emails in Supabase, and pick a second reviewer from the team for the
  two-person rule.
- [ ] 8. Review the waiting flags.
- [ ] 9. Collect the remaining voice clips, with written consent only, and have native speakers
  review the Hausa and Efik text and the trainer items.
- [ ] 10. Sign `docs/submission/SAFETY_AND_LIMITATIONS.md`.
- [ ] 11. Deploy everything merged on 21 Dec with the ordered list in this file.
- [ ] 12. Submit on 7 Jan (deadline Fri 8 Jan): repo URL and Azure dashboard URL.
- [ ] Record the demo video if the team reaches the final.
- [ ] Delete old branches on GitHub (Branches page, the bin icon) once their pull requests are merged.

## Rules the project keeps

- Defensive only: no persuasion, targeting or anything partisan.
- Never probe or test live INEC systems; the scanner never fills forms on suspect sites.
- No personal data from people who check links.
- Report real numbers only, with the known limits.
- A person reviews every flag before any takedown request.
- Keys never go in chat, in the repo or on screen: use `read -rs`.
