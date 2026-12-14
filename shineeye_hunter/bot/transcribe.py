"""Turn a WhatsApp voice note into text with Azure AI Speech, so it can be checked like a typed message.

Many people pass on election rumours as voice notes, not text. The bot sends the voice note to
Azure AI Speech (LLM Speech transcription, `enhancedMode`), gets the words back, and runs the same
scam rules on them.

Languages (Microsoft's language-support page, checked 14 Dec 2026): LLM Speech transcribes Hausa
(ha-NG), Yoruba (yo-NG) and Igbo (ig-NG); English (en-NG) is supported everywhere. Nigerian Pidgin
has no locale: it is sent without one and comes back as best-effort English-like text. How well any
of this works on real Nigerian voice notes has not been measured.

Privacy:
- The audio and the text exist only in memory for one reply. Nothing is written to disk or logs.
- The key is sent only to the configured endpoint.

REST API 2025-10-15: POST {endpoint}/speechtotext/transcriptions:transcribe, multipart form with
`audio` (OGG/Opus is accepted as is) and `definition` (JSON). The reply's combinedPhrases[].text holds
the transcript.
"""

from __future__ import annotations

import json
import logging
from urllib.parse import urlsplit

log = logging.getLogger(__name__)

API_VERSION = "2025-10-15"
MAX_AUDIO_BYTES = 2 * 1024 * 1024  # about 4 minutes of WhatsApp voice note (Opus, ~64 kbit/s)
AUDIO_TYPES = {"audio/ogg", "audio/opus", "audio/mpeg", "audio/mp4", "audio/aac", "audio/amr", "audio/wav"}
MAX_TEXT_CHARS = 4000
# Reply language -> locale hint. Pidgin (pcm) has none; Fulfulde, Efik and Igala aren't supported.
LOCALES = {"en": "en-NG", "ha": "ha-NG", "yo": "yo-NG", "ig": "ig-NG"}


class TranscriptionUnavailable(Exception):
    """The voice note could not be transcribed. The message is safe to log (no audio content)."""


class SpeechTranscriber:
    def __init__(self, endpoint: str, key: str, http=None, timeout: float = 30.0) -> None:
        if not endpoint or not key:
            raise ValueError("AZURE_SPEECH_ENDPOINT and AZURE_SPEECH_KEY must be set")
        parts = urlsplit(endpoint)
        if parts.scheme != "https" or not parts.hostname:
            raise ValueError("AZURE_SPEECH_ENDPOINT must be an https:// URL")
        if http is None:
            import httpx

            http = httpx.Client(timeout=timeout, follow_redirects=False)
        self.http = http
        self.url = f"https://{parts.netloc}/speechtotext/transcriptions:transcribe?api-version={API_VERSION}"
        self.headers = {"Ocp-Apim-Subscription-Key": key}

    def __repr__(self) -> str:  # never show the key
        return f"SpeechTranscriber(url={self.url!r})"

    def transcribe(self, audio: bytes, mime_type: str, language: str | None = None) -> str:
        """Words in ``audio`` (may be ""). ``language`` is a picked reply language, used as a hint."""
        mime_type = (mime_type or "").split(";")[0].strip().lower()
        if mime_type not in AUDIO_TYPES:
            raise TranscriptionUnavailable(f"audio type {mime_type or 'unknown'} not supported")
        if not audio:
            raise TranscriptionUnavailable("empty audio")
        if len(audio) > MAX_AUDIO_BYTES:
            raise TranscriptionUnavailable("voice note too long")
        definition: dict = {"enhancedMode": {"enabled": True, "task": "transcribe"}}
        if language in LOCALES:
            definition["locales"] = [LOCALES[language]]
        try:
            response = self.http.post(
                self.url, headers=self.headers,
                files={"audio": ("voice-note", audio, mime_type)},
                data={"definition": json.dumps(definition)},
            )
        except Exception as exc:
            raise TranscriptionUnavailable(f"transcription request failed: {type(exc).__name__}") from None
        if response.status_code != 200:
            raise TranscriptionUnavailable(f"transcription refused: HTTP {response.status_code}")
        try:
            body = response.json()
        except ValueError:
            raise TranscriptionUnavailable("transcription reply is not JSON") from None
        phrases = body.get("combinedPhrases") or []
        text = " ".join(str(p.get("text") or "").strip() for p in phrases if isinstance(p, dict)).strip()
        return text[:MAX_TEXT_CHARS]
