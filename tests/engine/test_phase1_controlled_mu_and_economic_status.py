import os
import math
import copy
import json
import tempfile
import pytest

from src.engine.contracts.enums import (
    ValuationProfileEnum,
    CalculationStatusEnum,
    ValuationStatusEnum,
    WaccSourceTypeEnum,
    FcfNormalizationStatusEnum,
    ConsensusStatusEnum,
    ReverseDcfStatusEnum,
    IssueSeverityEnum,
)
from src.engine.contracts.valuation_inputs import (
    PriceReference,
    WaccParameters,
    GrowthHypothesis,
    GeneralOperatingValuationData,
    ValuationInput,
)
from src.engine.bundle.loader import load_strategy_bundle
from src.engine.profile_selector import select_valuation_profile
from src.engine.valuation_engine import ValuationEngine
from src.engine.adapters.upstream_adapter import UpstreamValuationAdapter
from src.engine.persistence import ValuationPersistence

@pytest.fixture
def mid_large_bundle():
    bundle_dir = os.path.join(os.path.dirname(__file__), "../../config/strategies/mid_large")
    return load_strategy_bundle(bundle_dir)

@pytest.fixture
def mu_real_row():
    # Exact row values for MU as retrieved upstream
    return {
        "ticker": "MU",
        "current_price": 958.16,
        "market_cap_internal": 1081762609680.0,
        "yf_shares": 1129393151.0,
        "revenue_ttm": 90274000000.0,
        "fcf_ttm": 26172000000.0,
        "ebitda_ttm": 68182000000.0,
        "net_debt": -19273000000.0,
        "diluted_shares_cagr_3y": 0.013042238574457965,
        "operating_margin": 0.582,
        "gross_margin": 0.693,
        "sic": "3674",
        "sic_description": "Semiconductors and related devices",
        "cik": "0000723125",
        "retrieval_datetime": "2026-09-04T08:52:00Z",
        "data_cutoff": "2026-09-04",
        "consensus_rev_growth_next_year": 0.8582,
        "is_valid_for_analysis": True,
    }

# -----------------------------------------------------------------------------
# 1. Separación de calculation_status y valuation_status
# -----------------------------------------------------------------------------
def test_1_status_separation_calculation_vs_valuation():
    assert CalculationStatusEnum.VALID == "VALID"
    assert CalculationStatusEnum.INVALID == "INVALID"
    assert ValuationStatusEnum.VALIDATED == "VALIDATED"
    assert ValuationStatusEnum.PROVISIONAL == "PROVISIONAL"
    assert ValuationStatusEnum.INSUFFICIENT_DATA == "INSUFFICIENT_DATA"
    assert ValuationStatusEnum.INVALID == "INVALID"
    assert ValuationStatusEnum.UNSUPPORTED_PROFILE == "UNSUPPORTED_PROFILE"

# -----------------------------------------------------------------------------
# 2. Pure upstream MU run produces INVALID calculation & INSUFFICIENT_DATA valuation
# -----------------------------------------------------------------------------
def test_2_pure_upstream_mu_run_produces_insufficient_data(mid_large_bundle, mu_real_row):
    adapter = UpstreamValuationAdapter()
    # Sin WACC ni hipótesis manuales
    val_input, audit_report, issues = adapter.adapt(
        mu_real_row,
        mid_large_bundle,
        run_id="run_mu_pure_upstream",
        return_audit=True,
    )
    engine = ValuationEngine(mid_large_bundle)
    res, audit = engine.run(val_input)

    assert res.calculation_status == CalculationStatusEnum.NOT_RUN
    assert res.valuation_status == ValuationStatusEnum.INSUFFICIENT_DATA
    assert res.status == ValuationStatusEnum.INSUFFICIENT_DATA
    assert res.dcf is None
    # WACC ausente genera issue blocking ERR_MISSING_WACC_PARAMETERS
    assert any(i.issue_id == "ERR_MISSING_WACC_PARAMETERS" for i in audit.issues)

# -----------------------------------------------------------------------------
# 3. Controlled MU run produces VALID calculation & PROVISIONAL valuation
# -----------------------------------------------------------------------------
def test_3_controlled_mu_run_produces_valid_and_provisional(mid_large_bundle, mu_real_row):
    # Hipótesis controladas explícitas
    wacc_manual = WaccParameters(
        wacc=0.095,
        cost_of_equity=0.105,
        after_tax_cost_of_debt=0.045,
        risk_free_rate=0.025,
        source="DAMODARAN_SEMICONDUCTORS_2026_CALIBRATION",
        source_type=WaccSourceTypeEnum.MANUAL_CONTROLLED_ASSUMPTION,
        timestamp="2026-09-04T10:00:00Z",
        methodology="Controlled manual assumption based on Damodaran semiconductor industry calibration",
    )
    growth_manual = GrowthHypothesis(
        stage1_rate=0.15,
        stage1_years=3,
        convergence_years=4,
        terminal_growth_rate=0.025,
        growth_source="MANUAL_CONTROLLED_CALIBRATION",
        growth_method="MULTI_STAGE_CONVERGENCE",
        rationale="Semiconductor cycle normalization hypothesis: 15% 3y, converging to 2.5% terminal.",
    )

    adapter = UpstreamValuationAdapter()
    val_input, audit_report, issues = adapter.adapt(
        mu_real_row,
        mid_large_bundle,
        run_id="run_mu_controlled",
        wacc_override=wacc_manual,
        growth_hypothesis_override=growth_manual,
        return_audit=True,
    )

    engine = ValuationEngine(mid_large_bundle)
    res, audit = engine.run(val_input)

    # Estado técnico: VALID
    assert res.calculation_status == CalculationStatusEnum.VALID
    # Estado económico: PROVISIONAL (nunca VALIDATED)
    assert res.valuation_status == ValuationStatusEnum.PROVISIONAL
    assert res.dcf is not None
    # Target price exacto esperado: 513.27 USD
    assert math.isclose(res.dcf.target_price, 513.27, abs_tol=0.10)
    # Reverse DCF exacto esperado: 18.00%
    assert res.reverse_dcf.converged is True
    assert math.isclose(res.reverse_dcf.solution_found, 0.1800, abs_tol=0.001)

# -----------------------------------------------------------------------------
# 4. valuation_rules.json contains no ticker-specific hardcoded values
# -----------------------------------------------------------------------------
def test_4_valuation_rules_contains_no_mu_specific_defaults(mid_large_bundle):
    rules = mid_large_bundle.valuation_rules
    rules_str = json.dumps(rules)

    import re
    # Verificar que no hay ticker MU ni constantes de calibración de MU en las reglas de estrategia
    assert not re.search(r'\bMU\b', rules_str)
    assert "ticker" not in rules
    assert "0.095" not in rules_str # No hardcoded 9.5% WACC
    assert "0.0076" not in rules_str # No hardcoded 0.76% dilution
    assert "0.8582" not in rules_str # No consensus 85.8%
    assert "explicit_growth_hypothesis" not in rules # No global growth trajectory

# -----------------------------------------------------------------------------
# 5. All 7 artifacts are persisted atomically
# -----------------------------------------------------------------------------
def test_5_all_seven_artifacts_persisted_atomically(mid_large_bundle, mu_real_row):
    wacc_manual = WaccParameters(
        wacc=0.095,
        risk_free_rate=0.025,
        source="DAMODARAN_SEMIS",
        source_type=WaccSourceTypeEnum.MANUAL_CONTROLLED_ASSUMPTION,
        timestamp="2026-09-04T10:00:00Z",
        methodology="CAPM manual calibration",
    )
    growth_manual = GrowthHypothesis(
        stage1_rate=0.15,
        stage1_years=3,
        convergence_years=4,
        terminal_growth_rate=0.025,
        growth_source="MANUAL_CONTROLLED",
        growth_method="MULTI_STAGE_CONVERGENCE",
    )

    adapter = UpstreamValuationAdapter()
    val_input, audit_report, issues = adapter.adapt(
        mu_real_row,
        mid_large_bundle,
        run_id="run_test_persist_7",
        wacc_override=wacc_manual,
        growth_hypothesis_override=growth_manual,
        return_audit=True,
    )

    engine = ValuationEngine(mid_large_bundle)
    res, audit = engine.run(val_input)

    with tempfile.TemporaryDirectory() as tmp_dir:
        profile_sel = select_valuation_profile({"sic": mu_real_row["sic"]})
        paths = ValuationPersistence.persist_phase1_run(
            output_base_dir=tmp_dir,
            val_input=val_input,
            profile_sel=profile_sel,
            val_res=res,
            audit_res=audit,
            bundle=mid_large_bundle,
            audit_report=audit_report,
        )

        expected_artifacts = [
            "input_contract",
            "profile_selection",
            "valuation_assumptions",
            "upstream_input_audit",
            "valuation_result",
            "consistency_audit",
            "executable_manifest",
        ]
        assert len(paths) == 7
        for art in expected_artifacts:
            assert art in paths
            assert os.path.exists(paths[art]), f"Artifact {art} was not created"

        # Check content of valuation_assumptions.json
        with open(paths["valuation_assumptions"], "r", encoding="utf-8") as f:
            assump_data = json.load(f)
            assert "observed_data" in assump_data
            assert "derived_data" in assump_data
            assert "strategy_parameters" in assump_data
            assert "manual_parameters" in assump_data
            assert "hypotheses" in assump_data
            assert "calculated_results_summary" in assump_data

        # Check content of upstream_input_audit.json
        with open(paths["upstream_input_audit"], "r", encoding="utf-8") as f:
            audit_data = json.load(f)
            assert audit_data["ticker"] == "MU"
            assert "exact_dates" in audit_data
            assert "scale_and_units" in audit_data
            assert "fcf_margin" in audit_data

# -----------------------------------------------------------------------------
# 6. Cyclical business without normalized FCF base generates PROV_CYCLICAL_FCF_NOT_NORMALIZED
# -----------------------------------------------------------------------------
def test_6_cyclical_business_generates_provisional_issue(mid_large_bundle, mu_real_row):
    adapter = UpstreamValuationAdapter()
    wacc_manual = WaccParameters(wacc=0.095, risk_free_rate=0.025, source="TEST", methodology="CAPM")
    growth_manual = GrowthHypothesis(stage1_rate=0.10, growth_source="TEST", growth_method="MULTI_STAGE_CONVERGENCE")

    val_input, audit_report, issues = adapter.adapt(
        mu_real_row,
        mid_large_bundle,
        run_id="run_cyclical_test",
        wacc_override=wacc_manual,
        growth_hypothesis_override=growth_manual,
        return_audit=True,
    )

    issue_ids = [i.issue_id for i in issues]
    assert "PROV_CYCLICAL_FCF_NOT_NORMALIZED" in issue_ids
    assert val_input.profile_data.fcf_normalization_status == FcfNormalizationStatusEnum.NORMALIZATION_REQUIRED

    engine = ValuationEngine(mid_large_bundle)
    res, audit = engine.run(val_input)
    assert res.valuation_status == ValuationStatusEnum.PROVISIONAL

# -----------------------------------------------------------------------------
# 7. 10-year historical dilution extrapolation generates PROV_HISTORICAL_DILUTION_EXTRAPOLATED
# -----------------------------------------------------------------------------
def test_7_historical_dilution_extrapolation_generates_provisional_issue(mid_large_bundle, mu_real_row):
    adapter = UpstreamValuationAdapter()
    wacc_manual = WaccParameters(wacc=0.095, risk_free_rate=0.025, source="TEST", methodology="CAPM")
    growth_manual = GrowthHypothesis(stage1_rate=0.10, growth_source="TEST", growth_method="MULTI_STAGE_CONVERGENCE")

    val_input, audit_report, issues = adapter.adapt(
        mu_real_row,
        mid_large_bundle,
        run_id="run_dilution_test",
        wacc_override=wacc_manual,
        growth_hypothesis_override=growth_manual,
        return_audit=True,
    )

    issue_ids = [i.issue_id for i in issues]
    assert "PROV_HISTORICAL_DILUTION_EXTRAPOLATED" in issue_ids
    assert val_input.profile_data.dilution_source == "HISTORICAL_EXTRAPOLATION"

# -----------------------------------------------------------------------------
# 8. Support for annual_dilution_path in dilution projection
# -----------------------------------------------------------------------------
def test_8_support_for_annual_dilution_path(mid_large_bundle, mu_real_row):
    wacc_manual = WaccParameters(wacc=0.095, risk_free_rate=0.025, source="TEST", methodology="CAPM")
    growth_manual = GrowthHypothesis(stage1_rate=0.10, growth_source="TEST", growth_method="MULTI_STAGE_CONVERGENCE")

    adapter = UpstreamValuationAdapter()
    val_input, _ = adapter.adapt(
        mu_real_row,
        mid_large_bundle,
        run_id="run_path_test",
        wacc_override=wacc_manual,
        growth_hypothesis_override=growth_manual,
    )

    # Inyectar trayectoria de dilución anual explícita (p.ej. 2% primeros 3 años, luego 0.5% los siguientes 7 años)
    explicit_path = [0.02, 0.02, 0.02, 0.005, 0.005, 0.005, 0.005, 0.005, 0.005, 0.005]
    val_input.profile_data.annual_dilution_path = explicit_path

    engine = ValuationEngine(mid_large_bundle)
    res, audit = engine.run(val_input)

    assert res.dcf is not None
    # Calcular acciones esperadas
    base_shares = val_input.profile_data.shares_diluted_ttm
    expected_shares = base_shares
    for r in explicit_path:
        expected_shares *= (1.0 + r)

    assert math.isclose(res.dcf.shares_projected_at_horizon, expected_shares, rel_tol=1e-4)

# -----------------------------------------------------------------------------
# 9. Reverse DCF explicitly labeled as constant_fcf_growth_equivalent
# -----------------------------------------------------------------------------
def test_9_reverse_dcf_explicitly_labeled_and_held_constants(mid_large_bundle, mu_real_row):
    wacc_manual = WaccParameters(wacc=0.095, risk_free_rate=0.025, source="TEST", methodology="CAPM")
    growth_manual = GrowthHypothesis(stage1_rate=0.15, growth_source="TEST", growth_method="MULTI_STAGE_CONVERGENCE")

    adapter = UpstreamValuationAdapter()
    val_input, _ = adapter.adapt(
        mu_real_row,
        mid_large_bundle,
        run_id="run_rev_dcf_label_test",
        wacc_override=wacc_manual,
        growth_hypothesis_override=growth_manual,
    )

    engine = ValuationEngine(mid_large_bundle)
    res, audit = engine.run(val_input)

    assert res.reverse_dcf is not None
    assert res.reverse_dcf.metric_description == "constant_fcf_growth_equivalent"
    assert "wacc" in res.reverse_dcf.held_constant_variables
    assert "terminal_growth" in res.reverse_dcf.held_constant_variables
    assert "fcf_base" in res.reverse_dcf.held_constant_variables
    assert "shares_projected" in res.reverse_dcf.held_constant_variables
    assert "net_debt" in res.reverse_dcf.held_constant_variables
    assert "fcf_margin" in res.reverse_dcf.held_constant_variables
    assert res.reverse_dcf.held_constant_variables["wacc"] == 0.095

# -----------------------------------------------------------------------------
# 10. Upstream audit checks exact dates, scale, split, CIK, coherence, margins
# -----------------------------------------------------------------------------
def test_10_upstream_audit_report_full_checks(mid_large_bundle, mu_real_row):
    adapter = UpstreamValuationAdapter()
    wacc_manual = WaccParameters(wacc=0.095, risk_free_rate=0.025, source="TEST", methodology="CAPM")
    growth_manual = GrowthHypothesis(stage1_rate=0.15, growth_source="TEST", growth_method="MULTI_STAGE_CONVERGENCE")

    val_input, audit_report, issues = adapter.adapt(
        mu_real_row,
        mid_large_bundle,
        run_id="run_audit_test",
        wacc_override=wacc_manual,
        growth_hypothesis_override=growth_manual,
        return_audit=True,
    )

    assert audit_report is not None
    assert audit_report.ticker == "MU"
    assert audit_report.cik == "0000723125"
    assert audit_report.ticker_cik_matched is True
    assert audit_report.split_adjusted is True
    assert "market_data_retrieval_datetime" in audit_report.exact_dates
    assert audit_report.exact_dates["market_data_retrieval_datetime"] == "2026-09-04T08:52:00Z"
    assert audit_report.currency == "USD"
    assert "revenue_ttm" in audit_report.scale_and_units
    assert len(audit_report.audit_findings) > 0

# -----------------------------------------------------------------------------
# 11. Falta de WACC produce NOT_RUN + INSUFFICIENT_DATA (ERR_MISSING_WACC_PARAMETERS)
# -----------------------------------------------------------------------------
def test_11_missing_wacc_produces_not_run_and_insufficient_data(mid_large_bundle, mu_real_row):
    adapter = UpstreamValuationAdapter()
    val_input, _ = adapter.adapt(mu_real_row, mid_large_bundle, run_id="run_missing_wacc_11")
    
    engine = ValuationEngine(mid_large_bundle)
    res, audit = engine.run(val_input)

    assert res.calculation_status == CalculationStatusEnum.NOT_RUN
    assert res.valuation_status == ValuationStatusEnum.INSUFFICIENT_DATA
    assert res.dcf is None
    assert any(i.issue_id == "ERR_MISSING_WACC_PARAMETERS" for i in audit.issues)

# -----------------------------------------------------------------------------
# 12. Perfil no soportado produce NOT_RUN + UNSUPPORTED_PROFILE
# -----------------------------------------------------------------------------
def test_12_unsupported_profile_produces_not_run_and_unsupported_profile(mid_large_bundle, mu_real_row):
    from src.engine.contracts.valuation_inputs import BankValuationData
    
    adapter = UpstreamValuationAdapter()
    wacc_manual = WaccParameters(wacc=0.095, risk_free_rate=0.025, source="TEST", methodology="CAPM")
    growth_manual = GrowthHypothesis(stage1_rate=0.15, growth_source="TEST", growth_method="MULTI_STAGE_CONVERGENCE")

    val_input, _ = adapter.adapt(
        mu_real_row,
        mid_large_bundle,
        run_id="run_bank_12",
        wacc_override=wacc_manual,
        growth_hypothesis_override=growth_manual,
    )
    val_input.valuation_profile = ValuationProfileEnum.BANK
    val_input.profile_data = BankValuationData(
        valuation_profile=ValuationProfileEnum.BANK,
        tangible_book_value=5000.0,
        shares_diluted_ttm=100.0,
    )

    engine = ValuationEngine(mid_large_bundle)
    res, audit = engine.run(val_input)

    assert res.calculation_status == CalculationStatusEnum.NOT_RUN
    assert res.valuation_status == ValuationStatusEnum.UNSUPPORTED_PROFILE
    assert not hasattr(res, "dcf") or res.dcf is None
    assert any(i.issue_id == "ERR_UNSUPPORTED_PROFILE_PHASE_1" for i in audit.issues)

# -----------------------------------------------------------------------------
# 13. DCF ejecutado con terminal_growth >= WACC produce INVALID + INVALID
# -----------------------------------------------------------------------------
def test_13_terminal_growth_ge_wacc_produces_invalid_and_invalid(mid_large_bundle, mu_real_row):
    # WACC = 0.020, Terminal Growth = 0.025 -> Spread negativo (-0.005 < 0.015)
    wacc_invalid = WaccParameters(
        wacc=0.020,
        cost_of_equity=0.030,
        risk_free_rate=0.025,
        source="TEST_INVALID_SPREAD",
        methodology="CAPM",
    )
    growth_manual = GrowthHypothesis(
        stage1_rate=0.10,
        stage1_years=3,
        convergence_years=4,
        terminal_growth_rate=0.025,
        growth_source="TEST",
        growth_method="MULTI_STAGE_CONVERGENCE",
    )

    adapter = UpstreamValuationAdapter()
    val_input, _ = adapter.adapt(
        mu_real_row,
        mid_large_bundle,
        run_id="run_invalid_spread_13",
        wacc_override=wacc_invalid,
        growth_hypothesis_override=growth_manual,
    )

    engine = ValuationEngine(mid_large_bundle)
    res, audit = engine.run(val_input)

    assert res.calculation_status == CalculationStatusEnum.INVALID
    assert res.valuation_status == ValuationStatusEnum.INVALID
    assert any(i.issue_id == "ERR_WACC_TERMINAL_GROWTH_SPREAD_VIOLATION" for i in audit.issues)

# -----------------------------------------------------------------------------
# 14. DCF consistente con hipótesis no verificadas produce VALID + PROVISIONAL
# -----------------------------------------------------------------------------
def test_14_consistent_dcf_with_unverified_hypotheses_produces_valid_and_provisional(mid_large_bundle, mu_real_row):
    wacc_manual = WaccParameters(
        wacc=0.095,
        risk_free_rate=0.025,
        source="MANUAL_CALIBRATION",
        source_type=WaccSourceTypeEnum.MANUAL_CONTROLLED_ASSUMPTION,
        methodology="Manual calibration",
    )
    growth_manual = GrowthHypothesis(
        stage1_rate=0.15,
        stage1_years=3,
        convergence_years=4,
        terminal_growth_rate=0.025,
        growth_source="MANUAL_CONTROLLED_CALIBRATION",
        growth_method="MULTI_STAGE_CONVERGENCE",
    )

    adapter = UpstreamValuationAdapter()
    val_input, _ = adapter.adapt(
        mu_real_row,
        mid_large_bundle,
        run_id="run_prov_14",
        wacc_override=wacc_manual,
        growth_hypothesis_override=growth_manual,
    )

    engine = ValuationEngine(mid_large_bundle)
    res, audit = engine.run(val_input)

    assert res.calculation_status == CalculationStatusEnum.VALID
    assert res.valuation_status == ValuationStatusEnum.PROVISIONAL
    assert res.dcf is not None
    assert res.reverse_dcf.converged is True

# -----------------------------------------------------------------------------
# 15. DCF matemático y económico completamente validado produce VALID + VALIDATED
# -----------------------------------------------------------------------------
def test_15_fully_verified_economic_dcf_produces_valid_and_validated(mid_large_bundle):
    # Fila de empresa de alta calidad, no cíclica, con datos completamente verificados
    verified_row = {
        "ticker": "HIGH_QUALITY_CORP",
        "current_price": 100.0,
        "market_cap_internal": 10000.0,
        "yf_shares": 100.0,
        "revenue_ttm": 5000.0,
        "fcf_ttm": 500.0,
        "ebitda_ttm": 1200.0,
        "net_debt": 200.0,
        "diluted_shares_cagr_3y": 0.0, # Sin dilución
        "operating_margin": 0.24,
        "gross_margin": 0.45,
        "sic": "7372", # Software empaquetado (no cíclico)
        "sic_description": "Prepackaged Software",
        "cik": "0001000000",
        "retrieval_datetime": "2026-09-04T10:00:00Z",
        "data_cutoff": "2026-09-04",
        "is_valid_for_analysis": True,
    }

    wacc_verified = WaccParameters(
        wacc=0.085,
        cost_of_equity=0.095,
        after_tax_cost_of_debt=0.040,
        risk_free_rate=0.020,
        source="DAMODARAN_SOFTWARE_SERIES_2026",
        source_type=WaccSourceTypeEnum.EXTERNAL_VERIFIED,
        timestamp="2026-09-04T10:00:00Z",
        methodology="Official CAPM verified with Bloomberg-SEC audited series",
    )
    growth_verified = GrowthHypothesis(
        stage1_rate=0.08,
        stage1_years=3,
        convergence_years=4,
        terminal_growth_rate=0.020,
        growth_source="EXTERNAL_VERIFIED_SERIES",
        growth_method="MULTI_STAGE_CONVERGENCE",
        rationale="Consensus guidance verified with SEC 10-K management commentary",
    )

    adapter = UpstreamValuationAdapter()
    val_input, _ = adapter.adapt(
        verified_row,
        mid_large_bundle,
        run_id="run_validated_15",
        wacc_override=wacc_verified,
        growth_hypothesis_override=growth_verified,
    )
    # Marcar FCF como normalizado y dilución cero
    val_input.profile_data.fcf_normalization_status = FcfNormalizationStatusEnum.NORMALIZED_AVAILABLE
    val_input.profile_data.dilution_source = "ZERO_DILUTION"
    val_input.profile_data.dilution_confidence = "HIGH"

    engine = ValuationEngine(mid_large_bundle)
    res, audit = engine.run(val_input)

    assert res.calculation_status == CalculationStatusEnum.VALID
    assert res.valuation_status == ValuationStatusEnum.VALIDATED
    assert res.status == ValuationStatusEnum.VALIDATED
    assert res.dcf is not None
    assert res.reverse_dcf.converged is True
    assert audit.is_valid is True
    assert audit.has_blocking is False

