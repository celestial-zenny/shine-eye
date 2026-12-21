# ShineEye: submission for the #AI4Elections Hackathon 2026

**Track 4: Electoral Cybersecurity and Resilience. Team ShineEye:** Ekuma Kelechi Azubuike (team lead and developer),
Nerissa (content and socials), Maryrose (writer), Prince (designer).

| Document | What it covers |
| --- | --- |
| [Problem and solution](problem-and-solution.md) | The problem, who it hurts, and what ShineEye does about it |
| [Technical notes](technical-notes.md) | Architecture, how each part works, Azure services, how to run it |
| [Testing evidence](testing.md) | What was tested, the real numbers, and the honest limits |
| [Privacy and safety note](privacy-and-safety.md) | What data we keep (almost none), safeguards, responsible-AI choices |
| [Threat model](threat-model.md) | STRIDE analysis, mitigations with code references, ranked residual risks, privacy metrics |
| [Model card](MODEL_CARD.md) | The four detectors, intended use, evaluation with confidence intervals, error costs, bias |
| [Safety and limitations](SAFETY_AND_LIMITATIONS.md) | Compliance checklist, risk register, known limits, conditions for further testing |
| [Datasheet](DATASHEET.md) | The frozen synthetic evaluation sets and the fabricated demo data |
| [Demo script](demo-script.md) | A timed 2-minute demo for live judging or a video |
| [Changelog](../../CHANGELOG.md) | What changed after 14 December |

**Reproduce everything offline:** `pytest -q` (tests), `shineeye demo` (end-to-end run on fabricated
sites, network off), `python eval/run_eval.py` (accuracy on the frozen test sets).

## Links

| | |
| --- | --- |
| Repository | https://github.com/celestial-zenny/shine-eye |
| Azure deployment (dashboard) | https://shineeye-dashboard.yellowbeach-bbd459ab.southafricanorth.azurecontainerapps.io |
| Same dashboard on Vercel | https://shine-eye-ng.vercel.app |

## ShineEye in one paragraph

Scammers copy INEC's websites and messages to steal voters' BVN, NIN, card details and "registration
fees". ShineEye fights this in three ways:
- **A WhatsApp and Telegram bot** lets anyone forward a link, message or screenshot and get a clear
  verdict in English, Pidgin, Hausa, Yoruba, Igbo, Fulfulde or Efik/Ibibio. The verdict comes as a
  voice note and as text, with voices recorded by native speakers in English, Hausa, Efik/Ibibio and
  Igala. `/check` does the same for a link in the browser, without sending anything, and a "spot the
  fake" quiz (`/learn`) trains people on made-up examples.
- **A hunter** watches every new website certificate on the internet for INEC lookalikes. It screenshots
  suspect pages and compares them with the real INEC sites, then groups fakes run by the same scammers
  into campaigns.
- **Takedown evidence packs and a public dashboard** let people confirm each fake and report it to the
  registrar and host. Two different reviewers must agree before a site is named or reported, and every
  step goes into a signed, hash-chained ledger anyone can verify (`/verify`).

Nothing personal is stored, nothing is sent automatically, and nothing ever touches INEC's own systems.
