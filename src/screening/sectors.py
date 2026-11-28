"""Sector profile of a company (config/sectors.json): the one definition for the filter and the score."""
import json
import re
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


def _sic_matches(sic: str, spec: Dict[str, Any]) -> bool:
    return sic.startswith(tuple(spec.get("sic_prefixes", ()))) or sic in spec.get("sic_codes", ())


def _also_matches(test: Dict[str, Any], sic: str, name: str, revenue_ttm: Optional[float], company) -> bool:
    """One of the `also` tests of a profile on the company's own data (see config/sectors.json)."""
    if "name_pattern" in test:
        cap = test.get("max_revenue_ttm_usd")
        return bool(re.search(test["name_pattern"], name or "", re.I)) and (cap is None or not revenue_ttm or revenue_ttm < cap)
    if "asset_share" in test:
        t = test["asset_share"]
        if company is None or not _sic_matches(sic, t):
            return False
        part = company.annual_latest(t["concept"])         # Schedule III comes with the 10-K only
        if not part.ok:
            return False
        assets = company.annual("total_assets", part.as_of)
        return assets is not None and assets.val > 0 and part.value >= t["min_share_of_assets"] * assets.val
    raise ValueError(f"{SECTORS_FILE.name}: unknown test {sorted(test)}")


def profile_of(sic: str, revenue_ttm: Optional[float] = None, name: str = "", company=None) -> str:
    """Sector profile of a company; `name` and `company` (a catalog Company) feed the `also` tests."""
    sic = "" if sic is None or str(sic) in ("None", "nan") else str(sic)
    for prof in sectors()["order"]:
        spec = sectors()["profiles"][prof]
        if _sic_matches(sic, spec):
            cap = spec.get("max_revenue_ttm_usd")
            if cap is None or revenue_ttm is None or revenue_ttm < cap:
                return prof
        if any(_also_matches(t, sic, name, revenue_ttm, company) for t in spec.get("also", ())):
            return prof
    return DEFAULT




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
