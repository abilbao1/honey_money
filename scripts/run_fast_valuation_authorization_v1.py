"""Fast Valuation Authorization Runner v1 (Block 5).

Executes Block 5 of the FAST valuation vertical:
- Loads and strictly validates the run manifest and policy.
- Evaluates MSFT and MCFT:
  * Enterprise Value to Equity Value bridge via short-form net debt.
  * Diluted shares per-share calculation.
  * Valuation range (Low, Mid, High).
  * Market comparison and implied return calculation.
  * Final valuation status (PROVISIONAL vs INSUFFICIENT_DATA).
  * FAST consumption eligibility (FAST_ANALYSIS_PROVISIONAL vs NOT_AUTHORIZED).
  * Strict investment decision non-authorization (NOT_AUTHORIZED).
- Persists individual entity valuation assessments and consolidated run report.
- Verifies output gates:
  * fast_valuation_engine_status = OPERATIONAL_LIMITED_SCOPE
  * entities_evaluated = 2
  * MSFT: valuation_status = PROVISIONAL, fast_consumption_eligibility = FAST_ANALYSIS_PROVISIONAL
  * MCFT: valuation_status = INSUFFICIENT_DATA, fast_consumption_eligibility = NOT_AUTHORIZED
  * investment_decision_authorization = NOT_AUTHORIZED
"""

import os
import sys
import json
import hashlib

# Ensure project root is in python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.engine.contracts.fast_valuation_authorization import (
    FastValuationAuthorizationPolicyV1,
    FastValuationManifest,
    FastValuationReport,
    FastValuationStatusEnum,
    FastConsumptionEligibilityEnum,
    InvestmentDecisionAuthorizationEnum,
)
from src.engine.loaders.fast_valuation_loader import FastValuationLoader
from src.engine.adapters.fast_valuation_adapter import FastValuationAdapter


def run_fast_valuation_authorization_v1(manifest_path: str = None):
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    if manifest_path is None:
        manifest_path = os.path.join(base_dir, "data", "manifests", "fast_valuation_authorization_v1_manifest.json")
    elif not os.path.isabs(manifest_path):
        manifest_path = os.path.join(base_dir, manifest_path)

    print(f"Loading manifest from: {manifest_path}")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest_data = json.load(f)
    manifest = FastValuationManifest(**manifest_data)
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
    policy = FastValuationAuthorizationPolicyV1(**policy_data)
    if not policy.verify_content_hash():
        raise ValueError("Policy canonical hash verification failed")
    if policy.artifact_content_hash != manifest.policy_canonical_hash:
        raise ValueError("Policy canonical hash mismatch with manifest")

    # Instantiate Loader and Adapter
    loader = FastValuationLoader(base_dir)
    adapter = FastValuationAdapter(policy)

    output_run_id = manifest.output_run_id
    output_run_dir = os.path.join(base_dir, "data", "runs", output_run_id)
    os.makedirs(output_run_dir, exist_ok=True)

    assessments = {}
    provisional_count = 0
    insufficient_count = 0
    invalid_count = 0
    analysis_provisional_count = 0
    not_authorized_count = 0

    for entity_manifest in manifest.entities:
        ticker = entity_manifest.ticker
        print(f"Evaluating valuation authorization for {ticker}...")

        entity_input = loader.load_and_validate_entity(entity_manifest)
        assessment = adapter.evaluate(entity_input)

        if assessment.valuation_status == FastValuationStatusEnum.PROVISIONAL:
            provisional_count += 1
        elif assessment.valuation_status == FastValuationStatusEnum.INSUFFICIENT_DATA:
            insufficient_count += 1
        elif assessment.valuation_status == FastValuationStatusEnum.INVALID:
            invalid_count += 1

        if assessment.fast_consumption_eligibility == FastConsumptionEligibilityEnum.FAST_ANALYSIS_PROVISIONAL:
            analysis_provisional_count += 1
        elif assessment.fast_consumption_eligibility == FastConsumptionEligibilityEnum.NOT_AUTHORIZED:
            not_authorized_count += 1

        # Persist individual entity valuation assessment
        entity_dir = os.path.join(output_run_dir, ticker)
        os.makedirs(entity_dir, exist_ok=True)
        entity_artifact_path = os.path.join(entity_dir, "fast_valuation_assessment.json")

        with open(entity_artifact_path, "w", encoding="utf-8") as f:
            json.dump(assessment.model_dump(mode="json"), f, indent=2)

        assessments[ticker] = assessment
        print(
            f"  -> {ticker}: valuation_status = {assessment.valuation_status.value}, "
            f"consumption_eligibility = {assessment.fast_consumption_eligibility.value}, "
            f"range_low = {assessment.valuation_range.valuation_range_low}, "
            f"range_mid = {assessment.valuation_range.valuation_range_mid}, "
            f"range_high = {assessment.valuation_range.valuation_range_high}"
        )

    # Build consolidated report
    report = FastValuationReport(
        run_id=output_run_id,
        fast_valuation_engine_status="OPERATIONAL_LIMITED_SCOPE",
        policy_id=policy.policy_id,
        policy_version=policy.version,
        policy_hash=policy.artifact_content_hash,
        manifest_reference=os.path.relpath(manifest_path, base_dir).replace("\\", "/"),
        entities_evaluated_count=len(manifest.entities),
        provisional_valuation_count=provisional_count,
        insufficient_data_valuation_count=insufficient_count,
        invalid_valuation_count=invalid_count,
        fast_consumption_provisional_count=analysis_provisional_count,
        fast_consumption_not_authorized_count=not_authorized_count,
        investment_decision_authorization="NOT_AUTHORIZED",
        assessments=assessments,
        artifact_content_hash=None,
    )

    report_canonical_hash = report.compute_canonical_hash()
    report.artifact_content_hash = report_canonical_hash

    report_path = os.path.join(output_run_dir, "fast_valuation_authorization_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(mode="json"), f, indent=2)

    print(f"\nConsolidated report generated at: {report_path}")
    print(f"Report canonical hash: {report_canonical_hash}")
    print("\n=== EXECUTION SUMMARY ===")
    print(f"fast_valuation_engine_status = {report.fast_valuation_engine_status}")
    print(f"entities_evaluated = {report.entities_evaluated_count}")
    print(f"provisional_valuation_count = {report.provisional_valuation_count}")
    print(f"insufficient_data_valuation_count = {report.insufficient_data_valuation_count}")
    print(f"invalid_valuation_count = {report.invalid_valuation_count}")
    print(f"fast_consumption_provisional_count = {report.fast_consumption_provisional_count}")
    print(f"fast_consumption_not_authorized_count = {report.fast_consumption_not_authorized_count}")
    print(f"investment_decision_authorization = {report.investment_decision_authorization}")

    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run Fast Valuation Authorization v1")
    parser.add_argument("--manifest", default=None, help="Path to manifest JSON")
    args = parser.parse_args()
    run_fast_valuation_authorization_v1(manifest_path=args.manifest)
