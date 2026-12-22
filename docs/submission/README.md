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
| [Final checklist](CHECKLIST.md) | What was verified on 22 Dec, with the commit, and what could not be |
| [Demo script](demo-script.md) | A four-minute walk-through on fabricated data |
| [Datasheet](DATASHEET.md) | The frozen synthetic evaluation sets and the fabricated demo data |

**Reproduce everything offline:** `pytest -q` (tests), `shineeye demo` (end-to-end run on fabricated
sites, network off), `python eval/run_eval.py` (accuracy on the frozen test sets).

## Links

| | |
| --- | --- |
| Repository | https://github.com/celestial-zenny/shine-eye |
| Azure deployment (dashboard) | https://shineeye-dashboard.yellowbeach-bbd459ab.southafricanorth.azurecontainerapps.io |
| Same dashboard on Vercel | https://shine-eye-ng.vercel.app |

## ShineEye in one paragraph

ShineEye finds fake INEC websites soon after they go online and helps voters check a link before they
trust it. A hunter on Azure reads the public certificate logs every new HTTPS website must appear in,
scores each new address for INEC lookalikes, and groups fakes built from the same kit into campaigns.
Nothing is called fake until two people have reviewed it; confirmed fakes get a takedown evidence pack
for the registrar and host, recorded in a signed, hash-chained ledger anyone can verify. Voters can
forward a link, message or screenshot to the bot and get an answer as text and a voice note in English,
Pidgin, Hausa, Yoruba, Igbo, Fulfulde or Efik/Ibibio, or check an address in the browser without
sending it anywhere. The public dashboard shows confirmed fakes, takedowns, what people are checking
(counts of 10 or more only) and how accurate ShineEye is, with the margins of error. It stores nothing
about the people who use it and never touches INEC's own systems.

The demo script for a live walk-through or video is in [demo-script.md](demo-script.md).
