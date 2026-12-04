"""Configuration loader for `src/technical/` (`config/technical.json`)."""
import json
from functools import lru_cache
from typing import Any, Dict

from src.screening.config.settings import settings

CONFIG_PATH = settings.FEDERALES_ROOT / "config" / "technical.json"
PROMPTS_DIR = settings.FEDERALES_ROOT / "config" / "technical_prompts"


@lru_cache(maxsize=1)
def load() -> Dict[str, Any]:
    from src import user_settings
    return user_settings.apply("technical", json.loads(CONFIG_PATH.read_text(encoding="utf-8")))


def prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")
