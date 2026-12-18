# Handover: running ShineEye on your own

Written 18 December 2026. Everything below works from the laptop (`~/shine-eye`, `.venv`
active) or from Azure Cloud Shell (https://shell.azure.com, already signed in). The longer
explanations are in `docs/azure.md` and the README; this page is the short version.

## Links

| What | Where |
|---|---|
| Dashboard on Azure (the URL to submit) | https://shineeye-dashboard.yellowbeach-bbd459ab.southafricanorth.azurecontainerapps.io |
| Dashboard copy on Vercel | https://shine-eye-ng.vercel.app |
| Repo (the other URL to submit) | https://github.com/celestial-zenny/shine-eye |
| Azure portal | https://portal.azure.com, resource group `rg-ai4elections-team-ShineEye` |
| Azure Cloud Shell | https://shell.azure.com |
| Supabase project | `shine-eye`, ref `icpjoacrzfjwtedtzwjp` |

From a phone: the dashboard shows new flags and whether the certificate feed is live. In the
Azure portal, open `shineeye-hunter` or `shineeye-bot`, then **Log stream** for logs and
**Revisions and replicas** to see whether it is Healthy.

## What runs where

- **shineeye-hunter** (Azure): reads new HTTPS certificates, scores each address against INEC's
  name, keeps the ones scoring 40 or more, and copies them to Supabase every 10 minutes.
- **shineeye-bot** (Azure): the WhatsApp checker. Not connected to WhatsApp yet, because the Meta
  test number hasn't been set up.
- **shineeye-dashboard** (Azure, plus the Vercel copy): the public page. It reads Supabase.
- **Supabase**: holds what the dashboard shows. The free plan pauses after a week without use;
  the keep-alive GitHub Action stops that.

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

If `az` says the token expired, run `az login` again.

## Reviewing flags (until the review page is built)

Load the Supabase key without it showing on screen (paste it, press Enter):

```bash
read -rs SUPABASE_SERVICE_ROLE_KEY && export SUPABASE_SERVICE_ROLE_KEY SUPABASE_URL=https://icpjoacrzfjwtedtzwjp.supabase.co
```
```bash
shineeye hits list --remote
```
```bash
shineeye hits dismiss --remote ineco2.example --reviewer Zenny --note "why it is not a fake"
```

Look at each address before dismissing it. Open it only in a browser you don't mind, never
type anything into it. Waiting for review now: `inecnacional.org`,
`lotbigpen-inecr4you5.net.ph`, `www.inecsa.com.ph` and the `ineco2` address on the dashboard.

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
az deployment group create --resource-group "$RG" --name shineeye --template-file infra/main.bicep --parameters infra/limited.bicepparam --parameters location="$LOCATION" deployApps=true imageTag="$TAG" enableOcr=false
```

Remove `enableOcr=false` only once the organisers have registered `Microsoft.CognitiveServices`.
Check with:

```bash
az provider show -n Microsoft.CognitiveServices --query registrationState -o tsv
```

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

1. Rotate the Supabase secret key (Supabase, Project Settings, API keys), then set the new one in
   Key Vault and restart the hunter (`docs/azure.md` 2.3 and 2.7).
2. Submit the repo URL and the Azure dashboard URL when the organisers share the link. The
   submission documents are in `docs/submission/`.
3. Get the Meta WhatsApp test number, then follow `docs/azure.md` 2.6 to connect the bot.
4. Sign the safety document in `docs/submission/SAFETY_AND_LIMITATIONS.md`.
5. Have native speakers check the Hausa and Efik text.
6. Record the demo video if the team reaches the final.
7. Build the review page, so flags can be dismissed from a browser. It must sit behind a login,
   and it has to send dismissals to the hunter's sync (as `--remote` does), not only edit Supabase,
   or the next sync puts them back.
8. Feature briefs for what to build next are in `docs/briefs/`.
9. Delete old branches on GitHub (Branches page, the bin icon) once their pull requests are merged.

## Rules the project keeps

- Defensive only: no persuasion, targeting or anything partisan.
- Never probe or test live INEC systems; the scanner never fills forms on suspect sites.
- No personal data from people who check links.
- Report real numbers only, with the known limits.
- A person reviews every flag before any takedown request.
- Keys never go in chat, in the repo or on screen: use `read -rs`.
