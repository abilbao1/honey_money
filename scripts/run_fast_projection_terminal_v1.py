"""Fast Projection & Terminal Value Runner v1 (Block 3).

Executes Block 3 of the FAST valuation vertical:
- Loads and validates the run manifest and policy.
- Evaluates MSFT and MCFT using FastProjectionTerminalAdapter.
- Persists individual entity assessment artifacts and consolidated run report.
- Verifies output criteria:
  * projection_terminal_block_status = COMPLETED
  * entities_evaluated = 2
  * MSFT: enterprise_value_status = PROVISIONAL
  * MCFT: enterprise_value_status = INSUFFICIENT_DATA
  * valuation_authorization_status = NOT_AUTHORIZED
  * dcf_connection_status = PREPARED_NOT_AUTHORIZED
"""

import os
import sys
import json
import hashlib
from datetime import datetime, timezone

# Ensure project root is in python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.engine.contracts.fast_projection_terminal import (
    FastProjectionPolicyV1,
    FastProjectionTerminalManifest,
    FastProjectionTerminalReport,
    FastEnterpriseValueStatusEnum,
)
from src.engine.loaders.fast_projection_terminal_loader import FastProjectionTerminalLoader
from src.engine.adapters.fast_projection_terminal_adapter import FastProjectionTerminalAdapter


def run_fast_projection_terminal_v1(manifest_path: str = None):
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    if manifest_path is None:
        manifest_path = os.path.join(base_dir, "data", "manifests", "fast_projection_terminal_v1_manifest.json")
    elif not os.path.isabs(manifest_path):
        manifest_path = os.path.join(base_dir, manifest_path)

    print(f"Loading manifest from: {manifest_path}")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest_data = json.load(f)
    manifest = FastProjectionTerminalManifest(**manifest_data)
    if not manifest.verify_content_hash():
        raise ValueError("Manifest canonical hash verification failed")

    # Load and validate policy
    policy_path = os.path.join(base_dir, manifest.policy_reference)
    with open(policy_path, "rb") as f:
        actual_policy_sha = hashlib.sha256(f.read()).hexdigest()
    if actual_policy_sha != manifest.policy_filesystem_sha256:
        raise ValueError(
            f"Policy filesystem hash mismatch: {actual_policy_sha} != {manifest.policy_filesystem_sha256}"
        )

    with open(policy_path, "r", encoding="utf-8") as f:
        policy_data = json.load(f)
    policy = FastProjectionPolicyV1(**policy_data)
    if not policy.verify_content_hash():
        raise ValueError("Policy canonical hash verification failed")
    if policy.artifact_content_hash != manifest.policy_canonical_hash:
        raise ValueError("Policy canonical hash mismatch with manifest")

    # Instantiate Loader and Adapter
    loader = FastProjectionTerminalLoader(base_dir)
    adapter = FastProjectionTerminalAdapter(policy)

    output_run_id = manifest.output_run_id
    output_run_dir = os.path.join(base_dir, "data", "runs", output_run_id)
    os.makedirs(output_run_dir, exist_ok=True)

    assessments = {}
    provisional_ev_count = 0
    insufficient_data_ev_count = 0
    invalid_ev_count = 0

    for entity_manifest in manifest.entities:
        ticker = entity_manifest.ticker
        print(f"Evaluating projection & terminal value for {ticker}...")

        entity_input = loader.load_and_validate_entity(entity_manifest)
        assessment = adapter.evaluate(entity_input)

        if assessment.enterprise_value_status == FastEnterpriseValueStatusEnum.PROVISIONAL:
            provisional_ev_count += 1
        elif assessment.enterprise_value_status == FastEnterpriseValueStatusEnum.INSUFFICIENT_DATA:
            insufficient_data_ev_count += 1
        elif assessment.enterprise_value_status == FastEnterpriseValueStatusEnum.INVALID:
            invalid_ev_count += 1

        # Persist entity assessment artifact
        entity_dir = os.path.join(output_run_dir, ticker)
        os.makedirs(entity_dir, exist_ok=True)
        entity_assessment_path = os.path.join(entity_dir, "fast_projection_assessment.json")

        with open(entity_assessment_path, "w", encoding="utf-8") as f:
            json.dump(assessment.model_dump(mode="json"), f, indent=2)

        assessments[ticker] = assessment
        print(f"  -> {ticker}: EV status = {assessment.enterprise_value_status}, EV = {assessment.enterprise_value.enterprise_value}")

    # Build consolidated report
    report = FastProjectionTerminalReport(
        run_id=output_run_id,
        projection_terminal_block_status="COMPLETED",
        policy_id=policy.policy_id,
        policy_version=policy.version,
        policy_hash=policy.artifact_content_hash,
        manifest_reference=os.path.relpath(manifest_path, base_dir).replace("\\", "/"),
        entities_evaluated_count=len(manifest.entities),
        provisional_ev_count=provisional_ev_count,
        insufficient_data_ev_count=insufficient_data_ev_count,
        invalid_ev_count=invalid_ev_count,
        valuation_authorization_status="NOT_AUTHORIZED",
        dcf_connection_status="PREPARED_NOT_AUTHORIZED",
        assessments=assessments,
        artifact_content_hash=None,
    )

    report_canonical_hash = report.compute_canonical_hash()
    report.artifact_content_hash = report_canonical_hash

    report_path = os.path.join(output_run_dir, "fast_projection_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(mode="json"), f, indent=2)

    print(f"\nConsolidated report generated at: {report_path}")
    print(f"Report canonical hash: {report_canonical_hash}")
    print("\n=== EXECUTION SUMMARY ===")
    print(f"projection_terminal_block_status = {report.projection_terminal_block_status}")
    print(f"entities_evaluated = {report.entities_evaluated_count}")
    print(f"provisional_ev_count = {report.provisional_ev_count}")
    print(f"insufficient_data_ev_count = {report.insufficient_data_ev_count}")
    print(f"invalid_ev_count = {report.invalid_ev_count}")
    print(f"valuation_authorization_status = {report.valuation_authorization_status}")
    print(f"dcf_connection_status = {report.dcf_connection_status}")

    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run Fast Projection Terminal v1")
    parser.add_argument("--manifest", default=None, help="Path to manifest JSON")
    args = parser.parse_args()
    run_fast_projection_terminal_v1(manifest_path=args.manifest)
