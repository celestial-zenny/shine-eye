import { whatsappLink } from "@/lib/format";

/** The main call to action on every page: check a link with the WhatsApp bot. There is no web form. */
export function WhatsAppButton() {
  const href = whatsappLink(process.env.SHINEEYE_WHATSAPP_NUMBER);
  if (!href) {
    console.warn("SHINEEYE_WHATSAPP_NUMBER is not set; the WhatsApp button is hidden");
    return null;
  }
  return (
    <div className="cta">
      <a className="cta-button" href={href} rel="noopener">
        Check a link on WhatsApp
      </a>
      <p className="cta-note">
        Forward a suspicious link or message to the ShineEye bot. It replies with a voice note and text in English,
        Pidgin, Hausa, Yoruba or Igbo.
      </p>
    </div>
  );
}
