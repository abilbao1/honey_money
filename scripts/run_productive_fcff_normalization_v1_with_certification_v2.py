import os
import sys
import json
from typing import List

# Ensure base directory is in sys.path
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

from src.engine.contracts.productive_fcff_normalization import (
    ProductiveFcffNormalizationPolicy,
    ProductiveFcffNormalizationReport,
    ProductiveFcffNormalization,
    MethodologicalEligibilityEnum,
)
from src.engine.loaders.productive_normalization_input_loader import (
    ProductiveNormalizationInputLoader,
)
from src.engine.auditors.productive_fcff_normalizer import (
    ProductiveFcffNormalizer,
)


def run(manifest_path: str = None):
    if manifest_path is None:
        manifest_path = os.path.join(
            base_dir, "data", "manifests", "productive_fcff_normalization_v1_with_certification_v2_manifest.json"
        )
    elif not os.path.isabs(manifest_path):
        manifest_path = os.path.join(base_dir, manifest_path)

    if not os.path.exists(manifest_path):
        raise FileNotFoundError(f"ERR_MANIFEST_NOT_FOUND: {manifest_path}")

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    # 1. Load and verify policy
    policy_path = os.path.join(base_dir, manifest["policy_file"])
    with open(policy_path, "r", encoding="utf-8") as f:
        policy_data = json.load(f)

    policy = ProductiveFcffNormalizationPolicy(**policy_data)
    computed_policy_hash = policy.artifact_content_hash or policy.compute_canonical_hash()
    expected_policy_hash = manifest["expected_policy_hash"]
    if computed_policy_hash != expected_policy_hash:
        raise ValueError(
            f"ERR_POLICY_HASH_MISMATCH: Computed {computed_policy_hash}, expected {expected_policy_hash}"
        )

    # 2. Setup loader and normalizer
    loader = ProductiveNormalizationInputLoader(base_dir=base_dir)
    normalizer = ProductiveFcffNormalizer(policy=policy)

    output_run_id = manifest["output_run_id"]
    output_dir = os.path.join(base_dir, "data", "runs", output_run_id)
    os.makedirs(output_dir, exist_ok=True)

    evaluations: List[ProductiveFcffNormalization] = []

    for ent in manifest["entities"]:
        ticker = ent["ticker"]
        cik = ent["cik"]
        p2c_ref = ent["phase2c_reference"]
        p2c_phys = ent["phase2c_filesystem_sha256"]
        p2c_canon = ent["phase2c_canonical_hash"]
        p3a_ref = ent["phase3a_reference"]
        p3a_phys = ent["phase3a_filesystem_sha256"]
        p3a_canon = ent["phase3a_canonical_hash"]
        cert_v2_ref = ent["phase3a_v2_reference"]
        cert_v2_phys = ent["phase3a_v2_filesystem_sha256"]
        cert_v2_canon = ent["phase3a_v2_canonical_hash"]

        val_input = loader.load_and_validate(
            ticker=ticker,
            cik=cik,
            p2c_path=p2c_ref,
            p3a_path=p3a_ref,
            policy=policy,
            source_phase2c_run_id=manifest["source_phase2c_run_id"],
            source_phase3a_run_id=manifest["source_phase3a_run_id"],
            expected_phase2c_physical_hash=p2c_phys,
            expected_phase2c_canonical_hash=p2c_canon,
            expected_phase3a_physical_hash=p3a_phys,
            expected_phase3a_canonical_hash=p3a_canon,
            source_certification_v2_path=cert_v2_ref,
            source_certification_v2_run_id=manifest["source_phase3a_v2_run_id"],
            expected_certification_v2_physical_hash=cert_v2_phys,
            expected_certification_v2_canonical_hash=cert_v2_canon,
        )

        res = normalizer.normalize(val_input)
        evaluations.append(res)

        ticker_dir = os.path.join(output_dir, ticker)
        os.makedirs(ticker_dir, exist_ok=True)
        res_path = os.path.join(ticker_dir, "productive_normalized_fcff.json")
        with open(res_path, "w", encoding="utf-8") as f:
            f.write(json.dumps(res.model_dump(mode="json"), indent=2))

        val_str = f"{res.productive_normalized_fcff:,.2f}" if res.productive_normalized_fcff is not None else "null"
        print(f"[{ticker}] Eligibility: {res.methodological_eligibility.value} | Normalized FCFF: {val_str}")

    eligible_cnt = sum(1 for e in evaluations if e.methodological_eligibility == MethodologicalEligibilityEnum.ELIGIBLE)
    blocked_cnt = sum(1 for e in evaluations if e.methodological_eligibility == MethodologicalEligibilityEnum.BLOCKED)

    report = ProductiveFcffNormalizationReport(
        run_id=output_run_id,
        policy_id=policy.policy_id,
        policy_hash=computed_policy_hash,
        scope_entities_count=len(evaluations),
        eligible_productive_methodology_count=eligible_cnt,
        blocked_productive_methodology_count=blocked_cnt,
        authorized_for_valuation_count=0,
        not_authorized_for_valuation_count=len(evaluations),
        productive_normalization_status="COMPLETED" if blocked_cnt == 0 else "COMPLETED_WITH_BLOCKED_ENTITIES",
        dcf_connection="NOT_IMPLEMENTED",
        evaluations=evaluations,
        artifact_content_hash=None,
    )
    report.artifact_content_hash = report.compute_canonical_hash()

    report_path = os.path.join(output_dir, "productive_fcff_normalization_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(json.dumps(report.model_dump(mode="json"), indent=2))

    print(f"\nReport generated: {report_path}")
    print(f"Summary: Scope={len(evaluations)}, Eligible={eligible_cnt}, Blocked={blocked_cnt}, Authorized for valuation=0")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run Productive FCFF Normalization v1 with Certification v2")
    parser.add_argument("--manifest", default=None, help="Path to manifest JSON")
    args = parser.parse_args()
    run(manifest_path=args.manifest)
