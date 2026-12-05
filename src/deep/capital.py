"""Capital allocation, balance sheet and customers (Python only, point in time).

- Goodwill impairments, acquisitions against free cash flow and buybacks against the real change in
  the number of shares, from companyfacts.
- Average repurchase price, from the table «Issuer Purchases of Equity Securities» of the 10-Qs and
  10-Ks of the last years (companyfacts rarely has the number of shares bought).
- Debt maturities of years 1-5, from companyfacts; without them, all the debt is assumed to mature
  within five years (said so in the detail).
- Customers above 10 % of revenue or receivables, from the XBRL of the last 10-K (the data has
  dimensions, so companyfacts does not carry it).
"""
import logging
import re
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

from src.deep import documents as D
from src.deep.collect import ARCHIVES, _get, cache_dir, filings
from src.deep.config import load
from src.deep.signals import Signal, ttm, quarters, instants, _d
from src.financials.facts import CompanyFacts
from src.screening.config.settings import settings
from src.screening.facts_cache import read_company_facts

logger = logging.getLogger(__name__)
MATURITY_TAGS = ["LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths",
                 "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearTwo",
                 "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearThree",
                 "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFour",
                 "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFive"]
MATURITY_AFTER_TAG = "LongTermDebtMaturitiesRepaymentsOfPrincipalAfterYearFive"
ALL_MATURITY_TAGS = MATURITY_TAGS + [MATURITY_AFTER_TAG]


# ---------------------------------------------------------------------------
# companyfacts tags DEEP needs that the FAST catalog does not have
# ---------------------------------------------------------------------------

def raw_facts(cik: str) -> Dict[str, Any]:
    data = read_company_facts(settings.FACTS_ZIP_PATH, cik)
    return (data or {}).get("facts", {}).get("us-gaap", {})


def annual(facts: Dict[str, Any], tag: str, cutoff: str, unit: str = "USD") -> List[Tuple[str, float]]:
    """[(fiscal year end, value)] of a yearly flow, latest first; each year as last filed before the cutoff."""
    best: Dict[str, Tuple[str, float]] = {}
    for f in facts.get(tag, {}).get("units", {}).get(unit, []):
        if f["filed"] > cutoff or not f.get("start") or not 350 <= (_d(f["end"]) - _d(f["start"])).days <= 380:
            continue
        if f["end"] not in best or f["filed"] > best[f["end"]][0]:
            best[f["end"]] = (f["filed"], f["val"])
    return sorted(((e, v) for e, (_, v) in best.items()), reverse=True)


def instant(facts: Dict[str, Any], tag: str, cutoff: str, unit: str = "USD") -> Optional[Tuple[str, float]]:
    pts = [(f["end"], f["filed"], f["val"]) for f in facts.get(tag, {}).get("units", {}).get(unit, []) if f["filed"] <= cutoff]
    return max(pts)[::2] if pts else None


# ---------------------------------------------------------------------------
# Average repurchase price
# ---------------------------------------------------------------------------

_ROW = re.compile(r"^(?P<label>.*?\d{4})\s+(?P<shares>\d[\d,]*(?:\.\d+)?)\s+\$\s*(?P<price>\d[\d,]*\.\d+)")
_PERIOD = re.compile(r"^(?:January|February|March|April|May|June|July|August|September|October|November|December)\b.*\d{4}$")
_SHARES = re.compile(r"\d[\d,]*(?:\.\d+)?")
_PRICE = re.compile(r"\$?\s*(\d[\d,]*\.\d+)")


def repurchase_rows(text: str) -> List[Tuple[str, float, float]]:
    """[(period, shares, average price)] of the monthly repurchase table of a 10-Q or 10-K (Part II,
    item 2; 10-K item 5). The share unit (thousands, millions) cancels out in the average price."""
    for m in re.finditer(r"(?i)average\s+price\s+(?:paid\s+)?per\s+share", text):
        out = []
        lines = [x.strip() for x in text[m.end(): m.end() + 3000].split("\n")]
        for i, line in enumerate(lines):
            if re.match(r"(?i)total(\s+[\d—–-]|$)", line):
                break
            row = _ROW.match(line)
            if row:
                out.append((row["label"], float(row["shares"].replace(",", "")), float(row["price"].replace(",", ""))))
            elif _PERIOD.match(line) and i + 2 < len(lines):          # one value per line
                sh, pr = _SHARES.fullmatch(lines[i + 1]), _PRICE.fullmatch(lines[i + 2])
                if sh and pr:
                    out.append((line, float(sh[0].replace(",", "")), float(pr[1].replace(",", ""))))
        if out:
            return out
    return []


def _split_factor(facts: Dict[str, Any], filing_date: str, cutoff: str) -> float:
    """Cumulative stock-split factor between figures as filed on `filing_date` and restated figures <= `cutoff`,
    derived from WeightedAverageNumberOfDilutedSharesOutstanding in companyfacts (1.0 if no split)."""
    sh_facts = facts.get("WeightedAverageNumberOfDilutedSharesOutstanding", {}).get("units", {}).get("shares", [])
    by_p: Dict[Tuple[str, str], List[Tuple[str, float]]] = {}
    for f in sh_facts:
        if f["filed"] <= cutoff and f.get("start") and f.get("val"):
            by_p.setdefault((f["start"], f["end"]), []).append((f["filed"], float(f["val"])))
    ratios = []
    for vals in by_p.values():
        vals.sort()
        at_file = [v for fl, v in vals if fl == filing_date]
        if at_file and at_file[0] > 0:
            ratios.append(vals[-1][1] / at_file[0])
    if not ratios:
        return 1.0
    ratios.sort()
    mid = ratios[len(ratios) // 2]
    if mid > 1.25:
        return float(round(mid))
    if mid < 0.8:
        return 1.0 / float(round(1.0 / mid))
    return 1.0


def quarterly_buybacks(facts: Dict[str, Any], cutoff: str) -> List[Tuple[str, float]]:
    """[(quarter_end, usd)] standalone quarterly share repurchase cash outflows from YTD/annual
    PaymentsForRepurchaseOfCommonStock (or PaymentsForRepurchaseOfEquity), latest first."""
    tag = ("PaymentsForRepurchaseOfCommonStock" if "PaymentsForRepurchaseOfCommonStock" in facts
           else "PaymentsForRepurchaseOfEquity")
    raw = [f for f in facts.get(tag, {}).get("units", {}).get("USD", [])
           if f["filed"] <= cutoff and f.get("start") and f.get("val") is not None]
    best: Dict[Tuple[str, str], Tuple[str, float]] = {}
    for f in raw:
        k = (f["start"], f["end"])
        if k not in best or f["filed"] > best[k][0]:
            best[k] = (f["filed"], float(f["val"]))
    by_start: Dict[str, List[Tuple[str, int, float]]] = {}
    for (s, e), (_, v) in best.items():
        days = (_d(e) - _d(s)).days
        if 70 <= days <= 385:
            by_start.setdefault(s, []).append((e, days, v))
    q: Dict[str, float] = {}
    for rows in by_start.values():
        rows.sort()
        prev_e, prev_v = None, 0.0
        for e, days, v in rows:
            if prev_e is None:
                if days <= 115:
                    q[e] = max(0.0, v)
            else:
                gap = (_d(e) - _d(prev_e)).days
                if 70 <= gap <= 115:
                    q[e] = max(0.0, v - prev_v)
            prev_e, prev_v = e, v
    return sorted(q.items(), reverse=True)


def repurchase_price(cik: str, cutoff: str, online: bool, years: int,
                     facts: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """Average price paid in the repurchases of the last `years`, weighted by shares and split-adjusted."""
    since = (date.fromisoformat(cutoff) - timedelta(days=365 * years)).isoformat()
    rf = facts if facts is not None else raw_facts(cik)
    rows = []
    for r in filings(cik, online, cutoff=cutoff):
        if r["form"] not in ("10-Q", "10-K") or not since < r["filingDate"] <= cutoff:
            continue
        folder = cache_dir() / "filings" / r["accessionNumber"]
        name = r["primaryDocument"].split("/")[-1]
        if not online and not (folder / name).is_file():
            continue
        raw = _get(f"{ARCHIVES}/{int(cik)}/{r['accessionNumber'].replace('-', '')}/{r['primaryDocument']}", folder / name)
        if raw:
            sf = _split_factor(rf, r["filingDate"], cutoff)
            for lbl, s_qty, pr in repurchase_rows(D.html_to_text(raw.decode("utf-8", errors="replace"))):
                rows.append((lbl, s_qty * sf, pr / sf))
    shares = sum(s for _, s, _ in rows)
    if not shares:
        return None
    return {"price": sum(s * p for _, s, p in rows) / shares, "months": len(rows), "since": since}


# ---------------------------------------------------------------------------
# Customer concentration
# ---------------------------------------------------------------------------

XBRLI = "{http://www.xbrl.org/2003/instance}"
XBRLDI = "{http://xbrl.org/2006/xbrldi}"
_GEO_AXIS = re.compile(r"geo|country|region|territor", re.I)
_NON_CUSTOMER_MEMBER = re.compile(
    r"(?:end\s*customers?|all\s*other\s*customers?|other\s*customers?|remaining\s*customers?|"
    r"direct\s*customers?|indirect\s*customers?|commercial\s*customers?|retail\s*customers?|"
    r"enterprise\s*customers?|government\s*customers?|non[\s-]*u\.?s\.?|domestic|foreign|"
    r"international|united\s*states|europe|asia|americas|north\s*america|china|taiwan|"
    r"all\s*other|total)\b",
    re.I,
)


def concentration(xml: bytes) -> List[Dict[str, Any]]:
    """[{benchmark: revenue|receivables, customer, share, end}] of individual customers above the
    disclosure threshold (ConcentrationRiskPercentage1 with a customer-concentration context), latest period.
    Discards geographic axes and aggregate/non-customer members."""
    root = ET.fromstring(xml)
    ctx = {}
    for c in root.iter(f"{XBRLI}context"):
        dims = {m.get("dimension", "").split(":")[-1]: m.text.strip().split(":")[-1] for m in c.iter(f"{XBRLDI}explicitMember")}
        bench = dims.get("ConcentrationRiskByBenchmarkAxis", "")
        kind = "revenue" if "Revenue" in bench else "receivables" if "Receivable" in bench else None
        if not kind or "Customer" not in dims.get("ConcentrationRiskByTypeAxis", ""):
            continue
        if any(_GEO_AXIS.search(ax) for ax in dims):
            continue
        who = dims.get("MajorCustomersAxis") or next(
            (v for k, v in dims.items()
             if k not in ("ConcentrationRiskByBenchmarkAxis", "ConcentrationRiskByTypeAxis",
                          "StatementBusinessSegmentsAxis", "ProductOrServiceAxis")),
            "",
        )
        label = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", who.removesuffix("Member")).strip() or "un cliente"
        if _NON_CUSTOMER_MEMBER.search(label):
            continue
        end = c.find(f"{XBRLI}period/{XBRLI}endDate")
        if end is None:
            end = c.find(f"{XBRLI}period/{XBRLI}instant")
        ctx[c.get("id")] = (kind, label, end.text.strip() if end is not None else "")
    raw_rows = [dict(zip(("benchmark", "customer", "end"), ctx[f.get("contextRef")]), share=float(f.text))
                for f in root.iter() if f.tag.endswith("}ConcentrationRiskPercentage1") and f.get("contextRef") in ctx and f.text]
    latest = max((r["end"] for r in raw_rows), default=None)
    best: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for r in raw_rows:
        if r["end"] != latest:
            continue
        key = (r["benchmark"], r["customer"])
        if key not in best or r["share"] > best[key]["share"]:
            best[key] = r
    return list(best.values())


def _last_instance(cik: str, form: str, cutoff: str, online: bool) -> Optional[Tuple[bytes, str]]:
    from src.deep.segments import _instance

    last = next((r for r in filings(cik, online, cutoff=cutoff) if r["form"] == form and r["filingDate"] <= cutoff), None)
    if not last:
        return None
    xml = _instance(cik, last, online)
    return (xml, last["filingDate"]) if xml else None


def _last_10k_instance(cik: str, cutoff: str, online: bool) -> Optional[bytes]:
    res = _last_instance(cik, "10-K", cutoff, online)
    return res[0] if res else None


# ---------------------------------------------------------------------------
# Signals
# ---------------------------------------------------------------------------

def _sum_years(pts: List[Tuple[str, float]], n: int) -> Optional[float]:
    return sum(v for _, v in pts[:n]) if len(pts) >= n else None


def _facts_signals_core(facts: Dict[str, Any], cf: CompanyFacts, cutoff: str) -> Tuple[
    List[Signal], int, List[str], Optional[float], Optional[Tuple[str, float]], Optional[Tuple[str, float]]
]:
    """Capital-allocation signals computable strictly from raw companyfacts (no SEC documents, no network)."""
    cfg = load()["capital"]
    n = cfg["years"]
    out: List[Signal] = []
    flags, why = 0, []

    imp = annual(facts, "GoodwillImpairmentLoss", cutoff)
    gw = sorted(((e, v) for e, v in instants(cf, "goodwill")), reverse=True)
    if gw:
        start = next((v for e, v in gw if (_d(gw[0][0]) - _d(e)).days >= 365 * n - 30), gw[-1][1])
        total = sum(v for e, v in imp if (_d(cutoff) - _d(e)).days <= 365 * n)
        share = total / start if start else None
        if share is not None:
            out.append(Signal("goodwill_impairment_share", share, gw[0][0],
                              f"deterioros del fondo de comercio de {n} años: {total / 1e6:,.0f} M$ sobre {start / 1e6:,.0f} M$ "
                              f"de fondo de comercio al principio" + ("" if imp else " (no declara deterioros)")))
            if share >= cfg["impairment_flag_share"]:
                flags, why = flags + 1, why + ["deteriora fondo de comercio"]

    acq = annual(facts, "PaymentsToAcquireBusinessesNetOfCashAcquired", cutoff)
    ocf, capex = annual(facts, "NetCashProvidedByUsedInOperatingActivities", cutoff), dict(annual(facts, "PaymentsToAcquirePropertyPlantAndEquipment", cutoff))
    fcf = [(e, v - capex.get(e, 0.0)) for e, v in ocf]
    a, f = _sum_years(acq, n) if acq else 0.0, _sum_years(fcf, n)
    if a is not None and f and f > 0:     # a is None: acquisitions reported in fewer than n years
        out.append(Signal("acquisitions_to_fcf", a / f, fcf[0][0], f"compras de empresas de {n} años ({a / 1e6:,.0f} M$) "
                          f"frente al flujo de caja libre ({f / 1e6:,.0f} M$)" + ("" if acq else "; no declara compras")))

    shares = quarters(cf, "shares_diluted_weighted_avg")
    buy_q = quarterly_buybacks(facts, cutoff)
    buy_a = annual(facts, "PaymentsForRepurchaseOfCommonStock", cutoff) or annual(facts, "PaymentsForRepurchaseOfEquity", cutoff)
    now = shares[0] if shares else None
    then = next((s for s in shares if (_d(now[0]) - _d(s[0])).days >= 365 * n - 30), None) if now else None
    gross = None
    if now and then:
        in_win = [v for e, v in buy_q if then[0] < e <= now[0]]
        if len(in_win) >= 4 * n - 1:
            gross = sum(in_win)
    if gross is None and buy_a:
        gross = _sum_years(buy_a, n)
    if now and then and now[1] > 0 and then[1] > 0:
        change = (now[1] / then[1]) ** (1 / n) - 1
        detail = f"acciones diluidas {then[1] / 1e6:,.0f} M ({then[0]}) → {now[1] / 1e6:,.0f} M ({now[0]})"
        sbc = ttm(quarters(cf, "stock_based_compensation"))
        if gross:
            detail += f"; recompras brutas de {n} años {gross / 1e6:,.0f} M$"
        if sbc:
            detail += f"; remuneración en acciones de 12 meses {sbc[1] / 1e6:,.0f} M$"
        out.append(Signal("share_count_change", change, now[0], detail + " (variación anual)"))
    return out, flags, why, gross, now, then


def facts_signals(facts: Dict[str, Any], cf: CompanyFacts, cutoff: str) -> List[Signal]:
    """Deterministic capital signals from raw us-gaap companyfacts only (used by DEEP --no-llm)."""
    out, flags, why, _, _, _ = _facts_signals_core(facts, cf, cutoff)
    if out:
        out.append(Signal("capital_allocation_flags", float(flags), cutoff, "; ".join(why) or "sin indicios"))
    return out


def signals(cik: str, cf: CompanyFacts, cutoff: str, online: bool, price: Optional[float]) -> List[Signal]:
    cfg = load()["capital"]
    n = cfg["years"]
    facts = raw_facts(cik)
    out, flags, why, gross, now, then = _facts_signals_core(facts, cf, cutoff)
    rp = repurchase_price(cik, cutoff, online, n, facts=facts)
    if now and then and gross and rp:
        bought = gross / rp["price"]
        out.append(Signal("buyback_net_reduction", (then[1] - now[1]) / bought, now[0],
                          f"reducción real de acciones ({(then[1] - now[1]) / 1e6:,.1f} M) frente a las compradas "
                          f"({bought / 1e6:,.1f} M a {rp['price']:.2f} $ de media): el resto compensa la emisión"))
    if rp and price:
        ratio = rp["price"] / price
        out.append(Signal("buyback_price_to_price", ratio, cutoff,
                          f"precio medio de recompra desde {rp['since']} ({rp['price']:.2f} $, {rp['months']} meses de la tabla "
                          f"de recompras del 10-Q/10-K) frente al precio de hoy ({price:.2f} $)"))
    if out:
        out.append(Signal("capital_allocation_flags", float(flags), cutoff, "; ".join(why) or "sin indicios"))

    xml = _last_10k_instance(cik, cutoff, online)
    if xml:
        try:
            rows = concentration(xml)
        except ET.ParseError:
            rows = []
        for bench, name in (("revenue", "customer_max_revenue_share"), ("receivables", "customer_max_receivables_share")):
            b = [r for r in rows if r["benchmark"] == bench]
            if b:
                top = max(b, key=lambda r: r["share"])
                out.append(Signal(name, top["share"], top["end"], f"{len(b)} cliente(s) por encima del umbral de información; "
                                  f"el mayor: {top['customer']} ({top['share']:.0%})"))
        if not rows:
            out.append(Signal("customer_max_revenue_share", None, None, "el 10-K no informa de clientes por encima del 10 %"))
    return out


def value_signals(cf: CompanyFacts, market: Optional[Dict[str, float]], ticker: str, cutoff: str,
                  discount_rate: float) -> List[Signal]:
    """Value-investing signals computed in Python from the exact same catalog formulas as FAST:
    no-growth value (normal maintenance cash flow / discount_rate − net debt), margin of safety vs NGV,
    dividends (yield, maintenance-FCF coverage, 5-year cuts history) and total shareholder yield."""
    from src.deep import valuation as V
    from src.financials.catalog import Company

    if not market or not (market.get("price") and market.get("shares")):
        return []
    price, shares, nd = market["price"], market["shares"], market["net_debt"]
    cap = price * shares
    c = Company(cf, {"price": price, "market_cap": cap}, ticker, cutoff)
    out: List[Signal] = []

    nm_fcf = c.value("normalized_maintenance_fcf_ttm")
    if nm_fcf is not None:
        _, ngv_ps = V.no_growth_value(nm_fcf, nd, shares, discount_rate)
        out.append(Signal(
            "no_growth_value_per_share", ngv_ps, cutoff,
            f"valor sin crecimiento (caja normal de mantenimiento {nm_fcf / 1e6:,.0f} M$ / tasa {discount_rate:.0%} "
            f"− deuda neta {nd / 1e6:,.0f} M$, entre {shares / 1e6:,.1f} M acciones) frente al precio de {price:.2f} $",
        ))
        out.append(Signal(
            "no_growth_value_to_price", ngv_ps / price, cutoff,
            f"valor sin crecimiento ({ngv_ps:.2f} $) dividido entre el precio actual ({price:.2f} $)",
        ))
        mos_ngv = V.margin_of_safety(ngv_ps, price)
        if mos_ngv is not None:
            out.append(Signal(
                "margin_of_safety_no_growth", mos_ngv, cutoff,
                f"margen de seguridad frente al valor sin crecimiento ({ngv_ps:.2f} $ frente a {price:.2f} $)",
            ))

    div_paid = c.value("dividends_paid_ttm")
    div_yield = c.value("dividend_yield_ttm")
    if div_yield is not None and div_paid and div_paid > 0:
        out.append(Signal("dividend_yield_ttm", div_yield, cutoff,
                          f"dividendos pagados de 12 meses ({div_paid / 1e6:,.0f} M$) sobre capitalización ({cap / 1e6:,.0f} M$)"))
    else:
        out.append(Signal("dividend_yield_ttm", 0.0, cutoff, "no paga dividendo en efectivo en los últimos 12 meses"))
    div_cov = c.value("dividend_coverage_ttm")
    if div_cov is not None:
        maint_fcf = c.value("maintenance_fcf_ttm")
        out.append(Signal("dividend_coverage_ttm", div_cov, cutoff,
                          f"caja de mantenimiento de 12 meses ({(maint_fcf or 0) / 1e6:,.0f} M$) / dividendos ({(div_paid or 0) / 1e6:,.0f} M$)"))
    div_cuts = c.value("dividend_cuts_5y")
    if div_cuts is not None:
        ann_divs = [(fy, cf.annual["dividends_paid"][fy].val) for fy in sorted(cf.annual.get("dividends_paid", {}))[-6:]
                    if cf.annual["dividends_paid"][fy].val is not None]
        hist_txt = (f" ({ann_divs[0][0]}: {ann_divs[0][1] / 1e6:,.0f} M$ → {ann_divs[-1][0]}: {ann_divs[-1][1] / 1e6:,.0f} M$)"
                    if len(ann_divs) >= 2 else "")
        out.append(Signal("dividend_cuts_5y", div_cuts, cutoff,
                          f"{int(div_cuts)} recorte(s) anual(es) del dividendo (>10 %) en los últimos 5 años{hist_txt}"))
    sh_yield = c.value("shareholder_yield_ttm")
    if sh_yield is not None:
        out.append(Signal("shareholder_yield_ttm", sh_yield, cutoff,
                          "rentabilidad total para el accionista (dividendos + recompras netas / capitalización, 12 meses)"))
    return out


def buyback_against_value(sigs: List[Signal], price: float, base_value: float,
                          benchmark_label: str = "valor del escenario normal") -> None:
    """After the scenarios: the average price paid in buybacks against the benchmark value
    (base value for mid/large; prudent value — no-growth or bear — for value_investing).
    Adds one flag to capital_allocation_flags when ratio > expensive_buyback_to_base_value."""
    by = {s.name: s for s in sigs}
    bp, flags = by.get("buyback_price_to_price"), by.get("capital_allocation_flags")
    if not (bp and flags and base_value and base_value > 0 and price):
        return
    paid = bp.value * price
    ratio = paid / base_value
    sigs.append(Signal("buyback_price_to_value", ratio, bp.as_of,
                       f"precio medio de recompra ({paid:.2f} $) frente al {benchmark_label} ({base_value:.2f} $)"))
    if ratio > load()["capital"]["expensive_buyback_to_base_value"]:
        flags.value += 1
        flags.detail = "recompra caro" if flags.detail == "sin indicios" else f"{flags.detail}; recompra caro"


def xbrl_maturities(xml: bytes) -> Optional[Dict[str, Any]]:
    """Parse LongTermDebtMaturitiesRepaymentsOfPrincipal* (years 1-5 and after year 5) from an XBRL
    instance, keeping only un-dimensioned contexts at the latest reported date."""
    root = ET.fromstring(xml)
    ctx: Dict[str, str] = {}
    for c in root.iter(f"{XBRLI}context"):
        if list(c.iter(f"{XBRLDI}explicitMember")) or list(c.iter(f"{XBRLDI}typedMember")):
            continue
        p = c.find(f"{XBRLI}period/{XBRLI}instant")
        if p is None:
            p = c.find(f"{XBRLI}period/{XBRLI}endDate")
        if p is not None and p.text:
            ctx[c.get("id")] = p.text.strip()
    found: Dict[Tuple[str, str], float] = {}
    wanted = set(ALL_MATURITY_TAGS)
    for f in root.iter():
        tag = f.tag.split("}")[-1]
        if tag in wanted and f.get("contextRef") in ctx and f.text:
            try:
                found[(ctx[f.get("contextRef")], tag)] = float(f.text)
            except ValueError:
                pass
    if not found:
        return None
    end = max(d for d, _ in found)
    return {"years": [found.get((end, t), 0.0) for t in MATURITY_TAGS],
            "after_year_five": found.get((end, MATURITY_AFTER_TAG), 0.0), "as_of": end}


def _current_debt(cf: CompanyFacts, cutoff: str) -> Tuple[float, Optional[str]]:
    """Total financial debt on the latest balance sheet (same freshness rules as FAST)."""
    from src.financials.catalog import Company

    c = Company(cf, {}, "", cutoff)
    bal_date = c.balance_date()
    d = c.debt(bal_date) if bal_date else None
    if d and d.total is not None:
        return float(d.total), bal_date
    if bal_date:
        return 0.0, bal_date
    return 0.0, None


def _current_cash(cf: CompanyFacts, cutoff: str) -> float:
    """Cash plus short-term marketable investments on the latest balance sheet (same definition as FAST)."""
    from src.financials.catalog import Company
    from src.financials.metrics import _cash_and_sti

    c = Company(cf, {}, "", cutoff)
    v = _cash_and_sti(c)
    if v.ok and v.value is not None:
        return float(v.value)
    combined = instants(cf, "cash_and_short_term_investments")
    if combined:
        return float(combined[0][1])
    ce = instants(cf, "cash_and_equivalents")
    sti = instants(cf, "short_term_investments")
    if ce:
        sti_same = next((val for d, val in sti if d == ce[0][0]), 0.0)
        return float(ce[0][1]) + float(sti_same)
    return 0.0


def maturities(cik: str, cf: CompanyFacts, cutoff: str, online: bool = False) -> Dict[str, Any]:
    """{years: [debt maturing in years 1..5], after_year_five, cash, as_of, source}.

    Checks the latest 10-Q XBRL first; if the 10-Q does not carry the principal maturity schedule,
    falls back to the latest 10-K XBRL (and fresh companyfacts). Without a schedule, resolves current
    balance-sheet debt and, if non-zero, spreads it equally over 5 years (stated in `source`)."""
    max_age = load()["capital"]["maturity_max_age_days"]
    debt, bal_date = _current_debt(cf, cutoff)
    ref = bal_date or cutoff
    cash = _current_cash(cf, cutoff)
    # 1. Try latest 10-Q XBRL instance first (only if newer than latest 10-K)
    tenq = _last_instance(cik, "10-Q", cutoff, online)
    tenk = _last_instance(cik, "10-K", cutoff, online)
    if tenq and (not tenk or tenq[1] > tenk[1]):
        try:
            sched_q = xbrl_maturities(tenq[0])
        except ET.ParseError:
            sched_q = None
        if sched_q and (_d(ref) - _d(sched_q["as_of"])).days <= max_age:
            return {**sched_q, "cash": cash, "source": "calendario de vencimientos del 10-Q (XBRL)"}
    # 2. Fall back to companyfacts (fresh) or latest 10-K XBRL instance
    facts = raw_facts(cik)
    vals = {t: instant(facts, t, cutoff) for t in ALL_MATURITY_TAGS}
    fresh = {t: v for t, v in vals.items() if v and (_d(ref) - _d(v[0])).days <= max_age}
    if fresh:
        end = max(v[0] for v in fresh.values())
        return {"years": [fresh[t][1] if t in fresh and fresh[t][0] == end else 0.0 for t in MATURITY_TAGS],
                "after_year_five": fresh[MATURITY_AFTER_TAG][1] if MATURITY_AFTER_TAG in fresh and fresh[MATURITY_AFTER_TAG][0] == end else 0.0,
                "cash": cash, "as_of": end, "source": "calendario de vencimientos del 10-K (XBRL)"}
    if tenk:
        try:
            sched_k = xbrl_maturities(tenk[0])
        except ET.ParseError:
            sched_k = None
        if sched_k and (_d(ref) - _d(sched_k["as_of"])).days <= max_age:
            return {**sched_k, "cash": cash, "source": "calendario de vencimientos del 10-K (XBRL)"}
    if debt <= 0:
        return {"years": [0.0] * 5, "after_year_five": 0.0, "cash": cash, "as_of": bal_date,
                "source": "sin deuda financiera en el último balance"}
    return {"years": [debt / 5] * 5, "after_year_five": None, "cash": cash, "as_of": bal_date,
            "source": "sin calendario de vencimientos en el XBRL: se supone que toda la deuda vence en 5 años, a partes iguales"}


def bear_balance(mat: Dict[str, Any], bear_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Cash at the end of each of years 1-5 of the bear scenario if the company pays its maturities
    with its cash and its (FCF − SBC) and neither borrows nor issues shares."""
    cash, path = mat["cash"], []
    for due, row in zip(mat["years"], bear_rows):
        cash += row["cash_flow"] - due
        path.append({"year": row["year"], "period_end": row.get("period_end"), "due": due, "cash_flow": row["cash_flow"], "cash": cash})
    low = min(path, key=lambda r: r["cash"]) if path else None
    return {"path": path, "holds": bool(path) and low["cash"] >= 0, "lowest": low, "source": mat["source"],
            "as_of": mat.get("as_of"), "start_cash": mat["cash"], "due_total": sum(mat["years"]),
            "after_year_five": mat.get("after_year_five")}
