"""Reply templates (``data/translations.yaml``) and reply formatting."""

from __future__ import annotations

import string
from pathlib import Path

import yaml

from shineeye_hunter.bot.classifier import DEFAULT_LANGUAGE, fold
from shineeye_hunter.bot.voice import speakable

DEFAULT_TRANSLATIONS = Path(__file__).parent / "data" / "translations.yaml"
SECTIONS = ("verdict", "reasons", "tips", "messages")
MAX_REASONS = 2
# Voice notes are core: these languages must always have a voice (about.voice).
VOICE_REQUIRED = ("en", "pcm", "ha", "yo", "ig")

# A message that is only one of these words opens the language menu
# ("language" in English, Hausa, Yoruba, Igbo, Fulfulde, Efik).
MENU_WORDS = {"language", "languages", "lang", "harshe", "ede", "asusu", "demngal", "usem"}
AUTO_WORDS = {"auto", "automatic"}


def _norm(text) -> str:
    return " ".join(fold(str(text)).replace("/", " ").strip(" .!?").split())


def placeholders(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


class Translations:
    def __init__(self, path: str | Path = DEFAULT_TRANSLATIONS) -> None:
        self.data: dict = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        if DEFAULT_LANGUAGE not in self.data:
            raise ValueError(f"{path}: the {DEFAULT_LANGUAGE!r} section is required")

    @property
    def languages(self) -> list[str]:
        return list(self.data)

    def about(self, lang: str) -> dict:
        return (self.data.get(lang) or {}).get("about") or {}

    def name(self, lang: str) -> str:
        return str(self.about(lang).get("name") or lang)

    def voice(self, lang: str) -> str:
        """Text-to-speech model for voice-note replies, or "" for text only."""
        return str(self.about(lang).get("voice") or "")

    def menu(self, lang: str) -> str:
        names = ", ".join(self.name(code) for code in self.languages)
        return self.text(lang, "messages", "language_menu", languages=names)

    def command(self, text: str) -> tuple[str, str | None] | None:
        """A language command, or None for an ordinary message.

        ("menu", None) for "language", ("auto", None) for "auto" and
        ("set", code) when the whole message is a language name or alias.
        """
        phrase = _norm(text)
        if phrase in MENU_WORDS:
            return ("menu", None)
        if phrase in AUTO_WORDS:
            return ("auto", None)
        for code in self.languages:
            if phrase in {_norm(n) for n in [self.name(code), *(self.about(code).get("aliases") or [])]}:
                return ("set", code)
        return None

    def text(self, lang: str, section: str, key: str, **params) -> str:
        """Template in ``lang``, falling back to English when it is missing."""
        template = (self.data.get(lang) or {}).get(section, {}).get(key)
        if not template:
            template = self.data[DEFAULT_LANGUAGE][section][key]
        try:
            return str(template).format(**params)
        except (KeyError, IndexError, ValueError):
            # A broken edit in one language must not break the reply.
            return str(self.data[DEFAULT_LANGUAGE][section][key]).format(**params)

    def problems(self) -> list[str]:
        """Missing keys, placeholder mismatches against English and missing core voices."""
        issues = []
        base = self.data[DEFAULT_LANGUAGE]
        for lang, sections in self.data.items():
            # Recorded voice notes only, no written text yet: every text line falls back to English.
            text_in_english = lang != DEFAULT_LANGUAGE and self.about(lang).get("text_language") == DEFAULT_LANGUAGE
            pending = set(self.about(lang).get("untranslated") or [])
            for section in SECTIONS:
                if text_in_english:
                    break
                for key, template in base.get(section, {}).items():
                    other = (sections or {}).get(section, {}).get(key)
                    if not other and f"{section}.{key}" in pending:
                        continue  # declared untranslated: goes out in English for now
                    if not other:
                        issues.append(f"{lang}: missing {section}.{key}")
                    elif placeholders(str(other)) != placeholders(str(template)):
                        issues.append(f"{lang}: {section}.{key} must use {sorted(placeholders(str(template)))}")
            if not self.about(lang).get("name"):
                issues.append(f"{lang}: missing about.name")
        for lang in VOICE_REQUIRED:
            if lang in self.data and not self.voice(lang):
                issues.append(f"{lang}: missing about.voice (voice notes are required for this language)")
        return issues

    def untranslated(self, lang: str, verdict: str, reasons: list[tuple[str, dict]]) -> bool:
        """True if a line of this reply is on ``lang``'s untranslated list (so it goes out in English)."""
        pending = set(self.about(lang).get("untranslated") or [])
        keys = [f"verdict.{verdict}", f"tips.{verdict}", *(f"reasons.{key}" for key, _ in reasons[:MAX_REASONS])]
        return any(key in pending and not (self.data.get(lang) or {}).get(key.split(".")[0], {}).get(key.split(".")[1])
                   for key in keys)

    def reply(self, lang: str, verdict: str, reasons: list[tuple[str, dict]]) -> str:
        lines = [f"*{self.text(lang, 'verdict', verdict)}*"]
        if lang != DEFAULT_LANGUAGE and self.about(lang).get("english_backup"):
            # Unreviewed translation: the English verdict keeps the warning clear.
            lines.append(f"({self.text(DEFAULT_LANGUAGE, 'verdict', verdict)})")
        lines += [f"• {self.text(lang, 'reasons', key, **params)}" for key, params in reasons[:MAX_REASONS]]
        lines.append(f"💡 {self.text(lang, 'tips', verdict)}")
        lines.append(f"_{self.text(lang, 'messages', 'footer')}_")
        return "\n".join(lines)

    def speech(self, lang: str, verdict: str, reasons: list[tuple[str, dict]]) -> str:
        """What the voice note says: the reply without markup or the English backup line."""
        lines = [self.text(lang, "verdict", verdict)]
        lines += [self.text(lang, "reasons", key, **params) for key, params in reasons[:MAX_REASONS]]
        lines += [self.text(lang, "tips", verdict), self.text(lang, "messages", "footer")]
        return speakable("\n".join(lines))

    def speech_clips(self, verdict: str, reasons: list[tuple[str, dict]]) -> tuple[str, ...]:
        """Recorded clip IDs for the voice note, in the order they are spoken."""
        return (f"verdict.{verdict}", *(f"reasons.{key}" for key, _ in reasons[:MAX_REASONS]),
                f"tips.{verdict}", "messages.footer")

    def spoken(self, lang: str, section: str, key: str) -> tuple[str, bool] | None:
        """The sentence a speaker records for one clip, and whether it is still
        English (needs translating while recording).

        Templates with a domain or other detail ({domain}) are recorded from
        their generic ``spoken`` wording ("The link looks like INEC ...");
        the exact detail is in the text reply sent right after. None when a
        template has a placeholder and no spoken wording (it stays text-only).
        """
        template = (self.data.get(lang) or {}).get(section, {}).get(key)
        if template and not placeholders(str(template)):
            return speakable(str(template)), False
        override = ((self.data.get(lang) or {}).get("spoken") or {}).get(section, {}).get(key)
        if override:
            return speakable(str(override)), False
        if not template:
            template = self.data[DEFAULT_LANGUAGE].get(section, {}).get(key)
            if template and not placeholders(str(template)):
                return speakable(str(template)), lang != DEFAULT_LANGUAGE
        english = ((self.data[DEFAULT_LANGUAGE].get("spoken") or {}).get(section, {}).get(key))
        if english:
            return speakable(str(english)), lang != DEFAULT_LANGUAGE
        return None

    def clip_script(self, lang: str) -> list[dict]:
        """Every sentence to record for ``lang``: clip ID, file name and wording."""
        rows = []
        for section in SECTIONS:
            for key in self.data[DEFAULT_LANGUAGE].get(section, {}):
                spoken = self.spoken(lang, section, key)
                if spoken is None:
                    continue
                text, translate = spoken
                clip_id = f"{section}.{key}"
                rows.append({"clip_id": clip_id, "file": clip_id.replace(".", "_"),
                             "text": text, "translate": translate})
        return rows

    def message(self, lang: str, key: str, **params) -> str:
        return self.text(lang, "messages", key, **params)
