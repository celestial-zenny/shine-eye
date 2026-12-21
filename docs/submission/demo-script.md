# Demo script: 2 minutes

For live judging (18 to 19 January, virtual) or a recorded video. Use only made-up examples. Never
open a real suspect site on screen, and never show a key, a token or an unreviewed address.

**Before you start:**
- Open these tabs: the Azure dashboard, `/check`, `/learn`, `/verify`, and `/review` signed in.
- Have Telegram or WhatsApp open on a phone that is on the bot's list.
- Keep this message ready to send: "Pay N2,000 make dem release your PVC. Share to 5 groups".
- Fallback if the network fails: `shineeye demo` on the laptop runs everything offline.

| Time | Show | Say |
|---|---|---|
| 0:00 to 0:15 | Dashboard overview | "Scammers copy INEC's website to steal PVC details and 'registration fees'. A new fake site has to get a security certificate, and every certificate is public. ShineEye reads them all as they're issued." |
| 0:15 to 0:35 | The stats strip, then the flagged list with masked addresses | "This is live on Microsoft Azure. Today it checked [number from the strip] new addresses. The ones that look like INEC are flagged, but stay masked until people have reviewed them, because a flag isn't proof." |
| 0:35 to 0:55 | `/review`: a site at "1 of 2", the second confirmation | "Two different reviewers have to agree before a site is called a fake or reported. Only then can we make a takedown pack for the registrar and the host." |
| 0:55 to 1:10 | `/verify` | "Every flag, review and pack goes into a hash-chained log, signed every 6 hours and copied into git daily. Anyone can check that we haven't changed our evidence." |
| 1:10 to 1:35 | Phone: forward the made-up scam message, play the voice note | "Voters don't read dashboards, so they forward the message on WhatsApp or Telegram. The answer comes back as a voice note in their language, recorded by native speakers, and as text." |
| 1:35 to 1:50 | `/check` with `inec-pvc-portal.xyz`, then `/learn` | "In the browser, /check scores a link on your own device and sends nothing. And because the best defence is practice, the quiz trains voters, ad-hoc staff applicants and polling staff on made-up scams." |
| 1:50 to 2:00 | Back to the dashboard | "No personal data kept, nothing unreviewed in public, and nothing touches INEC's own systems. ShineEye: shine your eye before you click." |

**If a judge asks:**
- *How accurate is it?* On frozen test sets: domain scoring 100% precision and 94% recall. Messages:
  95% precision and 91% recall. On the live feed, most flags are false alarms, and that's why people
  review every one. Figures and limits: `docs/submission/testing.md`.
- *Does it touch INEC systems?* No. It reads public certificate logs and INEC's public pages only.
  The bot doesn't open links during judging (`liveFetch=false`).
- *What happens to my message?* The text isn't stored. A daily hashed sender ID is used for rate
  limiting, and counts under 10 are never published.
