"""Evidence ledger contract and mechanical validators.

Every material claim is typed (fact, calculation, management statement, ...), tied to a source
in a sealed SourcePack, checked against the point-in-time status of that source, and, for
competitive claims, corroborated independently of the subject company. Validators are
deterministic and fail closed. Text-level checks (orphan numbers in narrative) are not part
of this module.
"""

import math
import re
from datetime import date
from enum import Enum
from typing import Callable, Dict, Iterable, List, Literal, Optional, Sequence, Set, Tuple

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from src.deep.envelope import ArtifactStatus, SealedArtifact, check_envelope_synthetic
from src.deep.cutoffs import cutoffs_widened
from src.deep.errors import ValidationReport
from src.deep.hashing import SHA256_PATTERN
from src.deep.identity import normalize_cik
from src.deep.sources import (
    AuthoredBy,
    PitStatus,
    SourceDocument,
    SourceKind,
    SourcePack,
    evaluate_pit,
)

CLAIM_ID_PATTERN = r"^CLM-[A-Z0-9][A-Z0-9_\-]{1,40}$"
ELEMENT_ID_PATTERN = r"^EL-[A-Z0-9][A-Z0-9_\-]{1,40}$"


class EpistemicType(str, Enum):
    FACT = "FACT"
    CALCULATION = "CALCULATION"
    MANAGEMENT_STATEMENT = "MANAGEMENT_STATEMENT"
    MARKET_OPINION = "MARKET_OPINION"
    INFERENCE = "INFERENCE"
    ASSUMPTION = "ASSUMPTION"
    FORECAST = "FORECAST"
    SCENARIO = "SCENARIO"
    HUMAN_DECISION = "HUMAN_DECISION"


class Topic(str, Enum):
    BUSINESS_MODEL = "BUSINESS_MODEL"
    FINANCIAL_RESULT = "FINANCIAL_RESULT"
    COMPETITION = "COMPETITION"
    MOAT = "MOAT"
    MANAGEMENT = "MANAGEMENT"
    CAPITAL_ALLOCATION = "CAPITAL_ALLOCATION"
    RISK = "RISK"
    MARKET_SIZE = "MARKET_SIZE"
    VALUATION = "VALUATION"
    OTHER = "OTHER"


class Stance(str, Enum):
    SUPPORTS = "SUPPORTS"
    CONTRADICTS = "CONTRADICTS"
    NEUTRAL = "NEUTRAL"


class Materiality(str, Enum):
    CORE = "CORE"
    SUPPORTING = "SUPPORTING"
    CONTEXT = "CONTEXT"


class Uncertainty(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    UNKNOWN = "UNKNOWN"


class SearchFor(str, Enum):
    SUPPORT = "SUPPORT"
    CONTRADICTION = "CONTRADICTION"


class SearchOutcome(str, Enum):
    FOUND = "FOUND"
    NOT_FOUND = "NOT_FOUND"
    NOT_SEARCHABLE = "NOT_SEARCHABLE"


MATERIAL = (Materiality.CORE, Materiality.SUPPORTING)

# Source kinds that can carry a FACT / a management statement / a market opinion.
FACT_SOURCE_KINDS = (SourceKind.SEC_XBRL, SourceKind.SEC_FILING, SourceKind.REGULATOR, SourceKind.MARKET_DATA)
MANAGEMENT_SOURCE_KINDS = (
    SourceKind.SEC_FILING,
    SourceKind.SEC_EXHIBIT,
    SourceKind.COMPANY_DISCLOSURE,
    SourceKind.TRANSCRIPT,
)
OPINION_SOURCE_KINDS = (SourceKind.MARKET_OPINION, SourceKind.INDUSTRY, SourceKind.OTHER)
COMPETITIVE_TOPICS = (Topic.COMPETITION, Topic.MOAT)
# Calculation formulas (deterministic, closed set).
_FORMULAS: Dict[str, Tuple[int, Callable[..., float]]] = {}


def _register(name: str, arity: int):
    def deco(fn):
        _FORMULAS[name] = (arity, fn)
        return fn

    return deco


@_register("difference", 2)
def _difference(a: float, b: float, periods: Optional[int] = None) -> float:
    return a - b


@_register("ratio", 2)
def _ratio(a: float, b: float, periods: Optional[int] = None) -> float:
    if b == 0:
        raise ZeroDivisionError("ratio denominator is zero")
    return a / b


@_register("growth", 2)
def _growth(start: float, end: float, periods: Optional[int] = None) -> float:
    if start == 0:
        raise ZeroDivisionError("growth base is zero")
    return end / start - 1.0


@_register("cagr", 2)
def _cagr(start: float, end: float, periods: Optional[int] = None) -> float:
    if not periods or periods <= 0 or start <= 0 or end <= 0:
        raise ValueError("cagr requires positive endpoints and periods > 0")
    return (end / start) ** (1.0 / periods) - 1.0


@_register("sum", 0)
def _sum(*values: float, periods: Optional[int] = None) -> float:
    return float(sum(values))


FORMULA_IDS = tuple(_FORMULAS.keys())


def compute_formula(formula_id: str, values: Sequence[float], periods: Optional[int] = None) -> float:
    if formula_id not in _FORMULAS:
        raise ValueError(f"Unknown formula: {formula_id}")
    arity, fn = _FORMULAS[formula_id]
    if arity and len(values) != arity:
        raise ValueError(f"{formula_id} requires {arity} inputs")
    if formula_id == "sum":
        if len(values) < 2:
            raise ValueError("sum requires at least 2 inputs")
        return fn(*values)
    return fn(*values, periods=periods)


class Calculation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    formula_id: str
    input_claim_ids: Tuple[str, ...] = Field(min_length=2)
    periods: Optional[int] = Field(default=None, gt=0)
    relative_tolerance: float = Field(default=1e-9, ge=0.0, le=1e-3, allow_inf_nan=False)

    @field_validator("formula_id")
    @classmethod
    def _formula(cls, v: str) -> str:
        if v not in FORMULA_IDS:
            raise ValueError(f"formula_id must be one of {FORMULA_IDS}")
        return v

    @model_validator(mode="after")
    def _arity(self) -> "Calculation":
        arity, _ = _FORMULAS[self.formula_id]
        if arity and len(self.input_claim_ids) != arity:
            raise ValueError(f"{self.formula_id} requires {arity} inputs")
        if self.formula_id == "cagr" and self.periods is None:
            raise ValueError("cagr requires periods")
        for cid in self.input_claim_ids:
            if not re.match(CLAIM_ID_PATTERN, cid):
                raise ValueError(f"Invalid input claim id: {cid!r}")
        return self


class EvidenceClaim(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    claim_id: str = Field(pattern=CLAIM_ID_PATTERN)
    statement: str = Field(min_length=1, max_length=1000)
    epistemic_type: EpistemicType
    topic: Topic = Topic.OTHER
    materiality: Materiality = Materiality.CONTEXT
    stance: Stance = Stance.NEUTRAL
    element_id: Optional[str] = Field(default=None, pattern=ELEMENT_ID_PATTERN)
    source_id: Optional[str] = None
    locator: Optional[str] = Field(default=None, min_length=1, max_length=300)
    excerpt: Optional[str] = Field(default=None, max_length=240)
    as_of: Optional[date] = None
    value: Optional[float] = Field(default=None, allow_inf_nan=False)
    unit: Optional[str] = Field(default=None, min_length=1, max_length=30)
    calculation: Optional[Calculation] = None
    basis_claim_ids: Tuple[str, ...] = ()
    corroborated_by: Tuple[str, ...] = ()
    rationale: Optional[str] = Field(default=None, max_length=1000)
    uncertainty: Uncertainty = Uncertainty.UNKNOWN
    uncertainty_note: Optional[str] = Field(default=None, max_length=500)
    decided_by: Optional[str] = Field(default=None, max_length=100)
    decided_at: Optional[AwareDatetime] = None

    @model_validator(mode="after")
    def _structure(self) -> "EvidenceClaim":
        t = self.epistemic_type
        if self.value is not None and self.unit is None:
            raise ValueError("value requires unit")
        for ref in (*self.basis_claim_ids, *self.corroborated_by):
            if not re.match(CLAIM_ID_PATTERN, ref):
                raise ValueError(f"Invalid claim reference: {ref!r}")
        if self.claim_id in self.basis_claim_ids or self.claim_id in self.corroborated_by:
            raise ValueError("A claim cannot reference itself")
        sourced = (EpistemicType.FACT, EpistemicType.MANAGEMENT_STATEMENT, EpistemicType.MARKET_OPINION)
        if t in sourced:
            if self.source_id is None or self.locator is None:
                raise ValueError(f"{t.value} requires source_id and locator")
        if t is EpistemicType.CALCULATION:
            if self.calculation is None or self.value is None:
                raise ValueError("CALCULATION requires a calculation block and a value")
        elif self.calculation is not None:
            raise ValueError("calculation block is only valid for CALCULATION claims")
        if t in (EpistemicType.INFERENCE, EpistemicType.FORECAST, EpistemicType.SCENARIO) and not self.basis_claim_ids:
            raise ValueError(f"{t.value} requires basis_claim_ids")
        if t is EpistemicType.ASSUMPTION and not self.rationale:
            raise ValueError("ASSUMPTION requires a rationale")
        if t is EpistemicType.HUMAN_DECISION:
            if not self.decided_by or self.decided_at is None:
                raise ValueError("HUMAN_DECISION requires decided_by and decided_at")
            if self.source_id is not None:
                raise ValueError("HUMAN_DECISION must not cite a source")
        elif self.decided_by is not None or self.decided_at is not None:
            raise ValueError("decided_by / decided_at are only valid for HUMAN_DECISION")
        return self


class SearchLogEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    entry_id: str = Field(pattern=r"^SRCH-[A-Z0-9][A-Z0-9_\-]{1,40}$")
    element_id: str = Field(pattern=ELEMENT_ID_PATTERN)
    search_for: SearchFor
    query: str = Field(min_length=1, max_length=500)
    scope: str = Field(min_length=1, max_length=200)
    searched_source_ids: Tuple[str, ...] = ()  # optional: pack sources actually consulted
    executed_at: AwareDatetime
    outcome: SearchOutcome
    result_claim_ids: Tuple[str, ...] = ()

    @model_validator(mode="after")
    def _outcome(self) -> "SearchLogEntry":
        if self.outcome is SearchOutcome.FOUND and not self.result_claim_ids:
            raise ValueError("FOUND requires result_claim_ids")
        if self.outcome is not SearchOutcome.FOUND and self.result_claim_ids:
            raise ValueError("result_claim_ids only valid when outcome is FOUND")
        return self


class EvidenceLedger(SealedArtifact):
    artifact_type: Literal["deep.evidence_ledger"] = "deep.evidence_ledger"
    subject_cik: str
    source_pack_hash: str = Field(pattern=SHA256_PATTERN)
    claims: Tuple[EvidenceClaim, ...] = ()
    search_log: Tuple[SearchLogEntry, ...] = ()

    @field_validator("subject_cik", mode="before")
    @classmethod
    def _cik(cls, v):
        return normalize_cik(v)

    @model_validator(mode="after")
    def _unique(self) -> "EvidenceLedger":
        ids = [c.claim_id for c in self.claims]
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate claim_id in ledger")
        sids = [s.entry_id for s in self.search_log]
        if len(set(sids)) != len(sids):
            raise ValueError("Duplicate search entry_id")
        if self.source_pack_hash not in self.parent_hashes:
            raise ValueError("source_pack_hash must be listed in parent_hashes")
        return self

    def claim(self, claim_id: str) -> Optional[EvidenceClaim]:
        for c in self.claims:
            if c.claim_id == claim_id:
                return c
        return None


# ---------------------------------------------------------------------------
# Validators
# ---------------------------------------------------------------------------

def _independent_of_subject(source: Optional[SourceDocument], subject_cik: str) -> bool:
    """Independent = regulator, independent third party, or another issuer's own disclosure.
    Market participants (sell-side, consensus) are opinions, not independent corroboration."""
    if source is None:
        return False
    if source.authored_by in (AuthoredBy.REGULATOR, AuthoredBy.INDEPENDENT_THIRD_PARTY):
        return True
    return source.authored_by is AuthoredBy.ISSUER and source.author_cik != subject_cik


class Corroboration(str, Enum):
    """How far a claim's chain is backed by evidence, from the subject's point of view."""

    INDEPENDENT = "INDEPENDENT"  # at least one link is sourced independently of the subject
    ATTRIBUTED_ONLY = "ATTRIBUTED_ONLY"  # sourced, but only by the subject company or by opinion
    UNSOURCED = "UNSOURCED"  # no sourced claim in the chain


def _claim_is_independent(claim: EvidenceClaim, pack: SourcePack, subject_cik: str) -> bool:
    if claim.source_id is None:
        return False
    return _independent_of_subject(pack.source(claim.source_id), subject_cik)


def _corroboration_of(
    claim: EvidenceClaim, claims: Dict[str, EvidenceClaim], pack: SourcePack, subject_cik: str
) -> Corroboration:
    chain = [claim.claim_id, *claim.corroborated_by, *claim.basis_claim_ids]
    sourced = [claims[i] for i in chain if i in claims and claims[i].source_id is not None]
    if not sourced:
        return Corroboration.UNSOURCED
    if any(_claim_is_independent(c, pack, subject_cik) for c in sourced):
        return Corroboration.INDEPENDENT
    return Corroboration.ATTRIBUTED_ONLY


def corroboration_status(ledger: EvidenceLedger, pack: SourcePack) -> Dict[str, Corroboration]:
    """Per-claim corroboration status. Downstream stages must not describe ATTRIBUTED_ONLY claims as
    confirmed: they are what the company says, not what has been independently established."""
    claims = {c.claim_id: c for c in ledger.claims}
    return {c.claim_id: _corroboration_of(c, claims, pack, ledger.subject_cik) for c in ledger.claims}


def _issuer_of_subject(source: Optional[SourceDocument], subject_cik: str) -> bool:
    return source is not None and source.authored_by is AuthoredBy.ISSUER and source.author_cik == subject_cik


def _find_cycle(edges: Dict[str, Tuple[str, ...]]) -> Optional[str]:
    WHITE, GREY, BLACK = 0, 1, 2
    colour: Dict[str, int] = {k: WHITE for k in edges}

    def visit(node: str) -> Optional[str]:
        colour[node] = GREY
        for nxt in edges.get(node, ()):
            if nxt not in colour:
                continue
            if colour[nxt] == GREY:
                return nxt
            if colour[nxt] == WHITE:
                hit = visit(nxt)
                if hit:
                    return hit
        colour[node] = BLACK
        return None

    for n in list(colour):
        if colour[n] == WHITE:
            hit = visit(n)
            if hit:
                return hit
    return None


def validate_ledger(ledger: EvidenceLedger, pack: SourcePack) -> ValidationReport:
    rep = ValidationReport()
    rep.extend(check_envelope_synthetic(ledger, ledger.subject_cik))

    if pack.content_hash is None or pack.status is ArtifactStatus.DRAFT:
        rep.block("L-PACK-UNSEALED", "source_pack", "SourcePack must be sealed")
    elif ledger.source_pack_hash != pack.content_hash:
        rep.block("L-PACK-HASH", "source_pack_hash", "Ledger references a different SourcePack hash")
    if ledger.subject_cik != pack.subject_cik:
        rep.block("L-SUBJECT-MISMATCH", "subject_cik", "Ledger and SourcePack describe different issuers")
    if ledger.synthetic != pack.synthetic:
        rep.block("L-SYNTHETIC-MISMATCH", "synthetic", "Ledger and SourcePack differ in synthetic flag")
    widened = cutoffs_widened(ledger.cutoffs, pack.cutoffs)
    if widened:
        rep.block("L-CUTOFF-WIDENED", "cutoffs", f"Ledger is later than the SourcePack for: {', '.join(widened)}")

    claims = {c.claim_id: c for c in ledger.claims}
    edges: Dict[str, Tuple[str, ...]] = {}

    for c in ledger.claims:
        path = f"claims[{c.claim_id}]"
        src = pack.source(c.source_id) if c.source_id else None
        material = c.materiality in MATERIAL

        # --- source existence and point-in-time ---------------------------------
        if c.source_id is not None:
            if src is None:
                rep.block("C-SOURCE-MISSING", path, f"source_id {c.source_id} not in SourcePack")
            else:
                status = evaluate_pit(src, ledger.cutoffs)
                if status is PitStatus.UNAVAILABLE_AFTER_CUTOFF:
                    rep.block("C-PIT-AFTER-CUTOFF", path, "Source was not available at the cutoff")
                elif status is PitStatus.UNKNOWN:
                    (rep.block if material else rep.warn)("C-PIT-UNKNOWN", path, "Source has no point-in-time proof")
                elif status is PitStatus.AVAILABLE_UNPROVEN:
                    (rep.block if material else rep.warn)(
                        "C-PIT-UNPROVEN", path, "Source availability only claimed by publisher date"
                    )

        # --- epistemic type vs source -------------------------------------------
        if src is not None:
            if c.epistemic_type is EpistemicType.FACT and src.kind not in FACT_SOURCE_KINDS:
                rep.block("C-FACT-FROM-NARRATIVE", path, f"FACT cannot rest on a {src.kind.value} source")
            if c.epistemic_type is EpistemicType.MANAGEMENT_STATEMENT and src.kind not in MANAGEMENT_SOURCE_KINDS:
                rep.block("C-MGMT-SOURCE-KIND", path, f"MANAGEMENT_STATEMENT cannot rest on a {src.kind.value} source")
            if c.epistemic_type is EpistemicType.MARKET_OPINION and not (
                src.kind in OPINION_SOURCE_KINDS or src.authored_by is AuthoredBy.MARKET_PARTICIPANT
            ):
                rep.block("C-OPINION-SOURCE-KIND", path, f"MARKET_OPINION cannot rest on a {src.kind.value} source")
            if (
                c.epistemic_type is EpistemicType.MANAGEMENT_STATEMENT
                and src.authored_by is not AuthoredBy.ISSUER
            ):
                rep.block("C-MGMT-NOT-ISSUER", path, "MANAGEMENT_STATEMENT must come from an issuer-authored source")

        # --- market size ---------------------------------------------------------
        if c.topic is Topic.MARKET_SIZE and c.epistemic_type is EpistemicType.FACT:
            if src is None or src.authored_by is not AuthoredBy.REGULATOR:
                rep.block("C-MARKET-SIZE-AS-FACT", path, "Market size / TAM cannot be a FACT unless a regulator publishes it")

        # --- as_of after cutoff --------------------------------------------------
        if c.as_of is not None and c.epistemic_type in (EpistemicType.FACT, EpistemicType.CALCULATION):
            limit = ledger.cutoffs.market_cutoff if (src and src.kind is SourceKind.MARKET_DATA) else ledger.cutoffs.financial_cutoff
            if c.as_of > limit:
                rep.block("C-ASOF-AFTER-CUTOFF", path, f"as_of {c.as_of} is later than the applicable cutoff {limit}")
        if c.epistemic_type in (EpistemicType.FACT, EpistemicType.CALCULATION) and c.as_of is None and material:
            rep.warn("C-ASOF-MISSING", path, "Material factual claim without as_of")

        # --- references -----------------------------------------------------------
        refs = (*c.basis_claim_ids, *c.corroborated_by, *((c.calculation.input_claim_ids) if c.calculation else ()))
        for ref in refs:
            if ref not in claims:
                rep.block("C-REFERENCE-MISSING", path, f"Referenced claim {ref} not in ledger")
        edges[c.claim_id] = tuple((*c.basis_claim_ids, *((c.calculation.input_claim_ids) if c.calculation else ())))

        # --- calculation recomputation -------------------------------------------
        if c.calculation is not None:
            vals: List[float] = []
            ok_inputs = True
            for cid in c.calculation.input_claim_ids:
                ic = claims.get(cid)
                if ic is None or ic.value is None:
                    ok_inputs = False
                    rep.block("C-CALC-INPUT-NOT-NUMERIC", path, f"Input {cid} missing or without numeric value")
                else:
                    vals.append(ic.value)
            if ok_inputs:
                try:
                    expected = compute_formula(c.calculation.formula_id, vals, c.calculation.periods)
                except (ZeroDivisionError, ValueError) as exc:
                    rep.block("C-CALC-UNDEFINED", path, str(exc))
                else:
                    assert c.value is not None
                    tol = c.calculation.relative_tolerance
                    if not math.isclose(c.value, expected, rel_tol=tol, abs_tol=tol):
                        rep.block("C-CALC-MISMATCH", path, f"Stated {c.value!r} != recomputed {expected!r}")

        # --- corroboration must be independent of the subject --------------------------
        # `corroborated_by` means independent confirmation; listing the company's own (or a
        # sell-side) claim there would pass attribution off as confirmation.
        for cid in c.corroborated_by:
            cc = claims.get(cid)
            if cc is None:
                continue  # reported as C-REFERENCE-MISSING above
            if not _claim_is_independent(cc, pack, ledger.subject_cik):
                rep.block(
                    "C-CORROBORATION-NOT-INDEPENDENT",
                    path,
                    f"corroborated_by {cid} is not independent of the subject (regulator, third party or another issuer required)",
                )

        # --- competitive claims: attributed evidence is allowed, independence is reported ---
        # The company's own verifiable statements are legitimate attributed evidence. They are
        # never independent confirmation; the status is exposed via corroboration_status().
        if (
            c.topic in COMPETITIVE_TOPICS
            and material
            and c.epistemic_type
            in (EpistemicType.FACT, EpistemicType.MANAGEMENT_STATEMENT, EpistemicType.INFERENCE)
        ):
            status = _corroboration_of(c, claims, pack, ledger.subject_cik)
            if status is Corroboration.UNSOURCED:
                rep.block(
                    "C-COMPETITIVE-NO-SOURCE",
                    path,
                    "Competitive / moat claim has no sourced claim anywhere in its own chain",
                )
            elif status is Corroboration.ATTRIBUTED_ONLY:
                rep.warn(
                    "C-COMPETITIVE-ISSUER-ONLY",
                    path,
                    "Competitive / moat claim rests on attributed statements only; it is not independently confirmed",
                )

    cycle = _find_cycle(edges)
    if cycle:
        rep.block("C-BASIS-CYCLE", f"claims[{cycle}]", "Circular basis / calculation dependency")

    rep.extend(_validate_search_log(ledger, claims, pack))
    return rep


def _validate_search_log(ledger: EvidenceLedger, claims: Dict[str, EvidenceClaim], pack: SourcePack) -> ValidationReport:
    rep = ValidationReport()
    for e in ledger.search_log:
        path = f"search_log[{e.entry_id}]"
        for cid in e.result_claim_ids:
            cc = claims.get(cid)
            if cc is None:
                rep.block("E-LOG-CLAIM-MISSING", path, f"Result claim {cid} not in ledger")
                continue
            if cc.element_id != e.element_id:
                rep.block("E-LOG-ELEMENT-MISMATCH", path, f"Result claim {cid} belongs to another element")
            expected = Stance.CONTRADICTS if e.search_for is SearchFor.CONTRADICTION else Stance.SUPPORTS
            if cc.stance is not expected:
                rep.block("E-LOG-STANCE-MISMATCH", path, f"Result claim {cid} stance {cc.stance.value} != {expected.value}")
        for sid in e.searched_source_ids:
            src = pack.source(sid)
            if src is None:
                rep.block("E-LOG-SOURCE-MISSING", path, f"Searched source {sid} not in SourcePack")
            elif evaluate_pit(src, ledger.cutoffs) is PitStatus.UNAVAILABLE_AFTER_CUTOFF:
                rep.block("E-LOG-SOURCE-AFTER-CUTOFF", path, f"Searched source {sid} was not available at the cutoff")
    return rep


def _normalized_query(text: str) -> str:
    return " ".join(text.lower().split())


def check_element_coverage(
    ledger: EvidenceLedger, required_element_ids: Iterable[str], pack: Optional[SourcePack] = None
) -> ValidationReport:
    """Every required thesis element needs a material supporting claim AND a logged, independent
    search for contradicting evidence.

    Independent means the contradiction search is not a mirror of a support search for the same
    element (same normalized query) and, when the sources it consulted are declared, that they are
    not exclusively the subject company's own documents (warning). A NOT_FOUND outcome is a valid
    result: there is deliberately no minimum number of contradicting claims, because requiring one
    would make the antithesis produce claims to satisfy the validator instead of looking."""
    rep = ValidationReport()
    for el in required_element_ids:
        support = [
            c
            for c in ledger.claims
            if c.element_id == el and c.stance is Stance.SUPPORTS and c.materiality in MATERIAL
        ]
        if not support:
            rep.block("E-NO-SUPPORT", el, "No material supporting claim")
        contra = [
            e
            for e in ledger.search_log
            if e.element_id == el
            and e.search_for is SearchFor.CONTRADICTION
            and e.outcome in (SearchOutcome.FOUND, SearchOutcome.NOT_FOUND)
        ]
        if not contra:
            rep.block("E-NO-CONTRA-SEARCH", el, "No logged search for contradicting evidence")
            continue
        support_queries = {
            _normalized_query(e.query)
            for e in ledger.search_log
            if e.element_id == el and e.search_for is SearchFor.SUPPORT
        }
        independent = [e for e in contra if _normalized_query(e.query) not in support_queries]
        if not independent:
            rep.block(
                "E-CONTRA-SEARCH-NOT-INDEPENDENT",
                el,
                "Every contradiction search repeats a support query; it cannot surface contrary evidence",
            )
            continue
        if pack is not None:
            declared = [e for e in independent if e.searched_source_ids]
            if declared and all(
                all(_issuer_of_subject(pack.source(sid), ledger.subject_cik) for sid in e.searched_source_ids)
                for e in declared
            ):
                rep.warn(
                    "E-CONTRA-SEARCH-ISSUER-ONLY",
                    el,
                    "The contradiction search consulted only the subject company's own documents",
                )
    return rep
