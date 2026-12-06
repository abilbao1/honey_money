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


def exit_sma_weeks(cfg: Dict[str, Any], strategy_id: str) -> int:
    from src.labels import strategy_cli_key
    from src.strategy import load as load_strategy

    rules = (cfg.get("rules") or {}).get("trend_exit") or load()["rules"]["trend_exit"]
    if strategy_id:
        try:
            strategy = load_strategy(strategy_cli_key(strategy_id))
        except (ValueError, FileNotFoundError):
            strategy = {}
        weeks = (strategy.get("exit_monitoring") or {}).get("overextension_sma_weeks")
        if weeks:
            return int(weeks)
    return int(rules["default_sma_weeks"])
