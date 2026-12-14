"""`shineeye scanner`: run the page scanner as a separate service for the bot."""

from __future__ import annotations

import argparse


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="shineeye scanner",
        description="Serve page scans over HTTP (POST /scan) so they run apart from the bot and its "
        "secrets. Point the bot at it with SHINEEYE_SCANNER_URL.",
    )
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8090)
    p.add_argument("--embedder", default=None, help="clip or thumbnail (default: SHINEEYE_BOT_EMBEDDER or clip)")
    p.add_argument("--max-scans", type=int, default=2, help="pages scanned at once")
    args = p.parse_args(argv)

    import os

    import uvicorn

    from shineeye_hunter.bot.checker import PageScanner
    from shineeye_hunter.scanner_service import create_app

    embedder = args.embedder or os.environ.get("SHINEEYE_BOT_EMBEDDER", "clip")
    app = create_app(PageScanner(embedder, max_concurrent=args.max_scans))
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    return 0
