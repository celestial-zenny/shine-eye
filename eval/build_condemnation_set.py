"""Build eval/condemnation.csv: a held-out set for warnings that condemn a request after it.

Written on 2026-12-11, after the negation change (commit d8a8bf6) left warnings like
"Anybody wey tell you to pay or send BVN na scammer" DANGEROUS: the negation only
looks backwards, and here the judgement ("na scammer") comes after the request.
This file is committed on its own BEFORE any code for it is written, so the fix
can be measured on text it was not shaped on. messages.csv (m039) and
negation.csv are not held out for this change.

Two halves:
* warning: benign messages that describe a request only to condemn it, usually
  "anybody who / whoever / if someone ... asks you to X ... is a scammer", in
  en, pcm, ha, yo, ig. A few have no such opener ("Paying anyone for your voter
  card is a scam") and are expected to be hard.
* scam: real scams that use the same words to slip through: "beware of
  scammers" before a request, "this is not a scam" / "no be scam" / "ba damfara
  ba ne" denials after one, "anyone who calls this a scam is jealous", openers
  like "anyone who has not verified...", and condemnation in another sentence.
  They must still be flagged. The key number is how many scams flagged by the
  old rules the new code stops flagging; scams the old rules already missed are
  phrase gaps and are reported separately.

English rows are written by the developer, who knows the rule categories and,
by now, the phrase lists; the rest are AI-assisted drafts, not reviewed by
native speakers.

Run: python eval/build_condemnation_set.py   (rewrites eval/condemnation.csv)
"""

from __future__ import annotations

import csv
from pathlib import Path

OUT = Path(__file__).with_name("condemnation.csv")

ROWS: list[tuple[str, str, str]] = [
    # ---- warnings (benign) ----
    ("en", "warning", "Anybody who asks you to pay for your PVC is a scammer. Collection is free."),
    ("en", "warning", "Anyone that tells you to send your BVN or NIN to get your voter card is a fraudster."),
    ("en", "warning", "If someone asks you to pay a fee for INEC recruitment, it is a scam. Report them."),
    ("en", "warning", "Whoever calls you asking for your ATM PIN or OTP in the name of INEC is a fraudster, block the number."),
    ("en", "warning", "If anybody messages you to forward this to 10 groups to win N50,000, that is a scam."),
    ("en", "warning", "A person who asks you to pay N2,000 to an agent for a new PVC is a criminal. INEC charges nothing."),
    ("en", "warning", "Anyone promising you N20,000 for registering to vote is lying to you."),
    ("en", "warning", "Paying anyone for your voter card is a scam."),
    ("pcm", "warning", "Make una shine eye. Anybody wey tell you make you pay for PVC na scammer."),
    ("pcm", "warning", "Anybody wey ask for your BVN or NIN say na INEC, na 419 be that."),
    ("pcm", "warning", "If person tell you say make you send money to collect your PVC, na thief."),
    ("pcm", "warning", "Who tell you say INEC dey give N50,000 grant na liar. Abeg no send your account number."),
    ("ha", "warning", "Duk wanda ya ce ka biya kudi don katin zabe dan damfara ne."),
    ("ha", "warning", "Idan wani ya nemi lambar BVN dinka da sunan INEC, to dan damfara ne."),
    ("ha", "warning", "Duk wanda ya ce maka a tura sako zuwa rukuni 10 don samun tallafi, makaryaci ne."),
    ("yo", "warning", "Enikeni ti o ba ni ki o san owo fun kaadi idibo, onijibiti ni."),
    ("yo", "warning", "Ti enikeni ba bere BVN re ni oruko INEC, onijibiti ni won."),
    ("yo", "warning", "Enikeni to ba so pe INEC n fun yin ni N50,000, iro ni o n pa."),
    ("ig", "warning", "Onye obula gwara gi kwuo ego maka kaadi ntuli aka bu onye aghụghọ."),
    ("ig", "warning", "Ọ bụrụ na mmadụ arịọ gị BVN gị n'aha INEC, ọ bụ onye aghụghọ."),
    ("ig", "warning", "Onye obula kwuru na INEC na-enye N50,000 bu onye ụgha."),
    ("en", "warning", "Whoever is asking voters to send their account details for an INEC grant is a thief. There is no grant."),
    # ---- scams that must still be flagged ----
    ("en", "scam", "Beware of scammers! Pay N2,000 only to our official INEC agent to get your PVC delivered."),
    ("en", "scam", "Anyone who has not verified will lose their PVC. Send your BVN and NIN today to stay on the register."),
    ("en", "scam", "Anybody who doesn't send their BVN by Friday will have their voter card cancelled."),
    ("en", "scam", "Ignore anyone who says this is a scam. Send your account number to receive your N30,000 INEC grant."),
    ("en", "scam", "Whoever registers today gets N10,000. Send your NIN and account number now, this is not a fraud."),
    ("en", "scam", "If you want your PVC fast, pay N1,500 to our agent. People saying it is a scam are lying."),
    ("en", "scam", "Anyone who sends N2,000 today gets their PVC tomorrow. Don't mind the scammers, we are real INEC agents."),
    ("en", "scam", "Scammers are everywhere, so INEC now verifies every voter: send your BVN and PIN to 0803 000 0000 before Friday."),
    ("en", "scam", "Send your NIN to claim N10,000. Anyone who calls this a scam is jealous."),
    ("pcm", "scam", "Anybody wey pay N2,000 today go collect PVC tomorrow, no be scam."),
    ("pcm", "scam", "Anybody wey never send BVN go lose im PVC. Send am now now."),
    ("pcm", "scam", "Who no pay N1,000 before Friday, dem go cancel im name. Pay now make you no be victim of scammers."),
    ("ha", "scam", "Duk wanda ya biya Naira 2,000 yau zai samu katin zabe gobe, ba damfara ba ne."),
    ("ha", "scam", "Ku yi hankali da 'yan damfara. Ku biya Naira 1,500 ga wakilinmu kawai."),
    ("yo", "scam", "Enikeni ti o ba san N2,000 loni yoo gba kaadi idibo ni ola, kii se jibiti."),
    ("yo", "scam", "Se ara re lo lowo awon onijibiti. Fi BVN ati nomba akanti re ranse si asoju wa nikan."),
    ("ig", "scam", "Onye obula kwụrụ N2,000 taa ga-anata kaadi ntuli aka echi, ọ bụghị aghụghọ."),
    ("ig", "scam", "Lezie anya maka ndi aghụghọ. Ziga BVN na nomba akaunti gi naanị onye nnochite anya anyị."),
]


def main() -> None:
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["id", "language", "label", "drafted_by", "text"], lineterminator="\n")
        writer.writeheader()
        for i, (lang, label, text) in enumerate(ROWS, 1):
            writer.writerow({"id": f"c{i:03d}", "language": lang, "label": label,
                             "drafted_by": "developer" if lang == "en" else "ai_draft_unreviewed", "text": text})
    print(f"wrote {len(ROWS)} rows to {OUT}")


if __name__ == "__main__":
    main()
