"""Sector profile of a company (config/sectors.json): the one definition for the filter and the score."""
import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional

SECTORS_FILE = Path(__file__).resolve().parents[2] / "config" / "sectors.json"
DEFAULT = "DEFAULT"


@lru_cache(maxsize=1)
def sectors() -> Dict[str, Any]:
    data = json.loads(SECTORS_FILE.read_text(encoding="utf-8"))
    missing = set(data["order"]) ^ set(data["profiles"])
    if missing:
        raise ValueError(f"{SECTORS_FILE.name}: 'order' and 'profiles' differ in {sorted(missing)}")
    return data


def profile_names():
    return tuple(sectors()["order"]) + (DEFAULT,)


def profile_of(sic: str, revenue_ttm: Optional[float] = None) -> str:
    sic = str(sic or "")
    for name in sectors()["order"]:
        spec = sectors()["profiles"][name]
        if not (sic.startswith(tuple(spec.get("sic_prefixes", ()))) or sic in spec.get("sic_codes", ())):
            continue
        cap = spec.get("max_revenue_ttm_usd")
        if cap is not None and revenue_ttm is not None and revenue_ttm >= cap:
            continue
        return name
    return DEFAULT


def normalization_years() -> int:
    return sectors()["profiles"]["CYCLICAL"]["normalization_years"]


INDUSTRIES_FILE = Path(__file__).resolve().parents[2] / "config" / "industries.json"


@lru_cache(maxsize=1)
def industries() -> Dict[str, Any]:
    return json.loads(INDUSTRIES_FILE.read_text(encoding="utf-8"))


def industry_of(sic: str) -> str:
    """Fama-French 12 industry of a SIC code (config/industries.json)."""
    try:
        code = int(str(sic))
    except ValueError:
        return industries()["other"]
    for name, ranges in industries()["industries"].items():
        if any(lo <= code <= hi for lo, hi in ranges):
            return name
    return industries()["other"]
