"""End-to-end scans of local HTML fixtures in headless Chromium (offline)."""

import dataclasses
import json

import pytest

pytest.importorskip("playwright")
pytest.importorskip("PIL")

from shineeye_hunter.cli import main
from shineeye_hunter.clone import CaptureError, add_reference, capture
from shineeye_hunter.clone.analysis import analyse, load_references
from shineeye_hunter.clone.embedding import ThumbnailEmbedder

EMBEDDER = ThumbnailEmbedder()


@pytest.fixture(scope="session")
def browser_ok(fixture_server):
    base, _ = fixture_server
    try:
        capture(f"{base}/unrelated.html", timeout=15)
    except CaptureError as exc:
        pytest.skip(f"headless Chromium unavailable: {exc}")
    return base


@pytest.fixture(scope="session")
def references(browser_ok, tmp_path_factory):
    """A references dir holding a screenshot of the official-looking mock."""
    directory = tmp_path_factory.mktemp("references")
    shot = capture(f"{browser_ok}/official_mock.html").screenshot
    (directory / "official_mock.png").write_bytes(shot)
    return directory


@pytest.fixture(scope="session")
def fake_capture(browser_ok):
    return capture(f"{browser_ok}/fake_inec.html")


def test_capture_collects_page_features(fake_capture):
    assert fake_capture.screenshot.startswith(b"\x89PNG")
    assert "Independent National Electoral Commission" in fake_capture.text
    assert fake_capture.title == "INEC PVC Verification Portal"
    assert any("INEC logo" in i for i in fake_capture.images)
    assert any("bvn" in i for i in fake_capture.inputs)


def test_scan_never_submits_forms(fake_capture, fixture_server):
    _, received = fixture_server
    assert received == []
    blocked = " ".join(fake_capture.blocked_requests)
    assert "/beacon" in blocked or "/collect" in blocked


def test_scan_blocks_scripted_get_form_submission(browser_ok, fixture_server):
    _, received = fixture_server
    page = capture(f"{browser_ok}/autosubmit_get.html")
    assert page.final_url.endswith("/autosubmit_get.html")
    assert "Please wait" in page.text
    assert any("/harvest" in b for b in page.blocked_requests)
    assert not any("/harvest" in r for r in received)


def test_fake_inec_page_scores_high(fake_capture, references):
    result = analyse(fake_capture, load_references(references, EMBEDDER), EMBEDDER)
    assert result.clone.visual_similarity > 0.85
    assert result.clone.clone_score >= 80, result.clone.reasons
    assert result.verdict == "HIGH"


def test_unrelated_page_scores_low(browser_ok, references):
    page = capture(f"{browser_ok}/unrelated.html")
    result = analyse(page, load_references(references, EMBEDDER), EMBEDDER)
    assert result.clone.clone_score < 20, result.clone.reasons
    assert result.verdict == "LOW"


def test_clone_on_lookalike_domain_combines_scores(fake_capture, references):
    on_lookalike = dataclasses.replace(
        fake_capture, url="https://inec-pvc-verify.xyz/", final_url="https://inec-pvc-verify.xyz/"
    )
    result = analyse(on_lookalike, load_references(references, EMBEDDER), EMBEDDER)
    assert result.domain_score >= 40
    assert result.risk_score >= max(result.domain_score, result.clone.clone_score)


def test_scan_cli_json(browser_ok, references, capsys, tmp_path):
    shot = tmp_path / "shot.png"
    code = main([
        "scan", f"{browser_ok}/fake_inec.html", "--embedder", "thumbnail",
        "--references", str(references), "--screenshot", str(shot), "--json",
    ])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["verdict"] == "HIGH"
    assert out["closest_reference"] == "official_mock.png"
    assert shot.read_bytes().startswith(b"\x89PNG")


def test_references_add_refuses_unofficial_pages(browser_ok, tmp_path):
    with pytest.raises(ValueError, match="not on an official INEC domain"):
        add_reference(f"{browser_ok}/fake_inec.html", references=tmp_path)
    path = add_reference(f"{browser_ok}/official_mock.html", references=tmp_path,
                         name="mock", allow_unofficial=True)
    assert path.name == "mock.png" and path.stat().st_size > 0


def test_unreachable_url_raises(browser_ok):
    with pytest.raises(CaptureError):
        capture("http://127.0.0.1:9/", timeout=5)
