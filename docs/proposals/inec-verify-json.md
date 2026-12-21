# Proposal: an official list INEC publishes itself

**From:** Team ShineEye (Ekuma Kelechi Azubuike, team lead), #AI4Elections Hackathon 2026, Track 4.
**Status:** proposal. Nothing here is published by INEC today.

## The problem

Voters, journalists, fact-checkers, browser tools and chat bots all need to answer one question: is this
address really INEC's? Today the only way is to read INEC's own pages and copy the addresses into a list.
ShineEye does this (`shineeye_hunter/data/official_domains.yaml`, signed at `/registry.json`), but it is
still our list, not INEC's. If an address changed, or a new portal opened, every tool would lag behind.

## The proposal

INEC publishes one small file at a fixed address on its main website:

```
https://inecnigeria.org/.well-known/inec-official.json
```

`/.well-known/` is the standard place for files like this (RFC 8615). Tools read it the same way they read
`security.txt`. The file lists every address INEC uses for the public, and nothing else.

### Format

```json
{
  "format": "inec-official/1",
  "publisher": "Independent National Electoral Commission",
  "updated": "2027-01-15",
  "contact": "mailto:iccc@inec.gov.ng",
  "domains": [
    {"domain": "inecnigeria.org", "include_subdomains": false, "kind": "website",
     "name": "INEC main website"},
    {"domain": "cvr.inecnigeria.org", "include_subdomains": false, "kind": "portal",
     "name": "Voter registration portal"}
  ],
  "social": [
    {"platform": "x", "handle": "@example_handle"}
  ],
  "never": [
    "INEC never asks for payment for a PVC.",
    "INEC never asks for your BVN, ATM PIN or OTP."
  ]
}
```

| Field | Meaning |
| --- | --- |
| `format` | Version of this format, so it can grow without breaking readers |
| `updated` | Date of the last change |
| `contact` | Where to report a fake INEC site |
| `domains[]` | Each address INEC runs for the public: `kind` is `website`, `portal`, `download` or `email` |
| `include_subdomains` | `true` only if every name under it is INEC's (be careful: one forgotten subdomain becomes "official") |
| `social[]` | Verified social media accounts |
| `never[]` | Short sentences INEC wants every tool to repeat |

The example values above only show the format. They are not a statement of which addresses or accounts
are INEC's.

### Signing (optional, recommended)

INEC also publishes `inec-official.json.sig`, an Ed25519 signature over the exact bytes of the file, and
announces the public key in a press release and on its website. A tool that cached the key can then
detect a changed file even if the website itself were compromised. ShineEye's own `/registry.json.sig`
works this way and can be used as a model (`shineeye_hunter/registry.py`).

## What it costs INEC

One static file on the existing website and a change process: whoever opens a new portal adds a line.
No new system, no personal data, nothing to run.

## What ShineEye would do

If INEC published this file, ShineEye would read it at most once a day, at least 2 seconds after any other
request to INEC, with its usual User-Agent. It would replace its own list with INEC's, and show on
`/official-links` that the list comes from INEC. ShineEye would never probe, scan or test the addresses in it.
