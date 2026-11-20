# -*- coding: utf-8 -*-
"""Macro parameters (risk-free rate, equity risk premium) from config/macro.json."""

import json
from pathlib import Path
from functools import lru_cache
from typing import Optional

MACRO_CONFIG = Path(__file__).resolve().parents[3] / "config" / "macro.json"


def _config() -> dict:
    return json.loads(MACRO_CONFIG.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def screening_wacc() -> dict:
    """Cost of capital assumptions of the Stage 1 filter (config/macro.json: screening_wacc)."""
    return _config()["screening_wacc"]


def get_risk_free_rate(data_cutoff: Optional[str] = None) -> dict:
    cfg = _config()
    cutoff_date = data_cutoff[:10] if data_cutoff and len(data_cutoff) >= 10 else cfg["erp_as_of_date"]
    return {
        "risk_free_rate": cfg["risk_free_rate"],
        "risk_free_rate_date": cutoff_date,
        "risk_free_rate_source": "FROZEN_MACRO_POLICY_SNAPSHOT",
    }


def get_macro_data(data_cutoff: Optional[str] = None) -> dict:
    cfg = _config()
    macro = get_risk_free_rate(data_cutoff=data_cutoff)
    macro["equity_risk_premium"] = cfg["equity_risk_premium"]
    macro["erp_as_of_date"] = cfg["erp_as_of_date"]
    macro["erp_source"] = cfg["erp_source"]
    macro["country_risk_premium"] = cfg["country_risk_premium"]
    macro["crp_method"] = "US_LISTED_MVP"
    macro["crp_status"] = "NOT_ADJUSTED_FOR_FOREIGN_EXPOSURE"
    return macro
