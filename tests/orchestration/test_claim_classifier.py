"""Unit tests for Generic Claim Classifier and Splitter."""

import ast
import os
import pytest
from src.orchestration.fast_schemas import TraceableClaim
from src.orchestration.fast_claim_classifier import (
    FastClaimClassifier,
    ClaimClassificationType,
    ClassifiedClaim,
)


def test_classify_audited_financial_line_item():
    claim = TraceableClaim(
        claim_id="GEN-01",
        claim="Cash flow from operations was $2,500.0M",
        source="SEC Form 10-K FY2025 Item 8 Financial Statements",
        source_date="2026-02-25",
        source_type="Financial Statement",
        evidence_ids=["CFO"],
        observation_type="DIRECT_OBSERVATION",
        confidence="High",
    )
    res = FastClaimClassifier.split_claim_if_composite(claim)
    assert len(res) == 1
    assert res[0].observation_type == ClaimClassificationType.DIRECT_OBSERVATION.value
    assert res[0].is_split is False


def test_classify_management_narrative_claim():
    claim = TraceableClaim(
        claim_id="GEN-02",
        claim="Deferred revenue balance exceeded $6.0B as of year end, supported by growing enterprise adoption",
        source="SEC Form 10-K FY2025 Item 1 Business Summary",
        source_date="2026-02-25",
        source_type="Management Assertion",
        evidence_ids=["DeferredRevenue"],
        observation_type="COMPANY_REPORTED_CLAIM",
        confidence="High",
    )
    res = FastClaimClassifier.split_claim_if_composite(claim)
    assert len(res) == 1
    assert res[0].observation_type == ClaimClassificationType.COMPANY_REPORTED_CLAIM.value


def test_classify_calculated_result():
    claim = TraceableClaim(
        claim_id="GEN-03",
        claim="Gross profit was $5,000M, representing an 80.0% gross margin",
        source="SEC Form 10-K FY2025 Item 7 MD&A",
        source_date="2026-02-25",
        source_type="Financial Statement",
        evidence_ids=["GrossProfit"],
        observation_type="DIRECT_OBSERVATION",
        confidence="High",
    )
    res = FastClaimClassifier.split_claim_if_composite(claim)
    assert len(res) == 1
    assert res[0].observation_type == ClaimClassificationType.CALCULATED_RESULT.value


def test_classify_llm_inference():
    claim = TraceableClaim(
        claim_id="GEN-04",
        claim="Consistent operating profitability reflects a strong competitive moat against market rivals",
        source="Analyst Synthesis",
        source_date="2026-02-25",
        source_type="Synthesis",
        evidence_ids=["Moat"],
        observation_type="LLM_INFERENCE",
        confidence="Medium",
    )
    res = FastClaimClassifier.split_claim_if_composite(claim)
    assert len(res) == 1
    assert res[0].observation_type == ClaimClassificationType.LLM_INFERENCE.value


def test_classify_unresolved_claim():
    claim = TraceableClaim(
        claim_id="GEN-05",
        claim="General sector sentiment remained favorable",
        source="Unknown Source",
        source_date="2026-02-25",
        source_type="Unknown",
        evidence_ids=[],
        observation_type="UNKNOWN",
        confidence="Low",
    )
    res = FastClaimClassifier.split_claim_if_composite(claim)
    assert len(res) == 1
    assert res[0].observation_type == ClaimClassificationType.UNRESOLVED_CLAIM_TYPE.value


def test_split_capex_and_fcf_composite_claim():
    claim = TraceableClaim(
        claim_id="GEN-08",
        claim="Capital expenditures were $364.8M, generating $2,225.8M in free cash flow",
        source="SEC Form 10-K FY2025 Item 7 MD&A",
        source_date="2026-02-25",
        source_type="Financial Statement",
        evidence_ids=["CapEx", "FreeCashFlow"],
        observation_type="DIRECT_OBSERVATION",
        confidence="High",
    )
    res = FastClaimClassifier.split_claim_if_composite(claim)
    assert len(res) == 2

    sub1, sub2 = res[0], res[1]
    # Subclaim 1: CapEx
    assert sub1.claim_id == "GEN-08.1"
    assert sub1.parent_claim_id == "GEN-08"
    assert sub1.split_index == 1
    assert sub1.is_split is True
    assert sub1.observation_type == ClaimClassificationType.DIRECT_OBSERVATION.value
    assert "Capital expenditures were $364.8M" in sub1.claim
    assert "GEN-08" in sub1.evidence_ids
    assert "GEN-08.1" in sub1.evidence_ids

    # Subclaim 2: FCF
    assert sub2.claim_id == "GEN-08.2"
    assert sub2.parent_claim_id == "GEN-08"
    assert sub2.split_index == 2
    assert sub2.is_split is True
    assert sub2.observation_type == ClaimClassificationType.CALCULATED_RESULT.value
    assert "free cash flow" in sub2.claim.lower()
    assert "GEN-08" in sub2.evidence_ids
    assert "GEN-08.2" in sub2.evidence_ids


def test_split_repurchase_and_funding_composite_claim():
    claim = TraceableClaim(
        claim_id="GEN-10",
        claim="Company repurchased over $1.5B in common stock under its share repurchase program, funded without bank borrowings",
        source="SEC Form 10-K FY2025 Item 7 MD&A",
        source_date="2026-02-25",
        source_type="Management Assertion",
        evidence_ids=["ShareRepurchase"],
        observation_type="COMPANY_REPORTED_CLAIM",
        confidence="High",
    )
    res = FastClaimClassifier.split_claim_if_composite(claim)
    assert len(res) == 2

    sub1, sub2 = res[0], res[1]
    assert sub1.claim_id == "GEN-10.1"
    assert sub1.parent_claim_id == "GEN-10"
    assert sub1.split_index == 1
    assert sub1.is_split is True
    assert sub1.observation_type == ClaimClassificationType.DIRECT_OBSERVATION.value

    assert sub2.claim_id == "GEN-10.2"
    assert sub2.parent_claim_id == "GEN-10"
    assert sub2.split_index == 2
    assert sub2.is_split is True
    assert sub2.observation_type == ClaimClassificationType.COMPANY_REPORTED_CLAIM.value


def test_assessment_must_cite_atomic_subclaim_not_mixed_parent():
    composite_claim = TraceableClaim(
        claim_id="GEN-08",
        claim="Capital expenditures were $364.8M, generating $2,225.8M in free cash flow",
        source="SEC Form 10-K FY2025 Item 7 MD&A",
        source_date="2026-02-25",
        source_type="Financial Statement",
        evidence_ids=["CapEx", "FreeCashFlow"],
        observation_type="DIRECT_OBSERVATION",
        confidence="High",
    )
    unsplit_claim = TraceableClaim(
        claim_id="GEN-01",
        claim="Cash flow from operations was $2,500.0M",
        source="SEC Form 10-K FY2025 Item 8",
        source_date="2026-02-25",
        source_type="Financial Statement",
        evidence_ids=["CFO"],
        observation_type="DIRECT_OBSERVATION",
        confidence="High",
    )
    classified_claims = FastClaimClassifier.process_claims([composite_claim, unsplit_claim])

    # Case 1: Assessment cites the composite parent claim ID (GEN-08) -> REJECTED
    is_valid, violations = FastClaimClassifier.validate_atomic_claim_citations(
        ["GEN-08"], classified_claims
    )
    assert is_valid is False
    assert len(violations) == 1
    assert "composite parent claim" in violations[0]
    assert "GEN-08" in violations[0]

    # Case 2: Assessment cites the atomic subclaim ID (GEN-08.1 or GEN-08.2) -> ACCEPTED
    is_valid_sub, violations_sub = FastClaimClassifier.validate_atomic_claim_citations(
        ["GEN-08.1", "GEN-08.2"], classified_claims
    )
    assert is_valid_sub is True
    assert len(violations_sub) == 0

    # Case 3: Assessment cites an atomic unsplit claim (GEN-01) -> ACCEPTED
    is_valid_unsplit, violations_unsplit = FastClaimClassifier.validate_atomic_claim_citations(
        ["GEN-01"], classified_claims
    )
    assert is_valid_unsplit is True
    assert len(violations_unsplit) == 0


def test_split_line_item_and_ratio_composite_claim():
    """Verifies that an audited line item and a derived ratio are cleanly split into two atomic claims."""
    claim = TraceableClaim(
        claim_id="EXP-08",
        claim="R&D expense was $923.4M, 13.6% of revenue",
        source="SEC Form 10-K FY2025 Item 7 MD&A",
        source_date="2026-02-25",
        source_type="Financial Statement",
        evidence_ids=["RD_Expense"],
        observation_type="DIRECT_OBSERVATION",
        confidence="High",
    )
    res = FastClaimClassifier.split_claim_if_composite(claim)
    assert len(res) == 2

    sub1, sub2 = res[0], res[1]
    # Subclaim 1: Audited Dollar Amount
    assert sub1.claim_id == "EXP-08.1"
    assert sub1.parent_claim_id == "EXP-08"
    assert sub1.split_index == 1
    assert sub1.is_split is True
    assert sub1.observation_type == ClaimClassificationType.DIRECT_OBSERVATION.value
    assert "R&D expense was $923.4M" in sub1.claim
    assert "EXP-08" in sub1.evidence_ids

    # Subclaim 2: Derived Percentage Ratio
    assert sub2.claim_id == "EXP-08.2"
    assert sub2.parent_claim_id == "EXP-08"
    assert sub2.split_index == 2
    assert sub2.is_split is True
    assert sub2.observation_type == ClaimClassificationType.CALCULATED_RESULT.value
    assert "13.6% of revenue" in sub2.claim
    assert "EXP-08" in sub2.evidence_ids


def test_heterogeneous_claims_across_sectors():
    """
    Tests claim classification across 4 diverse business sectors:
    1. Software/Cybersecurity
    2. Industrial Cyclical
    3. Consumer Goods
    4. Semiconductors
    Verifying proper handling of all 10 claim natures without entity-specific logic.
    """
    test_cases = [
        # 1. Cybersecurity: Non-GAAP Operating Margin
        TraceableClaim(
            claim_id="SEC-CYBER-01",
            claim="Operating margin expanded 320 bps to 28.4% on strong subscription mix",
            source="SEC Form 10-K Item 7 MD&A",
            source_date="2026-02-15",
            source_type="Calculated Metric",
            evidence_ids=[],
            observation_type="CALCULATED_RESULT",
            confidence="High",
        ),
        # 2. Industrial: Audited Backlog Line Item
        TraceableClaim(
            claim_id="SEC-IND-01",
            claim="Total backlog of firm orders was $12,450.0M at year end",
            source="SEC Form 10-K Item 8 Financial Statements Note 4",
            source_date="2026-02-20",
            source_type="Financial Statement Note",
            evidence_ids=[],
            observation_type="DIRECT_OBSERVATION",
            confidence="High",
        ),
        # 3. Industrial: Risk Factor (Item 1A)
        TraceableClaim(
            claim_id="SEC-IND-02",
            claim="Supply chain bottlenecks and raw material tariff volatility could affect operating margins",
            source="SEC Form 10-K Item 1A Risk Factors",
            source_date="2026-02-20",
            source_type="Risk Disclosure",
            evidence_ids=[],
            observation_type="COMPANY_REPORTED_CLAIM",
            confidence="Medium",
        ),
        # 4. Consumer: Commercial Strategy in Item 1
        TraceableClaim(
            claim_id="SEC-CONS-01",
            claim="Products are distributed through third-party bottlers and regional grocery distributors",
            source="SEC Form 10-K Item 1 Business Overview",
            source_date="2026-02-28",
            source_type="Business Description",
            evidence_ids=[],
            observation_type="COMPANY_REPORTED_CLAIM",
            confidence="High",
        ),
        # 5. Consumer: Calculated Gross Margin
        TraceableClaim(
            claim_id="SEC-CONS-02",
            claim="Gross margin was 52.3% compared to 50.1% in the prior year",
            source="SEC Form 10-K Item 7 MD&A",
            source_date="2026-02-28",
            source_type="MD&A",
            evidence_ids=[],
            observation_type="CALCULATED_RESULT",
            confidence="High",
        ),
        # 6. Semiconductor: Audited Fab Capex Line Item
        TraceableClaim(
            claim_id="SEC-SEMI-01",
            claim="Capital expenditures for semiconductor fabrication equipment totaled $4,200.0M",
            source="SEC Form 10-K Item 7 Cash Flow and Liquidity",
            source_date="2026-02-10",
            source_type="Financial Statement",
            evidence_ids=[],
            observation_type="DIRECT_OBSERVATION",
            confidence="High",
        ),
        # 7. Semiconductor: LLM Inference on Moat
        TraceableClaim(
            claim_id="SEC-SEMI-02",
            claim="Proprietary foundry tooling indicates a dominant position and pricing power over chip buyers",
            source="Analyst Commentary",
            source_date="2026-02-10",
            source_type="Analysis",
            evidence_ids=[],
            observation_type="LLM_INFERENCE",
            confidence="Medium",
        ),
        # 8. Ambiguous Claim with No Verifiable Provenance
        TraceableClaim(
            claim_id="SEC-AMB-01",
            claim="Overall market dynamics continue to trend positively",
            source="General Market Report",
            source_date="2026-01-01",
            source_type="Third Party",
            evidence_ids=[],
            observation_type="UNKNOWN",
            confidence="Low",
        ),
    ]

    classified = FastClaimClassifier.process_claims(test_cases)
    classified_map = {c.claim_id: c for c in classified}

    # Verify classifications
    assert classified_map["SEC-CYBER-01"].observation_type == ClaimClassificationType.CALCULATED_RESULT.value
    assert classified_map["SEC-IND-01"].observation_type == ClaimClassificationType.DIRECT_OBSERVATION.value
    assert classified_map["SEC-IND-02"].observation_type == ClaimClassificationType.COMPANY_REPORTED_CLAIM.value
    assert classified_map["SEC-CONS-01"].observation_type == ClaimClassificationType.COMPANY_REPORTED_CLAIM.value
    assert classified_map["SEC-CONS-02"].observation_type == ClaimClassificationType.CALCULATED_RESULT.value
    assert classified_map["SEC-SEMI-01"].observation_type == ClaimClassificationType.DIRECT_OBSERVATION.value
    assert classified_map["SEC-SEMI-02"].observation_type == ClaimClassificationType.LLM_INFERENCE.value
    assert classified_map["SEC-AMB-01"].observation_type == ClaimClassificationType.UNRESOLVED_CLAIM_TYPE.value


def test_zero_ticker_logic_ast_inspection():
    target_file = os.path.abspath("src/orchestration/fast_claim_classifier.py")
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
