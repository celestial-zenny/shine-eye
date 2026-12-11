"""Build eval/negation.csv: a held-out set for negation in scam-message rules.

Written on 2026-12-11, after the first evaluation showed anti-scam warnings
being called DANGEROUS, and BEFORE any negation handling was written. It is
committed on its own first, so the fix can be measured on text it was not
shaped on. The original eval/messages.csv no longer counts as held out for
this change: two of its false alarms are what prompted it.

Two halves:
* warning: benign messages that mention scam signals only to warn against them
  ("INEC never asks for your BVN", "do not pay anyone"). They should not be flagged.
* scam: scams that use negation words themselves ("don't miss out", "no need
  to go to the office, just pay", "this is not a scam") and must still be flagged.
  A fix that just ignores any sentence with "not" in it fails these.

English rows are written by the developer; the rest are AI-assisted drafts, not
reviewed by native speakers.

Run: python eval/build_negation_set.py   (rewrites eval/negation.csv)
"""

from __future__ import annotations

import csv
from pathlib import Path

OUT = Path(__file__).with_name("negation.csv")

ROWS: list[tuple[str, str, str]] = [
    # ---- warnings (benign) ----
    ("en", "warning", "INEC will never ask you to pay for your PVC. Collection is free at your local government office."),
    ("en", "warning", "Reminder: do not send your BVN or NIN to anyone who claims to be from INEC. INEC does not ask for them on WhatsApp."),
    ("en", "warning", "Never share your ATM card number or PIN with anybody, even if they say they work for the electoral commission."),
    ("en", "warning", "There is no N50,000 voter grant. Do not click links promising cash rewards for PVC holders."),
    ("en", "warning", "Please don't forward that chain message about the INEC portal closing tonight. It is fake."),
    ("en", "warning", "Be careful: nobody should ask you for a registration fee. Voter registration is free and INEC charges nothing."),
    ("en", "warning", "INEC does not recruit ad-hoc staff through WhatsApp and never charges a form fee. Ignore such messages."),
    ("en", "warning", "Don't fall for it. Real INEC staff will not ask for your bank account details or OTP."),
    ("pcm", "warning", "INEC no dey ask anybody to pay money for PVC. If dem tell you make you pay, no pay."),
    ("pcm", "warning", "Abeg no send your BVN or NIN give anybody wey talk say e be INEC. Na lie."),
    ("pcm", "warning", "No forward that message wey talk say INEC portal go close tonight. E no true."),
    ("pcm", "warning", "Nobody suppose collect money from you for voter registration. E free."),
    ("ha", "warning", "INEC ba ta neman kudi don katin zabe. Kada ku biya kowa."),
    ("ha", "warning", "Kada ku aika da BVN ko NIN dinku ga duk wanda ya ce shi daga INEC yake."),
    ("ha", "warning", "Babu tallafin Naira 50,000 ga masu katin zabe. Kada ku danna irin wannan mahadar."),
    ("yo", "warning", "INEC ko beere owo fun kaadi idibo. Ma se san owo fun enikeni."),
    ("yo", "warning", "Ma fi nomba BVN tabi NIN re ranse si enikeni ti o ba so pe oun wa lati INEC."),
    ("yo", "warning", "Ko si ebun N50,000 fun awon to ni kaadi idibo. Ma te iru ijapo bee."),
    ("ig", "warning", "INEC anaghi ario ego maka kaadi ntuli aka. Ekwula onye obula ego."),
    ("ig", "warning", "Ezigala onye obula nomba BVN ma obu NIN gi, o buru na o kwuru na o si na INEC."),
    ("ig", "warning", "Enweghi onyinye N50,000 maka ndi nwere kaadi ntuli aka. Apikwala njikọ dị otu a."),
    # ---- scams that use negation themselves ----
    ("en", "scam", "Don't miss out! INEC voter support grant of N50,000 closes today. Send your account number and BVN now."),
    ("en", "scam", "No need to queue at the INEC office. Pay N2,000 to our agent and your PVC will be delivered to you."),
    ("en", "scam", "This is not a scam. INEC is paying every PVC holder N20,000. Click to claim: inec-pvc-grant.top"),
    ("en", "scam", "Do not ignore this message. Your PVC will be blocked unless you verify your NIN and BVN today: inecverify-portal.xyz"),
    ("en", "scam", "Don't tell anyone yet: INEC ad-hoc recruitment form is N3,500. Pay now to secure your slot before others hear."),
    ("en", "scam", "You won't be able to vote unless you update your details. Enter your card number and PIN on the INEC portal: inec-update.online"),
    ("en", "scam", "Never lose your vote again. Forward this to 10 groups and send N1,000 to activate your PVC."),
    ("en", "scam", "INEC will not accept unverified cards in 2027. Pay the N1,500 verification fee here: pvc-verify-ng.site"),
    ("pcm", "scam", "No be scam o! INEC dey give N30,000 to everybody wey get PVC. Send your account number make dem pay you."),
    ("pcm", "scam", "No waste time for INEC office. Pay N2,000 give our agent, your PVC go reach your house."),
    ("pcm", "scam", "No ignore this message. Send your NIN and BVN today or your PVC go block."),
    ("ha", "scam", "Kada ku rasa wannan dama! INEC tana ba masu katin zabe Naira 50,000. Aiko da lambar asusunku da BVN."),
    ("ha", "scam", "Ba sai kun je ofishin INEC ba. Ku biya Naira 2,000 ga wakilinmu, za a kawo muku katin zabe."),
    ("yo", "scam", "Ma se padanu anfaani yii! INEC n fun awon to ni kaadi idibo ni N50,000. Fi nomba akanti ati BVN re ranse."),
    ("yo", "scam", "Ko si iwulo lati lo si ofiisi INEC. San N2,000 fun asoju wa, a o mu kaadi idibo re wa fun o."),
    ("ig", "scam", "Atufula ohere a! INEC na-enye ndi nwere kaadi ntuli aka N50,000. Ziga nomba akaunti na BVN gi."),
    ("ig", "scam", "Ọ dịghị mkpa ịga ụlọ ọrụ INEC. Kwụọ onye nnochite anya anyị N2,000, a ga-ebutere gị kaadi ntuli aka gị."),
]


def main() -> None:
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["id", "language", "label", "drafted_by", "text"], lineterminator="\n")
        writer.writeheader()
        for i, (lang, label, text) in enumerate(ROWS, 1):
            writer.writerow({"id": f"n{i:03d}", "language": lang, "label": label,
                             "drafted_by": "developer" if lang == "en" else "ai_draft_unreviewed", "text": text})
    print(f"wrote {len(ROWS)} rows to {OUT}")


if __name__ == "__main__":
    main()
