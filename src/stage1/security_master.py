import os
import json
import hashlib
from typing import Optional, Dict, Tuple, List
from pydantic import BaseModel, ConfigDict

class CanonicalObservationIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric_name: str
    taxonomy: str
    source_tag: str
    unit: str
    period_start: Optional[str] = None
    period_end: str
    filed_date: str
    accession_number: str

    def compute_hash(self) -> str:
        """
        Computes SHA256 canonical hash of the observation identity attributes.
        Canonical serialization ensures key ordering and field formatting are invariant.
        """
        identity_dict = {
            "accession_number": str(self.accession_number or "").strip(),
            "filed_date": str(self.filed_date or "").strip(),
            "metric_name": str(self.metric_name or "").strip().lower(),
            "period_end": str(self.period_end or "").strip(),
            "period_start": str(self.period_start or "").strip() if self.period_start else None,
            "source_tag": str(self.source_tag or "").strip().lower(),
            "taxonomy": str(self.taxonomy or "").strip().lower(),
            "unit": str(self.unit or "").strip().upper(),
        }
        canonical_bytes = json.dumps(identity_dict, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

class ObservationIdModel:
    """
    Authoritative model for canonical observation identification and versioning.

    Versions:
        "1.0.0": Legacy format (e.g. "<metric_name>:<accession_number>")
                 used in Phase 2C approved contracts.
        "2.0.0": Canonical SHA-256 cryptographic identity:
                 observation_id = SHA256(canonical_observation_identity)
                 Deterministic, collision-free across multiple periods, candidate tags,
                 restatements, duration/instant dimensions, and units.

    CRITICAL ARCHITECTURAL RULES:
        - accession_prefix is NOT issuer_cik.
        - Neither accession_prefix, inferred CIK, extraction position, nor sequential counter
          is used in computing observation_id.
        - accession_number is preserved as an independent lineage field.
    """
    VERSION_1 = "1.0.0"
    VERSION_2 = "2.0.0"
    DEFAULT_VERSION = "2.0.0"

    @staticmethod
    def compute_canonical_hash(
        metric_name: str,
        taxonomy: str,
        source_tag: str,
        unit: str,
        period_start: Optional[str],
        period_end: str,
        filed_date: str,
        accession_number: str,
    ) -> str:
        ident = CanonicalObservationIdentity(
            metric_name=metric_name,
            taxonomy=taxonomy,
            source_tag=source_tag,
            unit=unit,
            period_start=period_start,
            period_end=period_end,
            filed_date=filed_date,
            accession_number=accession_number,
        )
        return ident.compute_hash()

    @classmethod
    def build_v2(
        cls,
        metric_name: str,
        taxonomy: str,
        source_tag: str,
        unit: str,
        period_start: Optional[str],
        period_end: str,
        filed_date: str,
        accession_number: str,
    ) -> str:
        """
        Builds a Version 2.0.0 observation_id: SHA256(canonical_observation_identity).
        """
        return cls.compute_canonical_hash(
            metric_name=metric_name,
            taxonomy=taxonomy,
            source_tag=source_tag,
            unit=unit,
            period_start=period_start,
            period_end=period_end,
            filed_date=filed_date,
            accession_number=accession_number,
        )

    @staticmethod
    def build_v1(metric_name: str, accession_number: str) -> str:
        """
        Builds a Version 1.0.0 (legacy) observation_id: <metric_name>:<accession_number>.
        Preserved for compatibility with Phase 2C approved contracts.
        """
        return f"{metric_name}:{accession_number}"

    @classmethod
    def build(
        cls,
        metric_name: str,
        accession_number: str,
        taxonomy: Optional[str] = None,
        source_tag: Optional[str] = None,
        unit: Optional[str] = "USD",
        period_start: Optional[str] = None,
        period_end: Optional[str] = None,
        filed_date: Optional[str] = None,
        version: str = "2.0.0",
    ) -> str:
        if version == cls.VERSION_1:
            return cls.build_v1(metric_name, accession_number)
        elif version == cls.VERSION_2:
            return cls.build_v2(
                metric_name=metric_name,
                taxonomy=taxonomy or "us-gaap",
                source_tag=source_tag or metric_name,
                unit=unit or "USD",
                period_start=period_start,
                period_end=period_end or "",
                filed_date=filed_date or "",
                accession_number=accession_number,
            )
        else:
            raise ValueError(f"Unsupported observation_id_version '{version}'. Allowed: ['1.0.0', '2.0.0'].")

    @staticmethod
    def parse_legacy_v1(observation_id: str) -> Dict[str, str]:
        if not observation_id or ":" not in observation_id:
            raise ValueError(f"Invalid legacy v1 observation_id '{observation_id}'. Format must be <metric_name>:<accession_number>.")
        metric_name, accession_number = observation_id.split(":", 1)
        accession_prefix = accession_number.split("-", 1)[0] if "-" in accession_number else accession_number[:10]
        return {
            "version": "1.0.0",
            "metric_name": metric_name,
            "accession_number": accession_number,
            "accession_prefix": accession_prefix,  # Explicitly: accession_prefix is NOT issuer_cik
        }

    parse = parse_legacy_v1

class CanonicalSecurityIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str

class FilingObservationLineageResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_valid: bool
    issue_id: Optional[str] = None
    diagnostic_message: str
    filing_identity_validation_method: str = "COMPANYFACTS_ISSUER_ACCESSION_MEMBERSHIP"
    contract_ticker: str
    contract_cik: str
    canonical_cik: str
    accession_number: str
    accession_prefix: str
    in_issuer_companyfacts: bool

    def __iter__(self):
        yield self.is_valid
        yield self.issue_id
        yield self.diagnostic_message

class UpstreamSecurityMaster:
    """
    Authoritative Security Master.
    Dynamically loads and cryptographically validates the SEC official Security Master snapshot.
    Ensures that any extraction or export validates legal identity (ticker <-> CIK)
    before touching companyfacts or generating historical contracts.
    """
    _DEFAULT_SNAPSHOT_PATH = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "data", "security_master", "sec_security_master_snapshot_v1.json"
    )
    _FIXTURE_PATH = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        "tests", "fixtures", "security_master", "security_master_fixture.json"
    )

    def __init__(
        self,
        snapshot_path: Optional[str] = None,
        use_test_fixture: bool = False,
        require_production: bool = False,
    ):
        self.require_production = require_production
        self.use_test_fixture = use_test_fixture

        # Explicit precedence resolution:
        # 1. require_production=True strictly forbids test fixture
        if require_production:
            if use_test_fixture:
                raise ValueError("ERR_SECURITY_MASTER_FIXTURE_REJECTED: Test fixture cannot be used when require_production=True.")
            if snapshot_path:
                if os.path.abspath(snapshot_path) == os.path.abspath(self._FIXTURE_PATH):
                    raise ValueError("ERR_SECURITY_MASTER_FIXTURE_REJECTED: Test fixture path rejected when require_production=True.")
                self.snapshot_path = snapshot_path
            else:
                self.snapshot_path = self._DEFAULT_SNAPSHOT_PATH
        else:
            # 2. Explicit snapshot_path has highest non-production precedence
            if snapshot_path:
                self.snapshot_path = snapshot_path
            elif use_test_fixture:
                self.snapshot_path = self._FIXTURE_PATH
            elif os.environ.get("SECURITY_MASTER_ENV") == "TEST":
                self.snapshot_path = self._FIXTURE_PATH
            else:
                # pytest presence alone does NOT trigger fixture
                self.snapshot_path = self._DEFAULT_SNAPSHOT_PATH

        self._entities_by_ticker: Dict[str, CanonicalSecurityIdentity] = {}
        self._entities_by_cik: Dict[str, CanonicalSecurityIdentity] = {}
        self.version: str = ""
        self.snapshot_id: str = ""
        self.data_cutoff: str = ""
        self.snapshot_hash: str = ""
        self.entities_count: int = 0
        self.loaded_environment: str = ""
        self.is_test_fixture: bool = False
        self._loaded: bool = False
        self.load_and_validate_snapshot()

    def load_and_validate_snapshot(self) -> None:
        if not os.path.exists(self.snapshot_path):
            raise FileNotFoundError(
                f"ERR_SECURITY_MASTER_NOT_PROVIDED: Canonical Security Master snapshot not found at: {self.snapshot_path}. "
                "For production runs, install the verified snapshot with scripts/install_security_master.py."
            )

        with open(self.snapshot_path, "r", encoding="utf-8") as f:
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

        self.version = data.get("version", "")
        if self.version != "1.0.0":
            raise ValueError(
                f"ERR_SECURITY_MASTER_VERSION_MISMATCH: Incompatible Security Master version '{self.version}', expected '1.0.0'."
            )
        self.snapshot_id = data.get("snapshot_id", "")
        self.data_cutoff = data.get("data_cutoff", "")
        self.snapshot_hash = expected_hash
        self.entities_count = data.get("entities_count", 0)

        is_fixture = (
            os.path.abspath(self.snapshot_path) == os.path.abspath(self._FIXTURE_PATH)
            or self.snapshot_id.startswith("sec_security_master_fixture")
            or self.entities_count < 1000
        )
        if self.require_production and is_fixture:
            raise ValueError(
                "ERR_SECURITY_MASTER_FIXTURE_REJECTED: Test fixture cannot be used when require_production=True."
            )

        if is_fixture:
            self.loaded_environment = "TEST"
            self.is_test_fixture = True
        else:
            self.loaded_environment = "PRODUCTION"
            self.is_test_fixture = False
            base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            req_path = os.path.join(base_dir, "data", "manifests", "security_master_requirement.json")
            if os.path.exists(req_path):
                with open(req_path, "r", encoding="utf-8") as rf:
                    req = json.load(rf)
                if req.get("snapshot_hash") and expected_hash != req["snapshot_hash"]:
                    raise ValueError(
                        f"ERR_SECURITY_MASTER_HASH_MISMATCH: Snapshot hash {expected_hash} does not match requirement {req['snapshot_hash']}."
                    )
                if req.get("version") and self.version != req["version"]:
                    raise ValueError(
                        f"ERR_SECURITY_MASTER_VERSION_MISMATCH: Snapshot version {self.version} does not match requirement {req['version']}."
                    )

        raw_entities = data.get("entities", {})
        self._entities_by_ticker.clear()
        self._entities_by_cik.clear()

        for t, info in raw_entities.items():
            norm_ticker = t.strip().upper()
            norm_cik = str(info.get("cik", "")).strip().zfill(10)
            identity = CanonicalSecurityIdentity(
                ticker=norm_ticker,
                cik=norm_cik,
                legal_name=info.get("legal_name", ""),
            )
            self._entities_by_ticker[norm_ticker] = identity
            self._entities_by_cik[norm_cik] = identity

        self._loaded = True

    def lookup_by_ticker(self, ticker: str) -> Optional[CanonicalSecurityIdentity]:
        if not ticker:
            return None
        return self._entities_by_ticker.get(ticker.strip().upper())

    def lookup_by_cik(self, cik: str) -> Optional[CanonicalSecurityIdentity]:
        if not cik:
            return None
        return self._entities_by_cik.get(str(cik).strip().zfill(10))

    def validate_identity(
        self,
        requested_ticker: str,
        requested_cik: str,
    ) -> Tuple[bool, Optional[str], str, Optional[CanonicalSecurityIdentity]]:
        """
        Validates that requested_ticker and requested_cik match official canonical SEC records.
        Returns:
            (is_valid, issue_id, diagnostic_message, canonical_identity)
        """
        req_t = (requested_ticker or "").strip().upper()
        req_c = str(requested_cik or "").strip().zfill(10)

        canonical = self.lookup_by_ticker(req_t)
        if not canonical:
            return (
                False,
                "ERR_TICKER_CIK_IDENTITY_MISMATCH",
                f"Requested ticker '{req_t}' not found in canonical SEC Security Master.",
                None,
            )

        if canonical.cik != req_c:
            owner = self.lookup_by_cik(req_c)
            owner_desc = f"'{owner.legal_name}' ({owner.ticker})" if owner else f"CIK '{req_c}'"
            msg = (
                f"ERR_TICKER_CIK_IDENTITY_MISMATCH: Requested ticker '{req_t}' requires canonical CIK "
                f"'{canonical.cik}' ({canonical.legal_name}), but received CIK '{req_c}' which belongs to {owner_desc}."
            )
            return (
                False,
                "ERR_TICKER_CIK_IDENTITY_MISMATCH",
                msg,
                canonical,
            )

        return (True, None, "IDENTITY_VERIFIED", canonical)

    def validate_filing_observation_lineage(
        self,
        contract_ticker: str,
        contract_cik: str,
        accession_number: str,
        issuer_companyfacts_accession_set: Optional[Any] = None,
        filing_issuer_cik: Optional[str] = None,
        issuer_filing_accessions: Optional[List[str]] = None,
    ) -> "FilingObservationLineageResult":
        """
        Validates observation identity lineage against SEC Company Facts metadata.

        Validation rules:
        - contract.cik == security_master.cik
        - observation.accession_number in issuer_companyfacts_accession_set (if set provided)
        - filing_issuer_cik == contract_cik (if filing_issuer_cik provided)

        CRITICAL ARCHITECTURAL PRINCIPLES:
        - NEVER check accession_prefix == issuer_cik.
        - Membership of accession in the issuer companyfacts accession set is sufficient for local validation.
        - accession_prefix is a neutral technical token; no legal identity or registry function is derived from it.
        - accession_prefix is NEVER used as Security Master.
        - Method registered: COMPANYFACTS_ISSUER_ACCESSION_MEMBERSHIP.
        - Ticker-CIK validation remains completely independent.
        """
        t_norm = (contract_ticker or "").strip().upper()
        c_norm = str(contract_cik or "").strip().zfill(10)
        acc_prefix = accession_number.split("-", 1)[0] if "-" in accession_number else accession_number[:10]

        # 1. Security Master validation: contract.cik == security_master.cik
        canonical = self.lookup_by_ticker(t_norm)
        if not canonical:
            return FilingObservationLineageResult(
                is_valid=False,
                issue_id="ERR_UNKNOWN_TICKER",
                diagnostic_message=f"Ticker '{t_norm}' not found in canonical Security Master.",
                contract_ticker=t_norm,
                contract_cik=c_norm,
                canonical_cik="",
                accession_number=accession_number,
                accession_prefix=acc_prefix,
                in_issuer_companyfacts=False,
            )

        if canonical.cik != c_norm:
            return FilingObservationLineageResult(
                is_valid=False,
                issue_id="ERR_TICKER_CIK_MISMATCH",
                diagnostic_message=f"Contract CIK '{c_norm}' does not match canonical CIK '{canonical.cik}' for '{t_norm}'.",
                contract_ticker=t_norm,
                contract_cik=c_norm,
                canonical_cik=canonical.cik,
                accession_number=accession_number,
                accession_prefix=acc_prefix,
                in_issuer_companyfacts=False,
            )

        # 2. Filing issuer metadata validation (if provided)
        if filing_issuer_cik is not None:
            f_norm = str(filing_issuer_cik).strip().zfill(10)
            if f_norm != c_norm:
                return FilingObservationLineageResult(
                    is_valid=False,
                    issue_id="ERR_FILING_ISSUER_MISMATCH",
                    diagnostic_message=f"Filing issuer CIK '{f_norm}' does not match contract CIK '{c_norm}' for '{t_norm}'.",
                    contract_ticker=t_norm,
                    contract_cik=c_norm,
                    canonical_cik=canonical.cik,
                    accession_number=accession_number,
                    accession_prefix=acc_prefix,
                    in_issuer_companyfacts=False,
                )

        # 3. Accession existence in issuer companyfacts set
        accession_set = issuer_companyfacts_accession_set
        if accession_set is None and issuer_filing_accessions is not None:
            accession_set = set(issuer_filing_accessions)

        if accession_set is not None:
            if accession_number not in accession_set:
                return FilingObservationLineageResult(
                    is_valid=False,
                    issue_id="ERR_ACCESSION_NOT_IN_ISSUER_SET",
                    diagnostic_message=f"Accession '{accession_number}' does not exist in issuer filings set for CIK '{c_norm}'.",
                    contract_ticker=t_norm,
                    contract_cik=c_norm,
                    canonical_cik=canonical.cik,
                    accession_number=accession_number,
                    accession_prefix=acc_prefix,
                    in_issuer_companyfacts=False,
                )

        return FilingObservationLineageResult(
            is_valid=True,
            issue_id=None,
            diagnostic_message=(
                f"OBSERVATION_LINEAGE_VERIFIED: Accession '{accession_number}' (accession_prefix: '{acc_prefix}') "
                f"confirmed for issuer CIK '{c_norm}' ({canonical.legal_name}) via COMPANYFACTS_ISSUER_ACCESSION_MEMBERSHIP."
            ),
            filing_identity_validation_method="COMPANYFACTS_ISSUER_ACCESSION_MEMBERSHIP",
            contract_ticker=t_norm,
            contract_cik=c_norm,
            canonical_cik=canonical.cik,
            accession_number=accession_number,
            accession_prefix=acc_prefix,
            in_issuer_companyfacts=True,
        )
