import http.server
import threading
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


class FixtureHandler(http.server.SimpleHTTPRequestHandler):
    """Serves tests/fixtures and records requests a scan must never make."""

    received: list[str] = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(FIXTURES), **kwargs)

    def do_GET(self):
        if self.path.startswith("/harvest"):
            self.received.append(f"GET {self.path}")
        super().do_GET()

    def do_POST(self):
        self.received.append(f"POST {self.path}")
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture(scope="session")
def fixture_server():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}", FixtureHandler.received
    server.shutdown()


@pytest.fixture(scope="session")
def browser_ok(fixture_server):
    """Base URL of the fixture server, or skip if headless Chromium can't run."""
    pytest.importorskip("playwright")
    from shineeye_hunter.clone.capture import CaptureError, capture

    base, _ = fixture_server
    try:
        capture(f"{base}/unrelated.html", timeout=15)
    except CaptureError as exc:
        pytest.skip(f"headless Chromium unavailable: {exc}")
    return base


@pytest.fixture(autouse=True)
def no_real_voice_model(monkeypatch):
    """Tests never load or download a speech model; voice tests pass a fake engine."""
    try:
        import shineeye_hunter.bot.voice as voice
    except ImportError:
        return

    def offline(*args, **kwargs):
        raise ImportError("speech models are off in tests", name="transformers")

    monkeypatch.setattr(voice, "MMSEngine", offline)
