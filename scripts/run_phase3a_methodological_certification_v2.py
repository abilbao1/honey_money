import os
import sys
import json
import hashlib
from typing import List

# Ensure base directory in sys.path
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

from src.engine.contracts.fcff_methodological_certification_v2 import (
    FcffMethodologicalCertificationV2,
    FcffMethodologicalCertificationV2Report,
    FcffMethodologicalCertificationPolicyV2,
    MethodologicalCertificationStatusEnum,
    ProductiveMethodologyReviewEligibilityEnum,
)
from src.engine.loaders.methodological_certification_input_loader_v2 import (
    MethodologicalCertificationInputLoaderV2,
)
from src.engine.auditors.fcff_methodological_certifier_v2 import (
    FcffMethodologicalCertifierV2,
)


def run(manifest_path: str = None):
    if manifest_path is None:
        manifest_path = os.path.join(base_dir, "data", "manifests", "phase3a_methodological_certification_v2_manifest.json")
    elif not os.path.isabs(manifest_path):
        manifest_path = os.path.join(base_dir, manifest_path)

    if not os.path.exists(manifest_path):
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    # 1. Load and verify policy
    policy_file = manifest["policy_file"]
    abs_policy_file = os.path.join(base_dir, policy_file)
    with open(abs_policy_file, "r", encoding="utf-8") as f:
        policy_data = json.load(f)

    policy = FcffMethodologicalCertificationPolicyV2(**policy_data)
    computed_policy_hash = policy.compute_canonical_hash()
    expected_policy_hash = manifest["expected_policy_hash"]
    if computed_policy_hash != expected_policy_hash:
        raise ValueError(f"Policy canonical hash mismatch: computed {computed_policy_hash}, expected {expected_policy_hash}")

    # 2. Setup loader and certifier
    loader = MethodologicalCertificationInputLoaderV2(base_dir=base_dir)
    certifier = FcffMethodologicalCertifierV2(policy=policy)

    output_run_id = manifest["output_run_id"]
    output_dir = os.path.join(base_dir, "data", "runs", output_run_id)
    os.makedirs(output_dir, exist_ok=True)

    certifications: List[FcffMethodologicalCertificationV2] = []

    for ent in manifest["entities"]:
        ticker = ent["ticker"]
        cik = ent["cik"]
        p2c_ref = ent["phase2c_reference"]
        p2c_phys = ent["phase2c_filesystem_sha256"]
        p2c_canon = ent["phase2c_canonical_hash"]
        p3a_ref = ent["phase3a_v1_reference"]
        p3a_phys = ent["phase3a_v1_filesystem_sha256"]
        p3a_canon = ent["phase3a_v1_canonical_hash"]

        val_input = loader.load_and_validate(
            ticker=ticker,
            cik=cik,
            p2c_path=p2c_ref,
            p3a_path=p3a_ref,
            policy=policy,
            source_phase2c_run_id=manifest["source_phase2c_run_id"],
            source_phase3a_v1_run_id=manifest["source_phase3a_v1_run_id"],
            expected_phase2c_physical_hash=p2c_phys,
            expected_phase2c_canonical_hash=p2c_canon,
            expected_phase3a_physical_hash=p3a_phys,
            expected_phase3a_canonical_hash=p3a_canon,
        )

        cert = certifier.certify(val_input, policy=policy)
        certifications.append(cert)

        ticker_dir = os.path.join(output_dir, ticker)
        os.makedirs(ticker_dir, exist_ok=True)
        cert_out_path = os.path.join(ticker_dir, "fcff_methodological_certification.json")
        with open(cert_out_path, "w", encoding="utf-8") as f:
            f.write(json.dumps(cert.model_dump(mode="json"), indent=2))

        print(f"[{ticker}] Status: {cert.methodological_certification_status.value} | Review Eligibility: {cert.productive_methodology_review_eligibility.value}")

    # 3. Create consolidated report
    certified_cnt = sum(1 for c in certifications if c.methodological_certification_status == MethodologicalCertificationStatusEnum.CERTIFIED)
    not_cert_cnt = sum(1 for c in certifications if c.methodological_certification_status == MethodologicalCertificationStatusEnum.NOT_CERTIFIED)
    invalid_cnt = sum(1 for c in certifications if c.methodological_certification_status == MethodologicalCertificationStatusEnum.INVALID_SOURCE)
    elig_cnt = sum(1 for c in certifications if c.productive_methodology_review_eligibility == ProductiveMethodologyReviewEligibilityEnum.ELIGIBLE_FOR_PRODUCTIVE_METHODOLOGY_REVIEW)
    not_elig_cnt = sum(1 for c in certifications if c.productive_methodology_review_eligibility == ProductiveMethodologyReviewEligibilityEnum.NOT_ELIGIBLE_FOR_PRODUCTIVE_METHODOLOGY_REVIEW)

    report = FcffMethodologicalCertificationV2Report(
        run_id=output_run_id,
        policy_id=policy.policy_id,
        policy_version=policy.version,
        policy_hash=computed_policy_hash,
        scope_entities_count=len(certifications),
        certified_count=certified_cnt,
        certified_with_limitations_count=0,
        not_certified_count=not_cert_cnt,
        invalid_source_count=invalid_cnt,
        eligible_for_review_count=elig_cnt,
        not_eligible_for_review_count=not_elig_cnt,
        valuation_eligibility="NOT_AUTHORIZED",
        dcf_connection="NOT_IMPLEMENTED",
        certifications=certifications,
        artifact_content_hash=None,
    )
    report.artifact_content_hash = report.compute_canonical_hash()

    report_path = os.path.join(output_dir, "fcff_methodological_certification_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(json.dumps(report.model_dump(mode="json"), indent=2))

    print(f"\nConsolidated report generated: {report_path}")
    print(f"Summary: Scope={len(certifications)}, Certified={certified_cnt}, Not Certified={not_cert_cnt}, Review Eligible={elig_cnt}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run Phase 3A Methodological Certification v2")
    parser.add_argument("--manifest", default=None, help="Path to manifest JSON")
    args = parser.parse_args()
    run(manifest_path=args.manifest)
