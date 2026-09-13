import pytest
from src.orchestration.fast_schemas import (
    AssessmentDirectionEnum,
    AssessmentValueEnum,
    AssessmentConfidenceEnum,
    AssessmentItemStatusEnum,
    FastQualitativeAssessmentItem,
    FastQualitativeAssessmentBundle,
)
from src.orchestration.fast_qualitative_validator import FastQualitativeEvidenceValidator


def test_qualitative_validator_grounded():
    context = {
        "traceable_claims": [
            {
                "claim_id": "CLM_001",
                "claim": "Market share leader",
                "source": "SEC Form 10-K Item 1 Business",
                "source_date": "2026-07-29",
                "evidence_ids": ["EV_01"],
            },
            {
                "claim_id": "CLM_002",
                "claim": "High switching cost",
                "source": "SEC Form 10-K Item 1 Business",
                "source_date": "2026-07-29",
                "evidence_ids": ["EV_02"],
            },
        ]
    }

    bundle = FastQualitativeAssessmentBundle(
        ticker="TEST",
        cik="0001234567",
        strategy="MID_LARGE_CAP_V1",
        generated_at="2026-09-08T00:00:00Z",
        assessment_status="COMPLETED",
        assessments=[
            FastQualitativeAssessmentItem(
                component="moat",
                assessment_direction=AssessmentDirectionEnum.QUALITY,
                value=AssessmentValueEnum.VERY_STRONG,
                confidence=AssessmentConfidenceEnum.HIGH,
                evidence_ids=["CLM_001", "EV_02"],
                justification="Grounded claim from 10-K",
                status=AssessmentItemStatusEnum.COMPLETED,
            ),
        ],
    )

    sanitized, res = FastQualitativeEvidenceValidator.validate_and_sanitize_bundle(bundle, context, data_cutoff="2026-07-30")
    assert res.is_valid is True
    assert res.status == "GROUNDED_LINEAGE_VERIFIED"
    assert sanitized.assessments[0].value == AssessmentValueEnum.VERY_STRONG
    assert sanitized.decision_eligibility == "NOT_AUTHORIZED"


def test_qualitative_validator_control_1_missing_components():
    context = {
        "traceable_claims": [
            {
                "claim_id": "CLM_001",
                "claim": "Market share leader",
                "source": "SEC Form 10-K Item 1 Business",
                "source_date": "2026-07-29",
                "evidence_ids": [],
            }
        ]
    }

    bundle = FastQualitativeAssessmentBundle(
        ticker="TEST",
        cik="0001234567",
        strategy="MID_LARGE_CAP_V1",
        generated_at="2026-09-08T00:00:00Z",
        assessment_status="COMPLETED",
        assessments=[
            FastQualitativeAssessmentItem(
                component="moat",
                assessment_direction=AssessmentDirectionEnum.QUALITY,
                value=AssessmentValueEnum.VERY_STRONG,
                confidence=AssessmentConfidenceEnum.HIGH,
                evidence_ids=["CLM_001"],
                justification="Grounded claim from 10-K",
                status=AssessmentItemStatusEnum.COMPLETED,
            ),
        ],
    )

    expected = ["moat", "pricing_power", "capital_allocation"]
    sanitized, res = FastQualitativeEvidenceValidator.validate_and_sanitize_bundle(
        bundle, context, data_cutoff="2026-07-30", expected_components=expected
    )
    assert res.is_valid is False
    assert any("Control 1 Failure: Missing" in v for v in res.violations)
    # The missing components should have been injected as INSUFFICIENT_EVIDENCE
    comp_map = {it.component: it for it in sanitized.assessments}
    assert "pricing_power" in comp_map
    assert comp_map["pricing_power"].value == AssessmentValueEnum.INSUFFICIENT_EVIDENCE
    assert comp_map["pricing_power"].status == AssessmentItemStatusEnum.INSUFFICIENT_EVIDENCE


def test_qualitative_validator_control_2_cutoff_violation():
    context = {
        "traceable_claims": [
            {
                "claim_id": "CLM_POST_CUTOFF",
                "claim": "New product launch post cutoff",
                "source": "SEC Form 8-K",
                "source_date": "2026-08-15",
                "evidence_ids": [],
            }
        ]
    }

    bundle = FastQualitativeAssessmentBundle(
        ticker="TEST",
        cik="0001234567",
        strategy="MID_LARGE_CAP_V1",
        generated_at="2026-09-08T00:00:00Z",
        assessment_status="COMPLETED",
        assessments=[
            FastQualitativeAssessmentItem(
                component="competitive_growth_runway",
                assessment_direction=AssessmentDirectionEnum.QUALITY,
                value=AssessmentValueEnum.STRONG,
                confidence=AssessmentConfidenceEnum.HIGH,
                evidence_ids=["CLM_POST_CUTOFF"],
                justification="Claim after cutoff",
                status=AssessmentItemStatusEnum.COMPLETED,
            ),
        ],
    )

    sanitized, res = FastQualitativeEvidenceValidator.validate_and_sanitize_bundle(
        bundle, context, data_cutoff="2026-07-30"
    )
    assert res.is_valid is False
    assert sanitized.assessments[0].value == AssessmentValueEnum.INSUFFICIENT_EVIDENCE
    assert any("cutoff violations" in v for v in res.violations)


def test_qualitative_validator_ungrounded_downgrade():
    context = {
        "traceable_claims": [
            {"claim_id": "CLM_001", "claim": "Only claim", "evidence_ids": []},
        ]
    }

    bundle = FastQualitativeAssessmentBundle(
        ticker="TEST",
        cik="0001234567",
        strategy="MID_LARGE_CAP_V1",
        generated_at="2026-09-08T00:00:00Z",
        assessment_status="COMPLETED",
        assessments=[
            FastQualitativeAssessmentItem(
                component="pricing_power",
                assessment_direction=AssessmentDirectionEnum.QUALITY,
                value=AssessmentValueEnum.STRONG,
                confidence=AssessmentConfidenceEnum.HIGH,
                evidence_ids=["FABRICATED_CLAIM_999"],
                justification="Ungrounded pricing power assertion",
                status=AssessmentItemStatusEnum.COMPLETED,
            ),
        ],
    )

    sanitized, res = FastQualitativeEvidenceValidator.validate_and_sanitize_bundle(bundle, context)
    assert res.is_valid is False
    assert res.status == "UNGROUNDED_EVIDENCE_DETECTED"
    assert sanitized.assessments[0].value == AssessmentValueEnum.INSUFFICIENT_EVIDENCE
    assert sanitized.assessments[0].status == AssessmentItemStatusEnum.INSUFFICIENT_EVIDENCE
    assert sanitized.evidence_coverage == 0.0


def test_qualitative_validator_no_context():
    bundle = FastQualitativeAssessmentBundle(
        ticker="TEST",
        cik="0001234567",
        strategy="MID_LARGE_CAP_V1",
        generated_at="2026-09-08T00:00:00Z",
        assessment_status="COMPLETED",
        assessments=[
            FastQualitativeAssessmentItem(
                component="moat",
                assessment_direction=AssessmentDirectionEnum.QUALITY,
                value=AssessmentValueEnum.STRONG,
                confidence=AssessmentConfidenceEnum.MEDIUM,
                evidence_ids=["CLM_XYZ"],
                justification="Claim without context",
                status=AssessmentItemStatusEnum.COMPLETED,
            ),
        ],
    )

    sanitized, res = FastQualitativeEvidenceValidator.validate_and_sanitize_bundle(bundle, None)
    assert res.is_valid is False
    assert res.status == "NO_CONTEXT_CLAIMS"
    assert sanitized.assessments[0].value == AssessmentValueEnum.INSUFFICIENT_EVIDENCE


def test_synthetic_bundle_rejection():
    """Regression test ensuring synthetic/fabricated qualitative bundles are strictly rejected."""
    synthetic_items = [
        FastQualitativeAssessmentItem(
            component=comp,
            assessment_direction=AssessmentDirectionEnum.RISK if comp in ["deceleration_risk", "accounting_risk", "customer_or_product_concentration"] else AssessmentDirectionEnum.QUALITY,
            value=AssessmentValueEnum.VERY_STRONG,
            confidence=AssessmentConfidenceEnum.HIGH,
            evidence_ids=[f"fabricated_evidence_{comp}"],
            justification=f"Fabricated assertion for {comp}",
            status=AssessmentItemStatusEnum.COMPLETED,
        )
        for comp in [
            "organic_growth_quality",
            "addressable_market_runway",
            "competitive_growth_runway",
            "deceleration_risk",
            "moat",
            "pricing_power",
        ]
    ]

    synthetic_bundle = FastQualitativeAssessmentBundle(
        ticker="SYNTHETIC",
        cik="0000000000",
        strategy="MID_LARGE_CAP_V1",
        generated_at="2026-09-08T00:00:00Z",
        assessment_status="COMPLETED",
        assessments=synthetic_items,
    )

    # Validate against context with other claims (fabricated IDs ungrounded)
    context_with_other_claims = {
        "traceable_claims": [
            {
                "claim_id": "REAL_CLAIM_001",
                "claim": "Some real disclosure",
                "source": "SEC Form 10-K",
                "source_date": "2026-07-29",
                "evidence_ids": [],
            }
        ]
    }
    sanitized, res = FastQualitativeEvidenceValidator.validate_and_sanitize_bundle(
        synthetic_bundle, context_with_other_claims, data_cutoff="2026-07-30"
    )

    assert res.is_valid is False
    assert res.status == "UNGROUNDED_EVIDENCE_DETECTED"
    assert res.grounded_assessments_count == 0
    assert res.ungrounded_assessments_count == len(synthetic_items)
    assert sanitized.evidence_coverage == 0.0
    assert sanitized.decision_eligibility == "NOT_AUTHORIZED"
    for item in sanitized.assessments:
        assert item.value == AssessmentValueEnum.INSUFFICIENT_EVIDENCE
        assert item.status == AssessmentItemStatusEnum.INSUFFICIENT_EVIDENCE

