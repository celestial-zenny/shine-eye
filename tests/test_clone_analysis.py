"""Clone scoring logic, without a browser."""

import io

import pytest

pytest.importorskip("numpy")
pytest.importorskip("PIL")

from PIL import Image, ImageDraw

from shineeye_hunter.clone.analysis import (
    analyse,
    combine,
    harvest_signal,
    logo_signal,
    visual_signal,
    wording_signal,
    Reference,
)
from shineeye_hunter.clone.capture import PageCapture, normalize_url
from shineeye_hunter.clone.embedding import ThumbnailEmbedder, above_the_fold

EMBEDDER = ThumbnailEmbedder()


def png(draw_fn, size=(1280, 1600)) -> bytes:
    image = Image.new("RGB", size, "white")
    draw_fn(ImageDraw.Draw(image))
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


def green_layout(d):
    d.rectangle((0, 0, 1280, 120), fill="#0b7a3e")
    d.rectangle((0, 160, 1280, 520), fill="#e8f3ec")
    for x in (40, 450, 860):
        d.rectangle((x, 600, x + 380, 800), fill="#f2f2f2")


def red_layout(d):
    d.rectangle((0, 0, 1280, 400), fill="#c0392b")
    for x in (40, 360, 680, 1000):
        d.ellipse((x, 500, x + 240, 740), fill="#f5b041")


def make_ref(name, data):
    image = Image.open(io.BytesIO(data))
    from pathlib import Path

    return Reference(Path(name), EMBEDDER.embed(image), EMBEDDER.embed(above_the_fold(image)))


def page(**overrides) -> PageCapture:
    base = dict(url="https://example.com/", final_url="https://example.com/", title="",
                text="", screenshot=png(red_layout))
    base.update(overrides)
    return PageCapture(**base)


def test_visual_similarity_ranks_lookalike_above_unrelated():
    refs = [make_ref("official.png", png(green_layout))]
    clone_pts, clone_sim, ref = visual_signal(png(green_layout), refs, EMBEDDER)
    other_pts, other_sim, _ = visual_signal(png(red_layout), refs, EMBEDDER)
    assert ref == "official.png"
    assert clone_sim > 0.99 and clone_pts == 50
    assert other_sim < clone_sim and other_pts < 10


def test_visual_signal_without_references():
    assert visual_signal(png(green_layout), [], EMBEDDER) == (0, None, None)


def test_wording_signal():
    points, labels = wording_signal(
        "INEC portal", "Independent National Electoral Commission - collect your PVC at your polling unit"
    )
    assert points == 30  # capped
    assert "INEC full name" in labels and "PVC" in labels


def test_wording_ignores_inec_inside_words():
    assert wording_signal("", "online casino and machinecraft")[0] == 0


def test_logo_signal():
    assert logo_signal(["assets/inec-logo.png INEC logo"], [])
    assert logo_signal([], ["/static/inec_favicon.ico"])
    assert logo_signal(["bakery.png Bread"], ["/favicon.ico"]) is None


def test_harvest_signal():
    points, labels = harvest_signal(["text bvn BVN", "password pin Card PIN", "text card_number"])
    assert points == 15  # capped
    assert {"BVN", "PIN", "card details", "password"} <= set(labels)
    assert harvest_signal(["email Email for our newsletter"]) == (0, [])


@pytest.mark.parametrize(
    "domain,clone,expected",
    [(0, 0, 0), (100, 0, 100), (0, 100, 100), (40, 60, 76), (50, 50, 75), (10, 20, 28)],
)
def test_combine_noisy_or(domain, clone, expected):
    assert combine(domain, clone) == expected


def test_analyse_combines_domain_and_clone():
    capture = page(
        url="https://inec-pvc-verify.xyz/",
        final_url="https://inec-pvc-verify.xyz/",
        title="INEC",
        text="Independent National Electoral Commission",
        images=["logo.png INEC logo"],
    )
    result = analyse(capture, [], EMBEDDER)
    assert result.domain_score >= 40
    assert result.clone.clone_score == 50  # wording 30 + logo 20, no references
    assert result.risk_score == combine(result.domain_score, 50)
    assert result.verdict == "HIGH"


def test_official_final_page_has_no_clone_score():
    capture = page(
        url="https://inecnigeria.org/", final_url="https://www.inecnigeria.org/",
        title="INEC", text="Independent National Electoral Commission", images=["INEC logo"],
    )
    result = analyse(capture, [], EMBEDDER)
    assert result.clone.clone_score == 0
    assert result.risk_score == 0


def test_lookalike_redirecting_to_official_keeps_domain_score():
    capture = page(url="https://inec-pvc.xyz/", final_url="https://www.inecnigeria.org/")
    result = analyse(capture, [], EMBEDDER)
    assert result.clone.clone_score == 0
    assert result.risk_score == result.domain_score >= 40
    assert any("redirected" in n for n in result.notes)


@pytest.mark.parametrize(
    "raw,expected",
    [("inec-pvc.xyz", "https://inec-pvc.xyz"), ("http://a.com/x", "http://a.com/x")],
)
def test_normalize_url(raw, expected):
    assert normalize_url(raw) == expected
