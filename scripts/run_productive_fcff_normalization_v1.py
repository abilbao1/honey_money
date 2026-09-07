import os
import sys
import json
import hashlib
from typing import Dict, Any, List

# Add project root to sys.path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src.engine.contracts.productive_fcff_normalization import (
    ProductiveFcffNormalization,
    ProductiveFcffNormalizationPolicy,
    ProductiveFcffNormalizationReport,
    MethodologicalEligibilityEnum,
)
from src.engine.loaders.productive_normalization_input_loader import ProductiveNormalizationInputLoader
from src.engine.auditors.productive_fcff_normalizer import ProductiveFcffNormalizer
from src.engine.security_master import SecurityMaster


def run_productive_normalization(manifest_path: str = None) -> ProductiveFcffNormalizationReport:
    if manifest_path is None:
        manifest_path = os.path.join(BASE_DIR, "data", "manifests", "productive_fcff_normalization_v1_manifest.json")

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    # 1. Verify previous run revocation
    replaces_run_id = manifest.get("replaces_revoked_run_id")
    if replaces_run_id:
        revocation_path = os.path.join(
            BASE_DIR, "data", "runs", replaces_run_id, "normalization_revocation.json"
        )
        if not os.path.exists(revocation_path):
            raise FileNotFoundError(
                f"ERR_REVOCATION_NOT_FOUND: Expected revocation file for {replaces_run_id} at {revocation_path}"
            )
        with open(revocation_path, "r", encoding="utf-8") as f:
            rev_data = json.load(f)
        if rev_data.get("status") != "REVOKED":
            raise ValueError(
                f"ERR_PREVIOUS_RUN_NOT_REVOKED: Run {replaces_run_id} has status {rev_data.get('status')}"
            )

    # 2. Load policy and verify hash
    policy_file = os.path.join(BASE_DIR, manifest["policy_file"])
    if not os.path.exists(policy_file):
        raise FileNotFoundError(f"Policy file not found at {policy_file}")

    with open(policy_file, "r", encoding="utf-8") as f:
        policy_data = json.load(f)
    policy = ProductiveFcffNormalizationPolicy(**policy_data)

    if not policy.verify_content_hash():
        raise ValueError(
            f"ERR_POLICY_HASH_TAMPERED: Canonical hash verification failed for {policy_file}"
        )
    if policy.artifact_content_hash != manifest["expected_policy_hash"]:
        raise ValueError(
            f"ERR_POLICY_HASH_MISMATCH: Computed {policy.artifact_content_hash}, expected {manifest['expected_policy_hash']}"
        )

    # 3. Security master initialization
    SecurityMaster.load_and_validate_snapshot()

    # 4. Loader and Normalizer setup
    loader = ProductiveNormalizationInputLoader(base_dir=BASE_DIR)
    normalizer = ProductiveFcffNormalizer(policy=policy)

    p2c_base_dir = os.path.join(BASE_DIR, "data", "runs", manifest["source_phase2c_run_id"])
    p3a_base_dir = os.path.join(BASE_DIR, "data", "runs", manifest["source_phase3a_run_id"])

    run_id = manifest["output_run_id"]
    out_run_dir = os.path.join(BASE_DIR, "data", "runs", run_id)
    os.makedirs(out_run_dir, exist_ok=True)

    evaluations: List[ProductiveFcffNormalization] = []

    print(f"=== EXECUTING PRODUCTIVE FCFF NORMALIZATION V1 ({run_id}) ===")
    print(f"Policy: {policy.policy_id} (hash={policy.artifact_content_hash[:12]}...)")

    for target in manifest["target_universe"]:
        ticker = target["ticker"]
        cik = target["cik"]
        p2c_path = os.path.join(p2c_base_dir, ticker, "historical_fcff_series.json")
        p3a_path = os.path.join(p3a_base_dir, ticker, "fcff_normalization_assessment.json")

        val_input = loader.load_and_validate(
            ticker=ticker,
            cik=cik,
            p2c_path=p2c_path,
            p3a_path=p3a_path,
            policy=policy,
            source_phase2c_run_id=manifest["source_phase2c_run_id"],
            source_phase3a_run_id=manifest["source_phase3a_run_id"],
            expected_phase2c_physical_hash=target.get("expected_phase2c_physical_hash"),
            expected_phase2c_canonical_hash=target.get("expected_phase2c_canonical_hash"),
            expected_phase3a_physical_hash=target.get("expected_phase3a_physical_hash"),
            expected_phase3a_canonical_hash=target.get("expected_phase3a_canonical_hash"),
        )

        result = normalizer.normalize(val_input)

        # Atomic persistence of entity normalization artifact
        ticker_dir = os.path.join(out_run_dir, ticker)
        os.makedirs(ticker_dir, exist_ok=True)
        out_file = os.path.join(ticker_dir, "productive_fcff_normalization.json")
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(result.model_dump_json(indent=2))

        evaluations.append(result)
        role_str = result.normalization_role.value if result.normalization_role else "NONE"
        val_str = f"{result.productive_normalized_fcff:,.2f}" if result.productive_normalized_fcff is not None else "None"
        print(f"[{ticker}] Status: {result.methodological_eligibility.value} | Role: {role_str} | Value: {val_str}")

    eligible_count = sum(1 for e in evaluations if e.methodological_eligibility == MethodologicalEligibilityEnum.ELIGIBLE)
    blocked_count = sum(1 for e in evaluations if e.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED)
    status_str = "COMPLETED_WITH_BLOCKED_ENTITIES" if blocked_count > 0 else "COMPLETED_LIMITED_SCOPE"

    report = ProductiveFcffNormalizationReport(
        run_id=run_id,
        policy_id=policy.policy_id,
        policy_hash=policy.artifact_content_hash,
        scope_entities_count=len(evaluations),
        eligible_productive_methodology_count=eligible_count,
        blocked_productive_methodology_count=blocked_count,
        authorized_for_valuation_count=0,
        not_authorized_for_valuation_count=len(evaluations),
        productive_normalization_status=status_str,
        dcf_connection="NOT_IMPLEMENTED",
        evaluations=evaluations,
    )
    report.artifact_content_hash = report.compute_canonical_hash()

    report_path = os.path.join(out_run_dir, "productive_fcff_normalization_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report.model_dump_json(indent=2))

    print(f"\nRun completed successfully:")
    print(f" - Output Directory: {out_run_dir}")
    print(f" - Report File: {report_path}")
    print(f" - Eligible Entities ({eligible_count}): {[e.ticker for e in evaluations if e.methodological_eligibility == MethodologicalEligibilityEnum.ELIGIBLE]}")
    print(f" - Blocked Entities ({blocked_count}): {[e.ticker for e in evaluations if e.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED]}")

    return report


if __name__ == "__main__":
    cli_manifest = sys.argv[1] if len(sys.argv) > 1 else None
    run_productive_normalization(cli_manifest)
