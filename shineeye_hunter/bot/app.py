"""FastAPI webhook for the WhatsApp Cloud API.

GET  /webhook  Meta's verification handshake (hub.mode, hub.verify_token, hub.challenge)
POST /webhook  incoming messages; checks X-Hub-Signature-256, answers 200 at
               once and replies in a background task, because a page scan can
               take longer than Meta waits before retrying
POST /telegram Telegram updates (only when TELEGRAM_BOT_TOKEN and TELEGRAM_WEBHOOK_SECRET are set);
               checks X-Telegram-Bot-Api-Secret-Token in constant time, same bot, same limits
GET  /health   liveness check

Run with ``shineeye bot --serve``, or ``uvicorn shineeye_hunter.bot.app:app
--no-access-log`` (the access log would record the verify token from the
handshake's query string).
"""

from __future__ import annotations

import hmac
import json
import logging
import threading
from collections import OrderedDict

from fastapi import BackgroundTasks, FastAPI, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.bot import telegram as tg
from shineeye_hunter.bot.service import Bot
from shineeye_hunter.bot.whatsapp import WhatsAppClient, parse_messages, verify_signature

log = logging.getLogger(__name__)

SEEN_LIMIT = 10_000


class SeenIds:
    """Recent message IDs: Meta re-delivers a webhook it thinks failed."""

    def __init__(self, limit: int = SEEN_LIMIT) -> None:
        self.limit = limit
        self._ids: OrderedDict[str, None] = OrderedDict()
        self._lock = threading.Lock()

    def add(self, message_id: str) -> bool:
        """True if the ID is new."""
        with self._lock:
            if message_id in self._ids:
                return False
            self._ids[message_id] = None
            if len(self._ids) > self.limit:
                self._ids.popitem(last=False)
            return True


def create_app(config: BotConfig | None = None, bot: Bot | None = None) -> FastAPI:
    config = config or BotConfig.from_env()
    log.info(config.describe_fetch())
    if bot is None:
        sender = None
        if config.access_token and config.phone_number_id:
            sender = WhatsAppClient(config.access_token, config.phone_number_id, config.api_version)
        else:
            log.warning("WHATSAPP_ACCESS_TOKEN / WHATSAPP_PHONE_NUMBER_ID not set; replies will not be sent")
        telegram = None
        if config.telegram_token and config.telegram_secret:
            try:
                telegram = tg.TelegramClient(config.telegram_token)
            except ValueError as exc:
                log.warning("Telegram channel off: %s", exc)
        bot = Bot(config, sender=sender, telegram=telegram)
    if bot.checker.statements is not None and config.live_fetch and config.statements_refresh_hours > 0:
        from shineeye_hunter.bot.statements import start_refresher

        start_refresher(bot.checker.statements, config.statements_path, config.statements_refresh_hours)
    if not config.app_secret:
        log.warning("WHATSAPP_APP_SECRET not set; every POST /webhook will be rejected")

    app = FastAPI(title="ShineEye WhatsApp bot", docs_url=None, redoc_url=None)
    app.state.bot = bot
    seen = SeenIds()
    in_flight = {"n": 0}
    lock = threading.Lock()

    def first_time(message_id: str) -> bool:
        # Memory first (cheap), then the database, so a re-delivery after a restart is still ignored.
        if not seen.add(message_id):
            return False
        try:
            return bot.store.first_time_seen(message_id)
        except Exception as exc:
            log.error("could not record message id: %s", type(exc).__name__)
            return True

    def work(message) -> None:
        try:
            bot.handle(message)
        finally:
            with lock:
                in_flight["n"] -= 1

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/webhook")
    def verify(
        mode: str = Query("", alias="hub.mode"),
        token: str = Query("", alias="hub.verify_token"),
        challenge: str = Query("", alias="hub.challenge"),
    ):
        if mode == "subscribe" and config.verify_token and hmac.compare_digest(token, config.verify_token):
            return PlainTextResponse(challenge)
        return PlainTextResponse("verification failed", status_code=403)

    @app.post("/webhook")
    async def receive(request: Request, background: BackgroundTasks):
        body = await request.body()
        if not verify_signature(config.app_secret, body, request.headers.get("x-hub-signature-256")):
            return JSONResponse({"error": "bad signature"}, status_code=403)
        try:
            payload = json.loads(body)
        except ValueError:
            return JSONResponse({"error": "invalid JSON"}, status_code=400)
        queued = busy = 0
        for message in parse_messages(payload):
            q, b = enqueue(message, background)
            queued, busy = queued + q, busy + b
        return {"status": "ok", "queued": queued, "busy": busy}

    def enqueue(message, background: BackgroundTasks) -> tuple[int, int]:
        """(queued, busy) for one message: work on it, or send the busy reply, or skip a re-delivery."""
        if not first_time(message.id):
            return 0, 0
        with lock:
            full = in_flight["n"] >= config.max_queue
            if not full:
                in_flight["n"] += 1
        if full:  # never a silent drop: a short text reply, no check
            background.add_task(bot.busy, message)
            return 0, 1
        background.add_task(work, message)
        return 1, 0

    telegram_on = bool(config.telegram_secret and getattr(bot, "telegram", None) is not None)
    if config.telegram_token and not telegram_on:
        log.warning("TELEGRAM_BOT_TOKEN set without a valid TELEGRAM_WEBHOOK_SECRET; Telegram is off")

    @app.post("/telegram")
    async def receive_telegram(request: Request, background: BackgroundTasks):
        # Refuse before reading the body: without the secret this is not Telegram.
        if not telegram_on or not tg.check_secret(config.telegram_secret, request.headers.get(tg.SECRET_HEADER)):
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        update = tg.loads(await request.body())
        if update is None:
            return JSONResponse({"error": "invalid JSON"}, status_code=400)
        message = tg.parse_update(update)
        if message is None:  # edits, groups, service messages: acknowledged, ignored
            return {"status": "ok", "queued": 0, "busy": 0}
        queued, busy = enqueue(message, background)
        return {"status": "ok", "queued": queued, "busy": busy}

    return app


def __getattr__(name: str):
    # `uvicorn shineeye_hunter.bot.app:app` builds the app from env vars on demand.
    if name == "app":
        return create_app()
    raise AttributeError(name)
