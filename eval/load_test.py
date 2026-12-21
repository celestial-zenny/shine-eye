"""Load test of the WhatsApp bot, against our own local process only.

Starts the bot's webhook app on 127.0.0.1 with a fake WhatsApp sender (nothing leaves this machine,
no page is opened: live fetch is off), then sends signed, fabricated webhook deliveries at 1, 10 and
50 messages a second. Reports, per rate: webhook response time (p50/p95), time until the reply was
handed to the sender (p50/p95), errors, and how many messages got the "busy" reply.

    python eval/load_test.py                 # 10 s per rate, writes eval/load_test.md
    python eval/load_test.py --seconds 3 --rates 1 10 --out -

Never point this at a deployed bot, Meta's API or anyone else's system.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shineeye_hunter.bot.app import create_app  # noqa: E402
from shineeye_hunter.bot.config import BotConfig  # noqa: E402
from shineeye_hunter.bot.service import Bot  # noqa: E402
from shineeye_hunter.bot.whatsapp import sign  # noqa: E402

SECRET = "load-test-secret"
# Fabricated messages only: .example addresses and a typical scam text with no real link.
MESSAGES = [
    "Is this real? https://inec-pvc-verify.example/claim",
    "INEC grant: send your BVN and NIN to claim N50,000 today",
    "cvr.inecnigeria.org",
    "Check inecnigeria-recruitment.example please",
]


class Recorder:
    """Stands in for the WhatsApp client: records when each reply would have been sent."""

    def __init__(self) -> None:
        self.done: dict[str, float] = {}
        self.busy: set[str] = set()
        self.lock = threading.Lock()

    def send_text(self, to, body, reply_to=None):
        with self.lock:
            self.done.setdefault(reply_to, time.perf_counter())
            if "very busy" in body:
                self.busy.add(reply_to)

    def send_voice(self, to, audio, reply_to=None):  # text-only test, never called
        pass


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(db: str, recorder: Recorder, max_queue: int):
    import uvicorn

    cfg = BotConfig(app_secret=SECRET, hash_salt=b"load-test", db=db, scan=False, reply_mode="text",
                    max_per_hour=0, max_queue=max_queue, statements=False)
    app = create_app(cfg, Bot(cfg, sender=recorder))
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(200):
        if server.started:
            return server, thread, f"http://127.0.0.1:{port}"
        time.sleep(0.05)
    raise RuntimeError("bot did not start")


def body_for(i: int, run: str) -> tuple[str, bytes]:
    msg_id = f"wamid.load.{run}.{i}"
    message = {"from": f"23480{i % 100000:08d}", "id": msg_id, "timestamp": str(int(time.time())), "type": "text",
               "text": {"body": MESSAGES[i % len(MESSAGES)]}}
    value = {"messaging_product": "whatsapp", "metadata": {"phone_number_id": "1"}, "messages": [message]}
    payload = {"object": "whatsapp_business_account", "entry": [{"id": "L", "changes": [{"field": "messages", "value": value}]}]}
    return msg_id, json.dumps(payload).encode()


def pct(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    values = sorted(values)
    return values[min(len(values) - 1, int(round(p / 100 * (len(values) - 1))))]


def run_rate(base: str, recorder: Recorder, rate: int, seconds: float) -> dict:
    total = max(1, int(rate * seconds))
    sent: dict[str, float] = {}
    webhook_ms: list[float] = []
    errors = 0
    lock = threading.Lock()

    def one(i: int) -> None:
        nonlocal errors
        msg_id, raw = body_for(i, f"r{rate}")
        start = time.perf_counter()
        try:
            r = client.post("/webhook", content=raw, headers={"X-Hub-Signature-256": sign(SECRET, raw),
                                                              "Content-Type": "application/json"})
            ok = r.status_code == 200
        except httpx.HTTPError:
            ok = False
        with lock:
            sent[msg_id] = start
            if ok:
                webhook_ms.append((time.perf_counter() - start) * 1000)
            else:
                errors += 1

    with httpx.Client(base_url=base, timeout=30) as client:
        threads = []
        t0 = time.perf_counter()
        for i in range(total):
            delay = t0 + i / rate - time.perf_counter()
            if delay > 0:
                time.sleep(delay)
            t = threading.Thread(target=one, args=(i,))
            t.start()
            threads.append(t)
        for t in threads:
            t.join()
        deadline = time.perf_counter() + 60
        while time.perf_counter() < deadline and not all(m in recorder.done for m in sent):
            time.sleep(0.05)
    reply_ms = [(recorder.done[m] - s) * 1000 for m, s in sent.items() if m in recorder.done]
    unanswered = sum(m not in recorder.done for m in sent)
    return {
        "rate_per_s": rate, "messages": total, "errors": errors + unanswered,
        "busy_replies": sum(m in recorder.busy for m in sent),
        "webhook_p50_ms": round(pct(webhook_ms, 50), 1), "webhook_p95_ms": round(pct(webhook_ms, 95), 1),
        "reply_p50_ms": round(pct(reply_ms, 50), 1), "reply_p95_ms": round(pct(reply_ms, 95), 1),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rates", type=int, nargs="+", default=[1, 10, 50])
    parser.add_argument("--seconds", type=float, default=10.0)
    parser.add_argument("--max-queue", type=int, default=200, help="SHINEEYE_BOT_MAX_QUEUE for the test bot")
    parser.add_argument("--out", default=str(Path(__file__).with_name("load_test.md")), help="markdown file, or - for stdout")
    args = parser.parse_args(argv)

    os.environ.pop("SHINEEYE_LIVE_FETCH", None)
    with tempfile.TemporaryDirectory() as tmp:
        recorder = Recorder()
        server, thread, base = start_server(str(Path(tmp) / "bot.db"), recorder, args.max_queue)
        try:
            rows = [run_rate(base, recorder, rate, args.seconds) for rate in args.rates]
        finally:
            server.should_exit = True
            thread.join(10)

    lines = [
        "# Bot load test",
        "",
        f"Local process only (127.0.0.1), fake WhatsApp sender, live fetch off, text replies, "
        f"SHINEEYE_BOT_MAX_QUEUE={args.max_queue}, {args.seconds:g} s per rate. Machine: {os.cpu_count()} CPUs, "
        f"Python {sys.version.split()[0]}. Run: {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}.",
        "",
        "| Messages/s | Sent | Errors | Busy replies | Webhook p50 (ms) | Webhook p95 (ms) | Reply p50 (ms) | Reply p95 (ms) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        lines.append(f"| {r['rate_per_s']} | {r['messages']} | {r['errors']} | {r['busy_replies']} | {r['webhook_p50_ms']} | "
                     f"{r['webhook_p95_ms']} | {r['reply_p50_ms']} | {r['reply_p95_ms']} |")
    lines += ["", "Webhook: time until the bot answered Meta's delivery (Meta expects well under its timeout). "
              "Reply: time until the reply was handed to the WhatsApp client. Not measured: WhatsApp's own "
              "delivery time, voice notes, page scans (off in election week), Azure's network.", ""]
    text = "\n".join(lines)
    if args.out == "-":
        print(text)
    else:
        Path(args.out).write_text(text)
        print(text)
    return 1 if any(r["errors"] for r in rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
