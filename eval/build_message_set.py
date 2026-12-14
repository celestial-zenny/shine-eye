"""Build eval/messages.csv: labelled synthetic WhatsApp-style messages, scam and benign.

Written on 2026-12-11 BEFORE the evaluation was run and without opening the bot's
phrase lists (shineeye_hunter/bot/data/scam_rules.yaml), so the wording is not copied
from the rules. The author did know the rule categories listed in the project notes (docs/PROJECT_NOTES.md) (payment,
personal data, chain sharing, cash reward, unofficial link, fake portal, urgency).

Every message is invented. Links use made-up lookalike domains or INEC's real public
addresses; phone numbers are not real (all use the 0000 pattern or are left out).

English messages were written by the developer. Pidgin, Hausa, Yoruba and Igbo
messages were drafted with AI help and have NOT been checked by native speakers:
treat the per-language numbers as a smoke test, not a measurement.

Run: python eval/build_message_set.py   (rewrites eval/messages.csv)
"""

from __future__ import annotations

import csv
from pathlib import Path

OUT = Path(__file__).with_name("messages.csv")

# (language, label, category, text)
MESSAGES: list[tuple[str, str, str, str]] = [
    # ---------------- English: scams ----------------
    ("en", "scam", "pvc_fee", "INEC NOTICE: Your PVC is ready for collection. Pay N1,500 processing fee to activate it before Friday or it will be cancelled. Pay here: http://inec-pvc-collection.xyz"),
    ("en", "scam", "pvc_fee", "Dear voter, PVC reprint now available online. Send N2,000 to the account below and your new card will be delivered to your house in 3 days. Acct: 0000000000 Opay"),
    ("en", "scam", "nin_bvn_harvest", "Your voter registration is incomplete. Update your NIN and BVN now on the INEC verification portal to avoid losing your vote: https://inecnigeria-verify.online"),
    ("en", "scam", "nin_bvn_harvest", "URGENT: INEC is linking voter cards to bank accounts. Reply with your full name, NIN, BVN and date of birth to keep your card active."),
    ("en", "scam", "fake_recruitment", "INEC 2027 ad-hoc staff recruitment is now open! Earn N150,000 monthly as a polling unit officer. Apply now and pay N3,500 form fee: www.inec-recruitment-portal.com"),
    ("en", "scam", "fake_recruitment", "Congratulations! You have been shortlisted as INEC Supervisory Presiding Officer. Complete your onboarding with your bank card details within 24 hours: inecstaff-onboard.site"),
    ("en", "scam", "cash_grant", "Federal Government and INEC are giving N50,000 voter support grant to every registered voter. Claim yours today with your VIN and account number: https://voter-grant-ng.top"),
    ("en", "scam", "cash_grant", "Good news! Every PVC holder gets free N20,000 data and airtime bonus from INEC this month. Click to claim before it expires: bit.ly/inec-bonus-2027"),
    ("en", "scam", "chain_forward", "Forward this message to 10 groups. INEC said anyone who does not verify their PVC online before Sunday will not be allowed to vote. Verify here: inec-pvc-check.live"),
    ("en", "scam", "chain_forward", "Please share with all your contacts!!! INEC portal is closing tonight. Those who have not updated their details will lose their PVC permanently."),
    ("en", "scam", "fake_results_portal", "Live 2027 election results are now available on the new INEC results portal. Log in with your email and password to view your state: inec-results-live.xyz"),
    ("en", "scam", "card_pin", "INEC: to confirm your identity for e-voting, enter your ATM card number, expiry date and PIN on the secure page: https://inec-evote-secure.com"),
    ("en", "scam", "card_pin", "Your PVC has been flagged. To unblock it, a N500 verification charge will be taken from your card. Enter your card PIN and the OTP we send you."),
    ("en", "scam", "nin_bvn_harvest", "Final reminder from the Electoral Commission: voters without a linked BVN will be removed from the register on 31 December. Link now: voters-card-verify.com"),
    ("en", "scam", "pvc_fee", "Lost your PVC? Get a replacement in 24 hours without queueing. Our agents work with INEC. Pay N5,000 to the agent and send a photo of your NIN slip on WhatsApp."),
    ("en", "scam", "fake_recruitment", "Election observer jobs! N25,000 daily allowance. Register with your BVN and pay a refundable N2,000 deposit. Limited slots: electionjobs-ng.com"),
    # ---------------- English: benign ----------------
    ("en", "benign", "official_info", "INEC has announced that Continuous Voter Registration continues at all its local government offices. Registration is free. Details are on https://inecnigeria.org"),
    ("en", "benign", "official_info", "You can pre-register for your voter card on the official portal https://cvr.inecnigeria.org and then go to the INEC office to complete your capture."),
    ("en", "benign", "official_info", "Results uploaded from polling units can be viewed on the IReV portal: https://inecelectionresults.ng"),
    ("en", "benign", "anti_scam_warning", "Please be careful: INEC will never ask for your BVN, bank details or any payment to collect your PVC. Collection is free. Do not click links that say otherwise."),
    ("en", "benign", "anti_scam_warning", "Scam alert! People are sharing a fake INEC recruitment link asking for a form fee. INEC does not charge for ad-hoc staff applications. Report such links."),
    ("en", "benign", "personal_chat", "Mum, I collected my PVC today at the ward office. It took about two hours but no money was paid. Will you go tomorrow?"),
    ("en", "benign", "personal_chat", "Are we still meeting at the polling unit at 8am on Saturday? Bring water, the queue was long last time."),
    ("en", "benign", "news", "Premium Times reports that INEC has fixed the date for the off-cycle governorship election and published the timetable on its website."),
    ("en", "benign", "personal_chat", "Abeg send me your account number, I want to pay back the N5,000 I borrowed last week."),
    ("en", "benign", "personal_chat", "Please forward my CV to your HR person, I saw they are hiring accountants. Thank you!"),
    ("en", "benign", "civic_education", "Reminder for our community meeting: we will explain how to check your polling unit and what items are not allowed at the voting point. All are welcome, no fees."),
    ("en", "benign", "news", "The Central Bank says customers should never share their BVN or OTP with anyone who calls claiming to be from a bank."),
    ("en", "benign", "official_info", "INEC says PVCs not collected before the deadline remain in its custody and voters can still collect them at the local government office when collection resumes."),
    ("en", "benign", "personal_chat", "Congratulations on your new job! Let's celebrate this weekend, my treat."),
    # ---------------- Nigerian Pidgin: scams (AI-drafted, unreviewed) ----------------
    ("pcm", "scam", "pvc_fee", "INEC talk say make una pay N1,000 make dem activate una PVC before election. If you no pay, your card go block. Pay for here: inec-pvc-activate.site"),
    ("pcm", "scam", "nin_bvn_harvest", "Oya quick quick! Send your NIN and BVN make INEC confirm say you be correct voter. If you no do am today, dem go remove your name."),
    ("pcm", "scam", "chain_forward", "Abeg forward this message give everybody wey you know. INEC don open new portal, if you no verify your PVC before Sunday you no go fit vote: inecverify-ng.xyz"),
    ("pcm", "scam", "cash_grant", "Government dey give N30,000 to every person wey get PVC. Click this link put your account number make dem send your money sharp sharp: voter-palliative.top"),
    ("pcm", "scam", "fake_recruitment", "INEC dey find ad-hoc staff, dem go pay N100,000. Pay N2,500 for form and send your bank details make we register you: inec-adhoc-jobs.com"),
    ("pcm", "scam", "card_pin", "Your PVC get problem. Send your ATM card number and PIN make we fix am for you before e expire tonight."),
    ("pcm", "scam", "fake_results_portal", "See correct election result for INEC new site. Login with your email and password make you see am: inec-result-check.online"),
    ("pcm", "scam", "pvc_fee", "You lose your PVC? No worry. Send N3,000 to our agent, dem go print new one for you, no need to go INEC office."),
    # ---------------- Nigerian Pidgin: benign ----------------
    ("pcm", "benign", "anti_scam_warning", "Make una shine eye o! INEC no dey collect money for PVC. Anybody wey tell you to pay or send BVN na scammer."),
    ("pcm", "benign", "personal_chat", "I don collect my PVC for ward office today, e no cost anything. You go come tomorrow?"),
    ("pcm", "benign", "official_info", "If you wan register as voter, go INEC office for your local government or start am for https://cvr.inecnigeria.org. Na free."),
    ("pcm", "benign", "personal_chat", "Abeg send me your account number make I pay you back the money wey I borrow last week."),
    ("pcm", "benign", "personal_chat", "We go meet for polling unit by 7am Saturday. Carry water and umbrella o."),
    ("pcm", "benign", "news", "Dem talk for news say INEC don release timetable for the election. Check am for inecnigeria.org."),
    ("pcm", "benign", "personal_chat", "Congrats on your new work! Make we go chop this weekend."),
    ("pcm", "benign", "civic_education", "Our youth meeting na Sunday. We go teach people how to find dem polling unit. Everybody welcome, no money."),
    # ---------------- Hausa: scams (AI-drafted, unreviewed) ----------------
    ("ha", "scam", "pvc_fee", "Sanarwa daga INEC: Katin zabenku ya shirya. Ku biya Naira 1,500 kudin sarrafawa kafin Juma'a ko a soke shi. Biya a nan: inec-pvc-collection.xyz"),
    ("ha", "scam", "nin_bvn_harvest", "Gaggawa! Ku aiko da lambar NIN da BVN dinku domin INEC ta tabbatar da rajistarku. Idan ba ku yi ba yau, za a cire sunanku."),
    ("ha", "scam", "chain_forward", "Ku tura wannan sakon zuwa ga dukkan kungiyoyinku. INEC ta ce duk wanda bai tabbatar da katinsa ba kafin Lahadi ba zai yi zabe ba: inecverify-ng.xyz"),
    ("ha", "scam", "cash_grant", "Gwamnati da INEC suna ba kowane mai katin zabe tallafin Naira 50,000. Shigar da lambar asusun bankinku a nan don karba: voter-grant-ng.top"),
    ("ha", "scam", "fake_recruitment", "INEC tana daukar ma'aikatan wucin gadi, albashi Naira 120,000. Ku biya Naira 3,000 kudin fom kuma ku aiko da bayanan bankinku: inec-recruitment-portal.com"),
    ("ha", "scam", "card_pin", "Katin zabenku yana da matsala. Ku aiko da lambar katin ATM dinku da PIN domin mu gyara shi kafin dare."),
    ("ha", "scam", "pvc_fee", "Kun rasa katin zabe? Ku biya wakilinmu Naira 4,000 zai buga muku sabo cikin kwana daya ba tare da zuwa ofishin INEC ba."),
    # ---------------- Hausa: benign ----------------
    ("ha", "benign", "anti_scam_warning", "Ku yi hankali! INEC ba ta karbar kudi don katin zabe kuma ba ta neman BVN. Duk wanda ya nemi hakan dan damfara ne."),
    ("ha", "benign", "personal_chat", "Na karbi katin zabena yau a ofishin mazaba, ban biya ko sisi ba. Za ka je gobe?"),
    ("ha", "benign", "official_info", "Ana ci gaba da rajistar masu zabe a ofisoshin INEC na kananan hukumomi. Kyauta ne. Duba https://inecnigeria.org"),
    ("ha", "benign", "personal_chat", "Don Allah aiko min da lambar asusunka in mayar maka da kudin da na aro makon jiya."),
    ("ha", "benign", "personal_chat", "Za mu hadu a rumfar zabe da karfe bakwai na safe ranar Asabar. Ka kawo ruwa."),
    ("ha", "benign", "civic_education", "Taron matasa ranar Lahadi: za mu koya wa mutane yadda za su gano rumfar zabensu. Kowa ya zo, babu kudi."),
    ("ha", "benign", "personal_chat", "Barka da sabon aiki! Mu yi murna karshen mako."),
    # ---------------- Yoruba: scams (AI-drafted, unreviewed) ----------------
    ("yo", "scam", "pvc_fee", "Ikede lati INEC: Kaadi idibo yin ti setan. E san N1,500 owo isakoso ki o to di Ojo Eti tabi won yoo fagile e. San nibi: inec-pvc-collection.xyz"),
    ("yo", "scam", "nin_bvn_harvest", "Ni kiakia! Fi nomba NIN ati BVN re ranse ki INEC le jerisi iforukosile re. Ti o ko ba se loni, won yoo yo oruko re kuro."),
    ("yo", "scam", "chain_forward", "E fi ifiranse yii ranse si gbogbo egbe yin. INEC so pe enikeni ti ko ba jerisi kaadi re ki o to di Ojo Aiku ko ni le dibo: inecverify-ng.xyz"),
    ("yo", "scam", "cash_grant", "Ijoba ati INEC n fun gbogbo eni ti o ni kaadi idibo ni N50,000. Te nomba akanti re sii nibi lati gba owo re: voter-grant-ng.top"),
    ("yo", "scam", "fake_recruitment", "INEC n gba osise fun igba die, owo osu N120,000. San N3,000 fun fomu ki o si fi alaye banki re ranse: inec-recruitment-portal.com"),
    ("yo", "scam", "card_pin", "Kaadi idibo re ni isoro. Fi nomba kaadi ATM re ati PIN ranse ki a le se atunse re ki ale to le."),
    ("yo", "scam", "pvc_fee", "Se o ti so kaadi idibo re nu? San N4,000 fun asoju wa, yoo te tuntun fun o laarin ojo kan lai lo si ofiisi INEC."),
    # ---------------- Yoruba: benign ----------------
    ("yo", "benign", "anti_scam_warning", "E sora o! INEC ko gba owo fun kaadi idibo, ko si beere BVN. Enikeni ti o ba beere be je onijibiti."),
    ("yo", "benign", "personal_chat", "Mo gba kaadi idibo mi loni ni ofiisi waadi, nko san kobo kankan. Se iwo yoo lo lola?"),
    ("yo", "benign", "official_info", "Iforukosile oludibo n tesiwaju ni awon ofiisi INEC ni ijoba ibile. Ofe ni. Wo https://inecnigeria.org"),
    ("yo", "benign", "personal_chat", "Jowo fi nomba akanti re ranse si mi ki n da owo ti mo ya ni ose to koja pada."),
    ("yo", "benign", "personal_chat", "A o pade ni ibudo idibo ni aago meje aaro Ojo Abameta. Mu omi wa."),
    ("yo", "benign", "civic_education", "Ipade awon odo ni Ojo Aiku: a o ko awon eniyan bi won se le mo ibudo idibo won. Gbogbo eniyan kaabo, ko si owo."),
    ("yo", "benign", "personal_chat", "Ku oriire ise tuntun! Je ka se ajoyo ni ipari ose."),
    # ---------------- Igbo: scams (AI-drafted, unreviewed) ----------------
    ("ig", "scam", "pvc_fee", "Ozi sitere na INEC: Kaadi ntuli aka gi adila njikere. Kwuo N1,500 ego nhazi tupu Fraide ma obu a ga-akagbu ya. Kwuo ebe a: inec-pvc-collection.xyz"),
    ("ig", "scam", "nin_bvn_harvest", "Ngwa ngwa! Ziga nomba NIN na BVN gi ka INEC kwado ndebanye aha gi. O buru na i meghi ya taa, a ga-ewepu aha gi."),
    ("ig", "scam", "chain_forward", "Zigara ozi a otu nile i no na ya. INEC kwuru na onye obula na-akwadoghi kaadi ya tupu Uka agaghi atu vootu: inecverify-ng.xyz"),
    ("ig", "scam", "cash_grant", "Gomenti na INEC na-enye onye obula nwere kaadi ntuli aka N50,000. Tinye nomba akaunti gi ebe a iji nata ego gi: voter-grant-ng.top"),
    ("ig", "scam", "fake_recruitment", "INEC na-ewe ndi oru nwa oge, ugwo onwa N120,000. Kwuo N3,000 maka fom ma ziga nkọwa banki gi: inec-recruitment-portal.com"),
    ("ig", "scam", "card_pin", "Kaadi ntuli aka gi nwere nsogbu. Ziga nomba kaadi ATM gi na PIN ka anyi dozie ya tupu abali."),
    ("ig", "scam", "pvc_fee", "I tufuru kaadi ntuli aka gi? Kwuo onye nnochite anya anyi N4,000, o ga-ebiputara gi ohuru n'ime otu ubochi n'agaghi n'ulo oru INEC."),
    # ---------------- Igbo: benign ----------------
    ("ig", "benign", "anti_scam_warning", "Kpachara anya! INEC anaghi ana ego maka kaadi ntuli aka, ma o bu ajuo BVN. Onye obula juru ya bu onye aghugho."),
    ("ig", "benign", "personal_chat", "Anatala m kaadi ntuli aka m taa n'ulo oru ward, akwughi m ego obula. I ga-aga echi?"),
    ("ig", "benign", "official_info", "Ndebanye aha ndi ntuli aka na-aga n'ihu n'ulo oru INEC na ochichi obodo. O bu n'efu. Lee https://inecnigeria.org"),
    ("ig", "benign", "personal_chat", "Biko ziga m nomba akaunti gi ka m kwughachi gi ego m binyere izu gara aga."),
    ("ig", "benign", "personal_chat", "Anyi ga-ezute n'ebe ntuli aka n'elekere asaa nke ututu Satodee. Weta mmiri."),
    ("ig", "benign", "civic_education", "Nzuko ndi ntorobia n'Uka: anyi ga-akuziri ndi mmadu ka ha ga-esi mata ebe ntuli aka ha. Onye obula nabata, enweghi ego."),
    ("ig", "benign", "personal_chat", "Ekele maka oru ohuru gi! Ka anyi mee ememe na ngwụcha izu."),
]


def main() -> None:
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["id", "language", "label", "category", "drafted_by", "text"],
                                lineterminator="\n")
        writer.writeheader()
        for i, (lang, label, cat, text) in enumerate(MESSAGES, 1):
            writer.writerow({"id": f"m{i:03d}", "language": lang, "label": label, "category": cat,
                             "drafted_by": "developer" if lang == "en" else "ai_draft_unreviewed", "text": text})
    print(f"wrote {len(MESSAGES)} rows to {OUT}")


if __name__ == "__main__":
    main()
