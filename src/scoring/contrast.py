"""Contrast with the 10-K: the key figures of a company that goes to DEEP must appear in the statements of its
latest annual report as the company presents them (src/fetch/sec_statements.py).

Figures of the latest fiscal year, from the single extraction: revenue, operating income, net income, operating
cash flow, capex, cash, total assets, diluted shares and financial debt. A figure matches when a line of the
statements has the same value within the rounding of the statement (half a unit of its scale) or 0.5 %;
debt also matches the sum of the debt lines of the balance sheet. Each figure ends as
    MATCH            a line of the statements has the value
    CLOSE            the closest line differs by less than `close` (a definition, not an error: e.g. debt
                     that includes finance leases the balance sheet shows elsewhere)
    MISMATCH         the closest line differs by more: the figure must be reviewed
    NOT_PRESENTED    the statements have no line of that kind (e.g. diluted shares only in the notes)
    NOT_IN_CATALOG   the extraction has no value
    NONE_REPORTED    (debt) neither the extraction nor the balance sheet has financial debt (a balance sheet with
                     debt lines the extraction lacks is a MISMATCH)
FCF is also contrasted: operating cash flow − capex of the extraction against the same difference of the lines
found for them. The company ends as
    BLOCKED          a figure of `block_figures` (config/financial_data.json: ten_k_contrast) is a MISMATCH: it does
                     not go to DEEP until the figure is reviewed
    MISMATCH         another figure is a MISMATCH: it goes to DEEP with the warning
    MATCH            no mismatch
    NOT_CHECKED      the 10-K statements are not available
"""
import re
from typing import Any, Dict, List, Optional

from src.financials.config import param

FIGURES = {
    "revenue": "revenue", "operating_income": "operating_income", "net_income": "net_income",
    "operating_cash_flow": "operating_cash_flow", "capex": "capex", "cash_and_equivalents": "cash_and_equivalents",
    "total_assets": "total_assets", "shares_diluted_weighted_avg": "shares_diluted_weighted_avg",
}
DEBT_LABEL = re.compile(r"debt|notes payable|borrowing|commercial paper|loan|finance lease|convertible|senior notes", re.I)
NOT_DEBT_LABEL = re.compile(
    r"operating lease|right[- ]of[- ]use|asset|issuance|repayment|proceeds|payments|interest|discount|cost|receivable|allowance",
    re.I,
)
SHARE_LABEL = re.compile(r"weighted|diluted.*shares|shares.*diluted", re.I)
# Figures whose sign is their meaning (a loss is not a profit of the same size). A statement may present a
# loss as a positive number under a "loss" label; any other line must have the sign of the figure.
SIGNED = {"operating_income", "net_income", "operating_cash_flow"}
LOSS_LABEL = re.compile(r"\bloss", re.I)


def latest_accession(c) -> Optional[str]:
    fys = c.fiscal_years(1)
    if not fys:
        return None
    f = c.annual("revenue", fys[0][2]) or c.annual("total_assets", fys[0][2])
    return f.accn if f is not None and str(f.form).startswith("10-K") else None


def _matches(target: float, value: float, unit: float) -> bool:
    return abs(abs(value) - abs(target)) <= max(0.5 * unit, param("ten_k_contrast")["tolerance"] * abs(target))


def _same_sign(target: float, value: float, label: str) -> bool:
    if target == 0 or value == 0 or (target > 0) == (value > 0):
        return True
    return target < 0 < value and bool(LOSS_LABEL.search(label))


def check(c, statements: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    from src.financials.metrics import annual_value

    close = param("ten_k_contrast")["close"]
    if not statements or not statements.get("statements"):
        return {"status": "NOT_CHECKED", "reason": "10-K statements not available", "figures": {}}
    end = c.fiscal_years(1)[0][2]
    lines = [(s, label, v) for s in statements["statements"] for label, v in s["rows"]]
    out: Dict[str, Any] = {}
    for name, concept in FIGURES.items():
        target = annual_value(c, concept, end)
        if target is None:
            out[name] = {"status": "NOT_IN_CATALOG"}
            continue
        shares = concept.startswith("shares")
        if shares:
            raw_fact = c.annual(concept, end)
            if raw_fact is not None and getattr(raw_fact, "raw", None) is not None:
                target = float(raw_fact.raw)
        pool = [x for x in lines if SHARE_LABEL.search(x[1]) and "per share" not in x[1].lower()] if shares else lines
        if name in SIGNED:
            pool = [x for x in pool if _same_sign(target, x[2], x[1])]
        if shares and not pool:
            out[name] = {"status": "NOT_PRESENTED", "value": target}
            continue
        hits = [label for s, label, v in pool
                if _matches(target, v * (s["share_scale"] if shares else s["scale"]), s["share_scale"] if shares else s["scale"])]
        out[name] = _result(target, hits, pool, shares, close)
    debt = c.annual_debt(end).total
    balance = [s for s in statements["statements"] if ("balance" in s["title"].lower() or "financial condition"
                                                      in s["title"].lower()) and "parenthetical" not in s["title"].lower()]
    parts = [(label, v * balance[0]["scale"]) for label, v in balance[0]["rows"]
             if v and DEBT_LABEL.search(label) and not NOT_DEBT_LABEL.search(label)] if balance else []
    if debt is None and parts:
        # The extraction has no debt but the balance sheet shows debt lines: not "no debt" but a gap to review
        out["financial_debt"] = {"status": "MISMATCH", "value": None, "gap": None,
                                 "closest": [[label[:100], val] for label, val in parts[:2]],
                                 "reason": "the balance sheet shows debt the extraction does not have"}
    elif debt is None:
        out["financial_debt"] = {"status": "NONE_REPORTED"}
    else:
        hits = [label for s, label, v in lines if _matches(debt, v * s["scale"], s["scale"])]
        debt_lines = list(lines)
        if parts:
            total = sum(v for _, v in parts)
            debt_lines.append(({"scale": 1.0, "share_scale": 1.0}, "sum of " + " + ".join(l for l, _ in parts), total))
            if not hits and _matches(debt, total, balance[0]["scale"] * len(parts)):
                hits = [debt_lines[-1][1]]
        out["financial_debt"] = (_result(debt, hits, debt_lines, False, close) if debt
                                 else {"status": "MATCH", "value": 0.0, "line": "no debt"})
    out["fcf"] = _fcf(out, close)
    bad = [k for k, v in out.items() if v["status"] == "MISMATCH"]
    blocking = [k for k in bad if k in param("ten_k_contrast")["block_figures"]]
    status = "BLOCKED" if blocking else "MISMATCH" if bad else "MATCH"
    return {"status": status, "mismatches": bad, "blocking": blocking, "accession": statements.get("accession"),
            "fiscal_year_end": end, "figures": out}


def _statement_value(fig: Dict[str, Any]) -> Optional[float]:
    if fig["status"] == "MATCH":
        return fig["value"]
    return fig["closest"][0][1] if fig.get("closest") else None


def _fcf(out: Dict[str, Any], close: float) -> Dict[str, Any]:
    cfo, capex = out["operating_cash_flow"], out["capex"]
    if "value" not in cfo or "value" not in capex:
        return {"status": "NOT_IN_CATALOG"}
    target = cfo["value"] - abs(capex["value"])
    s_cfo, s_capex = _statement_value(cfo), _statement_value(capex)
    if s_cfo is None or s_capex is None or not target:
        return {"status": "NOT_PRESENTED", "value": target}
    stmt = s_cfo - abs(s_capex)
    gap = abs(stmt - target) / abs(target)
    status = "MATCH" if gap <= param("ten_k_contrast")["tolerance"] else "CLOSE" if gap <= close else "MISMATCH"
    return {"status": status, "value": target, "statement": stmt, "gap": round(gap, 4)}


def _result(target: float, hits: List[str], lines, shares: bool, close: float) -> Dict[str, Any]:
    if hits:
        return {"status": "MATCH", "value": target, "line": hits[0][:120]}
    near = sorted(((abs(abs(v * (s["share_scale"] if shares else s["scale"])) - abs(target)), label,
                    v * (s["share_scale"] if shares else s["scale"])) for s, label, v in lines))[:2]
    gap = near[0][0] / abs(target) if near and target else None
    status = "CLOSE" if gap is not None and gap <= close else "MISMATCH"
    return {"status": status, "value": target, "gap": None if gap is None else round(gap, 4),
            "closest": [[label[:100], val] for _, label, val in near]}
