"""Read the result of one FAST run as DEEP's input.

Opens <run_dir>/company_scores.json (written by `federales score`) and returns, per company that
survived the filter, its two scores (quality with its pillars and penalties, and valuation), its
classification and its DEEP selection exactly as FAST wrote them. Nothing is recalculated, defaulted or
repaired, and no FAST code is imported.
"""
import json
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Dict, Mapping, Optional, Tuple


@dataclass(frozen=True)
class FastCompanyResult:
    cik: str
    ticker: str
    name: str
    quality: Optional[float]                       # after penalties
    quality_before_penalties: Optional[float]
    pillars: Mapping[str, Optional[float]]
    penalties: Tuple[Mapping[str, Any], ...]       # the ones that took points
    valuation: Optional[float]
    combined: Optional[float]
    rank: Optional[int]
    deep_selected: bool
    gate: str                                      # 'auto' | 'manual' | 'blocked'
    selection_reason: str
    classification: Mapping[str, Any]
    record: Mapping[str, Any]


def _infer_gate(rec: Dict[str, Any], selection_cfg: Optional[Dict[str, Any]] = None) -> str:
    s = rec["selection"]
    if s.get("gate") in ("auto", "manual", "blocked"):
        return s["gate"]
    # Backward-compatible classification for historical runs written before Phase 3
    q = rec["quality"]
    comb = s.get("combined")
    qmin = float((selection_cfg or {}).get("min_quality", 70))
    auto_t = float((selection_cfg or {}).get("auto_threshold", 90))
    manual_t = float((selection_cfg or {}).get("manual_threshold", 80))
    ten_k = (rec.get("ten_k_check") or {}).get("status")
    if not q.get("covered") or q.get("score") is None or q["score"] < qmin or comb is None or ten_k == "BLOCKED":
        return "blocked"
    if comb >= auto_t:
        return "auto"
    if comb >= manual_t:
        return "manual"
    return "blocked"


def _company(rec: Dict[str, Any], selection_cfg: Optional[Dict[str, Any]] = None) -> FastCompanyResult:
    q, s = rec["quality"], rec["selection"]
    gate = _infer_gate(rec, selection_cfg)
    return FastCompanyResult(
        cik=str(rec["cik"]).zfill(10), ticker=rec["ticker"], name=rec["name"],
        quality=q["score"], quality_before_penalties=q["quality_before_penalties"],
        pillars=MappingProxyType({k: v["score"] for k, v in q["pillars"].items()}),
        penalties=tuple(MappingProxyType(p) for p in q["penalties"] if p.get("points")),
        valuation=rec["valuation"]["score"], combined=s["combined"], rank=s["rank"],
        deep_selected=bool(s["selected"]), gate=gate, selection_reason=s["reason"],
        classification=MappingProxyType(rec["classification"]), record=MappingProxyType(rec),
    )


def _strategy_selection_cfg(strategy_id: str) -> Optional[Dict[str, Any]]:
    from src.strategy import STRATEGIES_DIR
    for p in STRATEGIES_DIR.glob("*.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if d.get("strategy_id") == strategy_id:
                return d.get("selection")
        except Exception:
            continue
    return None


class FastRun:
    """All company results of one FAST run directory."""

    def __init__(self, run_dir: str):
        self.run_dir = Path(run_dir)
        path = self.run_dir / "company_scores.json"
        if not path.is_file():
            raise FileNotFoundError(f"{path} not found; run `federales score` first")
        payload = json.loads(path.read_text(encoding="utf-8"))
        self.data_cutoff: str = payload["data_cutoff"]
        self.strategy_id: str = payload["strategy_id"]
        self.strategy_version: str = payload["strategy_version"]
        sel_cfg = _strategy_selection_cfg(self.strategy_id)
        self.companies: Dict[str, FastCompanyResult] = {}
        for rec in payload["companies"]:
            res = _company(rec, sel_cfg)
            if res.cik in self.companies:
                raise ValueError(f"Duplicate CIK {res.cik} in {path}")
            self.companies[res.cik] = res

    def get(self, key: str) -> FastCompanyResult:
        """Look up a company by CIK (any zero padding) or ticker."""
        key = str(key).strip()
        if key.isdigit() and key.zfill(10) in self.companies:
            return self.companies[key.zfill(10)]
        for res in self.companies.values():
            if res.ticker.upper() == key.upper():
                return res
        raise KeyError(f"{key!r} is not in run {self.run_dir.name}")

    def deep_selected(self) -> Tuple[FastCompanyResult, ...]:
        """Companies the strategy automatically sends to DEEP, in order of rank."""
        return tuple(sorted((r for r in self.companies.values() if r.deep_selected), key=lambda r: r.rank or 999999))

    def deep_manual_eligible(self) -> Tuple[FastCompanyResult, ...]:
        """Companies in the manual zone (80 <= combined < 90 or capped auto), in order of rank."""
        return tuple(sorted((r for r in self.companies.values() if r.gate == "manual"), key=lambda r: r.rank or 999999))


def read_fast_run(run_dir: str) -> FastRun:
    return FastRun(run_dir)
