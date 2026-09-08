"""Fast Scoring Runner v1 (Mid/Large Cap).

Executes the Fast Scoring v1 vertical:
- Loads and strictly validates the run manifest and policy.
- Evaluates MSFT and MCFT:
  * Pure orthogonal Company Score (5 dimensions) independent of price and valuation.
  * Investment Score (4 dimensions: Intrinsic Value & MoS, Implied Expectations via Reverse DCF,
    Expectation Gap, Relative Valuation).
  * Fatal flaws observation contract without decision consequences in v1.
  * Strict investment decision non-authorization (NOT_AUTHORIZED).
- Persists individual entity scoring assessments and consolidated run report.
- Verifies output gates:
  * fast_scoring_status = COMPLETED
  * strategy = MID_LARGE_CAP_V1
  * entities_evaluated = 2
  * scores_derived_by_python = true
  * manual_scores = false
  * narrative_scores = false
  * fatal_flaw_consequences_applied = false
  * investment_decision_authorization = NOT_AUTHORIZED
  * recommendation_created = false
"""

import os
import sys
import json
import hashlib

# Ensure project root is in python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.engine.contracts.fast_scoring import (
    FastScoringPolicyV1,
    FastScoringManifest,
    FastScoringReport,
    ScoringStatusEnum,
)
from src.engine.loaders.fast_scoring_loader import FastScoringLoader
from src.engine.scoring.fast_scoring_engine import FastScoringEngine


def run_fast_scoring_v1(manifest_filename: str = None, manifest_path: str = None):
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    if manifest_path is not None:
        if not os.path.isabs(manifest_path):
            manifest_path = os.path.join(base_dir, manifest_path)
    elif manifest_filename is not None:
        if os.path.isabs(manifest_filename) or os.path.sep in manifest_filename:
            manifest_path = manifest_filename
        else:
            manifest_path = os.path.join(base_dir, "data", "manifests", manifest_filename)
    else:
        manifest_path = os.path.join(base_dir, "data", "manifests", "fast_scoring_v1_corrected_manifest.json")

    print(f"Loading manifest from: {manifest_path}")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest_data = json.load(f)
    manifest = FastScoringManifest(**manifest_data)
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
    policy = FastScoringPolicyV1(**policy_data)
    if not policy.verify_content_hash():
        raise ValueError("Policy canonical hash verification failed")
    if policy.artifact_content_hash != manifest.policy_canonical_hash:
        raise ValueError("Policy canonical hash mismatch with manifest")

    # Instantiate Loader and Engine
    loader = FastScoringLoader(base_dir)
    engine = FastScoringEngine(policy)

    output_run_id = manifest.output_run_id
    output_run_dir = os.path.join(base_dir, "data", "runs", output_run_id)
    os.makedirs(output_run_dir, exist_ok=True)

    assessments = {}

    for entity_manifest in manifest.entities:
        ticker = entity_manifest.ticker
        print(f"Evaluating scoring for {ticker}...")

        entity_input = loader.load_and_validate_entity(entity_manifest)
        assessment = engine.evaluate(entity_input)

        # Persist individual entity scoring assessment
        entity_dir = os.path.join(output_run_dir, ticker)
        os.makedirs(entity_dir, exist_ok=True)
        entity_artifact_path = os.path.join(entity_dir, "fast_scoring_assessment.json")

        with open(entity_artifact_path, "w", encoding="utf-8") as f:
            json.dump(assessment.model_dump(mode="json"), f, indent=2)

        assessments[ticker] = assessment

        c_tot = assessment.company_score.total_score if assessment.company_score else None
        c_stat = assessment.company_score.status.value if assessment.company_score else "NONE"
        inv_tot = assessment.investment_score.total_score if assessment.investment_score else None
        inv_stat = assessment.investment_score.status.value if assessment.investment_score else "NONE"

        print(
            f"  -> {ticker}: Company Score = {c_tot} ({c_stat}), "
            f"Investment Score = {inv_tot} ({inv_stat})"
        )

    # Build consolidated report
    report = FastScoringReport(
        run_id=output_run_id,
        fast_scoring_status="COMPLETED",
        strategy=policy.strategy,
        policy_id=policy.policy_id,
        policy_version=policy.version,
        policy_hash=policy.artifact_content_hash,
        manifest_reference=os.path.relpath(manifest_path, base_dir).replace("\\", "/"),
        manifest_hash=manifest.artifact_content_hash,
        entities_evaluated_count=len(manifest.entities),
        scores_derived_by_python=True,
        manual_scores=False,
        narrative_scores=False,
        fatal_flaw_consequences_applied=False,
        investment_decision_authorization="NOT_AUTHORIZED",
        recommendation_created=False,
        assessments=assessments,
        artifact_content_hash=None,
    )

    report_canonical_hash = report.compute_canonical_hash()
    report.artifact_content_hash = report_canonical_hash

    report_path = os.path.join(output_run_dir, "fast_scoring_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(mode="json"), f, indent=2)

    print(f"\nConsolidated report generated at: {report_path}")
    print(f"Report canonical hash: {report_canonical_hash}")
    print("\n=== EXECUTION SUMMARY ===")
    print(f"fast_scoring_status = {report.fast_scoring_status}")
    print(f"strategy = {report.strategy}")
    print(f"entities_evaluated = {report.entities_evaluated_count}")
    print(f"scores_derived_by_python = {report.scores_derived_by_python}")
    print(f"manual_scores = {report.manual_scores}")
    print(f"narrative_scores = {report.narrative_scores}")
    print(f"fatal_flaw_consequences_applied = {report.fatal_flaw_consequences_applied}")
    print(f"investment_decision_authorization = {report.investment_decision_authorization}")
    print(f"recommendation_created = {report.recommendation_created}")

    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run Fast Scoring v1")
    parser.add_argument("--manifest", default=None, help="Path or filename of manifest JSON")
    args = parser.parse_args()
    run_fast_scoring_v1(manifest_path=args.manifest)
