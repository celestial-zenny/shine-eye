"""WhatsApp Cloud API: webhook payload parsing, signature check, sending text and voice replies."""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass

GRAPH_URL = "https://graph.facebook.com"


@dataclass
class IncomingMessage:
    id: str
    sender: str  # WhatsApp ID (phone number); kept in memory only to reply
    kind: str  # "text", "image", "audio", ...
    text: str  # body, or caption for media; "" if none
    media_id: str = ""   # images and audio: WhatsApp media ID, to download the file
    mime_type: str = ""  # images and audio, e.g. "image/jpeg" or "audio/ogg; codecs=opus"
    channel: str = "whatsapp"  # or "telegram": picks the client that replies and keeps the two id spaces apart

    def __repr__(self) -> str:  # never print the sender or text by accident
        return f"IncomingMessage(id={self.id!r}, kind={self.kind!r})"


def verify_signature(app_secret: str, body: bytes, header: str | None) -> bool:
    """Check Meta's X-Hub-Signature-256 header ("sha256=<hex hmac of body>")."""
    if not app_secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def sign(app_secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(app_secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def parse_messages(payload: dict) -> list[IncomingMessage]:
    """Messages in a webhook payload. Delivery/read status updates are ignored."""
    messages = []
    if not isinstance(payload, dict):
        return messages
    for entry in payload.get("entry") or []:
        for change in (entry or {}).get("changes") or []:
            value = (change or {}).get("value") or {}
            for msg in value.get("messages") or []:
                if not isinstance(msg, dict) or not msg.get("from") or not msg.get("id"):
                    continue
                kind = str(msg.get("type") or "unknown")
                content = msg.get(kind) if isinstance(msg.get(kind), dict) else {}
                if kind == "text":
                    text = content.get("body", "")
                elif kind == "button":
                    text = content.get("text", "")
                elif kind == "interactive":  # a reply button we sent (quiz): its id, e.g. "quiz:real"
                    picked = content.get("button_reply") or content.get("list_reply") or {}
                    text = picked.get("id", "") if isinstance(picked, dict) else ""
                else:
                    text = content.get("caption", "")
                media = kind in ("image", "audio")
                media_id = str(content.get("id") or "") if media else ""
                mime_type = str(content.get("mime_type") or "") if media else ""
                messages.append(IncomingMessage(str(msg["id"]), str(msg["from"]), kind, str(text or ""),
                                                media_id, mime_type))
    return messages


class WhatsAppClient:
    def __init__(self, access_token: str, phone_number_id: str, api_version: str = "v21.0",
                 http=None, timeout: float = 10.0) -> None:
        if not access_token or not phone_number_id:
            raise ValueError("WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID must be set")
        if http is None:
            import httpx

            http = httpx.Client(timeout=timeout)
        self.http = http
        self.graph = f"{GRAPH_URL}/{api_version}"
        self.url = f"{GRAPH_URL}/{api_version}/{phone_number_id}/messages"
        self.media_url = f"{GRAPH_URL}/{api_version}/{phone_number_id}/media"
        self.headers = {"Authorization": f"Bearer {access_token}"}

    def _send(self, to: str, content: dict, reply_to: str | None) -> None:
        payload = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": to, **content}
        if reply_to:
            payload["context"] = {"message_id": reply_to}
        response = self.http.post(self.url, json=payload, headers=self.headers)
        response.raise_for_status()

    def send_text(self, to: str, body: str, reply_to: str | None = None) -> None:
        # No link preview: WhatsApp would otherwise fetch the suspect page.
        self._send(to, {"type": "text", "text": {"body": body, "preview_url": False}}, reply_to)

    def upload_media(self, data: bytes, mime_type: str, filename: str) -> str:
        """Upload a file to WhatsApp's media store and return its media ID."""
        response = self.http.post(
            self.media_url,
            data={"messaging_product": "whatsapp", "type": mime_type},
            files={"file": (filename, data, mime_type)},
            headers=self.headers,
        )
        response.raise_for_status()
        return str(response.json()["id"])

    def download_media(self, media_id: str, max_bytes: int) -> tuple[bytes, str]:
        """(bytes, mime type) of a received media file. Refuses files over ``max_bytes``.

        Two steps, both with the bot's token: the media ID gives a short-lived URL on Meta's servers,
        then that URL gives the file. Kept in memory only.
        """
        if not media_id or not media_id.isdigit():
            raise ValueError("bad media id")
        meta = self.http.get(f"{self.graph}/{media_id}", headers=self.headers)
        meta.raise_for_status()
        info = meta.json()
        if int(info.get("file_size") or 0) > max_bytes:
            raise ValueError("media too large")
        url = str(info.get("url") or "")
        if not url.startswith("https://"):
            raise ValueError("bad media url")
        response = self.http.get(url, headers=self.headers)
        response.raise_for_status()
        data = response.content
        if len(data) > max_bytes:
            raise ValueError("media too large")
        return data, str(info.get("mime_type") or response.headers.get("content-type") or "")

    def send_buttons(self, to: str, body: str, buttons, reply_to: str | None = None) -> None:
        """Up to 3 reply buttons under ``body``. A body over WhatsApp's 1,024 characters goes first as text."""
        prompt = body
        if len(body) > 1024:
            self.send_text(to, body, reply_to)
            prompt, reply_to = body.rsplit("\n", 1)[-1][:1024] or "?", None
        action = {"buttons": [{"type": "reply", "reply": {"id": bid, "title": title[:20]}} for bid, title in buttons[:3]]}
        self._send(to, {"type": "interactive", "interactive": {"type": "button", "body": {"text": prompt},
                                                                "action": action}}, reply_to)

    def send_voice(self, to: str, ogg_opus: bytes, reply_to: str | None = None) -> None:
        """Send OGG/Opus audio as a voice note (play button and waveform, not a file)."""
        media_id = self.upload_media(ogg_opus, "audio/ogg", "shineeye-reply.ogg")
        self._send(to, {"type": "audio", "audio": {"id": media_id, "voice": True}}, reply_to)
