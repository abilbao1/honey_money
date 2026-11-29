"""Catalog of metrics: the only way the filter, the score and the strategies ask for a number.

Every metric has a name, a definition, a window, a unit and a function that computes it from
one company's facts. Every value carries the date of its data and, when it is missing, why:

    NOT_REPORTED    no viene: the company does not report it
    NOT_APPLICABLE  no aplica (e.g. runway of a company that does not burn cash)
    STALE           dato antiguo: the last value is older than the company's latest period
    NOT_COMPUTABLE  no se puede calcular (insufficient history, zero or negative base...)
    IMPLAUSIBLE     dato inverosímil: left out by the plausibility controls of the extraction
                    (scale error x1000, spike, impossible sign); the note says why

A new metric is one function decorated with @metric in src/financials/metrics.py.
"""
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from src.financials.config import param
from src.financials.debt import Debt, resolve_debt
from src.financials.facts import CompanyFacts, Fact, days_between

OK = "OK"
NOT_REPORTED = "NOT_REPORTED"
NOT_APPLICABLE = "NOT_APPLICABLE"
STALE = "STALE"
NOT_COMPUTABLE = "NOT_COMPUTABLE"
IMPLAUSIBLE = "IMPLAUSIBLE"
NON_POSITIVE = "non-positive"   # note of a NOT_COMPUTABLE growth whose base or value is <= 0 (the data exist)
REASONS = {OK: "disponible", NOT_REPORTED: "no viene", NOT_APPLICABLE: "no aplica",
           STALE: "dato antiguo", NOT_COMPUTABLE: "no se puede calcular", IMPLAUSIBLE: "dato inverosímil"}
WINDOWS = ("TTM", "LATEST", "LATEST_FY", "1Y", "3Y", "5Y", "ANNUAL_SERIES", "MARKET")
UNITS = ("USD", "RATIO", "SHARES", "MONTHS", "BOOL", "COUNT", "USD_PER_SHARE", "SERIES", "LABEL")


@dataclass(frozen=True)
class Value:
    value: Any = None
    status: str = OK
    as_of: Optional[str] = None
    note: str = ""          # source tags, how it was derived, warnings or why it is missing

    @property
    def ok(self) -> bool:
        return self.status == OK and self.value is not None


def missing(status: str, note: str = "", as_of: Optional[str] = None) -> Value:
    return Value(None, status, as_of, note)


def first_missing(*values: Value) -> Value:
    """The first value that is not OK (to propagate why an input is missing)."""
    for v in values:
        if not v.ok:
            return missing(v.status or NOT_COMPUTABLE, v.note, v.as_of)
    return missing(NOT_COMPUTABLE)


@dataclass(frozen=True)
class Metric:
    name: str
    definition: str
    window: str
    unit: str
    fn: Callable[["Company"], Value]


CATALOG: Dict[str, Metric] = {}


def metric(name: str, *, window: str, unit: str, definition: str):
    if window not in WINDOWS or unit not in UNITS:
        raise ValueError(f"metric {name}: bad window {window!r} or unit {unit!r}")

    def register(fn):
        if name in CATALOG:
            raise ValueError(f"metric {name} defined twice")
        CATALOG[name] = Metric(name, definition, window, unit, fn)
        return fn
    return register


class UnknownMetricError(ValueError):
    pass


def catalog() -> Dict[str, Metric]:
    import src.financials.metrics  # noqa: F401  (registers the metrics)
    return CATALOG


def require(names: Iterable[str], where: str) -> None:
    """Stops with a clear error if any name is not a metric of the catalog."""
    unknown = sorted({n for n in names if n not in catalog()})
    if unknown:
        raise UnknownMetricError(
            f"{where} names metrics that do not exist in the catalog: {', '.join(unknown)}. "
            f"Available: see src/financials/metrics.py ({len(CATALOG)} metrics).")


# ---------------------------------------------------------------------------
# One company
# ---------------------------------------------------------------------------

def _note(facts: Iterable[Fact]) -> str:
    tags = []
    for f in facts:
        label = f.tag + ("" if f.how == "reported" else f" ({f.how})")
        if label not in tags:
            tags.append(label)
    return ", ".join(tags)


class Company:
    """Facts of one company plus its market data; computes and remembers catalog values."""

    def __init__(self, facts: CompanyFacts, market: Optional[Dict[str, Any]] = None,
                 ticker: str = "", cutoff: str = ""):
        self.facts = facts
        self.market = market or {}
        self.ticker = ticker
        self.cutoff = (cutoff or "")[:10]
        self._values: Dict[str, Value] = {}
        self._debt: Dict[str, Debt] = {}

    def get(self, name: str) -> Value:
        v = self._values.get(name)
        if v is None:
            m = catalog().get(name)
            if m is None:
                raise UnknownMetricError(f"unknown metric {name!r}")
            v = m.fn(self)
            self._values[name] = v
        return v

    def value(self, name: str) -> Any:
        v = self.get(name)
        return v.value if v.ok else None

    def all_values(self, names: Optional[Iterable[str]] = None) -> Dict[str, Value]:
        return {n: self.get(n) for n in (names or catalog())}

    # -- quarterly flows --------------------------------------------------

    def ttm(self, concept: str, years_back: int = 0, quarters_back: int = 0, average: bool = False) -> Value:
        """Sum (or day-weighted average) of four consecutive quarters. The latest quarter must be
        current; years_back / quarters_back move the window back from it."""
        v = self._ttm(concept, years_back, quarters_back, average)
        if not v.ok:
            since = self.facts.latest_period_end
            rej = self.rejected(concept, since, 365 * (years_back + 1) + 100)
            if rej:
                return missing(IMPLAUSIBLE, f"{concept}: {rej}")
        return v

    def rejected(self, concept: str, until: Optional[str], window_days: int) -> str:
        """Reason of the latest value of `concept` left out as implausible in the `window_days` before `until`."""
        if not until:
            return ""
        rows = [r for r in self.facts.rejected.get(concept, ()) if r.get("action") != "corrected"
                and r["end"] <= until and days_between(r["end"], until) <= window_days]
        if not rows:
            return ""
        r = max(rows, key=lambda r: r["end"])
        return f"{r['end']} {r['tag']} {r['val']:,.0f} left out ({r['reason']})"

    def _ttm(self, concept: str, years_back: int, quarters_back: int, average: bool) -> Value:
        qs = self.facts.quarters.get(concept) or []
        if not qs:
            return missing(NOT_REPORTED, concept)
        if not self.facts.is_current(qs[0].end):
            alt = None if quarters_back else self._ttm_without_current_quarter(concept, years_back, average)
            return alt if alt is not None else missing(STALE, f"{concept}: last quarter {qs[0].end}", qs[0].end)
        if years_back:
            shift = 365 * years_back - 15
            idx = next((i for i, q in enumerate(qs) if days_between(q.end, qs[0].end) >= shift), None)
        else:
            idx = quarters_back
        problem = self._window_problem(concept, qs, idx)
        if problem:
            end = qs[idx].end if (idx is not None and idx < len(qs)) else None
            alt = None if end is None else self._ttm_from_year_to_date(concept, end, average)
            return alt if alt is not None else missing(NOT_COMPUTABLE, problem)
        window = qs[idx:idx + 4]
        if average:
            days = [q.days for q in window]
            val = sum(q.val * d for q, d in zip(window, days)) / sum(days)
        else:
            val = sum(q.val for q in window)
        return Value(val, OK, window[0].end, _note(window))

    @staticmethod
    def _window_problem(concept: str, qs: List[Fact], idx: Optional[int]) -> str:
        if idx is None or idx + 4 > len(qs):
            return f"{concept}: insufficient quarterly history"
        window = qs[idx:idx + 4]
        if len({q.how == "partial" for q in window}) > 1:
            return f"{concept}: the quarters mix the total and one of its parts"
        max_gap = param("ttm_max_gap_days")
        for newer, older in zip(window, window[1:]):
            if abs(days_between(older.end, newer.start)) > max_gap:
                return f"{concept}: missing quarter before {newer.end}"
        lo, hi = param("ttm_span_days")
        if not lo <= days_between(window[-1].start, window[0].end) <= hi:
            return f"{concept}: four quarters do not span a year"
        return ""

    def _ttm_without_current_quarter(self, concept: str, years_back: int, average: bool) -> Optional[Value]:
        """Twelve months when the latest quarters cannot be isolated (a report missing from companyfacts,
        so its quarter cannot be subtracted): from the latest current year-to-date period of the concept,
        or the one about `years_back` years before it, with _ttm_from_year_to_date."""
        ends = sorted({p.end for p in self.facts.periods.get(concept) or [] if self.facts.is_current(p.end)}, reverse=True)
        if not ends:
            return None
        target = ends[0]
        if years_back:
            near = [p.end for p in self.facts.periods.get(concept) or []
                    if abs(days_between(p.end, target) - 365 * years_back) <= 20]
            if not near:
                return None
            target = max(near)
        return self._ttm_from_year_to_date(concept, target, average)

    def _ttm_from_year_to_date(self, concept: str, end: str, average: bool = False) -> Optional[Value]:
        """Twelve months ending at `end` when a quarter is missing: the fiscal year ending at `end`, or
        the last fiscal year + year-to-date now - the same year-to-date a year before (the first quarter of a
        fiscal year counts as its year to date)."""
        periods = (self.facts.periods.get(concept) or []) + (self.facts.quarters.get(concept) or [])
        a_lo, a_hi = param("annual_period_days")
        tol = param("ttm_max_gap_days")
        for p in (x for x in periods if x.end == end):
            if a_lo <= p.days <= a_hi:
                return Value(p.val, OK, end, _note([p]) + " (fiscal year)")
            eq = self.facts.equivalent_tags.get(concept, set())
            same = lambda x, y: x.tag == y.tag or (x.tag, y.tag) in eq
            fy = next((x for x in periods if a_lo <= x.days <= a_hi and abs(days_between(x.end, p.start)) <= tol
                       and same(x, p)), None)
            prior = next((x for x in periods if abs(x.days - p.days) <= tol and abs(days_between(x.end, end) - 365) <= 20
                          and fy is not None and abs(days_between(fy.start, x.start)) <= tol and same(x, p)), None)
            if fy is not None and prior is not None:
                if average:  # day-weighted: shares × days add up like flows
                    days = fy.days + p.days - prior.days
                    val = (fy.val * fy.days + p.val * p.days - prior.val * prior.days) / days if days > 0 else None
                else:
                    val = fy.val + p.val - prior.val
                if val is not None:
                    return Value(val, OK, end, _note([fy, p, prior]) + " (fiscal year + year to date)")
        return None

    def quarters(self, concept: str) -> List[Fact]:
        return self.facts.quarters.get(concept) or []

    # -- balance sheet ----------------------------------------------------

    def balance_date(self, years_back: int = 0) -> Optional[str]:
        """Latest balance sheet date (of total assets), or the one about `years_back` years before it."""
        dates = sorted(self.facts.instants.get("total_assets", {}), reverse=True)
        if not dates:
            return None
        if not years_back:
            return dates[0]
        near = [d for d in dates if abs(days_between(d, dates[0]) - 365 * years_back) <= 20]
        return near[0] if near else None

    def instant(self, concept: str, date: Optional[str]) -> Optional[Fact]:
        if not date:
            return None
        return self.facts.instants.get(concept, {}).get(date)

    def balance(self, concept: str, years_back: int = 0) -> Value:
        """Value at the latest balance sheet date (must be current), or `years_back` years before."""
        series = self.facts.instants.get(concept)
        rej = self.rejected(concept, self.facts.latest_period_end, param("staleness_tolerance_days"))
        if rej and not years_back and (not series or not self.facts.is_current(max(series))):
            return missing(IMPLAUSIBLE, f"{concept}: {rej}")
        if not series:
            return missing(NOT_REPORTED, concept)
        latest = max(series)
        if not self.facts.is_current(latest):
            return missing(STALE, f"{concept}: last value {latest}", latest)
        date = self.balance_date(years_back)
        if years_back and date is None:
            return missing(NOT_COMPUTABLE, f"{concept}: no balance sheet {years_back} years back")
        f = series.get(date) if date else None
        if f is None:
            # reported at the latest date of the concept, not at the company's balance sheet date
            if not years_back:
                f = series[latest]
            else:
                return missing(NOT_REPORTED, f"{concept} at {date}", date)
        return Value(f.val, OK, f.end, _note([f]))

    def debt(self, date: Optional[str]) -> Optional[Debt]:
        if not date:
            return None
        if date not in self._debt:
            self._debt[date] = resolve_debt(lambda c: self.instant(c, date))
        return self._debt[date]

    # -- annual -----------------------------------------------------------

    def fiscal_years(self, n: Optional[int] = None) -> List[Tuple[int, str, str]]:
        fys = self.facts.fiscal_years
        return fys[:n] if n else fys

    def annual(self, concept: str, end: str) -> Optional[Fact]:
        return self.facts.annual.get(concept, {}).get(end)

    def annual_latest(self, concept: str) -> Value:
        """Value of the latest fiscal year; STALE if the concept was last reported in an older year."""
        fys = self.facts.fiscal_years
        series = self.facts.annual.get(concept)
        if not series or not fys:
            return missing(NOT_REPORTED, concept)
        f = series.get(fys[0][2])
        if f is None:
            rej = self.rejected(concept, fys[0][2], 7)
            if rej:
                return missing(IMPLAUSIBLE, f"{concept}: {rej}")
            last = max(series)
            return missing(STALE, f"{concept}: last fiscal year {last}", last)
        return Value(f.val, OK, f.end, _note([f]))

    def annual_debt(self, end: str) -> Debt:
        key = f"FY{end}"
        if key not in self._debt:
            self._debt[key] = resolve_debt(lambda c: self.annual(c, end))
        return self._debt[key]
