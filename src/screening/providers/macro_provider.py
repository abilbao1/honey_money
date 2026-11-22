# -*- coding: utf-8 -*-
"""Cost of capital of the mid/large filter (config/macro.json: screening_wacc)."""

import json
from pathlib import Path
from functools import lru_cache

MACRO_CONFIG = Path(__file__).resolve().parents[3] / "config" / "macro.json"


def _config() -> dict:
    return json.loads(MACRO_CONFIG.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def screening_wacc() -> dict:
    """Cost of capital assumptions of the Stage 1 filter (config/macro.json: screening_wacc)."""
    return _config()["screening_wacc"]

