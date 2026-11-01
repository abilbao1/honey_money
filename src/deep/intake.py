"""DEEP-0 intake package.

Carries the identity, cutoffs, an optional reference to a FAST result (never recomputed),
quantitative / distress / market references, the upstream limitations that apply, and the
eligibility verdict inputs. It does not run FAST, read Company Facts, or touch the network.

Fail-closed rules: an inconsistent identity, a FAST layer for another issuer, a removed mandatory
limitation, a falsified component grade, a distress coverage claim beyond what the registry allows,
or a synthetic package posing as canonical cannot be constructed or sealed.
"""

from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import List, Literal, Optional, Sequence, Tuple

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from src.deep.cutoffs import Cutoffs
from src.deep.envelope import SealedArtifact, check_envelope_synthetic
from src.deep.errors import ValidationReport
from src.deep.hashing import SHA256_PATTERN
from src.deep.identity import EntityIdentity, identity_issues, normalize_cik
from src.deep.registry import AppliesWhen, IntakeRegistry, LimitationEntry, LimitationStatus


class IntakeOrigin(str, Enum):
    CANONICAL = "CANONICAL"
    DIAGNOSTIC = "DIAGNOSTIC"
    LEGACY_INTAKE_TEST = "LEGACY_INTAKE_TEST"
    NO_FAST_LAYER = "NO_FAST_LAYER"


class EvidenceGrade(str, Enum):
    EVIDENTIAL_AS_REPORTED = "EVIDENTIAL_AS_REPORTED"
    PROVISIONAL = "PROVISIONAL"
    DIAGNOSTIC_ONLY = "DIAGNOSTIC_ONLY"
    NOT_SCORED = "NOT_SCORED"
    NON_EVIDENTIAL = "NON_EVIDENTIAL"


class FlowStatus(str, Enum):
    """Mirror of Stage 1 flow-metric statuses plus REPORTED_ZERO (a genuine reported zero)."""

    VALID_REPORTED = "VALID_REPORTED"
    VALID_DERIVED = "VALID_DERIVED"
    ANNUAL_FALLBACK_AVAILABLE = "ANNUAL_FALLBACK_AVAILABLE"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"
    PERIOD_AMBIGUOUS = "PERIOD_AMBIGUOUS"
    UNIT_CONFLICT = "UNIT_CONFLICT"
    REPORTED_ZERO = "REPORTED_ZERO"


VALUED_STATUSES = (
    FlowStatus.VALID_REPORTED,
    FlowStatus.VALID_DERIVED,
    FlowStatus.ANNUAL_FALLBACK_AVAILABLE,
    FlowStatus.REPORTED_ZERO,
)


class MetricBasis(str, Enum):
    TTM = "TTM"
    ANNUAL = "ANNUAL"
    POINT_IN_TIME = "POINT_IN_TIME"


class MetricValue(BaseModel):
    """A scalar with explicit status. Missing is None; zero is only valid as REPORTED_ZERO."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    metric_id: str = Field(pattern=r"^[a-z][a-z0-9_]{1,60}$")
    value: Optional[float] = Field(default=None, allow_inf_nan=False)
    unit: str = Field(min_length=1, max_length=30)
    status: FlowStatus
    basis: MetricBasis
    as_of: date

    @model_validator(mode="after")
    def _invariants(self) -> "MetricValue":
        if self.status in VALUED_STATUSES:
            if self.value is None:
                raise ValueError(f"{self.status.value} requires a value")
        elif self.value is not None:
            raise ValueError(f"{self.status.value} must not carry a value (missing is not zero)")
        if self.status is FlowStatus.REPORTED_ZERO and self.value != 0.0:
            raise ValueError("REPORTED_ZERO requires value == 0.0")
        if self.status is not FlowStatus.REPORTED_ZERO and self.value == 0.0:
            raise ValueError("A zero value must be declared REPORTED_ZERO")
        if self.status is FlowStatus.ANNUAL_FALLBACK_AVAILABLE and self.basis is not MetricBasis.ANNUAL:
            raise ValueError("ANNUAL_FALLBACK_AVAILABLE must have ANNUAL basis (it is not a TTM)")
        return self


class CoverageEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    value: Optional[float] = Field(default=None, ge=0.0, le=1.0, allow_inf_nan=False)


class FastComponentRef(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    component_id: str = Field(pattern=r"^[a-z][a-z0-9_]{1,80}$")
    status: str = Field(min_length=1, max_length=80)
    component_score: Optional[float] = Field(default=None, allow_inf_nan=False)
    overall_weight: float = Field(ge=0.0, le=1.0, allow_inf_nan=False)
    input_provenance: Optional[str] = Field(default=None, max_length=60)
    confidence: Optional[str] = Field(default=None, max_length=30)


class FastLayer(BaseModel):
    """Reference to a persisted FAST result. Values are carried as reported; nothing is recomputed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str = Field(min_length=1, max_length=120)
    execution_type: str = Field(min_length=1, max_length=60)
    cik: str
    ticker: str
    policy_version: str = Field(min_length=1, max_length=30)
    policy_hash: str = Field(pattern=SHA256_PATTERN)
    runtime_bundle_hash: str = Field(pattern=SHA256_PATTERN)
    input_bundle_hash: str = Field(pattern=SHA256_PATTERN)
    output_payload_hash: str = Field(pattern=SHA256_PATTERN)
    company_scores_sha256: str = Field(pattern=SHA256_PATTERN)
    manifest_kind: Optional[str] = Field(default=None, max_length=40)  # which run manifest vouched for the run
    manifest_sha256: Optional[str] = Field(default=None, pattern=SHA256_PATTERN)
    reported_data_cutoff: date
    profile_applicability_status: str
    final_gate_status: str
    result_status: str
    score_primary: Optional[float] = Field(default=None, allow_inf_nan=False)
    score_sensitivity: Optional[float] = Field(default=None, allow_inf_nan=False)
    coverages: Tuple[CoverageEntry, ...] = ()
    coverage_tier: Optional[str] = None
    informational_route: Optional[str] = None  # e.g. RUN_DEEP: recorded, never used as a decision
    components: Tuple[FastComponentRef, ...] = ()

    @field_validator("cik", mode="before")
    @classmethod
    def _cik(cls, v):
        return normalize_cik(v)

    @field_validator("ticker")
    @classmethod
    def _ticker(cls, v: str) -> str:
        return v.strip().upper()


class PolicyAuthorityEvidence(BaseModel):
    """Evidence, supplied by the caller from the governance registry, of which policy hash is authoritative."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    expected_policy_version: str
    expected_policy_hash: str = Field(pattern=SHA256_PATTERN)
    authority_ref: str = Field(min_length=1, max_length=300)
    verified_at: AwareDatetime


class DistressCoverage(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"


class DistressRef(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    fast_coverage_reported: DistressCoverage
    fast_gate_result: str = Field(min_length=1, max_length=60)
    snapshot_sha256: Optional[str] = Field(default=None, pattern=SHA256_PATTERN)
    snapshot_cutoff: date
    inspected_sources: Tuple[str, ...] = ()
    documentary_source_ids: Tuple[str, ...] = ()
    deep_coverage_assessed: DistressCoverage = DistressCoverage.PARTIAL


class MarketRef(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    snapshot_sha256: str = Field(pattern=SHA256_PATTERN)
    provider: str = Field(min_length=1, max_length=60)
    price: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")
    price_date: date
    issuer_market_cap: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    classes_included: Tuple[str, ...] = ()
    analyst_data_pit_verified: bool = False


class QuantRef(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    series_artifact_sha256: str = Field(pattern=SHA256_PATTERN)
    exporter_version: str = Field(min_length=1, max_length=40)
    series_continuity_status: str = Field(min_length=1, max_length=60)
    key_metrics: Tuple[MetricValue, ...] = ()


class AuthorizationRef(BaseModel):
    """Eligibility is not authorization: a human decision must be referenced to start research."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    decision_id: str = Field(pattern=r"^DEC-\d{8}-\d{3}$")
    authorized_by: str = Field(min_length=1, max_length=100)
    authorized_at: AwareDatetime


class ComponentGrade(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    component_id: str
    grade: EvidenceGrade
    reason: Optional[str] = None


class Limitation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    limitation_id: str
    status: LimitationStatus
    blocks_first_vertical: bool
    summary: str
    contract_ref: str


class DeepIntakePackage(SealedArtifact):
    artifact_type: Literal["deep.intake_package"] = "deep.intake_package"
    identity: EntityIdentity
    origin: IntakeOrigin
    fast_layer: Optional[FastLayer] = None
    quant: Optional[QuantRef] = None
    distress: Optional[DistressRef] = None
    market: Optional[MarketRef] = None
    component_grades: Tuple[ComponentGrade, ...] = ()
    limitations: Tuple[Limitation, ...] = ()
    limitations_registry_sha256: str = Field(pattern=SHA256_PATTERN)
    policy_authority: Optional[PolicyAuthorityEvidence] = None
    authorization: Optional[AuthorizationRef] = None
    source_pack_hash: Optional[str] = Field(default=None, pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def _structure(self) -> "DeepIntakePackage":
        if (self.origin is IntakeOrigin.NO_FAST_LAYER) != (self.fast_layer is None):
            raise ValueError("origin NO_FAST_LAYER if and only if fast_layer is absent")
        if self.synthetic and self.origin is IntakeOrigin.CANONICAL:
            raise ValueError("A synthetic package cannot be CANONICAL")
        if self.fast_layer is not None:
            if self.fast_layer.cik != self.identity.cik:
                raise ValueError("FAST layer belongs to a different issuer (CIK mismatch)")
            if self.fast_layer.ticker not in self.identity.tickers:
                raise ValueError("FAST layer ticker is not a listed security of the identity")
        if self.market is not None and self.market.price_date != self.cutoffs.price_date:
            raise ValueError("market.price_date must equal cutoffs.price_date")
        if self.source_pack_hash is not None and self.source_pack_hash not in self.parent_hashes:
            raise ValueError("source_pack_hash must be listed in parent_hashes")
        ids = [l.limitation_id for l in self.limitations]
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate limitation in package")
        return self


# ---------------------------------------------------------------------------
# Limitations and grading (registry driven)
# ---------------------------------------------------------------------------

def _applies(entry: LimitationEntry, *, fast: bool, distress: bool, market: bool) -> bool:
    return {
        AppliesWhen.ALWAYS: True,
        AppliesWhen.FAST_LAYER_PRESENT: fast,
        AppliesWhen.DISTRESS_LAYER_PRESENT: distress,
        AppliesWhen.MARKET_LAYER_PRESENT: market,
    }[entry.applies_when]


def applicable_limitations(
    registry: IntakeRegistry, *, fast: bool, distress: bool, market: bool
) -> List[LimitationEntry]:
    return [e for e in registry.limitations if _applies(e, fast=fast, distress=distress, market=market)]


def grade_components(layer: FastLayer, registry: IntakeRegistry) -> Tuple[ComponentGrade, ...]:
    """Deterministic grading. An OPEN limitation overrides the reported status; unknown statuses fail closed."""
    override = {}
    for e in registry.open_entries():
        for cid in e.nonevidential_component_ids:
            override[cid] = e.limitation_id
    out: List[ComponentGrade] = []
    for comp in layer.components:
        if comp.component_id in override:
            out.append(ComponentGrade(component_id=comp.component_id, grade=EvidenceGrade.NON_EVIDENTIAL, reason=override[comp.component_id]))
            continue
        mapped = registry.component_status_grades.get(comp.status)
        if mapped is None:
            out.append(ComponentGrade(component_id=comp.component_id, grade=EvidenceGrade.NON_EVIDENTIAL, reason="UNKNOWN_COMPONENT_STATUS"))
        elif comp.component_score is None and mapped == EvidenceGrade.EVIDENTIAL_AS_REPORTED.value:
            out.append(ComponentGrade(component_id=comp.component_id, grade=EvidenceGrade.NOT_SCORED, reason="NO_SCORE_REPORTED"))
        else:
            out.append(ComponentGrade(component_id=comp.component_id, grade=EvidenceGrade(mapped)))
    return tuple(sorted(out, key=lambda g: g.component_id))


def build_intake(
    *,
    artifact_id: str,
    generated_at,
    cutoffs: Cutoffs,
    identity: EntityIdentity,
    origin: IntakeOrigin,
    registry: IntakeRegistry,
    synthetic: bool = False,
    fast_layer: Optional[FastLayer] = None,
    quant: Optional[QuantRef] = None,
    distress: Optional[DistressRef] = None,
    market: Optional[MarketRef] = None,
    policy_authority: Optional[PolicyAuthorityEvidence] = None,
    authorization: Optional[AuthorizationRef] = None,
    source_pack_hash: Optional[str] = None,
    parent_hashes: Sequence[str] = (),
) -> DeepIntakePackage:
    """Assemble a DRAFT package. Applicable limitations and component grades are filled from the
    registry; callers cannot omit them."""
    lims = [
        Limitation(
            limitation_id=e.limitation_id,
            status=e.status,
            blocks_first_vertical=e.blocks_first_vertical,
            summary=e.summary,
            contract_ref=e.contract_ref,
        )
        for e in applicable_limitations(
            registry, fast=fast_layer is not None, distress=distress is not None, market=market is not None
        )
    ]
    parents = list(parent_hashes)
    if source_pack_hash and source_pack_hash not in parents:
        parents.append(source_pack_hash)
    return DeepIntakePackage(
        artifact_id=artifact_id,
        synthetic=synthetic,
        generated_at=generated_at,
        cutoffs=cutoffs,
        parent_hashes=tuple(parents),
        identity=identity,
        origin=origin,
        fast_layer=fast_layer,
        quant=quant,
        distress=distress,
        market=market,
        component_grades=grade_components(fast_layer, registry) if fast_layer is not None else (),
        limitations=tuple(lims),
        limitations_registry_sha256=registry.sha256,
        policy_authority=policy_authority,
        authorization=authorization,
        source_pack_hash=source_pack_hash,
    )


# ---------------------------------------------------------------------------
# Validation and eligibility
# ---------------------------------------------------------------------------

def validate_intake(pkg: DeepIntakePackage, registry: IntakeRegistry) -> ValidationReport:
    rep = ValidationReport()
    rep.extend(check_envelope_synthetic(pkg, pkg.identity.cik))
    rep.extend(identity_issues(pkg.identity))

    if pkg.limitations_registry_sha256 != registry.sha256:
        rep.block("I-REGISTRY-HASH", "limitations_registry_sha256", "Package was built against a different registry")

    # Mandatory limitations may not be dropped or relabelled.
    have = {l.limitation_id: l for l in pkg.limitations}
    for e in applicable_limitations(
        registry, fast=pkg.fast_layer is not None, distress=pkg.distress is not None, market=pkg.market is not None
    ):
        got = have.get(e.limitation_id)
        if e.is_open_mandatory and got is None:
            rep.block("I-MANDATORY-LIMITATION-MISSING", f"limitations[{e.limitation_id}]", "Open mandatory limitation was removed")
        elif got is not None and got.status is not e.status:
            rep.block("I-LIMITATION-STATUS-MISMATCH", f"limitations[{e.limitation_id}]", f"Package says {got.status.value}, registry says {e.status.value}")
    for lid in have:
        if registry.entry(lid) is None:
            rep.block("I-LIMITATION-UNKNOWN", f"limitations[{lid}]", "Limitation not in registry")

    # Component grades must equal the deterministic grading.
    if pkg.fast_layer is not None:
        if tuple(pkg.component_grades) != grade_components(pkg.fast_layer, registry):
            rep.block("I-GRADE-MISMATCH", "component_grades", "Component grades differ from registry-driven grading")
    elif pkg.component_grades:
        rep.block("I-GRADE-WITHOUT-FAST", "component_grades", "Component grades without a FAST layer")

    # FAST cutoff and policy authority.
    if pkg.fast_layer is not None:
        fl = pkg.fast_layer
        if fl.reported_data_cutoff > pkg.cutoffs.financial_cutoff:
            if pkg.origin is IntakeOrigin.LEGACY_INTAKE_TEST:
                rep.warn("I-FAST-CUTOFF-LABEL", "fast_layer.reported_data_cutoff", "FAST cutoff label is later than the financial cutoff (legacy compatibility test only)")
            else:
                rep.block("I-FAST-CUTOFF-AFTER-FINANCIAL", "fast_layer.reported_data_cutoff", "FAST result is dated after the financial cutoff")
        pa = pkg.policy_authority
        if pa is None:
            if pkg.origin is IntakeOrigin.CANONICAL:
                rep.block("I-POLICY-AUTHORITY-MISSING", "policy_authority", "Canonical origin requires policy authority evidence")
            else:
                rep.warn("I-POLICY-AUTHORITY-UNVERIFIED", "policy_authority", "Policy hash not verified against governance")
        else:
            if pa.expected_policy_hash != fl.policy_hash or pa.expected_policy_version != fl.policy_version:
                rep.block("I-POLICY-AUTHORITY-MISMATCH", "policy_authority", "FAST policy differs from the authoritative policy supplied")
    elif pkg.policy_authority is not None:
        rep.warn("I-POLICY-AUTHORITY-UNUSED", "policy_authority", "Policy authority supplied without a FAST layer")

    # Distress: never presented as absence of evidence beyond what the registry allows.
    if pkg.distress is not None:
        d = pkg.distress
        forbidden = [e.limitation_id for e in registry.open_entries() if e.forbids_distress_complete]
        if d.deep_coverage_assessed is DistressCoverage.COMPLETE:
            if forbidden:
                rep.block("I-DISTRESS-COMPLETE-FORBIDDEN", "distress.deep_coverage_assessed", f"COMPLETE not allowed while {', '.join(forbidden)} is OPEN")
            if not d.documentary_source_ids:
                rep.block("I-DISTRESS-COMPLETE-NO-DOCUMENTS", "distress.documentary_source_ids", "COMPLETE requires documentary sources")
        if d.snapshot_cutoff > pkg.cutoffs.financial_cutoff:
            rep.block("I-DISTRESS-CUTOFF-AFTER-FINANCIAL", "distress.snapshot_cutoff", "Distress snapshot is dated after the financial cutoff")

    # Market and multi-class.
    if pkg.market is not None and pkg.identity.is_multi_class:
        m = pkg.market
        listed = {s.share_class for s in pkg.identity.securities if s.share_class}
        if m.issuer_market_cap is None or not set(m.classes_included) >= listed:
            rep.block("I-MARKET-MULTICLASS-INCOMPLETE", "market", "Multi-class issuer needs issuer-level market cap covering all classes")

    return rep


class Verdict(str, Enum):
    ELIGIBLE = "ELIGIBLE"
    ELIGIBLE_WITH_LIMITATIONS = "ELIGIBLE_WITH_LIMITATIONS"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"
    COMPATIBILITY_TEST_ONLY = "COMPATIBILITY_TEST_ONLY"


@dataclass(frozen=True)
class EligibilityResult:
    verdict: Verdict
    reasons: Tuple[str, ...]
    may_start_research: bool
    vertical_ready: bool


def evaluate_eligibility(pkg: DeepIntakePackage, registry: IntakeRegistry) -> EligibilityResult:
    report = validate_intake(pkg, registry)
    reasons: List[str] = []
    open_blockers = [l.limitation_id for l in pkg.limitations if l.status is LimitationStatus.OPEN and l.blocks_first_vertical]
    vertical_ready = not open_blockers
    if not report.ok:
        return EligibilityResult(Verdict.NOT_ELIGIBLE, tuple(report.codes()), False, False)

    rules = registry.eligibility_rules
    if pkg.fast_layer is not None:
        fl = pkg.fast_layer
        if fl.result_status not in rules.scored_result_statuses:
            reasons.append(f"FAST_RESULT_NOT_SCORED:{fl.result_status}")
        if fl.final_gate_status not in rules.eligible_gate_statuses:
            reasons.append(f"FAST_GATE_NOT_ELIGIBLE:{fl.final_gate_status}")
        if reasons:
            return EligibilityResult(Verdict.NOT_ELIGIBLE, tuple(reasons), False, False)

    if pkg.origin is IntakeOrigin.LEGACY_INTAKE_TEST:
        return EligibilityResult(Verdict.COMPATIBILITY_TEST_ONLY, ("LEGACY_RUN_COMPATIBILITY_ONLY",), False, False)

    limited = False
    if pkg.fast_layer is None:
        reasons.append("FAST_LAYER_ABSENT")
        limited = True
    else:
        tier = pkg.fast_layer.coverage_tier
        if tier is None or tier not in rules.coverage_tiers_without_limitation:
            reasons.append(f"COVERAGE_TIER:{tier}")
            limited = True
    for l in pkg.limitations:
        if l.status is LimitationStatus.OPEN:
            reasons.append(f"OPEN_LIMITATION:{l.limitation_id}")
            limited = True
    if pkg.distress is not None and pkg.distress.deep_coverage_assessed is not DistressCoverage.COMPLETE:
        reasons.append(f"DISTRESS_COVERAGE:{pkg.distress.deep_coverage_assessed.value}")
        limited = True
    if pkg.origin is IntakeOrigin.DIAGNOSTIC:
        reasons.append("DIAGNOSTIC_ORIGIN")
        limited = True

    verdict = Verdict.ELIGIBLE_WITH_LIMITATIONS if limited else Verdict.ELIGIBLE
    may_start = pkg.authorization is not None
    if not may_start:
        reasons.append("NO_HUMAN_AUTHORIZATION")
    return EligibilityResult(verdict, tuple(reasons), may_start, vertical_ready)


def seal_intake(pkg: DeepIntakePackage, registry: IntakeRegistry) -> DeepIntakePackage:
    """Validate (fail-closed) and return the SEALED package."""
    validate_intake(pkg, registry).assert_ok()
    return pkg.sealed()
