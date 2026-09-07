"""Adapter for Valuation FCFF Input Candidate v1.

Maps validated productive normalizations into typed valuation input candidates.
Enforces bit-for-bit value preservation, policy-driven role mapping, and strict
isolation from DCF or valuation engines.
"""

from datetime import datetime, timezone
from typing import List, Optional

from src.engine.contracts.valuation_fcff_input_candidate import (
    ValuationFcffCandidateValidatedInput,
    ValuationFcffInputCandidate,
    ValuationFcffInputCandidatePolicyV1,
    ValuationFcffHistoricalObservationReference,
    ValuationCandidateEvidenceReference,
    ValuationInputRoleEnum,
    ValuationInputCandidateStatusEnum,
    ValuationAuthorizationStatusEnum,
    DcfConnectionStatusEnum,
)


class ValuationFcffInputCandidateAdapter:
    """Adapts validated normalization inputs into valuation input candidates without opening files."""

    def __init__(
        self,
        policy: ValuationFcffInputCandidatePolicyV1,
        policy_filesystem_sha256: Optional[str] = None,
    ):
        self.policy = policy
        self.policy_filesystem_sha256 = policy_filesystem_sha256 or ""
        # Enforce policy constraints at instantiation
        if self.policy.allow_value_transformation:
            raise ValueError("POLICY_VIOLATION: Policy allows value transformation.")
        if self.policy.allow_currency_conversion:
            raise ValueError("POLICY_VIOLATION: Policy allows currency conversion.")
        if self.policy.allow_scaling:
            raise ValueError("POLICY_VIOLATION: Policy allows scaling.")
        if self.policy.allow_manual_override:
            raise ValueError("POLICY_VIOLATION: Policy allows manual override.")
        if not self.policy.require_not_authorized_valuation_state:
            raise ValueError("POLICY_VIOLATION: Policy must require not authorized valuation state.")
        if not self.policy.require_dcf_not_implemented:
            raise ValueError("POLICY_VIOLATION: Policy must require dcf not implemented.")

    def adapt(
        self,
        validated_input: ValuationFcffCandidateValidatedInput,
    ) -> ValuationFcffInputCandidate:
        """Adapts a validated input into a ValuationFcffInputCandidate."""
        norm = validated_input.productive_normalization
        cert = validated_input.methodological_certification

        # 1. Match role mapping rule from policy
        assigned_source_role = norm.normalization_role_assessment.assigned_role
        matching_rules = [
            rule for rule in self.policy.normalization_role_to_valuation_input_role_rules
            if rule.source_role == assigned_source_role
        ]

        if len(matching_rules) == 0:
            return self.create_blocked_candidate(
                validated_input=validated_input,
                blocking_reasons=[
                    f"NO_MATCHING_ROLE_RULE: No policy rule for source normalization role {assigned_source_role.value}"
                ],
            )
        elif len(matching_rules) > 1:
            return self.create_invalid_source_candidate(
                validated_input=validated_input,
                blocking_reasons=[
                    f"MULTIPLE_MATCHING_ROLE_RULES: Multiple rules matched source role {assigned_source_role.value}"
                ],
            )

        matched_rule = matching_rules[0]
        target_role = matched_rule.target_role
        rule_id = matched_rule.rule_id
        rule_version = matched_rule.rule_version
        limitations = [matched_rule.semantic_description]

        # 2. Strict value copy and preservation check
        source_fcff = norm.productive_normalized_fcff
        if source_fcff is None:
            return self.create_blocked_candidate(
                validated_input=validated_input,
                blocking_reasons=["NULL_PRODUCTIVE_NORMALIZED_FCFF"],
            )

        candidate_fcff = source_fcff
        if candidate_fcff != source_fcff:
            raise ValueError("VALUATION_CANDIDATE_VALUE_TRANSFORMATION_DETECTED")

        # 3. Build historical observations list
        historical_observations: List[ValuationFcffHistoricalObservationReference] = []
        for obs in norm.observations_used:
            historical_observations.append(
                ValuationFcffHistoricalObservationReference(
                    fiscal_year=obs.fiscal_year,
                    source_period_start=obs.source_period_start,
                    source_period_end=obs.source_period_end,
                    source_phase2c_year_hash=obs.source_phase2c_year_hash,
                )
            )

        if len(historical_observations) != len(norm.observations_used):
            raise ValueError("VALUATION_CANDIDATE_OBSERVATIONS_COUNT_MISMATCH")

        # 4. Build evidence references
        evidence_references = [
            ValuationCandidateEvidenceReference(
                source_artifact_reference=validated_input.source_productive_normalization_reference,
                source_artifact_filesystem_sha256=validated_input.source_productive_normalization_filesystem_sha256,
                source_artifact_canonical_hash=validated_input.source_productive_normalization_canonical_hash,
                source_field_path="productive_normalized_fcff",
                observed_value=candidate_fcff,
                evidence_role="PRODUCTIVE_NORMALIZATION_SOURCE",
            ),
            ValuationCandidateEvidenceReference(
                source_artifact_reference=validated_input.source_methodological_certification_reference,
                source_artifact_filesystem_sha256=validated_input.source_methodological_certification_filesystem_sha256,
                source_artifact_canonical_hash=validated_input.source_methodological_certification_canonical_hash,
                source_field_path="methodological_certification_status",
                observed_value=cert.methodological_certification_status.value,
                evidence_role="METHODOLOGICAL_CERTIFICATION_SOURCE",
            ),
            ValuationCandidateEvidenceReference(
                source_artifact_reference="config/policies/valuation_fcff_input_candidate_v1.json",
                source_artifact_filesystem_sha256=self.policy_filesystem_sha256,
                source_artifact_canonical_hash=self.policy.artifact_content_hash or "",
                source_field_path=f"rules[{rule_id}]",
                observed_value=target_role.value,
                evidence_role="ROLE_MAPPING_POLICY_RULE",
            ),
        ]

        candidate = ValuationFcffInputCandidate(
            ticker=validated_input.ticker,
            cik=validated_input.cik,
            legal_name=validated_input.legal_name,
            source_productive_normalization_run_id=validated_input.source_productive_normalization_run_id,
            source_productive_normalization_reference=validated_input.source_productive_normalization_reference,
            source_productive_normalization_filesystem_sha256=validated_input.source_productive_normalization_filesystem_sha256,
            source_productive_normalization_canonical_hash=validated_input.source_productive_normalization_canonical_hash,
            source_methodological_certification_run_id=validated_input.source_methodological_certification_run_id,
            source_methodological_certification_reference=validated_input.source_methodological_certification_reference,
            source_methodological_certification_filesystem_sha256=validated_input.source_methodological_certification_filesystem_sha256,
            source_methodological_certification_canonical_hash=validated_input.source_methodological_certification_canonical_hash,
            normalization_role=assigned_source_role,
            normalization_method=norm.normalization_method,
            normalized_fcff=candidate_fcff,
            currency=norm.currency,
            historical_observations=historical_observations,
            normalization_policy_id=norm.policy_id,
            normalization_policy_version=norm.policy_version,
            methodological_certification_status=cert.methodological_certification_status,
            valuation_input_role=target_role,
            valuation_input_role_rule_id=rule_id,
            valuation_input_role_rule_version=rule_version,
            valuation_input_candidate_status=ValuationInputCandidateStatusEnum.CANDIDATE_CREATED,
            valuation_authorization_status=ValuationAuthorizationStatusEnum.NOT_AUTHORIZED,
            dcf_connection_status=DcfConnectionStatusEnum.NOT_IMPLEMENTED,
            limitations=limitations,
            blocking_reasons=[],
            evidence_references=evidence_references,
            artifact_content_hash=None,
            generated_at=datetime.now(timezone.utc),
        )
        candidate.artifact_content_hash = candidate.compute_canonical_content_hash()
        return candidate

    def create_blocked_candidate(
        self,
        validated_input: ValuationFcffCandidateValidatedInput,
        blocking_reasons: List[str],
    ) -> ValuationFcffInputCandidate:
        """Creates a candidate in BLOCKED state."""
        norm = validated_input.productive_normalization
        cert = validated_input.methodological_certification

        candidate = ValuationFcffInputCandidate(
            ticker=validated_input.ticker,
            cik=validated_input.cik,
            legal_name=validated_input.legal_name,
            source_productive_normalization_run_id=validated_input.source_productive_normalization_run_id,
            source_productive_normalization_reference=validated_input.source_productive_normalization_reference,
            source_productive_normalization_filesystem_sha256=validated_input.source_productive_normalization_filesystem_sha256,
            source_productive_normalization_canonical_hash=validated_input.source_productive_normalization_canonical_hash,
            source_methodological_certification_run_id=validated_input.source_methodological_certification_run_id,
            source_methodological_certification_reference=validated_input.source_methodological_certification_reference,
            source_methodological_certification_filesystem_sha256=validated_input.source_methodological_certification_filesystem_sha256,
            source_methodological_certification_canonical_hash=validated_input.source_methodological_certification_canonical_hash,
            normalization_role=norm.normalization_role_assessment.assigned_role,
            normalization_method=norm.normalization_method,
            normalized_fcff=None,
            currency=norm.currency,
            historical_observations=[],
            normalization_policy_id=norm.policy_id,
            normalization_policy_version=norm.policy_version,
            methodological_certification_status=cert.methodological_certification_status,
            valuation_input_role=None,
            valuation_input_role_rule_id=None,
            valuation_input_role_rule_version=None,
            valuation_input_candidate_status=ValuationInputCandidateStatusEnum.BLOCKED,
            valuation_authorization_status=ValuationAuthorizationStatusEnum.NOT_AUTHORIZED,
            dcf_connection_status=DcfConnectionStatusEnum.NOT_IMPLEMENTED,
            limitations=[],
            blocking_reasons=blocking_reasons,
            evidence_references=[],
            artifact_content_hash=None,
            generated_at=datetime.now(timezone.utc),
        )
        candidate.artifact_content_hash = candidate.compute_canonical_content_hash()
        return candidate

    def create_invalid_source_candidate(
        self,
        validated_input: ValuationFcffCandidateValidatedInput,
        blocking_reasons: List[str],
    ) -> ValuationFcffInputCandidate:
        """Creates a candidate in INVALID_SOURCE state."""
        norm = validated_input.productive_normalization
        cert = validated_input.methodological_certification

        candidate = ValuationFcffInputCandidate(
            ticker=validated_input.ticker,
            cik=validated_input.cik,
            legal_name=validated_input.legal_name,
            source_productive_normalization_run_id=validated_input.source_productive_normalization_run_id,
            source_productive_normalization_reference=validated_input.source_productive_normalization_reference,
            source_productive_normalization_filesystem_sha256=validated_input.source_productive_normalization_filesystem_sha256,
            source_productive_normalization_canonical_hash=validated_input.source_productive_normalization_canonical_hash,
            source_methodological_certification_run_id=validated_input.source_methodological_certification_run_id,
            source_methodological_certification_reference=validated_input.source_methodological_certification_reference,
            source_methodological_certification_filesystem_sha256=validated_input.source_methodological_certification_filesystem_sha256,
            source_methodological_certification_canonical_hash=validated_input.source_methodological_certification_canonical_hash,
            normalization_role=norm.normalization_role_assessment.assigned_role,
            normalization_method=norm.normalization_method,
            normalized_fcff=None,
            currency=norm.currency,
            historical_observations=[],
            normalization_policy_id=norm.policy_id,
            normalization_policy_version=norm.policy_version,
            methodological_certification_status=cert.methodological_certification_status,
            valuation_input_role=None,
            valuation_input_role_rule_id=None,
            valuation_input_role_rule_version=None,
            valuation_input_candidate_status=ValuationInputCandidateStatusEnum.INVALID_SOURCE,
            valuation_authorization_status=ValuationAuthorizationStatusEnum.NOT_AUTHORIZED,
            dcf_connection_status=DcfConnectionStatusEnum.NOT_IMPLEMENTED,
            limitations=[],
            blocking_reasons=blocking_reasons,
            evidence_references=[],
            artifact_content_hash=None,
            generated_at=datetime.now(timezone.utc),
        )
        candidate.artifact_content_hash = candidate.compute_canonical_content_hash()
        return candidate
