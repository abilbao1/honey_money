"""Execution script for Fast Valuation Foundation v1 (Block 1).

Executes the end-to-end Block 1 vertical:
1. Validates manifest and declarative policy.
2. Loads and verifies candidate inputs and upstream financial series metrics.
3. Authorizes Fast Valuation Bases (MSFT, MCFT).
4. Inventories capital structure without converting missing data to zero.
5. Prepares Enterprise-to-Equity bridges with explicit formula linkage and null EV.
6. Writes typed run artifacts and consolidated report.
"""

import os
import sys
import json
from datetime import datetime, timezone

# Ensure federales root is on sys.path
BASE_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src.engine.contracts.fast_valuation_foundation import (
    FastValuationFoundationPolicyV1,
    FastValuationFoundationManifest,
    FastValuationFoundationReport,
    FastValuationBaseAuthorizationStatusEnum,
    BridgeReadinessStatusEnum,
)
from src.engine.loaders.fast_valuation_foundation_loader import FastValuationFoundationLoader
from src.engine.adapters.fast_valuation_foundation_adapter import FastValuationFoundationAdapter


def main(manifest_path: str = None):
    print("=== Running Fast Valuation Foundation Layer v1 (Block 1) ===")

    if manifest_path is None:
        manifest_path = os.path.join(BASE_DIR, "data", "manifests", "fast_valuation_foundation_v1_manifest.json")
    elif not os.path.isabs(manifest_path):
        manifest_path = os.path.join(BASE_DIR, manifest_path)
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest_data = json.load(f)
    manifest = FastValuationFoundationManifest(**manifest_data)

    policy_path = os.path.join(BASE_DIR, manifest.policy_reference)
    with open(policy_path, "r", encoding="utf-8") as f:
        policy_data = json.load(f)
    policy = FastValuationFoundationPolicyV1(**policy_data)

    # Validate policy and manifest canonical hashes
    if not policy.verify_content_hash():
        raise ValueError("Policy canonical hash verification failed.")
    if not manifest.verify_content_hash():
        raise ValueError("Manifest canonical hash verification failed.")

    print(f"Policy: {policy.policy_id} v{policy.version} (hash: {policy.artifact_content_hash})")
    print(f"Manifest: {manifest.manifest_id} (hash: {manifest.artifact_content_hash})")
    print(f"Output Run ID: {manifest.output_run_id}")

    loader = FastValuationFoundationLoader(BASE_DIR, policy)
    adapter = FastValuationFoundationAdapter(policy)

    output_run_dir = os.path.join(BASE_DIR, "data", "runs", manifest.output_run_id)
    os.makedirs(output_run_dir, exist_ok=True)

    bases = {}
    capital_structures = {}
    bridges = {}

    auth_count = 0
    blocked_base_count = 0
    ready_cap_count = 0
    prov_cap_count = 0
    blocked_cap_count = 0

    for entity_manifest in manifest.entities:
        ticker = entity_manifest.ticker
        print(f"Processing entity: {ticker} (CIK: {entity_manifest.cik})...")

        entity_input = loader.load_and_validate_entity(entity_manifest)
        base, cap_struct, bridge = adapter.adapt_entity(entity_input)

        # Invariant checks
        assert base.normalized_fcff == entity_input.candidate.normalized_fcff
        assert bridge.enterprise_value is None
        assert bridge.equity_value is None
        assert bridge.equity_value_per_share is None

        # Statistics
        if base.authorization_status == FastValuationBaseAuthorizationStatusEnum.FAST_VALUATION_BASE_AUTHORIZED:
            auth_count += 1
        else:
            blocked_base_count += 1

        if cap_struct.input_status == BridgeReadinessStatusEnum.READY:
            ready_cap_count += 1
        elif cap_struct.input_status == BridgeReadinessStatusEnum.PROVISIONAL:
            prov_cap_count += 1
        elif cap_struct.input_status == BridgeReadinessStatusEnum.BLOCKED:
            blocked_cap_count += 1

        bases[ticker] = base
        capital_structures[ticker] = cap_struct
        bridges[ticker] = bridge

        # Write entity artifacts
        entity_dir = os.path.join(output_run_dir, ticker)
        os.makedirs(entity_dir, exist_ok=True)

        with open(os.path.join(entity_dir, "fast_valuation_base.json"), "w", encoding="utf-8") as f:
            json.dump(base.model_dump(mode="json"), f, indent=2)

        with open(os.path.join(entity_dir, "capital_structure_input.json"), "w", encoding="utf-8") as f:
            json.dump(cap_struct.model_dump(mode="json"), f, indent=2)

        with open(os.path.join(entity_dir, "enterprise_to_equity_bridge.json"), "w", encoding="utf-8") as f:
            json.dump(bridge.model_dump(mode="json"), f, indent=2)

        print(f"  [{ticker}] Base: {base.authorization_status.value} (FCFF: {base.normalized_fcff:,.2f} {base.currency})")
        print(f"  [{ticker}] Treatment: {base.projection_anchor_treatment.value}")
        print(f"  [{ticker}] Capital Structure: {cap_struct.input_status.value}")
        print(f"  [{ticker}] Bridge: {bridge.bridge_readiness_status.value} (Net Debt: {bridge.net_debt})")

    # Generate consolidated report
    report = FastValuationFoundationReport(
        run_id=manifest.output_run_id,
        policy_id=policy.policy_id,
        policy_version=policy.version,
        policy_hash=policy.artifact_content_hash,
        manifest_reference=f"data/manifests/{os.path.basename(manifest_path)}",
        fcff_authorized_for_fast_valuation_count=auth_count,
        fcff_blocked_count=blocked_base_count,
        capital_structure_ready_count=ready_cap_count,
        capital_structure_provisional_count=prov_cap_count,
        capital_structure_blocked_count=blocked_cap_count,
        dcf_calculation_status="NOT_STARTED_PENDING_WACC_AND_PROJECTIONS",
        bases=bases,
        capital_structures=capital_structures,
        bridges=bridges,
        generated_at=datetime.now(timezone.utc),
    )
    report.artifact_content_hash = report.compute_canonical_hash()

    report_path = os.path.join(output_run_dir, "fast_valuation_foundation_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(mode="json"), f, indent=2)

    print(f"Report written to: {report_path}")
    print(f"Report canonical hash: {report.artifact_content_hash}")
    print("=== Fast Valuation Foundation v1 execution completed successfully ===")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run Fast Valuation Foundation v1")
    parser.add_argument("--manifest", default=None, help="Path to manifest JSON")
    args = parser.parse_args()
    main(manifest_path=args.manifest)
