import os
import json
import ast
import copy
import hashlib
import pytest
from datetime import date

from src.engine.contracts.fcff_methodological_certification_v2 import (
    FcffMethodologicalCertificationV2,
    FcffMethodologicalCertificationV2Report,
    FcffMethodologicalCertificationPolicyV2,
    MethodologicalCertificationStatusEnum,
    ProductiveMethodologyReviewEligibilityEnum,
    ValuationEligibilityEnum,
    CycleCoverageStatusEnum,
    PeriodComparabilityStatusEnum,
    StructuralBreakStatusV2Enum,
    SelectionBiasStatusV2Enum,
    TaxReconstructionStatusEnum,
)
from src.engine.loaders.methodological_certification_input_loader_v2 import (
    MethodologicalCertificationInputLoaderV2,
    MethodologicalCertificationValidatedInputV2,
)
from src.engine.auditors.fcff_methodological_certifier_v2 import (
    FcffMethodologicalCertifierV2,
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
POLICY_PATH = os.path.join(BASE_DIR, "config", "policies", "fcff_methodological_certification_v2.json")
RUN_ID = "run_20260907_phase3a_methodological_certification_v2"
REPORT_PATH = os.path.join(BASE_DIR, "data", "runs", RUN_ID, "fcff_methodological_certification_report.json")


@pytest.fixture(scope="module")
def policy():
    with open(POLICY_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FcffMethodologicalCertificationPolicyV2(**data)


@pytest.fixture(scope="module")
def report():
    with open(REPORT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return FcffMethodologicalCertificationV2Report(**data)


@pytest.fixture(scope="module")
def loader():
    return MethodologicalCertificationInputLoaderV2(base_dir=BASE_DIR)


@pytest.fixture(scope="module")
def certifier(policy):
    return FcffMethodologicalCertifierV2(policy=policy)


# -----------------------------------------------------------------------------
# 1. FULL_CYCLE exige todos los campos definidos por politica
# -----------------------------------------------------------------------------
def test_01_full_cycle_requires_all_policy_fields(loader, policy, certifier):
    val_mcft = loader.load_and_validate(
        ticker="MCFT",
        cik="0001638290",
        p2c_path="data/runs/run_20260904_phase2c_verified/MCFT/historical_fcff_series.json",
        p3a_path="data/runs/run_20260904_phase3a_normalization_final/MCFT/fcff_normalization_assessment.json",
        policy=policy,
        source_phase2c_run_id="run_20260904_phase2c_verified",
        source_phase3a_v1_run_id="run_20260904_phase3a_normalization_final",
    )
    cert = certifier.certify(val_mcft)
    assert cert.cycle_coverage_assessment.cycle_coverage_status == CycleCoverageStatusEnum.FULL_CYCLE
    assert cert.cycle_coverage_assessment.reversal_detected is True
    assert cert.cycle_coverage_assessment.cycle_sequence_valid is True
    assert cert.cycle_coverage_assessment.minimum_cycle_evidence_satisfied is True
    assert cert.cycle_coverage_assessment.distinct_cycle_phase_count >= policy.minimum_required_cycle_phases


# -----------------------------------------------------------------------------
# 2. Ausencia de fase requerida produce PARTIAL_CYCLE o bloqueo
# -----------------------------------------------------------------------------
def test_02_missing_required_phase_prevents_full_cycle(loader, policy, certifier):
    val_repx = loader.load_and_validate(
        ticker="REPX",
        cik="0001001614",
        p2c_path="data/runs/run_20260904_phase2c_verified/REPX/historical_fcff_series.json",
        p3a_path="data/runs/run_20260904_phase3a_normalization_final/REPX/fcff_normalization_assessment.json",
        policy=policy,
        source_phase2c_run_id="run_20260904_phase2c_verified",
        source_phase3a_v1_run_id="run_20260904_phase3a_normalization_final",
    )
    cert = certifier.certify(val_repx)
    assert cert.cycle_coverage_assessment.cycle_coverage_status != CycleCoverageStatusEnum.FULL_CYCLE
    assert cert.cycle_coverage_assessment.cycle_coverage_status == CycleCoverageStatusEnum.PARTIAL_CYCLE
    assert any("RECOVERY" in r for r in cert.cycle_coverage_assessment.blocking_reasons)


# -----------------------------------------------------------------------------
# 3. Reversion aislada no produce FULL_CYCLE
# -----------------------------------------------------------------------------
def test_03_isolated_reversal_does_not_produce_full_cycle(loader, policy, certifier):
    val_mcft = loader.load_and_validate(
        ticker="MCFT",
        cik="0001638290",
        p2c_path="data/runs/run_20260904_phase2c_verified/MCFT/historical_fcff_series.json",
        p3a_path="data/runs/run_20260904_phase3a_normalization_final/MCFT/fcff_normalization_assessment.json",
        policy=policy,
        source_phase2c_run_id="run_20260904_phase2c_verified",
        source_phase3a_v1_run_id="run_20260904_phase3a_normalization_final",
    )
    # Modify p3a assessment in a copy to have empty phases but reversal = True
    p3a_mod = val_mcft.p3a_assessment.model_copy(deep=True)
    p3a_mod.preliminary_behavior_assessment.classification_evidence.cycle_phases = []
    val_mod = MethodologicalCertificationValidatedInputV2(
        ticker=val_mcft.ticker,
        cik=val_mcft.cik,
        legal_name=val_mcft.legal_name,
        p2c_series=val_mcft.p2c_series,
        p2c_artifact_reference=val_mcft.p2c_artifact_reference,
        p2c_artifact_physical_hash=val_mcft.p2c_artifact_physical_hash,
        p2c_canonical_hash=val_mcft.p2c_canonical_hash,
        p3a_assessment=p3a_mod,
        p3a_assessment_reference=val_mcft.p3a_assessment_reference,
        p3a_assessment_physical_hash=val_mcft.p3a_assessment_physical_hash,
        p3a_canonical_hash=val_mcft.p3a_canonical_hash,
        source_phase2c_run_id=val_mcft.source_phase2c_run_id,
        source_phase3a_v1_run_id=val_mcft.source_phase3a_v1_run_id,
        source_reconciliation_status=val_mcft.source_reconciliation_status,
        policy=policy,
    )
    cert = certifier.certify(val_mod)
    assert cert.cycle_coverage_assessment.cycle_coverage_status != CycleCoverageStatusEnum.FULL_CYCLE


# -----------------------------------------------------------------------------
# 4. Periodo con gap boundary > allowed produce NON_COMPARABLE
# -----------------------------------------------------------------------------
def test_04_period_with_boundary_gap_produces_non_comparable(loader, policy, certifier):
    val_repx = loader.load_and_validate(
        ticker="REPX",
        cik="0001001614",
        p2c_path="data/runs/run_20260904_phase2c_verified/REPX/historical_fcff_series.json",
        p3a_path="data/runs/run_20260904_phase3a_normalization_final/REPX/fcff_normalization_assessment.json",
        policy=policy,
        source_phase2c_run_id="run_20260904_phase2c_verified",
        source_phase3a_v1_run_id="run_20260904_phase3a_normalization_final",
    )
    cert = certifier.certify(val_repx)
    assert cert.period_comparability_assessment.period_comparability_status == PeriodComparabilityStatusEnum.NON_COMPARABLE
    assert cert.period_comparability_assessment.internal_gaps > 0


# -----------------------------------------------------------------------------
# 5. Periodo con solapamiento produce NON_COMPARABLE
# -----------------------------------------------------------------------------
def test_05_overlapping_periods_produce_non_comparable(loader, policy, certifier):
    val_msft = loader.load_and_validate(
        ticker="MSFT",
        cik="0000789019",
        p2c_path="data/runs/run_20260904_phase2c_verified/MSFT/historical_fcff_series.json",
        p3a_path="data/runs/run_20260904_phase3a_normalization_final/MSFT/fcff_normalization_assessment.json",
        policy=policy,
        source_phase2c_run_id="run_20260904_phase2c_verified",
        source_phase3a_v1_run_id="run_20260904_phase3a_normalization_final",
    )
    # Inject overlap
    p2c_mod = val_msft.p2c_series.model_copy(deep=True)
    p2c_mod.years[1].period_start = date(2022, 6, 15)  # overlaps with FY22 ending 2022-06-30
    val_mod = MethodologicalCertificationValidatedInputV2(
        ticker=val_msft.ticker,
        cik=val_msft.cik,
        legal_name=val_msft.legal_name,
        p2c_series=p2c_mod,
        p2c_artifact_reference=val_msft.p2c_artifact_reference,
        p2c_artifact_physical_hash=val_msft.p2c_artifact_physical_hash,
        p2c_canonical_hash=val_msft.p2c_canonical_hash,
        p3a_assessment=val_msft.p3a_assessment,
        p3a_assessment_reference=val_msft.p3a_assessment_reference,
        p3a_assessment_physical_hash=val_msft.p3a_assessment_physical_hash,
        p3a_canonical_hash=val_msft.p3a_canonical_hash,
        source_phase2c_run_id=val_msft.source_phase2c_run_id,
        source_phase3a_v1_run_id=val_msft.source_phase3a_v1_run_id,
        source_reconciliation_status=val_msft.source_reconciliation_status,
        policy=policy,
    )
    cert = certifier.certify(val_mod)
    assert cert.period_comparability_assessment.period_comparability_status == PeriodComparabilityStatusEnum.NON_COMPARABLE
    assert cert.period_comparability_assessment.overlaps > 0


# -----------------------------------------------------------------------------
# 6. Trimestre de transicion produce NON_COMPARABLE por gap de fechas
# -----------------------------------------------------------------------------
def test_06_transition_quarter_produces_non_comparable_by_dates(loader, policy, certifier):
    val_repx = loader.load_and_validate(
        ticker="REPX",
        cik="0001001614",
        p2c_path="data/runs/run_20260904_phase2c_verified/REPX/historical_fcff_series.json",
        p3a_path="data/runs/run_20260904_phase3a_normalization_final/REPX/fcff_normalization_assessment.json",
        policy=policy,
        source_phase2c_run_id="run_20260904_phase2c_verified",
        source_phase3a_v1_run_id="run_20260904_phase3a_normalization_final",
    )
    cert = certifier.certify(val_repx)
    assert cert.period_comparability_assessment.period_comparability_status == PeriodComparabilityStatusEnum.NON_COMPARABLE
    # Verified by dates (92 days gap between 2021-09-30 and 2022-01-01)
    gaps = [bg for bg in cert.period_comparability_assessment.boundary_gaps if bg.boundary_gap_days > 1]
    assert len(gaps) == 1
    assert gaps[0].boundary_gap_days == 92


# -----------------------------------------------------------------------------
# 7. Serie anual completa y continua produce COMPARABLE
# -----------------------------------------------------------------------------
def test_07_complete_continuous_series_produces_comparable(loader, policy, certifier):
    val_msft = loader.load_and_validate(
        ticker="MSFT",
        cik="0000789019",
        p2c_path="data/runs/run_20260904_phase2c_verified/MSFT/historical_fcff_series.json",
        p3a_path="data/runs/run_20260904_phase3a_normalization_final/MSFT/fcff_normalization_assessment.json",
        policy=policy,
        source_phase2c_run_id="run_20260904_phase2c_verified",
        source_phase3a_v1_run_id="run_20260904_phase3a_normalization_final",
    )
    cert = certifier.certify(val_msft)
    assert cert.period_comparability_assessment.period_comparability_status == PeriodComparabilityStatusEnum.COMPARABLE
    assert cert.period_comparability_assessment.internal_gaps == 0
    assert cert.period_comparability_assessment.overlaps == 0


# -----------------------------------------------------------------------------
# 8. Lista vacia de non_comparable_years no basta por si sola si hay gap de fechas
# -----------------------------------------------------------------------------
def test_08_empty_non_comparable_years_not_sufficient_if_gap_exists(loader, policy, certifier):
    val_repx = loader.load_and_validate(
        ticker="REPX",
        cik="0001001614",
        p2c_path="data/runs/run_20260904_phase2c_verified/REPX/historical_fcff_series.json",
        p3a_path="data/runs/run_20260904_phase3a_normalization_final/REPX/fcff_normalization_assessment.json",
        policy=policy,
        source_phase2c_run_id="run_20260904_phase2c_verified",
        source_phase3a_v1_run_id="run_20260904_phase3a_normalization_final",
    )
    cert = certifier.certify(val_repx)
    # Even if non_comparable_years is empty, boundary gap of 92 days triggers NON_COMPARABLE
    assert cert.period_comparability_assessment.period_comparability_status == PeriodComparabilityStatusEnum.NON_COMPARABLE


# -----------------------------------------------------------------------------
# 9. Exclusion fiscal no reconstruida produce REQUIRED_NOT_COMPLETED
# -----------------------------------------------------------------------------
def test_09_unreconstructed_tax_exclusion_produces_required_not_completed(loader, policy, certifier):
    val_mu = loader.load_and_validate(
        ticker="MU",
        cik="0000723125",
        p2c_path="data/runs/run_20260904_phase2c_verified/MU/historical_fcff_series.json",
        p3a_path="data/runs/run_20260904_phase3a_normalization_final/MU/fcff_normalization_assessment.json",
        policy=policy,
        source_phase2c_run_id="run_20260904_phase2c_verified",
        source_phase3a_v1_run_id="run_20260904_phase3a_normalization_final",
    )
    cert = certifier.certify(val_mu)
    assert cert.tax_reconstruction_assessment.tax_reconstruction_status == TaxReconstructionStatusEnum.REQUIRED_NOT_COMPLETED
    assert 2023 in cert.tax_reconstruction_assessment.tax_excluded_years


# -----------------------------------------------------------------------------
# 10. Fase 3B diagnostica no equivale a reconstruccion productiva
# -----------------------------------------------------------------------------
def test_10_phase3b_diagnostic_is_not_productive_reconstruction(loader, policy, certifier):
    val_avgo = loader.load_and_validate(
        ticker="AVGO",
        cik="0001730168",
        p2c_path="data/runs/run_20260904_phase2c_verified/AVGO/historical_fcff_series.json",
        p3a_path="data/runs/run_20260904_phase3a_normalization_final/AVGO/fcff_normalization_assessment.json",
        policy=policy,
        source_phase2c_run_id="run_20260904_phase2c_verified",
        source_phase3a_v1_run_id="run_20260904_phase3a_normalization_final",
    )
    cert = certifier.certify(val_avgo)
    # AVGO FY2025 was in Phase 3B diagnostic, but tax reconstruction status remains REQUIRED_NOT_COMPLETED
    assert cert.tax_reconstruction_assessment.tax_reconstruction_status == TaxReconstructionStatusEnum.REQUIRED_NOT_COMPLETED
    assert cert.methodological_certification_status == MethodologicalCertificationStatusEnum.NOT_CERTIFIED


# -----------------------------------------------------------------------------
# 11. NO_BREAK_DETECTED exige regla explicita de mapeo
# -----------------------------------------------------------------------------
def test_11_structural_break_requires_explicit_mapping_rule(loader, policy, certifier):
    val_msft = loader.load_and_validate(
        ticker="MSFT",
        cik="0000789019",
        p2c_path="data/runs/run_20260904_phase2c_verified/MSFT/historical_fcff_series.json",
        p3a_path="data/runs/run_20260904_phase3a_normalization_final/MSFT/fcff_normalization_assessment.json",
        policy=policy,
        source_phase2c_run_id="run_20260904_phase2c_verified",
        source_phase3a_v1_run_id="run_20260904_phase3a_normalization_final",
    )
    cert = certifier.certify(val_msft)
    assert cert.structural_break_assessment.source_status == "NO_BREAK_DETECTED"
    assert cert.structural_break_assessment.structural_break_status == StructuralBreakStatusV2Enum.NOT_DETECTED
    assert cert.structural_break_assessment.mapping_rule_id == "SBR-01"
    assert cert.structural_break_assessment.mapping_rule_version == "1.0.0"


# -----------------------------------------------------------------------------
# 12. Estados de seleccion se trazan a su campo fuente
# -----------------------------------------------------------------------------
def test_12_selection_bias_traced_to_source_field(loader, policy, certifier):
    val_mu = loader.load_and_validate(
        ticker="MU",
        cik="0000723125",
        p2c_path="data/runs/run_20260904_phase2c_verified/MU/historical_fcff_series.json",
        p3a_path="data/runs/run_20260904_phase3a_normalization_final/MU/fcff_normalization_assessment.json",
        policy=policy,
        source_phase2c_run_id="run_20260904_phase2c_verified",
        source_phase3a_v1_run_id="run_20260904_phase3a_normalization_final",
    )
    cert = certifier.certify(val_mu)
    assert cert.selection_bias_assessment.source_field == "selection_bias_status"
    assert cert.selection_bias_assessment.source_value == "SYSTEMATIC_TAX_EXCLUSION"
    assert cert.selection_bias_assessment.selection_bias_status == SelectionBiasStatusV2Enum.SYSTEMATIC_TAX_EXCLUSION
    assert cert.selection_bias_assessment.mapping_rule_id == "SBM-02"


# -----------------------------------------------------------------------------
# 13. Hash fisico divergente invalida el assessment
# -----------------------------------------------------------------------------
def test_13_physical_hash_mismatch_raises_error(loader, policy):
    with pytest.raises(ValueError, match="ERR_PHASE2C_PHYSICAL_HASH_MISMATCH"):
        loader.load_and_validate(
            ticker="MSFT",
            cik="0000789019",
            p2c_path="data/runs/run_20260904_phase2c_verified/MSFT/historical_fcff_series.json",
            p3a_path="data/runs/run_20260904_phase3a_normalization_final/MSFT/fcff_normalization_assessment.json",
            policy=policy,
            source_phase2c_run_id="run_20260904_phase2c_verified",
            source_phase3a_v1_run_id="run_20260904_phase3a_normalization_final",
            expected_phase2c_physical_hash="0" * 64,
        )


# -----------------------------------------------------------------------------
# 14. Hash canonico divergente invalida el assessment
# -----------------------------------------------------------------------------
def test_14_canonical_hash_mismatch_raises_error(loader, policy):
    with pytest.raises(ValueError, match="ERR_PHASE3A_CANONICAL_HASH_MISMATCH"):
        loader.load_and_validate(
            ticker="MSFT",
            cik="0000789019",
            p2c_path="data/runs/run_20260904_phase2c_verified/MSFT/historical_fcff_series.json",
            p3a_path="data/runs/run_20260904_phase3a_normalization_final/MSFT/fcff_normalization_assessment.json",
            policy=policy,
            source_phase2c_run_id="run_20260904_phase2c_verified",
            source_phase3a_v1_run_id="run_20260904_phase3a_normalization_final",
            expected_phase3a_canonical_hash="f" * 64,
        )


# -----------------------------------------------------------------------------
# 15. Politica coincide exactamente con el modelo Pydantic
# -----------------------------------------------------------------------------
def test_15_policy_schema_matches_pydantic_model_exactly():
    with open(POLICY_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    pol = FcffMethodologicalCertificationPolicyV2(**data)
    dumped = pol.model_dump(mode="json")
    assert set(data.keys()) == set(dumped.keys())
    assert "policy_version" not in data
    assert "version" in data


# -----------------------------------------------------------------------------
# 16. No existe logica por ticker en certifier
# -----------------------------------------------------------------------------
def test_16_certifier_contains_no_ticker_specific_logic():
    certifier_path = os.path.join(BASE_DIR, "src", "engine", "auditors", "fcff_methodological_certifier_v2.py")
    with open(certifier_path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read())
    prohibited_names = {"MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            assert node.value not in prohibited_names, f"Prohibited ticker literal '{node.value}' found in certifier!"


# -----------------------------------------------------------------------------
# 17. Todos los resultados mantienen valuation_eligibility = NOT_AUTHORIZED
# -----------------------------------------------------------------------------
def test_17_all_certifications_maintain_valuation_not_authorized(report):
    assert report.valuation_eligibility == "NOT_AUTHORIZED"
    for c in report.certifications:
        assert c.valuation_eligibility == ValuationEligibilityEnum.NOT_AUTHORIZED


# -----------------------------------------------------------------------------
# 18. No existe integracion DCF
# -----------------------------------------------------------------------------
def test_18_dcf_isolation():
    assert os.path.exists(REPORT_PATH)
    prohibited_files = [
        "normalized_fcff.json",
        "valuation_fcf.json",
        "dcf_valuation.json",
        "dcf_input.json",
    ]
    out_dir = os.path.join(BASE_DIR, "data", "runs", RUN_ID)
    for root, dirs, files in os.walk(out_dir):
        for f in files:
            assert f not in prohibited_files, f"Prohibited DCF file '{f}' found in {root}!"


# -----------------------------------------------------------------------------
# 19. Runs historicos permanecen inalterados
# -----------------------------------------------------------------------------
def test_19_historical_runs_remain_unmodified():
    expected_p2c_hashes = {
        "AVGO": "48873100292d7c6b07789237fd989f8ea0984df59b0fde06b5b5763463904506",
        "DUOL": "7c42151d1c26e18d8f15a206c997a56c12c18cbf34e1f294bd2da18806d0c3c2",
        "IPI":  "ea369a8ea17b2074393b98020db7789f03229c63c07e62e9cb18bf2c55931dce",
        "MCFT": "1a8dbfe7947c437fbf9ec9185de1aedbd16a04991d2ba631d192c261f7589412",
        "MSFT": "bf0842f0201df9c7e363be02493bf1bc649e475243af2b7b43d08706878d06cd",
        "MU":   "78912e0530599d94d82f15774dcaa1fa10a913a805c24a6ad6cf435341bb2545",
        "NVDA": "d20c213343a94f5d863a3b3524806667737ddd26bfbe698e837c33e08080d842",
        "PLOW": "b51ca359cd45126aa12796224b00c562cbc2a742bcc42e5705d13b353526eee1",
        "REPX": "0a941dcae852427b4cf92cfff4a242fd96aba7aedfe27404e40636a453907313",
    }
    for t, exp_hash in expected_p2c_hashes.items():
        p = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified", t, "historical_fcff_series.json")
        with open(p, "rb") as f:
            h = hashlib.sha256(f.read()).hexdigest()
        assert h == exp_hash, f"Hash divergence in Phase 2C for {t}!"


# -----------------------------------------------------------------------------
# 20. Evaluacion derivada estrictamente de la evidencia sin presuposiciones
# -----------------------------------------------------------------------------
def test_20_certification_derived_strictly_from_evidence_and_policy(report):
    # Verify MSFT
    msft_cert = next(c for c in report.certifications if c.ticker == "MSFT")
    if (
        msft_cert.period_comparability_assessment.period_comparability_status == PeriodComparabilityStatusEnum.COMPARABLE
        and msft_cert.structural_break_assessment.structural_break_status == StructuralBreakStatusV2Enum.NOT_DETECTED
        and msft_cert.selection_bias_assessment.selection_bias_status == SelectionBiasStatusV2Enum.RANDOM_OR_IMMATERIAL
        and msft_cert.tax_reconstruction_assessment.tax_reconstruction_status == TaxReconstructionStatusEnum.NOT_REQUIRED
        and msft_cert.productive_periods_count >= 5
    ):
        assert msft_cert.methodological_certification_status == MethodologicalCertificationStatusEnum.CERTIFIED
        assert msft_cert.productive_methodology_review_eligibility == ProductiveMethodologyReviewEligibilityEnum.ELIGIBLE_FOR_PRODUCTIVE_METHODOLOGY_REVIEW

    # Verify MCFT
    mcft_cert = next(c for c in report.certifications if c.ticker == "MCFT")
    if (
        mcft_cert.cycle_coverage_assessment.cycle_coverage_status == CycleCoverageStatusEnum.FULL_CYCLE
        and mcft_cert.period_comparability_assessment.period_comparability_status == PeriodComparabilityStatusEnum.COMPARABLE
        and mcft_cert.structural_break_assessment.structural_break_status == StructuralBreakStatusV2Enum.NOT_DETECTED
        and mcft_cert.selection_bias_assessment.selection_bias_status == SelectionBiasStatusV2Enum.RANDOM_OR_IMMATERIAL
        and mcft_cert.tax_reconstruction_assessment.tax_reconstruction_status == TaxReconstructionStatusEnum.NOT_REQUIRED
        and mcft_cert.productive_periods_count >= 5
    ):
        assert mcft_cert.methodological_certification_status == MethodologicalCertificationStatusEnum.CERTIFIED
        assert mcft_cert.productive_methodology_review_eligibility == ProductiveMethodologyReviewEligibilityEnum.ELIGIBLE_FOR_PRODUCTIVE_METHODOLOGY_REVIEW


# -----------------------------------------------------------------------------
# 21. Copia de MCFT sin reversal_detected no puede certificarse
# -----------------------------------------------------------------------------
def test_21_mcft_without_reversal_cannot_be_certified(loader, policy, certifier):
    val_mcft = loader.load_and_validate(
        ticker="MCFT",
        cik="0001638290",
        p2c_path="data/runs/run_20260904_phase2c_verified/MCFT/historical_fcff_series.json",
        p3a_path="data/runs/run_20260904_phase3a_normalization_final/MCFT/fcff_normalization_assessment.json",
        policy=policy,
        source_phase2c_run_id="run_20260904_phase2c_verified",
        source_phase3a_v1_run_id="run_20260904_phase3a_normalization_final",
    )
    p3a_mod = val_mcft.p3a_assessment.model_copy(deep=True)
    p3a_mod.preliminary_behavior_assessment.classification_evidence.reversal_detected = False
    val_mod = MethodologicalCertificationValidatedInputV2(
        ticker=val_mcft.ticker,
        cik=val_mcft.cik,
        legal_name=val_mcft.legal_name,
        p2c_series=val_mcft.p2c_series,
        p2c_artifact_reference=val_mcft.p2c_artifact_reference,
        p2c_artifact_physical_hash=val_mcft.p2c_artifact_physical_hash,
        p2c_canonical_hash=val_mcft.p2c_canonical_hash,
        p3a_assessment=p3a_mod,
        p3a_assessment_reference=val_mcft.p3a_assessment_reference,
        p3a_assessment_physical_hash=val_mcft.p3a_assessment_physical_hash,
        p3a_canonical_hash=val_mcft.p3a_canonical_hash,
        source_phase2c_run_id=val_mcft.source_phase2c_run_id,
        source_phase3a_v1_run_id=val_mcft.source_phase3a_v1_run_id,
        source_reconciliation_status=val_mcft.source_reconciliation_status,
        policy=policy,
    )
    cert = certifier.certify(val_mod)
    assert cert.methodological_certification_status == MethodologicalCertificationStatusEnum.NOT_CERTIFIED
    assert cert.productive_methodology_review_eligibility == ProductiveMethodologyReviewEligibilityEnum.NOT_ELIGIBLE_FOR_PRODUCTIVE_METHODOLOGY_REVIEW
