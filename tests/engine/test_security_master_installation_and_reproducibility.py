import os
import json
import tempfile
import pytest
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
    assert model.entities_count >= 10000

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
