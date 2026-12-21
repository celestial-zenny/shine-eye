# Security policy

## Reporting a vulnerability

Please report security problems privately, not in a public issue:

1. Open the repository's **Security** tab and choose **Report a vulnerability** (GitHub private
   vulnerability reporting). Only the maintainers can see the report.
2. Say what you found, how to reproduce it, and what an attacker could do with it.

We aim to acknowledge a report within 3 days and to fix or mitigate a confirmed issue within 14 days.
During the Nigerian general elections (16 January and 6 February 2027) we treat anything that could
put a false verdict in front of voters as urgent.

## In scope

- The code in this repository: the hunter, the WhatsApp and Telegram bot, the scanner, takedown packs,
  the Supabase sync, the dashboard and the browser extension.
- Our own deployment: the Azure Container Apps and the Supabase project the dashboard reads.
- Our evidence ledger and signed checkpoints, if a forged or altered entry would still verify.
- A way to make the bot call a scam site SAFE, or an official INEC site a scam.

## Out of scope

- INEC's systems (the CVR portal, IReV, INECPRES, BVAS or anything else), WhatsApp, Telegram, Azure,
  Supabase, and any other third party. Report those to their owners.
- Suspected scam websites. Tell us about them through the bot or the dashboard, but do not attack them.
- Denial of service or load testing against our deployment.

## What we never do

ShineEye is defensive. We never scan, probe, exploit or load-test INEC's systems or any third-party
system. The deployed bot runs with `SHINEEYE_LIVE_FETCH=0`, so it opens no link it is sent; the hunter
only reads the public Certificate Transparency log. Load tests run only against our own local process
(`eval/load_test.py`).

## How the repository is kept safe

- `.github/workflows/security.yml` runs on every pull request and push to `main`: gitleaks over the
  full git history, `pip-audit` on the Python requirements, `npm audit` (high and critical, production
  dependencies) on the dashboard and the extension, and CycloneDX bills of materials as build
  artefacts.
- Dependabot opens weekly, grouped updates for pip, npm, GitHub Actions and Docker.
- Every GitHub Action is pinned to a full commit SHA, and the Docker base images and the certstream
  image to digests.
- Keys live in environment variables or Azure Key Vault only; none are in the repository.
