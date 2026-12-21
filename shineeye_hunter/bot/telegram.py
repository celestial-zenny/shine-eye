"""Telegram channel: the same bot behind ``POST /telegram``.

Telegram sends every update to our webhook with the secret we gave it in ``setWebhook``, in the
``X-Telegram-Bot-Api-Secret-Token`` header; anything without it is refused. Only private chats are
answered: in a group the bot would read other people's messages, so it ignores them.

The bot token is part of every Bot API URL. httpx logs request URLs at INFO, so its logger is held at
WARNING here, and errors are only ever logged by their type, never their text.
"""

from __future__ import annotations

import hmac
import json
import logging
import re

from shineeye_hunter.bot.whatsapp import IncomingMessage

log = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

API_URL = "https://api.telegram.org"
SECRET_HEADER = "x-telegram-bot-api-secret-token"
_TOKEN = re.compile(r"^\d{5,16}:[A-Za-z0-9_-]{30,64}$")
_SECRET = re.compile(r"^[A-Za-z0-9_-]{16,256}$")


def valid_token(token: str) -> bool:
    return bool(_TOKEN.match(token or ""))


def valid_secret(secret: str) -> bool:
    """Telegram allows 1 to 256 of A-Z a-z 0-9 _ -; we ask for at least 16."""
    return bool(_SECRET.match(secret or ""))


def check_secret(expected: str, header: str | None) -> bool:
    """Constant-time comparison of the webhook secret header. No secret configured: refuse everything."""
    if not expected or not header:
        return False
    return hmac.compare_digest(expected.encode("utf-8"), header.encode("utf-8"))


def parse_update(update: dict) -> IncomingMessage | None:
    """The message in one Telegram update, or None (edits, channel posts, groups, bots, service messages).

    The chat id is kept in memory only, to reply; usernames and names in the update are never read.
    """
    if not isinstance(update, dict):
        return None
    msg = update.get("message")
    if not isinstance(msg, dict) or update.get("update_id") is None:
        return None
    chat = msg.get("chat") or {}
    if chat.get("type") != "private" or chat.get("id") is None:
        return None
    if (msg.get("from") or {}).get("is_bot"):
        return None
    message_id = f"tg:{update['update_id']}"
    chat_id = str(chat["id"])
    if isinstance(msg.get("text"), str):
        return IncomingMessage(message_id, chat_id, "text", msg["text"], channel="telegram")
    caption = str(msg.get("caption") or "")
    if isinstance(msg.get("voice"), dict):
        v = msg["voice"]
        return IncomingMessage(message_id, chat_id, "audio", caption, str(v.get("file_id") or ""),
                               str(v.get("mime_type") or "audio/ogg"), channel="telegram") if v.get("file_id") else None
    if isinstance(msg.get("photo"), list) and msg["photo"]:
        biggest = max((p for p in msg["photo"] if isinstance(p, dict)), key=lambda p: p.get("file_size") or 0, default=None)
        if biggest and biggest.get("file_id"):
            return IncomingMessage(message_id, chat_id, "image", caption, str(biggest["file_id"]), "image/jpeg",
                                   channel="telegram")
    kind = next((k for k in ("video", "document", "sticker", "audio", "location", "contact") if k in msg), "unknown")
    return IncomingMessage(message_id, chat_id, kind, caption, channel="telegram")


class TelegramClient:
    """send_text, send_voice and download_media, as the WhatsApp client has, for the Bot API."""

    def __init__(self, token: str, http=None, timeout: float = 15.0) -> None:
        if not valid_token(token):
            raise ValueError("TELEGRAM_BOT_TOKEN is missing or not a bot token")
        if http is None:
            import httpx

            http = httpx.Client(timeout=timeout)
        self.http = http
        self._base = f"{API_URL}/bot{token}"
        self._files = f"{API_URL}/file/bot{token}"

    def __repr__(self) -> str:  # the token is in the URLs
        return "TelegramClient()"

    def _call(self, method: str, **kwargs) -> dict:
        response = self.http.post(f"{self._base}/{method}", **kwargs)
        response.raise_for_status()
        body = response.json()
        if not body.get("ok"):
            raise RuntimeError(f"telegram {method} failed")
        return body.get("result") or {}

    def send_text(self, to: str, body: str, reply_to: str | None = None) -> None:
        # No link preview: Telegram would otherwise fetch the suspect page.
        self._call("sendMessage", json={"chat_id": to, "text": body[:4096],
                                        "link_preview_options": {"is_disabled": True}})

    def send_buttons(self, to: str, body: str, buttons, reply_to: str | None = None) -> None:
        """A one-time keyboard: tapping a button sends its title ("1 Real") as an ordinary message."""
        keyboard = {"keyboard": [[{"text": title} for _, title in buttons]], "one_time_keyboard": True,
                    "resize_keyboard": True}
        self._call("sendMessage", json={"chat_id": to, "text": body[:4096], "reply_markup": keyboard,
                                        "link_preview_options": {"is_disabled": True}})

    def send_voice(self, to: str, ogg_opus: bytes, reply_to: str | None = None) -> None:
        """OGG/Opus as a voice note."""
        self._call("sendVoice", data={"chat_id": to},
                   files={"voice": ("shineeye-reply.ogg", ogg_opus, "audio/ogg")})

    def download_media(self, file_id: str, max_bytes: int) -> tuple[bytes, str]:
        """(bytes, mime type) of a received file, kept in memory only. Refuses files over ``max_bytes``."""
        if not file_id or not re.match(r"^[A-Za-z0-9_-]{10,200}$", file_id):
            raise ValueError("bad file id")
        info = self._call("getFile", json={"file_id": file_id})
        if int(info.get("file_size") or 0) > max_bytes:
            raise ValueError("media too large")
        path = str(info.get("file_path") or "")
        if not path or ".." in path or path.startswith("/"):
            raise ValueError("bad file path")
        response = self.http.get(f"{self._files}/{path}")
        response.raise_for_status()
        data = response.content
        if len(data) > max_bytes:
            raise ValueError("media too large")
        return data, str(response.headers.get("content-type") or "")

    def set_webhook(self, url: str, secret: str) -> dict:
        """Point Telegram at ``url`` (https only), with our secret header. Only message updates."""
        if not url.startswith("https://"):
            raise ValueError("the webhook URL must start with https://")
        if not valid_secret(secret):
            raise ValueError("TELEGRAM_WEBHOOK_SECRET must be 16 to 256 of A-Z, a-z, 0-9, _ and -")
        return {"ok": bool(self._call("setWebhook", json={
            "url": url, "secret_token": secret, "allowed_updates": ["message"],
            "drop_pending_updates": True, "max_connections": 20}))}

    def get_me(self) -> dict:
        """The bot's own public username, for the dashboard button."""
        result = self._call("getMe")
        return {"username": result.get("username")}


def loads(body: bytes) -> dict | None:
    try:
        data = json.loads(body)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None
