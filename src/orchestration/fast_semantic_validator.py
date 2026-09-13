"""Fast Semantic Evidence Admissibility Validator (Layer 2).

Decoupled from Layer 1 referential validation.
Evaluates semantic suitability, epistemic integrity, and prohibited shortcuts
for qualitative assessments against the versioned FastAssessmentEvidenceRequirements contract.
"""

import re
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple, Union
from pydantic import BaseModel, ConfigDict, Field

from src.orchestration.fast_schemas import (
    AssessmentValueEnum,
    FastQualitativeAssessmentItem,
    FastQualitativeAssessmentBundle,
    ContextFastSchema,
    ScoringEligibleComponentView,
    ScoringEligibleAssessmentView,
)
from src.engine.contracts.fast_evidence_requirements import (
    FastAssessmentEvidenceRequirements,
    ComponentEvidenceRequirement,
    SemanticAdmissibilityStatusEnum,
)
from src.engine.contracts.fast_scoring import (
    FastQualitativeAssessment,
    QualitativeValueEnum,
    ConfidenceEnum,
)


class ScoringEligibilityEnum(str, Enum):
    ELIGIBLE = "ELIGIBLE"
    SUSPENDED_PENDING_SEMANTIC_REVIEW = "SUSPENDED_PENDING_SEMANTIC_REVIEW"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"


class ComponentSemanticAudit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    component: str
    agent_value: str
    agent_confidence: str
    evidence_ids: List[str]
    referential_validation: str  # e.g. "REFERENTIALLY_VALID"
    semantic_admissibility: SemanticAdmissibilityStatusEnum
    prohibited_shortcuts_detected: List[str] = Field(default_factory=list)
    audit_reason: str
    scoring_eligibility: ScoringEligibilityEnum
    requires_human_review: bool = False
    requires_external_evidence: bool = False


class SemanticValidationReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    strategy: str
    contract_version: str
    contract_hash: str
    total_assessments: int
    admissible_count: int
    suspended_count: int
    disputable_assessments_count: int
    assessments: List[ComponentSemanticAudit]
    details: Dict[str, Any] = Field(default_factory=dict)


class FastSemanticEvidenceValidator:
    """Layer 2 Semantic Evidence Validator for Qualitative Assessments."""

    @classmethod
    def evaluate_bundle(
        cls,
        bundle: FastQualitativeAssessmentBundle,
        context_claims_map: Dict[str, Dict[str, Any]],
        requirements: FastAssessmentEvidenceRequirements,
    ) -> SemanticValidationReport:
        """Evaluates semantic admissibility for all items in bundle against requirements."""
        audits: List[ComponentSemanticAudit] = []
        admissible_count = 0
        suspended_count = 0
        disputable_count = 0

        for item in bundle.assessments:
            audit = cls.evaluate_single_assessment(item, context_claims_map, requirements)
            audits.append(audit)
            if audit.scoring_eligibility == ScoringEligibilityEnum.ELIGIBLE:
                admissible_count += 1
            else:
                suspended_count += 1
                if audit.semantic_admissibility in [
                    SemanticAdmissibilityStatusEnum.SEMANTICALLY_INADMISSIBLE,
                    SemanticAdmissibilityStatusEnum.SEMANTICALLY_WEAK,
                ]:
                    disputable_count += 1

        return SemanticValidationReport(
            ticker=bundle.ticker,
            cik=bundle.cik,
            strategy=bundle.strategy,
            contract_version=requirements.version,
            contract_hash=requirements.artifact_content_hash or "",
            total_assessments=len(audits),
            admissible_count=admissible_count,
            suspended_count=suspended_count,
            disputable_assessments_count=disputable_count,
            assessments=audits,
            details={
                "suspended_components": [a.component for a in audits if a.scoring_eligibility != ScoringEligibilityEnum.ELIGIBLE],
                "admissible_components": [a.component for a in audits if a.scoring_eligibility == ScoringEligibilityEnum.ELIGIBLE],
            },
        )

    @classmethod
    def evaluate_single_assessment(
        cls,
        item: FastQualitativeAssessmentItem,
        context_claims_map: Dict[str, Dict[str, Any]],
        requirements: FastAssessmentEvidenceRequirements,
    ) -> ComponentSemanticAudit:
        """Evaluates a single assessment item against its specific construct requirements."""
        comp = item.component
        req = requirements.get_requirement(comp)

        # 1. If agent evaluated INSUFFICIENT_EVIDENCE: valid agent behavior, but not eligible for scoring
        if item.value == AssessmentValueEnum.INSUFFICIENT_EVIDENCE:
            return ComponentSemanticAudit(
                component=comp,
                agent_value=item.value.value if hasattr(item.value, "value") else str(item.value),
                agent_confidence=item.confidence.value if hasattr(item.confidence, "value") else str(item.confidence),
                evidence_ids=item.evidence_ids,
                referential_validation="REFERENTIALLY_VALID",
                semantic_admissibility=SemanticAdmissibilityStatusEnum.INSUFFICIENT_EVIDENCE_VALID,
                prohibited_shortcuts_detected=[],
                audit_reason="Properly identified insufficient primary filing evidence without making inferential leaps.",
                scoring_eligibility=ScoringEligibilityEnum.NOT_ELIGIBLE,
                requires_human_review=False,
                requires_external_evidence=False,
            )

        if not req:
            return ComponentSemanticAudit(
                component=comp,
                agent_value=item.value.value if hasattr(item.value, "value") else str(item.value),
                agent_confidence=item.confidence.value if hasattr(item.confidence, "value") else str(item.confidence),
                evidence_ids=item.evidence_ids,
                referential_validation="REFERENTIALLY_VALID",
                semantic_admissibility=SemanticAdmissibilityStatusEnum.REQUIRES_HUMAN_REVIEW,
                prohibited_shortcuts_detected=[],
                audit_reason=f"No explicit requirement contract found for component '{comp}'.",
                scoring_eligibility=ScoringEligibilityEnum.SUSPENDED_PENDING_SEMANTIC_REVIEW,
                requires_human_review=True,
                requires_external_evidence=False,
            )

        # Retrieve text and metadata of cited claims
        cited_claims_text = []
        cited_sources = []
        cited_observation_types = []
        for eid in item.evidence_ids:
            c_info = context_claims_map.get(eid, {})
            c_text = c_info.get("claim", "")
            if c_text:
                cited_claims_text.append(c_text)
            c_src = c_info.get("source", "")
            if c_src:
                cited_sources.append(c_src)
            c_obs = c_info.get("observation_type", "")
            if c_obs:
                cited_observation_types.append(c_obs)

        combined_text = " ".join(cited_claims_text).lower()
        combined_source = " ".join(cited_sources).lower()

        # 2. Check for prohibited shortcuts
        shortcuts_detected = []

        # Specific check: retention
        if comp == "retention":
            has_retention_keyword = any(k in combined_text for k in ["retention", "renewal", "churn", "cohort", "nrr", "grr"])
            if not has_retention_keyword:
                shortcuts_detected.append("Using revenue growth, services revenue growth, or deferred revenue growth as proof of customer retention without NRR/GRR/churn metrics.")

        # Specific check: competitive_growth_runway
        elif comp == "competitive_growth_runway":
            has_runway_or_share = any(k in combined_text for k in ["market share", "tam", "runway", "peer comparison", "displacement", "market-share"])
            if not has_runway_or_share:
                shortcuts_detected.append("Using single-period historical revenue growth as proof of future competitive runway.")

        # Specific check: scale_advantage
        elif comp == "scale_advantage":
            has_scale_mechanism = any(k in combined_text for k in [
                "unit cost", "procurement", "purchasing leverage", "peer comparison",
                "larger than", "economy of scale", "economies of scale", "cost absorption",
                "distribution density"
            ])
            if not has_scale_mechanism:
                shortcuts_detected.append("Using absolute dollar revenue size as proof of scale economies without mechanism or peer comparison.")

        # Specific check: cost_advantage
        elif comp == "cost_advantage":
            has_unit_or_peer = any(k in combined_text for k in [
                "unit cost", "cogs comparison", "competitor cost", "low cost", "lower cost per unit",
                "price-performance", "production efficiency", "relative unit-cost"
            ])
            if not has_unit_or_peer:
                shortcuts_detected.append("Equating high gross margins with structural low-cost production advantage.")

        # Specific check: structural_risk
        elif comp == "structural_risk":
            has_liquidity_only = any(k in combined_text for k in ["cash", "notes", "debt", "securities", "liquidity"])
            has_structural_topic = any(k in combined_text for k in [
                "substitution", "obsolescence", "disruption", "cloud transition", "regulatory threat",
                "secular decline", "technological shift", "business model durability"
            ])
            if has_liquidity_only and not has_structural_topic:
                shortcuts_detected.append("Using net cash position or low financial debt to infer low structural business model risk.")

        # Specific check: capital_allocation
        elif comp == "capital_allocation":
            has_price_discipline = any(k in combined_text for k in ["hurdle rate", "roic", "roiic", "price discipline", "intrinsic value", "dilution offset", "capital reallocation"])
            if not has_price_discipline:
                shortcuts_detected.append("Using share repurchase dollar volume or high FCF volume as proof of capital allocation skill without price discipline or ROIC evidence.")

        # Specific check: operational_execution
        elif comp == "operational_execution":
            has_multi_period = any(k in combined_text for k in [
                "guidance", "track record", "multi-year", "across cycles", "milestone",
                "roadmap", "consecutive quarters", "delivered on targets"
            ])
            if not has_multi_period:
                shortcuts_detected.append("Using single-period cash flow or operating cash flow generation as proof of broad operational execution excellence.")

        # Specific check: moat
        elif comp == "moat":
            is_company_claim_only = (
                all(obs == "COMPANY_REPORTED_CLAIM" for obs in cited_observation_types)
                or any(phrase in combined_text for phrase in ["company claims", "company believes", "management states"])
            )
            has_corroboration = any(k in combined_text for k in [
                "switching cost", "switching costs", "network effect", "network effects",
                "independent", "third-party", "gartner", "idc", "peer comparison",
                "patent", "regulatory barrier", "contractual lock-in"
            ])
            if is_company_claim_only and not has_corroboration:
                shortcuts_detected.append("Uncorroborated company product claim does not demonstrate economic moat without independent corroboration or structural barrier mechanism.")

        # 3. Check external evidence requirement (Punto 6)
        has_external_source = any(ext in combined_source or ext in combined_text for ext in ["gartner", "idc", "analyst", "independent", "third-party", "nielsen", "circana", "syndicated", "market research"])
        requires_ext = False
        if req.external_evidence_required and not has_external_source:
            requires_ext = True

        # Determine semantic status and scoring eligibility
        if shortcuts_detected:
            admissibility = SemanticAdmissibilityStatusEnum.SEMANTICALLY_INADMISSIBLE
            eligibility = ScoringEligibilityEnum.SUSPENDED_PENDING_SEMANTIC_REVIEW
            reason = f"Prohibited inference shortcuts detected: {'; '.join(shortcuts_detected)}"
            req_human = False
        elif requires_ext:
            admissibility = SemanticAdmissibilityStatusEnum.REQUIRES_EXTERNAL_EVIDENCE
            eligibility = ScoringEligibilityEnum.SUSPENDED_PENDING_SEMANTIC_REVIEW
            reason = "Requires independent external industry evidence beyond primary filings scope."
            req_human = False
        elif "semantically_weak" in item.justification.lower() or (item.confidence.value == "LOW" and len(item.evidence_ids) == 1):
            admissibility = SemanticAdmissibilityStatusEnum.SEMANTICALLY_WEAK
            eligibility = ScoringEligibilityEnum.SUSPENDED_PENDING_SEMANTIC_REVIEW
            reason = "Assessment evidence is semantically weak; scoring eligibility suspended pending human review."
            req_human = True
        else:
            admissibility = SemanticAdmissibilityStatusEnum.ADMISSIBLE_FOR_SCORING
            eligibility = ScoringEligibilityEnum.ELIGIBLE
            reason = "Cited evidence directly addresses target construct without prohibited inference shortcuts."
            req_human = False

        return ComponentSemanticAudit(
            component=comp,
            agent_value=item.value.value if hasattr(item.value, "value") else str(item.value),
            agent_confidence=item.confidence.value if hasattr(item.confidence, "value") else str(item.confidence),
            evidence_ids=item.evidence_ids,
            referential_validation="REFERENTIALLY_VALID",
            semantic_admissibility=admissibility,
            prohibited_shortcuts_detected=shortcuts_detected,
            audit_reason=reason,
            scoring_eligibility=eligibility,
            requires_human_review=req_human,
            requires_external_evidence=requires_ext,
        )

    @classmethod
    def build_scoring_eligible_view(
        cls,
        bundle: FastQualitativeAssessmentBundle,
        report: SemanticValidationReport,
    ) -> ScoringEligibleAssessmentView:
        """Constructs unmutated scoring eligible assessment view."""
        audit_by_comp = {a.component: a for a in report.assessments}
        comp_views: Dict[str, ScoringEligibleComponentView] = {}
        eligible_count = 0

        for it in bundle.assessments:
            audit = audit_by_comp.get(it.component)
            is_eligible = (
                audit is not None
                and audit.scoring_eligibility == ScoringEligibilityEnum.ELIGIBLE
                and audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.ADMISSIBLE_FOR_SCORING
            )
            if is_eligible:
                eligible_count += 1
                ex_reason = None
            else:
                ex_reason = audit.audit_reason if audit else "Assessment not audited or rejected"

            comp_views[it.component] = ScoringEligibleComponentView(
                component=it.component,
                agent_assessment=it.model_dump(),
                referential_status=audit.referential_validation if audit else "UNKNOWN",
                semantic_status=audit.semantic_admissibility.value if audit else "UNKNOWN",
                scoring_eligibility=is_eligible,
                requires_human_review=audit.requires_human_review if audit else True,
                requires_external_evidence=audit.requires_external_evidence if audit else False,
                exclusion_reason=ex_reason,
            )

        return ScoringEligibleAssessmentView(
            ticker=bundle.ticker,
            cik=bundle.cik,
            strategy=bundle.strategy,
            contract_version=report.contract_version,
            contract_hash=report.contract_hash,
            total_components_count=len(comp_views),
            eligible_components_count=eligible_count,
            components=comp_views,
            generated_at=bundle.generated_at,
        )


def scoring_view_to_qualitative_map(
    view: ScoringEligibleAssessmentView,
) -> Dict[str, FastQualitativeAssessment]:
    """Converts ScoringEligibleAssessmentView into Dict[str, FastQualitativeAssessment] for FastScoringEngine.

    Maintains unmutated preservation:
    - For scoring-eligible components, passes through original agent value and evidence.
    - For non-eligible components, sets value to INSUFFICIENT_EVIDENCE (to_score() is None),
      preventing any contribution to score or coverage.
    """
    res: Dict[str, FastQualitativeAssessment] = {}
    for comp, cview in view.components.items():
        if cview.scoring_eligibility:
            raw_a = cview.agent_assessment
            val_str = raw_a["value"]
            val_enum = QualitativeValueEnum(val_str) if val_str in QualitativeValueEnum.__members__ else QualitativeValueEnum.INSUFFICIENT_EVIDENCE
            conf_str = raw_a["confidence"]
            conf_enum = ConfidenceEnum(conf_str) if conf_str in ConfidenceEnum.__members__ else ConfidenceEnum.INSUFFICIENT
            res[comp] = FastQualitativeAssessment(
                value=val_enum,
                confidence=conf_enum,
                evidence_ids=raw_a.get("evidence_ids", []),
                justification=raw_a.get("justification", ""),
            )
        else:
            res[comp] = FastQualitativeAssessment(
                value=QualitativeValueEnum.INSUFFICIENT_EVIDENCE,
                confidence=ConfidenceEnum.INSUFFICIENT,
                evidence_ids=[],
                justification=f"[EXCLUDED_BY_LAYER2_FILTER: {cview.exclusion_reason}]",
            )
    return res
