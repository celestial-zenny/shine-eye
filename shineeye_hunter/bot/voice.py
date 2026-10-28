"""Voice-note replies: reply text -> speech -> OGG/Opus for WhatsApp.

Speech is made on our own server with Meta's MMS text-to-speech models
(``facebook/mms-tts-<lang>`` via ``transformers``), so the reply text, which
can name the domain someone forwarded, never goes to a third-party speech API.
``ffmpeg`` turns the waveform into the mono OGG/Opus file WhatsApp needs to
show a voice note.

Which language has a voice is set by ``about.voice`` in translations.yaml.
Anything that goes wrong here (no model, no ffmpeg, a crash) means the person
gets the text reply only; a voice note is never the only copy of a warning
unless the operator asked for voice-only replies.
"""

from __future__ import annotations

import hashlib
import logging
import re
import shutil
import subprocess
import threading
import unicodedata
from collections import OrderedDict

log = logging.getLogger(__name__)

REPLY_MODES = ("voice+text", "voice", "text")
SENTENCE_GAP = 0.35  # seconds of silence between sentences
OPUS_BITRATE = "24k"  # ~3 KB per second: a 30 s reply stays under WhatsApp's 512 KB play-button limit

# Letters people say one by one. INEC is said as a word, so it is left alone.
SPELLED = {"BVN", "NIN", "PVC", "PIN", "OTP", "CVR", "ATM", "SMS", "NG"}
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")


def speakable(text: str) -> str:
    """Reply text as it should be read aloud: no emoji or WhatsApp markup,
    "inec-pvc[.]xyz" read as "inec-pvc dot xyz", BVN read as "B V N"."""
    text = EMOJI.sub("", text)
    text = text.replace("[.]", ".").replace("•", " ")
    text = re.sub(r"(?<!\w)[*_]+|[*_]+(?!\w)", "", text)
    text = re.sub(r"(?<=\w)\.(?=\w)", " dot ", text)
    text = re.sub(r"\b[A-Z]{2,3}\b", lambda m: " ".join(m.group()) if m.group() in SPELLED else m.group(), text)
    text = re.sub(r"[()]", "", text)
    lines = [line.strip(" :") for line in text.splitlines()]
    return " ".join(line if line.endswith((".", "!", "?")) else line + "." for line in lines if line)


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def _strip_marks(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


def fit_to_vocab(text: str, vocab) -> tuple[str, int]:
    """Spell ``text`` so the model's character vocabulary covers it.

    MMS tokenizers silently drop any character they don't know. Igbo dotted
    vowels (ị ọ ụ ṅ) can be stored precomposed or as a letter plus a combining
    dot, so we try NFC, then NFD, then the bare letters (ọ -> o, which is still
    better than losing the vowel), and keep whichever drops fewest letters.
    Returns the text and how many letters or marks the model will still skip
    (punctuation and digits are dropped anyway).
    """
    vocab = set(vocab)
    best, best_missing = text, None
    for candidate in (unicodedata.normalize("NFC", text), unicodedata.normalize("NFD", text), _strip_marks(text)):
        missing = sum(1 for c in candidate if (c.isalpha() or unicodedata.combining(c)) and c not in vocab)
        if best_missing is None or missing < best_missing:
            best, best_missing = candidate, missing
    return best, best_missing or 0


class MMSEngine:
    """Meta MMS (VITS) text-to-speech, loaded on first use and kept in memory.

    Used for every voiced language, Igbo (``facebook/mms-tts-ibo``) included.
    Models are licensed CC-BY-NC 4.0: fine for the hackathon and non-profit
    use, not for a commercial service.
    """

    def __init__(self, device: str = "cpu", seed: int = 0) -> None:
        import torch  # noqa: F401  (fail early if the voice extras are missing)
        import transformers  # noqa: F401

        self.device = device
        self.seed = seed
        self._models: dict[str, tuple] = {}
        self._lock = threading.Lock()

    def _load(self, model_id: str):
        if model_id not in self._models:
            from transformers import AutoTokenizer, VitsModel

            log.info("loading voice model %s", model_id)
            tokenizer = AutoTokenizer.from_pretrained(model_id)
            if getattr(tokenizer, "is_uroman", False):
                log.warning("%s expects romanized (uroman) input; it may skip words", model_id)
            self._models[model_id] = (tokenizer, VitsModel.from_pretrained(model_id).to(self.device).eval())
        return self._models[model_id]

    def synthesize(self, text: str, model_id: str):
        """(mono float32 samples, sample rate). One sentence at a time keeps VITS clear."""
        import numpy as np
        import torch

        with self._lock:  # one model run at a time; replies are short
            tokenizer, model = self._load(model_id)
            rate = model.config.sampling_rate
            gap = np.zeros(int(rate * SENTENCE_GAP), dtype=np.float32)
            parts = []
            vocab = tokenizer.get_vocab()
            for sentence in sentences(text):
                if getattr(tokenizer, "normalize", True):
                    sentence = sentence.lower()
                sentence, skipped = fit_to_vocab(sentence, vocab)
                if skipped:  # counts only: the sentence can name a forwarded domain
                    log.info("%s skips %d unknown letters", model_id, skipped)
                inputs = tokenizer(sentence, return_tensors="pt").to(self.device)
                if inputs["input_ids"].shape[-1] == 0:
                    continue  # nothing this model can pronounce (e.g. only digits)
                torch.manual_seed(self.seed)  # the same reply always sounds the same
                with torch.no_grad():
                    wave = model(**inputs).waveform[0].cpu().numpy().astype(np.float32)
                parts += [wave, gap]
        if not parts:
            raise ValueError("no speakable text")
        return np.concatenate(parts[:-1]), rate


def encode_ogg_opus(samples, rate: int, ffmpeg: str = "ffmpeg") -> bytes:
    """Mono OGG/Opus, the only format WhatsApp plays as a voice note."""
    if shutil.which(ffmpeg) is None:
        raise RuntimeError("ffmpeg is not installed")
    import numpy as np

    raw = np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0).tobytes()
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "f32le", "-ar", str(rate), "-ac", "1",
         "-i", "pipe:0", "-c:a", "libopus", "-b:a", OPUS_BITRATE, "-application", "voip",
         "-ac", "1", "-f", "ogg", "pipe:1"],
        input=raw, capture_output=True, check=False, timeout=60,
    )
    if result.returncode != 0 or not result.stdout:
        raise RuntimeError(f"ffmpeg failed: {result.stderr.decode(errors='replace')[-200:]}")
    return result.stdout


class VoiceNotes:
    """Turns reply text into voice-note bytes, with a small in-memory cache.

    The cache key is a SHA-256 of the model and text, and the audio is never
    written to disk. Most replies repeat (same verdict, same tip), so a cache
    hit skips the model run.
    """

    def __init__(self, voices: dict[str, str], engine=None, encode=encode_ogg_opus, cache_size: int = 128) -> None:
        self.voices = {lang: model for lang, model in voices.items() if model}
        self._engine = engine
        self._engine_failed = False
        self.encode = encode
        self.cache_size = cache_size
        self._cache: OrderedDict[str, bytes] = OrderedDict()
        self._lock = threading.Lock()

    @property
    def engine(self):
        if self._engine is None and not self._engine_failed:
            try:
                self._engine = MMSEngine()
            except ImportError as exc:
                self._engine_failed = True
                log.warning("voice replies are off: %s is missing (pip install -r requirements-voice.txt)", exc.name)
        return self._engine

    def can_speak(self, lang: str) -> bool:
        return lang in self.voices and self.engine is not None

    def render(self, text: str, lang: str) -> bytes:
        """OGG/Opus bytes for ``text`` in ``lang``. Raises if it can't be made."""
        model_id = self.voices[lang]
        key = hashlib.sha256(f"{model_id}\n{text}".encode("utf-8")).hexdigest()
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        if self.engine is None:
            raise RuntimeError("no text-to-speech engine")
        samples, rate = self.engine.synthesize(text, model_id)
        audio = self.encode(samples, rate)
        with self._lock:
            self._cache[key] = audio
            while len(self._cache) > self.cache_size:
                self._cache.popitem(last=False)
        return audio
