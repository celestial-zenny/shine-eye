# Problem and solution

## The problem

Around every election cycle, fake websites and messages pretend to be INEC (the Independent National
Electoral Commission). They follow a few patterns:

- **Fake portals:** "Verify your PVC", "Check your CVR status", "INEC ad-hoc staff recruitment". These
  are lookalike domains such as `inec-pvc-verify.xyz` or `inecnigeria.org.verify-pvc.live`, often on
  free hosting, built to look like INEC's real pages.
- **Scam messages forwarded on WhatsApp:** "Send your BVN and NIN to collect your voter card", "Pay
  ₦2,000 registration fee", "Forward to 10 groups", "Deadline today".
- **What they want:** BVN, NIN, card and bank details, PINs and small "fees". Some also want to confuse
  voters about where to find real election information.

Who is hurt most: first-time voters, older voters, people who mostly use WhatsApp and people who are
more comfortable in Pidgin, Hausa, Yoruba or Igbo than in English. There is no public INEC list or
API to check a link against, so most people have no quick way to tell real from fake.

## What ShineEye does

### 1. For citizens: a WhatsApp bot

Forward a link or message to the ShineEye bot and get, within seconds:

- **A verdict:**
  - **Safe:** an official INEC link from our checked registry.
  - **Suspicious** or **Dangerous:** scam signs were found.
  - **No signs found:** nothing suspicious, and the bot never calls an unknown link "safe".
- **Up to two reasons and a tip,** in the sender's language. English, Nigerian Pidgin, Hausa, Yoruba and
  Igbo are detected automatically; Fulfulde and Efik/Ibibio are available as early drafts. Send
  "language" to choose one.
- **A voice note first, then the same text,** so people who prefer listening, or read with difficulty,
  are served too. English and Hausa use real recorded Nigerian voices.

Links are scored on their domain and, when the page loads, by a safe automated look at the page.
Message text is checked for the common scam signs: requests for personal data, payments, chain
forwarding, cash rewards, fake portals and false urgency.

### 2. For defenders: the hunter, campaigns and takedowns

- **Early warning:** the hunter watches public Certificate Transparency logs, the stream of every new
  HTTPS certificate on the internet. It flags domains that imitate INEC, usually within minutes of a fake
  site getting its certificate, before it spreads.
- **Clone detection:** a headless browser screenshots the suspect page, without ever clicking or typing.
  It compares the screenshot with the real INEC sites using an image model (CLIP), and checks for INEC
  wording, the INEC logo, and forms asking for BVN, NIN, card numbers or PINs.
- **Campaigns:** sites built from the same phishing kit (same favicon, same scripts, same page
  structure) are grouped, so one report can cover a whole operation.
- **Takedown evidence packs:** once a team member confirms a site is fake, ShineEye builds a PDF with
  the screenshot, registration and hosting details, the kit fingerprint and where to report it. A human
  sends each report.

### 3. For the public: a dashboard

A public dashboard shows flagged domains, campaigns, takedown status and the official INEC links.
Suspect domains are shown "defanged" (`inec-pvc[.]xyz`) so nobody can click through to a scam. Every
page points people to the WhatsApp bot.

## Why it matters for elections

- It meets voters where scams reach them: WhatsApp, in their own language, by voice.
- It catches fake sites at birth, not after people have been robbed.
- It gives INEC, platforms, journalists and fact-checkers evidence they can act on, while a human
  stays in charge of every takedown.
- It is strictly defensive and non-partisan: it checks links and messages about INEC processes, never
  political content.
