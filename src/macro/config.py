"""Configuration loader for src/macro/ (config/macro.json)."""
import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict

from src.screening.config.settings import settings

CONFIG_PATH = settings.FEDERALES_ROOT / "config" / "macro.json"
PROMPTS_DIR = settings.FEDERALES_ROOT / "config" / "macro_prompts"


@lru_cache(maxsize=1)
def load() -> Dict[str, Any]:
    from src import user_settings

    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return user_settings.apply("macro", cfg)


def prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")
