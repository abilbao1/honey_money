"""Generic Claim Classifier and Splitter for FAST Qualitative Lineage.

Enforces generic, ticker-agnostic claim classification into 5 distinct categories:
1. DIRECT_OBSERVATION: primary audited line items directly reported in financial statements.
2. COMPANY_REPORTED_CLAIM: management narrative assertions from Item 1, Item 7, Item 1A.
3. CALCULATED_RESULT: derived non-GAAP metrics, ratios, margins, Free Cash Flow, and growth percentages.
4. LLM_INFERENCE: qualitative deductions, synthetic interpretations, or extrapolations.
5. UNRESOLVED_CLAIM_TYPE: ambiguous or unverified provenance.

Provides generic composite claim splitting (e.g. Capex vs FCF, repurchase amounts vs funding commentary)
with strict lineage preservation. Zero hardcoded tickers or entity-specific claim IDs.
"""

import re
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field

from src.orchestration.fast_schemas import TraceableClaim


class ClaimClassificationType(str, Enum):
    DIRECT_OBSERVATION = "DIRECT_OBSERVATION"
    COMPANY_REPORTED_CLAIM = "COMPANY_REPORTED_CLAIM"
    CALCULATED_RESULT = "CALCULATED_RESULT"
    LLM_INFERENCE = "LLM_INFERENCE"
    UNRESOLVED_CLAIM_TYPE = "UNRESOLVED_CLAIM_TYPE"


class ClassifiedClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str
    claim: str
    source: str
    source_date: str
    source_type: str
    evidence_ids: List[str] = Field(default_factory=list)
    observation_type: str
    confidence: str
    parent_claim_id: Optional[str] = None
    split_index: Optional[int] = None
    is_split: bool = False
    classification_rationale: str = ""


class FastClaimClassifier:
    """Generic classifier and splitter for financial traceable claims."""

    # Regex patterns for calculation indicators
    _CALCULATION_PATTERNS = [
        re.compile(r"\b(?:free\s+cash\s+flow|fcf)\b", re.IGNORECASE),
        re.compile(r"\b(?:margin|operating\s+margin|gross\s+margin|net\s+margin)\b", re.IGNORECASE),
        re.compile(r"\b(?:growth|yoy|cagr|increased\s+by\s+\d+|decreased\s+by\s+\d+|up\s+\d+%|down\s+\d+%)\b", re.IGNORECASE),
        re.compile(r"\b(?:net\s+cash|net\s+debt|ratio|multiple|per\s+share)\b", re.IGNORECASE),
        re.compile(r"\b(?:resulting\s+in|generating|representing\s+an?\s+\d+(?:\.\d+)?%)\b", re.IGNORECASE),
    ]

    # Regex patterns for inference indicators
    _INFERENCE_PATTERNS = [
        re.compile(r"\b(?:reflects|indicates|demonstrates|proves|suggests|implies)\s+(?:a\s+)?(?:moat|pricing\s+power|advantage|durability|strength|superior)\b", re.IGNORECASE),
        re.compile(r"\b(?:competitive\s+moat|pricing\s+power|strong\s+positioning|dominant\s+position)\b", re.IGNORECASE),
    ]

    # Regex patterns for composite claims that should be split
    # 1. Capex + Free Cash Flow
    _CAPEX_FCF_SPLIT = re.compile(
        r"^(.*?(?:capital\s+expenditures|capex|purchases\s+of\s+property[^\n,;]*)\s+(?:were|was|totaled|of)\s+[^,;]+)[,;\s]+(?:generating|resulting\s+in|yielding|with)\s+(.*?free\s+cash\s+flow.*)$",
        re.IGNORECASE
    )

    # 2. Share repurchase + funding mechanism / commentary
    _REPURCHASE_FUNDING_SPLIT = re.compile(
        r"^(.*?(?:repurchased|purchased|buyback)[^,;]+(?:common\s+stock|shares|program))[,;\s]+(?:funded|without|using|under\s+authorization\s+of|financed\s+by)(.*)$",
        re.IGNORECASE
    )

    # 3. Financial line item amount + derived percentage ratio (e.g. R&D expense $923.4M, 13.6% of revenue)
    _LINE_ITEM_AND_RATIO_SPLIT = re.compile(
        r"^(.*?(?:expense|cost|revenue|income|spending|capex|debt|assets|cash|item|r&d)\s+(?:was|were|totaled|of)\s+\$[\d,\.]+[MBK]?)[,;\s]+(?:representing\s+)?(\d+(?:\.\d+)?%\s+of\s+(?:revenue|sales|operating\s+income|gross\s+profit).*)$",
        re.IGNORECASE
    )

    @classmethod
    def split_claim_if_composite(cls, claim: TraceableClaim) -> List[ClassifiedClaim]:
        """Splits a composite claim into atomic subclaims with lineage tracking."""
        text = claim.claim.strip()

        # Check Capex + FCF pattern
        m_capex_fcf = cls._CAPEX_FCF_SPLIT.match(text)
        if m_capex_fcf:
            part1_text = m_capex_fcf.group(1).strip()
            part2_text = m_capex_fcf.group(2).strip()

            ev1 = [e for e in claim.evidence_ids if "fcf" not in e.lower() and "free" not in e.lower()]
            ev2 = [e for e in claim.evidence_ids if "capex" not in e.lower() and "expenditure" not in e.lower()]
            if not ev1:
                ev1 = ["CapEx"]
            if not ev2:
                ev2 = ["FreeCashFlow"]

            sub1 = ClassifiedClaim(
                claim_id=f"{claim.claim_id}.1",
                claim=part1_text,
                source=claim.source,
                source_date=claim.source_date,
                source_type="Financial Statement",
                evidence_ids=sorted(list(set([claim.claim_id, f"{claim.claim_id}.1"] + ev1))),
                observation_type=ClaimClassificationType.DIRECT_OBSERVATION.value,
                confidence=claim.confidence,
                parent_claim_id=claim.claim_id,
                split_index=1,
                is_split=True,
                classification_rationale="Split from composite Capex/FCF claim: audited CapEx line item.",
            )
            sub2 = ClassifiedClaim(
                claim_id=f"{claim.claim_id}.2",
                claim=f"Generating {part2_text}" if not part2_text.lower().startswith("generating") else part2_text,
                source=claim.source,
                source_date=claim.source_date,
                source_type="Calculated Non-GAAP Metric",
                evidence_ids=sorted(list(set([claim.claim_id, f"{claim.claim_id}.2"] + ev2))),
                observation_type=ClaimClassificationType.CALCULATED_RESULT.value,
                confidence=claim.confidence,
                parent_claim_id=claim.claim_id,
                split_index=2,
                is_split=True,
                classification_rationale="Split from composite Capex/FCF claim: derived Free Cash Flow calculation.",
            )
            return [sub1, sub2]

        # Check Share repurchase + funding pattern
        m_repurchase = cls._REPURCHASE_FUNDING_SPLIT.match(text)
        if m_repurchase:
            part1_text = m_repurchase.group(1).strip()
            part2_text = m_repurchase.group(2).strip()

            sub1 = ClassifiedClaim(
                claim_id=f"{claim.claim_id}.1",
                claim=part1_text,
                source=claim.source,
                source_date=claim.source_date,
                source_type="Financial Statement Line Item",
                evidence_ids=sorted(list(set([claim.claim_id, f"{claim.claim_id}.1"] + claim.evidence_ids))),
                observation_type=ClaimClassificationType.DIRECT_OBSERVATION.value,
                confidence=claim.confidence,
                parent_claim_id=claim.claim_id,
                split_index=1,
                is_split=True,
                classification_rationale="Split from composite repurchase claim: primary share repurchase transaction.",
            )
            sub2 = ClassifiedClaim(
                claim_id=f"{claim.claim_id}.2",
                claim=f"Funded {part2_text}" if not part2_text.lower().startswith("funded") else part2_text,
                source=claim.source,
                source_date=claim.source_date,
                source_type="Management Narrative Assertion",
                evidence_ids=sorted(list(set([claim.claim_id, f"{claim.claim_id}.2"] + claim.evidence_ids))),
                observation_type=ClaimClassificationType.COMPANY_REPORTED_CLAIM.value,
                confidence=claim.confidence,
                parent_claim_id=claim.claim_id,
                split_index=2,
                is_split=True,
                classification_rationale="Split from composite repurchase claim: narrative funding explanation.",
            )
            return [sub1, sub2]

        # Check Line item + ratio pattern (e.g. R&D expense was $923.4M, 13.6% of revenue)
        m_ratio = cls._LINE_ITEM_AND_RATIO_SPLIT.match(text)
        if m_ratio:
            part1_text = m_ratio.group(1).strip()
            part2_text = m_ratio.group(2).strip()

            sub1 = ClassifiedClaim(
                claim_id=f"{claim.claim_id}.1",
                claim=part1_text,
                source=claim.source,
                source_date=claim.source_date,
                source_type="Financial Statement Line Item",
                evidence_ids=sorted(list(set([claim.claim_id, f"{claim.claim_id}.1"] + claim.evidence_ids))),
                observation_type=ClaimClassificationType.DIRECT_OBSERVATION.value,
                confidence=claim.confidence,
                parent_claim_id=claim.claim_id,
                split_index=1,
                is_split=True,
                classification_rationale="Split from composite line-item/ratio claim: audited line item.",
            )
            subject = part1_text.split(" was")[0] if " was" in part1_text.lower() else (part1_text.split(" were")[0] if " were" in part1_text.lower() else part1_text)
            sub2_claim = f"{subject} was {part2_text}" if not part2_text.lower().startswith("representing") else f"{part1_text} {part2_text}"
            sub2 = ClassifiedClaim(
                claim_id=f"{claim.claim_id}.2",
                claim=sub2_claim,
                source=claim.source,
                source_date=claim.source_date,
                source_type="Calculated Non-GAAP Metric / Margin Ratio",
                evidence_ids=sorted(list(set([claim.claim_id, f"{claim.claim_id}.2"] + claim.evidence_ids))),
                observation_type=ClaimClassificationType.CALCULATED_RESULT.value,
                confidence=claim.confidence,
                parent_claim_id=claim.claim_id,
                split_index=2,
                is_split=True,
                classification_rationale="Split from composite line-item/ratio claim: derived percentage ratio.",
            )
            return [sub1, sub2]

        # Not composite: classify atomically
        classified_type, rationale = cls.classify_single_claim(claim)
        single = ClassifiedClaim(
            claim_id=claim.claim_id,
            claim=claim.claim,
            source=claim.source,
            source_date=claim.source_date,
            source_type=claim.source_type,
            evidence_ids=claim.evidence_ids,
            observation_type=classified_type.value,
            confidence=claim.confidence,
            parent_claim_id=None,
            split_index=None,
            is_split=False,
            classification_rationale=rationale,
        )
        return [single]

    @classmethod
    def classify_single_claim(cls, claim: TraceableClaim) -> Tuple[ClaimClassificationType, str]:
        """Determines the classification category for a single non-composite claim."""
        text = claim.claim.strip()
        src = (claim.source or "").lower()
        src_type = (claim.source_type or "").lower()

        # Check LLM Inference
        for pat in cls._INFERENCE_PATTERNS:
            if pat.search(text):
                return ClaimClassificationType.LLM_INFERENCE, "Contains qualitative deduction or competitive inference."

        # Check Derived / Calculated Result
        for pat in cls._CALCULATION_PATTERNS:
            if pat.search(text):
                return ClaimClassificationType.CALCULATED_RESULT, "Contains derived calculation, ratio, margin %, or growth rate."

        # Check Management Narrative Assertion
        if any(narrative_key in src for narrative_key in ["item 1", "business summary", "item 1a", "risk factors", "press release", "call"]) or \
           any(narrative_type in src_type for narrative_type in ["narrative", "assertion", "management", "press"]) or \
           claim.observation_type == "COMPANY_REPORTED_CLAIM":
            return ClaimClassificationType.COMPANY_REPORTED_CLAIM, "Originates from management narrative or business overview section."

        # Check Audited Financial Statement Line Item
        if any(fs_key in src for fs_key in ["item 8", "financial statement", "item 7", "md&a", "balance sheet", "operations", "cash flow", "form 10-k"]) or \
           "financial statement" in src_type or \
           claim.observation_type == "DIRECT_OBSERVATION":
            return ClaimClassificationType.DIRECT_OBSERVATION, "Direct primary financial statement or MD&A reported metric."

        # Default fallback if ambiguous
        return ClaimClassificationType.UNRESOLVED_CLAIM_TYPE, "Source provenance and claim nature are ambiguous."

    @classmethod
    def process_claims(cls, claims: List[TraceableClaim]) -> List[ClassifiedClaim]:
        """Processes a list of raw claims: splits composite claims and classifies all outputs."""
        processed: List[ClassifiedClaim] = []
        for c in claims:
            subs = cls.split_claim_if_composite(c)
            processed.extend(subs)
        return processed

    @classmethod
    def to_traceable_claims(cls, classified_claims: List[ClassifiedClaim]) -> List[TraceableClaim]:
        """Converts ClassifiedClaim objects back to TraceableClaim for schema compatibility."""
        res: List[TraceableClaim] = []
        for c in classified_claims:
            res.append(
                TraceableClaim(
                    claim_id=c.claim_id,
                    claim=c.claim,
                    source=c.source,
                    source_date=c.source_date,
                    source_type=c.source_type,
                    evidence_ids=c.evidence_ids,
                    observation_type=c.observation_type,
                    confidence=c.confidence,
                )
            )
        return res

    @classmethod
    def validate_atomic_claim_citations(
        cls,
        evidence_ids: List[str],
        classified_claims: List[ClassifiedClaim],
    ) -> Tuple[bool, List[str]]:
        """
        Validates that cited evidence_ids do not reference composite parent claims that were split.
        Returns (is_valid, list_of_violations).
        """
        split_parent_ids = {
            c.parent_claim_id for c in classified_claims if c.is_split and c.parent_claim_id
        }
        violations: List[str] = []
        for eid in evidence_ids:
            if eid in split_parent_ids:
                violations.append(
                    f"Evidence ID '{eid}' is a composite parent claim that has been split into atomic subclaims. "
                    "Assessments must cite specific atomic subclaim IDs, not mixed parent claims."
                )
        return (len(violations) == 0, violations)
