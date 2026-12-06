import pytest

from src.deep.config import load, strategy_profile
from src.deep.signals import Signal
from src.screening.filter import apply_entry_veto


@pytest.mark.parametrize(("key", "measured"), [
    ("gross_margin_falling", {"gross_margin_vs_3y": -0.05}),
    ("bought_growth", {"acquisitions_to_revenue_3y": 0.5}),
    ("structural_slowdown", {"revenue_yoy_acceleration": -0.25, "revenue_ttm_yoy": 0.03,
                             "revenue_cagr_3y": 0.20, "forward_book_vs_revenue": -0.08}),
    (None, {}),
])
def test_veto_excludes_only_demonstrated_critical_signals(key, measured):
    profile = strategy_profile("SMALL_CAP_ASYMMETRY")
    peers_count = load()["signals"]["industry_min_companies"]
    comparable = {"sic4": "3140", "ff48": "Shoes", "ff12": "NoDur", "revenue_ttm_yoy": 0.18,
                  "book": None, "inventory": None}
    rows = [{"cik": str(i), "passed": False, "veto_industry": comparable} for i in range(peers_count)]
    candidate = {
        "cik": "candidate", "passed": True, "universe": True,
        "veto_industry": {**comparable, "revenue_ttm_yoy": measured.get("revenue_ttm_yoy")},
        "veto_signals": [Signal(name, value, None, "synthetic input") for name, value in measured.items()],
    }

    apply_entry_veto(rows + [candidate], profile)

    assert candidate["universe"]
    assert candidate["passed"] is (key is None)
    if key:
        assert candidate["failure_type"] == "ENTRY_VETO"
        assert candidate["reasons"] == [profile["checklist"]["tests"][key]["label"]]
