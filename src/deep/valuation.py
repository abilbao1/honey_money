"""Projections, DCF per scenario, reverse DCF and the comparison metric (Python only).

Cash flow = (free cash flow − stock-based compensation), the same yield FAST uses. A scenario gives
the revenue growth of years 1-5 and the (FCF − SBC) margin reached in year 5; the margin moves
linearly from today's to it, growth fades linearly to the terminal rate over the fade years, and
the terminal value is a growing perpetuity. Equity = enterprise value − net debt.
"""
from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class Base:
    revenue: float          # revenue of the last 12 months
    margin: float           # (FCF − SBC) / revenue of the last 12 months
    net_debt: float
    shares: float           # diluted shares
    price: float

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


def project(base: Base, growth: float, margin_end: float, p: Policy) -> List[Dict[str, float]]:
    """Year by year: revenue, margin and cash flow."""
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
        rows.append({"year": t, "growth": g, "revenue": rev, "margin": m, "cash_flow": rev * m})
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
