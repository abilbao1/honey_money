"""Insiders and activists in the year before the cutoff, from the SEC filing index of the company.

Form 4 (XML of each filing): open-market purchases (code P) against discretionary open-market sales
(code S not under a 10b5-1 plan, by its box or a footnote that mentions the plan). Grants, option
exercises and shares withheld for taxes are not signals and are left out. Schedule 13D filed by others
(an investor with more than 5 % and intent to influence) is counted as an activist presence.
"""
import logging
import re
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from src.deep.collect import ARCHIVES, _get, cache_dir, filings
from src.deep.config import load
from src.deep.signals import Signal

logger = logging.getLogger(__name__)
PLAN = re.compile(r"10b5-?1", re.I)


def _v(node: Optional[ET.Element], path: str) -> Optional[str]:
    x = node.find(path) if node is not None else None
    return x.text.strip() if x is not None and x.text else None


def parse_form4(xml: bytes) -> List[Dict[str, Any]]:
    """Open-market transactions (P and S) of one Form 4."""
    root = ET.fromstring(xml)
    plan_box = _v(root, "aff10b5One") in ("1", "true")
    notes = {f.get("id"): f.text or "" for f in root.iter("footnote")}
    owner = _v(root, "reportingOwner/reportingOwnerId/rptOwnerName")
    rel = root.find("reportingOwner/reportingOwnerRelationship")
    title = _v(rel, "officerTitle") or ("consejero" if _v(rel, "isDirector") in ("1", "true") else "")
    out = []
    for t in root.iter("nonDerivativeTransaction"):
        code = _v(t, "transactionCoding/transactionCode")
        if code not in ("P", "S"):
            continue
        shares = float(_v(t, "transactionAmounts/transactionShares/value") or 0)
        price = float(_v(t, "transactionAmounts/transactionPricePerShare/value") or 0)
        refs = [f.get("id") for f in t.iter("footnoteId")]
        planned = plan_box or any(PLAN.search(notes.get(r, "")) for r in refs)
        out.append({"date": _v(t, "transactionDate/value"), "owner": owner, "title": title, "code": code,
                    "value": shares * price, "planned": bool(planned and code == "S")})
    return out


def _form4(cik: str, r: Dict[str, Any], online: bool) -> List[Dict[str, Any]]:
    name = r["primaryDocument"].split("/")[-1]
    dest = cache_dir() / "form4" / f"{r['accessionNumber']}.xml"
    if not dest.is_file() and not online:
        return []
    raw = _get(f"{ARCHIVES}/{int(cik)}/{r['accessionNumber'].replace('-', '')}/{name}", dest)
    try:
        return parse_form4(raw) if raw else []
    except ET.ParseError:
        logger.warning(f"  Form 4 {r['accessionNumber']} unreadable")
        return []


def signals(cik: str, cutoff: str, online: bool) -> List[Signal]:
    days = load()["signals"]["insider_lookback_days"]
    since = (date.fromisoformat(cutoff) - timedelta(days=days)).isoformat()
    rows = [r for r in filings(cik, online) if since <= r["filingDate"] <= cutoff]
    tx = [t for r in rows if r["form"] == "4" for t in _form4(cik, r, online)]
    buys = [t for t in tx if t["code"] == "P"]
    sales = [t for t in tx if t["code"] == "S" and not t["planned"]]
    planned = [t for t in tx if t["code"] == "S" and t["planned"]]
    money = lambda ts: sum(t["value"] for t in ts)
    people = lambda ts: len({t["owner"] for t in ts})
    detail = (f"{len(buys)} compras en mercado abierto ({money(buys) / 1e6:,.1f} M$, {people(buys)} personas); "
              f"{len(sales)} ventas discrecionales ({money(sales) / 1e6:,.1f} M$, {people(sales)} personas); "
              f"{len(planned)} ventas con plan 10b5-1 ({money(planned) / 1e6:,.1f} M$); Form 4 de {days} días")
    out = [Signal("insider_net_open_market", money(buys) - money(sales), cutoff, detail)]
    d13 = [r for r in rows if re.fullmatch(r"(SC|SCHEDULE) 13D(/A)?", r["form"])]
    out.append(Signal("activist_13d", float(len(d13)), d13[0]["filingDate"] if d13 else cutoff,
                      "Schedule 13D presentados por terceros: " + (", ".join(r["filingDate"] for r in d13) or "ninguno")))
    return out
