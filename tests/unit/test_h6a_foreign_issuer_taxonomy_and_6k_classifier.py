# -*- coding: utf-8 -*-
"""Test Suite: WP-H6A Foreign Private Issuer Support, IFRS Taxonomy, 6-K Classifier & Safeguards.

Decision Reference: DEC-20261109-045
Contract: governance/contracts/WP-H6A.contract.json

Verifies:
1. FPI identification across 20-F, 40-F, transitioned filers, and domestic filers.
2. Curated IFRS concept registry completeness, metadata rigor, and strict separation from US GAAP.
3. Content-driven 6-K classification across quarterly, semiannual, annual, and informational filings.
4. Direct vs derived interim periodicity (Q2 = 6M - Q1, H2 = FY - H1, semiannual TTM) and guards.
5. Primary currency isolation vs convenience translation (BABA) and standard breaks (SONY, CRH).
6. Cross-currency valuation safeguards in metrics.py and enrichment.py.
7. EdgarProvider bulk extraction attaching taxonomy and reporting profile metadata.
"""

import json
import os
import sys
import zipfile
import pytest
from datetime import datetime

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.screening.foreign_issuer_support import (
    SUPPORTED_REPORTING_CURRENCIES,
    IFRS_CONCEPT_REGISTRY,
    IFRS_TAG_PRECEDENCE,
    IFRS_TAG_TO_STAGE1_CONCEPT,
    IfrsConceptSpec,
    is_monetary_currency_unit,
    resolve_issuer_reporting_profile,
    resolve_homogeneous_standard_and_currency,
    classify_6k_filing_facts,
    derive_foreign_interim_and_ttm_series,
)
from src.screening.providers.edgar_provider import EdgarProvider
from src.screening.metrics import resolve_ttm_and_annual_flow, calculate_edgar_metrics
from src.screening.enrichment import enrich_candidate, EnrichedCandidate
from src.screening.models import Candidate, MetricsTTM, ScreeningResult


COMPANYFACTS_ZIP = os.path.join(FEDERALES_DIR, "data", "sec_edgar", "companyfacts.zip")


def _load_facts_from_zip(cik_str: str) -> dict:
    """Helper to load parsed company facts for a CIK from the local sealed zip."""
    padded = f"CIK{str(cik_str).zfill(10)}.json"
    with zipfile.ZipFile(COMPANYFACTS_ZIP, "r") as zf:
        if padded in zf.namelist():
            return json.loads(zf.read(padded))
    raise FileNotFoundError(f"{padded} not in {COMPANYFACTS_ZIP}")


# -----------------------------------------------------------------------------
# 1. FPI Identification Tests
# -----------------------------------------------------------------------------

@pytest.mark.local_data
def test_fpi_identification_20f_filers():
    """Verify FPI identification for 20-F filers: ASML, WIX, BABA, NVO, AZN, UL, BHP."""
    test_cases = [
        ("0000937966", "ASML", "20-F", "FPI_20F_US_GAAP"),
        ("0001576789", "WIX", "20-F", "FPI_20F_US_GAAP"),
        ("0001577552", "BABA", "20-F", "FPI_20F_US_GAAP"),
        ("0000353278", "NVO", "20-F", "FPI_20F_IFRS"),
        ("0000901832", "AZN", "20-F", "FPI_20F_IFRS"),
        ("0000217410", "UL", "20-F", "FPI_20F_IFRS"),
        ("0000811809", "BHP", "20-F", "FPI_20F_IFRS"),
    ]

    for cik, tick, exp_form, exp_sub in test_cases:
        data = _load_facts_from_zip(cik)
        profile = resolve_issuer_reporting_profile(data, data_cutoff="2026-09-26")
        assert profile["filer_category"] == "FOREIGN_PRIVATE_ISSUER", f"Failed for {tick}"
        assert profile["sub_profile"] == exp_sub, f"Failed sub_profile for {tick}: {profile}"
        assert profile["primary_annual_form"].startswith(exp_form), f"Failed form for {tick}: {profile}"
        assert profile["transition_detected"] is False


@pytest.mark.local_data
def test_fpi_identification_40f_filers():
    """Verify FPI identification for 40-F Canadian filers: TU, CAE, EXK, AEM, GOLD, ASM."""
    test_cases = [
        ("0000868675", "TU", "40-F", "FPI_40F_IFRS"),
        ("0001173382", "CAE", "40-F", "FPI_40F_IFRS"),
        ("0001277866", "EXK", "40-F", "FPI_40F_IFRS"),
        ("0000002809", "AEM", "40-F", "FPI_40F_IFRS"),
        ("0000756894", "GOLD_BARRICK", "40-F", "FPI_40F_IFRS"),
        ("0000316888", "ASM", "40-F", "FPI_40F_IFRS"),
    ]

    for cik, tick, exp_form, exp_sub in test_cases:
        data = _load_facts_from_zip(cik)
        profile = resolve_issuer_reporting_profile(data, data_cutoff="2026-09-26")
        assert profile["filer_category"] == "FOREIGN_PRIVATE_ISSUER", f"Failed for {tick}"
        assert profile["sub_profile"] == exp_sub, f"Failed sub_profile for {tick}: {profile}"
        assert profile["primary_annual_form"].startswith(exp_form), f"Failed form for {tick}: {profile}"


@pytest.mark.local_data
def test_fpi_transitioned_to_domestic_crh():
    """Verify CRH (0000849395) transitioned from 20-F to domestic 10-K with point-in-time isolation."""
    data = _load_facts_from_zip("0000849395")

    # At 2024 cutoff (post-transition): 10-K is filed, but historical 20-F exists -> FPI_TRANSITIONED_TO_DOMESTIC_10K
    profile_post = resolve_issuer_reporting_profile(data, data_cutoff="2024-09-01")
    assert profile_post["filer_category"] == "FOREIGN_PRIVATE_ISSUER"
    assert profile_post["sub_profile"] == "FPI_TRANSITIONED_TO_DOMESTIC_10K"
    assert profile_post["transition_detected"] is True
    assert profile_post["primary_annual_form"].startswith("10-K")

    # At 2022 cutoff (pre-transition): only 20-F was filed -> FPI_20F_IFRS
    profile_pre = resolve_issuer_reporting_profile(data, data_cutoff="2022-12-31")
    assert profile_pre["filer_category"] == "FOREIGN_PRIVATE_ISSUER"
    assert profile_pre["sub_profile"] == "FPI_20F_IFRS"
    assert profile_pre["transition_detected"] is False
    assert profile_pre["primary_annual_form"].startswith("20-F")


@pytest.mark.local_data
def test_domestic_sec_filer_identification():
    """Verify domestic SEC filers (MSFT 0000789019, AAPL 0000320193) are classified as DOMESTIC_SEC_FILER."""
    for cik in ["0000789019", "0000320193"]:
        data = _load_facts_from_zip(cik)
        profile = resolve_issuer_reporting_profile(data, data_cutoff="2026-09-26")
        assert profile["filer_category"] == "DOMESTIC_SEC_FILER"
        assert profile["sub_profile"] == "DOMESTIC_10K"
        assert profile["transition_detected"] is False
        assert profile["primary_annual_form"].startswith("10-K")


@pytest.mark.local_data
def test_reporting_profile_no_recent_annual_report():
    """Verify early cutoff with no filed annual report yields NO_RECENT_ANNUAL_REPORT."""
    data = _load_facts_from_zip("0000937966")
    profile = resolve_issuer_reporting_profile(data, data_cutoff="1990-01-01")
    assert profile["filer_category"] == "NO_RECENT_ANNUAL_REPORT"
    assert profile["sub_profile"] == "NO_RECENT_ANNUAL_REPORT"


# -----------------------------------------------------------------------------
# 2. Curated IFRS Concept Registry Tests
# -----------------------------------------------------------------------------

def test_ifrs_concept_registry_metadata_completeness():
    """Verify every concept in IFRS_CONCEPT_REGISTRY satisfies all metadata and typing invariants."""
    assert len(IFRS_CONCEPT_REGISTRY) >= 30, f"Expected >= 30 curated IFRS concepts, got {len(IFRS_CONCEPT_REGISTRY)}"

    valid_unit_types = {"MONETARY", "SHARES", "PURE"}
    valid_period_types = {"DURATION", "INSTANT"}
    valid_signs = {"POSITIVE", "NEGATIVE_OR_POSITIVE", "CREDIT_NORMAL"}

    for spec in IFRS_CONCEPT_REGISTRY:
        assert isinstance(spec, IfrsConceptSpec)
        assert len(spec.canonical_concept) > 0
        assert len(spec.ifrs_tag) > 0
        assert len(spec.ias_ifrs_reference) > 0, f"Missing reference for {spec.ifrs_tag}"
        assert len(spec.definition) > 0, f"Missing definition for {spec.ifrs_tag}"
        assert spec.precedence_rank >= 1, f"Invalid precedence rank for {spec.ifrs_tag}"
        assert spec.expected_unit_type in valid_unit_types, f"Invalid unit type for {spec.ifrs_tag}"
        assert spec.period_type in valid_period_types, f"Invalid period type for {spec.ifrs_tag}"
        assert spec.sign_convention in valid_signs, f"Invalid sign convention for {spec.ifrs_tag}"
        assert len(spec.comparability_controls) > 0, f"Missing controls for {spec.ifrs_tag}"

    # Verify lookups
    assert len(IFRS_TAG_PRECEDENCE) == len({s.ifrs_tag.lower() for s in IFRS_CONCEPT_REGISTRY})
    assert len(IFRS_TAG_TO_STAGE1_CONCEPT) == len({s.ifrs_tag.lower() for s in IFRS_CONCEPT_REGISTRY})


def test_ifrs_registry_strict_separation_from_us_gaap():
    """Verify US GAAP specific tags are strictly absent from IFRS registry."""
    us_gaap_only_tags = {
        "revenuefromcontractwithcustomerexcludingassessedtax",
        "costofgoodsandservicessold",
        "operatingincomeloss",
        "netincomeloss",
        "commonstocksharesoutstanding",
        "weightedaveragenumberofdilutedsharesoutstanding",
    }
    for us_tag in us_gaap_only_tags:
        assert us_tag not in IFRS_TAG_TO_STAGE1_CONCEPT, f"US GAAP tag {us_tag} found in IFRS registry!"


# -----------------------------------------------------------------------------
# 3. Content-Driven 6-K Classification Tests
# -----------------------------------------------------------------------------

@pytest.mark.local_data
def test_classify_6k_real_issuers():
    """Verify 6-K classification across real SEC foreign filings."""
    # 1. Quarterly 6-K: AZN (0000901832), GOLD/Barrick (0000756894), ASM (0000316888)
    for cik, name in [("0000901832", "AZN"), ("0000756894", "GOLD"), ("0000316888", "ASM")]:
        facts = _load_and_extract_6k_facts(cik)
        res = classify_6k_filing_facts(facts, data_cutoff="2026-09-26")
        assert res["classification"] == "6K_QUARTERLY_FINANCIAL_STATEMENTS", f"Failed for {name}: {res}"
        assert res["discrete_quarters_count"] > 0

    # 2. Semiannual 6-K: BHP (0000811809), UL (0000217410), BABA (0001577552)
    for cik, name in [("0000811809", "BHP"), ("0000217410", "UL"), ("0001577552", "BABA")]:
        facts = _load_and_extract_6k_facts(cik)
        res = classify_6k_filing_facts(facts, data_cutoff="2026-09-26")
        assert res["classification"] == "6K_SEMIANNUAL_FINANCIAL_STATEMENTS", f"Failed for {name}: {res}"
        assert res["semiannual_periods_count"] > 0

    # 3. Annual 6-K: NVO (0000353278) and AEM annual 6-K (0000002809)
    # NVO 6-K facts are all annual (~365d)
    nvo_facts = _load_and_extract_6k_facts("0000353278")
    res_nvo = classify_6k_filing_facts(nvo_facts, data_cutoff="2026-09-26")
    assert res_nvo["classification"] == "6K_ANNUAL_FINANCIAL_STATEMENTS"
    assert res_nvo["annual_periods_count"] > 0

    # AEM annual 6-K filing (accession 0001104659-25-013049 contains annual statements)
    aem_facts = _load_and_extract_6k_facts("0000002809")
    aem_annual_facts = [f for f in aem_facts if f.get("accn") == "0001104659-25-013049"]
    res_aem_annual = classify_6k_filing_facts(aem_annual_facts, data_cutoff="2026-09-26")
    assert res_aem_annual["classification"] == "6K_ANNUAL_FINANCIAL_STATEMENTS"
    assert res_aem_annual["annual_periods_count"] > 0

    # 4. Informational / Zero-XBRL 6-K: ASML (0000937966), WIX (0001576789)
    for cik, name in [("0000937966", "ASML"), ("0001576789", "WIX")]:
        facts = _load_and_extract_6k_facts(cik)
        res = classify_6k_filing_facts(facts, data_cutoff="2026-09-26")
        assert res["classification"] == "6K_INFORMATIONAL_EVENT_NON_FINANCIAL", f"Failed for {name}: {res}"
        assert res["total_facts_count"] == 0


def _load_and_extract_6k_facts(cik: str) -> list:
    """Helper to extract raw 6-K facts from company facts."""
    data = _load_facts_from_zip(cik)
    facts_out = []
    for tax_key in ("ifrs-full", "us-gaap"):
        tax_node = data.get("facts", {}).get(tax_key, {})
        for tag, details in tax_node.items():
            if not isinstance(details, dict):
                continue
            for unit, items in details.get("units", {}).items():
                for item in items:
                    form = str(item.get("form") or "").upper()
                    if form.startswith("6-K"):
                        f_copy = dict(item)
                        f_copy["taxonomy"] = "IFRS" if tax_key == "ifrs-full" else "US_GAAP"
                        f_copy["source_tag"] = tag
                        f_copy["concept"] = tag
                        f_copy["unit"] = unit
                        facts_out.append(f_copy)
    return facts_out


def test_classify_6k_synthetic_edge_cases():
    """Verify synthetic 6-K edge cases: cumulative YTD unresolved, earnings release partial."""
    # 9-month YTD period only -> 6K_CUMULATIVE_YTD_UNRESOLVED
    facts_9m = [
        {"form": "6-K", "start": "2024-01-01", "end": "2024-09-30", "val": 100.0, "unit": "USD", "concept": "revenue", "filed": "2024-11-10"},
        {"form": "6-K", "start": "2024-01-01", "end": "2024-09-30", "val": 20.0, "unit": "USD", "concept": "operating_income", "filed": "2024-11-10"},
        {"form": "6-K", "start": "2024-01-01", "end": "2024-09-30", "val": 15.0, "unit": "USD", "concept": "net_income", "filed": "2024-11-10"},
    ]
    res_9m = classify_6k_filing_facts(facts_9m)
    assert res_9m["classification"] == "6K_CUMULATIVE_YTD_UNRESOLVED"

    # Only 1 partial metric -> 6K_EARNINGS_RELEASE_OR_PARTIAL_METRICS
    facts_partial = [
        {"form": "6-K", "start": "2024-01-01", "end": "2024-03-31", "val": 100.0, "unit": "USD", "concept": "revenue", "filed": "2024-05-10"},
    ]
    res_partial = classify_6k_filing_facts(facts_partial)
    assert res_partial["classification"] == "6K_EARNINGS_RELEASE_OR_PARTIAL_METRICS"


# -----------------------------------------------------------------------------
# 4. Multi-Periodicity Interim & TTM Derivation Tests
# -----------------------------------------------------------------------------

def test_interim_derivation_direct_quarters():
    """Verify 4 directly reported quarters yield VALID_REPORTED TTM."""
    q_facts = [
        {"form": "6-K", "start": "2023-10-01", "end": "2023-12-31", "val": 25.0, "unit": "USD", "filed": "2024-01-15", "taxonomy": "IFRS"},
        {"form": "6-K", "start": "2024-01-01", "end": "2024-03-31", "val": 30.0, "unit": "USD", "filed": "2024-04-15", "taxonomy": "IFRS"},
        {"form": "6-K", "start": "2024-04-01", "end": "2024-06-30", "val": 35.0, "unit": "USD", "filed": "2024-07-15", "taxonomy": "IFRS"},
        {"form": "6-K", "start": "2024-07-01", "end": "2024-09-30", "val": 40.0, "unit": "USD", "filed": "2024-10-15", "taxonomy": "IFRS"},
    ]
    res = derive_foreign_interim_and_ttm_series(q_facts, annual_facts=[], primary_currency="USD", primary_taxonomy="IFRS")
    assert res["ttm_value"] == 130.0
    assert res["ttm_status"] == "VALID_REPORTED"
    assert res["cadence_type"] == "QUARTERLY_DISCRETE"


def test_interim_derivation_q2_from_6m_minus_q1():
    """Verify derived Q2 = 6M - Q1 yields VALID_DERIVED TTM."""
    q_facts = [
        # Prior Q3 and Q4
        {"form": "6-K", "start": "2023-07-01", "end": "2023-09-30", "val": 20.0, "unit": "USD", "filed": "2023-10-15", "taxonomy": "IFRS"},
        {"form": "6-K", "start": "2023-10-01", "end": "2023-12-31", "val": 25.0, "unit": "USD", "filed": "2024-01-15", "taxonomy": "IFRS"},
        # Current Q1
        {"form": "6-K", "start": "2024-01-01", "end": "2024-03-31", "val": 30.0, "unit": "USD", "filed": "2024-04-15", "taxonomy": "IFRS"},
        # Current 6M (H1) = 70.0 -> implies Q2 = 70 - 30 = 40.0
        {"form": "6-K", "start": "2024-01-01", "end": "2024-06-30", "val": 70.0, "unit": "USD", "filed": "2024-07-15", "taxonomy": "IFRS"},
    ]
    res = derive_foreign_interim_and_ttm_series(q_facts, annual_facts=[], primary_currency="USD", primary_taxonomy="IFRS")
    assert res["ttm_value"] == 115.0  # 20 + 25 + 30 + 40
    assert res["ttm_status"] == "VALID_DERIVED"
    assert res["cadence_type"] == "QUARTERLY_DERIVED"


def test_interim_derivation_semiannual_h1_plus_prior_h2():
    """Verify semiannual TTM = H1_t + H2_{t-1} where H2_{t-1} = FY_{t-1} - H1_{t-1}."""
    interim = [
        # Current year H1 (2024 H1: 182d)
        {"form": "6-K", "start": "2024-01-01", "end": "2024-06-30", "val": 60.0, "unit": "EUR", "filed": "2024-08-15", "taxonomy": "IFRS"},
        # Prior year H1 (2023 H1: 181d)
        {"form": "6-K", "start": "2023-01-01", "end": "2023-06-30", "val": 50.0, "unit": "EUR", "filed": "2023-08-15", "taxonomy": "IFRS"},
    ]
    annual = [
        # Prior full year (2023 FY: 365d) = 110.0 -> implies 2023 H2 = 110 - 50 = 60.0
        {"form": "20-F", "start": "2023-01-01", "end": "2023-12-31", "val": 110.0, "unit": "EUR", "filed": "2024-03-20", "taxonomy": "IFRS"},
    ]

    res = derive_foreign_interim_and_ttm_series(interim, annual, primary_currency="EUR", primary_taxonomy="IFRS")
    assert res["ttm_status"] == "VALID_DERIVED"
    assert res["cadence_type"] == "SEMIANNUAL_DERIVED"
    assert res["ttm_value"] == 120.0  # 60 (2024 H1) + 60 (derived 2023 H2)
    assert res["latest_annual_value"] == 110.0


def test_interim_derivation_rejection_on_mismatched_currency_or_taxonomy():
    """Verify semiannual derivation is rejected when currency or taxonomy does not match."""
    # Currency mismatch: H1 in EUR but prior FY in USD
    interim_mismatch_curr = [
        {"form": "6-K", "start": "2024-01-01", "end": "2024-06-30", "val": 60.0, "unit": "EUR", "filed": "2024-08-15", "taxonomy": "IFRS"},
        {"form": "6-K", "start": "2023-01-01", "end": "2023-06-30", "val": 50.0, "unit": "EUR", "filed": "2023-08-15", "taxonomy": "IFRS"},
    ]
    annual_usd = [
        {"form": "20-F", "start": "2023-01-01", "end": "2023-12-31", "val": 110.0, "unit": "USD", "filed": "2024-03-20", "taxonomy": "IFRS"},
    ]
    res_curr = derive_foreign_interim_and_ttm_series(interim_mismatch_curr, annual_usd, primary_currency="EUR", primary_taxonomy="IFRS")
    assert res_curr["ttm_value"] is None
    assert res_curr["ttm_status"] == "INSUFFICIENT_DATA"

    # Taxonomy mismatch: H1 in IFRS but prior FY in US_GAAP
    interim_mismatch_tax = [
        {"form": "6-K", "start": "2024-01-01", "end": "2024-06-30", "val": 60.0, "unit": "EUR", "filed": "2024-08-15", "taxonomy": "IFRS"},
        {"form": "6-K", "start": "2023-01-01", "end": "2023-06-30", "val": 50.0, "unit": "EUR", "filed": "2023-08-15", "taxonomy": "IFRS"},
    ]
    annual_usgaap = [
        {"form": "20-F", "start": "2023-01-01", "end": "2023-12-31", "val": 110.0, "unit": "EUR", "filed": "2024-03-20", "taxonomy": "US_GAAP"},
    ]
    res_tax = derive_foreign_interim_and_ttm_series(interim_mismatch_tax, annual_usgaap, primary_currency="EUR", primary_taxonomy="IFRS")
    assert res_tax["ttm_value"] is None


# -----------------------------------------------------------------------------
# 5. Currency Isolation & Standard Change Break Tests
# -----------------------------------------------------------------------------

@pytest.mark.local_data
def test_primary_currency_isolation_baba():
    """Verify BABA (0001577552) isolates primary functional CNY from USD convenience translation."""
    data = _load_facts_from_zip("0001577552")
    rev_facts = []
    for tag in ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax"):
        node = data.get("facts", {}).get("us-gaap", {}).get(tag, {})
        for u, items in node.get("units", {}).items():
            for item in items:
                form = str(item.get("form") or "").upper()
                if form in ("20-F", "20-F/A"):
                    f_c = dict(item)
                    f_c["unit"] = u
                    f_c["taxonomy"] = "US_GAAP"
                    rev_facts.append(f_c)

    homo = resolve_homogeneous_standard_and_currency(rev_facts, data_cutoff="2026-09-26")
    assert homo["primary_currency"] == "CNY", f"Expected CNY primary currency for BABA, got {homo}"
    assert "USD" in homo["convenience_currencies"]
    assert homo["excluded_convenience_facts_count"] > 0


@pytest.mark.local_data
def test_accounting_standard_change_sony():
    """Verify SONY (0000313838) detects accounting standard change break (US_GAAP -> IFRS)."""
    data = _load_facts_from_zip("0000313838")
    annual_facts = []
    # Collect facts across both taxonomies
    for tax_key in ("us-gaap", "ifrs-full"):
        tax_node = data.get("facts", {}).get(tax_key, {})
        for tag, details in tax_node.items():
            if any(k in tag.lower() for k in ["revenue", "sales", "costofsales", "profitloss"]):
                for u, items in details.get("units", {}).items():
                    for item in items:
                        form = str(item.get("form") or "").upper()
                        if form in ("20-F", "20-F/A"):
                            f_c = dict(item)
                            f_c["taxonomy"] = "IFRS" if tax_key == "ifrs-full" else "US_GAAP"
                            f_c["unit"] = u
                            annual_facts.append(f_c)

    homo = resolve_homogeneous_standard_and_currency(annual_facts, data_cutoff="2026-09-26", required_periods=6)
    assert homo["primary_standard"] == "IFRS"  # Most recent standard is IFRS
    assert homo["accounting_standard_break"] is True  # Detects historical US GAAP


@pytest.mark.local_data
def test_accounting_standard_change_crh():
    """Verify CRH (0000849395) detects standard change (IFRS -> US_GAAP) and currency change (EUR -> USD)."""
    data = _load_facts_from_zip("0000849395")
    annual_facts = []
    for tax_key in ("ifrs-full", "us-gaap"):
        tax_node = data.get("facts", {}).get(tax_key, {})
        for tag, details in tax_node.items():
            if any(k in tag.lower() for k in ["revenue", "sales", "profitloss"]):
                for u, items in details.get("units", {}).items():
                    for item in items:
                        form = str(item.get("form") or "").upper()
                        if form in ("10-K", "10-K/A", "20-F", "20-F/A"):
                            f_c = dict(item)
                            f_c["taxonomy"] = "IFRS" if tax_key == "ifrs-full" else "US_GAAP"
                            f_c["unit"] = u
                            annual_facts.append(f_c)

    homo = resolve_homogeneous_standard_and_currency(annual_facts, data_cutoff="2026-09-26", required_periods=6)
    assert homo["primary_standard"] == "US_GAAP"  # Transitioned to US GAAP
    assert homo["primary_currency"] == "USD"
    assert homo["accounting_standard_break"] is True


# -----------------------------------------------------------------------------
# 6. Cross-Currency Valuation Guard Tests
# -----------------------------------------------------------------------------

def test_cross_currency_valuation_guard_in_metrics():
    """Verify calculate_edgar_metrics records CROSS_CURRENCY_UNCONVERTED_VALUATION_OMITTED when currencies differ."""
    sec_data_eur = {
        "annual": {
            "revenue": [{"start": "2023-01-01", "end": "2023-12-31", "val": 100_000_000.0, "unit": "EUR", "taxonomy": "IFRS", "filed": "2024-03-15"}],
            "operating_income": [{"start": "2023-01-01", "end": "2023-12-31", "val": 20_000_000.0, "unit": "EUR", "taxonomy": "IFRS", "filed": "2024-03-15"}],
        },
        "quarterly": {},
        "canonical_issuer_key": "0000999901",
    }
    market_data_usd = {
        "price": 50.0,
        "price_currency": "USD",
        "price_effective_at": "2024-09-01",
    }

    metrics = calculate_edgar_metrics(ticker="EUR_TEST", sec_data=sec_data_eur, market_data=market_data_usd, data_cutoff="2024-09-01")
    assert metrics.reporting_currency == "EUR"
    assert metrics.price_currency == "USD"
    assert "CROSS_CURRENCY_UNCONVERTED_VALUATION_OMITTED" in metrics.calculation_warnings


def test_cross_currency_valuation_guard_in_enrichment():
    """Verify enrich_candidate sets valuation multiples to None and records data_warning on cross-currency."""
    cand = Candidate(ticker="EUR_TEST", company_name="Euro Test Corp", cik="0000999902", exchange="NASDAQ")
    m = MetricsTTM(ticker="EUR_TEST")
    m.price = 50.0
    m.price_currency = "USD"
    m.reporting_currency = "EUR"
    m.market_cap = 500_000_000.0
    m.revenue_ttm = 100_000_000.0
    m.ebitda_ttm = 25_000_000.0
    m.ttm_fcf = 15_000_000.0
    m.ttm_net_income = 12_000_000.0

    res = ScreeningResult(candidate=cand, metrics=m)

    sec_data_eur = {
        "annual": {
            "revenue": [{"start": "2023-01-01", "end": "2023-12-31", "val": 100_000_000.0, "unit": "EUR", "taxonomy": "IFRS", "filed": "2024-03-15"}],
        },
        "quarterly": {},
    }
    yf_data_usd = {
        "price_currency": "USD",
        "fast_info": {"lastPrice": 50.0},
    }

    enriched = enrich_candidate(res, sec_data=sec_data_eur, yf_data=yf_data_usd, data_cutoff="2024-09-01")

    # Mixed valuation metrics MUST be omitted (None)
    assert enriched.enterprise_value_internal is None
    assert enriched.ev_to_sales_sec is None
    assert enriched.ev_to_ebitda_sec is None
    assert enriched.price_to_fcf_sec is None
    assert enriched.fcf_yield_sec is None
    assert enriched.trailing_pe_sec is None
    assert "CROSS_CURRENCY_UNCONVERTED_VALUATION_OMITTED" in enriched.data_warnings
    assert "CROSS_CURRENCY_UNCONVERTED_VALUATION_OMITTED" in res.data_warnings


def test_domestic_usd_valuation_calculated_normally():
    """Positive control: When reporting and price currencies are both USD, valuation is calculated normally."""
    cand = Candidate(ticker="USD_TEST", company_name="Domestic Test Corp", cik="0000999903", exchange="NASDAQ")
    m = MetricsTTM(ticker="USD_TEST")
    m.price = 50.0
    m.price_currency = "USD"
    m.reporting_currency = "USD"
    m.shares_outstanding_point_in_time = 10_000_000.0
    m.market_cap = 500_000_000.0
    m.revenue_ttm = 100_000_000.0
    m.ebitda_ttm = 25_000_000.0
    m.ttm_fcf = 15_000_000.0
    m.ttm_net_income = 12_000_000.0
    m.total_financial_debt = 0.0
    m.cash_and_equivalents = 10_000_000.0

    res = ScreeningResult(candidate=cand, metrics=m)
    sec_data_usd = {
        "annual": {
            "revenue": [{"start": "2023-01-01", "end": "2023-12-31", "val": 100_000_000.0, "unit": "USD", "taxonomy": "US_GAAP", "filed": "2024-03-15"}],
        },
        "quarterly": {
            "revenue": [
                {"start": "2023-01-01", "end": "2023-03-31", "val": 25_000_000.0, "unit": "USD", "taxonomy": "US_GAAP", "filed": "2023-05-10"},
                {"start": "2023-04-01", "end": "2023-06-30", "val": 25_000_000.0, "unit": "USD", "taxonomy": "US_GAAP", "filed": "2023-08-10"},
                {"start": "2023-07-01", "end": "2023-09-30", "val": 25_000_000.0, "unit": "USD", "taxonomy": "US_GAAP", "filed": "2023-11-10"},
                {"start": "2023-10-01", "end": "2023-12-31", "val": 25_000_000.0, "unit": "USD", "taxonomy": "US_GAAP", "filed": "2024-02-15"},
            ]
        },
    }
    yf_data_usd = {
        "price_currency": "USD",
        "fast_info": {"lastPrice": 50.0},
    }

    enriched = enrich_candidate(res, sec_data=sec_data_usd, yf_data=yf_data_usd, data_cutoff="2024-09-01")
    assert enriched.enterprise_value_internal is not None
    assert enriched.ev_to_sales_sec is not None
    assert "CROSS_CURRENCY_UNCONVERTED_VALUATION_OMITTED" not in enriched.data_warnings


# -----------------------------------------------------------------------------
# 7. EdgarProvider Bulk Extraction Integration
# -----------------------------------------------------------------------------

@pytest.mark.local_data
def test_edgar_provider_bulk_extracts_taxonomy_and_reporting_profile():
    """Verify EdgarProvider bulk extraction attaches taxonomy and reporting_profile_info."""
    provider = EdgarProvider(offline_mode=True)
    universe = [
        {"ticker": "ASML", "cik": "0000937966"},
        {"ticker": "NVO", "cik": "0000353278"},
        {"ticker": "MSFT", "cik": "0000789019"},
    ]

    bulk_results = provider.process_company_facts_bulk(
        universe=universe,
        data_cutoff="2026-09-26",
        requested_years=3,
    )

    assert "ASML" in bulk_results
    assert "NVO" in bulk_results
    assert "MSFT" in bulk_results

    # Check reporting profile attached
    asml_prof = bulk_results["ASML"]["reporting_profile_info"]
    assert asml_prof["filer_category"] == "FOREIGN_PRIVATE_ISSUER"
    assert asml_prof["sub_profile"] == "FPI_20F_US_GAAP"

    nvo_prof = bulk_results["NVO"]["reporting_profile_info"]
    assert nvo_prof["filer_category"] == "FOREIGN_PRIVATE_ISSUER"
    assert nvo_prof["sub_profile"] == "FPI_20F_IFRS"

    msft_prof = bulk_results["MSFT"]["reporting_profile_info"]
    assert msft_prof["filer_category"] == "DOMESTIC_SEC_FILER"
    assert msft_prof["sub_profile"] == "DOMESTIC_10K"

    # Check taxonomy attached to facts
    nvo_rev_annual = bulk_results["NVO"]["annual"].get("revenue", [])
    assert len(nvo_rev_annual) > 0
    assert all(f.get("taxonomy") == "IFRS" for f in nvo_rev_annual)

    msft_rev_annual = bulk_results["MSFT"]["annual"].get("revenue", [])
    assert len(msft_rev_annual) > 0
    assert all(f.get("taxonomy") == "US_GAAP" for f in msft_rev_annual)
