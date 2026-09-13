"""Qualitative Evidence Lineage Validator for FAST Track (Federales).

Validates referential integrity of qualitative assessments:
- Every non-insufficient assessment MUST have evidence_ids strictly drawn from Context FAST traceable claims.
- If Context FAST is absent or contains no claims, all qualitative assessments must be INSUFFICIENT_EVIDENCE.
- Rejects and eliminates any synthetic qualitative bundle generation (no free scores, no fabricated evidence).
- Strictly preserves audit lineage and sets decision_eligibility = NOT_AUTHORIZED.
"""

from typing import List, Dict, Set, Any, Optional, Union
from pydantic import BaseModel, ConfigDict, Field
from src.orchestration.fast_schemas import (
    AssessmentValueEnum,
    AssessmentItemStatusEnum,
    AssessmentDirectionEnum,
    AssessmentConfidenceEnum,
    FastQualitativeAssessmentItem,
    FastQualitativeAssessmentBundle,
    ContextFastSchema,
)


class QualitativeValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    is_valid: bool
    status: str  # "GROUNDED_LINEAGE_VERIFIED", "UNGROUNDED_EVIDENCE_DETECTED", "NO_CONTEXT_CLAIMS"
    total_assessments: int
    grounded_assessments_count: int
    ungrounded_assessments_count: int
    evidence_coverage: float
    violations: List[str] = Field(default_factory=list)
    details: Dict[str, Any] = Field(default_factory=dict)


class FastQualitativeEvidenceValidator:
    """Enforces strict evidence lineage between Context FAST and Qualitative Assessments."""

    @staticmethod
    def extract_valid_claim_ids(context_fast: Optional[Union[ContextFastSchema, Dict[str, Any]]]) -> Set[str]:
        """Extracts all valid claim IDs and primary evidence IDs from Context FAST artifact."""
        if context_fast is None:
            return set()

        valid_ids: Set[str] = set()
        claims = []
        if isinstance(context_fast, dict):
            claims = context_fast.get("traceable_claims", [])
        elif hasattr(context_fast, "traceable_claims"):
            claims = context_fast.traceable_claims or []

        for c in claims:
            if isinstance(c, dict):
                cid = c.get("claim_id")
                if cid:
                    valid_ids.add(str(cid).strip())
                evs = c.get("evidence_ids", [])
                for ev in evs:
                    if ev:
                        valid_ids.add(str(ev).strip())
            elif hasattr(c, "claim_id"):
                if c.claim_id:
                    valid_ids.add(str(c.claim_id).strip())
                for ev in (c.evidence_ids or []):
                    if ev:
                        valid_ids.add(str(ev).strip())

        return valid_ids

    @classmethod
    def extract_claim_details_map(
        cls, context_fast: Optional[Union[ContextFastSchema, Dict[str, Any]]]
    ) -> Dict[str, Dict[str, Any]]:
        """Maps each claim_id and each referenced evidence_id to the claim metadata."""
        if context_fast is None:
            return {}

        claims = []
        if isinstance(context_fast, dict):
            claims = context_fast.get("traceable_claims", [])
        elif hasattr(context_fast, "traceable_claims"):
            claims = context_fast.traceable_claims or []

        claim_map: Dict[str, Dict[str, Any]] = {}
        for c in claims:
            c_dict = c if isinstance(c, dict) else (c.model_dump() if hasattr(c, "model_dump") else c.__dict__)
            cid = str(c_dict.get("claim_id") or "").strip()
            if cid:
                claim_map[cid] = c_dict
            for ev in c_dict.get("evidence_ids", []):
                if ev:
                    claim_map[str(ev).strip()] = c_dict
        return claim_map

    @classmethod
    def validate_and_sanitize_bundle(
        cls,
        bundle: FastQualitativeAssessmentBundle,
        context_fast: Optional[Union[ContextFastSchema, Dict[str, Any]]],
        data_cutoff: Optional[str] = None,
        expected_components: Optional[List[str]] = None,
    ) -> tuple[FastQualitativeAssessmentBundle, QualitativeValidationResult]:
        """
        Cross-validates bundle.evidence_ids against context_claims with:
        Control 1: Exact match of requested vs returned assessment components.
        Control 2: Full evidence trace (evidence_id -> claim -> source reference -> source_date <= data_cutoff).
        """
        claim_map = cls.extract_claim_details_map(context_fast)
        valid_claim_ids = set(claim_map.keys())
        sanitized_assessments: List[FastQualitativeAssessmentItem] = []
        violations: List[str] = []
        ungrounded_count = 0
        grounded_count = 0
        norm_cutoff = data_cutoff[:10] if data_cutoff and len(data_cutoff) >= 10 else None

        # Control 1: Check requested vs returned components
        assessments_by_comp: Dict[str, FastQualitativeAssessmentItem] = {}
        for it in bundle.assessments:
            assessments_by_comp[it.component] = it

        if expected_components:
            expected_set = set(expected_components)
            present_set = set(assessments_by_comp.keys())
            missing_comps = expected_set - present_set
            extra_comps = present_set - expected_set

            if missing_comps:
                violations.append(f"Control 1 Failure: Missing requested assessment components {sorted(list(missing_comps))}")
                ungrounded_count += len(missing_comps)
                for m_comp in sorted(list(missing_comps)):
                    is_risk = m_comp in ["deceleration_risk", "accounting_risk", "customer_or_product_concentration"]
                    assessments_by_comp[m_comp] = FastQualitativeAssessmentItem(
                        component=m_comp,
                        assessment_direction=AssessmentDirectionEnum.RISK if is_risk else AssessmentDirectionEnum.QUALITY,
                        value=AssessmentValueEnum.INSUFFICIENT_EVIDENCE,
                        confidence=AssessmentConfidenceEnum.INSUFFICIENT,
                        evidence_ids=[],
                        justification=f"CONTROL_1_MISSING: Requested component '{m_comp}' was missing from bundle.",
                        status=AssessmentItemStatusEnum.INSUFFICIENT_EVIDENCE,
                    )

            if extra_comps:
                violations.append(f"Control 1 Warning: Unrequested components returned {sorted(list(extra_comps))}")

        # Determine target sequence of items
        target_items = [assessments_by_comp[c] for c in (expected_components or assessments_by_comp.keys()) if c in assessments_by_comp]
        for c, it in assessments_by_comp.items():
            if it not in target_items:
                target_items.append(it)

        # Control 2: Evidence trace and cutoff validation for each assessment item
        for it in target_items:
            # If already insufficient evidence, it is clean
            if it.value == AssessmentValueEnum.INSUFFICIENT_EVIDENCE:
                sanitized_assessments.append(it)
                continue

            # Check evidence_ids presence
            if not valid_claim_ids:
                violations.append(
                    f"Component '{it.component}' claimed evidence {it.evidence_ids} but Context FAST has 0 claims."
                )
                ungrounded_count += 1
                sanitized_assessments.append(
                    it.model_copy(update={
                        "value": AssessmentValueEnum.INSUFFICIENT_EVIDENCE,
                        "status": AssessmentItemStatusEnum.INSUFFICIENT_EVIDENCE,
                        "evidence_ids": [],
                        "justification": f"UNGROUNDED_EVIDENCE: Missing Context FAST claims. Original: {it.justification}",
                    })
                )
                continue

            # Check if all evidence_ids exist in valid_claim_ids and pass cutoff
            missing_ids = []
            missing_source = []
            cutoff_violations = []

            for eid in it.evidence_ids:
                if eid not in claim_map:
                    missing_ids.append(eid)
                else:
                    c_info = claim_map[eid]
                    src = c_info.get("source") or c_info.get("source_reference")
                    if not src:
                        missing_source.append(eid)
                    if norm_cutoff:
                        s_date = c_info.get("source_date") or c_info.get("event_date") or ""
                        if s_date and s_date[:10] > norm_cutoff:
                            cutoff_violations.append(f"{eid} ({s_date[:10]} > {norm_cutoff})")

            if missing_ids or missing_source or cutoff_violations:
                fail_details = []
                if missing_ids:
                    fail_details.append(f"unmapped claims {missing_ids}")
                if missing_source:
                    fail_details.append(f"missing source reference in {missing_source}")
                if cutoff_violations:
                    fail_details.append(f"cutoff violations {cutoff_violations}")
                err_msg = "; ".join(fail_details)
                violations.append(f"Component '{it.component}' failed Control 2 evidence trace: {err_msg}")
                ungrounded_count += 1
                sanitized_assessments.append(
                    it.model_copy(update={
                        "value": AssessmentValueEnum.INSUFFICIENT_EVIDENCE,
                        "status": AssessmentItemStatusEnum.INSUFFICIENT_EVIDENCE,
                        "evidence_ids": [],
                        "justification": f"UNGROUNDED_EVIDENCE (EVIDENCE_TRACE_FAILURE: {err_msg}). Original: {it.justification}",
                    })
                )
            else:
                grounded_count += 1
                sanitized_assessments.append(it)

        total = len(sanitized_assessments)
        cov = (grounded_count / total) if total > 0 else 0.0

        status = "GROUNDED_LINEAGE_VERIFIED"
        if not valid_claim_ids:
            status = "NO_CONTEXT_CLAIMS"
        elif ungrounded_count > 0:
            status = "UNGROUNDED_EVIDENCE_DETECTED"

        sanitized_bundle = bundle.model_copy(update={
            "assessments": sanitized_assessments,
            "evidence_coverage": round(cov, 4),
            "decision_eligibility": "NOT_AUTHORIZED",
        })

        res = QualitativeValidationResult(
            ticker=bundle.ticker,
            is_valid=(ungrounded_count == 0),
            status=status,
            total_assessments=total,
            grounded_assessments_count=grounded_count,
            ungrounded_assessments_count=ungrounded_count,
            evidence_coverage=round(cov, 4),
            violations=violations,
            details={
                "valid_claim_ids_count": len(valid_claim_ids),
                "sanitized_assessments_count": len(sanitized_assessments),
                "data_cutoff": norm_cutoff,
            },
        )

        return sanitized_bundle, res
