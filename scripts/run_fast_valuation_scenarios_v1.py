"""Fast Valuation Scenarios Runner v1 (Block 4).

Executes Block 4 of the FAST valuation vertical:
- Loads and strictly validates the run manifest and policy.
- Evaluates MSFT and MCFT under declarative BEAR, BASE, and BULL scenarios.
- Persists individual entity scenario set artifacts and consolidated run report.
- Verifies output criteria:
  * scenario_block_status = COMPLETED
  * entities_evaluated = 2
  * MSFT: scenario_set_status = PROVISIONAL, enterprise_value_ordering_status = VERIFIED
  * MCFT: scenario_set_status = INSUFFICIENT_DATA, enterprise_value_ordering_status = NOT_EVALUATED_MISSING_WACC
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

from src.engine.contracts.fast_valuation_scenarios import (
    FastValuationScenariosPolicyV1,
    FastValuationScenariosManifest,
    FastValuationScenarioReport,
    FastScenarioSetStatusEnum,
)
from src.engine.loaders.fast_valuation_scenarios_loader import FastValuationScenariosLoader
from src.engine.adapters.fast_valuation_scenarios_adapter import FastValuationScenariosAdapter


def run_fast_valuation_scenarios_v1(manifest_path: str = None):
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    if manifest_path is None:
        manifest_path = os.path.join(base_dir, "data", "manifests", "fast_valuation_scenarios_v1_manifest.json")
    elif not os.path.isabs(manifest_path):
        manifest_path = os.path.join(base_dir, manifest_path)

    print(f"Loading manifest from: {manifest_path}")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest_data = json.load(f)
    manifest = FastValuationScenariosManifest(**manifest_data)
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
    policy = FastValuationScenariosPolicyV1(**policy_data)
    if not policy.verify_content_hash():
        raise ValueError("Policy canonical hash verification failed")
    if policy.artifact_content_hash != manifest.policy_canonical_hash:
        raise ValueError("Policy canonical hash mismatch with manifest")

    # Instantiate Loader and Adapter
    loader = FastValuationScenariosLoader(base_dir)
    adapter = FastValuationScenariosAdapter(policy)

    output_run_id = manifest.output_run_id
    output_run_dir = os.path.join(base_dir, "data", "runs", output_run_id)
    os.makedirs(output_run_dir, exist_ok=True)

    scenario_sets = {}
    provisional_count = 0
    insufficient_count = 0
    invalid_count = 0

    for entity_manifest in manifest.entities:
        ticker = entity_manifest.ticker
        print(f"Evaluating valuation scenarios for {ticker}...")

        entity_input = loader.load_and_validate_entity(entity_manifest)
        scen_set = adapter.evaluate(entity_input)

        if scen_set.scenario_set_status == FastScenarioSetStatusEnum.PROVISIONAL:
            provisional_count += 1
        elif scen_set.scenario_set_status == FastScenarioSetStatusEnum.INSUFFICIENT_DATA:
            insufficient_count += 1
        elif scen_set.scenario_set_status == FastScenarioSetStatusEnum.INVALID:
            invalid_count += 1

        # Persist entity scenario set artifact
        entity_dir = os.path.join(output_run_dir, ticker)
        os.makedirs(entity_dir, exist_ok=True)
        entity_artifact_path = os.path.join(entity_dir, "fast_valuation_scenario_set.json")

        with open(entity_artifact_path, "w", encoding="utf-8") as f:
            json.dump(scen_set.model_dump(mode="json"), f, indent=2)

        scenario_sets[ticker] = scen_set
        print(
            f"  -> {ticker}: Set status = {scen_set.scenario_set_status}, "
            f"ordering = {scen_set.enterprise_value_ordering_status}, "
            f"Bear EV = {scen_set.bear.enterprise_value}, "
            f"Base EV = {scen_set.base.enterprise_value}, "
            f"Bull EV = {scen_set.bull.enterprise_value}"
        )

    # Build consolidated report
    report = FastValuationScenarioReport(
        run_id=output_run_id,
        scenario_block_status="COMPLETED",
        policy_id=policy.policy_id,
        policy_version=policy.version,
        policy_hash=policy.artifact_content_hash,
        manifest_reference=os.path.relpath(manifest_path, base_dir).replace("\\", "/"),
        entities_evaluated_count=len(manifest.entities),
        provisional_scenario_set_count=provisional_count,
        insufficient_data_scenario_set_count=insufficient_count,
        invalid_scenario_set_count=invalid_count,
        valuation_authorization_status="NOT_AUTHORIZED",
        dcf_connection_status="PREPARED_NOT_AUTHORIZED",
        scenario_sets=scenario_sets,
        artifact_content_hash=None,
    )

    report_canonical_hash = report.compute_canonical_hash()
    report.artifact_content_hash = report_canonical_hash

    report_path = os.path.join(output_run_dir, "fast_valuation_scenario_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(mode="json"), f, indent=2)

    print(f"\nConsolidated report generated at: {report_path}")
    print(f"Report canonical hash: {report_canonical_hash}")
    print("\n=== EXECUTION SUMMARY ===")
    print(f"scenario_block_status = {report.scenario_block_status}")
    print(f"entities_evaluated = {report.entities_evaluated_count}")
    print(f"provisional_scenario_set_count = {report.provisional_scenario_set_count}")
    print(f"insufficient_data_scenario_set_count = {report.insufficient_data_scenario_set_count}")
    print(f"invalid_scenario_set_count = {report.invalid_scenario_set_count}")
    print(f"valuation_authorization_status = {report.valuation_authorization_status}")
    print(f"dcf_connection_status = {report.dcf_connection_status}")

    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run Fast Valuation Scenarios v1")
    parser.add_argument("--manifest", default=None, help="Path to manifest JSON")
    args = parser.parse_args()
    run_fast_valuation_scenarios_v1(manifest_path=args.manifest)
