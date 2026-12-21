# Privacy metrics

Measured by `eval/privacy_metrics.py` on a throwaway database, with the 88 fabricated messages of `eval/messages.csv` and fabricated sender numbers. Offline.

## 1. What one check writes

| Table | Fields |
| --- | --- |
| `bot_category_days` | day, category, count |
| `bot_rate_hits` | sender_hash, at |
| `bot_seen_messages` | id_hash, seen_at |
| `bot_senders` | day, sender_hash |
| `bot_verdicts` | day, verdict, language, count |

Message text or phone number found in the database files: **none**.

## 2. How long each table keeps its rows

| Table | Kept |
| --- | --- |
| `bot_verdicts` | counts only (day, verdict, language); kept |
| `bot_category_days` | counts only (day, category); kept |
| `bot_senders` | keyed sender hash per day; folded into a plain count after 30 days |
| `bot_sender_counts` | a number per day; kept |
| `bot_language_choice` | keyed sender hash and a language; deleted 90 days after last use |
| `bot_rate_hits` | keyed sender hash and a time; older than 1 hour unused, deleted after 1 day |
| `bot_seen_messages` | SHA-256 of the platform's message id; deleted after 2 days |
| `bot_scan_cache` | hash of a URL and the verdict summary; 6 hours (scans are off in election week) |

## 3. What leaves the server

- Smallest count ever published (k): **10**, by rule, checked in the bot, the sync and the database.
- With the whole set as one week: 10 weekly cells (categories and verdicts), **4 hidden** as "fewer than 10" (40%); smallest count published: 12.
- Nothing per person, per message or per day leaves the server: weekly totals only.

## 4. Linking one person across days

One fabricated sender who checked on two days appears under the **same keyed hash on 2 days**. Someone holding the bot's database and its salt could link that person's checks for up to 30 days, after which the hashes are folded into a plain count. The hash cannot be reversed without the salt, which lives in Key Vault. Nothing published allows linking.
