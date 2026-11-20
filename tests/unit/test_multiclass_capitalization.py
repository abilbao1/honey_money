from __future__ import annotations

from tests.conftest import METRIC_GATES

import ast
import json
import os
from pathlib import Path
import pytest

from src.screening.multiclass_capitalization import (
    classify_and_resolve_issuer_securities,
    deduplicate_candidates_by_cik,
    resolve_issuer_capitalization,
)
from src.screening.models import Candidate, MetricsTTM, ScreeningResult
from src.screening.enrichment import enrich_candidate
from src.screening.validator import validate_record
from src.fetch.sec_universe import canonical_issuers as canonical_issuers_of
from src.screening.providers.edgar_provider import EdgarProvider
from src.screening.metrics import calculate_edgar_metrics


def _build_synthetic_screening_result(
    ticker: str = "TEST",
    cik: str = "0001234567",
    price: float = 100.0,
    shares_pit: float = 10_000_000.0,
    revenue_ttm: float = 500_000_000.0,
    operating_income_ttm: float = 100_000_000.0,
    fcf: float = 80_000_000.0,
    net_income: float = 70_000_000.0,
    cash: float = 20_000_000.0,
    debt: float = 10_000_000.0,
) -> ScreeningResult:
    cand = Candidate(
        ticker=ticker,
        company_name=f"{ticker} Inc.",
        cik=cik,
        sector="Technology",
        industry="Software",
        exchange="NASDAQ",
    )
    m = MetricsTTM(
        ticker=ticker,
        price=price,
        shares_outstanding_point_in_time=shares_pit,
        revenue_ttm=revenue_ttm,
        revenue_latest_annual=revenue_ttm,
        revenue_growth_ttm_yoy=0.20,
        revenue_cagr_3y=0.15,
        operating_income_ttm=operating_income_ttm,
        operating_income_latest_annual=operating_income_ttm,
        ttm_fcf=fcf,
        ttm_net_income=net_income,
        gross_profit_ttm=revenue_ttm * 0.7,
        fcf_margin=fcf / revenue_ttm,
        roic=0.25,
        cash_and_equivalents=cash,
        total_financial_debt=debt,
        ebitda_ttm=operating_income_ttm + 15_000_000.0,
    )
    return ScreeningResult(candidate=cand, metrics=m, passed_fundamental_filter=True)


def test_case_1_single_class_control():
    """
    Test Case 1: Single-class control company (MSFT / synthetic).
    - classes_included == ['MSFT']
    - market_cap_reconciliation_status == 'RECONCILED_SINGLE_CLASS'
    - issuer_market_cap == shares * price
    - is_valid_for_analysis is True
    """
    res = resolve_issuer_capitalization(
        canonical_issuer_key="0000789019",
        canonical_security_key="MSFT",
        classes_included=["MSFT"],
        primary_price=400.0,
        point_in_time_share_facts=[
            {"end": "2026-06-30", "val": 7_430_000_000.0, "filed": "2026-07-25", "source_tag": "EntityCommonStockSharesOutstanding"}
        ],
        basic_weighted_avg_share_facts=[
            {"end": "2026-06-30", "val": 7_430_000_000.0, "filed": "2026-07-25"}
        ],
        data_cutoff="2026-09-26",
    )

    assert res["is_multi_class"] is False
    assert res["classes_included"] == ["MSFT"]
    assert res["market_cap_reconciliation_status"] == "RECONCILED_SINGLE_CLASS"
    assert res["issuer_total_shares"] == 7_430_000_000.0
    assert res["issuer_market_cap"] == 7_430_000_000.0 * 400.0
    assert res["calculation_source"] == "SINGLE_CLASS_SHARES_TIMES_PRICE"

    # Integration through enrichment and validator
    sr = _build_synthetic_screening_result(
        ticker="MSFT",
        cik="0000789019",
        price=400.0,
        shares_pit=7_430_000_000.0,
    )
    sr.metrics.market_cap_reconciliation_status = res["market_cap_reconciliation_status"]
    sr.metrics.issuer_total_shares = res["issuer_total_shares"]
    sr.metrics.issuer_market_cap = res["issuer_market_cap"]
    sr.metrics.classes_included = res["classes_included"]

    yf_data = {
        "fast_info": {
            "lastPrice": 400.0,
            "marketCap": 7_430_000_000.0 * 400.0,
            "shares": 7_430_000_000.0,
        },
        "info": {"forwardPE": 30.0},
    }

    enriched = enrich_candidate(sr, sec_data={}, yf_data=yf_data)
    assert enriched.market_cap_reconciliation_status == "RECONCILED_SINGLE_CLASS"
    assert enriched.market_cap_internal == 7_430_000_000.0 * 400.0
    assert enriched.is_valid_for_analysis is True
    assert enriched.validation_error_count == 0


def test_case_2_dual_class_with_both_prices():
    """
    Test Case 2: Dual-class issuer with both prices available.
    - CLASS-A: 60M shares @ $100
    - CLASS-B: 40M shares @ $110
    - issuer_total_shares == 100M
    - issuer_market_cap == $10.4B (60M*100 + 40M*110)
    - market_cap_reconciliation_status == 'RECONCILED_MULTI_CLASS_SUM'
    - is_valid_for_analysis is True
    - Validator does NOT falsely compare single-class price ($100 * 100M = $10.0B) against $10.4B
    """
    classes_included = ["CLASS-A", "CLASS-B"]
    class_shares = {"CLASS-A": 60_000_000.0, "CLASS-B": 40_000_000.0}
    class_prices = {"CLASS-A": 100.0, "CLASS-B": 110.0}

    res = resolve_issuer_capitalization(
        canonical_issuer_key="0001112233",
        canonical_security_key="CLASS-A",
        classes_included=classes_included,
        class_shares=class_shares,
        class_prices=class_prices,
        primary_price=100.0,
        data_cutoff="2026-09-26",
    )

    assert res["is_multi_class"] is True
    assert res["issuer_total_shares"] == 100_000_000.0
    expected_mcap = (60_000_000.0 * 100.0) + (40_000_000.0 * 110.0)  # 10.4B
    assert res["issuer_market_cap"] == expected_mcap
    assert res["market_cap_reconciliation_status"] == "RECONCILED_MULTI_CLASS_SUM"
    assert res["calculation_source"] == "SUM_OF_CLASS_SHARES_TIMES_CLASS_PRICES"

    # Integration through enrichment and validator
    sr = _build_synthetic_screening_result(
        ticker="CLASS-A",
        cik="0001112233",
        price=100.0,
        shares_pit=100_000_000.0,
    )
    sr.metrics.market_cap_reconciliation_status = res["market_cap_reconciliation_status"]
    sr.metrics.issuer_total_shares = res["issuer_total_shares"]
    sr.metrics.issuer_market_cap = res["issuer_market_cap"]
    sr.metrics.classes_included = res["classes_included"]
    sr.metrics.class_shares = class_shares
    sr.metrics.class_prices = class_prices

    yf_data = {
        "classes_included": classes_included,
        "class_shares": class_shares,
        "class_prices": class_prices,
        "fast_info": {
            "lastPrice": 100.0,
            "marketCap": expected_mcap,
            "shares": 100_000_000.0,
        },
        "info": {"forwardPE": 25.0},
    }

    enriched = enrich_candidate(sr, sec_data={}, yf_data=yf_data)
    assert enriched.market_cap_reconciliation_status == "RECONCILED_MULTI_CLASS_SUM"
    assert enriched.market_cap_internal == expected_mcap
    assert enriched.is_valid_for_analysis is True

    # Confirm validator did not emit VAL_MARKET_CAP_PRICE_SHARES error
    reconcil_errors = [
        iss for iss in enriched.validation_issues
        if iss.get("rule_id") == "VAL_MARKET_CAP_PRICE_SHARES"
    ]
    assert len(reconcil_errors) == 0


def test_case_3_dual_class_with_one_price_missing():
    """
    Test Case 3: Dual-class issuer with one class price missing.
    - CLASS-A: 60M shares @ $100
    - CLASS-B: 40M shares @ None
    - Missing class price is NOT invented
    - issuer_market_cap is None
    - market_cap_reconciliation_status == 'INSUFFICIENT_MULTI_CLASS_DATA'
    - VAL_MULTICLASS_INSUFFICIENT_DATA (ERROR) emitted by validator
    - is_valid_for_analysis is False
    """
    classes_included = ["CLASS-A", "CLASS-B"]
    class_shares = {"CLASS-A": 60_000_000.0, "CLASS-B": 40_000_000.0}
    class_prices = {"CLASS-A": 100.0, "CLASS-B": None}

    res = resolve_issuer_capitalization(
        canonical_issuer_key="0001112233",
        canonical_security_key="CLASS-A",
        classes_included=classes_included,
        class_shares=class_shares,
        class_prices=class_prices,
        primary_price=100.0,
        data_cutoff="2026-09-26",
    )

    assert res["is_multi_class"] is True
    assert res["issuer_market_cap"] is None
    assert res["market_cap_reconciliation_status"] == "INSUFFICIENT_MULTI_CLASS_DATA"
    assert res["calculation_source"] == "INSUFFICIENT_MULTI_CLASS_DATA"

    # Integration through enrichment and validator
    sr = _build_synthetic_screening_result(
        ticker="CLASS-A",
        cik="0001112233",
        price=100.0,
        shares_pit=100_000_000.0,
    )
    sr.metrics.market_cap_reconciliation_status = res["market_cap_reconciliation_status"]
    sr.metrics.issuer_total_shares = res["issuer_total_shares"]
    sr.metrics.issuer_market_cap = res["issuer_market_cap"]
    sr.metrics.classes_included = res["classes_included"]
    sr.metrics.class_shares = class_shares
    sr.metrics.class_prices = class_prices

    yf_data = {
        "classes_included": classes_included,
        "class_shares": class_shares,
        "class_prices": class_prices,
        "fast_info": {
            "lastPrice": 100.0,
            "marketCap": None,
            "shares": 100_000_000.0,
        },
        "info": {},
    }

    enriched = enrich_candidate(sr, sec_data={}, yf_data=yf_data)
    assert enriched.market_cap_reconciliation_status == "INSUFFICIENT_MULTI_CLASS_DATA"
    assert enriched.market_cap_internal is None
    assert enriched.enterprise_value_internal is None
    assert enriched.is_valid_for_analysis is False

    insufficient_data_issues = [
        iss for iss in enriched.validation_issues
        if iss.get("rule_id") == "VAL_MULTICLASS_INSUFFICIENT_DATA"
    ]
    assert len(insufficient_data_issues) == 1
    assert insufficient_data_issues[0]["severity"] == "ERROR"


def test_case_4_non_voting_share_class():
    """
    Test Case 4: Non-voting common share class (e.g. Class A voting + Class C non-voting).
    - Both common classes included in classes_included
    - issuer_market_cap = sum(class_shares * class_price)
    """
    classes_included = ["CLASS-A", "CLASS-C"]
    class_shares = {"CLASS-A": 50_000_000.0, "CLASS-C": 50_000_000.0}
    class_prices = {"CLASS-A": 150.0, "CLASS-C": 140.0}

    res = resolve_issuer_capitalization(
        canonical_issuer_key="0002223344",
        canonical_security_key="CLASS-A",
        classes_included=classes_included,
        class_shares=class_shares,
        class_prices=class_prices,
        primary_price=150.0,
        data_cutoff="2026-09-26",
    )

    assert "CLASS-C" in res["classes_included"]
    assert res["is_multi_class"] is True
    assert res["issuer_total_shares"] == 100_000_000.0
    expected_mcap = (50_000_000.0 * 150.0) + (50_000_000.0 * 140.0)  # 14.5B
    assert res["issuer_market_cap"] == expected_mcap
    assert res["market_cap_reconciliation_status"] == "RECONCILED_MULTI_CLASS_SUM"


def test_case_5_same_cik_multiple_tickers_and_deduplication():
    """
    Test Case 5: Same CIK multiple tickers and deduplication.
    - FG + FGN + FGSN (0001934850)
    - VRM + VRMWW (0001580864)
    - GEN + GENVR (0000849399)
    - FBRT + FBRT-PE (0001562528)
    - DCOM + DCOM-P + DCBG (0000846617)
    Verifies:
    - one_issuer_per_cik == True
    - duplicate_company_scoring == 0
    - Non-common securities (warrants, rights, preferreds, senior notes) excluded from classes_included
    """
    raw_universe = [
        {"cik": "0001934850", "symbol": "FG", "name": "F&G Annuities & Life"},
        {"cik": "0001934850", "symbol": "FGN", "name": "F&G Senior Notes"},
        {"cik": "0001934850", "symbol": "FGSN", "name": "F&G Senior Notes II"},
        {"cik": "0001580864", "symbol": "VRM", "name": "Vroom Inc"},
        {"cik": "0001580864", "symbol": "VRMWW", "name": "Vroom Warrants"},
        {"cik": "0000849399", "symbol": "GEN", "name": "Gen Digital Inc"},
        {"cik": "0000849399", "symbol": "GENVR", "name": "Gen Rights"},
        {"cik": "0001562528", "symbol": "FBRT", "name": "Franklin BSP Realty"},
        {"cik": "0001562528", "symbol": "FBRT-PE", "name": "Franklin BSP Preferred E"},
        {"cik": "0000846617", "symbol": "DCOM", "name": "Dime Community Bancshares"},
        {"cik": "0000846617", "symbol": "DCOM-P", "name": "Dime Community Preferred"},
        {"cik": "0000846617", "symbol": "DCBG", "name": "Dime Community Sub Debt"},
    ]

    canonical_issuers, _ = canonical_issuers_of(raw_universe)

    # 1. Verify one_issuer_per_cik invariant
    ciks = [c["cik"] for c in canonical_issuers]
    assert len(ciks) == 5
    assert len(set(ciks)) == 5

    # 2. Verify winners and exclusion of non-common securities
    by_cik = {c["cik"]: c for c in canonical_issuers}

    fg_entry = by_cik["0001934850"]
    assert fg_entry["symbol"] == "FG"
    assert fg_entry["classes_included"] == ["FG"]
    assert any(x["symbol"] == "FGN" and x["reason"] == "DEBT_NOTE" for x in fg_entry["excluded_non_common_securities"])
    assert any(x["symbol"] == "FGSN" and x["reason"] == "DEBT_NOTE" for x in fg_entry["excluded_non_common_securities"])

    vrm_entry = by_cik["0001580864"]
    assert vrm_entry["symbol"] == "VRM"
    assert vrm_entry["classes_included"] == ["VRM"]
    assert any(x["symbol"] == "VRMWW" and x["reason"] == "EQUITY_WARRANT" for x in vrm_entry["excluded_non_common_securities"])

    gen_entry = by_cik["0000849399"]
    assert gen_entry["symbol"] == "GEN"
    assert gen_entry["classes_included"] == ["GEN"]
    assert any(x["symbol"] == "GENVR" and x["reason"] == "RIGHT" for x in gen_entry["excluded_non_common_securities"])

    fbrt_entry = by_cik["0001562528"]
    assert fbrt_entry["symbol"] == "FBRT"
    assert fbrt_entry["classes_included"] == ["FBRT"]
    assert any(x["symbol"] == "FBRT-PE" and x["reason"] == "PREFERRED_STOCK" for x in fbrt_entry["excluded_non_common_securities"])

    dcom_entry = by_cik["0000846617"]
    assert dcom_entry["symbol"] == "DCOM"
    assert dcom_entry["classes_included"] == ["DCOM"]
    assert any(x["symbol"] == "DCOM-P" and x["reason"] == "PREFERRED_STOCK" for x in dcom_entry["excluded_non_common_securities"])
    assert any(x["symbol"] == "DCBG" and x["reason"] == "DEBT_NOTE" for x in dcom_entry["excluded_non_common_securities"])

    # Test candidate-level deduplication
    dedup, excl = deduplicate_candidates_by_cik(raw_universe)
    assert len(dedup) == 5
    assert len(excl) == 7
    dedup_symbols = {d["symbol"] for d in dedup}
    assert dedup_symbols == {"FG", "VRM", "GEN", "FBRT", "DCOM"}


def test_case_6_real_hei_heia_sec_facts():
    """
    Test Case 6: Real SEC facts for HEICO CORP (CIK 0000046619, HEI-A / HEI).
    - Verifies CommonStockSharesOutstanding (55,143,000) is detected as SINGLE_CLASS_PARTIAL_SHARES
      against WeightedAverageNumberOfSharesOutstandingBasic (139,702,000).
    - Blocks false $12.19B ($221.07 * 55,143,000) market cap, yielding INSUFFICIENT_MULTI_CLASS_DATA
      when only HEI-A single-class price and shares are present.
    - When both HEI (55,143,000 @ $275.00) and HEI-A (84,559,000 @ $221.07) are provided,
      reconciles to RECONCILED_MULTI_CLASS_SUM ($33.86B).
    """
    ep = EdgarProvider()
    if not ep.facts_zip_path.exists():
        pytest.skip("companyfacts.zip not found in test environment.")

    res = ep.process_company_facts_bulk(
        [{"cik": "0000046619", "symbol": "HEI-A", "classes_included": ["HEI-A", "HEI"]}],
        data_cutoff="2026-09-26",
    )
    assert "HEI-A" in res
    sec_data = res["HEI-A"]

    # 1. Test calculation with only HEI-A price and single-class SEC shares
    m_partial = calculate_edgar_metrics(
        "HEI-A",
        sec_data,
        {"price": 221.07, "ticker": "HEI-A", "classes_included": ["HEI-A", "HEI"]},
        data_cutoff="2026-09-26", gates=METRIC_GATES
    )

    assert m_partial.shares_scope_classification == "SINGLE_CLASS_PARTIAL_SHARES"
    assert m_partial.market_cap_reconciliation_status == "INSUFFICIENT_MULTI_CLASS_DATA"
    assert m_partial.market_cap == 0.0
    assert m_partial.issuer_market_cap is None

    # 2. Test calculation when complete per-class shares and prices are provided
    m_reconciled = calculate_edgar_metrics(
        "HEI-A",
        sec_data,
        {
            "price": 221.07,
            "ticker": "HEI-A",
            "classes_included": ["HEI-A", "HEI"],
            "class_shares": {"HEI": 55_143_000.0, "HEI-A": 84_559_000.0},
            "class_prices": {"HEI": 275.00, "HEI-A": 221.07},
        },
        data_cutoff="2026-09-26", gates=METRIC_GATES
    )

    assert m_reconciled.market_cap_reconciliation_status == "RECONCILED_MULTI_CLASS_SUM"
    expected_heico_cap = (55_143_000.0 * 275.00) + (84_559_000.0 * 221.07)  # ~$33.86B
    assert m_reconciled.market_cap == expected_heico_cap
    assert m_reconciled.issuer_market_cap == expected_heico_cap


def test_case_7_real_goog_googl_sec_facts_and_zero_company_specific_rules():
    """
    Test Case 7: Real SEC facts for Alphabet Inc. (CIK 0001652044, GOOGL / GOOG).
    - Verifies build_canonical_universe selects GOOGL with classes_included == ['GOOGL', 'GOOG']
      (excluding GOOGM / GOOGN senior notes).
    - Verifies that with only GOOGL price ($338.36) and consolidated shares (12,230,000,000),
      resolve_issuer_capitalization does NOT silently accept total_shares * price_of_one_class,
      returning market_cap_reconciliation_status == 'INSUFFICIENT_MULTI_CLASS_DATA'.
    - Scans python modules to verify company_specific_multi_class_rules == 0.
    """
    ep = EdgarProvider()
    if not ep.facts_zip_path.exists():
        pytest.skip("companyfacts.zip not found in test environment.")

    # 1. Canonical universe resolution
    raw_goog = [
        {"cik": "0001652044", "symbol": "GOOGL", "name": "Alphabet Class A"},
        {"cik": "0001652044", "symbol": "GOOG", "name": "Alphabet Class C"},
        {"cik": "0001652044", "symbol": "GOOGM", "name": "Alphabet Senior Notes M"},
        {"cik": "0001652044", "symbol": "GOOGN", "name": "Alphabet Senior Notes N"},
    ]
    canonical, _ = canonical_issuers_of(raw_goog)
    assert len(canonical) == 1
    winner = canonical[0]
    assert winner["symbol"] == "GOOGL"
    assert winner["classes_included"] == ["GOOGL", "GOOG"]

    # 2. Real SEC facts extraction
    res = ep.process_company_facts_bulk(
        [{"cik": "0001652044", "symbol": "GOOGL", "classes_included": ["GOOGL", "GOOG"]}],
        data_cutoff="2026-09-26",
    )
    assert "GOOGL" in res
    sec_data = res["GOOGL"]

    # Alphabet has consolidated point-in-time shares (12.23B) but only GOOGL price is passed
    m_goog = calculate_edgar_metrics(
        "GOOGL",
        sec_data,
        {"price": 338.36, "ticker": "GOOGL", "classes_included": ["GOOGL", "GOOG"]},
        data_cutoff="2026-09-26", gates=METRIC_GATES
    )

    assert len(m_goog.classes_included) > 1
    assert m_goog.market_cap_reconciliation_status == "INSUFFICIENT_MULTI_CLASS_DATA"
    assert m_goog.market_cap == 0.0
    assert m_goog.issuer_market_cap is None

    # When both class prices and class shares are provided:
    m_goog_reconciled = calculate_edgar_metrics(
        "GOOGL",
        sec_data,
        {
            "price": 338.36,
            "ticker": "GOOGL",
            "classes_included": ["GOOGL", "GOOG"],
            "class_shares": {"GOOGL": 5_800_000_000.0, "GOOG": 6_430_000_000.0},
            "class_prices": {"GOOGL": 338.36, "GOOG": 336.50},
        },
        data_cutoff="2026-09-26", gates=METRIC_GATES
    )
    assert m_goog_reconciled.market_cap_reconciliation_status == "RECONCILED_MULTI_CLASS_SUM"
    expected_goog_cap = (5_800_000_000.0 * 338.36) + (6_430_000_000.0 * 336.50)
    assert m_goog_reconciled.market_cap == expected_goog_cap

    # 3. AST code scan: Assert company_specific_multi_class_rules == 0
    project_root = Path(__file__).resolve().parents[2]
    files_to_scan = [
        "src/screening/multiclass_capitalization.py",
        "src/screening/metrics.py",
        "src/screening/enrichment.py",
        "src/screening/validator.py",
        "src/screening/providers/edgar_provider.py",
    ]

    prohibited_tickers = {"GOOG", "GOOGL", "HEI", "HEI-A", "HEIA", "BRK", "BRK-A", "BRK.A", "MSFT"}
    prohibited_ciks = {"0000046619", "0001652044", "0000789019", "0001934850", "0001580864"}

    company_specific_rules_found = []

    for rel_path in files_to_scan:
        file_path = project_root / rel_path
        with open(file_path, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read(), filename=str(file_path))

        for node in ast.walk(tree):
            # Check for `if ticker == 'GOOG'` or `if cik == '0001652044'`
            if isinstance(node, ast.Compare):
                for comparator in node.comparators:
                    if isinstance(comparator, ast.Constant) and isinstance(comparator.value, str):
                        val = comparator.value.upper()
                        if val in prohibited_tickers or val in prohibited_ciks:
                            company_specific_rules_found.append((rel_path, node.lineno, val))
                if isinstance(node.left, ast.Constant) and isinstance(node.left.value, str):
                    val = node.left.value.upper()
                    if val in prohibited_tickers or val in prohibited_ciks:
                        company_specific_rules_found.append((rel_path, node.lineno, val))

    assert len(company_specific_rules_found) == 0, (
        f"Prohibited company-specific rules detected: {company_specific_rules_found}"
    )
