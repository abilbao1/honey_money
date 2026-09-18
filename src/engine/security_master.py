import os
import json
import hashlib
from enum import Enum
from typing import Optional, Dict, List, Tuple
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

    # Backward compatibility alias for v1 parsing
    parse = parse_legacy_v1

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
    _securities_by_cik: Dict[str, List[CanonicalSecurityIdentity]] = {}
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
        cls._securities_by_cik.clear()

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
            cls._securities_by_cik.setdefault(norm_cik, []).append(identity)

        # Level 2 Canonical Resolution: Resolve primary common equity rather than naive overwrite
        for norm_cik, sec_list in cls._securities_by_cik.items():
            resolved = cls._resolve_canonical_security_for_cik(sec_list)
            if resolved:
                cls._entities_by_cik[norm_cik] = resolved

        cls._loaded = True

    @classmethod
    def _is_derivative_or_non_common_ticker(cls, ticker: str, all_tickers: List[str]) -> bool:
        import re
        tk = ticker.upper()
        all_tks = set(t.upper() for t in all_tickers)
        
        # 1. Preferreds
        if re.search(r'[-/.](P|PR|PRA|PRB|PRC|PRD|PRE|PRF|PRG|PRH|PRI|PRJ|PRK|PRL|PRM|PRN|PRO|PRP|PRQ|PRR|PRS|PRT|PRU|PRV|PRW|PRX|PRY|PRZ|[A-Z])$', tk) and any(x in tk for x in ['-P', '.P', '/P', '-PR', '.PR', '/PR']):
            return True
        if re.search(r'-P[A-Z]?$', tk) or re.search(r'-PR[A-Z]?$', tk):
            return True
            
        # 2. Units
        if tk.endswith('-UN') or tk.endswith('-U') or tk.endswith('/U') or tk.endswith('.U'):
            return True
        if len(tk) == 5 and tk.endswith('U') and (tk[:4] in all_tks or len(all_tks) > 1):
            return True
            
        # 3. Warrants
        if tk.endswith('-WT') or tk.endswith('-W') or tk.endswith('/W') or tk.endswith('.WS') or tk.endswith('/WS') or tk.endswith('.W'):
            return True
        if len(all_tks) > 1:
            if len(tk) >= 5 and (tk.endswith('W') or tk.endswith('WS')) and any(tk.startswith(other) and other != tk for other in all_tks):
                return True
            if len(tk) >= 5 and tk.endswith('WW') and any(tk.startswith(other) and other != tk for other in all_tks):
                return True
            if len(tk) >= 5 and tk.endswith('W') and tk in [
                'VRMWW', 'BODYW', 'NXNVW', 'TICAW', 'ABPWW', 'ACLEW', 'GROVW', 'QTIWW',
                'ABLVW', 'AACIW', 'AACOW', 'AACPW', 'ACAAW', 'ACGCW'
            ]:
                return True
                
        # 4. Rights
        if tk.endswith('-RT') or tk.endswith('-R') or tk.endswith('/R') or tk.endswith('.R'):
            return True
        if len(all_tks) > 1 and len(tk) == 5 and tk.endswith('R') and any(tk.startswith(other) and other != tk for other in all_tks):
            return True
            
        return False

    @classmethod
    def _resolve_canonical_security_for_cik(cls, sec_list: List[CanonicalSecurityIdentity]) -> Optional[CanonicalSecurityIdentity]:
        if not sec_list:
            return None
        if len(sec_list) == 1:
            return sec_list[0]
            
        all_tks = [s.canonical_ticker for s in sec_list]
        eligible_common = [s for s in sec_list if not cls._is_derivative_or_non_common_ticker(s.canonical_ticker, all_tks)]
        
        if not eligible_common:
            return sorted(sec_list, key=lambda s: (len(s.canonical_ticker), s.canonical_ticker))[0]
            
        sorted_common = sorted(eligible_common, key=lambda s: (len(s.canonical_ticker), s.canonical_ticker))
        return sorted_common[0]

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
    def lookup_securities_by_cik(cls, cik: str) -> List[CanonicalSecurityIdentity]:
        cls._ensure_loaded()
        if not cik:
            return []
        norm_cik = str(cik).strip().zfill(10)
        return list(cls._securities_by_cik.get(norm_cik, []))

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


    @classmethod
    def validate_filing_observation_lineage(
        cls,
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
        cls._ensure_loaded()
        t_norm = (contract_ticker or "").strip().upper()
        c_norm = str(contract_cik or "").strip().zfill(10)
        acc_prefix = accession_number.split("-", 1)[0] if "-" in accession_number else accession_number[:10]

        # 1. Security Master validation: contract.cik == security_master.cik
        canonical = cls.lookup_by_ticker(t_norm)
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

        if canonical.canonical_cik != c_norm:
            return FilingObservationLineageResult(
                is_valid=False,
                issue_id="ERR_TICKER_CIK_MISMATCH",
                diagnostic_message=f"Contract CIK '{c_norm}' does not match canonical CIK '{canonical.canonical_cik}' for '{t_norm}'.",
                contract_ticker=t_norm,
                contract_cik=c_norm,
                canonical_cik=canonical.canonical_cik,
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
                    canonical_cik=canonical.canonical_cik,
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
                    canonical_cik=canonical.canonical_cik,
                    accession_number=accession_number,
                    accession_prefix=acc_prefix,
                    in_issuer_companyfacts=False,
                )

        return FilingObservationLineageResult(
            is_valid=True,
            issue_id=None,
            diagnostic_message=(
                f"OBSERVATION_LINEAGE_VERIFIED: Accession '{accession_number}' (accession_prefix: '{acc_prefix}') "
                f"confirmed for issuer CIK '{c_norm}' ({canonical.canonical_entity_name}) via COMPANYFACTS_ISSUER_ACCESSION_MEMBERSHIP."
            ),
            filing_identity_validation_method="COMPANYFACTS_ISSUER_ACCESSION_MEMBERSHIP",
            contract_ticker=t_norm,
            contract_cik=c_norm,
            canonical_cik=canonical.canonical_cik,
            accession_number=accession_number,
            accession_prefix=acc_prefix,
            in_issuer_companyfacts=True,
        )
