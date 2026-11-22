"""Accounting integrity signals of a company, from the SEC documentary snapshot of the cutoff
(src/fetch/sec_documents.py), for the penalties of the score.

    restatement_material  8-K Item 4.02 (non-reliance) or a periodic report that flags a clawback analysis
                          of a restatement, in the last `lookback_years`
    restatement_any       the above, or a periodic report that discloses an error correction
    material_weakness     in the latest annual report or a later 10-Q
    adverse_icfr          adverse opinion on internal control in the latest annual report
    qualified_opinion     qualified audit opinion in the latest annual report
    late_filing           NT 10-K / NT 10-Q in the last `lookback_years` (not NT 11-K: that is the employee plan)
Each signal is a short text with the evidence (form and date), "" when absent, or None when the snapshot has
no evidence for the company (foreign issuer, documents not downloaded).
"""
from datetime import date
from typing import Any, Dict, Optional

ANNUAL = ("10-K", "10-K/A", "10-KT", "10-KT/A")
LATE_FORMS = ("NT 10-K", "NT 10-K/A", "NT 10-Q", "NT 10-Q/A")
SIGNALS = ("restatement_material", "restatement_any", "material_weakness", "adverse_icfr", "qualified_opinion", "late_filing")


def _since(cutoff: str, years: int) -> str:
    d = date.fromisoformat(cutoff[:10])
    try:
        return d.replace(year=d.year - years).isoformat()
    except ValueError:
        return d.replace(year=d.year - years, day=28).isoformat()


def signals(entity: Optional[Dict[str, Any]], cutoff: str, lookback_years: int) -> Dict[str, Optional[str]]:
    none = {k: None for k in SIGNALS}
    if not entity or entity.get("submissions_available") is not True:
        return none
    cutoff = cutoff[:10]
    since = _since(cutoff, lookback_years)
    periodic = [p for p in entity.get("periodic_filings_inspected", []) if str(p.get("filed_at", "")) <= cutoff]
    annual = sorted((p for p in periodic if str(p.get("form", "")).upper() in ANNUAL),
                    key=lambda p: (str(p.get("filed_at", "")), str(p.get("acceptance_datetime", ""))), reverse=True)
    if not annual or str(annual[0].get("opinion_type", "")).upper() in ("", "NONE", "UNINSPECTED"):
        return none
    latest = annual[0]
    recent = [p for p in periodic if since <= str(p.get("filed_at", "")) <= cutoff]

    def ev(p):
        return f"{p.get('form')} {p.get('filed_at')}"

    item402 = [r for r in entity.get("current_reports_8k", [])
               if since <= str(r.get("filed_at", "")) <= cutoff and "4.02" in r.get("items", [])]
    clawback = [p for p in recent if p.get("restatement_recovery_flag") is True]
    corrected = [p for p in recent if p.get("financial_restatement_disclosed") is True and p.get("error_correction_flag") is not False]
    material = [f"8-K 4.02 {r.get('filed_at')}" for r in item402] + [ev(p) for p in clawback]
    later_q = [p for p in periodic if str(p.get("form", "")).upper() in ("10-Q", "10-Q/A")
               and str(latest.get("filed_at", "")) < str(p.get("filed_at", "")) <= cutoff]
    mw = [ev(p) for p in [latest] + later_q if p.get("material_weakness_active")]
    icfr = str(latest.get("icfr_status", "")).upper() in ("ADVERSE", "ADVERSE_ICFR") or \
        str(latest.get("auditor_icfr_opinion", "")).upper() in ("ADVERSE", "ADVERSE_ICFR")
    late = [f"{l.get('form')} {l.get('filed_at')}" for l in entity.get("late_filing_notifications", [])
            if since <= str(l.get("filed_at", "")) <= cutoff and str(l.get("form", "")).upper() in LATE_FORMS]
    return {
        "restatement_material": "; ".join(material),
        "restatement_any": "; ".join(material + [ev(p) for p in corrected]),
        "material_weakness": "; ".join(mw),
        "adverse_icfr": ev(latest) if icfr else "",
        "qualified_opinion": ev(latest) if str(latest.get("opinion_type", "")).upper() == "QUALIFIED" else "",
        "late_filing": "; ".join(late),
    }
