"""The bot itself, independent of FastAPI: message in, reply text out."""

from __future__ import annotations

import logging

from shineeye_hunter.bot.checker import Checker, PageScanner, Verdict
from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.bot.store import BotStore, RateLimiter, hash_sender
from shineeye_hunter.bot.translations import Translations
from shineeye_hunter.bot.whatsapp import IncomingMessage

log = logging.getLogger(__name__)

CHECKABLE = {"text", "image", "video", "document", "button"}  # kinds that can carry text


class Bot:
    def __init__(self, config: BotConfig, checker: Checker | None = None,
                 translations: Translations | None = None, sender=None) -> None:
        self.config = config
        self.store = BotStore(config.db)
        if checker is None:
            scanner = PageScanner(config.embedder, max_concurrent=config.max_scans) if config.scan else None
            checker = Checker(scanner=scanner, store=self.store)
        self.checker = checker
        self.translations = translations or Translations()
        self.limiter = RateLimiter(config.max_per_hour)
        self.sender = sender  # WhatsAppClient or anything with send_text(to, body, reply_to)

    def check(self, text: str) -> tuple[Verdict, str]:
        verdict = self.checker.check(text)
        return verdict, self.translations.reply(verdict.language, verdict.verdict, verdict.reasons)

    def reply_to(self, message: IncomingMessage) -> str:
        """Build the reply and record anonymous counts."""
        who = hash_sender(message.sender, self.config.hash_salt)
        language = self.checker.classifier.detect_language(message.text) if message.text else "en"
        if not self.limiter.allow(who):
            log.info("rate limited sender=%s", who)
            return self.translations.message(language, "rate_limited")
        if message.kind not in CHECKABLE or not message.text.strip():
            self.store.record(who, "UNSUPPORTED", language)
            log.info("unsupported message sender=%s kind=%s", who, message.kind)
            return self.translations.message(language, "unsupported")
        verdict, reply = self.check(message.text)
        self.store.record(who, verdict.verdict, verdict.language)
        log.info("checked sender=%s verdict=%s language=%s links=%d",
                 who, verdict.verdict, verdict.language, len(verdict.links))
        return reply

    def handle(self, message: IncomingMessage) -> None:
        """Reply over WhatsApp. Errors are logged without message content."""
        try:
            reply = self.reply_to(message)
            if self.sender is not None:
                self.sender.send_text(message.sender, reply, reply_to=message.id)
        except Exception as exc:  # a background task has nobody to raise to
            log.error("failed to handle message %s: %s", message.id, type(exc).__name__)
