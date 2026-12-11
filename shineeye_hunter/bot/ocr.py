"""Read the text in a screenshot with Azure AI Document Intelligence (prebuilt-read model).

People often forward a *screenshot* of a scam message instead of the text. The bot sends the image to
Document Intelligence, gets the text back, and checks it like a typed message.

Privacy:
- The image and the text exist only in memory for one reply. Nothing is written to disk or logs.
- Document Intelligence keeps the submitted image and the result for 24 hours unless asked to delete
  them. We ask at once: after reading (or failing to), the bot calls Delete Analyze Result.
- The key is sent only to the configured endpoint: the result URL Azure hands back must be on the same
  host, or the bot stops.

REST API 2024-11-30 (v4.0): POST .../prebuilt-read:analyze with {"base64Source": ...} returns 202 and an
Operation-Location URL; GET it until "succeeded"; analyzeResult.content holds the text; DELETE the same
URL removes the image and result.
"""

from __future__ import annotations

import base64
import logging
import time
from urllib.parse import urlsplit

log = logging.getLogger(__name__)

API_VERSION = "2024-11-30"
MODEL = "prebuilt-read"
MAX_IMAGE_BYTES = 4 * 1024 * 1024  # the free (F0) tier's limit; WhatsApp allows images up to 5 MB
IMAGE_TYPES = {"image/jpeg", "image/png"}  # Document Intelligence takes these (not WebP); WhatsApp sends them
MAX_TEXT_CHARS = 4000  # a screenshot of a chat; anything longer is cut before the rules run


class OcrUnavailable(Exception):
    """The picture could not be read. The message is safe to log (no image content)."""


class DocumentReader:
    def __init__(self, endpoint: str, key: str, http=None, timeout: float = 20.0,
                 poll_every: float = 0.5, sleep=time.sleep, clock=time.monotonic) -> None:
        if not endpoint or not key:
            raise ValueError("AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT and AZURE_DOCUMENT_INTELLIGENCE_KEY must be set")
        parts = urlsplit(endpoint)
        if parts.scheme != "https" or not parts.hostname:
            raise ValueError("AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT must be an https:// URL")
        if http is None:
            import httpx

            http = httpx.Client(timeout=timeout, follow_redirects=False)
        self.http = http
        self.host = parts.hostname.lower()
        self.analyze_url = (f"https://{parts.netloc}/documentintelligence/documentModels/{MODEL}:analyze"
                            f"?api-version={API_VERSION}")
        self.headers = {"Ocp-Apim-Subscription-Key": key}
        self.timeout = timeout
        self.poll_every = poll_every
        self.sleep = sleep
        self.clock = clock

    def __repr__(self) -> str:  # never show the key
        return f"DocumentReader(host={self.host!r})"

    def read(self, image: bytes, mime_type: str) -> str:
        """Text in ``image`` (may be ""). Raises OcrUnavailable if it can't be read."""
        mime_type = (mime_type or "").split(";")[0].strip().lower()
        if mime_type not in IMAGE_TYPES:
            raise OcrUnavailable(f"image type {mime_type or 'unknown'} not supported")
        if not image:
            raise OcrUnavailable("empty image")
        if len(image) > MAX_IMAGE_BYTES:
            raise OcrUnavailable("image too large")
        try:
            response = self.http.post(self.analyze_url, headers=self.headers,
                                      json={"base64Source": base64.b64encode(image).decode("ascii")})
        except Exception as exc:
            raise OcrUnavailable(f"OCR request failed: {type(exc).__name__}") from None
        if response.status_code != 202:
            raise OcrUnavailable(f"OCR request refused: HTTP {response.status_code}")
        result_url = response.headers.get("Operation-Location", "")
        parts = urlsplit(result_url)
        if parts.scheme != "https" or (parts.hostname or "").lower() != self.host:
            raise OcrUnavailable("OCR result address is not on the configured endpoint")
        try:
            return self._wait(result_url)
        finally:
            self._delete(result_url)

    def _wait(self, result_url: str) -> str:
        deadline = self.clock() + self.timeout
        while True:
            try:
                response = self.http.get(result_url, headers=self.headers)
                body = response.json() if response.status_code == 200 else {}
            except Exception as exc:
                raise OcrUnavailable(f"OCR result request failed: {type(exc).__name__}") from None
            if response.status_code != 200:
                raise OcrUnavailable(f"OCR result refused: HTTP {response.status_code}")
            status = str(body.get("status", "")).lower()
            if status == "succeeded":
                content = ((body.get("analyzeResult") or {}).get("content") or "").strip()
                return content[:MAX_TEXT_CHARS]
            if status in {"failed", "canceled"}:
                raise OcrUnavailable(f"OCR {status}")
            if self.clock() >= deadline:
                raise OcrUnavailable("OCR timed out")
            self.sleep(self.poll_every)

    def _delete(self, result_url: str) -> None:
        """Ask Azure to delete the image and result now instead of after 24 hours."""
        try:
            response = self.http.delete(result_url, headers=self.headers)
            if response.status_code not in (200, 204, 404):
                log.warning("OCR result not deleted: HTTP %s (Azure deletes it within 24 hours)",
                            response.status_code)
        except Exception as exc:
            log.warning("OCR result not deleted: %s (Azure deletes it within 24 hours)", type(exc).__name__)
