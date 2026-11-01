"""Passive reader of persisted FAST outputs; builds DEEP-0 without recalculating or touching FAST.

What it does: opens the files of one FAST run directory read-only, checks that they agree with each
other and with the governance record of the authoritative policy, and turns one CIK's persisted
result into the DEEP-0 `FastLayer`. Values are carried exactly as FAST wrote them.

What it never does: import or call FAST / Stage 1 code, recompute a score, coverage or gate, repair
or default a missing field, write any file, or reach the network. The only computation is SHA-256 of
files and of the policy payload (a hash is a comparison, not a recalculation of FAST).

Run classes (a manifest cannot promote itself):
  * LEGACY      - only the pre-H3 `screen_and_score_execution_manifest.json` exists.
  * CANONICAL   - H3 isolation manifest AND a run registry entry citing a governance decision.
  * DIAGNOSTIC  - H3 isolation manifest declaring `run_class: DIAGNOSTIC` (never canonical).
  * UNKNOWN     - anything else; blocking.
A structural class that contradicts the registry is blocking. LEGACY maps to
`IntakeOrigin.LEGACY_INTAKE_TEST` and therefore can only reach COMPATIBILITY_TEST_ONLY.

Format coverage: the LEGACY format is exercised against a real persisted run. The CURRENT format
(isolation manifest, `fast_input.parquet`, six-bucket reconciliation) is implemented from the
H3C/H3D/H4C governance contracts; no real current run existed when this was written, so the first
one must be read with this module and any divergence treated as a reader defect, not worked around.
"""

import json
import math
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Any, Dict, List, Mapping, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from src.deep.cutoffs import Cutoffs
from src.deep.errors import ValidationReport
from src.deep.hashing import canonical_sha256, is_sha256, sha256_file
from src.deep.identity import EntityIdentity, normalize_cik, reconcile_identity
from src.deep.intake import (
    AuthorizationRef,
    CoverageEntry,
    DeepIntakePackage,
    DistressCoverage,
    DistressRef,
    FastComponentRef,
    FastLayer,
    IntakeOrigin,
    PolicyAuthorityEvidence,
    build_intake,
    validate_intake,
)
from src.deep.registry import IntakeRegistry

DEFAULT_RUN_REGISTRY_PATH = Path(__file__).resolve().parents[2] / "config" / "deep" / "fast_run_registry.json"

F_SCORES_JSON = "company_scores.json"
F_SCORES_PARQUET = "company_scores.parquet"
F_RECON = "screen_and_score_population_reconciliation.json"
F_EXEC_MANIFEST = "screen_and_score_execution_manifest.json"
F_ISO_MANIFEST = "run_manifest.json"
F_VALIDATION = "screen_and_score_validation_report.json"
F_FAST_INPUT = "fast_input.parquet"
F_ENRICHED = "candidates_enriched.parquet"

MANIFEST_ISOLATION = "ISOLATION"
MANIFEST_EXECUTION = "EXECUTION"
ISOLATION_ARTIFACT_ID = "fast_run_isolation_manifest"
RATIFIED_POLICY_STATUS = "RATIFIED_PRODUCTION_POLICY"

COVERAGE_FIELDS = (
    "validated_coverage",
    "activation_eligible_coverage",
    "applicable_data_denominator",
    "activation_eligible_denominator",
    "policy_maturity_denominator",
)
_SCORE_FIELDS = ("score_primary", "score_sensitivity", "D1", "D2", "D3", "D4")
_RECORD_CONSTANT_FIELDS = ("run_id", "data_cutoff", "policy_version", "policy_hash", "runtime_bundle_hash")


class RunClass(str, Enum):
    CANONICAL = "CANONICAL"
    DIAGNOSTIC = "DIAGNOSTIC"
    LEGACY = "LEGACY"
    UNKNOWN = "UNKNOWN"


# ---------------------------------------------------------------------------
# Run registry (data)
# ---------------------------------------------------------------------------

class RegisteredRun(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str = Field(min_length=1, max_length=120)
    run_class: RunClass
    reason: str = Field(min_length=1, max_length=500)
    authority_ref: str = Field(min_length=1, max_length=300)

    @model_validator(mode="after")
    def _canonical_needs_decision(self) -> "RegisteredRun":
        if self.run_class is RunClass.UNKNOWN:
            raise ValueError("A registry entry cannot be UNKNOWN")
        if self.run_class is RunClass.CANONICAL and "DEC-" not in self.authority_ref:
            raise ValueError("CANONICAL run requires an authority_ref citing a governance decision (DEC-...)")
        return self


class RunRegistry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    registry_id: str
    registry_version: str
    status: str
    mandate: str
    note: str
    bucket_maps: Dict[str, Dict[str, Any]]
    runs: Tuple[RegisteredRun, ...] = ()

    @model_validator(mode="after")
    def _consistent(self) -> "RunRegistry":
        ids = [r.run_id for r in self.runs]
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate run_id in run registry")
        for name, bmap in self.bucket_maps.items():
            if "SCORED" not in bmap:
                raise ValueError(f"bucket map {name} must define SCORED")
            seen: Dict[str, str] = {}
            for bucket, statuses in bmap.items():
                if bucket == "source_ref":
                    continue
                if not isinstance(statuses, list) or not all(isinstance(s, str) for s in statuses):
                    raise ValueError(f"bucket {name}.{bucket} must be a list of status strings")
                for s in statuses:
                    if s in seen:
                        raise ValueError(f"status {s} is in two buckets of {name}: {seen[s]} and {bucket}")
                    seen[s] = bucket
        return self

    @property
    def sha256(self) -> str:
        return canonical_sha256(self.model_dump(mode="json"))

    def registered(self, run_id: str) -> Optional[RegisteredRun]:
        for r in self.runs:
            if r.run_id == run_id:
                return r
        return None

    def status_to_bucket(self, map_name: str) -> Dict[str, str]:
        out: Dict[str, str] = {}
        for bucket, statuses in self.bucket_maps[map_name].items():
            if bucket != "source_ref":
                for s in statuses:
                    out[s] = bucket
        return out

    def buckets(self, map_name: str) -> Tuple[str, ...]:
        return tuple(b for b in self.bucket_maps[map_name] if b != "source_ref")


def load_run_registry(path: Optional[Path] = None) -> RunRegistry:
    p = Path(path) if path is not None else DEFAULT_RUN_REGISTRY_PATH
    with open(p, "r", encoding="utf-8") as f:
        return RunRegistry.model_validate(json.load(f))


# ---------------------------------------------------------------------------
# Policy authority (from the governance record, never from the run itself)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PolicyAuthority:
    policy_version: str
    policy_payload_hash: str
    runtime_bundle_hash: str
    status: str
    manifest_ref: str
    manifest_sha256: str
    payload_verified_against_file: bool
    deep_research_consumer_status: Optional[str]

    def evidence(self, verified_at: datetime) -> PolicyAuthorityEvidence:
        return PolicyAuthorityEvidence(
            expected_policy_version=self.policy_version,
            expected_policy_hash=self.policy_payload_hash,
            authority_ref=f"{self.manifest_ref}#sha256={self.manifest_sha256}",
            verified_at=verified_at,
        )


def load_policy_authority(
    manifest_path: Path, base_dir: Optional[Path] = None
) -> Tuple[Optional[PolicyAuthority], ValidationReport]:
    """Read a governance policy manifest. The payload hash is the canonical SHA-256 of the policy
    file's JSON object; when the file is reachable it is re-hashed and must match the manifest."""
    rep = ValidationReport()
    manifest_path = Path(manifest_path)
    try:
        raw = _read_json(manifest_path)
    except (OSError, ValueError) as exc:
        rep.block("R-POLICY-MANIFEST-UNREADABLE", manifest_path.name, str(exc))
        return None, rep
    if not isinstance(raw, dict):
        rep.block("R-POLICY-MANIFEST-UNREADABLE", manifest_path.name, "Manifest is not a JSON object")
        return None, rep

    version = raw.get("policy_version")
    payload = raw.get("policy_payload_hash")
    canonical = raw.get("canonical_policy_payload_hash")
    bundle = raw.get("runtime_bundle_hash")
    canonical_bundle = raw.get("canonical_runtime_bundle_hash")
    status = raw.get("policy_status")
    if not (isinstance(version, str) and is_sha256(payload) and is_sha256(bundle)):
        rep.block("R-POLICY-MANIFEST-INCOMPLETE", manifest_path.name, "policy_version / policy_payload_hash / runtime_bundle_hash missing or malformed")
        return None, rep
    if canonical is not None and canonical != payload:
        rep.block("R-POLICY-HASH-AMBIGUOUS", manifest_path.name, "policy_payload_hash differs from canonical_policy_payload_hash")
    if canonical_bundle is not None and canonical_bundle != bundle:
        rep.block("R-POLICY-HASH-AMBIGUOUS", manifest_path.name, "runtime_bundle_hash differs from canonical_runtime_bundle_hash")
    if status != RATIFIED_POLICY_STATUS:
        rep.block("R-POLICY-NOT-RATIFIED", manifest_path.name, f"policy_status is {status!r}, not {RATIFIED_POLICY_STATUS}")

    verified = False
    policy_file = raw.get("policy_file")
    if isinstance(policy_file, str) and base_dir is not None:
        candidates = [Path(base_dir) / policy_file, Path(base_dir).parent / policy_file]
        parts = Path(policy_file).parts
        if len(parts) > 1:
            candidates.append(Path(base_dir).joinpath(*parts[1:]))
        found = next((c for c in candidates if c.is_file()), None)
        if found is None:
            rep.warn("R-POLICY-FILE-MISSING", manifest_path.name, "Policy file not found; payload hash not re-verified")
        else:
            try:
                actual = canonical_sha256(_read_json(found))
            except (OSError, ValueError) as exc:
                rep.block("R-POLICY-FILE-UNREADABLE", found.name, str(exc))
            else:
                if actual != payload:
                    rep.block("R-POLICY-FILE-HASH-MISMATCH", found.name, "Policy file does not hash to the governance payload hash")
                else:
                    verified = True
    elif base_dir is None:
        rep.warn("R-POLICY-FILE-NOT-CHECKED", manifest_path.name, "No base_dir given; payload hash not re-verified against the file")

    consumers = (raw.get("authorizations") or {}).get("downstream_consumers") or {}
    deep_status = consumers.get("DEEP_RESEARCH") if isinstance(consumers, dict) else None
    if deep_status is not None and deep_status != "AUTHORIZED":
        rep.warn("R-POLICY-DEEP-CONSUMER-NOT-AUTHORIZED", manifest_path.name,
                 f"Policy manifest lists DEEP_RESEARCH as {deep_status}; eligibility here is not authorization")
    if not rep.ok:
        return None, rep

    try:
        ref = str(manifest_path.resolve().relative_to(Path(base_dir).resolve())).replace("\\", "/") if base_dir else manifest_path.name
    except ValueError:
        ref = manifest_path.name
    return (
        PolicyAuthority(
            policy_version=version,
            policy_payload_hash=payload,
            runtime_bundle_hash=bundle,
            status=status,
            manifest_ref=ref,
            manifest_sha256=sha256_file(manifest_path),
            payload_verified_against_file=verified,
            deep_research_consumer_status=deep_status if isinstance(deep_status, str) else None,
        ),
        rep,
    )


# ---------------------------------------------------------------------------
# Run view
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FastRunView:
    run_id: str
    run_class: RunClass
    manifest_kind: str
    manifest_sha256: str
    data_cutoff: date
    cutoff_labels: Mapping[str, date]
    execution_type: Optional[str]
    policy_version: str
    policy_hash: str
    runtime_bundle_hash: str
    company_scores_sha256: str
    file_hashes: Mapping[str, str]
    recon_format: str
    bucket_counts: Mapping[str, int]
    bucket_by_cik: Mapping[str, str]
    records: Mapping[str, Mapping[str, Any]]
    fast_input_rows: Mapping[str, Mapping[str, Any]]

    @property
    def ciks(self) -> Tuple[str, ...]:
        return tuple(sorted(self.records))

    def record(self, cik: Any) -> Optional[Mapping[str, Any]]:
        try:
            return self.records.get(normalize_cik(cik))
        except ValueError:
            return None


@dataclass(frozen=True)
class FastRunReadResult:
    view: Optional[FastRunView]
    report: ValidationReport


def _read_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _parse_date(value: Any) -> Optional[date]:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10]) if len(value) >= 10 else None
    except ValueError:
        return None


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _scalar_same(a: Any, b: Any) -> Optional[bool]:
    """True/False for comparable scalars, None when either side is not a scalar (skipped)."""
    if isinstance(a, (list, dict)) or isinstance(b, (list, dict)):
        return None
    if a is None or b is None:
        return a is None and b is None
    if _is_number(a) and _is_number(b):
        return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-12)
    return str(a) == str(b)


def _read_parquet_rows(path: Path) -> List[Dict[str, Any]]:
    import pyarrow.parquet as pq  # local import: the dependency is only needed when a parquet is read

    return pq.read_table(path).to_pylist()


def _hash_check(rep: ValidationReport, files: Dict[str, str], declared: Any, filename: str, label: str) -> None:
    if declared is None:
        rep.block("R-HASH-DECLARATION-MISSING", label, f"Manifest does not declare the hash of {filename}")
        return
    actual = files.get(filename)
    if actual is None:
        rep.block("R-FILE-MISSING", filename, f"{filename} is referenced by the manifest but absent")
    elif declared != actual:
        rep.block("R-FILE-HASH-MISMATCH", filename, f"{filename} does not match the hash declared in the manifest ({label})")


def read_fast_run(run_dir: Path, *, authority: PolicyAuthority, registry: RunRegistry) -> FastRunReadResult:
    """Read and cross-check one persisted FAST run. `view` is None when any blocking issue exists."""
    rep = ValidationReport()
    run_dir = Path(run_dir)
    if not run_dir.is_dir():
        rep.block("R-RUN-DIR-MISSING", run_dir.name, "Run directory does not exist")
        return FastRunReadResult(None, rep)
    run_id = run_dir.name

    # --- files and their hashes ---------------------------------------------------------------
    known = (F_SCORES_JSON, F_SCORES_PARQUET, F_RECON, F_EXEC_MANIFEST, F_ISO_MANIFEST, F_VALIDATION, F_FAST_INPUT, F_ENRICHED)
    files: Dict[str, str] = {name: sha256_file(run_dir / name) for name in known if (run_dir / name).is_file()}

    # --- manifest and class ---------------------------------------------------------------------
    iso = _load_object(run_dir / F_ISO_MANIFEST, rep) if F_ISO_MANIFEST in files else None
    exe = _load_object(run_dir / F_EXEC_MANIFEST, rep) if F_EXEC_MANIFEST in files else None
    if iso is None and exe is None:
        if not rep.blocking:
            rep.block("R-NO-MANIFEST", run_id, "Neither run_manifest.json nor screen_and_score_execution_manifest.json found")
        return FastRunReadResult(None, rep)
    if iso is not None and iso.get("artifact_id") != ISOLATION_ARTIFACT_ID:
        rep.block("R-MANIFEST-IDENTITY", F_ISO_MANIFEST, f"artifact_id is {iso.get('artifact_id')!r}, expected {ISOLATION_ARTIFACT_ID}")
    if exe is not None and exe.get("artifact_id") != "screen_and_score_execution_manifest":
        rep.block("R-MANIFEST-IDENTITY", F_EXEC_MANIFEST, f"artifact_id is {exe.get('artifact_id')!r}")

    manifest = iso if iso is not None else exe
    kind = MANIFEST_ISOLATION if iso is not None else MANIFEST_EXECUTION
    manifest_name = F_ISO_MANIFEST if iso is not None else F_EXEC_MANIFEST
    assert manifest is not None

    if iso is not None and exe is not None:
        for key in ("data_cutoff", "policy_version"):
            if iso.get(key) != exe.get(key):
                rep.block("R-MANIFEST-CONTRADICTION", key, f"run_manifest.json and execution manifest disagree on {key}")

    structural = _structural_class(kind, iso)
    registered = registry.registered(run_id)
    run_class = structural
    if registered is not None:
        if structural is RunClass.UNKNOWN:
            run_class = registered.run_class  # a registry entry is how a run gets a class its manifest does not declare
        elif structural is not registered.run_class:
            rep.block("R-CLASS-CONTRADICTION", run_id, f"Registry says {registered.run_class.value}, the run's own structure says {structural.value}")
    if run_class is RunClass.UNKNOWN:
        rep.block("R-RUN-CLASS-UNKNOWN", run_id, "Isolation manifest without a declared run_class and no registry entry")
    if run_class is RunClass.CANONICAL and (registered is None or registered.run_class is not RunClass.CANONICAL):
        rep.block("R-CANONICAL-UNREGISTERED", run_id, "A run is canonical only through a registry entry citing a governance decision")

    data_cutoff = _parse_date(manifest.get("data_cutoff"))
    if data_cutoff is None:
        rep.block("R-DATE-INVALID", manifest_name, "data_cutoff missing or not an ISO date")

    cutoff_labels: Dict[str, date] = {}
    ec = manifest.get("execution_classification") or (exe or {}).get("execution_classification") or {}
    if isinstance(ec, dict):
        for k, v in ec.items():
            if k.endswith("_cutoff"):
                d = _parse_date(v)
                if d is not None:
                    cutoff_labels[k] = d
    if data_cutoff is not None:
        for k, d in sorted(cutoff_labels.items()):
            if d < data_cutoff:
                msg = f"data_cutoff {data_cutoff} is later than {k} {d}: the label is not evidence of data currency"
                (rep.warn if run_class is RunClass.LEGACY else rep.block)("R-CUTOFF-LABEL-LATER-THAN-DATA", manifest_name, msg)
    execution_type = ec.get("execution_type") if isinstance(ec, dict) and isinstance(ec.get("execution_type"), str) else None

    # --- policy: manifest vs governance authority ------------------------------------------------
    if manifest.get("policy_version") != authority.policy_version:
        rep.block("R-POLICY-AUTHORITY-MISMATCH", manifest_name, f"Run policy_version {manifest.get('policy_version')!r} != authoritative {authority.policy_version!r}")
    declared_policy_hash = (manifest.get("input_hashes") or {}).get("policy_payload_hash")
    if declared_policy_hash is not None and declared_policy_hash != authority.policy_payload_hash:
        rep.block("R-POLICY-AUTHORITY-MISMATCH", manifest_name, "Manifest policy_payload_hash differs from the authoritative payload hash")
    declared_bundle = (manifest.get("input_hashes") or {}).get("runtime_bundle_sha256")
    if declared_bundle is not None and declared_bundle != authority.runtime_bundle_hash:
        rep.block("R-POLICY-AUTHORITY-MISMATCH", manifest_name, "Manifest runtime bundle hash differs from the authoritative one")

    # --- mandatory files and declared hashes ------------------------------------------------------
    for needed in (F_SCORES_JSON, F_SCORES_PARQUET, F_RECON):
        if needed not in files:
            rep.block("R-FILE-MISSING", needed, f"{needed} is required")
    if kind == MANIFEST_ISOLATION:
        for needed in (F_FAST_INPUT, F_ENRICHED):
            if needed not in files:
                rep.block("R-FILE-MISSING", needed, f"{needed} is mandatory for a run with an isolation manifest")
        _check_isolation_manifest(iso or {}, files, run_class, rep)
    else:
        out = manifest.get("output_hashes") or {}
        _hash_check(rep, files, out.get("company_scores_parquet_sha256"), F_SCORES_PARQUET, "output_hashes.company_scores_parquet_sha256")
        _hash_check(rep, files, out.get("company_scores_json_sha256"), F_SCORES_JSON, "output_hashes.company_scores_json_sha256")
        _hash_check(rep, files, out.get("population_reconciliation_json_sha256"), F_RECON, "output_hashes.population_reconciliation_json_sha256")
        status = (manifest.get("execution_summary") or {}).get("status")
        if status != "SUCCESS":
            rep.block("R-EXECUTION-NOT-SUCCESS", manifest_name, f"execution_summary.status is {status!r}")

    if F_VALIDATION in files:
        vr = _load_object(run_dir / F_VALIDATION, rep)
        if vr is not None:
            for flag, value in (vr.get("post_conditions") or {}).items():
                if value is False:
                    rep.block("R-VALIDATION-POSTCONDITION-FAILED", F_VALIDATION, f"post_condition {flag} is false")

    if not rep.ok:
        return FastRunReadResult(None, rep)

    # --- scores: records ---------------------------------------------------------------------------
    scores = _load_object(run_dir / F_SCORES_JSON, rep)
    recon = _load_object(run_dir / F_RECON, rep)
    if scores is None or recon is None or not isinstance(scores.get("scores"), list):
        if scores is not None and not isinstance(scores.get("scores"), list):
            rep.block("R-SCORES-SHAPE", F_SCORES_JSON, "'scores' is not a list")
        return FastRunReadResult(None, rep)

    records: Dict[str, Dict[str, Any]] = {}
    for i, rec in enumerate(scores["scores"]):
        if not isinstance(rec, dict):
            rep.block("R-RECORD-SHAPE", f"scores[{i}]", "Record is not an object")
            continue
        try:
            cik = normalize_cik(rec.get("cik"))
        except ValueError as exc:
            rep.block("R-CIK-INVALID", f"scores[{i}]", str(exc))
            continue
        if cik in records:
            rep.block("R-CIK-DUPLICATE", f"scores[{i}]", f"CIK {cik} appears more than once (grain must be one row per issuer)")
            continue
        records[cik] = rec

    # constants across records, and agreement with the manifest and the authority
    for fld in _RECORD_CONSTANT_FIELDS:
        values = {r.get(fld) for r in records.values()}
        if len(values) > 1:
            rep.block("R-RECORDS-INCONSISTENT", fld, f"Records disagree on {fld}")
    sample = next(iter(records.values()), {})
    if records:
        if sample.get("run_id") != run_id:
            rep.block("R-RUN-ID-MISMATCH", "run_id", f"Records say run_id {sample.get('run_id')!r} but the directory is {run_id!r}")
        if data_cutoff is not None and _parse_date(sample.get("data_cutoff")) != data_cutoff:
            rep.block("R-DATA-CUTOFF-MISMATCH", "data_cutoff", "Records and manifest disagree on data_cutoff")
        if sample.get("policy_version") != authority.policy_version:
            rep.block("R-POLICY-AUTHORITY-MISMATCH", "policy_version", "Records were produced under a different policy version")
        if sample.get("policy_hash") != authority.policy_payload_hash:
            rep.block("R-POLICY-AUTHORITY-MISMATCH", "policy_hash", "Records carry a policy hash that is not the authoritative one")
        if sample.get("runtime_bundle_hash") != authority.runtime_bundle_hash:
            rep.block("R-POLICY-AUTHORITY-MISMATCH", "runtime_bundle_hash", "Records carry a runtime bundle hash that is not the authoritative one")
        for r in records.values():
            ph = r.get("policy_payload_hash")
            if ph is not None and ph != r.get("policy_hash"):
                rep.block("R-POLICY-HASH-AMBIGUOUS", "policy_payload_hash", "policy_hash and policy_payload_hash differ inside a record")
                break

    # --- status buckets -------------------------------------------------------------------------------
    counts_block = (recon.get("counts") if isinstance(recon.get("counts"), dict) else {}) or {}
    if "gate_blocked_count" in counts_block:
        fmt = "SIX_BUCKET"
    elif "blocked_count" in counts_block:
        fmt = "THREE_BUCKET"
    else:
        rep.block("R-RECON-FORMAT-UNKNOWN", F_RECON, "counts has neither gate_blocked_count nor blocked_count")
        return FastRunReadResult(None, rep)
    if kind == MANIFEST_ISOLATION and fmt == "THREE_BUCKET":
        rep.block("R-RECON-FORMAT-VS-MANIFEST", F_RECON, "A run with an isolation manifest must use the six-bucket reconciliation")
    status_map = registry.status_to_bucket(fmt)
    bucket_by_cik: Dict[str, str] = {}
    derived = {b: 0 for b in registry.buckets(fmt)}
    for cik, rec in sorted(records.items()):
        rs = rec.get("result_status")
        bucket = status_map.get(rs) if isinstance(rs, str) else None
        if bucket is None:
            rep.block("R-STATUS-UNMAPPED", f"cik {cik}", f"result_status {rs!r} is not in the {fmt} map; refusing to guess its bucket")
            continue
        bucket_by_cik[cik] = bucket
        derived[bucket] += 1
        _check_record(cik, rec, bucket, status_map, rep)

    # --- reconciliation vs records ----------------------------------------------------------------------
    selected = counts_block.get("selected_count")
    if selected != len(records):
        rep.block("R-RECON-COUNT-MISMATCH", F_RECON, f"selected_count {selected!r} != {len(records)} records in company_scores.json")
    for bucket, n in derived.items():
        key = "scored_count" if bucket == "SCORED" else f"{bucket.lower()}_count"
        if counts_block.get(key) != n:
            rep.block("R-RECON-COUNT-MISMATCH", F_RECON, f"{key} {counts_block.get(key)!r} != {n} derived from record statuses")
    if len(records) != sum(derived.values()):
        rep.block("R-POPULATION-NOT-CONSERVED", F_RECON, "Records are not fully accounted for by the buckets")
    for flag in ("completion_invariant_passed", "invariant_passed"):
        if flag in recon and recon[flag] is not True:
            rep.block("R-RECON-INVARIANT-FAILED", F_RECON, f"{flag} is {recon[flag]!r}")
    all_listed: Dict[str, str] = {}
    for bucket in registry.buckets(fmt):
        key = f"{bucket.lower()}_ciks"
        if key not in recon:
            rep.warn("R-RECON-CIK-LIST-ABSENT", F_RECON, f"{key} not present; membership checked from records only")
            continue
        try:
            listed = {normalize_cik(c) for c in recon[key]}
        except (TypeError, ValueError):
            rep.block("R-RECON-CIK-LIST-INVALID", F_RECON, f"{key} contains an invalid CIK")
            continue
        for c in listed:
            if c in all_listed:
                rep.block("R-RECON-CIK-IN-TWO-BUCKETS", F_RECON, f"CIK {c} is listed in {all_listed[c]} and {key}")
            all_listed[c] = key
        expected = {c for c, b in bucket_by_cik.items() if b == bucket}
        if listed != expected:
            rep.block("R-RECON-CIK-LIST-MISMATCH", F_RECON, f"{key} differs from the CIKs whose status maps to {bucket}")
    for blk_name, blk in (("company_scores.json:population_reconciliation", scores.get("population_reconciliation")),
                          (f"{manifest_name}:execution_summary", manifest.get("execution_summary"))):
        if isinstance(blk, dict):
            for k, v in blk.items():
                if k == "invariant_passed" and v is not True:
                    rep.block("R-RECON-INVARIANT-FAILED", blk_name, "invariant_passed is not true")
                base = k[len("total_"):] if k.startswith("total_") else k[: -len("_count")] if k.endswith("_count") else None
                if base is None:
                    continue
                key = f"{base}_count"
                if key in counts_block and counts_block[key] != v:
                    rep.block("R-COUNT-SOURCES-DISAGREE", blk_name, f"{k}={v!r} differs from reconciliation {key}={counts_block[key]!r}")

    # --- parquet vs json -------------------------------------------------------------------------------------
    _compare_parquet(run_dir / F_SCORES_PARQUET, records, rep)
    fast_input_rows: Dict[str, Dict[str, Any]] = {}
    if kind == MANIFEST_ISOLATION and F_FAST_INPUT in files:
        fast_input_rows = _load_fast_input(run_dir / F_FAST_INPUT, set(records), rep)

    if not rep.ok or data_cutoff is None:
        return FastRunReadResult(None, rep)

    view = FastRunView(
        run_id=run_id,
        run_class=run_class,
        manifest_kind=kind,
        manifest_sha256=files[manifest_name],
        data_cutoff=data_cutoff,
        cutoff_labels=MappingProxyType(dict(cutoff_labels)),
        execution_type=execution_type,
        policy_version=authority.policy_version,
        policy_hash=authority.policy_payload_hash,
        runtime_bundle_hash=authority.runtime_bundle_hash,
        company_scores_sha256=files[F_SCORES_JSON],
        file_hashes=MappingProxyType(dict(files)),
        recon_format=fmt,
        bucket_counts=MappingProxyType(dict(derived)),
        bucket_by_cik=MappingProxyType(dict(bucket_by_cik)),
        records=MappingProxyType({k: MappingProxyType(v) for k, v in records.items()}),
        fast_input_rows=MappingProxyType({k: MappingProxyType(v) for k, v in fast_input_rows.items()}),
    )
    return FastRunReadResult(view, rep)


def _structural_class(kind: str, iso: Optional[Dict[str, Any]]) -> RunClass:
    if kind == MANIFEST_EXECUTION:
        return RunClass.LEGACY
    declared = (iso or {}).get("run_class")
    if declared == RunClass.DIAGNOSTIC.value:
        return RunClass.DIAGNOSTIC
    if declared == RunClass.CANONICAL.value:
        return RunClass.CANONICAL  # still needs the registry (checked by the caller)
    return RunClass.UNKNOWN


def _load_object(path: Path, rep: ValidationReport) -> Optional[Dict[str, Any]]:
    try:
        data = _read_json(path)
    except (OSError, ValueError) as exc:
        rep.block("R-JSON-UNREADABLE", path.name, str(exc))
        return None
    if not isinstance(data, dict):
        rep.block("R-JSON-UNREADABLE", path.name, "Top-level JSON value is not an object")
        return None
    return data


def _check_isolation_manifest(m: Dict[str, Any], files: Dict[str, str], run_class: RunClass, rep: ValidationReport) -> None:
    if m.get("offline_isolation_enforced") is not True:
        rep.block("R-ISOLATION-NOT-ENFORCED", F_ISO_MANIFEST, "offline_isolation_enforced is not true")
    if m.get("raw_sec_access_during_fast_scoring") is not False:
        rep.block("R-RAW-SEC-ACCESS", F_ISO_MANIFEST, "raw_sec_access_during_fast_scoring is not false")
    snaps = m.get("snapshot_hashes") or {}
    for key in ("sec_snapshot_sha256", "universe_snapshot_sha256", "market_snapshot_sha256"):
        v = snaps.get(key)
        if not is_sha256(v):
            (rep.block if run_class is not RunClass.DIAGNOSTIC else rep.warn)("R-SNAPSHOT-HASH-MISSING", F_ISO_MANIFEST, f"{key} missing or malformed")
    inp = m.get("input_hashes") or {}
    _hash_check(rep, files, inp.get("fast_input_parquet_sha256"), F_FAST_INPUT, "input_hashes.fast_input_parquet_sha256")
    _hash_check(rep, files, inp.get("candidates_enriched_parquet_sha256"), F_ENRICHED, "input_hashes.candidates_enriched_parquet_sha256")
    out = m.get("output_hashes") or {}
    _hash_check(rep, files, out.get("company_scores_parquet_sha256"), F_SCORES_PARQUET, "output_hashes.company_scores_parquet_sha256")
    _hash_check(rep, files, out.get("company_scores_json_sha256"), F_SCORES_JSON, "output_hashes.company_scores_json_sha256")
    _hash_check(rep, files, out.get("population_reconciliation_sha256"), F_RECON, "output_hashes.population_reconciliation_sha256")
    if F_EXEC_MANIFEST in files:
        _hash_check(rep, files, out.get("screen_and_score_execution_manifest_sha256"), F_EXEC_MANIFEST,
                    "output_hashes.screen_and_score_execution_manifest_sha256")


def _check_record(cik: str, rec: Dict[str, Any], bucket: str, status_map: Dict[str, str], rep: ValidationReport) -> None:
    path = f"cik {cik}"
    scored = bucket == "SCORED"
    for fld in _SCORE_FIELDS:
        v = rec.get(fld)
        if scored and fld in ("score_primary", "score_sensitivity"):
            if not _is_number(v) or not 0.0 <= float(v) <= 100.0:
                rep.block("R-SCORE-INVALID", path, f"{fld} must be a finite number in [0, 100] for a scored entity")
        elif not scored and v is not None:
            rep.block("R-SCORE-ON-UNSCORED", path, f"{fld} is {v!r} on an entity whose status is {rec.get('result_status')!r}; a missing score must stay missing")
        elif scored and v is not None and (not _is_number(v) or not 0.0 <= float(v) <= 100.0):
            rep.block("R-SCORE-INVALID", path, f"{fld} is outside [0, 100]")
    for fld in COVERAGE_FIELDS:
        v = rec.get(fld)
        if v is not None and (not _is_number(v) or not 0.0 <= float(v) <= 1.0):
            rep.block("R-COVERAGE-RANGE", path, f"{fld} must be within [0, 1]")
    if scored:
        for fld in ("input_bundle_hash", "output_payload_hash"):
            if not is_sha256(rec.get(fld)):
                rep.block("R-RECORD-HASH-INVALID", path, f"{fld} is not a SHA-256 on a scored entity")
        if not isinstance(rec.get("coverage_tier"), str):
            rep.block("R-COVERAGE-TIER-MISSING", path, "Scored entity without coverage_tier")
        gate = rec.get("final_gate_status")
        if gate in status_map and status_map[gate] != "SCORED":
            rep.block("R-GATE-CONTRADICTION", path, f"result_status SCORED but final_gate_status is {gate!r}")
    elif not is_sha256(rec.get("output_payload_hash")):
        rep.block("R-RECORD-HASH-INVALID", path, "output_payload_hash is not a SHA-256")


def _compare_parquet(path: Path, records: Dict[str, Dict[str, Any]], rep: ValidationReport) -> None:
    try:
        rows = _read_parquet_rows(path)
    except Exception as exc:  # unreadable parquet of any kind is blocking
        rep.block("R-PARQUET-UNREADABLE", path.name, f"{type(exc).__name__}: {exc}")
        return
    by_cik: Dict[str, Dict[str, Any]] = {}
    for i, row in enumerate(rows):
        try:
            cik = normalize_cik(row.get("cik"))
        except ValueError:
            rep.block("R-CIK-INVALID", f"{path.name}[{i}]", "Invalid CIK in parquet")
            continue
        if cik in by_cik:
            rep.block("R-CIK-DUPLICATE", f"{path.name}[{i}]", f"CIK {cik} duplicated in parquet")
        by_cik[cik] = row
    if set(by_cik) != set(records):
        rep.block("R-JSON-PARQUET-POPULATION", path.name, "CIK sets of company_scores.json and company_scores.parquet differ")
        return
    mismatches = 0
    for cik, row in sorted(by_cik.items()):
        for col, pv in row.items():
            if col not in records[cik]:
                continue
            same = _scalar_same(records[cik][col], pv)
            if same is False:
                mismatches += 1
                if mismatches <= 10:
                    rep.block("R-JSON-PARQUET-MISMATCH", f"cik {cik}", f"Column {col} differs between company_scores.json and company_scores.parquet")
    if mismatches > 10:
        rep.block("R-JSON-PARQUET-MISMATCH", path.name, f"{mismatches} mismatching cells in total")


def _load_fast_input(path: Path, expected_ciks: set, rep: ValidationReport) -> Dict[str, Dict[str, Any]]:
    try:
        rows = _read_parquet_rows(path)
    except Exception as exc:
        rep.block("R-PARQUET-UNREADABLE", path.name, f"{type(exc).__name__}: {exc}")
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    for i, row in enumerate(rows):
        try:
            cik = normalize_cik(row.get("cik"))
        except ValueError:
            rep.block("R-CIK-INVALID", f"{path.name}[{i}]", "Invalid CIK in fast_input")
            continue
        if cik in out:
            rep.block("R-CIK-DUPLICATE", f"{path.name}[{i}]", f"CIK {cik} duplicated in fast_input")
        out[cik] = row
    if set(out) != expected_ciks:
        rep.block("R-FAST-INPUT-POPULATION", path.name, "CIK set of fast_input.parquet differs from company_scores.json")
    return out


# ---------------------------------------------------------------------------
# Entity (by CIK) -> FastLayer -> DEEP-0
# ---------------------------------------------------------------------------

def _components(rec: Mapping[str, Any], rep: ValidationReport, path: str) -> Tuple[FastComponentRef, ...]:
    dims = (rec.get("detailed_evaluation") or {}).get("dimensions") or {}
    out: List[FastComponentRef] = []
    seen = set()
    for dim_id in sorted(dims):
        metrics = (dims[dim_id] or {}).get("metrics") or {}
        for key in sorted(metrics):
            m = metrics[key]
            cid = m.get("component_id") or key
            if cid in seen:
                rep.block("R-COMPONENT-DUPLICATE", path, f"Component {cid} appears twice")
                continue
            seen.add(cid)
            prov = m.get("input_provenance")
            try:
                out.append(
                    FastComponentRef(
                        component_id=cid,
                        status=m.get("status"),
                        component_score=m.get("component_score"),
                        overall_weight=m.get("overall_weight"),
                        input_provenance=prov[:60] if isinstance(prov, str) else None,
                        confidence=m.get("confidence") if isinstance(m.get("confidence"), str) else None,
                    )
                )
            except ValidationError as exc:
                rep.block("R-COMPONENT-INVALID", f"{path}/{cid}", exc.errors()[0]["msg"])
    return tuple(out)


def build_fast_layer(view: FastRunView, cik: Any) -> Tuple[Optional[FastLayer], ValidationReport]:
    """Select the entity by CIK (never by ticker) and carry its persisted result unchanged."""
    rep = ValidationReport()
    try:
        norm = normalize_cik(cik)
    except ValueError as exc:
        rep.block("R-CIK-INVALID", "cik", str(exc))
        return None, rep
    rec = view.records.get(norm)
    path = f"cik {norm}"
    if rec is None:
        rep.block("R-ENTITY-NOT-IN-RUN", path, f"CIK {norm} is not in run {view.run_id}")
        return None, rep
    bucket = view.bucket_by_cik[norm]
    if bucket != "SCORED":
        rep.block("R-ENTITY-NOT-SCORED", path, f"FAST did not score this entity (result_status {rec.get('result_status')!r}); no FAST layer exists")
        return None, rep
    coverages = tuple(CoverageEntry(name=f, value=float(rec[f])) for f in COVERAGE_FIELDS if _is_number(rec.get(f)))
    components = _components(rec, rep, path)
    if not rep.ok:
        return None, rep
    try:
        layer = FastLayer(
            run_id=view.run_id,
            execution_type=view.execution_type or "UNDECLARED",
            cik=norm,
            ticker=rec.get("canonical_ticker"),
            policy_version=rec["policy_version"],
            policy_hash=rec["policy_hash"],
            runtime_bundle_hash=rec["runtime_bundle_hash"],
            input_bundle_hash=rec["input_bundle_hash"],
            output_payload_hash=rec["output_payload_hash"],
            company_scores_sha256=view.company_scores_sha256,
            manifest_kind=view.manifest_kind,
            manifest_sha256=view.manifest_sha256,
            reported_data_cutoff=_parse_date(rec.get("data_cutoff")),
            profile_applicability_status=rec.get("profile_applicability_status"),
            final_gate_status=rec.get("final_gate_status"),
            result_status=rec.get("result_status"),
            score_primary=rec.get("score_primary"),
            score_sensitivity=rec.get("score_sensitivity"),
            coverages=coverages,
            coverage_tier=rec.get("coverage_tier"),
            informational_route=rec.get("score_route") if isinstance(rec.get("score_route"), str) else None,
            components=components,
        )
    except (ValidationError, KeyError, TypeError) as exc:
        detail = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else repr(exc)
        rep.block("R-LAYER-NOT-BUILDABLE", path, detail)
        return None, rep
    return layer, rep


def _distress_ref(view: FastRunView, cik: str, rep: ValidationReport) -> Optional[DistressRef]:
    row = view.fast_input_rows.get(cik)
    if not row or row.get("distress_evidence_coverage") is None:
        return None
    try:
        coverage = DistressCoverage(row["distress_evidence_coverage"])
    except ValueError:
        rep.block("R-DISTRESS-COVERAGE-UNKNOWN", f"cik {cik}", f"Unknown distress coverage {row['distress_evidence_coverage']!r}")
        return None
    gate = row.get("distress_gate_result")
    snap = row.get("distress_snapshot_sha256")
    if not isinstance(gate, str) or not gate:
        rep.block("R-DISTRESS-GATE-MISSING", f"cik {cik}", "distress_gate_result missing alongside a coverage value")
        return None
    rep.warn("R-DISTRESS-SNAPSHOT-CUTOFF-ASSUMED", f"cik {cik}",
             "fast_input carries no distress snapshot cutoff; the run data_cutoff is used as an upper bound")
    # deep_coverage_assessed stays PARTIAL: DEEP's own documentary assessment is a separate step (FAST-INC-03).
    return DistressRef(
        fast_coverage_reported=coverage,
        fast_gate_result=gate,
        snapshot_sha256=snap if is_sha256(snap) else None,
        snapshot_cutoff=view.data_cutoff,
    )


_ORIGIN_BY_CLASS = {
    RunClass.CANONICAL: IntakeOrigin.CANONICAL,
    RunClass.DIAGNOSTIC: IntakeOrigin.DIAGNOSTIC,
    RunClass.LEGACY: IntakeOrigin.LEGACY_INTAKE_TEST,
}


def build_deep0(
    view: FastRunView,
    cik: Any,
    *,
    artifact_id: str,
    generated_at: datetime,
    cutoffs: Cutoffs,
    identity: EntityIdentity,
    registry: IntakeRegistry,
    authority: PolicyAuthority,
    verified_at: datetime,
    authorization: Optional[AuthorizationRef] = None,
    source_pack_hash: Optional[str] = None,
    synthetic: bool = False,
) -> Tuple[Optional[DeepIntakePackage], ValidationReport]:
    """Build the DRAFT DEEP-0 package for one CIK from a verified run. Identity, cutoffs and the
    authorization are supplied by the caller; nothing about the issuer is guessed from FAST."""
    layer, rep = build_fast_layer(view, cik)
    if layer is None:
        return None, rep
    rep.extend(reconcile_identity(identity, layer.cik, layer.ticker, path="fast_layer"))
    if authority.policy_payload_hash != layer.policy_hash or authority.policy_version != layer.policy_version:
        rep.block("R-POLICY-AUTHORITY-MISMATCH", "authority", "Authority supplied to build_deep0 is not the one the run was read against")
    origin = _ORIGIN_BY_CLASS.get(view.run_class)
    if origin is None:
        rep.block("R-RUN-CLASS-UNKNOWN", view.run_id, "Run class is unknown; no intake can be built")
    distress = _distress_ref(view, layer.cik, rep)
    if not rep.ok or origin is None:
        return None, rep

    try:
        pkg = build_intake(
            artifact_id=artifact_id,
            generated_at=generated_at,
            cutoffs=cutoffs,
            identity=identity,
            origin=origin,
            registry=registry,
            synthetic=synthetic,
            fast_layer=layer,
            distress=distress,
            policy_authority=authority.evidence(verified_at),
            authorization=authorization,
            source_pack_hash=source_pack_hash,
        )
    except ValidationError as exc:
        rep.block("R-INTAKE-NOT-BUILDABLE", artifact_id, exc.errors()[0]["msg"])
        return None, rep
    rep.extend(validate_intake(pkg, registry))
    return (pkg if rep.ok else None), rep
