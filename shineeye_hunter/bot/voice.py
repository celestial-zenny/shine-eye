"""Voice-note replies: reply -> speech -> OGG/Opus for WhatsApp.

The preferred voice is a real person: native speakers record each fixed reply
sentence once (``voices/<lang>/``) and a reply is stitched from those clips.
When a sentence has no recording yet, the reply is spoken by a model instead.

Model speech is made on our own server with Meta's MMS text-to-speech models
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
import os
import re
import shutil
import subprocess
import threading
import unicodedata
from array import array
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

REPLY_MODES = ("voice+text", "voice", "text")
SENTENCE_GAP = 0.35  # seconds of silence between sentences
OPUS_BITRATE = "24k"  # ~3 KB per second: a 30 s reply stays under WhatsApp's 512 KB play-button limit

# Letters people say one by one. INEC is said as a word, so it is left alone.
SPELLED = {"BVN", "NIN", "PVC", "PIN", "OTP", "CVR", "ATM", "SMS", "NG"}
EMOJI = re.compile("[\u2139\U0001F000-\U0001FAFF☀-➿️‍]")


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
    import numpy as np

    raw = np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0).tobytes()
    return encode_raw_ogg_opus(raw, rate, ffmpeg)


def encode_raw_ogg_opus(raw: bytes, rate: int, ffmpeg: str = "ffmpeg") -> bytes:
    """Mono float32 little-endian samples -> OGG/Opus voice-note bytes."""
    if shutil.which(ffmpeg) is None:
        raise RuntimeError("ffmpeg is not installed")
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "f32le", "-ar", str(rate), "-ac", "1",
         "-i", "pipe:0", "-c:a", "libopus", "-b:a", OPUS_BITRATE, "-application", "voip",
         "-ac", "1", "-f", "ogg", "pipe:1"],
        input=raw, capture_output=True, check=False, timeout=60,
    )
    if result.returncode != 0 or not result.stdout:
        raise RuntimeError(f"ffmpeg failed: {result.stderr.decode(errors='replace')[-200:]}")
    return result.stdout


CLIP_RATE = 48000  # every recorded clip is decoded to mono float32 at this rate
CLIP_GAP = 0.3  # seconds of silence between stitched clips
CLIP_EXTENSIONS = (".wav", ".m4a", ".ogg", ".opus", ".mp3", ".aac", ".amr", ".webm")
MAX_CLIP_SECONDS = 15.0
QUIET_PEAK = 0.05  # a clip whose loudest sample is below this was probably recorded too far away
# Trim leading and trailing silence, then bring every speaker to the same loudness.
CLIP_FILTER = ("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,"
               "areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,areverse,"
               "loudnorm=I=-18:TP=-2:LRA=11")
DEFAULT_VOICES_DIR = Path(__file__).resolve().parents[2] / "voices"


def clip_filename(clip_id: str) -> str:
    """"reasons.payment" -> "reasons_payment" (the file name without extension)."""
    return clip_id.replace(".", "_")


@dataclass
class ClipInfo:
    clip_id: str
    path: Path
    seconds: float
    peak: float


class ClipLibrary:
    """Recorded human voice clips: ``voices/<lang>/<section>_<key>.<ext>``.

    Native speakers record each fixed reply sentence once (see
    ``shineeye bot --clips-script``). A reply whose sentences are all recorded
    is stitched from those clips; anything else falls back to text-to-speech.
    Clips are decoded with ffmpeg (any phone format), trimmed, loudness
    normalised and cached in memory.
    """

    def __init__(self, root: str | Path | None = None, ffmpeg: str = "ffmpeg") -> None:
        self.root = Path(root or os.environ.get("SHINEEYE_VOICES_DIR") or DEFAULT_VOICES_DIR)
        self.ffmpeg = ffmpeg
        self._decoded: dict[tuple[str, float], bytes] = {}
        self._lock = threading.Lock()

    def path(self, lang: str, clip_id: str) -> Path | None:
        folder = self.root / lang
        for ext in CLIP_EXTENSIONS:
            candidate = folder / (clip_filename(clip_id) + ext)
            if candidate.is_file():
                return candidate
        return None

    def has_all(self, lang: str, clip_ids) -> bool:
        clip_ids = list(clip_ids)
        return bool(clip_ids) and all(self.path(lang, c) is not None for c in clip_ids)

    def recorded(self, lang: str) -> list[Path]:
        folder = self.root / lang
        if not folder.is_dir():
            return []
        return sorted(p for p in folder.iterdir() if p.suffix.lower() in CLIP_EXTENSIONS and p.is_file())

    def decode(self, path: Path) -> bytes:
        """Mono float32 samples at CLIP_RATE, trimmed and loudness-normalised."""
        key = (str(path), path.stat().st_mtime)
        with self._lock:
            if key in self._decoded:
                return self._decoded[key]
        if shutil.which(self.ffmpeg) is None:
            raise RuntimeError("ffmpeg is not installed")
        result = subprocess.run(
            [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(path), "-af", CLIP_FILTER,
             "-ac", "1", "-ar", str(CLIP_RATE), "-f", "f32le", "pipe:1"],
            capture_output=True, check=False, timeout=60,
        )
        if result.returncode != 0 or not result.stdout:
            raise RuntimeError(f"could not read {path.name}: {result.stderr.decode(errors='replace')[-200:]}")
        with self._lock:
            self._decoded[key] = result.stdout
        return result.stdout

    def stitch(self, lang: str, clip_ids) -> bytes:
        """Raw samples for the clips in order, with a short pause between them."""
        gap = b"\x00" * (4 * int(CLIP_RATE * CLIP_GAP))
        parts = []
        for clip_id in clip_ids:
            path = self.path(lang, clip_id)
            if path is None:
                raise FileNotFoundError(f"{lang}: no recording for {clip_id}")
            parts.append(self.decode(path))
        return gap.join(parts)

    def info(self, lang: str, clip_id: str) -> ClipInfo | None:
        path = self.path(lang, clip_id)
        if path is None:
            return None
        # Measure the raw recording (before normalising) so a too-quiet clip shows up.
        result = subprocess.run(
            [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(path),
             "-ac", "1", "-ar", "16000", "-f", "f32le", "pipe:1"],
            capture_output=True, check=False, timeout=60,
        )
        samples = array("f")
        samples.frombytes(result.stdout[: len(result.stdout) // 4 * 4])
        peak = max((abs(s) for s in samples), default=0.0)
        return ClipInfo(clip_id, path, len(samples) / 16000, peak)


class VoiceNotes:
    """Turns a reply into voice-note bytes, with a small in-memory cache.

    Recorded clips (``ClipLibrary``) win when every sentence of the reply is
    recorded in that language; otherwise the reply text is spoken by the MMS
    model. The cache key is a SHA-256 of what was rendered, and the audio is
    never written to disk. Most replies repeat (same verdict, same tip), so a
    cache hit skips the work.
    """

    def __init__(self, voices: dict[str, str], engine=None, encode=encode_ogg_opus, cache_size: int = 128,
                 clips: ClipLibrary | None = None, encode_raw=encode_raw_ogg_opus) -> None:
        self.voices = {lang: model for lang, model in voices.items() if model}
        self._engine = engine
        self._engine_failed = False
        self.encode = encode
        self.encode_raw = encode_raw
        self.clips = clips
        self.cache_size = cache_size
        self._cache: OrderedDict[str, bytes] = OrderedDict()
        self._lock = threading.Lock()

    def recorded(self, lang: str, clip_ids=()) -> bool:
        """True when every sentence of this reply has a human recording."""
        return self.clips is not None and self.clips.has_all(lang, clip_ids)

    def _cached(self, key: str) -> bytes | None:
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        return None

    def _store(self, key: str, audio: bytes) -> bytes:
        with self._lock:
            self._cache[key] = audio
            while len(self._cache) > self.cache_size:
                self._cache.popitem(last=False)
        return audio

    @property
    def engine(self):
        if self._engine is None and not self._engine_failed:
            try:
                self._engine = MMSEngine()
            except ImportError as exc:
                self._engine_failed = True
                log.warning("voice replies are off: %s is missing (pip install -r requirements-voice.txt)", exc.name)
        return self._engine

    def can_speak(self, lang: str, clip_ids=()) -> bool:
        # Clips first: a fully recorded reply needs no model (or torch) at all.
        return self.recorded(lang, clip_ids) or (lang in self.voices and self.engine is not None)

    def render(self, text: str, lang: str, clip_ids=()) -> bytes:
        """OGG/Opus bytes for the reply in ``lang``. Raises if it can't be made.

        Uses the recorded clips when every one in ``clip_ids`` exists,
        otherwise speaks ``text`` with the MMS model.
        """
        if self.recorded(lang, clip_ids):
            stamps = [f"{c}:{self.clips.path(lang, c).stat().st_mtime}" for c in clip_ids]
            key = hashlib.sha256(f"clips\n{lang}\n{'|'.join(stamps)}".encode("utf-8")).hexdigest()
            audio = self._cached(key)
            if audio is None:
                audio = self._store(key, self.encode_raw(self.clips.stitch(lang, clip_ids), CLIP_RATE))
            return audio
        model_id = self.voices[lang]
        key = hashlib.sha256(f"{model_id}\n{text}".encode("utf-8")).hexdigest()
        audio = self._cached(key)
        if audio is not None:
            return audio
        if self.engine is None:
            raise RuntimeError("no text-to-speech engine")
        samples, rate = self.engine.synthesize(text, model_id)
        return self._store(key, self.encode(samples, rate))
