"""Revenue by segment, product and geography, from the XBRL of the last 10-Q or 10-K filed on or before
the cutoff. Each report carries the same period of the year before, so growth is measured within one
report even when the company reorganises its segments.
"""
import logging
import re
import xml.etree.ElementTree as ET
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from src.deep.collect import ARCHIVES, _get, cache_dir, filings
from src.deep.config import load
from src.deep.signals import Signal
from src.financials.config import load_config

logger = logging.getLogger(__name__)
XBRLI = "{http://www.xbrl.org/2003/instance}"
XBRLDI = "{http://xbrl.org/2006/xbrldi}"


def _label(member: str) -> str:
    name = member.split(":")[-1].removesuffix("Member")
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)


def _contexts(root: ET.Element, axes: List[str]) -> Dict[str, Tuple[str, str, str, str]]:
    """{context id: (axis, member, start, end)} of duration contexts with a single member of one of `axes`."""
    out = {}
    for c in root.iter(f"{XBRLI}context"):
        members = [m for m in c.iter(f"{XBRLDI}explicitMember")         # "operating segments" only qualifies
                   if not (m.get("dimension", "").endswith("ConsolidationItemsAxis") and m.text.strip().endswith("OperatingSegmentsMember"))]
        start, end = c.find(f"{XBRLI}period/{XBRLI}startDate"), c.find(f"{XBRLI}period/{XBRLI}endDate")
        if len(members) != 1 or start is None or end is None or list(c.iter(f"{XBRLDI}typedMember")):
            continue
        axis = members[0].get("dimension", "").split(":")[-1]
        if axis in axes:
            out[c.get("id")] = (axis, members[0].text.strip(), start.text.strip(), end.text.strip())
    return out


def parse(xml: bytes, revenue_tags: List[str], axes: List[str]) -> List[Dict[str, Any]]:
    """[{axis, member, end, value, prior, share}] for the latest period of the report (quarter if any)."""
    root = ET.fromstring(xml)
    ctx = _contexts(root, axes)
    for tag in revenue_tags:
        facts = [(ctx[f.get("contextRef")], float(f.text)) for f in root.iter()
                 if f.tag.endswith("}" + tag) and f.get("contextRef") in ctx and f.text and f.get("unitRef", "").lower() == "usd"]
        if facts:
            break
    else:
        return []

    def days(c):
        return (date.fromisoformat(c[3]) - date.fromisoformat(c[2])).days

    quarter = [f for f in facts if 80 <= days(f[0]) <= 100]
    facts = quarter or [f for f in facts if 330 <= days(f[0]) <= 400]
    if not facts:
        return []
    latest = max(c[3] for c, _ in facts)
    values: Dict[Tuple[str, str, str], float] = {}
    for (axis, member, _, end), v in facts:
        values[(axis, member, end)] = v
    out = []
    for (axis, member, end), v in values.items():
        if end != latest:
            continue
        prior = next((pv for (a, m, e), pv in values.items() if a == axis and m == member
                      and 345 <= (date.fromisoformat(latest) - date.fromisoformat(e)).days <= 385), None)
        total = sum(x for (a, _, e), x in values.items() if a == axis and e == latest)
        out.append({"axis": axis, "member": member, "label": _label(member), "end": end, "value": v, "prior": prior,
                    "share": v / total if total else None, "months": 3 if quarter else 12})
    return out


def _instance(cik: str, r: Dict[str, Any], online: bool) -> Optional[bytes]:
    folder = cache_dir() / "filings" / r["accessionNumber"]
    stem = r["primaryDocument"].rsplit(".", 1)[0]
    dest = folder / f"{stem}_htm.xml"
    if not dest.is_file() and not online:
        return None
    return _get(f"{ARCHIVES}/{int(cik)}/{r['accessionNumber'].replace('-', '')}/{stem}_htm.xml", dest)


def signals(cik: str, cutoff: str, online: bool) -> List[Signal]:
    cfg = load()["signals"]["segments"]
    last = next((r for r in filings(cik, online) if r["form"] in ("10-Q", "10-K") and r["filingDate"] <= cutoff), None)
    raw = _instance(cik, last, online) if last else None
    if not raw:
        return []
    try:
        rows = parse(raw, list(load_config().concepts["revenue"].tags["us-gaap"]), cfg["axes"])
    except ET.ParseError:
        logger.warning(f"  XBRL of {last['accessionNumber']} unreadable")
        return []
    out = []
    for axis in cfg["axes"]:
        top = sorted((r for r in rows if r["axis"] == axis), key=lambda r: -r["value"])[: cfg["max_members"]]
        for r in top:
            if r["prior"]:
                out.append(Signal(f"segment:{axis.removesuffix('Axis')}:{r['label']}", r["value"] / r["prior"] - 1, r["end"],
                                  f"ingresos de {r['months']} meses {r['value'] / 1e6:,.0f} M$ ({r['share']:.0%} del total del eje) "
                                  f"frente a {r['prior'] / 1e6:,.0f} M$ un año antes; {last['form']} de {last['filingDate']}"))
    return out
