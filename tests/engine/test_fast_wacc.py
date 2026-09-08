"""Essential tests for Fast WACC Layer v1 (Block 2).

Tests strictly cover:
1. Correct Cost of Equity formula (CAPM: Rf + Beta * ERP).
2. Correct after-tax Cost of Debt formula (pre_tax * (1 - tax_rate)).
3. Correct WACC formula (We * Ke + Wd * Kd_after_tax).
4. Capital weights sum to 1.0.
5. Missing beta blocks Cost of Equity and WACC.
6. Missing ERP blocks Cost of Equity and WACC.
7. Missing Risk-Free Rate blocks Cost of Equity and WACC.
8. Missing total debt does not convert to zero (MCFT INSUFFICIENT_DATA).
9. Explicitly zero debt allows 100% equity weighting and WACC = Cost of Equity.
10. Positive debt without tax rate blocks WACC (INSUFFICIENT_DATA).
11. Explicitly zero debt without tax rate allows WACC calculation.
12. Book debt proxy produces PROVISIONAL status.
13. Reported effective tax rate produces at most PROVISIONAL status.
14. Inputs out of plausibility range produce INVALID.
15. Invalid artifact hash raises or produces error.
16. Zero ticker-specific logic in loader or adapter.
17. No historical WACC implemented.
18. No DCF execution or imports.
19. No projections or terminal value created.
20. Closed historical phases and runs remain intact.
21. Generated run artifacts consistency and canonical hash verification.
"""

import os
import ast
import json
import pytest
from datetime import datetime, timezone

from src.engine.contracts.fast_wacc import (
    FastWaccAssessment,
    FastCostOfEquity,
    FastCostOfDebt,
    FastCapitalWeights,
    FastWaccReport,
    FastWaccPolicyV1,
    FastWaccManifest,
    FastWaccStatusEnum,
    CostOfDebtMethodEnum,
    MarginalTaxRateMethodEnum,
    CapitalWeightingBasisEnum,
)
from src.engine.contracts.fast_valuation_foundation import (
    CapitalItemDetail,
    CapitalItemAvailabilityStatusEnum,
)
from src.engine.loaders.fast_wacc_loader import FastWaccLoader, FastWaccEntityInput
from src.engine.adapters.fast_wacc_adapter import FastWaccAdapter

BASE_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))


@pytest.fixture
def policy() -> FastWaccPolicyV1:
    policy_path = os.path.join(BASE_DIR, "config", "policies", "fast_wacc_v1.json")
    with open(policy_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FastWaccPolicyV1(**data)


@pytest.fixture
def manifest() -> FastWaccManifest:
    manifest_path = os.path.join(BASE_DIR, "data", "manifests", "fast_wacc_v1_manifest.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FastWaccManifest(**data)


@pytest.fixture
def loader(policy, manifest) -> FastWaccLoader:
    return FastWaccLoader(
        BASE_DIR,
        policy,
        manifest.macro_reference,
        manifest.macro_filesystem_sha256,
        manifest.macro_canonical_hash,
        manifest.market_reference,
        manifest.market_filesystem_sha256,
        manifest.market_canonical_hash,
    )


@pytest.fixture
def adapter(policy) -> FastWaccAdapter:
    return FastWaccAdapter(policy)


# --------------------------------------------------------------------
# 1. Correct Cost of Equity formula
# --------------------------------------------------------------------
def test_cost_of_equity_formula(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)
    assessment = adapter.adapt_entity(e_input)

    expected_ke = e_input.risk_free_rate + e_input.levered_beta * e_input.equity_risk_premium
    assert assessment.cost_of_equity == pytest.approx(expected_ke, rel=1e-6)
    assert assessment.cost_of_equity == pytest.approx(0.045 + 1.20 * 0.0442, rel=1e-6)
    assert assessment.cost_of_equity == pytest.approx(0.09804, rel=1e-6)


# --------------------------------------------------------------------
# 2. Correct after-tax Cost of Debt formula
# --------------------------------------------------------------------
def test_after_tax_cost_of_debt_formula(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)
    assessment = adapter.adapt_entity(e_input)

    expected_pre_tax = e_input.interest_expense / assessment.capital_weights_details.market_value_of_debt
    expected_tax_rate = e_input.income_tax_expense / e_input.pretax_income
    expected_after_tax = expected_pre_tax * (1.0 - expected_tax_rate)

    assert assessment.pre_tax_cost_of_debt == pytest.approx(expected_pre_tax, rel=1e-6)
    assert assessment.marginal_tax_rate == pytest.approx(expected_tax_rate, rel=1e-6)
    assert assessment.after_tax_cost_of_debt == pytest.approx(expected_after_tax, rel=1e-6)


# --------------------------------------------------------------------
# 3. Correct WACC formula
# --------------------------------------------------------------------
def test_wacc_formula(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)
    assessment = adapter.adapt_entity(e_input)

    expected_wacc = (
        assessment.equity_weight * assessment.cost_of_equity
        + assessment.debt_weight * assessment.after_tax_cost_of_debt
    )
    assert assessment.wacc == pytest.approx(expected_wacc, rel=1e-6)
    assert assessment.wacc == pytest.approx(0.097507, rel=1e-4)


# --------------------------------------------------------------------
# 4. Capital weights sum to 1.0
# --------------------------------------------------------------------
def test_capital_weights_sum_to_one(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)
    assessment = adapter.adapt_entity(e_input)

    assert assessment.equity_weight is not None
    assert assessment.debt_weight is not None
    assert abs(assessment.equity_weight + assessment.debt_weight - 1.0) <= 1e-12


# --------------------------------------------------------------------
# 5. Missing beta blocks Cost of Equity and WACC
# --------------------------------------------------------------------
def test_missing_beta_blocks_wacc(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)
    e_input_no_beta = e_input.model_copy(update={"levered_beta": None})

    assessment = adapter.adapt_entity(e_input_no_beta)
    assert assessment.cost_of_equity is None
    assert assessment.wacc is None
    assert assessment.wacc_status == FastWaccStatusEnum.INSUFFICIENT_DATA
    assert "MISSING_LEVERED_BETA" in assessment.blocking_reasons


# --------------------------------------------------------------------
# 6. Missing ERP blocks Cost of Equity and WACC
# --------------------------------------------------------------------
def test_missing_erp_blocks_wacc(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)
    e_input_no_erp = e_input.model_copy(update={"equity_risk_premium": None})

    assessment = adapter.adapt_entity(e_input_no_erp)
    assert assessment.cost_of_equity is None
    assert assessment.wacc is None
    assert assessment.wacc_status == FastWaccStatusEnum.INSUFFICIENT_DATA
    assert "MISSING_EQUITY_RISK_PREMIUM" in assessment.blocking_reasons


# --------------------------------------------------------------------
# 7. Missing Risk-Free Rate blocks Cost of Equity and WACC
# --------------------------------------------------------------------
def test_missing_risk_free_rate_blocks_wacc(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)
    e_input_no_rf = e_input.model_copy(update={"risk_free_rate": None})

    assessment = adapter.adapt_entity(e_input_no_rf)
    assert assessment.cost_of_equity is None
    assert assessment.wacc is None
    assert assessment.wacc_status == FastWaccStatusEnum.INSUFFICIENT_DATA
    assert "MISSING_RISK_FREE_RATE" in assessment.blocking_reasons


# --------------------------------------------------------------------
# 8. Missing total debt does not convert to zero
# --------------------------------------------------------------------
def test_missing_total_debt_does_not_convert_to_zero(manifest, loader, adapter):
    mcft_ent = next(e for e in manifest.entities if e.ticker == "MCFT")
    e_input = loader.load_and_validate_entity(mcft_ent)

    assert e_input.capital_structure.total_debt.value is None
    assert e_input.capital_structure.total_debt.availability_status == CapitalItemAvailabilityStatusEnum.MISSING

    assessment = adapter.adapt_entity(e_input)
    assert assessment.market_value_of_debt is None
    assert assessment.wacc is None
    assert assessment.wacc_status == FastWaccStatusEnum.INSUFFICIENT_DATA
    assert "MISSING_TOTAL_DEBT" in assessment.blocking_reasons
    assert "MISSING_TOTAL_DEBT_FOR_WEIGHTING" in assessment.blocking_reasons


# --------------------------------------------------------------------
# 9. Explicitly zero debt allows 100% equity weighting and WACC = Cost of Equity
# --------------------------------------------------------------------
def test_explicit_zero_debt_allows_hundred_percent_equity(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)

    # Modify capital structure to have explicit zero debt
    zero_debt_item = CapitalItemDetail(
        item_name="total_debt",
        value=0.0,
        availability_status=CapitalItemAvailabilityStatusEnum.AVAILABLE_VERIFIED,
        notes="Zero debt test case",
    )
    cap_zero_debt = e_input.capital_structure.model_copy(update={"total_debt": zero_debt_item})
    e_input_zero_debt = e_input.model_copy(update={"capital_structure": cap_zero_debt})

    assessment = adapter.adapt_entity(e_input_zero_debt)
    assert assessment.equity_weight == 1.0
    assert assessment.debt_weight == 0.0
    assert assessment.pre_tax_cost_of_debt == 0.0
    assert assessment.after_tax_cost_of_debt == 0.0
    assert assessment.wacc == pytest.approx(assessment.cost_of_equity, rel=1e-6)


# --------------------------------------------------------------------
# 10. Positive debt without tax rate blocks WACC
# --------------------------------------------------------------------
def test_positive_debt_without_tax_rate_blocks_wacc(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)
    e_input_no_tax = e_input.model_copy(update={"income_tax_expense": None})

    assessment = adapter.adapt_entity(e_input_no_tax)
    assert assessment.after_tax_cost_of_debt is None
    assert assessment.wacc is None
    assert assessment.wacc_status == FastWaccStatusEnum.INSUFFICIENT_DATA
    assert "MISSING_OR_INVALID_REPORTED_TAX_RATE" in assessment.blocking_reasons


# --------------------------------------------------------------------
# 11. Explicitly zero debt without tax rate allows WACC calculation
# --------------------------------------------------------------------
def test_zero_debt_without_tax_rate_allows_wacc(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)

    zero_debt_item = CapitalItemDetail(
        item_name="total_debt",
        value=0.0,
        availability_status=CapitalItemAvailabilityStatusEnum.AVAILABLE_VERIFIED,
    )
    cap_zero_debt = e_input.capital_structure.model_copy(update={"total_debt": zero_debt_item})
    e_input_zero_no_tax = e_input.model_copy(update={
        "capital_structure": cap_zero_debt,
        "income_tax_expense": None,
        "pretax_income": None,
    })

    assessment = adapter.adapt_entity(e_input_zero_no_tax)
    assert assessment.equity_weight == 1.0
    assert assessment.debt_weight == 0.0
    assert assessment.wacc == pytest.approx(assessment.cost_of_equity, rel=1e-6)
    assert assessment.wacc_status in [FastWaccStatusEnum.VALID, FastWaccStatusEnum.PROVISIONAL]


# --------------------------------------------------------------------
# 12. Book debt proxy produces PROVISIONAL
# --------------------------------------------------------------------
def test_book_debt_proxy_produces_provisional(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)
    assessment = adapter.adapt_entity(e_input)

    assert assessment.weighting_basis == CapitalWeightingBasisEnum.BOOK_DEBT_PROXY
    assert assessment.capital_weights_details.status == FastWaccStatusEnum.PROVISIONAL
    assert assessment.wacc_status == FastWaccStatusEnum.PROVISIONAL


# --------------------------------------------------------------------
# 13. Reported effective tax rate produces at most PROVISIONAL
# --------------------------------------------------------------------
def test_reported_effective_tax_rate_produces_provisional(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)
    assessment = adapter.adapt_entity(e_input)

    assert assessment.cost_of_debt_details.tax_method == MarginalTaxRateMethodEnum.REPORTED_EFFECTIVE_PROVISIONAL
    assert assessment.wacc_status != FastWaccStatusEnum.VALID


# --------------------------------------------------------------------
# 14. Inputs out of plausibility range produce INVALID
# --------------------------------------------------------------------
def test_out_of_range_inputs_produce_invalid(manifest, loader, adapter):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    e_input = loader.load_and_validate_entity(msft_ent)

    # Extreme beta > 5.0
    e_input_extreme_beta = e_input.model_copy(update={"levered_beta": 6.5})
    assessment = adapter.adapt_entity(e_input_extreme_beta)
    assert assessment.wacc_status == FastWaccStatusEnum.INVALID
    assert assessment.wacc is None


# --------------------------------------------------------------------
# 15. Invalid artifact hash produces error
# --------------------------------------------------------------------
def test_invalid_artifact_hash_produces_error(manifest, loader):
    msft_ent = next(e for e in manifest.entities if e.ticker == "MSFT")
    tampered_ent = msft_ent.model_copy(
        update={"fast_valuation_base_filesystem_sha256": "0000000000000000000000000000000000000000000000000000000000000000"}
    )
    with pytest.raises(ValueError, match="Fast valuation base filesystem hash mismatch"):
        loader.load_and_validate_entity(tampered_ent)


# --------------------------------------------------------------------
# 16. Zero ticker-specific logic
# --------------------------------------------------------------------
def test_no_ticker_specific_logic():
    for rel_path in [
        os.path.join("src", "engine", "adapters", "fast_wacc_adapter.py"),
        os.path.join("src", "engine", "loaders", "fast_wacc_loader.py"),
    ]:
        full_path = os.path.join(BASE_DIR, rel_path)
        with open(full_path, "r", encoding="utf-8") as f:
            source = f.read()

        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare):
                for comp in node.comparators:
                    if isinstance(comp, ast.Constant) and comp.value in ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX"]:
                        pytest.fail(f"Ticker-specific comparison found in {rel_path}: {comp.value}")


# --------------------------------------------------------------------
# 17. No historical WACC implemented
# --------------------------------------------------------------------
def test_no_historical_wacc():
    wacc_file = os.path.join(BASE_DIR, "src", "engine", "contracts", "fast_wacc.py")
    with open(wacc_file, "r", encoding="utf-8") as f:
        content = f.read()
    assert "historical_wacc" not in content.lower()


# --------------------------------------------------------------------
# 18. No DCF execution or imports
# --------------------------------------------------------------------
def test_no_dcf_imports_or_execution():
    for rel_path in [
        os.path.join("src", "engine", "contracts", "fast_wacc.py"),
        os.path.join("src", "engine", "adapters", "fast_wacc_adapter.py"),
        os.path.join("src", "engine", "loaders", "fast_wacc_loader.py"),
        os.path.join("scripts", "run_fast_wacc_v1.py"),
    ]:
        full_path = os.path.join(BASE_DIR, rel_path)
        with open(full_path, "r", encoding="utf-8") as f:
            source = f.read()

        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                mod_name = getattr(node, "module", "") or ""
                assert "dcf" not in mod_name.lower(), f"DCF import found in {rel_path}: {mod_name}"


# --------------------------------------------------------------------
# 19. No projections or terminal value created
# --------------------------------------------------------------------
def test_no_projections_created(manifest, loader, adapter):
    for ent in manifest.entities:
        e_input = loader.load_and_validate_entity(ent)
        assessment = adapter.adapt_entity(e_input)
        assert not hasattr(assessment, "terminal_value")
        assert not hasattr(assessment, "projected_cash_flows")


# --------------------------------------------------------------------
# 20. Closed historical phases and runs remain intact
# --------------------------------------------------------------------
def test_closed_historical_phases_remain_intact():
    p1_report = os.path.join(
        BASE_DIR,
        "data",
        "runs",
        "run_20260908_fast_valuation_foundation_v1",
        "fast_valuation_foundation_report.json",
    )
    assert os.path.exists(p1_report)


# --------------------------------------------------------------------
# 21. Generated run artifacts consistency and canonical hash verification
# --------------------------------------------------------------------
def test_generated_run_artifacts_consistency():
    run_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260908_fast_wacc_v1")
    report_path = os.path.join(run_dir, "fast_wacc_report.json")
    assert os.path.exists(report_path)

    with open(report_path, "r", encoding="utf-8") as f:
        report_data = json.load(f)

    report = FastWaccReport(**report_data)
    assert report.verify_content_hash()
    assert report.entities_evaluated_count == 2
    assert report.provisional_wacc_count == 1
    assert report.insufficient_data_wacc_count == 1
    assert report.valuation_authorization_status == "NOT_AUTHORIZED"
    assert report.dcf_connection_status == "NOT_IMPLEMENTED"

    for ticker in ["MSFT", "MCFT"]:
        assessment_path = os.path.join(run_dir, ticker, "fast_wacc_assessment.json")
        assert os.path.exists(assessment_path)

        with open(assessment_path, "r", encoding="utf-8") as f:
            assessment = FastWaccAssessment(**json.load(f))

        assert assessment.verify_content_hash()
        assert assessment.valuation_authorization_status == "NOT_AUTHORIZED"
        assert assessment.dcf_connection_status == "NOT_IMPLEMENTED"
