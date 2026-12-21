# ShineEye on Microsoft Azure

The hackathon requires Azure. The organisers said on 11 Dec 2026 that teams get access to the
hackathon's own Azure (not credits on their own subscription), that the submitted deployment URL must
come from it, and that solutions already hosted elsewhere must be redeployed there. This guide covers:

1. What runs where, now and after the switch
2. Deploying step by step once the credits arrive
3. Running and checking it
4. Privacy and safety on Azure
5. Monthly cost
6. More Azure AI: screenshot checks (Document Intelligence, built) and a better English voice (AI Speech, planned)

Supabase (dashboard data) keeps running unchanged. The Azure deployment runs the WhatsApp bot,
the hunter and, with `deployDashboard=true`, the public dashboard; its URL is the one to submit.
The Vercel copy of the dashboard can stay up as a backup.

## 1. What runs where

| Part | Today | On Azure |
| --- | --- | --- |
| WhatsApp bot (FastAPI webhook) | Not running publicly | Container App `shineeye-bot`, always on, public HTTPS |
| Hunter (certstream watcher) | A team laptop + Docker (before 18 Dec) | Container App `shineeye-hunter`, always on, no public access, with its own certstream feed as a sidecar |
| Sync to the dashboard | By hand on the laptop | Inside the hunter, every 10 minutes |
| Page scans for the bot | Inside the bot | Container App `shineeye-scanner` (`separateScanner`, on in `main.bicepparam`): internal-only HTTPS, no secrets, no Key Vault, no data volume, its own pull-only identity. The bot sends it `POST /scan` |
| Scans, takedown packs | Laptop | Same image, run on demand with `az containerapp exec` |
| Working files (SQLite, screenshots, packs) | Laptop disk | Azure Files share mounted at `/data` |
| Secrets | Shell variables | Key Vault, read by the apps through a managed identity |
| Logs | Terminal | Log Analytics (30 days) |
| Container images | none | Azure Container Registry (Basic), or GitHub Container Registry when Azure can't build images (2.10) |
| Evidence files (screenshots, PDFs) | Supabase Storage | Supabase Storage for now; a private Blob container `evidence` is created ready for a later move |
| Dashboard | Vercel + Supabase | Container App `shineeye-dashboard`, public HTTPS, reading the same Supabase with the anon key; Vercel stays as a backup |

**Why the hunter is an app, not a job.** Microsoft's Container Apps docs say: "Apps are
services that run continuously", while jobs "start manually, on a schedule, or in response to
events" and stop when finished. The hunter never finishes: it listens to a live feed. So it
runs as an always-on container app with no ingress. A scheduled job that restarts it every
hour would miss certificates during each restart.

**Why scans run in their own app.** A scan opens a page a stranger sent us in a real browser. If
a Chromium bug ever let that page run code, it should land somewhere with nothing to steal. The
`shineeye-scanner` app holds no secret and no data volume, can't be reached from the internet, and
its identity may only pull images. The bot reaches it at its internal address (`SHINEEYE_SCANNER_URL`,
set by Bicep). ACR's admin password could push images, so in `keyVaultPolicies` or `appSecrets` mode
with ACR the scanner is skipped and the bot scans in-process as before; with GHCR images
(2.10, a read-only token) it still runs separately.

**Why sync runs inside the hunter.** Hunter and sync share one SQLite file. Running both
in the same container means only one machine ever opens that file over the network share.
SQLite across several machines on a network share risks lock errors.

## 2. Deploying, step by step

You need the Azure CLI (`az`) and access to the Azure account. The steps below assume the role
**Owner** (or **Contributor** plus **User Access Administrator**), because by default the template
grants the apps access to Key Vault and the registry with Azure role assignments. **With only
Contributor** (likely on a shared hackathon account), follow 2.9 instead: it changes one parameter
and steps 2.3 and 2.4. No local Docker is needed: images are built in Azure, or by GitHub (2.10).

First check what you may do:

```bash
az role assignment list --assignee "$(az ad signed-in-user show --query id -o tsv)" --all -o table
```

Owner or User Access Administrator: follow 2.1 to 2.6. Only Contributor: 2.9. If you were given an
existing resource group, use its name and region for `RG` and `LOCATION` and skip `az group create`.

### 2.1 Sign in and pick the region

```bash
az login
```
```bash
az account set --subscription "<subscription name or id>"
```
```bash
az provider register --namespace Microsoft.App
```
```bash
az provider register --namespace Microsoft.OperationalInsights
```

Pick a region. **South Africa North** (`southafricanorth`) is the cheapest of the two checked
for Container Apps (see costs) and on the African continent. **West Europe** (`westeurope`)
is the alternative. Every name and the region are parameters in `infra/main.bicep`.

```bash
export RG=shineeye-rg LOCATION=southafricanorth
```
```bash
az group create --name "$RG" --location "$LOCATION"
```

### 2.2 First pass: the platform

```bash
az deployment group create --resource-group "$RG" --name shineeye \
  --template-file infra/main.bicep --parameters infra/main.bicepparam --parameters location="$LOCATION"
```

This creates Log Analytics, the managed identity, the storage account (Files share
`shineeye-data`, private Blob container `evidence`), Key Vault, the container registry and
the Container Apps environment. It does not create the apps yet.

Save the generated names:

```bash
export KV=$(az deployment group show -g "$RG" -n shineeye --query properties.outputs.keyVaultName.value -o tsv)
```
```bash
export ACR=$(az deployment group show -g "$RG" -n shineeye --query properties.outputs.registryName.value -o tsv)
```

### 2.3 Put the secrets into Key Vault

Give yourself permission to write secrets (Key Vault uses Azure RBAC):

```bash
az role assignment create --role "Key Vault Secrets Officer" \
  --assignee "$(az ad signed-in-user show --query id -o tsv)" \
  --scope "$(az keyvault show --name "$KV" --query id -o tsv)"
```

Then add each secret. `read -rs` keeps the value out of your screen and shell history.
Run this pair once per secret name in the table:

```bash
read -rs VALUE
```
```bash
az keyvault secret set --vault-name "$KV" --name whatsapp-access-token --value "$VALUE" --output none
```

| Secret name | Value |
| --- | --- |
| `whatsapp-access-token` | Permanent system-user token from Meta Business Settings |
| `whatsapp-phone-number-id` | From WhatsApp > API Setup |
| `whatsapp-app-secret` | Meta app: App settings > Basic > App secret |
| `whatsapp-verify-token` | Any string you choose; enter the same one in Meta's webhook settings |
| `shineeye-hash-salt` | A long random string, e.g. from `openssl rand -hex 32`. Keep it stable: it keeps hashed sender IDs consistent |
| `supabase-url` | `https://icpjoacrzfjwtedtzwjp.supabase.co` |
| `supabase-service-role-key` | Supabase > Project Settings > API Keys > secret key |
| `supabase-anon-key` | Supabase > Project Settings > API Keys > publishable (anon) key. Read by the dashboard only |

Key Vault keeps deleted secrets recoverable for 7 days.

### 2.4 Build the image in Azure

```bash
export TAG=$(git rev-parse --short HEAD)
```
```bash
az acr build --registry "$ACR" --image shineeye:"$TAG" .
```

Then the dashboard image. `SUPABASE_URL` is needed at build time for its Content-Security-Policy
(it's a public address, not a secret; the anon key is only read at run time):

```bash
az acr build --registry "$ACR" --image shineeye-dashboard:"$TAG" \
  --build-arg SUPABASE_URL=https://icpjoacrzfjwtedtzwjp.supabase.co dashboard
```

If `az acr build` is refused (ACR Tasks are not available on every kind of subscription), use the
images GitHub builds instead (2.10).

The first build uses the `Dockerfile` in the registry: Python 3.12, Chromium for Playwright, ffmpeg and
CPU-only CLIP. Local MMS speech is left out to keep the image small. Recorded voice clips still
work, and replies without recorded clips go out as text. Add `--build-arg INSTALL_VOICE=true`
to include MMS, or `--build-arg INSTALL_CLIP=false` for a much smaller image that scans with the
lighter thumbnail comparison.

### 2.5 Second pass: the apps

```bash
az deployment group create --resource-group "$RG" --name shineeye \
  --template-file infra/main.bicep --parameters infra/main.bicepparam \
  --parameters location="$LOCATION" deployApps=true imageTag="$TAG"
```

`infra/main.bicepparam` sets `deployDashboard = true`, so this also starts the dashboard. The
output `webhookUrl` is the address for Meta, and `dashboardUrl` is the deployment URL to submit:

```bash
az deployment group show -g "$RG" -n shineeye --query properties.outputs.webhookUrl.value -o tsv
```
```bash
az deployment group show -g "$RG" -n shineeye --query properties.outputs.dashboardUrl.value -o tsv
```

Open the dashboard once after it starts: pages are rendered when first asked for and refreshed every
60 seconds, so the very first view can still show "not connected" (the liveness probe usually does
that first request for you).

### 2.6 Point WhatsApp at Azure

In the Meta developer dashboard go to **WhatsApp > Configuration > Webhook > Edit**:
- **Callback URL:** the `webhookUrl` from 2.5
- **Verify token:** the value of `whatsapp-verify-token`
- Click **Verify and save**, then subscribe to **messages**.

If you used a Cloudflare tunnel before, this URL replaces it and doesn't change on restarts.

### 2.7 Updating

Build a new tag (2.4) and rerun 2.5 with it. To change a secret, set it again (2.3), then
restart the app so it reads the new value:

```bash
az containerapp revision restart -g "$RG" -n shineeye-bot \
  --revision "$(az containerapp show -g "$RG" -n shineeye-bot --query properties.latestRevisionName -o tsv)"
```

### 2.8 Removing everything

```bash
az group delete --name "$RG"
```

Key Vault stays recoverable for 7 days after deletion. Purge it if you need the name again
sooner (`az keyvault purge --name "$KV"`).

### 2.9 Limited rights: Contributor only, no role assignments

`infra/limited.bicepparam` sets `accessMode = 'keyVaultPolicies'`. The template then:
- creates Key Vault with **access policies** instead of Azure RBAC: the apps' managed identity may
  only read secrets, and the person named in `keyVaultAdminObjectId` may also set them;
- turns on the registry's **admin login** and gives its password to the apps as a Container App
  secret, instead of the AcrPull role;
- creates **no role assignments** at all, so plain Contributor on the resource group is enough.

Put your own object id into the parameter file (or pass it on the command line):

```bash
az ad signed-in-user show --query id -o tsv
```

Then run 2.2 and 2.5 with `--parameters infra/limited.bicepparam` instead of
`infra/main.bicepparam`, and in 2.3 **skip the `az role assignment create` step**: the access policy
already lets you set secrets. Everything else is the same.

The trade-off: a registry password exists (kept as a Container App secret, never in the repo), where
the default setup needs none. Access policies are Key Vault's older permission model and still
supported.

**If Key Vault can't be created at all**, use `accessMode=appSecrets`. Secret values are then passed
at deploy time as secure parameters and kept only as Container App secrets. Don't type them on the
command line where shell history keeps them; put them in a parameter file outside the repo, e.g.
`~/shineeye-secrets.bicepparam`:

```bicep
using '<path to the repo>/infra/main.bicep'
param accessMode = 'appSecrets'
param whatsappAccessToken = '...'
param whatsappPhoneNumberId = '...'
param whatsappAppSecret = '...'
param whatsappVerifyToken = '...'
param hashSalt = '...'
param supabaseUrl = 'https://icpjoacrzfjwtedtzwjp.supabase.co'
param supabaseServiceRoleKey = '...'
param supabaseAnonKey = '...'
```

and pass it as the last `--parameters` file. Delete it when you are done.

**If you were given resources instead of a resource group** (for example an existing Container Apps
environment or App Service), the template can't be used as is. The images still can: run the
backend image with the role `bot` on port 8000 and the dashboard image on port 3000, with the
environment variables listed in 2.3, and tell the team what you were given.

### 2.10 Images from GitHub, when Azure can't build them

The `images` workflow (`.github/workflows/images.yml`) builds both images on every push to `main`,
or by hand from **Actions > images > Run workflow**, and pushes them to GitHub Container Registry:

- `ghcr.io/celestial-zenny/shine-eye/backend:<commit>` (and `:latest`)
- `ghcr.io/celestial-zenny/shine-eye/dashboard:<commit>` (and `:latest`)

The repository is private, so the packages are private too. Azure needs a token to pull them:
create a GitHub **classic** personal access token with only the `read:packages` scope (GitHub >
Settings > Developer settings > Personal access tokens > Tokens (classic)), then deploy with:

```bash
read -rs GHCR_TOKEN
```
```bash
az deployment group create --resource-group "$RG" --name shineeye \
  --template-file infra/main.bicep --parameters infra/limited.bicepparam \
  --parameters location="$LOCATION" deployApps=true createRegistry=false \
    backendImage=ghcr.io/celestial-zenny/shine-eye/backend:<commit> \
    dashboardImage=ghcr.io/celestial-zenny/shine-eye/dashboard:<commit> \
    externalRegistryServer=ghcr.io externalRegistryUsername=celestial-zenny \
    externalRegistryPassword="$GHCR_TOKEN"
```

The token is stored only as a Container App secret. If the packages are made public (GitHub >
the package > Package settings > Change visibility), leave out the three `externalRegistry...`
parameters. Only do that once the repository itself is public, because the images contain the code.
With `createRegistry=false` no Azure registry is created at all, which also saves its ~$5 a month.

## 3. Running and checking it

Live logs:

```bash
az containerapp logs show -g "$RG" -n shineeye-bot --follow
```
```bash
az containerapp logs show -g "$RG" -n shineeye-hunter --container hunter --follow
```

The bot answers `GET /health`, which Container Apps also uses as its liveness and readiness
probe:

```bash
curl -s "$(az deployment group show -g "$RG" -n shineeye --query properties.outputs.botUrl.value -o tsv)/health"
```

One-off commands run inside the hunter, next to its database:

```bash
az containerapp exec -g "$RG" -n shineeye-hunter --container hunter --command "shineeye takedown list"
```
```bash
az containerapp exec -g "$RG" -n shineeye-hunter --container hunter --command "shineeye scan https://suspect.example"
```

Container roles (`docker/entrypoint.sh`):

| Command | What runs |
| --- | --- |
| `bot` | `shineeye bot --serve` on port 8000 |
| `hunter` | `shineeye-hunter`, plus `shineeye sync` every `SHINEEYE_SYNC_EVERY` seconds when the Supabase secrets are set |
| `sync` | one `shineeye sync` |
| anything else | runs as given, e.g. `shineeye takedown pack 3` |

The same image runs locally:

```bash
docker build -t shineeye .
```
```bash
docker run --rm -v shineeye-data:/data shineeye shineeye-hunter --test
```

## 4. Privacy and safety on Azure

Every hard rule in `docs/PROJECT_NOTES.md` holds on Azure:

- **No personal data.** The bot stores only HMAC-hashed sender IDs per day, verdict counts,
  language choices against those hashes, and a scan cache keyed by URL hash. That's the same as
  before, now on the Files share. It never stores phone numbers or message text, and uvicorn
  access logging stays off, so not even caller IP addresses reach Log Analytics. The hunter
  stores domains, scores and fingerprints of suspect websites.
- **Secrets** live only in Key Vault. The apps read them with a managed identity, and none
  are in the repo, the Bicep parameters, or the image. By default the registry has its admin
  password turned off and images are pulled with the identity too. In the limited-rights setup
  (2.9) the registry password, or the GitHub read-only token (2.10), is kept as a Container App
  secret; with `appSecrets` all secret values are Container App secrets instead of Key Vault ones.
- **The dashboard** only reads Supabase through the anon key, server-side, under row-level
  security that allows reads only. It has no access to the bot's or the hunter's data, shows
  nothing about bot users, and sends a strict Content-Security-Policy.
- **Screenshots (when OCR is on, 6.1)** are the one thing that leaves for an outside AI
  service: the picture goes to our own Document Intelligence account in the same region, and
  the bot asks Azure to delete it and the result right after reading. The bot keeps neither.
- **Storage is private:** public blob access is off, HTTPS only, TLS 1.2 minimum.
- **Logs** are kept 30 days.
- **No INEC systems are touched.** The hunter reads public Certificate Transparency logs
  through its own feed, and the bot never scans links on the official registry.
- **The scanner rules are unchanged.** It never submits, clicks or types, and outgoing
  requests from suspect pages still get an empty 204 inside the browser.
- **Takedowns still need a human.** Nothing is sent automatically, and confirmed reviews and
  packs happen by hand.

## 5. Monthly cost

Prices are from Azure's public Retail Prices API (`prices.azure.com`), read on 2026-11-26, in USD,
pay-as-you-go. A month is 730 hours (2,628,000 seconds). These are estimates: check them in
the Azure pricing calculator before relying on them.

**Container Apps (Consumption) prices used**

| Meter | South Africa North | West Europe |
| --- | --- | --- |
| vCPU, active | $0.000024 per second | $0.000034 per second |
| vCPU, idle | $0.000003 per second | $0.000004 per second |
| Memory, active or idle | $0.000003 per GiB-second | $0.000004 per GiB-second |
| Requests | $0.40 per million | $0.56 per million |

An app is billed at the idle rate while it uses almost no CPU or network. The bot is idle
most of the time; the hunter never is, because it streams the certificate feed all day.

**Backend, per month**

| Item | Size | South Africa North | West Europe |
| --- | --- | --- | --- |
| Bot | 0.5 vCPU, 1 GiB, about 95% idle | ~$13 | ~$18 |
| Hunter + certstream feed | 1.5 vCPU, 3 GiB in total (0.75 each), always active | ~$118 | ~$166 |
| Dashboard | 0.25 vCPU, 0.5 GiB, about 95% idle | ~$7 | ~$9 |
| Container Registry, Basic | $0.1666 per day | ~$5 | ~$5 |
| Storage (Files share + Blob), a few GB | estimate | ~$1-3 | ~$1-3 |
| Log Analytics | $2.30 per GB ingested; expect under 1 GB | ~$1-2 | ~$1-2 |
| Key Vault | $0.03 per 10,000 operations | <$0.10 | <$0.10 |
| **Total** | | **~$146** | **~$200** |

Microsoft's pricing page also lists a monthly free grant for Container Apps (180,000
vCPU-seconds and 360,000 GiB-seconds per subscription). I haven't re-checked that today; if
it applies, it takes about $5-8 off. The bot scans pages in Chromium, so if scans run out of
memory, raise it to 1 vCPU / 2 GiB (roughly +$13 in South Africa North).

**Cheaper options:**
- **Hunter stays on the laptop:** about $22 a month in South Africa North.
- **Hunter on Azure only during the demo weeks:** after demo day, delete just the hunter app
  with `az containerapp delete -g "$RG" -n shineeye-hunter`. Its data stays on the Files
  share, and rerunning step 2.5 brings it back.

## 6. More Azure AI features

6.1 is switched on in the Azure deployment; 6.2 is a plan only.

### 6.1 Check a screenshot of a scam message (Azure AI Document Intelligence): on in the Azure deployment

People often forward a *screenshot* of a scam message, not the text. The bot reads it (`bot/ocr.py`,
`tests/test_ocr.py`). The organisers registered `Microsoft.CognitiveServices` on the hackathon
subscription on 21 December 2026, and `enableOcr` now defaults to `true`. It is live once the
account exists and its key and endpoint are in Key Vault (`docs/HANDOVER.md`, "Screenshot reading").

**Why Document Intelligence, not AI Vision:** Microsoft's Image Analysis 4.0 (the AI Vision `read`
feature) is deprecated and shuts down on 25 September 2028, isn't offered in South Africa North, and
Microsoft's migration guide points OCR users to the Document Intelligence Read model. That model also
lists **Hausa, Yoruba and Igbo** for printed text, which AI Vision's list did not.

**Flow**
1. The webhook receives an `image` message. Rate limits are checked first, so a flood costs nothing.
2. The bot downloads the picture from the Graph API (media ID → short-lived URL → file, with the
   bot's token), in memory only. JPEG and PNG up to 4 MB (the free tier's limit).
3. It sends the picture to Document Intelligence (`prebuilt-read`, API 2024-11-30) and polls for the
   result (20 s limit). The key is only ever sent to the configured endpoint.
4. **It then calls Delete Analyze Result**, so Azure deletes the picture and the text at once instead
   of keeping them for 24 hours (Microsoft's default for Document Intelligence).
5. Caption and picture text are checked together, as one message: links, the registry, the domain
   score, page scans and the scam-text rules. The reply language is detected from that text.
6. If nothing can be read (no text, wrong type, too big, Azure down), the bot checks the caption, or
   asks for the message text, as it does for other media today. Only the verdict count is kept; the
   log says only that reading failed and why, never what the picture said.

**Turn it on**
```bash
az deployment group create --resource-group "$RG" --name shineeye \
  --template-file infra/main.bicep --parameters infra/main.bicepparam \
  --parameters location="$LOCATION" deployApps=true enableOcr=true ocrSku=F0
```
`enableOcr` defaults to `true` (pass `enableOcr=false` to turn it off). With Key Vault (the
hackathon's setup), the bot reads the key and endpoint from the secrets `shineeye-ocr-key` and
`shineeye-ocr-endpoint`; `docs/HANDOVER.md` has the commands that put them there straight from the
account, so the key is never shown or typed. Without Key Vault (`accessMode=appSecrets`) the template
passes them from the account into Container App secrets. Only one free (F0) account is allowed per
subscription; if one exists, use `ocrSku=S0`. Output: `ocrEndpoint`.

Try it from a laptop with a saved screenshot (the key in the same terminal, never in a file):
```bash
export AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT=https://<account>.cognitiveservices.azure.com/
read -rs AZURE_DOCUMENT_INTELLIGENCE_KEY && export AZURE_DOCUMENT_INTELLIGENCE_KEY
shineeye bot --simulate-image docs/examples/fabricated-scam-screenshot.png --no-scan
```

**Limits (honest)**
- Not yet run against the real service: everything is tested against a recorded-style fake of the
  REST API. Do one real run with `--simulate-image` before calling it working.
- OCR mistakes, especially on dotted letters (ẹ ọ ṣ ƙ ɓ ɗ) in low-resolution screenshots, can stop
  Hausa, Yoruba and Igbo keywords from matching. Not measured yet.
- The reply ends with "I read the text in your picture to check it. The picture was not kept." in
  English and Pidgin; the other languages get the English line until it is translated.
- Text read from a phone screenshot includes the phone's clock, message times and "today" date
  chips. The INEC statement check ignores times and the last two days' dates in screenshot text, so
  they are never reported as a changed detail. A fake that only changes a time is missed that way.

**Cost:** Read is billed per page; one image is one page. S0 in South Africa North: $1.50 per 1,000
pages (Azure retail price list). F0: free, 500 pages a month. At 1,000-3,000 screenshots a month:
**$0-5 a month**.

### 6.2 A better English voice (Azure AI Speech)

The local MMS voices sound robotic. The reply order would become:

1. **Recorded native-speaker clips** (`voices/`), always first.
2. **Azure Speech neural voice**, for English replies only: `en-NG-EzinneNeural` (female) or
   `en-NG-AbeoNeural` (male), requested straight in WhatsApp's OGG/Opus format.
3. **Local MMS**, for Pidgin, Hausa, Yoruba and Igbo.
4. **Text only**, for Fulfulde and Efik/Ibibio, as today.

**What Azure Speech really covers for Nigeria (checked on Microsoft's language support page)**

| Language | Text to speech | Speech to text |
| --- | --- | --- |
| English (Nigeria) `en-NG` | Yes: `en-NG-EzinneNeural`, `en-NG-AbeoNeural` | Yes, real-time and batch |
| Hausa `ha-NG` | **No** | Only through "Azure LLM Speech transcription" |
| Yoruba `yo-NG` | **No** | Only through "Azure LLM Speech transcription" |
| Igbo `ig-NG` | **No** | Only through "Azure LLM Speech transcription" |
| Fulah `ff-SN` (Senegal, not Nigeria) | **No** | Only through "Azure LLM Speech transcription" |
| Nigerian Pidgin, Efik, Kanuri, Tiv | Not listed | Not listed |

So Azure Speech can only improve the **English** voice. Reading Pidgin text with the
Nigerian English voice might sound acceptable, but only try that after a native speaker
listens to samples.

The speech-to-text rows matter for the stretch goal of accepting voice notes from people:
English (Nigeria) is fully supported, while Hausa, Yoruba and Igbo would need the LLM-based
transcription, which should be tested before relying on it.

**Privacy (Azure Speech data-privacy page):** "Neither input text nor output audio content is
stored in Microsoft logs." Reply text holds no personal data anyway: it's our templates plus
domain names.

**Cost:** neural text to speech is $15 per million characters. A reply is about 350
characters, so 2,000 English voice replies a month is about 0.7 million characters, or
**about $10 a month**, less with the free tier (check its current allowance). The bot already
caches audio for identical replies, so repeated verdicts aren't billed twice.

**Work:** about half a day. That covers an Azure engine behind the existing voice interface,
a setting for the chosen voice, keeping MMS for the other languages, and offline tests with
a fake Speech endpoint.

### 6.3 Total with both features

Roughly **$60 (backend, South Africa North) + $5 (OCR) + $10 (Speech) = about $75 a month**
at demo-scale usage. With the hunter kept on the laptop it's about **$37 a month**.
