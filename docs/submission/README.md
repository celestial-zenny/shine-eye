# ShineEye: submission for the #AI4Elections Hackathon 2026

**Track 4: Electoral Cybersecurity and Resilience. Team ShineEye:** Zenny (team lead and developer),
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

**Reproduce everything offline:** `pytest -q` (tests), `shineeye demo` (end-to-end run on fabricated
sites, network off), `python eval/run_eval.py` (accuracy on the frozen test sets).

## Links

| | |
| --- | --- |
| Repository | https://github.com/celestial-zenny/shine-eye |
| Azure deployment | Not deployed yet: the hackathon's Azure access had not arrived by 14 December 2026, 02:00 WAT. Everything is ready to deploy ([docs/azure.md](../azure.md)), and CI compiles the Azure templates and builds the container images on every change. |
| Public dashboard (Vercel, until Azure access arrives) | https://shine-eye-ng.vercel.app |

## ShineEye in one paragraph

Scammers copy INEC's websites and messages to steal voters' BVN, NIN, card details and "registration
fees". ShineEye fights this in three ways:
- **A WhatsApp bot** lets anyone forward a link or message and get a clear verdict in English, Pidgin,
  Hausa, Yoruba or Igbo. The verdict comes as a voice note and as text, with real recorded voices in
  English and Hausa.
- **A hunter** watches every new website certificate on the internet for INEC lookalikes. It screenshots
  suspect pages and compares them with the real INEC sites, then groups fakes run by the same scammers
  into campaigns.
- **Takedown evidence packs and a public dashboard** let a person confirm each fake and report it to the
  registrar and host. Journalists, fact-checkers and INEC can follow along.

Nothing personal is stored, nothing is sent automatically, and nothing ever touches INEC's own systems.
