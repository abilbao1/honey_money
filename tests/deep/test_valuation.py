"""DCF, reverse DCF and comparison metric with hand-checked cases."""
import pytest

from src.deep import valuation as V

POL = V.Policy(discount_rate=0.09, terminal_growth=0.025, explicit_years=5, fade_years=5)


def test_zero_growth_constant_margin_is_a_perpetuity():
    p = V.Policy(0.10, 0.0, 5, 5)
    base = V.Base(revenue=1000, margin=0.1, net_debt=0, shares=10, price=10)
    # cash flow 100 forever at 10 % = 1000
    assert V.enterprise_value(base, 0.0, 0.1, p) == pytest.approx(1000, rel=1e-9)
    assert V.value_per_share(base, 0.0, 0.1, p) == pytest.approx(100, rel=1e-9)


def test_net_debt_reduces_equity():
    base = V.Base(revenue=1000, margin=0.1, net_debt=200, shares=10, price=10)
    no_debt = V.Base(revenue=1000, margin=0.1, net_debt=0, shares=10, price=10)
    assert V.value_per_share(no_debt, 0.05, 0.1, POL) - V.value_per_share(base, 0.05, 0.1, POL) == pytest.approx(20)


def test_projection_moves_margin_and_fades_growth():
    base = V.Base(revenue=100, margin=0.10, net_debt=0, shares=1, price=1)
    rows = V.project(base, 0.10, 0.20, POL)
    assert rows[4]["margin"] == pytest.approx(0.20)
    assert rows[0]["margin"] == pytest.approx(0.12)
    assert rows[9]["growth"] == pytest.approx(0.025)
    assert rows[0]["revenue"] == pytest.approx(110)


def test_reverse_dcf_recovers_the_growth_used_to_price():
    base = V.Base(revenue=1000, margin=0.2, net_debt=50, shares=10, price=1)
    for g in (-0.05, 0.0, 0.08, 0.2):
        ev = V.enterprise_value(base, g, base.margin, POL)
        priced = V.Base(revenue=1000, margin=0.2, net_debt=50, shares=10, price=(ev - 50) / 10)
        assert V.reverse_dcf(priced, POL) == pytest.approx(g, abs=1e-6)


def test_reverse_dcf_undefined_with_negative_margin():
    assert V.reverse_dcf(V.Base(1000, -0.1, 0, 10, 50), POL) is None


def test_range_is_ordered():
    base = V.Base(revenue=1000, margin=0.2, net_debt=0, shares=10, price=100)
    r = V.scenario_range(base, 0.05, 0.2, POL, 0.01)
    assert r["low"] < r["mid"] < r["high"]


def test_comparison_metric():
    c = V.comparison({"bear": 80, "base": 120, "bull": 160}, 100, {"bear": 0.25, "base": 0.5, "bull": 0.25})
    assert c["bear_change"] == pytest.approx(-0.2)
    assert c["base_bull_mean_change"] == pytest.approx(0.4)
    assert c["asymmetry"] == pytest.approx(0.2)
    assert c["weighted_value"] == pytest.approx(120)


def test_discount_rate_must_exceed_terminal():
    with pytest.raises(ValueError):
        V.enterprise_value(V.Base(1, 1, 0, 1, 1), 0, 1, V.Policy(0.02, 0.03))
