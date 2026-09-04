import os
import json
import hashlib
import pytest
import numpy as np

from src.engine.contracts.productive_fcff_normalization import (
    ProductiveFcffNormalization,
    ProductiveFcffNormalizationPolicy,
    ProductiveFcffNormalizationReport,
    NormalizationRoleEnum,
    NormalizationMethodEnum,
    MethodologicalEligibilityEnum,
    ValuationInputEligibilityEnum,
)
from src.engine.contracts.historical_fcff import HistoricalFcffSeries
from src.engine.contracts.fcff_normalization_assessment import FcffNormalizationMethodAssessment
from src.engine.auditors.productive_fcff_normalizer import ProductiveFcffNormalizer
from src.engine.security_master import SecurityMaster

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPORT_PATH = os.path.join(BASE_DIR, "data", "runs", "run_20260904_productive_fcff_normalization_v1", "productive_fcff_normalization_report.json")
POLICY_PATH = os.path.join(BASE_DIR, "config", "policies", "productive_fcff_normalization_v1.json")
P2C_DIR = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified")
P3A_DIR = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase3a_normalization_final")

@pytest.fixture(scope="module")
def report():
    assert os.path.exists(REPORT_PATH), f"Report not found at {REPORT_PATH}."
    with open(REPORT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    return ProductiveFcffNormalizationReport(**data)

@pytest.fixture(scope="module")
def normalizer():
    SecurityMaster.load_and_validate_snapshot()
    return ProductiveFcffNormalizer()

# -----------------------------------------------------------------------------
# 1. MSFT utiliza cinco ejercicios exactos de Fase 2C
# -----------------------------------------------------------------------------
def test_1_msft_uses_five_exact_phase2c_years(report):
    msft = next(e for e in report.evaluations if e.ticker == "MSFT")
    assert msft.years_used == [2022, 2023, 2024, 2025, 2026]
    assert len(msft.years_used) == 5

# -----------------------------------------------------------------------------
# 2. MSFT produce la mediana esperada
# -----------------------------------------------------------------------------
def test_2_msft_produces_expected_median(report):
    msft = next(e for e in report.evaluations if e.ticker == "MSFT")
    expected_median = 69446219924.78937
    assert msft.normalized_fcff == pytest.approx(expected_median, rel=1e-6)

# -----------------------------------------------------------------------------
# 3. MSFT recibe rol NORMALIZED_FCFF
# -----------------------------------------------------------------------------
def test_3_msft_receives_normalized_fcff_role(report):
    msft = next(e for e in report.evaluations if e.ticker == "MSFT")
    assert msft.normalization_role == NormalizationRoleEnum.NORMALIZED_FCFF
    assert msft.economic_classification == "STABLE"
    assert msft.methodological_eligibility == MethodologicalEligibilityEnum.ELIGIBLE

# -----------------------------------------------------------------------------
# 4. MCFT utiliza FY2021-FY2025
# -----------------------------------------------------------------------------
def test_4_mcft_uses_fy2021_to_fy2025(report):
    mcft = next(e for e in report.evaluations if e.ticker == "MCFT")
    assert mcft.years_used == [2021, 2022, 2023, 2024, 2025]
    assert len(mcft.years_used) == 5

# -----------------------------------------------------------------------------
# 5. MCFT conserva FY2024 negativo
# -----------------------------------------------------------------------------
def test_5_mcft_preserves_negative_fy2024(report):
    mcft = next(e for e in report.evaluations if e.ticker == "MCFT")
    assert "2024" in mcft.historical_fcff_values
    val_2024 = mcft.historical_fcff_values["2024"]
    assert val_2024 < 0.0
    assert val_2024 == pytest.approx(-1029285.4181064274, rel=1e-6)

# -----------------------------------------------------------------------------
# 6. MCFT produce la mediana esperada
# -----------------------------------------------------------------------------
def test_6_mcft_produces_expected_median(report):
    mcft = next(e for e in report.evaluations if e.ticker == "MCFT")
    expected_median = 43328567.8008576
    assert mcft.normalized_fcff == pytest.approx(expected_median, rel=1e-6)

# -----------------------------------------------------------------------------
# 7. MCFT recibe rol MID_CYCLE_FCFF
# -----------------------------------------------------------------------------
def test_7_mcft_receives_mid_cycle_fcff_role(report):
    mcft = next(e for e in report.evaluations if e.ticker == "MCFT")
    assert mcft.normalization_role == NormalizationRoleEnum.MID_CYCLE_FCFF
    assert mcft.economic_classification == "CYCLICAL"
    assert mcft.methodological_eligibility == MethodologicalEligibilityEnum.ELIGIBLE

# -----------------------------------------------------------------------------
# 8. Ningun outlier es eliminado
# -----------------------------------------------------------------------------
def test_8_no_outliers_eliminated(report):
    for ticker, expected_years in [("MSFT", [2022, 2023, 2024, 2025, 2026]), ("MCFT", [2021, 2022, 2023, 2024, 2025])]:
        entry = next(e for e in report.evaluations if e.ticker == ticker)
        assert entry.years_used == expected_years
        assert len(entry.historical_fcff_values) == len(expected_years)

# -----------------------------------------------------------------------------
# 9-12. El normalizador no lee CFO, CapEx, intereses ni impuestos
# -----------------------------------------------------------------------------
def test_9_to_12_normalizer_does_not_read_or_contain_cfo_capex_interest_taxes():
    model_fields = set(ProductiveFcffNormalization.model_fields.keys())
    prohibited_fields = {"cfo", "capex", "eligible_interest_expense", "interest_paid", "income_tax_expense", "tax_rate"}
    assert len(model_fields.intersection(prohibited_fields)) == 0
    # Also inspect auditor source code to ensure it only reads historical_fcff
    import inspect
    from src.engine.auditors.productive_fcff_normalizer import ProductiveFcffNormalizer
    src = inspect.getsource(ProductiveFcffNormalizer.normalize)
    assert "y.operating_cash_flow" not in src
    assert "y.capex" not in src
    assert "y.eligible_interest_expense" not in src
    assert "y.applied_tax_rate" not in src

# -----------------------------------------------------------------------------
# 13. El normalizador no consume Fase 3B
# -----------------------------------------------------------------------------
def test_13_normalizer_does_not_consume_phase3b():
    import inspect
    import src.engine.contracts.productive_fcff_normalization as c_mod
    import src.engine.auditors.productive_fcff_normalizer as a_mod
    src_c = inspect.getsource(c_mod)
    src_a = inspect.getsource(a_mod)
    assert "phase3b" not in src_c.lower()
    assert "phase3b" not in src_a.lower()
    assert "marginal_tax" not in src_c.lower()
    assert "marginal_tax" not in src_a.lower()

# -----------------------------------------------------------------------------
# 14. Un hash de Fase 2C divergente bloquea
# -----------------------------------------------------------------------------
def test_14_divergent_phase2c_hash_blocks():
    from scripts.run_productive_fcff_normalization_v1 import run_productive_normalization
    bad_manifest = {
        "manifest_id": "bad_p2c_manifest",
        "policy_id": "productive_fcff_normalization_v1",
        "policy_file": "config/policies/productive_fcff_normalization_v1.json",
        "expected_policy_hash": "ea9e5a2badbc35dc031400ea6d1980a429e08d9fdb9a62d81a878033565e9ebf",
        "source_phase2c_run_id": "run_20260904_phase2c_verified",
        "source_phase3a_run_id": "run_20260904_phase3a_normalization_final",
        "output_run_id": "bad_run",
        "target_universe": [
            {
                "ticker": "MSFT",
                "cik": "0000789019",
                "expected_phase2c_hash": "0000000000000000000000000000000000000000000000000000000000000000",
                "expected_phase3a_hash": "4e5a741d0258a6dc3ef5cdd7c61173d91d3ff7a030e63c0edb6ac0b2f55ed440",
            }
        ]
    }
    tmp_path = os.path.join(BASE_DIR, "data", "manifests", "tmp_bad_p2c_manifest.json")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(bad_manifest, f)
    try:
        with pytest.raises(ValueError, match="ERR_PHASE2C_HASH_TAMPERED"):
            run_productive_normalization(tmp_path)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

# -----------------------------------------------------------------------------
# 15. Un hash de Fase 3A divergente bloquea
# -----------------------------------------------------------------------------
def test_15_divergent_phase3a_hash_blocks():
    from scripts.run_productive_fcff_normalization_v1 import run_productive_normalization
    bad_manifest = {
        "manifest_id": "bad_p3a_manifest",
        "policy_id": "productive_fcff_normalization_v1",
        "policy_file": "config/policies/productive_fcff_normalization_v1.json",
        "expected_policy_hash": "ea9e5a2badbc35dc031400ea6d1980a429e08d9fdb9a62d81a878033565e9ebf",
        "source_phase2c_run_id": "run_20260904_phase2c_verified",
        "source_phase3a_run_id": "run_20260904_phase3a_normalization_final",
        "output_run_id": "bad_run",
        "target_universe": [
            {
                "ticker": "MSFT",
                "cik": "0000789019",
                "expected_phase2c_hash": "bf0842f0201df9c7e363be02493bf1bc649e475243af2b7b43d08706878d06cd",
                "expected_phase3a_hash": "0000000000000000000000000000000000000000000000000000000000000000",
            }
        ]
    }
    tmp_path = os.path.join(BASE_DIR, "data", "manifests", "tmp_bad_p3a_manifest.json")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(bad_manifest, f)
    try:
        with pytest.raises(ValueError, match="ERR_PHASE3A_HASH_TAMPERED"):
            run_productive_normalization(tmp_path)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

# -----------------------------------------------------------------------------
# 16. Una identidad divergente bloquea
# -----------------------------------------------------------------------------
def test_16_divergent_identity_blocks(normalizer):
    p2c_data = json.load(open(os.path.join(P2C_DIR, "MSFT", "historical_fcff_series.json")))
    p2c_series = HistoricalFcffSeries(**p2c_data)
    p3a_data = json.load(open(os.path.join(P3A_DIR, "MCFT", "fcff_normalization_assessment.json")))
    p3a_ass = FcffNormalizationMethodAssessment(**p3a_data)

    res = normalizer.normalize("MSFT", p2c_series, "dummy", "dummy", p3a_ass, "dummy", "dummy")
    assert res.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert res.source_reconciliation_status == "IDENTITY_MISMATCH"
    assert res.normalized_fcff is None

# -----------------------------------------------------------------------------
# 17. Menos de cinco anos bloquea
# -----------------------------------------------------------------------------
def test_17_fewer_than_five_years_blocks(report):
    # NVDA has only 3 calculated years
    nvda = next(e for e in report.evaluations if e.ticker == "NVDA")
    assert nvda.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert len(nvda.years_used) == 3
    assert nvda.normalized_fcff is None
    assert any("Calculated years count (3) < required minimum (5)" in r for r in nvda.blocking_reasons)

# -----------------------------------------------------------------------------
# 18. Un hueco interno bloquea
# -----------------------------------------------------------------------------
def test_18_internal_gap_blocks(report):
    # MU has calculated years [2021, 2022, 2024, 2025] with 2023 missing -> gap
    mu = next(e for e in report.evaluations if e.ticker == "MU")
    assert mu.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert any("Non-contiguous history detected" in r for r in mu.blocking_reasons)
    assert mu.normalized_fcff is None

# -----------------------------------------------------------------------------
# 19. SYSTEMATIC_TAX_EXCLUSION bloquea
# -----------------------------------------------------------------------------
def test_19_systematic_tax_exclusion_blocks(report):
    mu = next(e for e in report.evaluations if e.ticker == "MU")
    assert mu.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert mu.normalized_fcff is None
    assert any("BLOCKED_SYSTEMATIC_TAX_EXCLUSION" in r for r in mu.blocking_reasons)

# -----------------------------------------------------------------------------
# 20. STRUCTURAL_BREAK_UNRESOLVED bloquea
# -----------------------------------------------------------------------------
def test_20_structural_break_unresolved_blocks(report):
    nvda = next(e for e in report.evaluations if e.ticker == "NVDA")
    assert nvda.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED
    assert nvda.normalized_fcff is None
    assert any("BLOCKED_STRUCTURAL_BREAK_UNRESOLVED" in r for r in nvda.blocking_reasons)

# -----------------------------------------------------------------------------
# 21. La politica no contiene tickers
# -----------------------------------------------------------------------------
def test_21_policy_contains_no_hardcoded_tickers():
    with open(POLICY_PATH, "r", encoding="utf-8") as f:
        content = f.read()
    for t in ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX", "IPI", "DUOL", "PLOW"]:
        assert t not in content, f"Hardcoded ticker {t} found in policy!"

# -----------------------------------------------------------------------------
# 22. Solo HISTORICAL_MEDIAN esta autorizado
# -----------------------------------------------------------------------------
def test_22_only_historical_median_authorized():
    with open(POLICY_PATH, "r", encoding="utf-8") as f:
        pol = json.load(f)
    assert pol["allowed_methods"] == ["HISTORICAL_MEDIAN"]

# -----------------------------------------------------------------------------
# 23. Ningun resultado se conecta al DCF
# -----------------------------------------------------------------------------
def test_23_no_result_connects_to_dcf(report):
    assert report.dcf_connection == "NOT_IMPLEMENTED"
    for e in report.evaluations:
        assert e.valuation_input_eligibility in (
            ValuationInputEligibilityEnum.ELIGIBLE_FOR_VALUATION_ADAPTATION,
            ValuationInputEligibilityEnum.NOT_AUTHORIZED
        )
        assert e.valuation_input_eligibility != "VALUATION_AUTHORIZED"
        assert e.valuation_input_eligibility != "DCF_CONNECTED"

# -----------------------------------------------------------------------------
# 24. ELIGIBLE_FOR_VALUATION_ADAPTATION no equivale a autorizacion DCF
# -----------------------------------------------------------------------------
def test_24_valuation_adaptation_is_not_dcf_authorization():
    val_enum_vals = {v.value for v in ValuationInputEligibilityEnum}
    assert "DCF_CONNECTED" not in val_enum_vals
    assert "VALUATION_AUTHORIZED" not in val_enum_vals
    assert ValuationInputEligibilityEnum.ELIGIBLE_FOR_VALUATION_ADAPTATION.value == "ELIGIBLE_FOR_VALUATION_ADAPTATION"

# -----------------------------------------------------------------------------
# 25. Las nueve series de Fase 2C permanecen intactas
# -----------------------------------------------------------------------------
def test_25_nine_phase2c_hashes_remain_intact():
    expected_p2c_hashes = {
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
    for ticker, exp_hash in expected_p2c_hashes.items():
        p = os.path.join(P2C_DIR, ticker, "historical_fcff_series.json")
        assert os.path.exists(p)
        with open(p, "rb") as f:
            actual_hash = hashlib.sha256(f.read()).hexdigest()
        assert actual_hash == exp_hash, f"Hash tampered for {ticker}: got {actual_hash}, expected {exp_hash}"
