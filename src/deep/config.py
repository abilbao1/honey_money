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
