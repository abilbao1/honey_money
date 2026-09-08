"""Execution script for Fast WACC Layer v1 (Block 2).

Executes the end-to-end Block 2 vertical:
1. Validates manifest, declarative policy, macro parameters, and market parameters.
2. Loads Fast Valuation Foundation base, capital structure, and financial series metrics.
3. Computes Cost of Equity (CAPM), Cost of Debt, Capital Weights, and WACC.
4. Generates typed per-entity WACC assessments (MSFT, MCFT) and consolidated report.
"""

import os
import sys
import json
from datetime import datetime, timezone

BASE_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src.engine.contracts.fast_wacc import (
    FastWaccPolicyV1,
    FastWaccManifest,
    FastWaccReport,
    FastWaccStatusEnum,
)
from src.engine.loaders.fast_wacc_loader import FastWaccLoader
from src.engine.adapters.fast_wacc_adapter import FastWaccAdapter


def main(manifest_path: str = None):
    print("=== Running Fast WACC Layer v1 (Block 2) ===")

    if manifest_path is None:
        manifest_path = os.path.join(BASE_DIR, "data", "manifests", "fast_wacc_v1_manifest.json")
    elif not os.path.isabs(manifest_path):
        manifest_path = os.path.join(BASE_DIR, manifest_path)
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest_data = json.load(f)
    manifest = FastWaccManifest(**manifest_data)

    policy_path = os.path.join(BASE_DIR, manifest.policy_reference)
    with open(policy_path, "r", encoding="utf-8") as f:
        policy_data = json.load(f)
    policy = FastWaccPolicyV1(**policy_data)

    # Validate policy and manifest canonical hashes
    if not policy.verify_content_hash():
        raise ValueError("Policy canonical hash verification failed.")
    if not manifest.verify_content_hash():
        raise ValueError("Manifest canonical hash verification failed.")

    print(f"Policy: {policy.policy_id} v{policy.version} (hash: {policy.artifact_content_hash})")
    print(f"Manifest: {manifest.manifest_id} (hash: {manifest.artifact_content_hash})")
    print(f"Output Run ID: {manifest.output_run_id}")

    loader = FastWaccLoader(
        BASE_DIR,
        policy,
        manifest.macro_reference,
        manifest.macro_filesystem_sha256,
        manifest.macro_canonical_hash,
        manifest.market_reference,
        manifest.market_filesystem_sha256,
        manifest.market_canonical_hash,
    )
    adapter = FastWaccAdapter(policy)

    output_run_dir = os.path.join(BASE_DIR, "data", "runs", manifest.output_run_id)
    os.makedirs(output_run_dir, exist_ok=True)

    assessments = {}
    valid_count = 0
    provisional_count = 0
    insufficient_count = 0
    invalid_count = 0

    for entity_manifest in manifest.entities:
        ticker = entity_manifest.ticker
        print(f"Processing entity: {ticker} (CIK: {entity_manifest.cik})...")

        entity_input = loader.load_and_validate_entity(entity_manifest)
        assessment = adapter.adapt_entity(entity_input)

        # Invariant checks
        assert assessment.valuation_authorization_status == "NOT_AUTHORIZED"
        assert assessment.dcf_connection_status == "NOT_IMPLEMENTED"
        if assessment.wacc is not None:
            assert assessment.equity_weight is not None and assessment.debt_weight is not None
            assert abs(assessment.equity_weight + assessment.debt_weight - 1.0) <= 1e-12

        # Statistics
        if assessment.wacc_status == FastWaccStatusEnum.VALID:
            valid_count += 1
        elif assessment.wacc_status == FastWaccStatusEnum.PROVISIONAL:
            provisional_count += 1
        elif assessment.wacc_status == FastWaccStatusEnum.INSUFFICIENT_DATA:
            insufficient_count += 1
        elif assessment.wacc_status == FastWaccStatusEnum.INVALID:
            invalid_count += 1

        assessments[ticker] = assessment

        # Write entity artifact
        entity_dir = os.path.join(output_run_dir, ticker)
        os.makedirs(entity_dir, exist_ok=True)

        with open(os.path.join(entity_dir, "fast_wacc_assessment.json"), "w", encoding="utf-8") as f:
            json.dump(assessment.model_dump(mode="json"), f, indent=2)

        wacc_str = f"{assessment.wacc * 100:.2f}%" if assessment.wacc is not None else "None"
        print(f"  [{ticker}] Status: {assessment.wacc_status.value} (WACC: {wacc_str})")
        print(f"  [{ticker}] Cost of Equity: {assessment.cost_of_equity * 100:.2f}%" if assessment.cost_of_equity is not None else f"  [{ticker}] Cost of Equity: None")
        if assessment.pre_tax_cost_of_debt is not None:
            print(f"  [{ticker}] Pre-tax Cost of Debt: {assessment.pre_tax_cost_of_debt * 100:.2f}%, Tax Rate: {assessment.marginal_tax_rate * 100:.2f}%")
        if assessment.equity_weight is not None:
            print(f"  [{ticker}] Weights: Equity={assessment.equity_weight * 100:.2f}%, Debt={assessment.debt_weight * 100:.2f}% ({assessment.weighting_basis.value})")
        if assessment.blocking_reasons:
            print(f"  [{ticker}] Blocking reasons: {assessment.blocking_reasons}")

    # Generate consolidated report
    report = FastWaccReport(
        run_id=manifest.output_run_id,
        policy_id=policy.policy_id,
        policy_version=policy.version,
        policy_hash=policy.artifact_content_hash,
        manifest_reference=f"data/manifests/{os.path.basename(manifest_path)}",
        entities_evaluated_count=len(manifest.entities),
        valid_wacc_count=valid_count,
        provisional_wacc_count=provisional_count,
        insufficient_data_wacc_count=insufficient_count,
        invalid_wacc_count=invalid_count,
        valuation_authorization_status="NOT_AUTHORIZED",
        dcf_connection_status="NOT_IMPLEMENTED",
        assessments=assessments,
        generated_at=datetime.now(timezone.utc),
    )
    report.artifact_content_hash = report.compute_canonical_hash()

    report_path = os.path.join(output_run_dir, "fast_wacc_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(mode="json"), f, indent=2)

    print(f"Report written to: {report_path}")
    print(f"Report canonical hash: {report.artifact_content_hash}")
    print("=== Fast WACC Layer v1 execution completed successfully ===")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run Fast WACC v1")
    parser.add_argument("--manifest", default=None, help="Path to manifest JSON")
    args = parser.parse_args()
    main(manifest_path=args.manifest)
