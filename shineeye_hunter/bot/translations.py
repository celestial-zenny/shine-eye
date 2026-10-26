"""Reply templates (``data/translations.yaml``) and reply formatting."""

from __future__ import annotations

import string
from pathlib import Path

import yaml

from shineeye_hunter.bot.classifier import DEFAULT_LANGUAGE

DEFAULT_TRANSLATIONS = Path(__file__).parent / "data" / "translations.yaml"
SECTIONS = ("verdict", "reasons", "tips", "messages")
MAX_REASONS = 2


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
        """Missing keys and placeholder mismatches against English."""
        issues = []
        base = self.data[DEFAULT_LANGUAGE]
        for lang, sections in self.data.items():
            for section in SECTIONS:
                for key, template in base.get(section, {}).items():
                    other = (sections or {}).get(section, {}).get(key)
                    if not other:
                        issues.append(f"{lang}: missing {section}.{key}")
                    elif placeholders(str(other)) != placeholders(str(template)):
                        issues.append(f"{lang}: {section}.{key} must use {sorted(placeholders(str(template)))}")
        return issues

    def reply(self, lang: str, verdict: str, reasons: list[tuple[str, dict]]) -> str:
        lines = [f"*{self.text(lang, 'verdict', verdict)}*"]
        lines += [f"• {self.text(lang, 'reasons', key, **params)}" for key, params in reasons[:MAX_REASONS]]
        lines.append(f"💡 {self.text(lang, 'tips', verdict)}")
        lines.append(f"_{self.text(lang, 'messages', 'footer')}_")
        return "\n".join(lines)

    def message(self, lang: str, key: str) -> str:
        return self.text(lang, "messages", key)
