"""Filter of a strategy: hygiene (what is not analysed) and mandate (the strategy's hard rules).

decide() runs in the worker processes on one company of the catalog; the result says whether it passes
and, if not, why:
    HYGIENE       left out by the hygiene of the strategy (sector profile, foreign issuer)
    DATA_QUALITY  a required metric, or a metric a rule needs, has no value
    ECONOMIC      a rule of the mandate fails
"""
from typing import Any, Dict

from src.screening import rules
from src.screening.sectors import profile_of


def decide(c, sic: str, strategy: Dict[str, Any]) -> Dict[str, Any]:
    hyg = strategy["hygiene"]
    profile = profile_of(sic, c.value("revenue_ttm"))
    out = {"profile": profile, "passed": False, "failure_type": "", "reasons": [], "missing": [], "branches": []}
    if profile in hyg.get("exclude_profiles", []):
        out.update(failure_type="HYGIENE", reasons=[f"sector profile {profile} is not analysed by this strategy"])
        return out
    if hyg.get("exclude_foreign_issuers") and c.facts.is_foreign:
        out.update(failure_type="HYGIENE", reasons=["foreign private issuer (20-F / 40-F), out of scope"])
        return out
    lacking = [f"{name} missing ({c.get(name).status})" for name in hyg.get("required_metrics", []) if not c.get(name).ok]
    if lacking:
        out.update(failure_type="DATA_QUALITY", missing=lacking, reasons=lacking)
        return out
    res = rules.evaluate(strategy["mandate"], c, profile)
    out.update(passed=res.passed, missing=res.missing, branches=res.branches,
               reasons=res.failed or res.missing,
               failure_type="" if res.passed else ("ECONOMIC" if res.status == rules.FAIL else "DATA_QUALITY"))
    return out
