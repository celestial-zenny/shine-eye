"""Bot settings, read from environment variables only."""

from __future__ import annotations

import logging
import os
import secrets
from dataclasses import dataclass, field

log = logging.getLogger(__name__)


def _flag(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() not in {"0", "false", "no", "off", ""}


def _reply_mode(value: str) -> str:
    from shineeye_hunter.bot.voice import REPLY_MODES

    mode = value.strip().lower().replace(" ", "")
    if mode not in REPLY_MODES:
        log.warning("SHINEEYE_BOT_REPLY=%r is not one of %s; using voice+text", value, ", ".join(REPLY_MODES))
        return "voice+text"
    return mode


@dataclass
class BotConfig:
    verify_token: str = ""      # WHATSAPP_VERIFY_TOKEN: your choice, also entered in the Meta app dashboard
    access_token: str = ""      # WHATSAPP_ACCESS_TOKEN
    phone_number_id: str = ""   # WHATSAPP_PHONE_NUMBER_ID
    app_secret: str = ""        # WHATSAPP_APP_SECRET: checks X-Hub-Signature-256
    api_version: str = "v21.0"  # WHATSAPP_API_VERSION
    hash_salt: bytes = field(default=b"", repr=False)  # SHINEEYE_HASH_SALT
    db: str = "shineeye_bot.db"  # SHINEEYE_BOT_DB
    scan: bool = True           # SHINEEYE_BOT_SCAN=0 turns page scans off
    embedder: str = "clip"      # SHINEEYE_BOT_EMBEDDER: clip or thumbnail
    max_scans: int = 2          # SHINEEYE_BOT_MAX_SCANS: pages scanned at once
    max_per_hour: int = 30      # SHINEEYE_BOT_MAX_PER_HOUR per sender, 0 = no limit
    reply_mode: str = "voice+text"  # SHINEEYE_BOT_REPLY: voice+text, voice or text
    ocr_endpoint: str = ""      # AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT: reads screenshots; empty = off
    ocr_key: str = field(default="", repr=False)  # AZURE_DOCUMENT_INTELLIGENCE_KEY
    speech_endpoint: str = ""   # AZURE_SPEECH_ENDPOINT: transcribes voice notes; empty = off
    speech_key: str = field(default="", repr=False)  # AZURE_SPEECH_KEY
    scanner_url: str = ""       # SHINEEYE_SCANNER_URL: scan pages in a separate `shineeye scanner` service
    sender_days: int = 30       # SHINEEYE_BOT_SENDER_DAYS: keep daily sender hashes, then counts only
    language_days: int = 90     # SHINEEYE_BOT_LANGUAGE_DAYS: forget an unused language choice
    statements: bool = True     # SHINEEYE_STATEMENTS=0 turns the INEC press release check off
    statements_file: str = ""   # SHINEEYE_STATEMENTS_FILE: refreshed releases; default next to the bot database
    statements_refresh_hours: float = 6.0  # SHINEEYE_STATEMENTS_REFRESH_HOURS: re-read inecnigeria.org/press; 0 = never
    # SHINEEYE_LIVE_FETCH=1 lets the bot open forwarded links (page scans) and re-read INEC's press page.
    # Off (the default, and the judging-safe setting): the bot answers from the address score, the text
    # rules, the official list and the saved INEC statements, and connects to nothing but WhatsApp's own
    # API and the Azure AI services the operator turned on. Off forces scan off and refresh to 0.
    live_fetch: bool = False
    max_queue: int = 200        # SHINEEYE_BOT_MAX_QUEUE: messages being worked on; over it, a short "busy" text reply
    notice: str = ""            # SHINEEYE_NOTICE: one line added to every reply (election-week news); empty = none
    telegram_token: str = field(default="", repr=False)   # TELEGRAM_BOT_TOKEN: empty = no Telegram channel
    telegram_secret: str = field(default="", repr=False)  # TELEGRAM_WEBHOOK_SECRET: checked on every POST /telegram

    def __post_init__(self) -> None:
        if not self.live_fetch:
            self.scan = False
            self.statements_refresh_hours = 0.0

    @property
    def statements_path(self) -> str:
        from pathlib import Path

        return self.statements_file or str(Path(self.db).parent / "inec_statements.json")

    def __repr__(self) -> str:  # keep secrets out of logs and tracebacks
        return (f"BotConfig(phone_number_id={self.phone_number_id!r}, api_version={self.api_version!r}, "
                f"db={self.db!r}, live_fetch={self.live_fetch}, scan={self.scan}, embedder={self.embedder!r}, reply_mode={self.reply_mode!r}, "
                f"ocr={bool(self.ocr_endpoint and self.ocr_key)}, "
                f"transcribe={bool(self.speech_endpoint and self.speech_key)}, "
                f"scanner={'remote' if self.scanner_url else 'local'}, "
                f"telegram={bool(self.telegram_token and self.telegram_secret)})")

    @classmethod
    def from_env(cls) -> "BotConfig":
        env = os.environ
        salt = env.get("SHINEEYE_HASH_SALT", "").encode("utf-8")
        if not salt:
            log.warning("SHINEEYE_HASH_SALT is not set; using a random salt, so unique-user "
                        "counts reset when the bot restarts")
            salt = secrets.token_bytes(32)
        return cls(
            verify_token=env.get("WHATSAPP_VERIFY_TOKEN", ""),
            access_token=env.get("WHATSAPP_ACCESS_TOKEN", ""),
            phone_number_id=env.get("WHATSAPP_PHONE_NUMBER_ID", ""),
            app_secret=env.get("WHATSAPP_APP_SECRET", ""),
            api_version=env.get("WHATSAPP_API_VERSION", "v21.0"),
            hash_salt=salt,
            db=env.get("SHINEEYE_BOT_DB", "shineeye_bot.db"),
            scan=_flag("SHINEEYE_BOT_SCAN", True),
            embedder=env.get("SHINEEYE_BOT_EMBEDDER", "clip"),
            max_scans=int(env.get("SHINEEYE_BOT_MAX_SCANS", "2")),
            max_per_hour=int(env.get("SHINEEYE_BOT_MAX_PER_HOUR", "30")),
            reply_mode=_reply_mode(env.get("SHINEEYE_BOT_REPLY", "voice+text")),
            ocr_endpoint=env.get("AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT", "").strip(),
            ocr_key=env.get("AZURE_DOCUMENT_INTELLIGENCE_KEY", "").strip(),
            speech_endpoint=env.get("AZURE_SPEECH_ENDPOINT", "").strip(),
            speech_key=env.get("AZURE_SPEECH_KEY", "").strip(),
            scanner_url=env.get("SHINEEYE_SCANNER_URL", "").strip(),
            sender_days=max(1, int(env.get("SHINEEYE_BOT_SENDER_DAYS", "30"))),
            language_days=max(1, int(env.get("SHINEEYE_BOT_LANGUAGE_DAYS", "90"))),
            statements=_flag("SHINEEYE_STATEMENTS", True),
            statements_file=env.get("SHINEEYE_STATEMENTS_FILE", "").strip(),
            statements_refresh_hours=max(0.0, float(env.get("SHINEEYE_STATEMENTS_REFRESH_HOURS", "6"))),
            live_fetch=_flag("SHINEEYE_LIVE_FETCH", False),
            max_queue=max(1, int(env.get("SHINEEYE_BOT_MAX_QUEUE", "200"))),
            notice=" ".join(env.get("SHINEEYE_NOTICE", "").split())[:300],
            telegram_token=env.get("TELEGRAM_BOT_TOKEN", "").strip(),
            telegram_secret=env.get("TELEGRAM_WEBHOOK_SECRET", "").strip(),
        )

    def describe_fetch(self) -> str:
        """One line for the startup log."""
        if self.live_fetch:
            return (f"SHINEEYE_LIVE_FETCH=1: page scans {'on' if self.scan else 'off'}, INEC press page re-read every "
                    f"{self.statements_refresh_hours:g} h")
        return ("SHINEEYE_LIVE_FETCH=0: no page is opened, no RDAP/WHOIS, no media other than the messaging "
                "API's own; SHINEEYE_BOT_SCAN is off and INEC statements come from the saved copy")
