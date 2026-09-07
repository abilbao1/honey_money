import os
import ast
import json
import hashlib
from datetime import date
import pytest
import statistics

from src.engine.contracts.productive_fcff_normalization import (
    ProductiveFcffNormalization,
    ProductiveFcffNormalizationPolicy,
    ProductiveFcffNormalizationReport,
    ProductiveNormalizationValidatedInput,
    NormalizationRoleEnum,
    NormalizationMethodEnum,
    MethodologicalEligibilityEnum,
    RoleAssignmentStatusEnum,
    HistoricalFcffProductionStatusEnum,
    ConfidenceEnum,
    QualityFlagEnum,
    ObservationExclusionReasonEnum,
    HistoricalFcffObservationUsed,
    HistoricalFcffObservationExcluded,
    NormalizationRoleAssessment,
)
from src.engine.contracts.historical_fcff import (
    HistoricalFcffSeries,
    HistoricalFcffYear,
    ProductionFcffStatusEnum,
    FcffConfidenceEnum,
    FcffMethodEnum,
    ProductionTaxRateSourceEnum,
)
from src.engine.contracts.fcff_normalization_assessment import FcffNormalizationMethodAssessment
from src.engine.loaders.productive_normalization_input_loader import ProductiveNormalizationInputLoader
from src.engine.auditors.productive_fcff_normalizer import ProductiveFcffNormalizer
from src.engine.security_master import SecurityMaster

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RUN_ID = "run_20260904_productive_fcff_normalization_v1_corrected"
REPORT_PATH = os.path.join(BASE_DIR, "data", "runs", RUN_ID, "productive_fcff_normalization_report.json")
POLICY_PATH = os.path.join(BASE_DIR, "config", "policies", "productive_fcff_normalization_v1.json")
MANIFEST_PATH = os.path.join(BASE_DIR, "data", "manifests", "productive_fcff_normalization_v1_manifest.json")
P2C_DIR = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified")
P3A_DIR = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase3a_normalization_final")


@pytest.fixture(scope="module")
def report():
    assert os.path.exists(REPORT_PATH), f"Report not found at {REPORT_PATH}."
    with open(REPORT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return ProductiveFcffNormalizationReport(**data)


@pytest.fixture(scope="module")
def policy():
    assert os.path.exists(POLICY_PATH), f"Policy not found at {POLICY_PATH}."
    with open(POLICY_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    pol = ProductiveFcffNormalizationPolicy(**data)
    assert pol.verify_content_hash()
    return pol


@pytest.fixture(scope="module")
def loader():
    return ProductiveNormalizationInputLoader(base_dir=BASE_DIR)


@pytest.fixture(scope="module")
def normalizer(policy):
    return ProductiveFcffNormalizer(policy=policy)


# -----------------------------------------------------------------------------
# 1. AST: No ticker comparisons in normalizer
# -----------------------------------------------------------------------------
def test_1_ast_no_ticker_comparisons_in_normalizer():
    normalizer_path = os.path.join(BASE_DIR, "src", "engine", "auditors", "productive_fcff_normalizer.py")
    with open(normalizer_path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read())

    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            # Check left operand
            if isinstance(node.left, ast.Name) and "ticker" in node.left.id.lower():
                for comp in node.comparators:
                    if isinstance(comp, (ast.Constant, ast.Set, ast.List, ast.Tuple)):
                        pytest.fail(f"Prohibited ticker comparison found in normalizer: {ast.dump(node)}")
            # Check comparators
            for comp in node.comparators:
                if isinstance(comp, ast.Name) and "ticker" in comp.id.lower():
                    if isinstance(node.left, (ast.Constant, ast.Set, ast.List, ast.Tuple)):
                        pytest.fail(f"Prohibited ticker comparison found in normalizer: {ast.dump(node)}")


# -----------------------------------------------------------------------------
# 2. AST: No ticker comparisons in loader, runner, or policy contract
# -----------------------------------------------------------------------------
def test_2_ast_no_ticker_comparisons_in_loader_runner_policy():
    target_files = [
        os.path.join(BASE_DIR, "src", "engine", "loaders", "productive_normalization_input_loader.py"),
        os.path.join(BASE_DIR, "scripts", "run_productive_fcff_normalization_v1.py"),
        os.path.join(BASE_DIR, "src", "engine", "contracts", "productive_fcff_normalization.py"),
    ]
    for fpath in target_files:
        with open(fpath, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare):
                for comp in node.comparators:
                    if isinstance(comp, ast.Constant) and comp.value in {"MU", "AVGO", "NVDA", "REPX", "MSFT", "MCFT"}:
                        pytest.fail(f"Hardcoded ticker literal comparison found in {fpath}: {ast.dump(node)}")


# -----------------------------------------------------------------------------
# 3. Invariance: Two different identities with identical data produce same result
# -----------------------------------------------------------------------------
def test_3_invariance_two_identities_with_same_data_produce_same_result(loader, normalizer, policy):
    # Load MSFT validated input
    p2c_path = os.path.join(P2C_DIR, "MSFT", "historical_fcff_series.json")
    p3a_path = os.path.join(P3A_DIR, "MSFT", "fcff_normalization_assessment.json")
    v_in = loader.load_and_validate(
        ticker="MSFT",
        cik="0000789019",
        p2c_path=p2c_path,
        p3a_path=p3a_path,
        policy=policy,
        source_phase2c_run_id="run_20260904_phase2c_verified",
        source_phase3a_run_id="run_20260904_phase3a_normalization_final",
    )
    res_1 = normalizer.normalize(v_in)

    # Create synthetic clone with synthetic ticker 'SYNTH'
    v_in_clone = v_in.model_copy(update={"ticker": "SYNTH", "cik": "0009999999", "legal_name": "Synthetic Corp"})
    res_2 = normalizer.normalize(v_in_clone)

    assert res_1.methodological_eligibility == res_2.methodological_eligibility
    assert res_1.normalization_role == res_2.normalization_role
    assert res_1.productive_normalized_fcff == pytest.approx(res_2.productive_normalized_fcff)
    assert len(res_1.observations_used) == len(res_2.observations_used)


# -----------------------------------------------------------------------------
# 4. Synthetic valid stable entity is eligible
# -----------------------------------------------------------------------------
def test_4_synthetic_valid_stable_entity_eligible(normalizer, policy):
    # Construct a synthetic validated input
    years = []
    for yr in range(2021, 2026):
        years.append(
            HistoricalFcffYear(
                fiscal_year=yr,
                period_start=date(yr - 1, 7, 1),
                period_end=date(yr, 6, 30),
                fcff_method=FcffMethodEnum.ACCRUAL_INTEREST_ADJUSTED,
                production_status=ProductionFcffStatusEnum.CALCULATED,
                operating_cash_flow=1000.0,
                eligible_interest_expense=100.0,
                interest_adjustment=80.0,
                applied_tax_rate=0.20,
                tax_rate_source=ProductionTaxRateSourceEnum.REPORTED_EFFECTIVE_TAX_RATE,
                capex=200.0,
                historical_fcff=880.0,
                confidence=FcffConfidenceEnum.HIGH,
                interest_semantics_status="INTEREST_EXPENSE_RECONCILED",
                debt_and_interest_status="DEBT_PRESENT_INTEREST_REPORTED",
                capitalized_interest_risk="LOW_RISK",
                component_lineage={
                    "operating_cash_flow_observation_id": f"cfo:{yr}",
                    "capex_observation_id": f"capex:{yr}",
                    "interest_expense_observation_id": f"interest_expense:{yr}",
                    "pretax_income_observation_id": f"pretax_income:{yr}",
                    "income_tax_expense_observation_id": f"income_tax_expense:{yr}",
                },
                upstream_artifact_hash="abc" * 21 + "a",
                methodology_version="1.0.0",
                quality_flags=[],
                blocking_reasons=[],
            )
        )
    p2c = HistoricalFcffSeries(
        ticker="STBL",
        cik="0001111111",
        upstream_run_id="up1",
        upstream_artifact_reference="ref1",
        upstream_artifact_hash="abc" * 21 + "a",
        methodology_version="1.0.0",
        policy_version="1.0.0",
        policy_hash="pol1",
        years=years,
        calculated_years=list(range(2021, 2026)),
        non_calculated_years=[],
        non_comparable_years=[],
        series_status="AVAILABLE",
        series_confidence="HIGH",
        generated_at="2026-09-04T00:00:00Z",
    )
    with open(os.path.join(P3A_DIR, "MSFT", "fcff_normalization_assessment.json"), "r") as f:
        p3a_dict = json.load(f)
    p3a_dict["ticker"] = "STBL"
    p3a_dict["cik"] = "0001111111"
    p3a = FcffNormalizationMethodAssessment(**p3a_dict)

    v_in = ProductiveNormalizationValidatedInput(
        ticker="STBL",
        cik="0001111111",
        legal_name="Stable Corp",
        currency="USD",
        p2c_series=p2c,
        p2c_artifact_reference="ref",
        p2c_artifact_physical_hash="a" * 64,
        p2c_canonical_hash="b" * 64,
        p3a_assessment=p3a,
        p3a_assessment_reference="ref_p3a",
        p3a_assessment_physical_hash="c" * 64,
        p3a_canonical_hash="d" * 64,
        source_phase2c_run_id="r1",
        source_phase3a_run_id="r2",
        source_reconciliation_status="EXACT_MATCH",
        policy=policy,
    )
    res = normalizer.normalize(v_in)
    assert res.methodological_eligibility == MethodologicalEligibilityEnum.ELIGIBLE
    assert res.normalization_role == NormalizationRoleEnum.NORMALIZED_FCFF
    assert res.productive_normalized_fcff == 880.0


# -----------------------------------------------------------------------------
# 5. Synthetic entity with systematic tax exclusion is blocked
# -----------------------------------------------------------------------------
def test_5_synthetic_entity_with_systematic_tax_exclusion_blocked(normalizer, policy):
    with open(os.path.join(P3A_DIR, "MSFT", "fcff_normalization_assessment.json"), "r") as f:
        p3a_dict = json.load(f)
    p3a_dict["selection_bias_status"] = "SYSTEMATIC_TAX_EXCLUSION"
    p3a = FcffNormalizationMethodAssessment(**p3a_dict)

    with open(os.path.join(P2C_DIR, "MSFT", "historical_fcff_series.json"), "r") as f:
        p2c_dict = json.load(f)
    p2c = HistoricalFcffSeries(**p2c_dict)

    v_in = ProductiveNormalizationValidatedInput(
        ticker="MSFT",
        cik="0000789019",
        legal_name="Microsoft Corp",
        currency="USD",
        p2c_series=p2c,
        p2c_artifact_reference="ref",
        p2c_artifact_physical_hash="a" * 64,
        p2c_canonical_hash="b" * 64,
        p3a_assessment=p3a,
        p3a_assessment_reference="ref_p3a",
        p3a_assessment_physical_hash="c" * 64,
        p3a_canonical_hash="d" * 64,
        source_phase2c_run_id="r1",
        source_phase3a_run_id="r2",
        source_reconciliation_status="EXACT_MATCH",
        policy=policy,
    )
    res = normalizer.normalize(v_in)
    assert res.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert any("BLOCKED_SYSTEMATIC_TAX_EXCLUSION" in r for r in res.blocking_reasons)


# -----------------------------------------------------------------------------
# 6. Physical hash mismatch blocks (loader raises)
# -----------------------------------------------------------------------------
def test_6_wrong_physical_hash_blocks(loader, policy):
    p2c_path = os.path.join(P2C_DIR, "MSFT", "historical_fcff_series.json")
    p3a_path = os.path.join(P3A_DIR, "MSFT", "fcff_normalization_assessment.json")
    with pytest.raises(ValueError, match="ERR_PHASE2C_PHYSICAL_HASH_MISMATCH"):
        loader.load_and_validate(
            ticker="MSFT",
            cik="0000789019",
            p2c_path=p2c_path,
            p3a_path=p3a_path,
            policy=policy,
            source_phase2c_run_id="run_20260904_phase2c_verified",
            source_phase3a_run_id="run_20260904_phase3a_normalization_final",
            expected_phase2c_physical_hash="0" * 64,
        )


# -----------------------------------------------------------------------------
# 7. Canonical hash mismatch blocks (loader raises)
# -----------------------------------------------------------------------------
def test_7_wrong_canonical_hash_blocks(loader, policy):
    p2c_path = os.path.join(P2C_DIR, "MSFT", "historical_fcff_series.json")
    p3a_path = os.path.join(P3A_DIR, "MSFT", "fcff_normalization_assessment.json")
    with pytest.raises(ValueError, match="ERR_PHASE2C_CANONICAL_HASH_MISMATCH"):
        loader.load_and_validate(
            ticker="MSFT",
            cik="0000789019",
            p2c_path=p2c_path,
            p3a_path=p3a_path,
            policy=policy,
            source_phase2c_run_id="run_20260904_phase2c_verified",
            source_phase3a_run_id="run_20260904_phase3a_normalization_final",
            expected_phase2c_canonical_hash="0" * 64,
        )


# -----------------------------------------------------------------------------
# 8. Dummy hash blocks (loader raises)
# -----------------------------------------------------------------------------
def test_8_dummy_hash_blocks(loader, policy):
    p2c_path = os.path.join(P2C_DIR, "MSFT", "historical_fcff_series.json")
    p3a_path = os.path.join(P3A_DIR, "MSFT", "fcff_normalization_assessment.json")
    with pytest.raises(ValueError, match="ERR_INVALID_OR_DUMMY_HASH"):
        loader.load_and_validate(
            ticker="MSFT",
            cik="0000789019",
            p2c_path=p2c_path,
            p3a_path=p3a_path,
            policy=policy,
            source_phase2c_run_id="run_20260904_phase2c_verified",
            source_phase3a_run_id="run_20260904_phase3a_normalization_final",
            expected_phase2c_physical_hash="dummy",
        )


# -----------------------------------------------------------------------------
# 9. Revoked run blocks (loader raises)
# -----------------------------------------------------------------------------
def test_9_revoked_source_run_blocks(loader, policy):
    p2c_path = os.path.join(P2C_DIR, "MSFT", "historical_fcff_series.json")
    p3a_path = os.path.join(P3A_DIR, "MSFT", "fcff_normalization_assessment.json")
    with pytest.raises(ValueError, match="ERR_REVOKED_SOURCE_RUN"):
        loader.load_and_validate(
            ticker="MSFT",
            cik="0000789019",
            p2c_path=p2c_path,
            p3a_path=p3a_path,
            policy=policy,
            source_phase2c_run_id="run_20260904_productive_fcff_normalization_v1",  # Known revoked run
            source_phase3a_run_id="run_20260904_phase3a_normalization_final",
        )


# -----------------------------------------------------------------------------
# 10. observations_used is a typed list
# -----------------------------------------------------------------------------
def test_10_observations_used_is_typed_list(report):
    msft = next(e for e in report.evaluations if e.ticker == "MSFT")
    assert isinstance(msft.observations_used, list)
    assert len(msft.observations_used) == 5
    for obs in msft.observations_used:
        assert isinstance(obs, HistoricalFcffObservationUsed)
        assert isinstance(obs.fiscal_year, int)
        assert isinstance(obs.source_period_start, date)
        assert isinstance(obs.source_period_end, date)
        assert isinstance(obs.historical_fcff, float)
        assert obs.currency == "USD"
        assert obs.production_status == HistoricalFcffProductionStatusEnum.CALCULATED


# -----------------------------------------------------------------------------
# 11. Duplicate years in observations block validation
# -----------------------------------------------------------------------------
def test_11_duplicate_years_in_observations_block_validation():
    obs1 = HistoricalFcffObservationUsed(
        fiscal_year=2022,
        source_period_start=date(2021, 7, 1),
        source_period_end=date(2022, 6, 30),
        historical_fcff=100.0,
        currency="USD",
        production_status=HistoricalFcffProductionStatusEnum.CALCULATED,
        confidence=ConfidenceEnum.HIGH,
        source_phase2c_year_hash="a" * 64,
        component_observation_ids=["cfo:1"],
        tax_policy_version="1.0.0",
        interest_policy_version="1.0.0",
    )
    obs2 = HistoricalFcffObservationUsed(
        fiscal_year=2022,  # Duplicate year
        source_period_start=date(2022, 7, 1),
        source_period_end=date(2023, 6, 30),
        historical_fcff=200.0,
        currency="USD",
        production_status=HistoricalFcffProductionStatusEnum.CALCULATED,
        confidence=ConfidenceEnum.HIGH,
        source_phase2c_year_hash="b" * 64,
        component_observation_ids=["cfo:2"],
        tax_policy_version="1.0.0",
        interest_policy_version="1.0.0",
    )
    with pytest.raises(ValueError, match="Duplicate fiscal years found in observations_used"):
        ProductiveFcffNormalization(
            ticker="TEST",
            cik="0001234567",
            legal_name="Test Corp",
            policy_id="pol1",
            policy_version="1.0.0",
            policy_hash="h1",
            methodological_eligibility=MethodologicalEligibilityEnum.BLOCKED,
            currency="USD",
            observations_used=[obs1, obs2],
            source_phase2c_artifact_reference="ref1",
            source_phase2c_artifact_hash="h1",
            source_phase2c_canonical_hash="h2",
            source_phase3a_assessment_reference="ref2",
            source_phase3a_assessment_hash="h3",
            source_phase3a_canonical_hash="h4",
            source_reconciliation_status="EXACT_MATCH",
            blocking_reasons=["Test error"],
        )


# -----------------------------------------------------------------------------
# 12. Duplicate temporal keys block validation
# -----------------------------------------------------------------------------
def test_12_duplicate_temporal_keys_block_validation():
    obs1 = HistoricalFcffObservationUsed(
        fiscal_year=2022,
        source_period_start=date(2021, 7, 1),
        source_period_end=date(2022, 6, 30),
        historical_fcff=100.0,
        currency="USD",
        production_status=HistoricalFcffProductionStatusEnum.CALCULATED,
        confidence=ConfidenceEnum.HIGH,
        source_phase2c_year_hash="a" * 64,
        component_observation_ids=["cfo:1"],
        tax_policy_version="1.0.0",
        interest_policy_version="1.0.0",
    )
    obs2 = HistoricalFcffObservationUsed(
        fiscal_year=2023,
        source_period_start=date(2021, 7, 1),  # Duplicate temporal key
        source_period_end=date(2022, 6, 30),
        historical_fcff=200.0,
        currency="USD",
        production_status=HistoricalFcffProductionStatusEnum.CALCULATED,
        confidence=ConfidenceEnum.HIGH,
        source_phase2c_year_hash="b" * 64,
        component_observation_ids=["cfo:2"],
        tax_policy_version="1.0.0",
        interest_policy_version="1.0.0",
    )
    with pytest.raises(ValueError, match="Duplicate temporal keys found in observations_used"):
        ProductiveFcffNormalization(
            ticker="TEST",
            cik="0001234567",
            legal_name="Test Corp",
            policy_id="pol1",
            policy_version="1.0.0",
            policy_hash="h1",
            methodological_eligibility=MethodologicalEligibilityEnum.BLOCKED,
            currency="USD",
            observations_used=[obs1, obs2],
            source_phase2c_artifact_reference="ref1",
            source_phase2c_artifact_hash="h1",
            source_phase2c_canonical_hash="h2",
            source_phase3a_assessment_reference="ref2",
            source_phase3a_assessment_hash="h3",
            source_phase3a_canonical_hash="h4",
            source_reconciliation_status="EXACT_MATCH",
            blocking_reasons=["Test error"],
        )


# -----------------------------------------------------------------------------
# 13. Overlapping periods block validation
# -----------------------------------------------------------------------------
def test_13_overlapping_periods_block_validation():
    obs1 = HistoricalFcffObservationUsed(
        fiscal_year=2022,
        source_period_start=date(2021, 7, 1),
        source_period_end=date(2022, 9, 30),  # Overlaps with next start
        historical_fcff=100.0,
        currency="USD",
        production_status=HistoricalFcffProductionStatusEnum.CALCULATED,
        confidence=ConfidenceEnum.HIGH,
        source_phase2c_year_hash="a" * 64,
        component_observation_ids=["cfo:1"],
        tax_policy_version="1.0.0",
        interest_policy_version="1.0.0",
    )
    obs2 = HistoricalFcffObservationUsed(
        fiscal_year=2023,
        source_period_start=date(2022, 7, 1),
        source_period_end=date(2023, 6, 30),
        historical_fcff=200.0,
        currency="USD",
        production_status=HistoricalFcffProductionStatusEnum.CALCULATED,
        confidence=ConfidenceEnum.HIGH,
        source_phase2c_year_hash="b" * 64,
        component_observation_ids=["cfo:2"],
        tax_policy_version="1.0.0",
        interest_policy_version="1.0.0",
    )
    with pytest.raises(ValueError, match="Overlapping observation periods detected"):
        ProductiveFcffNormalization(
            ticker="TEST",
            cik="0001234567",
            legal_name="Test Corp",
            policy_id="pol1",
            policy_version="1.0.0",
            policy_hash="h1",
            methodological_eligibility=MethodologicalEligibilityEnum.BLOCKED,
            currency="USD",
            observations_used=[obs1, obs2],
            source_phase2c_artifact_reference="ref1",
            source_phase2c_artifact_hash="h1",
            source_phase2c_canonical_hash="h2",
            source_phase3a_assessment_reference="ref2",
            source_phase3a_assessment_hash="h3",
            source_phase3a_canonical_hash="h4",
            source_reconciliation_status="EXACT_MATCH",
            blocking_reasons=["Test error"],
        )


# -----------------------------------------------------------------------------
# 14. Different currency blocks validation
# -----------------------------------------------------------------------------
def test_14_different_currency_blocks_validation():
    obs1 = HistoricalFcffObservationUsed(
        fiscal_year=2022,
        source_period_start=date(2021, 7, 1),
        source_period_end=date(2022, 6, 30),
        historical_fcff=100.0,
        currency="EUR",  # Divergent currency
        production_status=HistoricalFcffProductionStatusEnum.CALCULATED,
        confidence=ConfidenceEnum.HIGH,
        source_phase2c_year_hash="a" * 64,
        component_observation_ids=["cfo:1"],
        tax_policy_version="1.0.0",
        interest_policy_version="1.0.0",
    )
    with pytest.raises(ValueError, match="does not match series currency"):
        ProductiveFcffNormalization(
            ticker="TEST",
            cik="0001234567",
            legal_name="Test Corp",
            policy_id="pol1",
            policy_version="1.0.0",
            policy_hash="h1",
            methodological_eligibility=MethodologicalEligibilityEnum.BLOCKED,
            currency="USD",
            observations_used=[obs1],
            source_phase2c_artifact_reference="ref1",
            source_phase2c_artifact_hash="h1",
            source_phase2c_canonical_hash="h2",
            source_phase3a_assessment_reference="ref2",
            source_phase3a_assessment_hash="h3",
            source_phase3a_canonical_hash="h4",
            source_reconciliation_status="EXACT_MATCH",
            blocking_reasons=["Test error"],
        )


# -----------------------------------------------------------------------------
# 15. Non-CALCULATED observations go to observations_excluded
# -----------------------------------------------------------------------------
def test_15_non_calculated_observations_go_to_excluded(report):
    mu = next(e for e in report.evaluations if e.ticker == "MU")
    assert len(mu.observations_excluded) == 1
    excl = mu.observations_excluded[0]
    assert excl.fiscal_year == 2023
    assert excl.exclusion_reason == ObservationExclusionReasonEnum.NON_CALCULATED_PHASE2C
    assert excl.source_status == "NOT_CALCULATED_UNRELIABLE_TAX_RATE"


# -----------------------------------------------------------------------------
# 16. Non-contiguous history blocks
# -----------------------------------------------------------------------------
def test_16_non_contiguous_history_blocks(report):
    mu = next(e for e in report.evaluations if e.ticker == "MU")
    assert mu.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert any("BLOCKED_NONCONTIGUOUS_HISTORY" in r for r in mu.blocking_reasons)


# -----------------------------------------------------------------------------
# 17. Structural break blocks
# -----------------------------------------------------------------------------
def test_17_structural_break_blocks(report):
    nvda = next(e for e in report.evaluations if e.ticker == "NVDA")
    assert nvda.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert any("BLOCKED_STRUCTURAL_BREAK_UNRESOLVED" in r for r in nvda.blocking_reasons)


# -----------------------------------------------------------------------------
# 18. Systematic tax exclusion blocks
# -----------------------------------------------------------------------------
def test_18_systematic_tax_exclusion_blocks(report):
    avgo = next(e for e in report.evaluations if e.ticker == "AVGO")
    assert avgo.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert any("BLOCKED_SYSTEMATIC_TAX_EXCLUSION" in r for r in avgo.blocking_reasons)


# -----------------------------------------------------------------------------
# 19. Reconciliation mismatch blocks
# -----------------------------------------------------------------------------
def test_19_reconciliation_mismatch_blocks(normalizer, policy):
    with open(os.path.join(P3A_DIR, "MSFT", "fcff_normalization_assessment.json"), "r") as f:
        p3a = FcffNormalizationMethodAssessment(**json.load(f))
    with open(os.path.join(P2C_DIR, "MSFT", "historical_fcff_series.json"), "r") as f:
        p2c = HistoricalFcffSeries(**json.load(f))

    v_in = ProductiveNormalizationValidatedInput(
        ticker="MSFT",
        cik="0000789019",
        legal_name="Microsoft Corp",
        currency="USD",
        p2c_series=p2c,
        p2c_artifact_reference="ref",
        p2c_artifact_physical_hash="a" * 64,
        p2c_canonical_hash="b" * 64,
        p3a_assessment=p3a,
        p3a_assessment_reference="ref_p3a",
        p3a_assessment_physical_hash="c" * 64,
        p3a_canonical_hash="d" * 64,
        source_phase2c_run_id="r1",
        source_phase3a_run_id="r2",
        source_reconciliation_status="IDENTITY_MISMATCH",  # Non-exact match
        policy=policy,
    )
    res = normalizer.normalize(v_in)
    assert res.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert any("BLOCKED_SOURCE_RECONCILIATION" in r for r in res.blocking_reasons)


# -----------------------------------------------------------------------------
# 20. Unauthorized Phase 3A methodological validity blocks
# -----------------------------------------------------------------------------
def test_20_unauthorized_phase3a_methodological_validity_blocks(normalizer, policy):
    with open(os.path.join(P3A_DIR, "MSFT", "fcff_normalization_assessment.json"), "r") as f:
        p3a_dict = json.load(f)
    p3a_dict["methodological_validity_status"] = "DIAGNOSTIC_LIMITED"
    p3a = FcffNormalizationMethodAssessment(**p3a_dict)

    with open(os.path.join(P2C_DIR, "MSFT", "historical_fcff_series.json"), "r") as f:
        p2c = HistoricalFcffSeries(**json.load(f))

    v_in = ProductiveNormalizationValidatedInput(
        ticker="MSFT",
        cik="0000789019",
        legal_name="Microsoft Corp",
        currency="USD",
        p2c_series=p2c,
        p2c_artifact_reference="ref",
        p2c_artifact_physical_hash="a" * 64,
        p2c_canonical_hash="b" * 64,
        p3a_assessment=p3a,
        p3a_assessment_reference="ref_p3a",
        p3a_assessment_physical_hash="c" * 64,
        p3a_canonical_hash="d" * 64,
        source_phase2c_run_id="r1",
        source_phase3a_run_id="r2",
        source_reconciliation_status="EXACT_MATCH",
        policy=policy,
    )
    res = normalizer.normalize(v_in)
    assert res.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert any("BLOCKED_PHASE3A_METHODOLOGICAL_VALIDITY" in r for r in res.blocking_reasons)


# -----------------------------------------------------------------------------
# 21. Cyclical entity without full cycle is blocked from MID_CYCLE_FCFF
# -----------------------------------------------------------------------------
def test_21_cyclical_without_full_cycle_blocked_from_mid_cycle(report):
    repx = next(e for e in report.evaluations if e.ticker == "REPX")
    assert repx.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert any("BLOCKED_CYCLE_COVERAGE" in r for r in repx.blocking_reasons)
    assert repx.normalization_role is None


# -----------------------------------------------------------------------------
# 22. Cyclical entity with full cycle receives MID_CYCLE_FCFF
# -----------------------------------------------------------------------------
def test_22_cyclical_with_full_cycle_receives_mid_cycle(report):
    mcft = next(e for e in report.evaluations if e.ticker == "MCFT")
    assert mcft.methodological_eligibility == MethodologicalEligibilityEnum.ELIGIBLE
    assert mcft.normalization_role == NormalizationRoleEnum.MID_CYCLE_FCFF
    assert mcft.normalization_role_assessment.role_assignment_status == RoleAssignmentStatusEnum.ASSIGNED


# -----------------------------------------------------------------------------
# 23. Valid stable entity receives NORMALIZED_FCFF
# -----------------------------------------------------------------------------
def test_23_valid_stable_entity_receives_normalized_fcff(report):
    msft = next(e for e in report.evaluations if e.ticker == "MSFT")
    assert msft.methodological_eligibility == MethodologicalEligibilityEnum.ELIGIBLE
    assert msft.normalization_role == NormalizationRoleEnum.NORMALIZED_FCFF
    assert msft.normalization_role_assessment.role_assignment_status == RoleAssignmentStatusEnum.ASSIGNED


# -----------------------------------------------------------------------------
# 24. Negative values not excluded by policy
# -----------------------------------------------------------------------------
def test_24_negative_values_not_excluded_by_policy(policy, report):
    assert ObservationExclusionReasonEnum.NEGATIVE_FCFF in policy.prohibited_observation_exclusion_reasons
    mcft = next(e for e in report.evaluations if e.ticker == "MCFT")
    obs_2024 = next(o for o in mcft.observations_used if o.fiscal_year == 2024)
    assert obs_2024.historical_fcff < 0.0


# -----------------------------------------------------------------------------
# 25. Statistical extremes not excluded
# -----------------------------------------------------------------------------
def test_25_statistical_extremes_not_excluded(policy, report):
    assert ObservationExclusionReasonEnum.STATISTICAL_OUTLIER in policy.prohibited_observation_exclusion_reasons
    mcft = next(e for e in report.evaluations if e.ticker == "MCFT")
    # FY2023 was a cyclical peak / outlier in Phase 3A
    obs_2023 = next(o for o in mcft.observations_used if o.fiscal_year == 2023)
    assert obs_2023.historical_fcff == pytest.approx(105933779.74606037)


# -----------------------------------------------------------------------------
# 26. Cyclical extremes not excluded
# -----------------------------------------------------------------------------
def test_26_cyclical_extremes_not_excluded(policy):
    assert ObservationExclusionReasonEnum.CYCLICAL_EXTREME in policy.prohibited_observation_exclusion_reasons


# -----------------------------------------------------------------------------
# 27. MCFT FY2024 preserved in observations_used
# -----------------------------------------------------------------------------
def test_27_mcft_fy2024_preserved(report):
    mcft = next(e for e in report.evaluations if e.ticker == "MCFT")
    years_used = [o.fiscal_year for o in mcft.observations_used]
    assert 2024 in years_used
    obs_2024 = next(o for o in mcft.observations_used if o.fiscal_year == 2024)
    assert obs_2024.historical_fcff == pytest.approx(-1029285.4181064274)


# -----------------------------------------------------------------------------
# 28. statistics.median reproduces control values
# -----------------------------------------------------------------------------
def test_28_statistics_median_reproduces_control_values(report):
    msft = next(e for e in report.evaluations if e.ticker == "MSFT")
    mcft = next(e for e in report.evaluations if e.ticker == "MCFT")

    assert msft.productive_normalized_fcff == pytest.approx(69446219924.78937)
    assert mcft.productive_normalized_fcff == pytest.approx(43328567.8008576)

    # Double check manual calculation
    msft_manual = statistics.median([o.historical_fcff for o in msft.observations_used])
    mcft_manual = statistics.median([o.historical_fcff for o in mcft.observations_used])
    assert msft.productive_normalized_fcff == msft_manual
    assert mcft.productive_normalized_fcff == mcft_manual


# -----------------------------------------------------------------------------
# 29. Policy schema matches JSON exactly
# -----------------------------------------------------------------------------
def test_29_policy_schema_matches_json_exactly():
    with open(POLICY_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    pol = ProductiveFcffNormalizationPolicy(**data)
    dumped = pol.model_dump(mode="json")
    assert set(data.keys()) == set(dumped.keys())


# -----------------------------------------------------------------------------
# 30. class_to_role_mapping does NOT exist in policy or contracts
# -----------------------------------------------------------------------------
def test_30_class_to_role_mapping_not_present():
    with open(POLICY_PATH, "r", encoding="utf-8") as f:
        content = f.read()
    assert "class_to_role_mapping" not in content

    policy_fields = set(ProductiveFcffNormalizationPolicy.model_fields.keys())
    assert "class_to_role_mapping" not in policy_fields


# -----------------------------------------------------------------------------
# 31. Observation exclusion reasons use enum
# -----------------------------------------------------------------------------
def test_31_exclusion_reasons_use_enum(report):
    for e in report.evaluations:
        for excl in e.observations_excluded:
            assert isinstance(excl.exclusion_reason, ObservationExclusionReasonEnum)


# -----------------------------------------------------------------------------
# 32. Report declares 0 authorized for valuation
# -----------------------------------------------------------------------------
def test_32_report_declares_zero_authorized_for_valuation(report):
    assert report.authorized_for_valuation_count == 0
    assert report.not_authorized_for_valuation_count == 6
    assert report.dcf_connection == "NOT_IMPLEMENTED"
    for e in report.evaluations:
        assert e.valuation_eligibility == "NOT_AUTHORIZED"
        assert e.dcf_connection == "NOT_IMPLEMENTED"


# -----------------------------------------------------------------------------
# 33. No DCF connection artifacts created
# -----------------------------------------------------------------------------
def test_33_no_dcf_connection_artifacts_created():
    prohibited_files = [
        "normalized_fcff.json",
        "valuation_fcf.json",
        "dcf_valuation.json",
        "dcf_input.json",
    ]
    out_dir = os.path.join(BASE_DIR, "data", "runs", RUN_ID)
    for root, dirs, files in os.walk(out_dir):
        for f in files:
            assert f not in prohibited_files, f"Prohibited valuation file '{f}' found in {root}!"


# -----------------------------------------------------------------------------
# 34. Nine Phase 2C series maintain exact hashes
# -----------------------------------------------------------------------------
def test_34_nine_phase2c_hashes_maintained():
    expected_hashes = {
        "AVGO": "48873100292d7c6b07789237fd989f8ea0984df59b0fde06b5b5763463904506",
        "DUOL": "7c42151d1c26e18d8f15a206c997a56c12c18cbf34e1f294bd2da18806d0c3c2",
        "IPI": "ea369a8ea17b2074393b98020db7789f03229c63c07e62e9cb18bf2c55931dce",
        "MCFT": "1a8dbfe7947c437fbf9ec9185de1aedbd16a04991d2ba631d192c261f7589412",
        "MSFT": "bf0842f0201df9c7e363be02493bf1bc649e475243af2b7b43d08706878d06cd",
        "MU": "78912e0530599d94d82f15774dcaa1fa10a913a805c24a6ad6cf435341bb2545",
        "NVDA": "d20c213343a94f5d863a3b3524806667737ddd26bfbe698e837c33e08080d842",
        "PLOW": "b51ca359cd45126aa12796224b00c562cbc2a742bcc42e5705d13b353526eee1",
        "REPX": "0a941dcae852427b4cf92cfff4a242fd96aba7aedfe27404e40636a453907313",
    }
    for ticker, exp_hash in expected_hashes.items():
        p = os.path.join(P2C_DIR, ticker, "historical_fcff_series.json")
        with open(p, "rb") as f:
            actual = hashlib.sha256(f.read()).hexdigest()
        assert actual == exp_hash, f"Hash mismatch for {ticker} Phase 2C"


# -----------------------------------------------------------------------------
# 35. Phase 3B remains unchanged
# -----------------------------------------------------------------------------
def test_35_phase3b_remains_unchanged():
    p3b_manifest = os.path.join(BASE_DIR, "data", "manifests", "phase3b_diagnostic_manifest_final.json")
    with open(p3b_manifest, "r", encoding="utf-8") as f:
        m = json.load(f)
    assert m["phase3b_status"] == "DIAGNOSTIC_COMPLETED"
    tickers = {x["ticker"] for x in m["target_universe"]}
    assert tickers == {"MU", "AVGO", "REPX", "IPI"}
    assert "DUOL" not in tickers
    total_fys = sum(len(x["target_fiscal_years"]) for x in m["target_universe"])
    assert total_fys == 6


# -----------------------------------------------------------------------------
# 36. Run v1 remains revoked with four reasons
# -----------------------------------------------------------------------------
def test_36_run_v1_remains_revoked():
    rev_path = os.path.join(BASE_DIR, "data", "runs", "run_20260904_productive_fcff_normalization_v1", "normalization_revocation.json")
    assert os.path.exists(rev_path)
    with open(rev_path, "r", encoding="utf-8") as f:
        rev = json.load(f)
    assert rev["status"] == "REVOKED"
    assert rev["valuation_eligibility"] == "NOT_AUTHORIZED"
    assert rev["replacement_run_id"] == "run_20260904_productive_fcff_normalization_v1_corrected"
    expected_reasons = [
        "TICKER_SPECIFIC_LOGIC",
        "INCOMPLETE_HASH_ENFORCEMENT",
        "UNTYPED_OBSERVATION_COLLECTION",
        "AMBIGUOUS_REPORT_ELIGIBILITY",
    ]
    for r in expected_reasons:
        assert r in rev["reasons"]


# -----------------------------------------------------------------------------
# 37. Normalizer does not open files directly
# -----------------------------------------------------------------------------
def test_37_normalizer_does_not_open_files():
    normalizer_path = os.path.join(BASE_DIR, "src", "engine", "auditors", "productive_fcff_normalizer.py")
    with open(normalizer_path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "open":
                pytest.fail("open() call found inside productive_fcff_normalizer.py!")


# -----------------------------------------------------------------------------
# 38. observations_used + observations_excluded == observations_assessed
# -----------------------------------------------------------------------------
def test_38_observations_used_plus_excluded_equals_assessed(report):
    for e in report.evaluations:
        assert len(e.observations_used) + len(e.observations_excluded) == e.observations_assessed
        # Matches count of years in Phase 2C series
        with open(os.path.join(P2C_DIR, e.ticker, "historical_fcff_series.json"), "r") as f:
            p2c_data = json.load(f)
        assert e.observations_assessed == len(p2c_data["years"])


# -----------------------------------------------------------------------------
# 39. Blocked result never contains productive_normalized_fcff
# -----------------------------------------------------------------------------
def test_39_blocked_result_never_contains_normalized_fcff(report):
    for e in report.evaluations:
        if e.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED:
            assert e.productive_normalized_fcff is None
            assert e.normalized_fcff is None
            assert len(e.blocking_reasons) > 0


# -----------------------------------------------------------------------------
# 40. Eligible result contains at least five observations
# -----------------------------------------------------------------------------
def test_40_eligible_result_contains_at_least_five_observations(report):
    for e in report.evaluations:
        if e.methodological_eligibility == MethodologicalEligibilityEnum.ELIGIBLE:
            assert len(e.observations_used) >= 5
            assert e.productive_normalized_fcff is not None
            assert len(e.blocking_reasons) == 0
