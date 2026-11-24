"""config/deep.json and the LLM prompts of config/deep_prompts/."""
import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parents[2]
CONFIG_FILE = ROOT / "config" / "deep.json"
PROMPTS_DIR = ROOT / "config" / "deep_prompts"


@lru_cache(maxsize=1)
def load() -> Dict[str, Any]:
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))


def prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


_DEFAULT_STRATEGY: Dict[str, Any] = {
    "buyback_benchmark": "base",
    "primary_metrics": ["weighted_return"],
    "show_no_growth_value": False,
    "show_pricing_power": False,
    "show_dividends": False,
    "show_insider_ownership": False,
    "smell_test": False,
}


def strategy_config(strategy_id: str) -> Dict[str, Any]:
    cfg = load().get("strategies") or {}
    return {**_DEFAULT_STRATEGY, **(cfg.get(strategy_id) or {})}
