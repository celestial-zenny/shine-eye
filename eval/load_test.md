# Bot load test

Local process only (127.0.0.1), fake WhatsApp sender, live fetch off, text replies, SHINEEYE_BOT_MAX_QUEUE=200, 10 s per rate. Machine: 4 CPUs, Python 3.13.18. Run: 2026-12-21 10:22 UTC.

| Messages/s | Sent | Errors | Busy replies | Webhook p50 (ms) | Webhook p95 (ms) | Reply p50 (ms) | Reply p95 (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 10 | 0 | 0 | 3.9 | 7.6 | 6.4 | 61.2 |
| 10 | 100 | 0 | 0 | 4.2 | 8.6 | 6.9 | 12.6 |
| 50 | 500 | 0 | 0 | 3.4 | 7.0 | 5.6 | 10.2 |

Webhook: time until the bot answered Meta's delivery (Meta expects well under its timeout). Reply: time until the reply was handed to the WhatsApp client. Not measured: WhatsApp's own delivery time, voice notes, page scans (off in election week), Azure's network.
