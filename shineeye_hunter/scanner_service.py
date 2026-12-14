"""Page scanner as its own small HTTP service, so suspect pages never open next to the bot's secrets.

The bot sends `POST /scan {"url": ...}` and gets back the same summary `PageScanner` returns.
This process needs no credentials at all: on Azure it runs as its own Container App with
internal-only ingress, no Key Vault access, no data volume and no secret. A browser exploit on a
malicious page would land in a container with nothing to steal.
"""


import logging
from collections.abc import Callable

log = logging.getLogger(__name__)

MAX_URL_LENGTH = 2048

Scanner = Callable[[str], dict]


def create_app(scanner: "Scanner | None" = None):
    from fastapi import FastAPI, HTTPException
    from fastapi.concurrency import run_in_threadpool
    from pydantic import BaseModel, Field

    from shineeye_hunter.bot.checker import PageScanner, ScanUnavailable

    scan = scanner or PageScanner()
    app = FastAPI(title="ShineEye scanner", docs_url=None, redoc_url=None, openapi_url=None)

    class ScanRequest(BaseModel):
        url: str = Field(min_length=1, max_length=MAX_URL_LENGTH)

    @app.get("/health")
    def health() -> dict:
        return {"ok": True}

    @app.post("/scan")
    async def scan_page(req: ScanRequest) -> dict:
        try:
            summary = await run_in_threadpool(scan, req.url)
        except ScanUnavailable as exc:
            # A refused or failed scan is an answer, not a server error: the bot falls back to
            # the domain score and says the page could not be checked.
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception:
            log.exception("scan crashed")
            raise HTTPException(status_code=500, detail="scan crashed") from None
        return {"summary": summary}

    return app
