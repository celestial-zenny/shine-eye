# Privacy and safety note

ShineEye protects voters from scams, so it must never become a risk to them itself. These rules are
built into the code and covered by tests.

## Data we keep about people: almost none

- **Phone numbers and message text are never stored and never logged.** A test checks the bot's
  database and logs for both.
- To count unique users per day, the bot keeps only an **HMAC-SHA256 hash** of the sender ID with a
  secret salt, cut short, per day. Voters' language choices are stored against that same hash.
- Verdicts are stored only as **daily counts** per verdict and language.
- The page-scan cache is keyed by a **hash of the URL** and holds only the verdict summary.
- Forwarded links are scanned only on **public IP addresses**, and every connection the page makes
  (redirects, images, scripts, WebSockets) is checked again by an egress guard. The bot never reaches into
  private networks.
- The public dashboard shows **website data only:** domains, scores, evidence and takedown status. The
  sync step never reads the bot's data. It strips query strings and long numbers (which could be phone,
  NIN or BVN numbers) from URLs, and keeps reviewer notes private.

## Lawful basis for each processing activity (NDPA 2023)

| Activity | Whose data | What is kept | Lawful basis | Kept for |
| --- | --- | --- | --- | --- |
| Checking a forwarded message or link (bot) | The person who asks | Keyed hash of the sender per day, daily verdict counts, chosen language | Legitimate interest in protecting voters from fraud; the person starts the check | Hashes 30 days, language 90 days after last use |
| Checking a message on Telegram (bot) | The person who asks | The same as on WhatsApp: a keyed hash of the chat id (prefixed `tg:`), daily counts, chosen language. Usernames, names and text are never stored | Legitimate interest in protecting voters from fraud; the person starts the check. `/start` shows a privacy and age notice; `/stop` forgets the language | As on WhatsApp |
| "Spot the fake" quiz in the chat | The person who plays | One row under the keyed hash: lesson ids, position, score. Counts per group and per lesson with no player | Legitimate interest in teaching people to spot election scams; the person starts the quiz. The final message carries the age notice | The row: until the round ends, 24 hours at most. Counts kept; per-lesson results published only with 10 or more answers |
| "Spot the fake" on the web (`/learn`) | The visitor | Nothing on our side. The best score per group stays in the visitor's own browser (`localStorage`) | No processing by us: the page sends nothing (CSP `connect-src 'none'`) | Until the visitor clears it |
| Checking an address on the web (`/check`) | The visitor | Nothing: the address is scored in the visitor's browser and never sent | No processing by us (CSP `connect-src 'none'`, tested in a real browser) | Not kept |
| Reading a forwarded screenshot (bot) | The person who asks, and anyone shown in the picture | Nothing: the picture (JPEG/PNG, up to 4 MB) is held in memory, read by our own Azure AI Document Intelligence account in South Africa North, and Azure is asked to delete the picture and result at once; the text is checked and dropped. Only the verdict count, as for typed messages | Legitimate interests (answering the person's own request) | Not kept (Azure deletes within 24 hours at the latest if the delete call fails) |
| Rate limiting and duplicate detection (bot) | The person who asks | The same keyed sender hash with the time of each message; a SHA-256 of the platform's message id | Legitimate interest in keeping the service up for everyone | Message times 1 day at most (1 hour used), message-id hashes 2 days |
| Hunting lookalike domains | None (public certificate logs) | Domain names, scores | Not personal data | Until dismissed or taken down |
| Watching certificates for official INEC names | None (public Certificate Transparency logs) | Certificate names under INEC domains, issuer, first and last seen; alerts for reviewers | Not personal data | Life of the project |
| Human review of flags | Team reviewers | Pseudonym (`R1`), decision, note; the name map stays on the reviewer's machine | Legitimate interest; reviewers agree when they join | Life of the project |
| Review page sign-in | Team reviewers | Email in Supabase Auth and in `reviewers` with a pseudonym and role; a one-hour session cookie | Legitimate interest; reviewers are invited and agree | Until removed from the team |
| Evidence ledger | Team reviewers (pseudonyms only) | Hash-chained entries with pseudonyms, hashes, scores; signed checkpoints | Legitimate interest in proving evidence was not changed | Life of the project; checkpoints are public |
| What people are checking (bot counts, `/trends`) | The people who ask, only as counts | Per day: how many checked messages fell in each scam category; published weekly, any count under 10 shown as "fewer than 10" | Legitimate interest in warning the public about current scams; no person can be singled out | Counts kept; no personal data |
| Accuracy counts (`/accuracy`) | Nobody: counts of reviewed website addresses | How many flagged addresses were confirmed and how many dismissed; each count shown only from 10, precision only from 10 reviewed | Legitimate interest in being open about how often the tool is wrong | Counts computed on request; nothing new stored |

## Safe by design

- **Strictly defensive and non-partisan.** ShineEye checks links and messages that claim to be from
  INEC. It does not persuade, target or profile anyone.
- **INEC's systems are never probed.** The hunter reads public Certificate Transparency logs. The
  official links registry was checked by reading INEC's public homepage only, and official domains are
  never scanned.
- **The scanner can't hand over data.** It never clicks, types or submits on a suspect site. Every
  outgoing request from the page is answered inside the browser with an empty 204, so nothing reaches
  the scammer.
- **No one lands on a scam by accident.** The dashboard shows suspect domains defanged
  (`inec-pvc[.]xyz`) and never as links.
- **Registrant personal data is never collected.** Evidence packs record only the registrar, dates and
  abuse contacts.

## Human in the loop

- **No takedown request is ever sent automatically.** Two different team members must confirm a site
  is fake before it is shown as one or an evidence pack can be built, and a person files each report.
- **The bot never calls an unknown link "safe".** Only links on the checked official registry get SAFE.
  Otherwise the best answer is "No signs found", plus a tip to check INEC's official site.
- **Verdicts are explainable.** Every verdict comes with its reasons: points from simple, published
  rules, not a black box.

## Responsible use of AI

- **The image model only compares screenshots** of suspect pages with real INEC pages. It never sees
  anything about voters.
- **Speech runs locally.** No message is sent to an outside AI service to make the voice note.
- **Screenshots, if someone sends one (on in the Azure deployment since 21 December),** go to our own Azure AI
  Document Intelligence account to read the text. The bot then asks Azure to delete the picture and
  the result at once, instead of Azure's default of 24 hours, and keeps neither itself. The text is
  checked like a typed message and then dropped; only the verdict count is kept.
- **Voice notes, if someone sends one (when this feature is turned on),** go to our own Azure AI
  Speech account to be turned into text. The bot keeps neither the audio nor the words: they are
  checked like a typed message, quoted back to the sender in the reply, and dropped. Only the
  verdict count is kept.
- **Real voices come from people who agreed.** Recorded clips are used only from native speakers who
  agreed in writing to their voice being used.
- **Accuracy is not overstated.** The [testing evidence](testing.md) lists real numbers and known limits.

## Security

- **Secrets:** read only from environment variables, or from Azure Key Vault through a managed
  identity. None are in the code or the container image.
- **Webhook:** every WhatsApp call is verified with Meta's `X-Hub-Signature-256` signature, and
  unsigned calls are rejected.
- **Dashboard:** its public key can only read (row-level security), and it sends a strict
  Content-Security-Policy, with no cookies, analytics or third-party scripts.
- **Repository:** secret scanning (GitGuardian) runs on every pull request.
