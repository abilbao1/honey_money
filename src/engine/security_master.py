import os
import json
import hashlib
from enum import Enum
from typing import Optional, Dict
from pydantic import BaseModel, ConfigDict

class IdentityValidationStatusEnum(str, Enum):
    IDENTITY_VERIFIED = "IDENTITY_VERIFIED"
    TICKER_MISMATCH = "TICKER_MISMATCH"
    CIK_MISMATCH = "CIK_MISMATCH"
    ENTITY_MISMATCH = "ENTITY_MISMATCH"
    UNRESOLVED = "UNRESOLVED"

class CanonicalSecurityIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canonical_ticker: str
    canonical_cik: str
    canonical_entity_name: str

class IdentityValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: IdentityValidationStatusEnum
    requested_ticker: str
    requested_cik: Optional[str] = None
    contract_ticker: str
    contract_cik: str
    canonical_ticker: Optional[str] = None
    canonical_cik: Optional[str] = None
    canonical_entity_name: Optional[str] = None
    contract_owner_ticker: Optional[str] = None
    contract_owner_entity_name: Optional[str] = None
    is_valid: bool
    diagnostic_message: str

class SecurityMaster:
    """
    Canonical Security Master for federales.
    Dynamically loads and cryptographically verifies the SEC official Security Master snapshot.
    Does not depend on a closed hardcoded list of tickers.
    Prevents directory path or self-declared contract attributes from spoofing entities.
    """

    _BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    _DEFAULT_SNAPSHOT_PATH = os.path.join(
        _BASE_DIR,
        "data", "security_master", "sec_security_master_snapshot_v1.json"
    )
    _FIXTURE_PATH = os.path.join(
        _BASE_DIR,
        "tests", "fixtures", "security_master", "security_master_fixture.json"
    )

    _snapshot_path: str = _DEFAULT_SNAPSHOT_PATH
    _entities_by_ticker: Dict[str, CanonicalSecurityIdentity] = {}
    _entities_by_cik: Dict[str, CanonicalSecurityIdentity] = {}
    version: str = "1.0.0"
    snapshot_id: str = "sec_security_master_20260904_v1"
    data_cutoff: str = "2026-09-04T00:00:00Z"
    snapshot_hash: str = ""
    entities_count: int = 0
    _loaded: bool = False

    loaded_environment: str = ""
    is_test_fixture: bool = False

    @classmethod
    def set_snapshot_path(cls, path: str) -> None:
        cls._snapshot_path = path
        cls._loaded = False
        cls.load_and_validate_snapshot()

    @classmethod
    def load_and_validate_snapshot(
        cls,
        snapshot_path: Optional[str] = None,
        require_production: bool = False,
        use_test_fixture: bool = False,
    ) -> None:
        # Precedence:
        # 1. require_production=True strictly forbids test fixture
        if require_production:
            if use_test_fixture:
                raise ValueError("ERR_SECURITY_MASTER_FIXTURE_REJECTED: Test fixture cannot be used when require_production=True.")
            if snapshot_path:
                if os.path.abspath(snapshot_path) == os.path.abspath(cls._FIXTURE_PATH):
                    raise ValueError("ERR_SECURITY_MASTER_FIXTURE_REJECTED: Test fixture path rejected when require_production=True.")
                path = snapshot_path
            else:
                path = cls._DEFAULT_SNAPSHOT_PATH
        else:
            # 2. Explicit snapshot_path has highest non-production precedence
            if snapshot_path:
                path = snapshot_path
            elif use_test_fixture:
                path = cls._FIXTURE_PATH
            elif os.environ.get("SECURITY_MASTER_ENV") == "TEST":
                path = cls._FIXTURE_PATH
            elif os.path.exists(cls._snapshot_path) and cls._snapshot_path != cls._DEFAULT_SNAPSHOT_PATH:
                path = cls._snapshot_path
            else:
                # pytest presence alone does NOT trigger fixture
                path = cls._DEFAULT_SNAPSHOT_PATH

        if not os.path.exists(path):
            raise FileNotFoundError(
                f"ERR_SECURITY_MASTER_NOT_PROVIDED: Canonical Security Master snapshot not found at: {path}. "
                "For production runs, install the verified snapshot with scripts/install_security_master.py."
            )

        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        expected_hash = data.get("snapshot_hash")
        if not expected_hash:
            raise ValueError("ERR_SECURITY_MASTER_HASH_MISMATCH: Security Master snapshot corrupted: missing snapshot_hash.")

        # Cryptographic verification of snapshot content integrity
        data_copy = dict(data)
        data_copy["snapshot_hash"] = None
        canonical_bytes = json.dumps(data_copy, sort_keys=True, indent=2).encode("utf-8")
        calculated_hash = hashlib.sha256(canonical_bytes).hexdigest()

        if calculated_hash != expected_hash:
            raise ValueError(
                f"ERR_SECURITY_MASTER_HASH_MISMATCH: Snapshot hash mismatch! "
                f"Calculated: {calculated_hash}, Expected: {expected_hash}. Snapshot has been tampered with."
            )

        cls.version = data.get("version", "")
        if cls.version != "1.0.0":
            raise ValueError(
                f"ERR_SECURITY_MASTER_VERSION_MISMATCH: Incompatible Security Master version '{cls.version}', expected '1.0.0'."
            )
        cls.snapshot_id = data.get("snapshot_id", "")
        cls.data_cutoff = data.get("data_cutoff", "")
        cls.snapshot_hash = expected_hash
        cls.entities_count = data.get("entities_count", 0)

        is_fixture = (
            os.path.abspath(path) == os.path.abspath(cls._FIXTURE_PATH)
            or cls.snapshot_id.startswith("sec_security_master_fixture")
            or cls.entities_count < 1000
        )
        if require_production and is_fixture:
            raise ValueError(
                "ERR_SECURITY_MASTER_FIXTURE_REJECTED: Test fixture cannot be used when require_production=True."
            )

        if is_fixture:
            cls.loaded_environment = "TEST"
            cls.is_test_fixture = True
        else:
            cls.loaded_environment = "PRODUCTION"
            cls.is_test_fixture = False
            req_path = os.path.join(cls._BASE_DIR, "data", "manifests", "security_master_requirement.json")
            if os.path.exists(req_path):
                with open(req_path, "r", encoding="utf-8") as rf:
                    req = json.load(rf)
                if req.get("snapshot_hash") and expected_hash != req["snapshot_hash"]:
                    raise ValueError(
                        f"ERR_SECURITY_MASTER_HASH_MISMATCH: Snapshot hash {expected_hash} does not match requirement {req['snapshot_hash']}."
                    )
                if req.get("version") and cls.version != req["version"]:
                    raise ValueError(
                        f"ERR_SECURITY_MASTER_VERSION_MISMATCH: Snapshot version {cls.version} does not match requirement {req['version']}."
                    )

        cls._entities_by_ticker.clear()
        cls._entities_by_cik.clear()

        raw_entities = data.get("entities", {})
        for t, info in raw_entities.items():
            norm_ticker = t.strip().upper()
            norm_cik = str(info.get("cik", "")).strip().zfill(10)
            name = info.get("legal_name", "")
            identity = CanonicalSecurityIdentity(
                canonical_ticker=norm_ticker,
                canonical_cik=norm_cik,
                canonical_entity_name=name,
            )
            cls._entities_by_ticker[norm_ticker] = identity
            cls._entities_by_cik[norm_cik] = identity

        cls._loaded = True

    @classmethod
    def _ensure_loaded(cls) -> None:
        if not cls._loaded:
            cls.load_and_validate_snapshot()

    @classmethod
    def lookup_by_ticker(cls, ticker: str) -> Optional[CanonicalSecurityIdentity]:
        cls._ensure_loaded()
        if not ticker:
            return None
        return cls._entities_by_ticker.get(ticker.strip().upper())

    @classmethod
    def lookup_by_cik(cls, cik: str) -> Optional[CanonicalSecurityIdentity]:
        cls._ensure_loaded()
        if not cik:
            return None
        norm_cik = str(cik).strip().zfill(10)
        return cls._entities_by_cik.get(norm_cik)

    @classmethod
    def validate_triple_identity(
        cls,
        requested_ticker: str,
        contract_ticker: str,
        contract_cik: str,
        requested_cik: Optional[str] = None,
    ) -> IdentityValidationResult:
        """
        Validates triple independent identities:
        1. requested_identity (ticker & optional expected CIK)
        2. contract_identity (lineage ticker & CIK declared in contract)
        3. canonical_security_master_identity (official SEC ticker-to-CIK record)

        Enforces:
        - requested_ticker == contract_ticker
        - requested_cik == contract_cik (if requested_cik provided)
        - contract_ticker == canonical_ticker
        - contract_cik == canonical_cik
        """
        cls._ensure_loaded()

        req_t = (requested_ticker or "").strip().upper()
        con_t = (contract_ticker or "").strip().upper()
        con_c = str(contract_cik or "").strip().zfill(10)
        req_c = str(requested_cik or "").strip().zfill(10) if requested_cik else None

        canonical = cls.lookup_by_ticker(req_t)
        can_cik = canonical.canonical_cik if canonical else None
        can_name = canonical.canonical_entity_name if canonical else None

        # Determine who actually owns the contract CIK
        contract_owner = cls.lookup_by_cik(con_c)
        owner_ticker = contract_owner.canonical_ticker if contract_owner else "UNKNOWN_TICKER"
        owner_name = contract_owner.canonical_entity_name if contract_owner else "Unknown Entity"

        # Check 1: requested_ticker in Security Master
        if not canonical:
            return IdentityValidationResult(
                status=IdentityValidationStatusEnum.UNRESOLVED,
                requested_ticker=req_t,
                requested_cik=req_c,
                contract_ticker=con_t,
                contract_cik=con_c,
                canonical_ticker=None,
                canonical_cik=None,
                canonical_entity_name=None,
                contract_owner_ticker=owner_ticker,
                contract_owner_entity_name=owner_name,
                is_valid=False,
                diagnostic_message=f"ERR_TICKER_CIK_MISMATCH: Requested ticker '{req_t}' not found in canonical SEC Security Master.",
            )

        # Check 2: requested_ticker == contract_ticker
        if req_t != con_t:
            return IdentityValidationResult(
                status=IdentityValidationStatusEnum.TICKER_MISMATCH,
                requested_ticker=req_t,
                requested_cik=req_c,
                contract_ticker=con_t,
                contract_cik=con_c,
                canonical_ticker=canonical.canonical_ticker,
                canonical_cik=can_cik,
                canonical_entity_name=can_name,
                contract_owner_ticker=owner_ticker,
                contract_owner_entity_name=owner_name,
                is_valid=False,
                diagnostic_message=f"ERR_TICKER_CIK_MISMATCH: Contract ticker '{con_t}' does not match requested ticker '{req_t}'.",
            )

        # Check 3: requested_cik == contract_cik (if requested_cik provided)
        if req_c and con_c != req_c:
            return IdentityValidationResult(
                status=IdentityValidationStatusEnum.CIK_MISMATCH,
                requested_ticker=req_t,
                requested_cik=req_c,
                contract_ticker=con_t,
                contract_cik=con_c,
                canonical_ticker=canonical.canonical_ticker,
                canonical_cik=can_cik,
                canonical_entity_name=can_name,
                contract_owner_ticker=owner_ticker,
                contract_owner_entity_name=owner_name,
                is_valid=False,
                diagnostic_message=f"ERR_TICKER_CIK_MISMATCH: Contract CIK '{con_c}' does not match requested CIK '{req_c}'.",
            )

        # Check 4: contract_cik == canonical_cik from Security Master
        if con_c != can_cik.zfill(10):
            return IdentityValidationResult(
                status=IdentityValidationStatusEnum.ENTITY_MISMATCH,
                requested_ticker=req_t,
                requested_cik=req_c,
                contract_ticker=con_t,
                contract_cik=con_c,
                canonical_ticker=canonical.canonical_ticker,
                canonical_cik=can_cik,
                canonical_entity_name=can_name,
                contract_owner_ticker=owner_ticker,
                contract_owner_entity_name=owner_name,
                is_valid=False,
                diagnostic_message=(
                    f"ERR_TICKER_CIK_MISMATCH: Entity Identity Mismatch! "
                    f"Requested ticker '{req_t}' corresponds to canonical CIK '{can_cik}' ({can_name}), "
                    f"but contract contains CIK '{con_c}' which belongs to '{owner_name}' ({owner_ticker})."
                ),
            )

        # All 3 identity sources match identically
        return IdentityValidationResult(
            status=IdentityValidationStatusEnum.IDENTITY_VERIFIED,
            requested_ticker=req_t,
            requested_cik=req_c,
            contract_ticker=con_t,
            contract_cik=con_c,
            canonical_ticker=canonical.canonical_ticker,
            canonical_cik=can_cik,
            canonical_entity_name=can_name,
            contract_owner_ticker=canonical.canonical_ticker,
            contract_owner_entity_name=can_name,
            is_valid=True,
            diagnostic_message=f"IDENTITY_VERIFIED: {req_t} <-> CIK {can_cik} ({can_name}) matches across requested, contract, and Security Master.",
        )
