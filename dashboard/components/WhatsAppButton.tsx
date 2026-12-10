import { whatsappLink } from "@/lib/format";

/** The main call to action on every page: check a link with the WhatsApp bot. There is no web form. */
export function WhatsAppButton() {
  const href = whatsappLink(process.env.SHINEEYE_WHATSAPP_NUMBER);
  if (!href) {
    console.warn("SHINEEYE_WHATSAPP_NUMBER is not set; the WhatsApp button is hidden");
    return null;
  }
  return (
    <p className="cta">
      <a className="cta-button" href={href} rel="noopener" aria-describedby="cta-note">
        Check a link on WhatsApp
      </a>
      <span id="cta-note" className="cta-note">
        Forward a suspicious link or message. The bot replies with a voice note and text in English, Pidgin, Hausa,
        Yoruba or Igbo.
      </span>
    </p>
  );
}
