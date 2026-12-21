import type { Metadata } from "next";
import Link from "next/link";

import { Trainer } from "@/components/Trainer";
import { canonical } from "@/lib/site";

export const metadata: Metadata = {
  title: "Spot the fake: practise on made-up election messages",
  description:
    "Five quick real-or-fake questions for voters, ad-hoc staff applicants, corps members and polling staff. " +
    "Everything runs in your browser; nothing is sent anywhere.",
  alternates: canonical("/learn"),
};

export default function LearnPage() {
  return (
    <>
      <h1>Spot the fake</h1>
      <p className="explain">
        Five quick questions: is the message real or fake? Every example is made up, and the links in the fake ones
        use reserved names that lead nowhere. The same practice runs on WhatsApp: send <code>quiz</code> to the bot.
      </p>
      <p className="notice">
        <strong>Under 18? Do this with a parent, guardian or teacher.</strong> Nothing you do here leaves your
        browser: this page sends no data and keeps only your best score, on this device.
      </p>
      <Trainer />
      <p>
        <Link href="/learn/results" prefetch={false}>How people do on each question</Link>
        {" "}(from the WhatsApp quiz, counts only).
      </p>
    </>
  );
}
