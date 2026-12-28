"""The bot itself, independent of FastAPI: message in, reply (text and voice note) out."""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, replace
from pathlib import Path

from shineeye_hunter.bot.checker import Checker, PageScanner, RemoteScanner, Verdict
from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.bot.ocr import MAX_IMAGE_BYTES, DocumentReader, OcrUnavailable
from shineeye_hunter.bot.statements import BUNDLED as BUNDLED_STATEMENTS
from shineeye_hunter.bot.statements import StatementLibrary
from shineeye_hunter.bot.store import BotStore, PersistentRateLimiter, hash_sender
from shineeye_hunter.bot.transcribe import MAX_AUDIO_BYTES, SpeechTranscriber, TranscriptionUnavailable
from shineeye_hunter.bot.translations import Translations
from shineeye_hunter.bot.voice import ClipLibrary, VoiceNotes, speakable
from shineeye_hunter.bot.whatsapp import IncomingMessage

log = logging.getLogger(__name__)

CHECKABLE = {"text", "image", "video", "document", "button", "interactive"}  # kinds that can carry text
_DOMAIN = re.compile(r"\b[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}\b", re.IGNORECASE)


@dataclass
class Reply:
    text: str      # WhatsApp text message
    speech: str    # what the voice note says (model voice)
    language: str  # picks the voice
    clips: tuple[str, ...] = ()  # recorded clips that make up the voice note, in order
    buttons: tuple[tuple[str, str], ...] = ()  # (id, title) reply buttons; the text always says how to answer without them
    clips_only: bool = False  # voice note only from recorded clips, never the speech model (quiz questions)


_COMMAND = re.compile(r"^/([a-z]+)(?:@\w+)?\s*$", re.IGNORECASE)


def telegram_command(message: IncomingMessage) -> str | None:
    """"start", "help", "stop" or "quiz" for a Telegram command message (``/start``, ``/start@SomeBot``)."""
    if message.channel != "telegram":
        return None
    match = _COMMAND.match(message.text.strip())
    return match.group(1).lower() if match else None


_GREETINGS = frozenset({
    "hi", "hello", "hey", "yo", "hola",
    "good morning", "good afternoon", "good evening", "morning", "evening",
    "how far", "howfa", "sannu", "ina kwana", "barka",
    "bawo", "bawo ni", "e kaaro", "e kaasan", "e kaale",
    "ndewo", "kedu", "start", "help",
})


def is_greeting(text: str) -> bool:
    """True when ``text`` is a short greeting rather than a link or message to check."""
    cleaned = re.sub(r"[^\w\s]", "", text.strip().lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned in _GREETINGS


TRENDS_EVERY = 60.0  # seconds between rewrites of the weekly trends file


def trends_path(db: str) -> Path:
    """Publishable weekly counts, next to the bot's database (the hunter's sync reads this file only)."""
    return Path(db).with_name("trends.json")


def trainer_path(db: str) -> Path:
    """Publishable quiz counts, next to the bot's database (the hunter's sync reads this file only)."""
    return Path(db).with_name("trainer.json")


class Bot:
    def __init__(self, config: BotConfig, checker: Checker | None = None,
                 translations: Translations | None = None, sender=None,
                 voices: VoiceNotes | None = None, reader: DocumentReader | None = None,
                 transcriber: SpeechTranscriber | None = None, telegram=None) -> None:
        self.config = config
        self.store = BotStore(config.db, sender_days=config.sender_days, language_days=config.language_days)
        if checker is None:
            scanner = None
            if config.scan:
                scanner = (RemoteScanner(config.scanner_url) if config.scanner_url
                           else PageScanner(config.embedder, max_concurrent=config.max_scans))
            statements = None
            if config.statements:
                statements = StatementLibrary.load(BUNDLED_STATEMENTS, config.statements_path)
            checker = Checker(scanner=scanner, store=self.store, statements=statements)
        self.checker = checker
        self.translations = translations or Translations()
        self.limiter = PersistentRateLimiter(self.store, config.max_per_hour)
        self.sender = sender  # WhatsAppClient or anything with send_text() and send_voice()
        self.telegram = telegram  # TelegramClient, same methods; replies to messages from the Telegram channel
        if voices is None and config.reply_mode != "text":
            voices = VoiceNotes({code: self.translations.voice(code) for code in self.translations.languages},
                                clips=ClipLibrary())
        self.voices = voices
        if reader is None and config.ocr_endpoint and config.ocr_key:
            reader = DocumentReader(config.ocr_endpoint, config.ocr_key)
        self.reader = reader  # reads screenshots; None = only an image's caption is checked
        if transcriber is None and config.speech_endpoint and config.speech_key:
            transcriber = SpeechTranscriber(config.speech_endpoint, config.speech_key)
        self.transcriber = transcriber  # voice notes -> text; None = voice notes get "send text or a link"
        self._trends_written = float("-inf")
        self._quiz = None

    @property
    def quiz(self):
        if self._quiz is None:
            from shineeye_hunter.bot.quiz import Quiz

            self._quiz = Quiz(self.store, self.translations)
        return self._quiz

    def quiz_turn(self, who: str, message: IncomingMessage, language: str) -> Reply | None:
        """A quiz reply, or None when the message isn't part of a quiz (it is then checked as usual)."""
        from shineeye_hunter.bot.quiz import BUTTONS, parse_answer, start_audience

        text = message.text if message.kind in ("text", "button", "interactive") else ""
        audience = start_audience(text)
        if audience:
            body, lesson_id = self.quiz.start(who, audience, language)
            self.store.record(who, "QUIZ", language)
            log.info("quiz started sender=%s audience=%s", who, audience)
            return Reply(body, "", language, (f"trainer.{lesson_id}",), buttons=BUTTONS, clips_only=True)
        state = self.store.quiz_get(who)
        if state is None:
            return None
        given = parse_answer(text)
        if given is None:  # anything else ends the round and is checked as usual
            self.store.quiz_end(who)
            return None
        body, next_id = self.quiz.answer(who, state, given, language)
        self.store.record(who, "QUIZ", language)
        if next_id is None:
            self.write_trainer_results()
        return Reply(body, "", language, (f"trainer.{next_id}",) if next_id else (),
                     buttons=BUTTONS if next_id else (), clips_only=True)

    def client(self, message: IncomingMessage):
        """The client that replies on the message's channel (None: no replies are sent)."""
        return self.telegram if message.channel == "telegram" else self.sender

    def who(self, message: IncomingMessage) -> str:
        """Keyed hash of the sender. Telegram chat ids are prefixed so they never share a hash with a phone number."""
        ident = f"tg:{message.sender}" if message.channel == "telegram" else message.sender
        return hash_sender(ident, self.config.hash_salt)

    def transcribe(self, message: IncomingMessage, language: str | None) -> str:
        """Words in a received voice note; "" when it can't be transcribed. In memory only, never logged."""
        client = self.client(message)
        if (message.kind != "audio" or not message.media_id or self.transcriber is None
                or not hasattr(client, "download_media")):
            return ""
        try:
            data, mime_type = client.download_media(message.media_id, MAX_AUDIO_BYTES)
            return self.transcriber.transcribe(data, mime_type or message.mime_type, language)
        except TranscriptionUnavailable as exc:
            log.info("voice note not transcribed: %s", exc)
        except Exception as exc:
            log.info("voice note not transcribed: %s", type(exc).__name__)
        return ""

    def read_image(self, message: IncomingMessage) -> str:
        """Text in a received picture, from OCR; "" when there is none or it can't be read.

        The picture is downloaded into memory, read, and dropped. Nothing about it is logged except
        that reading failed and why (never its content).
        """
        client = self.client(message)
        if (message.kind != "image" or not message.media_id or self.reader is None
                or not hasattr(client, "download_media")):
            return ""
        try:
            data, mime_type = client.download_media(message.media_id, MAX_IMAGE_BYTES)
            return self.reader.read(data, mime_type or message.mime_type)
        except OcrUnavailable as exc:
            log.info("screenshot not read: %s", exc)
        except Exception as exc:
            log.info("screenshot not read: %s", type(exc).__name__)
        return ""

    def check(self, text: str, language: str | None = None, screenshot: bool = False) -> tuple[Verdict, str]:
        """Check ``text``; ``language`` (a picked reply language) beats detection. ``screenshot``: the
        text was read from a picture."""
        verdict = self.checker.check(text, screenshot=screenshot)
        if language:
            verdict.language = language
        return verdict, self.translations.reply(verdict.language, verdict.verdict, verdict.reasons)

    def language_command(self, who: str, text: str) -> str | None:
        """Reply to "language", "auto" or a language name; None for other messages."""
        command = self.translations.command(text)
        if command is None:
            return None
        action, code = command
        current = self.store.get_language(who) or self.checker.classifier.detect_language(text)
        if action == "menu":
            return self.translations.menu(current)
        if action == "auto":
            self.store.set_language(who, None)
            return self.translations.message(current, "language_auto")
        self.store.set_language(who, code)
        return self.translations.message(code, "language_set", language=self.translations.name(code))

    def respond(self, message: IncomingMessage) -> Reply:
        """Build the reply and record anonymous counts."""
        who = self.who(message)
        chosen = self.store.get_language(who)
        language = chosen or (self.checker.classifier.detect_language(message.text) if message.text else "en")

        def plain(text: str, lang: str = language, key: str | None = None) -> Reply:
            return Reply(text, speakable(text), lang, (f"messages.{key}",) if key else ())

        if not self.limiter.allow(who):
            log.info("rate limited sender=%s", who)
            return plain(self.translations.message(language, "rate_limited"), key="rate_limited")
        command = telegram_command(message)
        if command != "stop":
            quiz_reply = self.quiz_turn(who, message, language)
            if quiz_reply is not None:
                return quiz_reply
        if command is not None and command != "stop":  # /start, /help, and any command not known yet
            self.store.record(who, "LANGUAGE", chosen or "auto")
            log.info("welcome sender=%s", who)
            return plain(self.translations.message(language, "welcome"))
        if command == "stop":
            self.store.set_language(who, None)
            self.store.record(who, "LANGUAGE", "auto")
            log.info("stop sender=%s", who)
            return plain(self.translations.message(language, "stopped"))
        read_picture = False
        if message.kind == "image":
            # Check the caption and the text in the picture together.
            screenshot = self.read_image(message)
            read_picture = bool(screenshot)
            if screenshot:
                message = replace(message, text=f"{message.text}\n{screenshot}".strip())
                if not chosen:
                    language = self.checker.classifier.detect_language(message.text)
        heard = ""
        if message.kind == "audio":
            heard = self.transcribe(message, chosen)
            if heard:
                message = replace(message, kind="text", text=heard, media_id="", mime_type="")
                if not chosen:
                    language = self.checker.classifier.detect_language(heard)
        if message.kind not in CHECKABLE or not message.text.strip():
            self.store.record(who, "UNSUPPORTED", language)
            log.info("unsupported message sender=%s kind=%s", who, message.kind)
            return plain(self.translations.message(language, "unsupported"), key="unsupported")
        command_reply = self.language_command(who, message.text)
        if command_reply is not None:
            self.store.record(who, "LANGUAGE", self.store.get_language(who) or "auto")
            log.info("language command sender=%s", who)
            return plain(command_reply, self.store.get_language(who) or language)
        if message.kind == "text" and is_greeting(message.text):
            self.store.record(who, "LANGUAGE", chosen or "auto")
            self._maybe_write_trends()
            log.info("greeting sender=%s language=%s", who, language)
            welcome = self.translations.message(language, "welcome")
            menu = self.translations.menu(language)
            return plain(f"{welcome}\n\n{menu}")
        verdict, reply = self.check(message.text, chosen, screenshot=read_picture)
        self.store.record(who, verdict.verdict, verdict.language)
        self.record_trends(verdict)
        log.info("checked sender=%s verdict=%s language=%s links=%d",
                 who, verdict.verdict, verdict.language, len(verdict.links))
        # A line not yet translated would be read out in English by this language's voice, which is hard
        # to follow, so such a reply's voice note is spoken in English. Recorded clips still win when
        # every clip exists in the user's language.
        voice_language = verdict.language
        clips = self.translations.speech_clips(verdict.verdict, verdict.reasons)
        if (self.translations.untranslated(voice_language, verdict.verdict, verdict.reasons)
                and not (self.voices and self.voices.recorded(voice_language, clips))):
            voice_language = "en"
        speech = self.translations.speech(voice_language, verdict.verdict, verdict.reasons)
        if heard:  # show what was checked, so a mis-heard voice note is easy to spot
            shown = heard if len(heard) <= 300 else heard[:297].rstrip() + "…"
            shown = _DOMAIN.sub(lambda m: m.group(0).replace(".", "[.]"), shown)  # never a tappable link
            reply = f"🎙️ “{shown}”\n\n{reply}"
        if read_picture:  # say what happened to the picture, after the verdict (text reply only)
            reply = f"{reply}\n🖼️ {self.translations.message(verdict.language, 'screenshot_read')}"
        return Reply(reply, speech, voice_language, clips)

    def write_trainer_results(self) -> None:
        """Publishable quiz counts (per lesson, 10 or more answers only) beside the database, for the sync."""
        from shineeye_hunter.bot import trends
        from shineeye_hunter.bot.quiz import publishable

        try:
            trends.write_atomically(trainer_path(self.config.db), publishable(self.store.quiz_counts()))
        except Exception as exc:  # never stops a reply
            log.error("could not write trainer results: %s", type(exc).__name__)

    def _maybe_write_trends(self) -> None:
        from shineeye_hunter.bot import trends

        try:
            now = time.monotonic()
            if now - self._trends_written >= TRENDS_EVERY:
                self._trends_written = now
                trends.write_atomically(trends_path(self.config.db), trends.weekly(self.store.trend_rows()))
        except Exception as exc:  # counting must never stop a reply
            log.error("could not update trends: %s", type(exc).__name__)

    def record_trends(self, verdict) -> None:
        """Count the message's categories (never its text), and refresh the publishable weekly file."""
        from shineeye_hunter.bot import trends

        try:
            self.store.record_categories(trends.categories(verdict))
            self._maybe_write_trends()
        except Exception as exc:  # counting must never stop a reply
            log.error("could not update trends: %s", type(exc).__name__)

    def with_notice(self, reply: Reply) -> Reply:
        """SHINEEYE_NOTICE, the operator's one line of election-week news, goes under every text reply."""
        if not self.config.notice:
            return reply
        return Reply(f"{reply.text}\n\n📢 {self.config.notice}", reply.speech, reply.language, reply.clips)

    def busy(self, message: IncomingMessage) -> None:
        """Over SHINEEYE_BOT_MAX_QUEUE: a short text-only reply instead of a silent drop. No check, no voice."""
        try:
            language = (self.store.get_language(self.who(message))
                        or (self.checker.classifier.detect_language(message.text) if message.text else "en"))
            log.warning("busy: queue full, sent the busy reply")
            client = self.client(message)
            if client is not None:
                client.send_text(message.sender, self.translations.message(language, "busy"), reply_to=message.id)
        except Exception as exc:
            log.error("failed to send busy reply %s: %s", message.id, type(exc).__name__)

    def reply_to(self, message: IncomingMessage) -> str:
        """The reply text."""
        return self.respond(message).text

    def voice_note(self, reply: Reply) -> bytes | None:
        """OGG/Opus voice note for ``reply``, or None for a text-only reply."""
        if (self.config.reply_mode == "text" or self.voices is None
                or not self.voices.can_speak(reply.language, reply.clips)):
            return None
        if reply.clips_only and not self.voices.recorded(reply.language, reply.clips):
            return None
        try:
            return self.voices.render(reply.speech, reply.language, reply.clips)
        except Exception as exc:  # the text reply still goes out
            log.error("voice note failed language=%s: %s", reply.language, type(exc).__name__)
            return None

    def handle(self, message: IncomingMessage) -> None:
        """Reply on the message's channel: a voice note, then the text. Errors are logged without message content."""
        try:
            reply = self.with_notice(self.respond(message))
            client = self.client(message)
            if client is None:
                return
            sent_voice = False
            audio = self.voice_note(reply)
            if audio is not None:
                try:
                    client.send_voice(message.sender, audio, reply_to=message.id)
                    sent_voice = True
                except Exception as exc:
                    log.error("failed to send voice note %s: %s", message.id, type(exc).__name__)
            # Text goes too unless voice-only was asked for and worked: it carries the
            # English backup line, can be read in a noisy place and by deaf users.
            if reply.buttons and hasattr(client, "send_buttons"):
                try:
                    client.send_buttons(message.sender, reply.text, reply.buttons, reply_to=message.id)
                    return
                except Exception as exc:  # the text says how to answer without buttons
                    log.error("failed to send buttons %s: %s", message.id, type(exc).__name__)
            if not (sent_voice and self.config.reply_mode == "voice") or reply.buttons:
                client.send_text(message.sender, reply.text, reply_to=message.id)
        except Exception as exc:  # a background task has nobody to raise to
            log.error("failed to handle message %s: %s", message.id, type(exc).__name__)
