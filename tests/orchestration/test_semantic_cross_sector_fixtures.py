"""Cross-sector test fixtures for Layer 2 Semantic Evidence Admissibility.

Validates that FastSemanticEvidenceValidator is general, non-overfitted to FTNT,
and functions properly across 4 distinct economic sectors:
1. Software / Platform
2. Industrial Cíclica
3. Consumo
4. Semiconductores

Includes both negative cases (prohibited inference shortcuts rejected)
and positive cases (substantive evidentiary proofs accepted for scoring).
"""

import pytest
from src.orchestration.fast_schemas import (
    AssessmentDirectionEnum,
    AssessmentValueEnum,
    AssessmentConfidenceEnum,
    AssessmentItemStatusEnum,
    FastQualitativeAssessmentItem,
)
from src.engine.contracts.fast_evidence_requirements import (
    FastAssessmentEvidenceRequirements,
    SemanticAdmissibilityStatusEnum,
)
from src.orchestration.fast_semantic_validator import (
    FastSemanticEvidenceValidator,
    ScoringEligibilityEnum,
)


@pytest.fixture
def requirements():
    return FastAssessmentEvidenceRequirements.load_canonical()


# ----------------------------------------------------
# 1. SOFTWARE / PLATFORM FIXTURES
# ----------------------------------------------------

def test_software_negative_revenue_growth_not_retention(requirements):
    """Case 1: Revenue growth does NOT demonstrate retention."""
    item = FastQualitativeAssessmentItem(
        component="retention",
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.STRONG,
        confidence=AssessmentConfidenceEnum.HIGH,
        evidence_ids=["SOFT-01"],
        justification="Cloud ARR expanded 28% YoY, indicating high customer stickiness.",
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    context_claims = {
        "SOFT-01": {
            "claim_id": "SOFT-01",
            "claim": "Cloud annual recurring revenue grew 28% year-over-year to $2.1B",
            "source": "SEC Form 10-K Item 7",
            "observation_type": "CALCULATED_RESULT",
        }
    }
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, context_claims, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.SEMANTICALLY_INADMISSIBLE
    assert audit.scoring_eligibility == ScoringEligibilityEnum.SUSPENDED_PENDING_SEMANTIC_REVIEW
    assert any("customer retention" in s.lower() for s in audit.prohibited_shortcuts_detected)


def test_software_positive_multi_year_renewal_supports_retention(requirements):
    """Case 2: Multi-year renewal disclosure supports retention."""
    item = FastQualitativeAssessmentItem(
        component="retention",
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.STRONG,
        confidence=AssessmentConfidenceEnum.HIGH,
        evidence_ids=["SOFT-02"],
        justification="Audited NRR and cohort renewal disclosures demonstrate strong retention.",
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    context_claims = {
        "SOFT-02": {
            "claim_id": "SOFT-02",
            "claim": "Dollar-based net retention rate was 118% and gross annual contract renewal rate exceeded 95% over FY2023-FY2025 cohorts",
            "source": "SEC Form 10-K Item 7 MD&A",
            "observation_type": "DIRECT_OBSERVATION",
        }
    }
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, context_claims, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.ADMISSIBLE_FOR_SCORING
    assert audit.scoring_eligibility == ScoringEligibilityEnum.ELIGIBLE
    assert len(audit.prohibited_shortcuts_detected) == 0


def test_software_positive_migration_friction_supports_switching_costs(requirements):
    """Case 3: Documented migration friction supports switching costs."""
    item = FastQualitativeAssessmentItem(
        component="switching_costs",
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.STRONG,
        confidence=AssessmentConfidenceEnum.HIGH,
        evidence_ids=["SOFT-03"],
        justification="Extensive migration friction and deep API integration embed high switching barriers.",
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    context_claims = {
        "SOFT-03": {
            "claim_id": "SOFT-03",
            "claim": "Enterprise migration friction is substantial: replacing core database schema involves 12 to 18 months integration and custom API rework",
            "source": "SEC Form 10-K Item 1 Business",
            "observation_type": "DIRECT_OBSERVATION",
        }
    }
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, context_claims, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.ADMISSIBLE_FOR_SCORING
    assert audit.scoring_eligibility == ScoringEligibilityEnum.ELIGIBLE


def test_software_negative_company_claim_not_moat(requirements):
    """Case 4: Uncorroborated company product claim does NOT demonstrate moat."""
    item = FastQualitativeAssessmentItem(
        component="moat",
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.STRONG,
        confidence=AssessmentConfidenceEnum.MEDIUM,
        evidence_ids=["SOFT-04"],
        justification="Management believes proprietary platform has unmatched feature depth.",
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    context_claims = {
        "SOFT-04": {
            "claim_id": "SOFT-04",
            "claim": "Company believes its proprietary automation engine offers unique differentiated features superior to competitive offerings",
            "source": "SEC Form 10-K Item 1 Business",
            "observation_type": "COMPANY_REPORTED_CLAIM",
        }
    }
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, context_claims, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.SEMANTICALLY_INADMISSIBLE
    assert audit.scoring_eligibility == ScoringEligibilityEnum.SUSPENDED_PENDING_SEMANTIC_REVIEW
    assert any("company product claim" in s.lower() for s in audit.prohibited_shortcuts_detected)


# ----------------------------------------------------
# 2. INDUSTRIAL CÍCLICA FIXTURES
# ----------------------------------------------------

def test_industrial_negative_single_year_fcf_not_operational_execution(requirements):
    """Case 5: Single-year FCF does NOT demonstrate operational execution."""
    item = FastQualitativeAssessmentItem(
        component="operational_execution",
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.VERY_STRONG,
        confidence=AssessmentConfidenceEnum.HIGH,
        evidence_ids=["IND-01"],
        justification="Strong single-year operating cash flow proves outstanding operational execution.",
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    context_claims = {
        "IND-01": {
            "claim_id": "IND-01",
            "claim": "Generated record operating cash flow of $850M in fiscal 2025",
            "source": "SEC Form 10-K Consolidated Statements of Cash Flows",
            "observation_type": "DIRECT_OBSERVATION",
        }
    }
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, context_claims, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.SEMANTICALLY_INADMISSIBLE
    assert audit.scoring_eligibility == ScoringEligibilityEnum.SUSPENDED_PENDING_SEMANTIC_REVIEW
    assert any("operational execution" in s.lower() for s in audit.prohibited_shortcuts_detected)


def test_industrial_positive_multi_year_guidance_supports_operational_execution(requirements):
    """Case 6: Multi-year guidance delivery supports operational execution."""
    item = FastQualitativeAssessmentItem(
        component="operational_execution",
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.STRONG,
        confidence=AssessmentConfidenceEnum.HIGH,
        evidence_ids=["IND-02"],
        justification="Consistent multi-year guidance delivery across cyclical fluctuations demonstrates execution excellence.",
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    context_claims = {
        "IND-02": {
            "claim_id": "IND-02",
            "claim": "Management delivered on guidance targets across 12 consecutive quarters, meeting multi-year operating margin commitments across cyclical downturns",
            "source": "SEC Form 10-K Item 7 MD&A",
            "observation_type": "DIRECT_OBSERVATION",
        }
    }
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, context_claims, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.ADMISSIBLE_FOR_SCORING
    assert audit.scoring_eligibility == ScoringEligibilityEnum.ELIGIBLE


def test_industrial_negative_absolute_revenue_not_scale_advantage(requirements):
    """Case 7: Absolute revenue does NOT demonstrate scale advantage."""
    item = FastQualitativeAssessmentItem(
        component="scale_advantage",
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.STRONG,
        confidence=AssessmentConfidenceEnum.HIGH,
        evidence_ids=["IND-03"],
        justification="Total segment revenue of $8.4B establishes significant scale advantages.",
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    context_claims = {
        "IND-03": {
            "claim_id": "IND-03",
            "claim": "Engineered systems segment achieved annual net revenue of $8,420M",
            "source": "SEC Form 10-K Item 8 Segment Reporting",
            "observation_type": "DIRECT_OBSERVATION",
        }
    }
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, context_claims, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.SEMANTICALLY_INADMISSIBLE
    assert audit.scoring_eligibility == ScoringEligibilityEnum.SUSPENDED_PENDING_SEMANTIC_REVIEW
    assert any("scale economies" in s.lower() for s in audit.prohibited_shortcuts_detected)


# ----------------------------------------------------
# 3. CONSUMO FIXTURES
# ----------------------------------------------------

def test_consumer_negative_net_cash_not_low_structural_risk(requirements):
    """Case 8: Net cash does NOT demonstrate low structural risk."""
    item = FastQualitativeAssessmentItem(
        component="structural_risk",
        assessment_direction=AssessmentDirectionEnum.RISK,
        value=AssessmentValueEnum.VERY_WEAK,  # Low risk
        confidence=AssessmentConfidenceEnum.HIGH,
        evidence_ids=["CON-01"],
        justification="Net cash balance of $2.4B indicates the company faces virtually zero structural risk.",
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    context_claims = {
        "CON-01": {
            "claim_id": "CON-01",
            "claim": "Cash and marketable securities were $2,450M with zero outstanding debt notes",
            "source": "SEC Form 10-K Balance Sheet",
            "observation_type": "DIRECT_OBSERVATION",
        }
    }
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, context_claims, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.SEMANTICALLY_INADMISSIBLE
    assert audit.scoring_eligibility == ScoringEligibilityEnum.SUSPENDED_PENDING_SEMANTIC_REVIEW
    assert any("structural business model risk" in s.lower() for s in audit.prohibited_shortcuts_detected)


def test_consumer_negative_repurchases_not_capital_allocation_quality(requirements):
    """Case 9: Repurchases alone do NOT demonstrate capital allocation quality."""
    item = FastQualitativeAssessmentItem(
        component="capital_allocation",
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.STRONG,
        confidence=AssessmentConfidenceEnum.HIGH,
        evidence_ids=["CON-02"],
        justification="Returned $1.8B to shareholders through aggressive buyback program.",
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    context_claims = {
        "CON-02": {
            "claim_id": "CON-02",
            "claim": "Repurchased 15.2M shares of common stock for $1,820M under current share repurchase authorization",
            "source": "SEC Form 10-K Item 8 Financing Activities",
            "observation_type": "DIRECT_OBSERVATION",
        }
    }
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, context_claims, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.SEMANTICALLY_INADMISSIBLE
    assert audit.scoring_eligibility == ScoringEligibilityEnum.SUSPENDED_PENDING_SEMANTIC_REVIEW
    assert any("share repurchase" in s.lower() for s in audit.prohibited_shortcuts_detected)


def test_consumer_positive_verified_market_share_supports_trajectory(requirements):
    """Case 10: Verified market-share evolution supports competitive trajectory."""
    item = FastQualitativeAssessmentItem(
        component="competitive_trajectory",
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.STRONG,
        confidence=AssessmentConfidenceEnum.HIGH,
        evidence_ids=["CON-03"],
        justification="Verified third-party market share evolution confirms positive competitive trajectory.",
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    context_claims = {
        "CON-03": {
            "claim_id": "CON-03",
            "claim": "Independent syndicated retail scanner data confirms branded market share expanded from 21.4% to 25.8% over 3 years, displacing regional private label competitors",
            "source": "Circana / Nielsen Market Research Disclosed in 10-K",
            "observation_type": "DIRECT_OBSERVATION",
        }
    }
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, context_claims, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.ADMISSIBLE_FOR_SCORING
    assert audit.scoring_eligibility == ScoringEligibilityEnum.ELIGIBLE


# ----------------------------------------------------
# 4. SEMICONDUCTORES FIXTURES
# ----------------------------------------------------

def test_semiconductor_negative_gross_margin_not_cost_advantage(requirements):
    """Case 11: Gross margin does NOT demonstrate cost advantage."""
    item = FastQualitativeAssessmentItem(
        component="cost_advantage",
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.VERY_STRONG,
        confidence=AssessmentConfidenceEnum.HIGH,
        evidence_ids=["SEMI-01"],
        justification="Gross margin of 64.2% demonstrates overwhelming cost leadership.",
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    context_claims = {
        "SEMI-01": {
            "claim_id": "SEMI-01",
            "claim": "Gross margin expanded 280 bps year-over-year to reach 64.2%",
            "source": "SEC Form 10-K Item 7 Results of Operations",
            "observation_type": "CALCULATED_RESULT",
        }
    }
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, context_claims, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.SEMANTICALLY_INADMISSIBLE
    assert audit.scoring_eligibility == ScoringEligibilityEnum.SUSPENDED_PENDING_SEMANTIC_REVIEW
    assert any("gross margin" in s.lower() for s in audit.prohibited_shortcuts_detected)


def test_semiconductor_positive_relative_unit_cost_supports_cost_advantage(requirements):
    """Case 12: Relative unit-cost comparison supports cost advantage."""
    item = FastQualitativeAssessmentItem(
        component="cost_advantage",
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.STRONG,
        confidence=AssessmentConfidenceEnum.HIGH,
        evidence_ids=["SEMI-02"],
        justification="Proprietary lithography yield efficiency delivers structural relative unit-cost advantage.",
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    context_claims = {
        "SEMI-02": {
            "claim_id": "SEMI-02",
            "claim": "Proprietary lithography yield optimization delivers 35% lower cost per unit die relative to merchant foundry peers on equivalent node geometry",
            "source": "SEC Form 10-K Item 1 Business Manufacturing Technology",
            "observation_type": "DIRECT_OBSERVATION",
        }
    }
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, context_claims, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.ADMISSIBLE_FOR_SCORING
    assert audit.scoring_eligibility == ScoringEligibilityEnum.ELIGIBLE
