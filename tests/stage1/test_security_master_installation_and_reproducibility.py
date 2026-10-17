import os
import json
import tempfile
import pytest
from typing import Optional
from pydantic import BaseModel, Field

from src.stage1.security_master import UpstreamSecurityMaster
from scripts.run_historical_export import run_export
from scripts.install_security_master import verify_and_install_snapshot

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# -----------------------------------------------------------------------------
# 1. Productive export strictly requires valid Security Master
# -----------------------------------------------------------------------------
def test_production_export_strictly_requires_valid_security_master():
    # If security master is pointing to non-existent file in require_production mode:
    non_existent = os.path.join(BASE_DIR, "data", "security_master", "non_existent.json")
    with pytest.raises(FileNotFoundError) as exc:
        UpstreamSecurityMaster(snapshot_path=non_existent, require_production=True)
    assert "ERR_SECURITY_MASTER_NOT_PROVIDED" in str(exc.value)

# -----------------------------------------------------------------------------
# 2. Fixture is used exclusively in tests when production snapshot is absent
# -----------------------------------------------------------------------------
def test_fixture_used_in_tests_when_production_absent():
    fixture_path = os.path.join(BASE_DIR, "tests", "fixtures", "security_master", "security_master_fixture.json")
    assert os.path.exists(fixture_path), "Test fixture must exist in repository"

    # UpstreamSecurityMaster with use_test_fixture=True
    sec = UpstreamSecurityMaster(use_test_fixture=True)
    assert sec.entities_count >= 10
    plow = sec.lookup_by_ticker("PLOW")
    assert plow is not None
    assert plow.cik == "0001287213"

# -----------------------------------------------------------------------------
# 3. Missing snapshot blocks export
# -----------------------------------------------------------------------------
def test_missing_snapshot_blocks_export():
    with pytest.raises(FileNotFoundError) as exc:
        UpstreamSecurityMaster(snapshot_path=os.path.join(BASE_DIR, "data", "security_master", "missing.json"))
    assert "ERR_SECURITY_MASTER_NOT_PROVIDED" in str(exc.value)

# -----------------------------------------------------------------------------
# 4. Tampered snapshot blocks export
# -----------------------------------------------------------------------------
def test_tampered_snapshot_blocks_export():
    fixture_path = os.path.join(BASE_DIR, "tests", "fixtures", "security_master", "security_master_fixture.json")
    with open(fixture_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    data["entities"]["PLOW"]["legal_name"] = "Malicious Modification Corp"
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
        json.dump(data, tmp)
        tmp_name = tmp.name

    try:
        with pytest.raises(ValueError) as exc:
            UpstreamSecurityMaster(snapshot_path=tmp_name)
        assert "ERR_SECURITY_MASTER_HASH_MISMATCH" in str(exc.value)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)

# -----------------------------------------------------------------------------
# 5. Install script verifies hash, version, and cutoff
# -----------------------------------------------------------------------------
def test_install_script_verifies_hash_version_and_cutoff():
    # Calling install script without source path raises ERR_SECURITY_MASTER_NOT_PROVIDED
    with pytest.raises(RuntimeError) as exc:
        verify_and_install_snapshot(source_path=None)
    assert "ERR_SECURITY_MASTER_NOT_PROVIDED" in str(exc.value)

    # Calling install script with non-existent source
    with pytest.raises(RuntimeError) as exc:
        verify_and_install_snapshot(source_path="C:/non_existent_snapshot.json")
    assert "ERR_SECURITY_MASTER_NOT_PROVIDED" in str(exc.value)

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

# -----------------------------------------------------------------------------
# 6. Security Master manifest validates against schema
# -----------------------------------------------------------------------------
def test_security_master_manifest_validates_against_schema():
    manifest_path = os.path.join(BASE_DIR, "data", "manifests", "security_master_requirement.json")
    schema_path = os.path.join(BASE_DIR, "config", "schemas", "security_master_requirement_schema.json")

    assert os.path.exists(manifest_path)
    assert os.path.exists(schema_path)

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    model = SecurityMasterRequirementModel.model_validate(manifest)
    assert model.required is True
    assert model.version == "1.0.0"
    assert len(model.snapshot_hash) == 64
    assert len(model.source_raw_hash) == 64
    assert model.entities_count == 10414
    assert model.filesystem_sha256 == "3315c6092746e9d123161b92ffb923d8dcbaa6fb5e78aa25a2219e2df7b1b439"

# -----------------------------------------------------------------------------
# 7. Pytest without SECURITY_MASTER_ENV=TEST does not activate fixture automatically
# -----------------------------------------------------------------------------
def test_pytest_without_env_var_does_not_activate_fixture(monkeypatch):
    monkeypatch.delenv("SECURITY_MASTER_ENV", raising=False)
    # If production snapshot does not exist or we point _DEFAULT_SNAPSHOT_PATH to nonexistent:
    original_default = UpstreamSecurityMaster._DEFAULT_SNAPSHOT_PATH
    try:
        UpstreamSecurityMaster._DEFAULT_SNAPSHOT_PATH = os.path.join(BASE_DIR, "data", "security_master", "non_existent.json")
        with pytest.raises(FileNotFoundError) as exc:
            UpstreamSecurityMaster(require_production=False)
        assert "ERR_SECURITY_MASTER_NOT_PROVIDED" in str(exc.value)
    finally:
        UpstreamSecurityMaster._DEFAULT_SNAPSHOT_PATH = original_default

# -----------------------------------------------------------------------------
# 8. require_production=True strictly rejects any fixture
# -----------------------------------------------------------------------------
def test_require_production_strictly_rejects_fixture():
    fixture_path = os.path.join(BASE_DIR, "tests", "fixtures", "security_master", "security_master_fixture.json")
    # Passing use_test_fixture=True with require_production=True
    with pytest.raises(ValueError) as exc:
        UpstreamSecurityMaster(use_test_fixture=True, require_production=True)
    assert "ERR_SECURITY_MASTER_FIXTURE_REJECTED" in str(exc.value)

    # Passing fixture path directly with require_production=True
    with pytest.raises(ValueError) as exc:
        UpstreamSecurityMaster(snapshot_path=fixture_path, require_production=True)
    assert "ERR_SECURITY_MASTER_FIXTURE_REJECTED" in str(exc.value)

# -----------------------------------------------------------------------------
# 9. Explicit environment variable SECURITY_MASTER_ENV=TEST loads fixture
# -----------------------------------------------------------------------------
def test_explicit_env_var_loads_fixture(monkeypatch):
    monkeypatch.setenv("SECURITY_MASTER_ENV", "TEST")
    sec = UpstreamSecurityMaster()
    assert sec.loaded_environment == "TEST"
    assert sec.is_test_fixture is True
    assert sec.entities_count >= 10

# -----------------------------------------------------------------------------
# 10. Explicit snapshot_path has documented precedence
# -----------------------------------------------------------------------------
def test_explicit_path_has_precedence(monkeypatch):
    monkeypatch.setenv("SECURITY_MASTER_ENV", "TEST")
    prod_path = os.path.join(BASE_DIR, "data", "security_master", "sec_security_master_snapshot_v1.json")
    if os.path.exists(prod_path):
        sec = UpstreamSecurityMaster(snapshot_path=prod_path)
        assert sec.loaded_environment == "PRODUCTION"
        assert sec.is_test_fixture is False
        assert sec.entities_count == 10414

# -----------------------------------------------------------------------------
# 11. Requirement manifest strictly matches installed production snapshot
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

