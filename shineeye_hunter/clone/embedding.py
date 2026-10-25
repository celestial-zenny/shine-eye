"""Image embedders for visual similarity.

``ClipEmbedder`` (open_clip ViT-B-32) is the default. ``ThumbnailEmbedder``
is a dependency-light fallback that compares downscaled colour layouts: it
needs no model weights, so it works offline and keeps the test suite fast.

Each embedder carries a calibration range: cosine similarity at or below
``low`` counts as "looks unrelated" and at or above ``high`` as "looks like
the same page". The ranges differ because the embedding spaces do.
"""

from __future__ import annotations

import io
from typing import Protocol

import numpy as np
from PIL import Image

DEFAULT_CLIP_MODEL = "ViT-B-32"
DEFAULT_CLIP_PRETRAINED = "laion2b_s34b_b79k"


class Embedder(Protocol):
    name: str
    low: float
    high: float

    def embed(self, image: Image.Image) -> np.ndarray:
        """Return an L2-normalised 1-D embedding."""
        ...


def _unit(vec: np.ndarray) -> np.ndarray:
    vec = np.asarray(vec, dtype=np.float32).ravel()
    norm = float(np.linalg.norm(vec))
    return vec / norm if norm else vec


class ClipEmbedder:
    # Screenshots of unrelated web pages still share a lot in CLIP space
    # (white background, text blocks), so the "unrelated" floor sits high.
    # Starting values: re-check them against your own references.
    low = 0.78
    high = 0.95

    def __init__(
        self,
        model: str = DEFAULT_CLIP_MODEL,
        pretrained: str | None = DEFAULT_CLIP_PRETRAINED,
        device: str | None = None,
    ) -> None:
        try:
            import open_clip
            import torch
        except ImportError as exc:  # pragma: no cover - depends on install
            raise RuntimeError(
                "open_clip is not installed: pip install -r requirements-clone.txt"
            ) from exc
        self._torch = torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        # pretrained=None builds the architecture with random weights; only
        # useful for tests that check the plumbing without a download.
        try:
            self.model, _, self.preprocess = open_clip.create_model_and_transforms(
                model, pretrained=pretrained, device=self.device
            )
        except Exception as exc:
            raise RuntimeError(
                f"could not load CLIP {model}/{pretrained}: {exc}. The weights (~600 MB) "
                "download from Hugging Face on first use; without network access use "
                "--embedder thumbnail"
            ) from exc
        self.model.eval()
        self.name = f"clip:{model}/{pretrained or 'untrained'}"

    def embed(self, image: Image.Image) -> np.ndarray:
        tensor = self.preprocess(image.convert("RGB")).unsqueeze(0).to(self.device)
        with self._torch.no_grad():
            features = self.model.encode_image(tensor)
        return _unit(features.cpu().numpy())


class ThumbnailEmbedder:
    name = "thumbnail"
    low = 0.60
    high = 0.90

    def __init__(self, size: int = 32) -> None:
        self.size = size

    def embed(self, image: Image.Image) -> np.ndarray:
        thumb = image.convert("RGB").resize((self.size, self.size), Image.Resampling.BILINEAR)
        pixels = np.asarray(thumb, dtype=np.float32) / 255.0
        # Centre per channel so the score reflects layout and colour blocks,
        # not overall brightness (every white page would match otherwise).
        pixels -= pixels.mean(axis=(0, 1), keepdims=True)
        return _unit(pixels)


def get_embedder(kind: str = "clip") -> Embedder:
    if kind == "clip":
        return ClipEmbedder()
    if kind == "thumbnail":
        return ThumbnailEmbedder()
    raise ValueError(f"unknown embedder {kind!r} (expected 'clip' or 'thumbnail')")


def load_image(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


def above_the_fold(image: Image.Image, aspect: float = 800 / 1280) -> Image.Image:
    """Top viewport-shaped crop: the part of a page a victim sees first."""
    width, height = image.size
    crop_height = min(height, max(1, round(width * aspect)))
    return image.crop((0, 0, width, crop_height))


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b))
