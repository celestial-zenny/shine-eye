# Datasheet: ShineEye evaluation sets

Follows the hackathon's DATASHEET template. Covers the two frozen evaluation sets in `eval/`, plus
the fabricated demo data in `shineeye_hunter/demo/`. Written 11 December 2026.

## 1. Motivation

- **Why:** to measure ShineEye's domain scorer and WhatsApp message verdicts honestly, with errors
  listed, instead of quoting the unit tests (which the rules were tuned on).
- **Who:** Team ShineEye. Domain generator and English messages by the developer; non-English
  messages drafted with AI help.
- **Funding:** none. Hackathon project.

## 2. Composition

### `eval/domains.csv`: 319 rows

| Column | Meaning |
| --- | --- |
| `domain` | A domain name (IDN lookalikes in punycode, as certificate logs show them) |
| `label` | `fake` (INEC lookalike), `genuine` (INEC's own) or `benign` (real, unrelated) |
| `category` | How the row was made (below) |

| Label | Categories (count) |
| --- | --- |
| fake (245) | brand_keyword 45, replacement 20, homoglyph_ascii 19, omission 16, transposition 16, vowel_swap 16, insertion 15, bitsquatting 15, free_hosting 13, repetition 12, hyphenation 12, homoglyph_unicode 12, tld_swap 12, no_brand 12, subdomain_abuse 10 |
| genuine (5) | inec_official: `inecnigeria.org`, `www.inecnigeria.org`, `cvr.inecnigeria.org`, `inecelectionresults.ng`, `www.inecelectionresults.ng` |
| benign (69) | nigeria_media 12, nigeria_finance 10, nigeria_government 10, contains_inec_substring 10 (e.g. `minecraft.net`), global_popular 10, civic_and_elections_abroad 8, nigeria_commerce 6, other_inec_agencies 3 (`inec[.]cr`, `inec[.]gob[.]pa`, `www[.]inec[.]cr`) |

The set is unbalanced (77% fake), because it measures recall across many lookalike families. False
alarm rates are therefore reported on the 74 negatives separately.

### `eval/messages.csv`: 88 rows

| Column | Meaning |
| --- | --- |
| `id` | m001–m088 |
| `language` | en (30), pcm (16), ha (14), yo (14), ig (14) |
| `label` | `scam` (45) or `benign` (43) |
| `category` | Scam: pvc_fee 11, nin_bvn_harvest 7, fake_recruitment 7, card_pin 6, cash_grant 6, chain_forward 6, fake_results_portal 2. Benign: personal_chat 21, official_info 8, anti_scam_warning 6, civic_education 5, news 3 |
| `drafted_by` | `developer` (English) or `ai_draft_unreviewed` (all other languages) |
| `text` | The message |

Hard negatives are included on purpose: anti-scam warnings that mention BVN and payment, genuine
INEC information that mentions PVCs and deadlines, and friends asking for an account number.

- **Synthetic or public:** the fake domains are generated; benign domains are well-known public
  domains. All messages are invented. Links in messages use made-up lookalike domains or INEC's
  public addresses.
- **Personal data:** **none.** No real names, phone numbers or account numbers. The one account number
  (`0000000000`) is a placeholder.
- **Real scams:** none are copied. The messages imitate common patterns described in public warnings.

### Demo data (`shineeye_hunter/demo/`)

- `sites/`: 5 fabricated phishing pages (2 kits plus a visual clone) and 1 fabricated reference
  page. They use placeholder logos, not INEC's real logo, and are not copies of any real page.
- `data/cert_feed.txt`: 22 domains (fabricated lookalikes, real benign domains, INEC's domains).
- `data/messages.yaml`: 5 invented messages.
- Fabricated RDAP answers in `demo/run.py` use documentation IP ranges (RFC 5737) and are labelled
  "fabricated".

## 3. Collection

- **Domains:** `eval/build_domain_set.py`, seed 20261211. It applies 11 typosquatting families (as in
  the open-source dnstwist tool) to INEC's two real domain names and samples a few of each, then adds
  brand-plus-keyword names, free hosting and subdomain-abuse patterns, and 12 hand-written lookalikes
  without "inec". The benign lists were written by hand.
- **Messages:** `eval/build_message_set.py`, written on 11 December 2026 without opening the bot's
  phrase lists. The author knew the rule categories from the project notes.
- **Timeline:** both sets were committed (commit `00095e2`) before the evaluation was first run. The
  rules have not changed since.
- No crawling, no scraping and no contact with any of the listed domains. The domains are only
  scored as strings.

## 4. Preprocessing

- Unicode lookalikes are converted to punycode (`xn--...`) with Python's IDNA codec.
- Duplicate domains are dropped; the first category wins.
- Messages are stored as written, with no cleaning.

## 5. Uses

**Use it to:** re-run `python eval/run_eval.py` after any rule change and compare; check a new detector
against the same frozen cases; teach or demo how INEC impersonation is shaped.

**Must not be used to:**
- Claim real-world accuracy. These are synthetic cases.
- Train the rules and then report results on the same set. Make a new frozen set instead.
- Register, probe or visit any of the generated domains. Some may exist and belong to someone
  unrelated: the set says nothing about any real domain owner.
- Judge languages against each other: the non-English rows are AI drafts and few.

## 6. Distribution

- In the public repository, under the repository's licence.
- **Versioning:** the commit that introduced the set (`00095e2`). Any change needs a new file name or a
  version note, and re-running the builders must still reproduce the committed bytes.
- **Checksums** (`eval/SHA256SUMS`, checked by `tests/test_eval.py`):
  - `domains.csv` `41f9169a341ec13c00a1f04e897941cabab53eb6f1b78851e1be2ac6cf7358fc`
  - `messages.csv` `cc9dcb605e093d25597fc71a0b183aa479357b2bd1b6d9bda859e3bd7a39842a`

## 7. Maintenance

- Owner: Team ShineEye (issues on the repository).
- Planned: a native-speaker review of the pcm/ha/yo/ig rows, which will be released as a new version
  and not edited in place. Also a separate, approved real-data set when partners provide one.

## 8. Limitations and biases

- **Same authors as the rules.** Even with the freeze, the set reflects the team's idea of what scams
  look like.
- **Typosquats are mechanical** and favour an edit-distance scorer. Real phishing domains are often
  brand-free or use compromised legitimate sites, which this set barely covers (12 brand-free rows,
  no compromised sites).
- **The non-English text is unreviewed** and may not read like real messages; real scams mix
  languages more than these do.
- **Small:** 14–16 messages per non-English language gives confidence intervals 30–60 points wide.
- **8 domains overlap** with unit tests or the scorer's lists (listed in `eval/README.md`).
- **No images:** screenshots of scam messages, which people often forward, are not covered.
