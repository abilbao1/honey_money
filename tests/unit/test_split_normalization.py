"""
Test Suite: Split Normalization

Covers all 7 mandatory verification scenarios from Director's specification:
1. test_case_1_unsplit_company_control
2. test_case_2_single_2_to_1_split
3. test_case_3_multiple_splits_cumulative
4. test_case_4_fact_already_restated_in_subsequent_10k_no_double_adjustment
5. test_case_5_amended_filing_10ka_precedence
6. test_case_6_near_2x_change_without_split_event_not_adjusted
7. test_case_7_real_sec_validation_aph_mnst_alsn_and_zero_company_specific_rules
"""

from tests.conftest import METRIC_GATES
import ast
import os
from pathlib import Path
import pytest

from src.screening.split_normalizer import (
    discover_split_events,
    normalize_share_facts,
    get_split_audit_metadata,
)
from src.screening.fast_metrics import calculate_fast_metrics


def test_case_1_unsplit_company_control():
    """
    Case 1: Company with 0 stock splits.
    All facts have split_adjustment_factor == 1.0, shares_raw == shares_adjusted,
    and adjustment_status == 'UNADJUSTED_NO_SPLIT'.
    """
    raw_facts = [
        {"end": "2021-12-31", "val": 50_000_000.0, "filed": "2022-02-15", "form": "10-K", "source_tag": "WeightedAverageNumberOfDilutedSharesOutstanding"},
        {"end": "2022-12-31", "val": 51_000_000.0, "filed": "2023-02-15", "form": "10-K", "source_tag": "WeightedAverageNumberOfDilutedSharesOutstanding"},
        {"end": "2023-12-31", "val": 52_000_000.0, "filed": "2024-02-15", "form": "10-K", "source_tag": "WeightedAverageNumberOfDilutedSharesOutstanding"},
        {"end": "2024-12-31", "val": 53_000_000.0, "filed": "2025-02-15", "form": "10-K", "source_tag": "WeightedAverageNumberOfDilutedSharesOutstanding"},
        {"end": "2025-12-31", "val": 54_000_000.0, "filed": "2026-02-15", "form": "10-K", "source_tag": "WeightedAverageNumberOfDilutedSharesOutstanding"},
    ]

    split_events = discover_split_events([], share_facts=raw_facts, data_cutoff="2026-09-26")
    assert len(split_events) == 0

    normalized = normalize_share_facts(raw_facts, split_events, share_basis="DILUTED_WEIGHTED_AVG", data_cutoff="2026-09-26")
    assert len(normalized) == 5

    for f in normalized:
        assert f["split_adjustment_factor"] == 1.0
        assert f["shares_raw"] == f["shares_adjusted"]
        assert f["adjustment_status"] == "UNADJUSTED_NO_SPLIT"
        assert f["split_events_applied"] == []
        assert f["share_basis"] == "DILUTED_WEIGHTED_AVG"
        assert isinstance(f["source_facts"], list)
        assert len(f["source_facts"]) >= 1


def test_case_2_single_2_to_1_split():
    """
    Case 2: Company with a single 2-for-1 split.
    Pre-split facts not re-reported after the split are multiplied by 2.0 (ADJUSTED_BY_SPLIT_FACTOR).
    Post-split facts have factor 1.0. The resulting series is smooth and continuous.
    """
    raw_split_facts = [
        {
            "source_tag": "StockholdersEquityNoteStockSplitConversionRatio1",
            "end": "2023-06-01",
            "val": 2.0,
            "filed": "2023-08-01",
            "form": "10-Q",
            "accn": "0001-23-0001",
        }
    ]
    raw_share_facts = [
        {"end": "2021-12-31", "val": 500.0, "filed": "2022-02-15", "form": "10-K"},
        {"end": "2022-12-31", "val": 505.0, "filed": "2023-02-15", "form": "10-K"},
        {"end": "2023-12-31", "val": 1020.0, "filed": "2024-02-15", "form": "10-K"},
        {"end": "2024-12-31", "val": 1030.0, "filed": "2025-02-15", "form": "10-K"},
    ]

    split_events = discover_split_events(raw_split_facts, share_facts=raw_share_facts, data_cutoff="2026-09-26")
    assert len(split_events) == 1
    assert split_events[0]["split_ratio"] == 2.0
    assert split_events[0]["effective_date"] == "2023-06-01"

    normalized = normalize_share_facts(raw_share_facts, split_events, share_basis="DILUTED_WEIGHTED_AVG", data_cutoff="2026-09-26")

    by_end = {f["end"]: f for f in normalized}
    assert by_end["2021-12-31"]["shares_adjusted"] == 1000.0
    assert by_end["2021-12-31"]["split_adjustment_factor"] == 2.0
    assert by_end["2021-12-31"]["adjustment_status"] == "ADJUSTED_BY_SPLIT_FACTOR"
    assert len(by_end["2021-12-31"]["split_events_applied"]) == 1

    assert by_end["2022-12-31"]["shares_adjusted"] == 1010.0
    assert by_end["2022-12-31"]["split_adjustment_factor"] == 2.0
    assert by_end["2022-12-31"]["adjustment_status"] == "ADJUSTED_BY_SPLIT_FACTOR"

    assert by_end["2023-12-31"]["shares_adjusted"] == 1020.0
    assert by_end["2023-12-31"]["split_adjustment_factor"] == 1.0
    assert by_end["2023-12-31"]["adjustment_status"] == "UNADJUSTED_NO_SPLIT"

    assert by_end["2024-12-31"]["shares_adjusted"] == 1030.0
    assert by_end["2024-12-31"]["split_adjustment_factor"] == 1.0

    # Verify smooth growth with zero artificial split discontinuity
    growth_22_23 = (by_end["2023-12-31"]["shares_adjusted"] / by_end["2022-12-31"]["shares_adjusted"]) - 1.0
    assert 0.0 < growth_22_23 < 0.02  # ~+0.99%, NOT +102%


def test_case_3_multiple_splits_cumulative():
    """
    Case 3: Company with multiple splits (2:1 in 2021, 3:1 in 2024 -> cumulative 6:1).
    Facts filed before both splits get split_adjustment_factor == 6.0.
    Facts filed between split 1 and split 2 get split_adjustment_factor == 3.0.
    Facts filed after split 2 get split_adjustment_factor == 1.0.
    """
    raw_split_facts = [
        {"source_tag": "StockholdersEquityNoteStockSplitConversionRatio1", "end": "2021-03-01", "val": 2.0, "filed": "2021-04-30", "form": "10-Q"},
        {"source_tag": "StockholdersEquityNoteStockSplitConversionRatio1", "end": "2024-06-01", "val": 3.0, "filed": "2024-07-26", "form": "10-Q"},
    ]
    raw_share_facts = [
        {"end": "2019-12-31", "val": 100.0, "filed": "2020-02-15", "form": "10-K"},
        {"end": "2022-12-31", "val": 205.0, "filed": "2023-02-15", "form": "10-K"},
        {"end": "2025-12-31", "val": 620.0, "filed": "2026-02-15", "form": "10-K"},
    ]

    split_events = discover_split_events(raw_split_facts, share_facts=raw_share_facts, data_cutoff="2026-09-26")
    assert len(split_events) == 2
    assert split_events[0]["split_ratio"] == 2.0
    assert split_events[1]["split_ratio"] == 3.0

    normalized = normalize_share_facts(raw_share_facts, split_events, share_basis="DILUTED_WEIGHTED_AVG", data_cutoff="2026-09-26")
    by_end = {f["end"]: f for f in normalized}

    # FY2019 predates both splits: factor = 2.0 * 3.0 = 6.0
    assert by_end["2019-12-31"]["shares_adjusted"] == 600.0
    assert by_end["2019-12-31"]["split_adjustment_factor"] == 6.0
    assert len(by_end["2019-12-31"]["split_events_applied"]) == 2
    assert by_end["2019-12-31"]["adjustment_status"] == "ADJUSTED_BY_SPLIT_FACTOR"

    # FY2022 is post-split 1 but pre-split 2: factor = 3.0
    assert by_end["2022-12-31"]["shares_adjusted"] == 615.0
    assert by_end["2022-12-31"]["split_adjustment_factor"] == 3.0
    assert len(by_end["2022-12-31"]["split_events_applied"]) == 1
    assert by_end["2022-12-31"]["adjustment_status"] == "ADJUSTED_BY_SPLIT_FACTOR"

    # FY2025 is post-split 2: factor = 1.0
    assert by_end["2025-12-31"]["shares_adjusted"] == 620.0
    assert by_end["2025-12-31"]["split_adjustment_factor"] == 1.0
    assert len(by_end["2025-12-31"]["split_events_applied"]) == 0
    assert by_end["2025-12-31"]["adjustment_status"] == "UNADJUSTED_NO_SPLIT"


def test_case_4_fact_already_restated_in_subsequent_10k_no_double_adjustment():
    """
    Case 4: Comparative prior-year share count reported in a post-split 10-K.
    It is detected as ALREADY_RESTATED_IN_FILING with split_adjustment_factor == 1.0.
    double_split_adjustment_count == 0.
    """
    raw_split_facts = [
        {"source_tag": "StockholdersEquityNoteStockSplitConversionRatio1", "end": "2023-06-01", "val": 2.0, "filed": "2023-08-01", "form": "10-Q"}
    ]
    # Two filings for FY2022: original 10-K filed in 2023 (500.0) and comparative in 2024 10-K (1000.0)
    raw_share_facts = [
        {"start": "2022-01-01", "end": "2022-12-31", "val": 500.0, "filed": "2023-02-15", "form": "10-K", "accn": "0001-23-0001"},
        {"start": "2022-01-01", "end": "2022-12-31", "val": 1000.0, "filed": "2024-02-15", "form": "10-K", "accn": "0001-24-0001"},
    ]

    split_events = discover_split_events(raw_split_facts, share_facts=raw_share_facts, data_cutoff="2026-09-26")
    normalized = normalize_share_facts(raw_share_facts, split_events, share_basis="DILUTED_WEIGHTED_AVG", data_cutoff="2026-09-26")

    # The later filing (filed 2024-02-15) must be ALREADY_RESTATED_IN_FILING with factor 1.0
    f_post = [f for f in normalized if f["filed"] == "2024-02-15"][0]
    assert f_post["shares_raw"] == 1000.0
    assert f_post["shares_adjusted"] == 1000.0  # NOT 2000.0!
    assert f_post["split_adjustment_factor"] == 1.0
    assert f_post["adjustment_status"] == "ALREADY_RESTATED_IN_FILING"
    assert len(f_post["split_events_applied"]) == 0

    # The earlier filing (filed 2023-02-15) is adjusted by 2.0 to 1000.0
    f_pre = [f for f in normalized if f["filed"] == "2023-02-15"][0]
    assert f_pre["shares_raw"] == 500.0
    assert f_pre["shares_adjusted"] == 1000.0
    assert f_pre["split_adjustment_factor"] == 2.0
    assert f_pre["adjustment_status"] == "ADJUSTED_BY_SPLIT_FACTOR"


def test_case_5_amended_filing_10ka_precedence():
    """Case 5: an amended filing (10-K/A) of the same period wins over the original 10-K."""
    from src.financials.facts import extract
    data = {"facts": {"us-gaap": {"WeightedAverageNumberOfDilutedSharesOutstanding": {"units": {"shares": [
        {"start": "2022-01-01", "end": "2022-12-31", "val": 500.0, "filed": "2023-02-15", "form": "10-K", "accn": "0001-23-0001"},
        {"start": "2022-01-01", "end": "2022-12-31", "val": 520.0, "filed": "2023-05-15", "form": "10-K/A", "accn": "0001-23-0002"},
    ]}}, "NetIncomeLoss": {"units": {"USD": [
        {"start": "2022-01-01", "end": "2022-12-31", "val": 10.0, "filed": "2023-02-15", "form": "10-K", "accn": "0001-23-0001"},
    ]}}}}}
    facts = extract(data, "2026-09-26")
    winner = facts.annual["shares_diluted_weighted_avg"]["2022-12-31"]
    assert winner.val == 520.0 and winner.form == "10-K/A"


def test_case_6_near_2x_change_without_split_event_not_adjusted():
    """
    Case 6: Company issues shares (+98% change via equity offering or M&A)
    WITHOUT any XBRL split event or comparative restatement.
    split_adjustment_factor MUST remain 1.0, and adjustment_status == 'UNADJUSTED_NO_SPLIT'.
    """
    raw_share_facts = [
        {"end": "2021-12-31", "val": 100.0, "filed": "2022-02-15", "form": "10-K"},
        {"end": "2022-12-31", "val": 198.0, "filed": "2023-02-15", "form": "10-K"},
    ]

    split_events = discover_split_events([], share_facts=raw_share_facts, data_cutoff="2026-09-26")
    assert len(split_events) == 0

    normalized = normalize_share_facts(raw_share_facts, split_events, share_basis="DILUTED_WEIGHTED_AVG", data_cutoff="2026-09-26")
    by_end = {f["end"]: f for f in normalized}

    assert by_end["2021-12-31"]["shares_adjusted"] == 100.0
    assert by_end["2021-12-31"]["split_adjustment_factor"] == 1.0
    assert by_end["2021-12-31"]["adjustment_status"] == "UNADJUSTED_NO_SPLIT"

    assert by_end["2022-12-31"]["shares_adjusted"] == 198.0
    assert by_end["2022-12-31"]["split_adjustment_factor"] == 1.0
    assert by_end["2022-12-31"]["adjustment_status"] == "UNADJUSTED_NO_SPLIT"


@pytest.mark.local_data
def test_case_7_real_sec_validation_aph_mnst_alsn_and_zero_company_specific_rules():
    """
    Case 7: End-to-end real SEC validation on APH, MNST, ALSN:
    - Verifies APH FY2020 & FY2021 are normalized by 2.0x, FY2022 & FY2023 already restated.
    - Verifies APH diluted_share_cagr is ~+0.76% and revenue_per_diluted_share_cagr is ~+20.9%.
    - Verifies APH quarterly discrete shares have zero 3,077M YTD subtraction spike.
    - Verifies MNST FY2020 is normalized by 2.0x, diluted_share_cagr is ~-1.65%.
    - Verifies ALSN point-in-time shares resolves to fresh 2026 EntityCommonStockSharesOutstanding (82.58M).
    - Verifies AST source scan of all src files asserting company_specific_rules == 0.
    """
    from src.financials import store
    from src.financials.annual_series import build_series
    from src.financials.catalog import Company
    from src.screening.metrics import screening_metrics

    def company(cik, ticker):
        return Company(store.load(cik, "2026-09-26"), {"price": 100.0, "price_effective_at": "2026-09-26"}, ticker, "2026-09-26")

    # --- 1. APH: FY2020 and FY2021 adjusted 2:1, FY2022 onwards already restated in the filings ---
    aph = company("0000820313", "APH")
    aph_series = build_series(aph, 8, "2026-09-26T00:00:00Z", 0.02)
    aph_by_fy = {p.fiscal_year: p for p in aph_series.annual_periods}
    for fy, value, raw, factor in ((2020, 1_230_000_000.0, 615_000_000.0, 2.0), (2021, 1_251_000_000.0, 625_500_000.0, 2.0),
                                   (2022, 1_242_000_000.0, 1_242_000_000.0, 1.0), (2023, 1_241_200_000.0, 1_241_200_000.0, 1.0)):
        dil = aph_by_fy[fy].metrics["diluted_shares"]
        assert dil.value == value, fy
        assert dil.split_normalization["shares_raw"] == raw, fy
        assert dil.split_normalization["split_adjustment_factor"] == factor, fy
    six = build_series(aph, 6, "2026-09-26T00:00:00Z", 0.02)
    aph_fm = calculate_fast_metrics("APH", "0000820313", "Amphenol Corp", six.model_dump(), data_cutoff="2026-09-26", strategy="MID_LARGE_CAP_V1")
    assert 0.005 <= aph_fm.metrics["diluted_share_cagr"].value <= 0.010
    assert 0.20 <= aph_fm.metrics["revenue_per_diluted_share_cagr"].value <= 0.22
    aph_em = screening_metrics("APH", aph, METRIC_GATES)
    assert 1_200_000_000.0 <= aph_em.diluted_shares_ttm <= 1_350_000_000.0
    assert 1_200_000_000.0 <= aph_em.diluted_shares_ttm_prior <= 1_350_000_000.0
    for q in aph.facts.quarters["shares_diluted_weighted_avg"]:
        assert q.val < 2_000_000_000.0, f"spike in a discrete quarter: {q}"

    # --- 2. MNST: FY2020 adjusted 2:1, FY2021 already restated ---
    mnst = company("0000865752", "MNST")
    mnst_by_fy = {p.fiscal_year: p for p in build_series(mnst, 8, "2026-09-26T00:00:00Z", 0.02).annual_periods}
    assert mnst_by_fy[2020].metrics["diluted_shares"].value == 1_069_614_000.0
    assert mnst_by_fy[2020].metrics["diluted_shares"].split_normalization["split_adjustment_factor"] == 2.0
    assert mnst_by_fy[2021].metrics["diluted_shares"].value == 1_071_278_000.0
    mnst_fm = calculate_fast_metrics("MNST", "0000865752", "Monster Beverage Corp",
                                     build_series(mnst, 6, "2026-09-26T00:00:00Z", 0.02).model_dump(),
                                     data_cutoff="2026-09-26", strategy="MID_LARGE_CAP_V1")
    assert -0.035 <= mnst_fm.metrics["diluted_share_cagr"].value <= -0.015
    assert 0.13 <= mnst_fm.metrics["revenue_per_diluted_share_cagr"].value <= 0.16

    # --- 3. ALSN: the fresh 2026 cover shares, not the stale 2012 balance sheet shares ---
    alsn_em = screening_metrics("ALSN", company("0001411207", "ALSN"), METRIC_GATES)
    assert alsn_em.shares_outstanding_point_in_time == 82_578_038.0
    assert alsn_em.shares_outstanding_source_tag == "EntityCommonStockSharesOutstanding"
    assert alsn_em.shares_outstanding_date == "2026-07-22"

    # --- 4. Verify ZERO company-specific rules in source code ---
    src_files = [
        Path("src/screening/split_normalizer.py"),
        Path("src/financials/facts.py"),
        Path("src/financials/metrics.py"),
        Path("src/screening/metrics.py"),
    ]
    prohibited_tokens = ["APH", "MNST", "ALSN", "0000820313", "0000865752", "0001411207"]

    for src_path in src_files:
        assert src_path.exists(), f"Source file {src_path} does not exist"
        source_code = src_path.read_text(encoding="utf-8")
        for token in prohibited_tokens:
            assert token not in source_code, f"PROHIBITED company-specific token '{token}' found in {src_path}!"
