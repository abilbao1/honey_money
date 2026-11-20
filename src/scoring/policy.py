"""The FAST scoring policy, read once from config/policies/fast_scoring.json."""
import json
from functools import lru_cache
from pathlib import Path

from src.scoring.contracts.fast_scoring import FastScoringPolicyV2

POLICY_FILE = Path(__file__).resolve().parents[2] / "config" / "policies" / "fast_scoring.json"


@lru_cache(maxsize=1)
def load_policy() -> FastScoringPolicyV2:
    return FastScoringPolicyV2(**json.loads(POLICY_FILE.read_text(encoding="utf-8")))
