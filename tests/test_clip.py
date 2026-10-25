"""The CLIP embedder's plumbing, using random weights so nothing is downloaded."""

import pytest

pytest.importorskip("open_clip")
pytest.importorskip("torch")

import numpy as np
from PIL import Image

from shineeye_hunter.clone.embedding import ClipEmbedder, cosine


@pytest.fixture(scope="module")
def clip():
    return ClipEmbedder(pretrained=None, device="cpu")


def test_clip_embedding_is_unit_vector(clip):
    vec = clip.embed(Image.new("RGB", (1280, 2400), "#0b7a3e"))
    assert vec.shape == (512,)
    assert np.isclose(np.linalg.norm(vec), 1.0, atol=1e-5)


def test_clip_same_image_cosine_one(clip):
    image = Image.new("RGB", (640, 400), "#e8f3ec")
    assert cosine(clip.embed(image), clip.embed(image)) == pytest.approx(1.0, abs=1e-5)
