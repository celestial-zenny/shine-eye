"""Certstream websocket client."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Iterable

import websockets

DEFAULT_URL = "wss://certstream.calidog.io"

log = logging.getLogger(__name__)


class CertDomain(str):
    """A domain from the feed that remembers its certificate's issuer (None when the feed has none)."""

    issuer: str | None = None

    def __new__(cls, value: str, issuer: str | None = None):
        obj = super().__new__(cls, value)
        obj.issuer = issuer
        return obj


def _issuer(data: dict) -> str | None:
    issuer = (data.get("leaf_cert") or {}).get("issuer") or {}
    if not isinstance(issuer, dict):
        return None
    value = issuer.get("O") or issuer.get("CN") or issuer.get("aggregated")
    return str(value)[:200] if value else None


def extract_domains(message: str | bytes) -> list[str]:
    """Pull domain names out of one certstream message.

    Handles the full feed ("certificate_update" with leaf_cert.all_domains)
    and the lighter domains-only feed ("dns_entries" with a list in data).
    Heartbeats and anything unparseable yield an empty list.
    """
    try:
        payload = json.loads(message)
    except (ValueError, TypeError):
        return []
    if not isinstance(payload, dict):
        return []

    kind = payload.get("message_type")
    data = payload.get("data")
    issuer = None
    if kind == "certificate_update" and isinstance(data, dict):
        domains = (data.get("leaf_cert") or {}).get("all_domains") or []
        issuer = _issuer(data)
    elif kind == "dns_entries" and isinstance(data, list):
        domains = data  # the domains-only feed carries no issuer
    else:
        return []
    return [CertDomain(d, issuer) for d in domains if isinstance(d, str) and d]


async def stream_domains(
    url: str = DEFAULT_URL,
    *,
    max_backoff: float = 60.0,
    on_status=None,
) -> AsyncIterator[str]:
    """Yield domains from certstream forever, reconnecting with backoff."""
    backoff = 1.0
    while True:
        try:
            async with websockets.connect(
                url,
                max_size=None,
                ping_interval=20,
                ping_timeout=30,
                open_timeout=20,
            ) as ws:
                if on_status:
                    on_status(f"connected to {url}")
                backoff = 1.0
                async for message in ws:
                    for domain in extract_domains(message):
                        yield domain
                    # While messages are queued, recv() never waits, so give the keepalive
                    # task a turn; otherwise pings go unanswered on a slow CPU.
                    await asyncio.sleep(0)
            if on_status:
                on_status(f"stream closed by server; reconnecting in {backoff:.0f}s")
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # network errors of every flavour
            if on_status:
                on_status(f"connection lost ({exc.__class__.__name__}: {exc}); retrying in {backoff:.0f}s")
            log.debug("certstream error", exc_info=True)
        await asyncio.sleep(backoff)
        backoff = min(max_backoff, backoff * 2)


async def iterate(domains: Iterable[str]) -> AsyncIterator[str]:
    """Adapt a plain iterable (e.g. a file) to the stream interface."""
    for domain in domains:
        yield domain
