"""Projections, DCF per scenario, reverse DCF and the comparison metric (Python only).

Cash flow = (free cash flow − stock-based compensation), the same yield FAST uses. A scenario gives
the revenue growth of years 1-5 and the (FCF − SBC) margin reached in year 5; the margin moves
linearly from today's to it, growth fades linearly to the terminal rate over the fade years, and
the terminal value is a growing perpetuity. Equity = enterprise value − net debt.

Also here, all from the same projection:
- earnings per share: net margin = cash margin + the company's mean gap of 3 years between the two;
  shares change each year at their historical pace (capped in config/deep.json);
- implied annual return: the discount rate at which a scenario is worth today's price;
- sensitivity: how much the value moves when one assumption moves a fixed step;
- coherence: revenue gained per dollar reinvested that a scenario implies, against the company's history.
"""
from dataclasses import dataclass, replace
from datetime import date
from typing import Callable, Dict, List, Optional


@dataclass(frozen=True)
class Base:
    revenue: float          # revenue of the last 12 months
    margin: float           # (FCF − SBC) / revenue of the last 12 months
    net_debt: float
    shares: float           # diluted shares
    price: float
    as_of: Optional[str] = None               # end of the last 12 months (dates of the projection years)
    net_margin_gap: Optional[float] = None    # mean of 3 years of (net income − cash flow) / revenue
    share_change: float = 0.0                 # yearly change of the shares, historical and capped
    reinvestment_rate: Optional[float] = None  # mean of 3 years of (NOPAT − cash flow) / revenue
    sales_to_capital: Optional[float] = None   # revenue gained in 3 years / what was reinvested in them

    @property
    def market_cap(self) -> float:
        return self.price * self.shares

    @property
    def enterprise_value(self) -> float:
        return self.market_cap + self.net_debt


@dataclass(frozen=True)
class Policy:
    discount_rate: float
    terminal_growth: float
    explicit_years: int = 5
    fade_years: int = 5


def year_end(as_of: Optional[str], t: int) -> Optional[str]:
    if not as_of:
        return None
    d = date.fromisoformat(as_of[:10])
    try:
        return d.replace(year=d.year + t).isoformat()
    except ValueError:                                   # 29 February
        return d.replace(year=d.year + t, day=28).isoformat()


def project(base: Base, growth: float, margin_end: float, p: Policy) -> List[Dict[str, float]]:
    """Year by year: date, revenue, margin, cash flow and, when the base has the gap, earnings per share."""
    rows, rev = [], base.revenue
    n = p.explicit_years + p.fade_years
    for t in range(1, n + 1):
        if t <= p.explicit_years:
            g = growth
            m = base.margin + (margin_end - base.margin) * t / p.explicit_years
        else:
            k = t - p.explicit_years
            g = growth + (p.terminal_growth - growth) * k / p.fade_years
            m = margin_end
        rev *= 1 + g
        row = {"year": t, "period_end": year_end(base.as_of, t), "growth": g, "revenue": rev, "margin": m, "cash_flow": rev * m}
        if base.net_margin_gap is not None:
            shares = base.shares * (1 + base.share_change) ** t
            nm = m + base.net_margin_gap
            row.update(net_margin=nm, net_income=rev * nm, shares=shares, eps=rev * nm / shares)
        rows.append(row)
    return rows


def enterprise_value(base: Base, growth: float, margin_end: float, p: Policy) -> float:
    if p.discount_rate <= p.terminal_growth:
        raise ValueError("the discount rate must exceed the terminal growth")
    rows = project(base, growth, margin_end, p)
    pv = sum(r["cash_flow"] / (1 + p.discount_rate) ** r["year"] for r in rows)
    last = rows[-1]
    terminal = last["cash_flow"] * (1 + p.terminal_growth) / (p.discount_rate - p.terminal_growth)
    return pv + terminal / (1 + p.discount_rate) ** last["year"]


def value_per_share(base: Base, growth: float, margin_end: float, p: Policy) -> float:
    return (enterprise_value(base, growth, margin_end, p) - base.net_debt) / base.shares


def reverse_dcf(base: Base, p: Policy, lo: float = -0.5, hi: float = 0.8) -> Optional[float]:
    """Constant revenue growth of years 1-5 (today's margin kept) that the current price discounts.
    None if the price is outside what any growth in [lo, hi] can explain."""
    target = base.enterprise_value

    def f(g: float) -> float:
        return enterprise_value(base, g, base.margin, p) - target

    if base.margin <= 0 or f(lo) > 0 or f(hi) < 0:
        return None
    for _ in range(100):
        mid = (lo + hi) / 2
        if f(mid) > 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def scenario_range(base: Base, growth: float, margin_end: float, p: Policy, step: float) -> Dict[str, float]:
    """Value per share at the policy discount rate and at ± step (high rate = low value)."""
    def at(r: float) -> float:
        return value_per_share(base, growth, margin_end, Policy(r, p.terminal_growth, p.explicit_years, p.fade_years))
    return {"low": at(p.discount_rate + step), "mid": at(p.discount_rate), "high": at(p.discount_rate - step)}


def comparison(values: Dict[str, float], price: float, probabilities: Dict[str, float]) -> Dict[str, float]:
    """Asymmetry (project memory): the mean upside of the base and bull scenarios minus the fall of
    the bear one; and the probability-weighted value."""
    bear = values["bear"] / price - 1
    up = (values["base"] + values["bull"]) / 2 / price - 1
    weighted = sum(values[k] * probabilities[k] for k in probabilities)
    return {"bear_change": bear, "base_bull_mean_change": up, "asymmetry": up - max(0.0, -bear),
            "weighted_value": weighted, "weighted_change": weighted / price - 1}


def _solve(f: Callable[[float], float], lo: float, hi: float) -> Optional[float]:
    """Root of a decreasing function in [lo, hi] by bisection; None if there is none."""
    if f(lo) < 0 or f(hi) > 0:
        return None
    for _ in range(100):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) > 0 else (lo, mid)
    return (lo + hi) / 2


def implied_return(base: Base, scenarios: Dict[str, tuple], p: Policy, weights: Optional[Dict[str, float]] = None) -> Optional[float]:
    """Annual return implied by today's price: the discount rate at which the scenario (or the
    probability-weighted cash flows of several scenarios) is worth the price. scenarios: {name: (growth, margin)}."""
    weights = weights or {k: 1.0 for k in scenarios}

    def value(r: float) -> float:
        q = replace(p, discount_rate=r)
        return sum(w * value_per_share(base, *scenarios[k], q) for k, w in weights.items()) - base.price

    return _solve(value, p.terminal_growth + 0.001, 1.0)


def reverse_dcf_by_rate(base: Base, p: Policy, step: float, lo: float = -0.5, hi: float = 0.8) -> Dict[float, Optional[float]]:
    """Growth that the price discounts at the policy rate and at ± step."""
    return {r: reverse_dcf(base, replace(p, discount_rate=r), lo, hi)
            for r in (round(p.discount_rate - step, 6), p.discount_rate, round(p.discount_rate + step, 6))}


def sensitivity(base: Base, growth: float, margin_end: float, p: Policy, steps: Dict[str, float]) -> List[Dict[str, float]]:
    """Value per share when each assumption moves ± its step, the others fixed; largest effect first.
    steps: {revenue_growth, fcf_margin, discount_rate, terminal_growth}."""
    mid = value_per_share(base, growth, margin_end, p)
    moves = {
        "revenue_growth": lambda d: value_per_share(base, growth + d, margin_end, p),
        "fcf_margin": lambda d: value_per_share(base, growth, margin_end + d, p),
        "discount_rate": lambda d: value_per_share(base, growth, margin_end, replace(p, discount_rate=p.discount_rate + d)),
        "terminal_growth": lambda d: value_per_share(base, growth, margin_end, replace(p, terminal_growth=p.terminal_growth + d)),
    }
    out = []
    for name, step in steps.items():
        down, up = moves[name](-step), moves[name](step)
        out.append({"variable": name, "step": step, "down": down, "up": up, "mid": mid,
                    "effect": max(abs(down - mid), abs(up - mid)) / abs(mid) if mid else None})
    return sorted(out, key=lambda x: -(x["effect"] or 0))


def implied_sales_to_capital(base: Base, growth: float, margin_end: float, p: Policy) -> Optional[float]:
    """Revenue gained in years 1-5 per dollar reinvested, if the company keeps reinvesting the same share
    of its revenue as in the last 3 years (NOPAT − cash flow). None if it does not reinvest (that share ≤ 0)."""
    if base.reinvestment_rate is None or base.reinvestment_rate <= 0:
        return None
    rows = project(base, growth, margin_end, p)[: p.explicit_years]
    reinvested = sum(r["revenue"] for r in rows) * base.reinvestment_rate
    return (rows[-1]["revenue"] - base.revenue) / reinvested
