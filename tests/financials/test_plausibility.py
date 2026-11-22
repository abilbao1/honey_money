"""Plausibility controls of the extraction: scale errors, spikes and impossible signs are left out with a
reason (status IMPLAUSIBLE); share counts in thousands are corrected when net income / EPS proves it."""
from src.financials.catalog import IMPLAUSIBLE
from tests.financials.test_extraction_and_catalog import Facts

REV = "RevenueFromContractWithCustomerExcludingAssessedTax"


def test_scale_conflict_between_two_tags_of_one_report_keeps_the_consistent_one():
    # Tigo Energy, 10-K 2025: Revenues 103.5 M$ and the contract-revenue tag 103,536 M$ (x1000) in the same report
    f = Facts().quarters("Revenues", [24.0e6, 25.4e6, 25.2e6], last_end="2026-09-30")
    f.add("Revenues", 103.536e6, "2025-12-31", "2025-01-01", form="10-K", filed="2026-03-19")
    f.add(REV, 103.536e9, "2025-12-31", "2025-01-01", form="10-K", filed="2026-03-19")
    f.add("Revenues", 73.5e6, "2025-09-30", "2025-01-01", filed="2025-11-04")
    f.add("Revenues", 54.0e6, "2024-12-31", "2024-01-01", form="10-K", filed="2025-03-19")
    c = f.company()
    assert c.facts.annual["revenue"]["2025-12-31"].val == 103.536e6
    assert any("scale error" in r["reason"] for r in c.facts.rejected["revenue"])
    assert abs(c.value("revenue_ttm") - (24.0e6 + 25.4e6 + 25.2e6 + 30.036e6)) < 1


def test_a_single_value_x1000_against_its_neighbours_is_left_out():
    f = Facts().quarters("Revenues", [100e6, 98e6, 97e6, 95e6000, 94e6, 93e6, 92e6])
    c = f.company()
    rej = c.facts.rejected["revenue"]
    assert len(rej) == 1 and rej[0]["end"] == "2025-12-31"
    v = c.get("revenue_ttm")
    assert v.status == IMPLAUSIBLE and "left out" in v.note


def test_impossible_sign_is_left_out_only_when_material():
    big = Facts().quarters("PaymentsToAcquirePropertyPlantAndEquipment", [10.0, -500.0, 10.0, 10.0])
    assert big.company().get("capex_ttm").status == IMPLAUSIBLE       # 500 is 50 % of the 1,000 of assets
    small = Facts().quarters("PaymentsToAcquirePropertyPlantAndEquipment", [10.0, -0.5, 10.0, 10.0])
    assert small.company().value("capex_ttm") == 29.5                  # 0.05 % of assets: immaterial, kept


def test_real_jumps_are_kept():
    # a launch: revenue x40 in a year, it does not revert
    f = Facts().quarters("Revenues", [400e6, 380e6, 350e6, 300e6, 10e6, 9e6, 8e6, 7e6])
    c = f.company()
    assert "revenue" not in c.facts.rejected
    assert c.value("revenue_ttm") == 1430e6


def test_shares_reported_in_thousands_are_corrected_with_the_eps():
    # Garmin reports some quarters' weighted shares in thousands: 193,042 instead of 193,042,000
    f = Facts()
    shares = [193.6e6, 193.5e6, 193.4e3, 193.3e6]
    for (start, end), s in zip(_ends(), shares):
        f.add("WeightedAverageNumberOfDilutedSharesOutstanding", s, end, start, unit="shares")
        f.add("NetIncomeLoss", 400e6, end, start)
        f.add("EarningsPerShareDiluted", 400e6 / 193.5e6, end, start, unit="USD/shares")
    c = f.company()
    assert abs(c.value("diluted_shares_ttm") - 193.45e6) < 1e5
    assert any(r.get("action") == "corrected" for r in c.facts.rejected["shares_diluted_weighted_avg"])


def _ends():
    from tests.financials.test_extraction_and_catalog import _quarter_ends
    return _quarter_ends("2026-09-30", 4)


def test_years_that_end_in_early_january_are_not_merged():
    # EXEL: the year ended 2025-01-03 is re-reported in the 10-K of 2026 with fy 2025, like the year ended 2026-01-02
    f = Facts()
    for start, end, val in (("2023-12-30", "2025-01-03", 2168.7e6), ("2025-01-04", "2026-01-02", 2320.1e6)):
        f.add("Revenues", val, end, start, form="10-K", filed="2026-02-10")
        f.root["facts"]["us-gaap"]["Revenues"]["units"]["USD"][-1]["fy"] = 2025
    c = f.company()
    assert [e for _, _, e in c.facts.fiscal_years[:2]] == ["2026-01-02", "2025-01-03"]
