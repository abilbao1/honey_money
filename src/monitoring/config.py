"""Configuration loader for `config/monitoring.json`."""
from functools import lru_cache
import json
from pathlib import Path
from typing import Any, Dict

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = REPO_ROOT / "config" / "monitoring.json"


@lru_cache(maxsize=1)
def load() -> Dict[str, Any]:
    from src import user_settings
    return user_settings.apply("monitoring", json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
