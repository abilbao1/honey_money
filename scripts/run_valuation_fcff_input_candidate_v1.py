"""Runner script for Valuation FCFF Input Candidate v1.

Executes candidate generation strictly driven by manifest references.
Produces run_20260907_valuation_fcff_input_candidate_v1 with isolated
candidates for MSFT and MCFT.
"""

import os
import sys
import json
import hashlib
from datetime import datetime, timezone

base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

from src.engine.contracts.valuation_fcff_input_candidate import (
    ValuationFcffInputCandidate,
    ValuationFcffInputCandidateReport,
    ValuationFcffInputCandidatePolicyV1,
    ValuationFcffInputCandidateManifest,
    ValuationFcffCandidateRunStatusEnum,
    ValuationInputCandidateStatusEnum,
    ValuationAuthorizationStatusEnum,
    DcfConnectionStatusEnum,
)
from src.engine.loaders.valuation_fcff_candidate_input_loader import ValuationFcffCandidateInputLoader
from src.engine.adapters.valuation_fcff_input_candidate_adapter import ValuationFcffInputCandidateAdapter


def run_valuation_fcff_input_candidate_v1(manifest_path: str = None) -> ValuationFcffInputCandidateReport:
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if manifest_path is None:
        manifest_path = os.path.join(base_dir, "data", "manifests", "valuation_fcff_input_candidate_v1_manifest.json")

    # 1. Load and validate manifest
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest_raw = json.load(f)

    manifest = ValuationFcffInputCandidateManifest(**manifest_raw)
    if not manifest.verify_content_hash():
        raise ValueError("Manifest canonical hash verification failed.")

    # 2. Load and validate policy
    policy_path = os.path.join(base_dir, manifest.policy_reference)
    with open(policy_path, "rb") as f:
        actual_policy_fs_hash = hashlib.sha256(f.read()).hexdigest()
    if actual_policy_fs_hash != manifest.policy_filesystem_sha256:
        raise ValueError(
            f"Policy filesystem hash mismatch: {actual_policy_fs_hash} != {manifest.policy_filesystem_sha256}"
        )

    with open(policy_path, "r", encoding="utf-8") as f:
        policy_raw = json.load(f)
    policy = ValuationFcffInputCandidatePolicyV1(**policy_raw)
    if policy.artifact_content_hash != manifest.policy_canonical_hash:
        raise ValueError(
            f"Policy canonical hash mismatch: {policy.artifact_content_hash} != {manifest.policy_canonical_hash}"
        )
    if not policy.verify_content_hash():
        raise ValueError("Policy internal canonical hash verification failed.")

    # 3. Instantiate loader and adapter
    loader = ValuationFcffCandidateInputLoader(base_dir=base_dir, policy=policy)
    adapter = ValuationFcffInputCandidateAdapter(
        policy=policy,
        policy_filesystem_sha256=manifest.policy_filesystem_sha256,
    )

    output_run_id = manifest.output_run_id
    output_run_dir = os.path.join(base_dir, "data", "runs", output_run_id)
    os.makedirs(output_run_dir, exist_ok=True)

    results = []
    created_count = 0
    blocked_count = 0
    invalid_count = 0

    for entity in manifest.entities:
        validated_input = loader.load_and_validate(
            productive_normalization_reference=entity.productive_normalization_reference,
            expected_productive_filesystem_sha256=entity.productive_normalization_filesystem_sha256,
            expected_productive_canonical_hash=entity.productive_normalization_canonical_hash,
            methodological_certification_reference=entity.methodological_certification_reference,
            expected_certification_filesystem_sha256=entity.methodological_certification_filesystem_sha256,
            expected_certification_canonical_hash=entity.methodological_certification_canonical_hash,
            expected_productive_run_id=manifest.source_productive_normalization_run_id,
            expected_certification_run_id=manifest.source_methodological_certification_run_id,
        )

        candidate = adapter.adapt(validated_input)

        # Count status
        if candidate.valuation_input_candidate_status == ValuationInputCandidateStatusEnum.CANDIDATE_CREATED:
            created_count += 1
        elif candidate.valuation_input_candidate_status == ValuationInputCandidateStatusEnum.BLOCKED:
            blocked_count += 1
        elif candidate.valuation_input_candidate_status == ValuationInputCandidateStatusEnum.INVALID_SOURCE:
            invalid_count += 1

        results.append(candidate)

        # Persist individual candidate
        entity_dir = os.path.join(output_run_dir, entity.ticker)
        os.makedirs(entity_dir, exist_ok=True)
        entity_path = os.path.join(entity_dir, "valuation_fcff_input_candidate.json")
        with open(entity_path, "w", encoding="utf-8") as f:
            json.dump(candidate.model_dump(mode="json"), f, indent=2)

    # 4. Build report
    if invalid_count > 0:
        run_status = ValuationFcffCandidateRunStatusEnum.INVALID_RUN
    elif blocked_count > 0:
        run_status = ValuationFcffCandidateRunStatusEnum.COMPLETED_WITH_BLOCKED_ENTITIES
    else:
        run_status = ValuationFcffCandidateRunStatusEnum.COMPLETED_LIMITED_SCOPE

    report = ValuationFcffInputCandidateReport(
        run_id=output_run_id,
        valuation_fcff_candidate_status=run_status,
        policy_id=policy.policy_id,
        policy_version=policy.version,
        policy_hash=policy.artifact_content_hash,
        manifest_reference=os.path.relpath(manifest_path, base_dir),
        source_productive_normalization_run_id=manifest.source_productive_normalization_run_id,
        source_methodological_certification_run_id=manifest.source_methodological_certification_run_id,
        scope_entities_count=len(manifest.entities),
        candidates_created_count=created_count,
        candidates_blocked_count=blocked_count,
        invalid_source_count=invalid_count,
        valuation_authorization_status=ValuationAuthorizationStatusEnum.NOT_AUTHORIZED,
        dcf_connection_status=DcfConnectionStatusEnum.NOT_IMPLEMENTED,
        results=results,
        artifact_content_hash=None,
        generated_at=datetime.now(timezone.utc),
    )
    report.artifact_content_hash = report.compute_canonical_hash()

    report_path = os.path.join(output_run_dir, "valuation_fcff_input_candidate_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(mode="json"), f, indent=2)

    print(f"Run {output_run_id} completed successfully.")
    print(f"Report written to: {report_path}")
    print(f"Candidates created: {created_count}, Blocked: {blocked_count}, Invalid: {invalid_count}")
    return report


if __name__ == "__main__":
    run_valuation_fcff_input_candidate_v1()
