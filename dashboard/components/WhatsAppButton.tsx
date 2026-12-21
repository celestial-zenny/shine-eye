import { telegramLink, whatsappLink } from "@/lib/format";

/** The main call to action on every page: check a link with the bot on WhatsApp (and Telegram when set). No web form. */
export function WhatsAppButton() {
  const href = whatsappLink(process.env.SHINEEYE_WHATSAPP_NUMBER);
  const telegram = telegramLink(process.env.SHINEEYE_TELEGRAM_USERNAME);
  if (!href) console.warn("SHINEEYE_WHATSAPP_NUMBER is not set; the WhatsApp button is hidden");
  if (!href && !telegram) return null;
  return (
    <p className="cta">
      {href && (
        <a className="cta-button" href={href} rel="noopener" aria-describedby="cta-note">
          Check a link on WhatsApp
        </a>
      )}
      {telegram && (
        <a className="cta-button cta-secondary" href={telegram} rel="noopener" aria-describedby="cta-note">
          Check on Telegram
        </a>
      )}
      <span id="cta-note" className="cta-note">
        Forward a suspicious link or message. The bot replies with a voice note and text in English, Pidgin, Hausa,
        Yoruba or Igbo.
      </span>
    </p>
  );
}
