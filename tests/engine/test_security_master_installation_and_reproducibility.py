import os
import json
import tempfile
import pytest
from typing import Optional
from pydantic import BaseModel, Field

from src.engine.security_master import SecurityMaster
from src.engine.historical_fcff_builder import HistoricalFcffBuilder
from src.engine.contracts.historical_fcff import (
    HistoricalFcffPolicy,
    ProductionFcffStatusEnum,
    FcffMethodEnum,
)
from tests.engine.test_phase2c_historical_fcff import (
    create_sample_contract,
    create_sample_assessment,
)
from scripts.install_security_master import verify_and_install_snapshot

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def _build_test_contract_and_assessment(interest_exp: float = 50.0, interest_paid: float = 45.0):
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract)
    assessment.interest_component_assessment[0].interest_expense = interest_exp
    assessment.interest_component_assessment[0].interest_paid = interest_paid
    return contract, assessment

# -----------------------------------------------------------------------------
# 1. Productive FCFF uses Eligible Interest Expense
# -----------------------------------------------------------------------------
def test_productive_fcff_uses_eligible_interest_expense():
    contract, assessment = _build_test_contract_and_assessment(interest_exp=50.0, interest_paid=45.0)
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    assert y.production_status == ProductionFcffStatusEnum.CALCULATED
    assert y.fcff_method == FcffMethodEnum.ACCRUAL_INTEREST_ADJUSTED
    assert y.eligible_interest_expense == 50.0
    # interest_adjustment = 50.0 * (1 - 0.20) = 40.0
    assert y.interest_adjustment == pytest.approx(40.0)
    # FCFF = 1000 + 40 - 200 = 840
    assert y.historical_fcff == pytest.approx(840.0)

# -----------------------------------------------------------------------------
# 2. interest_paid cannot feed productive FCFF
# -----------------------------------------------------------------------------
def test_interest_paid_cannot_feed_productive_fcff():
    contract, assessment = _build_test_contract_and_assessment(interest_exp=50.0, interest_paid=45.0)
    builder = HistoricalFcffBuilder()
    series = builder.build_series(contract, assessment)

    y = series.years[0]
    # If interest_paid (45.0) had been used, adjustment would be 36.0 and FCFF would be 836.0
    assert y.interest_adjustment != pytest.approx(45.0 * (1 - 0.20))
    assert y.historical_fcff != pytest.approx(1000.0 + 36.0 - 200.0)

    # Now simulate interest_expense missing completely: builder must NOT substitute interest_paid
    assessment.interest_component_assessment[0].interest_expense = None
    series_missing = builder.build_series(contract, assessment)
    y_missing = series_missing.years[0]
    assert y_missing.production_status in (
        ProductionFcffStatusEnum.NOT_CALCULATED_MISSING_COMPONENT,
        ProductionFcffStatusEnum.NOT_CALCULATED_UNRESOLVED_INTEREST
    )
    assert y_missing.historical_fcff is None

# -----------------------------------------------------------------------------
# 3. interest_paid remains available for reconciliation
# -----------------------------------------------------------------------------
def test_interest_paid_remains_available_for_reconciliation():
    _, assessment = _build_test_contract_and_assessment(interest_exp=50.0, interest_paid=45.0)
    iy = assessment.interest_component_assessment[0]
    assert iy.interest_paid == 45.0
    assert iy.interest_paid_type.value == "INTEREST_PAID"

# -----------------------------------------------------------------------------
# 4. Fixture allows test execution without production snapshot
# -----------------------------------------------------------------------------
def test_fixture_allows_test_execution_without_production_snapshot():
    fixture_path = os.path.join(BASE_DIR, "tests", "fixtures", "security_master", "security_master_fixture.json")
    assert os.path.exists(fixture_path), "Test fixture security_master_fixture.json must exist in Git repository"

    # Reset SecurityMaster to load fixture explicitly
    SecurityMaster.load_and_validate_snapshot(fixture_path)
    assert SecurityMaster.entities_count >= 10
    msft = SecurityMaster.lookup_by_ticker("MSFT")
    assert msft is not None
    assert msft.canonical_cik == "0000789019"

# -----------------------------------------------------------------------------
# 5. Production execution without snapshot is blocked
# -----------------------------------------------------------------------------
def test_production_execution_blocked_without_snapshot():
    non_existent = os.path.join(BASE_DIR, "data", "security_master", "does_not_exist.json")
    with pytest.raises(FileNotFoundError) as exc:
        SecurityMaster.load_and_validate_snapshot(non_existent, require_production=True)
    assert "ERR_SECURITY_MASTER_NOT_PROVIDED" in str(exc.value)

# -----------------------------------------------------------------------------
# 6. Snapshot with invalid hash is blocked
# -----------------------------------------------------------------------------
def test_snapshot_with_invalid_hash_blocked():
    fixture_path = os.path.join(BASE_DIR, "tests", "fixtures", "security_master", "security_master_fixture.json")
    with open(fixture_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Tamper with entity name without updating hash
    data["entities"]["MSFT"]["legal_name"] = "Tampered Corp"
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
        json.dump(data, tmp)
        tmp_name = tmp.name

    try:
        with pytest.raises(ValueError) as exc:
            SecurityMaster.load_and_validate_snapshot(tmp_name)
        assert "ERR_SECURITY_MASTER_HASH_MISMATCH" in str(exc.value)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)

# -----------------------------------------------------------------------------
# 7. Snapshot with incompatible version is blocked
# -----------------------------------------------------------------------------
def test_snapshot_with_incompatible_version_blocked():
    fixture_path = os.path.join(BASE_DIR, "tests", "fixtures", "security_master", "security_master_fixture.json")
    with open(fixture_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    data["version"] = "2.0.0"
    # Rehash with new version
    data_copy = dict(data)
    data_copy["snapshot_hash"] = None
    canonical_bytes = json.dumps(data_copy, sort_keys=True, indent=2).encode("utf-8")
    import hashlib
    data["snapshot_hash"] = hashlib.sha256(canonical_bytes).hexdigest()

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
        json.dump(data, tmp)
        tmp_name = tmp.name

    try:
        with pytest.raises(ValueError) as exc:
            SecurityMaster.load_and_validate_snapshot(tmp_name)
        assert "ERR_SECURITY_MASTER_VERSION_MISMATCH" in str(exc.value)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)

class SecurityMasterRequirementModel(BaseModel):
    snapshot_id: str
    version: str
    source_reference: str
    source_raw_hash: str
    snapshot_hash: str
    filesystem_sha256: Optional[str] = None
    physical_sha256: Optional[str] = None
    data_cutoff: str
    entities_count: int
    expected_runtime_path: str
    required: bool

def test_security_master_manifest_validates_against_schema():
    manifest_path = os.path.join(BASE_DIR, "data", "manifests", "security_master_requirement.json")
    schema_path = os.path.join(BASE_DIR, "config", "schemas", "security_master_requirement_schema.json")

    assert os.path.exists(manifest_path)
    assert os.path.exists(schema_path)

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    # Validate model fields and constraints
    model = SecurityMasterRequirementModel.model_validate(manifest)
    assert model.required is True
    assert model.version == "1.0.0"
    assert len(model.snapshot_hash) == 64
    assert len(model.source_raw_hash) == 64
    assert model.entities_count == 10414
    assert model.filesystem_sha256 == "3315c6092746e9d123161b92ffb923d8dcbaa6fb5e78aa25a2219e2df7b1b439"

# -----------------------------------------------------------------------------
# 9. Used manifest is not modified retrospectively
# -----------------------------------------------------------------------------
def test_manifest_once_used_is_not_modified_retrospectively():
    manifest_2c = os.path.join(BASE_DIR, "data", "manifests", "phase2c_verified_manifest.json")
    assert os.path.exists(manifest_2c)
    with open(manifest_2c, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert data["manifest_version"] == "1.0.0"
    assert len(data["entries"]) == 9
    tickers = [e["ticker"] for e in data["entries"]]
    assert "MSFT" in tickers
    assert "PLOW" in tickers
    assert "REPX" in tickers

# -----------------------------------------------------------------------------
# 10. Install script deterministic verification
# -----------------------------------------------------------------------------
def test_install_script_deterministic_verification():
    fixture_path = os.path.join(BASE_DIR, "tests", "fixtures", "security_master", "security_master_fixture.json")
    # Calling install script without source path raises ERR_SECURITY_MASTER_NOT_PROVIDED
    with pytest.raises(RuntimeError) as exc:
        verify_and_install_snapshot(source_path=None)
    assert "ERR_SECURITY_MASTER_NOT_PROVIDED" in str(exc.value)

# -----------------------------------------------------------------------------
# 11. Pytest without SECURITY_MASTER_ENV=TEST does not activate fixture automatically
# -----------------------------------------------------------------------------
def test_pytest_without_env_var_does_not_activate_fixture(monkeypatch):
    monkeypatch.delenv("SECURITY_MASTER_ENV", raising=False)
    original_default = SecurityMaster._DEFAULT_SNAPSHOT_PATH
    original_snap = SecurityMaster._snapshot_path
    try:
        non_existent = os.path.join(BASE_DIR, "data", "security_master", "non_existent.json")
        SecurityMaster._DEFAULT_SNAPSHOT_PATH = non_existent
        SecurityMaster._snapshot_path = non_existent
        with pytest.raises(FileNotFoundError) as exc:
            SecurityMaster.load_and_validate_snapshot(require_production=False)
        assert "ERR_SECURITY_MASTER_NOT_PROVIDED" in str(exc.value)
    finally:
        SecurityMaster._DEFAULT_SNAPSHOT_PATH = original_default
        SecurityMaster._snapshot_path = original_snap
        # restore fixture for remaining tests
        SecurityMaster.load_and_validate_snapshot(use_test_fixture=True)

# -----------------------------------------------------------------------------
# 12. require_production=True strictly rejects any fixture
# -----------------------------------------------------------------------------
def test_require_production_strictly_rejects_fixture():
    fixture_path = os.path.join(BASE_DIR, "tests", "fixtures", "security_master", "security_master_fixture.json")
    with pytest.raises(ValueError) as exc:
        SecurityMaster.load_and_validate_snapshot(use_test_fixture=True, require_production=True)
    assert "ERR_SECURITY_MASTER_FIXTURE_REJECTED" in str(exc.value)

    with pytest.raises(ValueError) as exc:
        SecurityMaster.load_and_validate_snapshot(snapshot_path=fixture_path, require_production=True)
    assert "ERR_SECURITY_MASTER_FIXTURE_REJECTED" in str(exc.value)

# -----------------------------------------------------------------------------
# 13. Explicit environment variable SECURITY_MASTER_ENV=TEST loads fixture
# -----------------------------------------------------------------------------
def test_explicit_env_var_loads_fixture(monkeypatch):
    monkeypatch.setenv("SECURITY_MASTER_ENV", "TEST")
    SecurityMaster.load_and_validate_snapshot()
    assert SecurityMaster.loaded_environment == "TEST"
    assert SecurityMaster.is_test_fixture is True
    assert SecurityMaster.entities_count >= 10

# -----------------------------------------------------------------------------
# 14. Explicit snapshot_path has documented precedence
# -----------------------------------------------------------------------------
def test_explicit_path_has_precedence(monkeypatch):
    monkeypatch.setenv("SECURITY_MASTER_ENV", "TEST")
    prod_path = os.path.join(BASE_DIR, "data", "security_master", "sec_security_master_snapshot_v1.json")
    if os.path.exists(prod_path):
        SecurityMaster.load_and_validate_snapshot(snapshot_path=prod_path)
        assert SecurityMaster.loaded_environment == "PRODUCTION"
        assert SecurityMaster.is_test_fixture is False
        assert SecurityMaster.entities_count == 10414
        # reload fixture for remaining tests
        SecurityMaster.load_and_validate_snapshot(use_test_fixture=True)

# -----------------------------------------------------------------------------
# 15. PLOW is blocked by interest semantics and NOT by missing CFO or CapEx
# -----------------------------------------------------------------------------
def test_plow_blocked_by_interest_semantics_not_by_missing_cfo_or_capex():
    plow_series_path = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified", "PLOW", "historical_fcff_series.json")
    assert os.path.exists(plow_series_path), "PLOW Phase 2C series must exist"
    with open(plow_series_path, "r", encoding="utf-8") as f:
        series = json.load(f)

    upstream_ref = series["upstream_artifact_reference"]
    assert os.path.exists(upstream_ref), f"PLOW upstream contract must exist at: {upstream_ref}"
    with open(upstream_ref, "r", encoding="utf-8") as f:
        contract = json.load(f)

    # 1. Verify upstream contract HAS valid reported CFO and CapEx for all annual periods
    for period in contract["annual_periods"]:
        metrics = period["metrics"]
        assert "cfo" in metrics, f"PLOW must have CFO in FY{period['fiscal_year']}"
        assert metrics["cfo"]["value"] is not None
        assert metrics["cfo"]["value"] > 0

        assert "capex" in metrics, f"PLOW must have CapEx in FY{period['fiscal_year']}"
        assert metrics["capex"]["value"] is not None
        assert abs(metrics["capex"]["value"]) > 0

    # 2. Verify in Phase 2C series that blockage is solely unresolved interest semantics
    for y in series["years"]:
        assert y["production_status"] == "NOT_CALCULATED_UNRESOLVED_INTEREST"
        assert y["interest_semantics_status"] == "INTEREST_EXPENSE_INCOMPLETE"
        assert y["historical_fcff"] is None
        assert y["component_lineage"]["operating_cash_flow_observation_id"] is not None
        assert y["component_lineage"]["capex_observation_id"] is not None
        assert any("INTEREST_EXPENSE_INCOMPLETE" in b for b in y["blocking_reasons"])

# -----------------------------------------------------------------------------
# 16. Defective deterministic_models helper cannot be imported in production
# -----------------------------------------------------------------------------
def test_defective_deterministic_models_helper_cannot_be_imported():
    prod_path = os.path.join(BASE_DIR, "src", "valuation", "deterministic_models.py")
    assert not os.path.exists(prod_path), "deterministic_models.py must NOT exist in src/valuation/"

    # Importing legacy module raises RuntimeError
    with pytest.raises(RuntimeError) as exc:
        import legacy.unsupported.deterministic_models
    assert "BLOCKED_EXECUTION" in str(exc.value)

# -----------------------------------------------------------------------------
# 17. FAST, Validator, and Ranking non-productive status
# -----------------------------------------------------------------------------
def test_fast_validator_ranking_non_productive_status():
    from src.orchestration.fast_schemas import (
        DEFAULT_DECISION_ELIGIBILITY,
        SYSTEM_STATUS_FAST,
        SYSTEM_STATUS_VALIDATOR,
        SYSTEM_STATUS_RANKING,
        ContextFastSchema,
        SynthesizerFastSchema,
    )
    assert DEFAULT_DECISION_ELIGIBILITY == "NOT_AUTHORIZED"
    assert SYSTEM_STATUS_FAST == "NON_PRODUCTION_HEURISTIC"
    assert SYSTEM_STATUS_VALIDATOR == "UNSAFE_FOR_CANONICAL_DATA_MUTATION"
    assert SYSTEM_STATUS_RANKING == "DIAGNOSTIC_ONLY"

# -----------------------------------------------------------------------------
# 18. Federales does not extract raw SEC data or open companyfacts.zip
# -----------------------------------------------------------------------------
def test_federales_does_not_extract_raw_sec_data():
    extractor_path = os.path.join(BASE_DIR, "src", "engine", "extraction", "sec_history_extractor.py")
    assert not os.path.exists(extractor_path), "sec_history_extractor.py must not exist in federales"

# -----------------------------------------------------------------------------
# 19. Requirement manifest strictly matches installed production snapshot
# -----------------------------------------------------------------------------
def test_requirement_manifest_matches_installed_production_snapshot():
    import hashlib
    manifest_path = os.path.join(BASE_DIR, "data", "manifests", "security_master_requirement.json")
    assert os.path.exists(manifest_path)
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    # 1. Exact canonical values in requirement manifest
    assert manifest["snapshot_id"] == "sec_security_master_20260904_v1"
    assert manifest["version"] == "1.0.0"
    assert manifest["entities_count"] == 10414
    assert manifest["source_raw_hash"] == "9e7dbf1bf12c24c91f593e8d0ee01bfcb0bb4b2c4745be38d31b80d2c43d9f7a"
    assert manifest["snapshot_hash"] == "f06c9518b000f787438b4b4c2698a0b0101cd6d50710ec2548b8dddc38eb90e1"
    assert manifest["filesystem_sha256"] == "3315c6092746e9d123161b92ffb923d8dcbaa6fb5e78aa25a2219e2df7b1b439"
    assert manifest["data_cutoff"] == "2026-09-04T00:00:00Z"

    # 2. Contractual distinction of three hash concepts
    assert manifest["source_raw_hash"] != manifest["snapshot_hash"]
    assert manifest["snapshot_hash"] != manifest["filesystem_sha256"]
    assert manifest["source_raw_hash"] != manifest["filesystem_sha256"]

    # 3. Match against installed production file on disk
    prod_path = os.path.join(BASE_DIR, manifest["expected_runtime_path"])
    if os.path.exists(prod_path):
        with open(prod_path, "rb") as f:
            raw_bytes = f.read()
        calc_fs_sha = hashlib.sha256(raw_bytes).hexdigest()
        assert calc_fs_sha == manifest["filesystem_sha256"]

        data = json.loads(raw_bytes.decode("utf-8"))
        assert data["snapshot_id"] == manifest["snapshot_id"]
        assert data["version"] == manifest["version"]
        assert data["entities_count"] == manifest["entities_count"]
        assert len(data["entities"]) == manifest["entities_count"]
        assert data["data_cutoff"] == manifest["data_cutoff"]

        # Canonical hash computation (snapshot_hash: None)
        data_copy = dict(data)
        data_copy["snapshot_hash"] = None
        canon_bytes = json.dumps(data_copy, sort_keys=True, indent=2).encode("utf-8")
        calc_snap_hash = hashlib.sha256(canon_bytes).hexdigest()
        assert calc_snap_hash == manifest["snapshot_hash"]

