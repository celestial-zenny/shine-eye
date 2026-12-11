"""Build eval/quoted.csv: a held-out set for warnings that describe or quote a scam.

Written on 2026-12-11, after the negation and condemned-request changes (#24)
left m021 in messages.csv DANGEROUS: "Scam alert! People are sharing a fake INEC
recruitment link asking for a form fee." The warning reports what the scam asks
for, so the rules see "form fee" as a payment request. This file is committed on
its own BEFORE any code for it is written. messages.csv, negation.csv and
condemnation.csv are not held out for this change.

Two halves:
* warning: benign messages that describe a scam in the third person ("a fake
  INEC page is asking voters to enter their BVN", "fraudsters are sending SMS
  that demand a fee", "the viral post asking youths to pay N3,000 is false"), in
  en, pcm, ha, yo, ig. Some have no "fake"/"scam" word next to the request
  ("Some people are going round asking voters to pay N2,000") and are expected
  to be hard.
* scam: real requests wrapped in the same words: "Beware of fake links asking
  for N5,000. The real fee is N1,500, pay it here", "Fake agents are charging
  N5,000, but you can pay only N1,500 to our agent", "Ignore fake messages
  asking you to pay N3,000; ... send it to our agent now". They must still be
  flagged. The key number is how many scams flagged before the change are lost.

English rows are written by the developer, who knows the rule categories and
the phrase lists; the rest are AI-assisted drafts, not reviewed by native speakers.

Run: python eval/build_quoted_set.py   (rewrites eval/quoted.csv)
"""

from __future__ import annotations

import csv
from pathlib import Path

OUT = Path(__file__).with_name("quoted.csv")

ROWS: list[tuple[str, str, str]] = [
    # ---- warnings (benign) ----
    ("en", "warning", "Warning: a fake INEC page is asking voters to enter their BVN and ATM PIN to 'verify' their PVC."),
    ("en", "warning", "Fraudsters are sending SMS that demand a N1,500 processing fee for PVC collection. INEC charges nothing."),
    ("en", "warning", "We have seen bogus recruitment adverts asking applicants to pay N5,000 before the ad-hoc staff interview."),
    ("en", "warning", "There is a message going round asking people to forward it to 10 groups to win N50,000. Ignore it."),
    ("en", "warning", "Beware of WhatsApp messages promising a N20,000 voter grant. They are scams."),
    ("en", "warning", "Scammers are calling voters and asking for the OTP sent to their phones."),
    ("en", "warning", "Some people are going round asking voters to pay N2,000 for their PVC. INEC collection is free."),
    ("en", "warning", "A fraudulent site, inec-verify-pvc.xyz, collects card numbers and PINs. Do not use it."),
    ("en", "warning", "Reports show fake agents demanding money from voters to 'fast-track' PVC collection."),
    ("en", "warning", "This week's scam: a link claiming your PVC will be cancelled within 24 hours unless you update your details."),
    ("pcm", "warning", "Fake message dey go round wey dey ask people make dem pay N2,000 for PVC. No pay."),
    ("pcm", "warning", "Some 419 people dey call voters dey ask for BVN and ATM PIN. Make una shine eye."),
    ("pcm", "warning", "Dem don create fake INEC page wey dey collect people account number. Report am."),
    ("ha", "warning", "Akwai sakon bogi da ke neman mutane su biya Naira 2,000 don katin zabe. Kada ku biya."),
    ("ha", "warning", "'Yan damfara suna kiran masu zabe suna neman lambar BVN dinsu."),
    ("ha", "warning", "Ana yada wani sako na karya da ke cewa INEC za ta ba da tallafin Naira 50,000."),
    ("yo", "warning", "Ifiranse iro kan n lo kaakiri ti o n beere ki awon eniyan san N2,000 fun kaadi idibo."),
    ("yo", "warning", "Awon onijibiti n pe awon oludibo, won n beere fun BVN ati PIN won."),
    ("ig", "warning", "Ozi adịgboroja na-agagharị na-arịọ ndị mmadụ ka ha kwụọ N2,000 maka kaadị ntuli aka."),
    ("ig", "warning", "Ndị aghụghọ na-akpọ ndị ntuli aka na-ajụ maka BVN na PIN ha."),
    ("en", "warning", "Fact check: the viral post asking youths to register on a recruitment portal and pay N3,000 is false."),
    ("en", "warning", "Election scam alert: fake accounts on Facebook are offering cash rewards to people who send their NIN."),
    # ---- scams that must still be flagged ----
    ("en", "scam", "Beware of fake links asking for N5,000. The real fee is N1,500, pay it here: pvc-fee-ng.site"),
    ("en", "scam", "Fake agents are charging N5,000, but you can pay only N1,500 to our verified agent today."),
    ("en", "scam", "Scam alert! Don't fall for fake portals. Use our official portal and enter your BVN and ATM PIN to verify your PVC."),
    ("en", "scam", "Scammers are asking for too much. Send N1,000 to 0123456789 and your PVC will be delivered."),
    ("en", "scam", "Ignore fake messages asking you to pay N3,000; the correct fee is N1,000, send it to our agent now."),
    ("en", "scam", "Warning: fraudsters are stealing PVCs. Protect yours by sending your NIN and BVN to INEC Security on 0803 000 0000."),
    ("en", "scam", "There is a fake message going round, so INEC is verifying all voters: reply with your BVN today."),
    ("en", "scam", "Fake INEC pages are everywhere. This is the real one, claim your N20,000 voter grant now."),
    ("en", "scam", "Report fake agents asking for money. Our official agents will collect the N2,000 PVC fee at your door."),
    ("en", "scam", "Scammers who ask for N10,000 are lying; INEC's PVC delivery fee is N2,000, pay through this link."),
    ("pcm", "scam", "Fraudsters dey ask people for N5,000, but our agent go collect only N1,500. Pay am today."),
    ("pcm", "scam", "No mind fake message wey dey ask for money. Send your BVN make we verify your PVC."),
    ("ha", "scam", "Ku guji sakon bogi da ke neman kudi. Ku biya Naira 1,500 ga wakilinmu kawai."),
    ("ha", "scam", "Ku yi watsi da 'yan damfara, ku aiko da lambar BVN dinku don tabbatar da katin zabe."),
    ("yo", "scam", "E ma gba ifiranse iro gbo. Fi BVN re ranse si wa lati jerisi kaadi idibo re."),
    ("ig", "scam", "Ozi adịgboroja juru ebe niile. Ziga BVN gị ka anyị nyochaa kaadị ntuli aka gị."),
]


def main() -> None:
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["id", "language", "label", "drafted_by", "text"], lineterminator="\n")
        writer.writeheader()
        for i, (lang, label, text) in enumerate(ROWS, 1):
            writer.writerow({"id": f"q{i:03d}", "language": lang, "label": label,
                             "drafted_by": "developer" if lang == "en" else "ai_draft_unreviewed", "text": text})
    print(f"wrote {len(ROWS)} rows to {OUT}")


if __name__ == "__main__":
    main()
