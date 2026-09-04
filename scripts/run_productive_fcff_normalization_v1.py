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
    ProductiveFcffNormalizationReport,
    MethodologicalEligibilityEnum,
)
from src.engine.contracts.historical_fcff import HistoricalFcffSeries
from src.engine.contracts.fcff_normalization_assessment import FcffNormalizationMethodAssessment
from src.engine.auditors.productive_fcff_normalizer import ProductiveFcffNormalizer
from src.engine.security_master import SecurityMaster

def run_productive_normalization(manifest_path: str = None) -> None:
    if manifest_path is None:
        manifest_path = os.path.join(BASE_DIR, "data", "manifests", "productive_fcff_normalization_v1_manifest.json")

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    run_id = manifest["output_run_id"]
    policy_file = os.path.join(BASE_DIR, manifest["policy_file"])
    normalizer = ProductiveFcffNormalizer(policy_path=policy_file)

    # Pre-flight check on policy hash
    if normalizer.policy.artifact_content_hash != manifest["expected_policy_hash"]:
        raise ValueError(
            f"ERR_POLICY_HASH_MISMATCH: got {normalizer.policy.artifact_content_hash}, expected {manifest['expected_policy_hash']}"
        )

    SecurityMaster.load_and_validate_snapshot()

    p2c_base_dir = os.path.join(BASE_DIR, "data", "runs", manifest["source_phase2c_run_id"])
    p3a_base_dir = os.path.join(BASE_DIR, "data", "runs", manifest["source_phase3a_run_id"])

    out_run_dir = os.path.join(BASE_DIR, "data", "runs", run_id)
    os.makedirs(out_run_dir, exist_ok=True)

    evaluations: List[ProductiveFcffNormalization] = []

    print(f"=== EXECUTING PRODUCTIVE FCFF NORMALIZATION V1 ({run_id}) ===")
    print(f"Policy: {normalizer.policy.policy_id} (hash={normalizer.policy.artifact_content_hash[:12]}...)")

    for target in manifest["target_universe"]:
        ticker = target["ticker"]
        exp_p2c_hash = target["expected_phase2c_hash"]
        exp_p3a_hash = target["expected_phase3a_hash"]

        # 1. Phase 2C artifact loading and verification
        p2c_path = os.path.join(p2c_base_dir, ticker, "historical_fcff_series.json")
        if not os.path.exists(p2c_path):
            raise FileNotFoundError(f"Missing Phase 2C artifact for {ticker} at {p2c_path}")
        with open(p2c_path, "rb") as f:
            p2c_raw = f.read()
        p2c_hash = hashlib.sha256(p2c_raw).hexdigest()
        if p2c_hash != exp_p2c_hash:
            raise ValueError(f"ERR_PHASE2C_HASH_TAMPERED for {ticker}: got {p2c_hash}, expected {exp_p2c_hash}")
        p2c_series = HistoricalFcffSeries(**json.loads(p2c_raw.decode("utf-8")))

        # 2. Phase 3A artifact loading and verification
        p3a_path = os.path.join(p3a_base_dir, ticker, "fcff_normalization_assessment.json")
        if not os.path.exists(p3a_path):
            raise FileNotFoundError(f"Missing Phase 3A artifact for {ticker} at {p3a_path}")
        with open(p3a_path, "rb") as f:
            p3a_raw = f.read()
        p3a_hash = hashlib.sha256(p3a_raw).hexdigest()
        if p3a_hash != exp_p3a_hash:
            raise ValueError(f"ERR_PHASE3A_HASH_TAMPERED for {ticker}: got {p3a_hash}, expected {exp_p3a_hash}")
        p3a_ass = FcffNormalizationMethodAssessment(**json.loads(p3a_raw.decode("utf-8")))

        # 3. Execute normalization audit
        res = normalizer.normalize(
            ticker=ticker,
            p2c_series=p2c_series,
            p2c_artifact_reference=os.path.relpath(p2c_path, BASE_DIR),
            p2c_artifact_hash=p2c_hash,
            p3a_assessment=p3a_ass,
            p3a_assessment_reference=os.path.relpath(p3a_path, BASE_DIR),
            p3a_assessment_hash=p3a_hash,
            source_p2c_run_id=manifest["source_phase2c_run_id"],
            source_p3a_run_id=manifest["source_phase3a_run_id"],
        )

        # 4. Save per-ticker output
        ticker_dir = os.path.join(out_run_dir, ticker)
        os.makedirs(ticker_dir, exist_ok=True)
        ticker_out_file = os.path.join(ticker_dir, "productive_fcff_normalization.json")
        with open(ticker_out_file, "w", encoding="utf-8") as f:
            f.write(res.model_dump_json(indent=2))

        evaluations.append(res)
        print(f"[{ticker}] Status: {res.methodological_eligibility.value} | Role: {res.normalization_role} | Value: {res.normalized_fcff}")

    # Build and write consolidated report
    eligible_count = sum(1 for e in evaluations if e.methodological_eligibility == MethodologicalEligibilityEnum.ELIGIBLE)
    blocked_count = sum(1 for e in evaluations if e.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED)

    report = ProductiveFcffNormalizationReport(
        run_id=run_id,
        policy_id=normalizer.policy.policy_id,
        policy_hash=normalizer.policy.artifact_content_hash,
        scope_entities_count=len(evaluations),
        eligible_entities_count=eligible_count,
        blocked_entities_count=blocked_count,
        productive_normalization_status="COMPLETED_LIMITED_SCOPE",
        valuation_input_eligibility="ELIGIBLE_FOR_VALUATION_ADAPTATION",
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

if __name__ == "__main__":
    cli_manifest = sys.argv[1] if len(sys.argv) > 1 else None
    run_productive_normalization(cli_manifest)
