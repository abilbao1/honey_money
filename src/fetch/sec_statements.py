"""Financial statements of a 10-K as the company presents them (SEC "R" pages of the filing).

For one filing: FilingSummary.xml lists the statements (MenuCategory "Statements"); each R page is a table
whose header gives the scale ("$ in Millions", "shares in Thousands"). Every row of the latest period
becomes (label, value in units). The parsed statements are kept in data/cache/sec_statements/<accession>.json,
so an offline run reads them without network. Used by src/scoring/contrast.py to check the figures of the
companies that go to DEEP against their 10-K.
"""
import html
import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.fetch.sec_http import fetch_sec_bytes
from src.screening.config.settings import settings

logger = logging.getLogger(__name__)
SCALES = {"thousands": 1e3, "millions": 1e6, "billions": 1e9}


def cache_path(accession: str) -> Path:
    return settings.CACHE_DIR / "sec_statements" / f"{accession}.json"


def load(accession: str) -> Optional[Dict[str, Any]]:
    p = cache_path(accession)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def _number(cell: str) -> Optional[float]:
    s = cell.replace("$", "").replace(",", "").replace(" ", "")
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def parse_statement(page: str) -> Dict[str, Any]:
    """{"title", "scale", "share_scale", "rows": [[label, value of the first period in units]]}."""
    head = _text(re.search(r"<th[^>]*>(.*?)</th>", page, re.S).group(1)) if "<th" in page else ""
    low = head.lower()
    scale = next((v for k, v in SCALES.items() if f"$ in {k}" in low), 1.0)
    share_scale = next((v for k, v in SCALES.items() if f"shares in {k}" in low), 1.0)
    rows = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        cells = [_text(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)]
        if len(cells) < 2:
            continue
        nums = [_number(c) for c in cells[1:]]
        first = next((n for n in nums if n is not None), None)
        if first is not None:
            rows.append([cells[0], first])
    return {"title": head, "scale": scale, "share_scale": share_scale, "rows": rows}


def fetch(cik: str, accession: str) -> Optional[Dict[str, Any]]:
    """Download (once) and parse the statements of one filing; None if the SEC does not serve them."""
    cached = load(accession)
    if cached is not None:
        return cached
    base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}"
    raw = fetch_sec_bytes(f"{base}/FilingSummary.xml")
    if raw is None:
        return None
    statements: List[Dict[str, Any]] = []
    for rep in re.findall(r"<Report[^>]*>(.*?)</Report>", raw.decode("utf-8", "replace"), re.S):
        cat = re.search(r"<MenuCategory>(.*?)</MenuCategory>", rep, re.S)
        name = re.search(r"<HtmlFileName>(.*?)</HtmlFileName>", rep, re.S)
        if not (cat and name and cat.group(1).strip() == "Statements"):
            continue
        page = fetch_sec_bytes(f"{base}/{name.group(1).strip()}")
        if page:
            statements.append(parse_statement(page.decode("utf-8", "replace")))
    out = {"cik": str(cik).zfill(10), "accession": accession, "statements": statements}
    p = cache_path(accession)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out), encoding="utf-8")
    return out


def run_for(filings: Dict[str, str]) -> None:
    """{cik: accession of its latest 10-K}: downloads what is not cached yet."""
    for cik, accession in filings.items():
        if accession and load(accession) is None:
            logger.info(f"10-K statements of {cik} ({accession})")
            fetch(cik, accession)
