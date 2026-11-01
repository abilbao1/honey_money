# -*- coding: utf-8 -*-
"""Test Suite: WP-H4R-01 FAST-INC-02 Elimination of Company-Specific Logic.

Work Package: WP-H4R-01
Decision Reference: DEC-20261025-037
Governs:
1. Zero company-specific rules across all productive modules (AST scan = 0).
2. AST scanner red controls (verifies sensitivity to company-specific logic).
3. Non-runtime modules isolation and unimported verification.
4. Identity permutation invariance (ticker & CIK swap produces 0 delta).
5. General split normalization from annual_periods diluted_shares metadata.
6. Certified guard set GUARD_1..GUARD_5 for cash_conversion_of_growth.
7. General bank and fintech applicability gate rules.
8. General post-confirmation wind-down debtor shell pattern in distress extractor.
9. Full reconciliation artifact verification.
"""

import ast
import json
import os
import re
import sys
import pytest
from unittest.mock import MagicMock

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from scripts.verify_wp_delivery import (
    scan_python_ast_invariants,
    scan_productive_directories_ast,
)
from src.engine.contracts.fast_scoring import (
    FastScoringPolicyV2,
    ComponentStatusEnum,
)
from src.engine.scoring.fast_scoring_engine_v2 import FastScoringEngineV2
from src.engine.scoring.fast_applicability_gate import FastApplicabilityGate
from src.engine.scoring.fast_distress_gate import FastDistressGate
from src.stage1.distress_extractor import (
    SecDistressEvidenceExtractor,
    POST_CONFIRMATION_WINDDOWN_SHELL_RE,
)


class MockPeriod:
    """Deterministic mock for an annual financial period."""
    def __init__(
        self,
        fiscal_year: int,
        revenue: float = 100_000_000.0,
        operating_income: float = 20_000_000.0,
        operating_cash_flow: float = 20_000_000.0,
        capex: float = 5_000_000.0,
        inventory: float = 0.0,
        acquisitions: float = 0.0,
        contract_liabilities: float = 0.0,
        accounts_payable: float = 0.0,
        accrued_operating_liabilities: float = 0.0,
        accounts_receivable: float = 0.0,
        other_operating_current_assets: float = 0.0,
        diluted_shares: Any = None,
        period_end_date: str = "2021-12-31",
    ):
        self.fiscal_year = fiscal_year
        self.period_end_date = period_end_date
        self.metrics = {
            "revenue": MagicMock(value=revenue),
            "operating_income": MagicMock(value=operating_income),
            "operating_cash_flow": MagicMock(value=operating_cash_flow),
            "capex": MagicMock(value=capex),
            "inventory": MagicMock(value=inventory),
            "acquisitions": MagicMock(value=acquisitions),
            "contract_liabilities": MagicMock(value=contract_liabilities),
            "accounts_payable": MagicMock(value=accounts_payable),
            "accrued_operating_liabilities": MagicMock(value=accrued_operating_liabilities),
            "accounts_receivable": MagicMock(value=accounts_receivable),
            "other_operating_current_assets": MagicMock(value=other_operating_current_assets),
        }
        if diluted_shares is not None:
            self.metrics["diluted_shares"] = diluted_shares


class MockEntity:
    """Deterministic mock for a scoring entity."""
    def __init__(self, ticker: str, cik: str, periods: list, metrics: dict = None):
        self.ticker = ticker
        self.cik = cik
        self.fast_metric_pack = {"metrics": metrics or {}}
        self.financial_series = MagicMock(annual_periods=periods)


# -----------------------------------------------------------------------------
# 1. AST Invariant Tests Across Productive Modules
# -----------------------------------------------------------------------------

def test_productive_modules_have_zero_ast_violations():
    """Verify all productive modules under src/engine and src/stage1 have 0 violations."""
    violations = scan_productive_directories_ast(
        repo_dir=FEDERALES_DIR,
        excluded_isolated_paths=(
            "src/engine/auditors/marginal_tax_auditor.py",
            "src/engine/scoring/growth_dimension_methodology_lab.py",
        ),
    )
    assert len(violations) == 0, f"Found {len(violations)} AST violations: {violations}"


def test_target_modules_have_zero_ast_violations():
    """Verify each of the 3 primary modified productive modules has exactly 0 AST violations."""
    target_files = [
        "src/engine/scoring/fast_scoring_engine_v2.py",
        "src/engine/scoring/fast_applicability_gate.py",
        "src/stage1/distress_extractor.py",
    ]
    for rel_p in target_files:
        abs_p = os.path.join(FEDERALES_DIR, rel_p)
        violations = scan_python_ast_invariants(abs_p, repo_dir=FEDERALES_DIR)
        assert len(violations) == 0, f"Violations found in {rel_p}: {violations}"


def test_ast_scanner_red_controls(tmp_path):
    """Red control: Verify that synthetic company-specific constructs trigger violations."""
    synthetic_code = '''
def check_company(ticker, cik, company_name):
    if ticker == "AAPL":
        return 100.0
    if cik == "0000320193":
        return 90.0
    if company_name == "APPLE INC":
        return 80.0
    audit_firms = {"MSFT": "Deloitte"}
    return 50.0
'''
    dummy_file = tmp_path / "synthetic_violation.py"
    dummy_file.write_text(synthetic_code, encoding="utf-8")
    
    violations = scan_python_ast_invariants(str(dummy_file), repo_dir=str(tmp_path))
    assert len(violations) >= 4, f"Expected >= 4 violations, found: {violations}"
    assert any("AAPL" in v for v in violations)
    assert any("0000320193" in v for v in violations)
    assert any("APPLE INC" in v for v in violations)
    assert any("audit_firms" in v or "MSFT" in v for v in violations)


# -----------------------------------------------------------------------------
# 2. Isolation of Non-Runtime Modules
# -----------------------------------------------------------------------------

def test_non_runtime_modules_are_isolated_and_unimported():
    """Verify historical/laboratory modules are not imported by any productive module."""
    isolated_stems = [
        "marginal_tax_auditor",
        "growth_dimension_methodology_lab",
    ]
    productive_dirs = [
        os.path.join(FEDERALES_DIR, "src", "engine"),
        os.path.join(FEDERALES_DIR, "src", "stage1"),
    ]
    
    for pdir in productive_dirs:
        for root, _, files in os.walk(pdir):
            for fn in files:
                if not fn.endswith(".py"):
                    continue
                if any(stem in fn for stem in isolated_stems):
                    continue
                file_path = os.path.join(root, fn)
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read()
                for stem in isolated_stems:
                    assert stem not in content, (
                        f"Isolated module '{stem}' is imported or referenced in productive module: {file_path}"
                    )


# -----------------------------------------------------------------------------
# 3. Identity Permutation Invariance (Negative Control)
# -----------------------------------------------------------------------------

def test_identity_permutation_invariance_ticker_swap():
    """Negative control: Swapping tickers and CIKs produces zero change in scores or gates."""
    policy_path = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2.json")
    with open(policy_path, "r", encoding="utf-8") as f:
        policy = FastScoringPolicyV2(**json.load(f))
    engine = FastScoringEngineV2(policy=policy)
    
    def make_entity(ticker, cik, rev_cagr, roic):
        p1 = MockPeriod(2020, revenue=100_000_000.0, operating_income=15_000_000.0, operating_cash_flow=20_000_000.0)
        p2 = MockPeriod(2021, revenue=150_000_000.0, operating_income=25_000_000.0, operating_cash_flow=35_000_000.0)
        metrics = {
            "revenue_cagr": {"value": rev_cagr},
            "gross_profit_cagr": {"value": rev_cagr},
            "operating_margin_level": {"value": 0.20},
            "operating_roic_curve_c_score": {"inputs": {"level_score": roic, "spread_score": roic, "persistence_score": roic, "score": roic}},
            "interest_coverage": {"value": 10.0},
            "diluted_share_cagr": {"value": 0.01},
        }
        return MockEntity(ticker, cik, [p1, p2], metrics)

    ent_a = make_entity("ALFA", "0000111111", 0.15, 8.0)
    ent_b = make_entity("BETA", "0000222222", 0.05, 5.0)

    score_a_orig = engine.evaluate_company_score_v2(ent_a, primary_weight_set="B1").company_score_v2_raw_observed
    score_b_orig = engine.evaluate_company_score_v2(ent_b, primary_weight_set="B1").company_score_v2_raw_observed

    # Permute tickers and CIKs
    ent_a_swapped = make_entity("BETA", "0000222222", 0.15, 8.0)
    ent_b_swapped = make_entity("ALFA", "0000111111", 0.05, 5.0)

    score_a_swapped = engine.evaluate_company_score_v2(ent_a_swapped, primary_weight_set="B1").company_score_v2_raw_observed
    score_b_swapped = engine.evaluate_company_score_v2(ent_b_swapped, primary_weight_set="B1").company_score_v2_raw_observed

    assert score_a_orig == score_a_swapped, f"Score A changed after ticker swap: {score_a_orig} != {score_a_swapped}"
    assert score_b_orig == score_b_swapped, f"Score B changed after ticker swap: {score_b_orig} != {score_b_swapped}"


# -----------------------------------------------------------------------------
# 4. General Split Normalization
# -----------------------------------------------------------------------------

def test_general_split_normalization_from_annual_periods():
    """Verify split normalization is extracted generally from annual_periods diluted_shares metadata."""
    policy_path = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2.json")
    with open(policy_path, "r", encoding="utf-8") as f:
        policy = FastScoringPolicyV2(**json.load(f))
    engine = FastScoringEngineV2(policy=policy)

    p2020_shares = MagicMock(
        value=1_000_000_000.0,
        split_normalization={
            "shares_raw": 500_000_000.0,
            "shares_adjusted": 1_000_000_000.0,
            "split_adjustment_factor": 2.0,
            "adjustment_status": "ADJUSTED_BY_SPLIT_FACTOR",
            "split_events_applied": [{"split_ratio": 2.0, "effective_date": "2023-06-01"}],
        }
    )
    p2021_shares = MagicMock(value=1_020_000_000.0, split_normalization={"split_adjustment_factor": 1.0, "adjustment_status": "UNADJUSTED_NO_SPLIT"})

    p1 = MockPeriod(2020, revenue=100.0, operating_income=20.0, operating_cash_flow=20.0, diluted_shares=p2020_shares)
    p2 = MockPeriod(2021, revenue=150.0, operating_income=30.0, operating_cash_flow=30.0, diluted_shares=p2021_shares)

    ent_input = MockEntity(
        ticker="GENERIC_CORP",
        cik="0000999999",
        periods=[p1, p2],
        metrics={"diluted_share_cagr": {"value": -0.015}},
    )

    score_res = engine.evaluate_company_score_v2(ent_input, primary_weight_set="B1")
    assert score_res.share_series_status == "SPLIT_ADJUSTED_VERIFIED"
    assert score_res.selected_series == "WEIGHTED_AVERAGE_DILUTED_SHARES_SPLIT_ADJUSTED"
    assert score_res.split_ratio == 2.0
    assert score_res.split_effective_date == "2023-06-01"
    assert score_res.split_adjustment_factor == 2.0

    c5_met = score_res.dimensions["FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY"].metrics["net_dilution_and_sbc"]
    assert c5_met.input_value["split_adjusted"] is True
    # Diluted CAGR was NOT overridden by hardcoded constant
    assert c5_met.input_value["diluted_share_cagr"] == -0.015


# -----------------------------------------------------------------------------
# 5. Certified Guards GUARD_1..GUARD_5 in Cash Conversion of Growth
# -----------------------------------------------------------------------------

def test_ccg_guards_comprehensive():
    """Verify GUARD_1 through GUARD_5 block cash_conversion_of_growth correctly."""
    policy_path = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2.json")
    with open(policy_path, "r", encoding="utf-8") as f:
        policy = FastScoringPolicyV2(**json.load(f))
    engine = FastScoringEngineV2(policy=policy)

    def evaluate_ccg(rev1, rev2, oi1, oi2, cfo1, cfo2, inv1=0.0, inv2=0.0, is_ma=False, acq=0.0):
        p1 = MockPeriod(2020, revenue=rev1, operating_income=oi1, operating_cash_flow=cfo1, inventory=inv1)
        p2 = MockPeriod(2021, revenue=rev2, operating_income=oi2, operating_cash_flow=cfo2, inventory=inv2, acquisitions=acq)
        ent = MockEntity(
            ticker="GUARD_TEST",
            cik="0000999998",
            periods=[p1, p2],
            metrics={"perimeter_restatement_distorted": {"value": is_ma}},
        )
        res = engine.evaluate_company_score_v2(ent, primary_weight_set="B1")
        return res.dimensions["GROWTH_QUALITY_AND_PERSISTENCE"].metrics["cash_conversion_of_growth"]

    # 1. GUARD_2: Revenue contraction (delta_rev <= 0)
    m_g2_rev = evaluate_ccg(100_000_000.0, 90_000_000.0, 20_000_000.0, 25_000_000.0, 20_000_000.0, 25_000_000.0)
    assert m_g2_rev.status == ComponentStatusEnum.IMPLEMENTED_UNRELIABLE
    assert any("GUARD_2_GROWTH_CONTRACTION" in r for r in m_g2_rev.blocking_reasons)

    # 2. GUARD_2: Operating income contraction (delta_opinc <= 0)
    m_g2_oi = evaluate_ccg(100_000_000.0, 150_000_000.0, 25_000_000.0, 20_000_000.0, 20_000_000.0, 30_000_000.0)
    assert m_g2_oi.status == ComponentStatusEnum.IMPLEMENTED_UNRELIABLE
    assert any("GUARD_2_GROWTH_CONTRACTION" in r for r in m_g2_oi.blocking_reasons)

    # 3. GUARD_1: Immaterial denominator (|delta_rev| < $10M)
    m_g1_rev = evaluate_ccg(100_000_000.0, 105_000_000.0, 20_000_000.0, 30_000_000.0, 20_000_000.0, 30_000_000.0)
    assert m_g1_rev.status == ComponentStatusEnum.IMPLEMENTED_UNRELIABLE
    assert any("GUARD_1_IMMATERIAL_DENOMINATOR" in r for r in m_g1_rev.blocking_reasons)

    # 4. GUARD_1: Immaterial denominator (|delta_opinc| < $5M)
    m_g1_oi = evaluate_ccg(100_000_000.0, 200_000_000.0, 20_000_000.0, 22_000_000.0, 20_000_000.0, 40_000_000.0)
    assert m_g1_oi.status == ComponentStatusEnum.IMPLEMENTED_UNRELIABLE
    assert any("GUARD_1_IMMATERIAL_DENOMINATOR" in r for r in m_g1_oi.blocking_reasons)

    # 5. GUARD_3: Extreme outlier (ratio > 10.0)
    m_g3 = evaluate_ccg(100_000_000.0, 150_000_000.0, 20_000_000.0, 30_000_000.0, 100_000_000.0, 700_000_000.0)
    assert m_g3.status == ComponentStatusEnum.IMPLEMENTED_UNRELIABLE
    assert any("GUARD_3_EXTREME_OUTLIER" in r for r in m_g3.blocking_reasons)

    # 6. GUARD_4: Working capital reversal (Inventory liquidation produces cash > delta_cfo)
    m_g4 = evaluate_ccg(100_000_000.0, 150_000_000.0, 20_000_000.0, 30_000_000.0, 20_000_000.0, 30_000_000.0, inv1=50_000_000.0, inv2=10_000_000.0)
    assert m_g4.status == ComponentStatusEnum.IMPLEMENTED_UNRELIABLE
    assert any("GUARD_4_WORKING_CAPITAL_REVERSAL" in r for r in m_g4.blocking_reasons)

    # 7. GUARD_5: Material perimeter restatement / M&A (> 50% of delta_rev)
    m_g5 = evaluate_ccg(100_000_000.0, 150_000_000.0, 20_000_000.0, 30_000_000.0, 20_000_000.0, 35_000_000.0, acq=30_000_000.0)
    assert m_g5.status == ComponentStatusEnum.IMPLEMENTED_UNRELIABLE
    assert any("GUARD_5_PERIMETER_RESTATEMENT" in r for r in m_g5.blocking_reasons)

    # 8. POSITIVE CONTROL: Valid healthy growth
    m_valid = evaluate_ccg(100_000_000.0, 150_000_000.0, 20_000_000.0, 35_000_000.0, 20_000_000.0, 40_000_000.0)
    assert m_valid.status == ComponentStatusEnum.IMPLEMENTED_PROVISIONAL
    assert m_valid.component_score is not None
    assert m_valid.scoring_eligibility is True


# -----------------------------------------------------------------------------
# 6. General Applicability Gate & Distress Extractor Rules
# -----------------------------------------------------------------------------

def test_applicability_gate_general_bank_and_fintech_rules():
    """Verify bank gate uses general SIC/NAICS/deposit rules without company overrides."""
    # Commercial Bank by SIC 6021
    res_bank = FastApplicabilityGate.evaluate({"ticker": "JPM", "cik": "0000019617", "company_name": "JPMorgan Chase & Co", "sic": "6021"})
    assert res_bank.result_status == "OUT_OF_SCOPE_COMMERCIAL_BANK"

    # Depository bank by deposit taxonomy + generic bank name evidence
    res_dep = FastApplicabilityGate.evaluate({
        "ticker": "REGIONAL_BANK",
        "cik": "0000999997",
        "company_name": "FIRST NATIONAL BANK OF SOMETOWN",
        "sic": "7389",
        "has_deposits": True,
    })
    assert res_dep.result_status == "OUT_OF_SCOPE_COMMERCIAL_BANK"

    # Fintech in SIC 7372 without deposits -> ELIGIBLE_FAST_STANDARD
    res_fintech_7372 = FastApplicabilityGate.evaluate({
        "ticker": "FINTECH_TECH",
        "cik": "0000999996",
        "company_name": "Fintech Software Services Inc",
        "sic": "7372",
    })
    assert res_fintech_7372.result_status == "ELIGIBLE_FAST_STANDARD"

    # Fintech in SIC 7389 without deposits -> ELIGIBLE_FAST_STANDARD
    res_fintech_7389 = FastApplicabilityGate.evaluate({
        "ticker": "PAY_SERVICES",
        "cik": "0000999995",
        "company_name": "Global Payment Processing Co",
        "sic": "7389",
    })
    assert res_fintech_7389.result_status == "ELIGIBLE_FAST_STANDARD"


def test_distress_extractor_winddown_debtor_shell_general_pattern():
    """Verify general debtor wind-down regex (^\\d{8}-[A-Z0-9-]+-\\d+\\b) triggers liquidation block."""
    extractor = SecDistressEvidenceExtractor()

    # Synthetic debtor shell pattern
    res_shell = extractor.extract_distress_ledger(
        cik="0000999994",
        ticker="SHELL_Q",
        legal_entity_name="20230929-DK-BUTTERFLY-1 CORP",
        data_cutoff="2026-09-26",
    )
    sig_rules = [s.rule_triggered for s in res_shell.signals]
    assert "RULE_BLOCK_CONFIRMED_LIQUIDATION" in sig_rules

    # Verify FastDistressGate also evaluates to BLOCKED_LIQUIDATION
    gate_res = FastDistressGate.evaluate({
        "cik": "0000999994",
        "ticker": "SHELL_Q",
        "company_name": "20230929-DK-BUTTERFLY-1 CORP",
    })
    assert gate_res.is_blocked is True
    assert gate_res.result_status == "BLOCKED_LIQUIDATION"

    # Normal operating company name -> no liquidation signal
    res_normal = extractor.extract_distress_ledger(
        cik="0000789019",
        ticker="MSFT",
        legal_entity_name="MICROSOFT CORP",
        data_cutoff="2026-09-26",
    )
    sig_rules_normal = [s.rule_triggered for s in res_normal.signals]
    assert "RULE_BLOCK_CONFIRMED_LIQUIDATION" not in sig_rules_normal


# -----------------------------------------------------------------------------
# 7. Resolution Artifact Integrity
# -----------------------------------------------------------------------------

def test_resolution_artifact_integrity():
    """Verify governance/fast_inc02_company_specific_logic_resolution.json satisfies contract."""
    artifact_path = os.path.join(FEDERALES_DIR, "governance", "fast_inc02_company_specific_logic_resolution.json")
    assert os.path.exists(artifact_path), f"Artifact missing: {artifact_path}"

    with open(artifact_path, "r", encoding="utf-8") as f:
        doc = json.load(f)

    assert doc["resolution_id"] == "FAST-INC-02"
    assert doc["work_package_id"] == "WP-H4R-01"
    assert doc["status"] == "RESOLVED"

    # Verify isolated non-runtime modules are declared
    isolated = doc["isolated_non_runtime_modules"]
    assert "src/engine/auditors/marginal_tax_auditor.py" in isolated
    assert "src/engine/scoring/growth_dimension_methodology_lab.py" in isolated

    # Verify reconciliation statistics
    stats = doc["reconciliation_statistics"]
    assert stats["reference_entities_count"] == 7
    assert stats["cohort_entities_count"] == 50
    assert stats["total_score_deltas_count"] == 1
    assert stats["entities_with_score_delta"] == ["MNST"]
    assert stats["total_gate_deltas_count"] == 0
    assert stats["unexplained_variance_count"] == 0
    assert stats["explained_variance_ratio"] == 1.0

    # Verify reference entities reconciliation
    ref_list = doc["reference_entities_reconciliation"]
    ref_by_ticker = {r["ticker"]: r for r in ref_list}
    for t in ["AAPL", "MNST", "NVDA", "MSFT", "FICO", "MCFT", "FTNT"]:
        assert t in ref_by_ticker
        assert ref_by_ticker[t]["gate_delta"] == "UNCHANGED"

    # MNST has delta +0.01
    assert ref_by_ticker["MNST"]["score_delta"] == 0.01
    assert "CAGR_SPLIT_NORMALIZATION_ATTRIBUTION" in ref_by_ticker["MNST"]["variance_attribution"]

    # MCFT has delta 0.00
    assert ref_by_ticker["MCFT"]["score_delta"] == 0.0
    assert "GENERAL_GUARD_ATTRIBUTION" in ref_by_ticker["MCFT"]["variance_attribution"]
