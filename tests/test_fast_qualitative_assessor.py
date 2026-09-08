import os
import yaml
import pytest
from pydantic import ValidationError
from src.orchestration.fast_schemas import (
    AssessmentDirectionEnum,
    AssessmentValueEnum,
    AssessmentConfidenceEnum,
    AssessmentItemStatusEnum,
    FastQualitativeAssessmentItem,
    FastQualitativeAssessmentBundle,
)

def test_agent_md_metadata_and_tools():
    agent_path = os.path.join(
        os.path.dirname(__file__), '..', '.agents', 'agents', 'synthesizer_fast', 'agent.md'
    )
    with open(agent_path, 'r', encoding='utf-8') as f:
        content = f.read()

    assert content.startswith('---')
    parts = content.split('---')
    frontmatter = yaml.safe_load(parts[1])

    assert frontmatter.get('name') == 'synthesizer_fast'
    assert frontmatter.get('functional_role') == 'FAST_QUALITATIVE_ASSESSOR'
    assert frontmatter.get('enable_write_tools') is False
    assert frontmatter.get('enable_mcp_tools') is False
    assert frontmatter.get('enable_web_tools') is False
    assert 'Receives structured quantitative metrics' in frontmatter.get('description', '')

    body = parts[2]
    assert 'score_calculation' not in body
    assert 'summary_markdown:' not in body
    assert 'NO genera resúmenes narrativos promocionales' in body
    assert 'NO calcula ni emite scores numéricos' in body
    assert 'NO asigna bandas' in body

def test_fast_qualitative_assessment_item_valid():
    item = FastQualitativeAssessmentItem(
        component='moat',
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.VERY_STRONG,
        confidence=AssessmentConfidenceEnum.HIGH,
        evidence_ids=['ev_sec_10k_001', 'ev_sec_10k_002'],
        justification='Dominant market share with high switching costs documented in 10-K filings.',
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    assert item.component == 'moat'
    assert item.assessment_direction == 'QUALITY'
    assert item.value == 'VERY_STRONG'
    assert len(item.evidence_ids) == 2

def test_fast_qualitative_assessment_item_risk_direction():
    item = FastQualitativeAssessmentItem(
        component='accounting_risk',
        assessment_direction=AssessmentDirectionEnum.RISK,
        value=AssessmentValueEnum.STRONG,
        confidence=AssessmentConfidenceEnum.MEDIUM,
        evidence_ids=['ev_audit_opinion_01'],
        justification='Frequent revisions to revenue recognition policy.',
        status=AssessmentItemStatusEnum.COMPLETED,
    )
    assert item.assessment_direction == 'RISK'
    assert item.value == 'STRONG'

def test_fast_qualitative_assessment_requires_evidence_for_positive_value():
    with pytest.raises(ValidationError) as exc_info:
        FastQualitativeAssessmentItem(
            component='pricing_power',
            assessment_direction=AssessmentDirectionEnum.QUALITY,
            value=AssessmentValueEnum.STRONG,
            confidence=AssessmentConfidenceEnum.HIGH,
            evidence_ids=[],
            justification='Hypothetical pricing power with no evidence.',
            status=AssessmentItemStatusEnum.COMPLETED,
        )
    assert 'evidence_ids must not be empty' in str(exc_info.value)

def test_fast_qualitative_assessment_insufficient_evidence_allowed_with_empty_ids():
    item = FastQualitativeAssessmentItem(
        component='capital_allocation',
        assessment_direction=AssessmentDirectionEnum.QUALITY,
        value=AssessmentValueEnum.INSUFFICIENT_EVIDENCE,
        confidence=AssessmentConfidenceEnum.INSUFFICIENT,
        evidence_ids=[],
        justification='No track record available for new management.',
        status=AssessmentItemStatusEnum.INSUFFICIENT_EVIDENCE,
    )
    assert item.value == AssessmentValueEnum.INSUFFICIENT_EVIDENCE
    assert item.status == AssessmentItemStatusEnum.INSUFFICIENT_EVIDENCE

def test_fast_qualitative_assessment_bundle_valid():
    bundle = FastQualitativeAssessmentBundle(
        ticker='MSFT',
        cik='0000789019',
        strategy='MID_LARGE_CAP_V1',
        assessment_status='COMPLETED',
        assessments=[
            FastQualitativeAssessmentItem(
                component='moat',
                assessment_direction=AssessmentDirectionEnum.QUALITY,
                value=AssessmentValueEnum.VERY_STRONG,
                confidence=AssessmentConfidenceEnum.HIGH,
                evidence_ids=['ev_001'],
                justification='High switching costs in enterprise ecosystem.',
            )
        ],
        unresolved_assessments=[],
        evidence_coverage=1.0,
        generated_at='2026-09-08T16:00:00Z',
        decision_eligibility='NOT_AUTHORIZED',
    )
    assert bundle.ticker == 'MSFT'
    assert bundle.decision_eligibility == 'NOT_AUTHORIZED'
    assert len(bundle.assessments) == 1
    d = bundle.model_dump()
    assert 'score' not in d
    assert 'band' not in d
    assert 'next_action' not in d
