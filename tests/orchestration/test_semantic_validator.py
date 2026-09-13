"""Unit tests for Fast Semantic Evidence Validator (Layer 2)."""

import ast
import os
import pytest
from src.orchestration.fast_schemas import (
    AssessmentDirectionEnum,
    AssessmentValueEnum,
    AssessmentConfidenceEnum,
    AssessmentItemStatusEnum,
    FastQualitativeAssessmentItem,
    FastQualitativeAssessmentBundle,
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


def test_prohibited_shortcut_retention_flagged(requirements):
    item = FastQualitativeAssessmentItem(
        component="retention",
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.MODERATE,
        confidence=AssessmentConfidenceEnum.MEDIUM,
        evidence_ids=["CLM-03"],
        justification="Services revenue grew 16.1% YoY, indicating good retention.",
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    context_claims = {
        "CLM-03": {
            "claim_id": "CLM-03",
            "claim": "Services revenue was $4,582.0M, up 16.1% YoY",
            "source": "SEC Form 10-K Item 7 MD&A",
        }
    }
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, context_claims, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.SEMANTICALLY_INADMISSIBLE
    assert audit.scoring_eligibility == ScoringEligibilityEnum.SUSPENDED_PENDING_SEMANTIC_REVIEW
    assert any("customer retention" in s.lower() for s in audit.prohibited_shortcuts_detected)


def test_admissible_retention_evidence(requirements):
    item = FastQualitativeAssessmentItem(
        component="retention",
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.STRONG,
        confidence=AssessmentConfidenceEnum.HIGH,
        evidence_ids=["CLM-RET"],
        justification="Net expansion rate was 115% and gross churn was under 4%.",
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    context_claims = {
        "CLM-RET": {
            "claim_id": "CLM-RET",
            "claim": "Dollar-based net retention rate was 115% across enterprise customer cohorts",
            "source": "SEC Form 10-K Item 7 MD&A",
        }
    }
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, context_claims, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.SEMANTICALLY_ADMISSIBLE
    assert audit.scoring_eligibility == ScoringEligibilityEnum.ELIGIBLE
    assert len(audit.prohibited_shortcuts_detected) == 0


def test_prohibited_shortcut_cost_advantage_flagged(requirements):
    item = FastQualitativeAssessmentItem(
        component="cost_advantage",
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.STRONG,
        confidence=AssessmentConfidenceEnum.HIGH,
        evidence_ids=["CLM-GM"],
        justification="Total gross margin was 80.5%.",
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    context_claims = {
        "CLM-GM": {
            "claim_id": "CLM-GM",
            "claim": "Total gross margin was 80.5%",
            "source": "SEC Form 10-K Item 7 MD&A",
        }
    }
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, context_claims, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.SEMANTICALLY_INADMISSIBLE
    assert audit.scoring_eligibility == ScoringEligibilityEnum.SUSPENDED_PENDING_SEMANTIC_REVIEW
    assert any("gross margin" in s.lower() for s in audit.prohibited_shortcuts_detected)


def test_prohibited_shortcut_structural_risk_flagged(requirements):
    item = FastQualitativeAssessmentItem(
        component="structural_risk",
        assessment_direction=AssessmentDirectionEnum.RISK,
        value=AssessmentValueEnum.VERY_WEAK,
        confidence=AssessmentConfidenceEnum.MEDIUM,
        evidence_ids=["CLM-CASH", "CLM-DEBT"],
        justification="Cash $2.5B exceeds debt $996M.",
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    context_claims = {
        "CLM-CASH": {"claim": "Cash and marketable securities totaled $2,495.3M", "source": "10-K"},
        "CLM-DEBT": {"claim": "Senior notes debt was $996.3M", "source": "10-K"},
    }
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, context_claims, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.SEMANTICALLY_INADMISSIBLE
    assert audit.scoring_eligibility == ScoringEligibilityEnum.SUSPENDED_PENDING_SEMANTIC_REVIEW


def test_insufficient_evidence_preservation(requirements):
    item = FastQualitativeAssessmentItem(
        component="pricing_power",
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.INSUFFICIENT_EVIDENCE,
        confidence=AssessmentConfidenceEnum.INSUFFICIENT,
        evidence_ids=[],
        justification="No primary filing evidence available in context dossier.",
        status=AssessmentItemStatusEnum.INSUFFICIENT_EVIDENCE,
    )
    audit = FastSemanticEvidenceValidator.evaluate_single_assessment(item, {}, requirements)
    assert audit.semantic_admissibility == SemanticAdmissibilityStatusEnum.INSUFFICIENT_EVIDENCE_VALID
    assert audit.scoring_eligibility == ScoringEligibilityEnum.NOT_ELIGIBLE


def test_zero_ticker_logic_semantic_validator_ast_inspection():
    target_file = os.path.abspath("src/orchestration/fast_semantic_validator.py")
    forbidden_tickers = {"FTNT", "MSFT", "MCFT", "FICO", "NVDA", "HALO", "MNST"}
    with open(target_file, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=target_file)

    for node in ast.walk(tree):
        if isinstance(node, (ast.If, ast.IfExp)):
            for sub in ast.walk(node.test):
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                    assert sub.value not in forbidden_tickers, (
                        f"Hardcoded ticker {sub.value} found in condition at {target_file}:{sub.lineno}"
                    )
        elif isinstance(node, ast.Compare):
            for sub in [node.left] + node.comparators:
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                    assert sub.value not in forbidden_tickers, (
                        f"Hardcoded ticker {sub.value} found in comparison at {target_file}:{sub.lineno}"
                    )
