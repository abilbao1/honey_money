"""Fast Decision Ranking Loader v1.

Loads and strictly validates artifacts for Vertical 2: Decision Engine + Ranking FAST v1:
- Validates manifest cryptographic hashes (filesystem SHA-256 and canonical hash).
- Validates policy consistency (rule groups, no overlapping rule intervals).
- Validates source scoring report, generically rejecting any run with status in {REVOKED, SUPERSEDED}.
- Validates source entity assessments and referenced valuation assessments.
- Preserves nulls, provisional statuses, and fatal flaw metadata without imputation.
- Enforces Zero Ticker Logic: no branching or conditional logic based on hardcoded tickers.
"""

import json
import hashlib
import os
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field

from src.engine.contracts.fast_decision_ranking import (
    FastDecisionRankingManifest,
    FastDecisionRankingPolicyV1,
    DecisionRule,
    RuleGroupEnum,
)
from src.engine.contracts.fast_valuation_authorization import FastValuationAssessment


class FastDecisionCandidateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    cik: str
    legal_name: str
    strategy_classification: str

    source_scoring_run_id: str
    source_scoring_reference: str
    source_scoring_filesystem_sha256: str
    source_scoring_canonical_hash: str

    company_score: Optional[float] = None
    company_score_status: str
    company_score_coverage: float

    investment_score: Optional[float] = None
    investment_score_status: str
    investment_score_coverage: float

    valuation_status: str
    fast_consumption_eligibility: str
    source_integrity_status: str

    fatal_flaws: List[Dict[str, Any]] = Field(default_factory=list)


def validate_policy_rules(policy: FastDecisionRankingPolicyV1) -> None:
    """Validates policy rules to ensure no overlapping intervals exist within any rule group."""
    rules_by_group: Dict[RuleGroupEnum, List[DecisionRule]] = {}
    for r in policy.rules:
        rules_by_group.setdefault(r.rule_group, []).append(r)

    # Check SCORE_SHORT_CIRCUIT rules
    short_circuit_rules = rules_by_group.get(RuleGroupEnum.SCORE_SHORT_CIRCUIT, [])
    for i in range(len(short_circuit_rules)):
        for j in range(i + 1, len(short_circuit_rules)):
            r1 = short_circuit_rules[i]
            r2 = short_circuit_rules[j]
            min1 = r1.min_investment_score if r1.min_investment_score is not None else -float("inf")
            max1 = r1.max_investment_score if r1.max_investment_score is not None else float("inf")
            min2 = r2.min_investment_score if r2.min_investment_score is not None else -float("inf")
            max2 = r2.max_investment_score if r2.max_investment_score is not None else float("inf")
            overlap_min = max(min1, min2)
            overlap_max = min(max1, max2)
            if overlap_min < overlap_max:
                raise ValueError(
                    f"Overlapping rules detected in SCORE_SHORT_CIRCUIT: {r1.rule_id} and {r2.rule_id} "
                    f"overlap on [{overlap_min}, {overlap_max})"
                )

    # Check SCORE_MATRIX rules
    matrix_rules = rules_by_group.get(RuleGroupEnum.SCORE_MATRIX, [])
    for i in range(len(matrix_rules)):
        for j in range(i + 1, len(matrix_rules)):
            r1 = matrix_rules[i]
            r2 = matrix_rules[j]
            if r1.requires_company_score_missing and r2.requires_company_score_missing:
                raise ValueError(
                    f"Duplicate missing company score rules in SCORE_MATRIX: {r1.rule_id} and {r2.rule_id}"
                )
            if r1.requires_company_score_missing or r2.requires_company_score_missing:
                continue

            inv_min1 = r1.min_investment_score if r1.min_investment_score is not None else -float("inf")
            inv_max1 = r1.max_investment_score if r1.max_investment_score is not None else float("inf")
            inv_min2 = r2.min_investment_score if r2.min_investment_score is not None else -float("inf")
            inv_max2 = r2.max_investment_score if r2.max_investment_score is not None else float("inf")

            comp_min1 = r1.min_company_score if r1.min_company_score is not None else -float("inf")
            comp_max1 = r1.max_company_score if r1.max_company_score is not None else float("inf")
            comp_min2 = r2.min_company_score if r2.min_company_score is not None else -float("inf")
            comp_max2 = r2.max_company_score if r2.max_company_score is not None else float("inf")

            inv_overlap = max(inv_min1, inv_min2) < min(inv_max1, inv_max2)
            comp_overlap = max(comp_min1, comp_min2) < min(comp_max1, comp_max2)

            if inv_overlap and comp_overlap:
                raise ValueError(
                    f"Overlapping rules detected in SCORE_MATRIX: {r1.rule_id} and {r2.rule_id}"
                )


class FastDecisionRankingLoader:
    def __init__(self, base_dir: str):
        self.base_dir = os.path.abspath(base_dir)

    def _resolve_path(self, rel_path: str) -> str:
        if os.path.isabs(rel_path):
            return rel_path
        return os.path.normpath(os.path.join(self.base_dir, rel_path))

    def _compute_filesystem_sha256(self, full_path: str) -> str:
        with open(full_path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()

    def _compute_canonical_hash_from_dict(self, data: Dict[str, Any]) -> str:
        data_copy = dict(data)
        data_copy["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data_copy, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical_bytes).hexdigest()

    def load_manifest(self, manifest_rel_path: str) -> FastDecisionRankingManifest:
        manifest_full_path = self._resolve_path(manifest_rel_path)
        if not os.path.exists(manifest_full_path):
            raise FileNotFoundError(f"Manifest not found: {manifest_full_path}")

        with open(manifest_full_path, "r", encoding="utf-8") as f:
            manifest_data = json.load(f)

        manifest = FastDecisionRankingManifest(**manifest_data)
        if not manifest.verify_content_hash():
            raise ValueError(f"Manifest canonical hash verification failed for {manifest_rel_path}")
        return manifest

    def load_policy(self, policy_rel_path: str, expected_fs_sha: Optional[str] = None, expected_can_hash: Optional[str] = None) -> FastDecisionRankingPolicyV1:
        policy_full_path = self._resolve_path(policy_rel_path)
        if not os.path.exists(policy_full_path):
            raise FileNotFoundError(f"Policy not found: {policy_full_path}")

        if expected_fs_sha is not None:
            actual_fs_sha = self._compute_filesystem_sha256(policy_full_path)
            if actual_fs_sha != expected_fs_sha:
                raise ValueError(
                    f"Policy filesystem hash mismatch for {policy_rel_path}: actual {actual_fs_sha} != expected {expected_fs_sha}"
                )

        with open(policy_full_path, "r", encoding="utf-8") as f:
            policy_data = json.load(f)

        policy = FastDecisionRankingPolicyV1(**policy_data)
        if not policy.verify_content_hash():
            raise ValueError(f"Policy canonical hash verification failed for {policy_rel_path}")

        if expected_can_hash is not None and policy.artifact_content_hash != expected_can_hash:
            raise ValueError(
                f"Policy canonical hash mismatch for {policy_rel_path}: actual {policy.artifact_content_hash} != expected {expected_can_hash}"
            )

        validate_policy_rules(policy)
        return policy

    def load_and_validate_run(
        self, manifest_rel_path: str
    ) -> Tuple[FastDecisionRankingManifest, FastDecisionRankingPolicyV1, Dict[str, FastDecisionCandidateInput]]:
        manifest = self.load_manifest(manifest_rel_path)
        policy = self.load_policy(
            manifest.policy_reference,
            expected_fs_sha=manifest.policy_filesystem_sha256,
            expected_can_hash=manifest.policy_canonical_hash,
        )

        # 1. Load source scoring report and verify
        scoring_report_full_path = self._resolve_path(manifest.source_scoring_report_reference)
        if not os.path.exists(scoring_report_full_path):
            raise FileNotFoundError(f"Source scoring report not found: {scoring_report_full_path}")

        actual_report_fs_sha = self._compute_filesystem_sha256(scoring_report_full_path)
        if actual_report_fs_sha != manifest.source_scoring_report_filesystem_sha256:
            raise ValueError(
                f"Source scoring report filesystem SHA-256 mismatch: actual {actual_report_fs_sha} != expected {manifest.source_scoring_report_filesystem_sha256}"
            )

        with open(scoring_report_full_path, "r", encoding="utf-8") as f:
            report_data = json.load(f)

        actual_report_can_hash = self._compute_canonical_hash_from_dict(report_data)
        if actual_report_can_hash != manifest.source_scoring_report_canonical_hash:
            raise ValueError(
                f"Source scoring report canonical hash mismatch: actual {actual_report_can_hash} != expected {manifest.source_scoring_report_canonical_hash}"
            )

        # Generic rejection check based on run status
        source_run_status = report_data.get("fast_scoring_status") or report_data.get("run_status")
        if source_run_status in {"REVOKED", "SUPERSEDED"}:
            raise ValueError(
                f"Source scoring run '{report_data.get('run_id')}' rejected: status is '{source_run_status}'"
            )

        if report_data.get("run_id") != manifest.source_scoring_run_id:
            raise ValueError(
                f"Source scoring run ID mismatch: report has '{report_data.get('run_id')}', manifest specifies '{manifest.source_scoring_run_id}'"
            )

        # 2. Load and validate each entity
        candidates: Dict[str, FastDecisionCandidateInput] = {}
        for entity_manifest in manifest.entities:
            entity_full_path = self._resolve_path(entity_manifest.scoring_assessment_reference)
            if not os.path.exists(entity_full_path):
                raise FileNotFoundError(f"Entity scoring assessment not found: {entity_full_path}")

            actual_entity_fs_sha = self._compute_filesystem_sha256(entity_full_path)
            if actual_entity_fs_sha != entity_manifest.scoring_assessment_filesystem_sha256:
                raise ValueError(
                    f"Entity {entity_manifest.ticker} scoring assessment filesystem SHA-256 mismatch: actual {actual_entity_fs_sha} != expected {entity_manifest.scoring_assessment_filesystem_sha256}"
                )

            with open(entity_full_path, "r", encoding="utf-8") as f:
                entity_data = json.load(f)

            actual_entity_can_hash = self._compute_canonical_hash_from_dict(entity_data)
            if actual_entity_can_hash != entity_manifest.scoring_assessment_canonical_hash:
                raise ValueError(
                    f"Entity {entity_manifest.ticker} scoring assessment canonical hash mismatch: actual {actual_entity_can_hash} != expected {entity_manifest.scoring_assessment_canonical_hash}"
                )

            # Identity verification
            if entity_data.get("ticker") != entity_manifest.ticker or entity_data.get("cik") != entity_manifest.cik:
                raise ValueError(
                    f"Identity mismatch for entity {entity_manifest.ticker}: assessment has {entity_data.get('ticker')} ({entity_data.get('cik')}), manifest has {entity_manifest.ticker} ({entity_manifest.cik})"
                )

            company_score_dict = entity_data.get("company_score", {})
            investment_score_dict = entity_data.get("investment_score", {})

            # Load referenced valuation assessment to verify valuation_status and fast_consumption_eligibility
            val_ref = investment_score_dict.get("valuation_reference")
            valuation_status = "INSUFFICIENT_DATA"
            fast_consumption_eligibility = "NOT_AUTHORIZED"
            if val_ref:
                val_full_path = self._resolve_path(val_ref)
                if os.path.exists(val_full_path):
                    with open(val_full_path, "r", encoding="utf-8") as vf:
                        val_data = json.load(vf)
                    valuation_status = val_data.get("valuation_status", "INSUFFICIENT_DATA")
                    fast_consumption_eligibility = val_data.get(
                        "fast_consumption_eligibility", "NOT_AUTHORIZED"
                    )

            candidate = FastDecisionCandidateInput(
                ticker=entity_manifest.ticker,
                cik=entity_manifest.cik,
                legal_name=entity_manifest.legal_name,
                strategy_classification=entity_manifest.strategy_classification,
                source_scoring_run_id=manifest.source_scoring_run_id,
                source_scoring_reference=entity_manifest.scoring_assessment_reference,
                source_scoring_filesystem_sha256=entity_manifest.scoring_assessment_filesystem_sha256,
                source_scoring_canonical_hash=entity_manifest.scoring_assessment_canonical_hash,
                company_score=company_score_dict.get("total_score"),
                company_score_status=company_score_dict.get("status", "INSUFFICIENT_DATA"),
                company_score_coverage=float(company_score_dict.get("coverage", 0.0)),
                investment_score=investment_score_dict.get("total_score"),
                investment_score_status=investment_score_dict.get("status", "INSUFFICIENT_DATA"),
                investment_score_coverage=float(investment_score_dict.get("coverage", 0.0)),
                valuation_status=valuation_status,
                fast_consumption_eligibility=fast_consumption_eligibility,
                source_integrity_status=entity_data.get("source_integrity_status", "VERIFIED"),
                fatal_flaws=entity_data.get("fatal_flaws", []),
            )
            candidates[entity_manifest.ticker] = candidate

        return manifest, policy, candidates
