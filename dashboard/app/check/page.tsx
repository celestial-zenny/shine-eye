import type { Metadata } from "next";

import { LinkChecker } from "@/components/LinkChecker";
import { canonical } from "@/lib/site";

export const metadata: Metadata = {
  title: "Check a link: is it really INEC?",
  description:
    "Paste a link or a message and see whether its web address is an official INEC website or a lookalike. " +
    "The check runs in your browser; nothing you paste is sent anywhere.",
  alternates: canonical("/check"),
};

export default function CheckPage() {
  return (
    <>
      <h1>Check a link</h1>
      <p className="explain">
        Paste a link or a message. Your browser compares each web address with INEC&apos;s official list and looks for
        the tricks fake INEC sites use, with the same rules as the ShineEye browser extension. Nothing you paste
        leaves your browser, and the page is not opened.
      </p>
      <p className="notice">
        <strong>Under 18? Do this with a parent, guardian or teacher.</strong> This checks the address only. The
        WhatsApp bot can also read the message itself and answer with a voice note.
      </p>
      <LinkChecker />
    </>
  );
}
