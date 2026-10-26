"""WhatsApp bot: forward a link or message, get a verdict in your language."""

from shineeye_hunter.bot.checker import Checker, Verdict
from shineeye_hunter.bot.classifier import Classifier
from shineeye_hunter.bot.config import BotConfig
from shineeye_hunter.bot.registry import Registry
from shineeye_hunter.bot.translations import Translations

__all__ = ["BotConfig", "Checker", "Classifier", "Registry", "Translations", "Verdict"]
