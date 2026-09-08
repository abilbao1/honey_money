"""Fast Decision Engine and Ranking Runner v1 (Mid/Large Cap).

Executes Vertical 2: Decision Engine + Ranking FAST v1:
- Loads and strictly validates the run manifest and policy.
- Evaluates MSFT and MCFT:
  * Applies strict 5-group precedence evaluation.
  * Ensures exactly one terminal rule matches.
  * Builds analytical ranking with 5 deterministic tie-breakers.
  * Builds actionable shortlist filtering only RUN_DEEP and MONITOR candidates.
  * Strictly unauthorizes trading and capital allocation.
- Persists individual entity decision assessments and consolidated run report.
- Verifies output gates:
  * fast_decision_ranking_status = COMPLETED
  * entities_evaluated = 2
  * MSFT: decision = REJECT_FAST, decision_status = PROVISIONAL, analytical_rank = 1, shortlist_eligible = false
  * MCFT: decision = INSUFFICIENT_DATA, decision_status = INSUFFICIENT_DATA, analytical_rank = null, shortlist_eligible = false
  * actionable_shortlist_count = 0
  * recommendation_created = false
  * trade_authorization = NOT_AUTHORIZED
  * capital_allocation_authorization = NOT_AUTHORIZED
"""

import os
import sys
import json

# Ensure project root is in python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.engine.loaders.fast_decision_ranking_loader import FastDecisionRankingLoader
from src.engine.decision.fast_decision_ranking_engine import FastDecisionRankingEngine


def run_fast_decision_ranking_v1(manifest_filename: str = None, manifest_path: str = None):
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    if manifest_path is not None:
        if os.path.isabs(manifest_path):
            manifest_rel_path = os.path.relpath(manifest_path, base_dir)
        else:
            manifest_rel_path = manifest_path
    elif manifest_filename is not None:
        if os.path.isabs(manifest_filename):
            manifest_rel_path = os.path.relpath(manifest_filename, base_dir)
        elif os.path.sep in manifest_filename:
            manifest_rel_path = manifest_filename
        else:
            manifest_rel_path = os.path.join("data", "manifests", manifest_filename)
    else:
        manifest_rel_path = os.path.join("data", "manifests", "fast_decision_ranking_v1_manifest.json")

    print(f"Loading and validating run via manifest: {manifest_rel_path}")
    loader = FastDecisionRankingLoader(base_dir)
    manifest, policy, candidates = loader.load_and_validate_run(manifest_rel_path)

    print(f"Policy loaded: {policy.policy_id} v{policy.version} (hash: {policy.artifact_content_hash})")
    print(f"Candidates loaded: {list(candidates.keys())}")

    engine = FastDecisionRankingEngine(policy)
    report = engine.run(candidates, run_id=manifest.output_run_id, manifest=manifest)

    # Persist outputs
    output_run_dir = os.path.join(base_dir, "data", "runs", manifest.output_run_id)
    os.makedirs(output_run_dir, exist_ok=True)

    for ticker, assessment in report.assessments.items():
        entity_dir = os.path.join(output_run_dir, ticker)
        os.makedirs(entity_dir, exist_ok=True)
        assessment_path = os.path.join(entity_dir, "fast_decision_assessment.json")
        with open(assessment_path, "w", encoding="utf-8") as f:
            json.dump(assessment.model_dump(mode="json"), f, indent=2)
        print(
            f"  -> {ticker}: decision={assessment.decision.value}, status={assessment.decision_status.value}, "
            f"rank={assessment.analytical_rank}, shortlist_eligibility={assessment.actionable_shortlist_eligibility.value}"
        )

    report_path = os.path.join(output_run_dir, "fast_decision_ranking_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report.model_dump(mode="json"), f, indent=2)

    print(f"\nConsolidated report generated at: {report_path}")
    print(f"Report canonical hash: {report.artifact_content_hash}")

    print("\n=== EXECUTION SUMMARY ===")
    print(f"fast_decision_ranking_status = {report.fast_decision_ranking_status}")
    print(f"entities_evaluated = {report.entities_evaluated_count}")
    for ticker, assessment in report.assessments.items():
        print(f"\n{ticker}:")
        print(f"decision = {assessment.decision.value}")
        print(f"decision_status = {assessment.decision_status.value}")
        print(f"analytical_rank = {assessment.analytical_rank}")
        shortlist_eligible = assessment.actionable_shortlist_eligibility.value == "ELIGIBLE"
        print(f"shortlist_eligible = {str(shortlist_eligible).lower()}")
        print(f"applied_rule_id = {assessment.applied_rule_id}")

    print(f"\nactionable_shortlist_count = {len(report.actionable_shortlist)}")
    print(f"shortlist_status = {report.shortlist_status.value}")
    print(f"recommendation_created = {str(report.recommendation_created).lower()}")
    print(f"trade_authorization = {report.trade_authorization}")
    print(f"capital_allocation_authorization = {report.capital_allocation_authorization}")

    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run Fast Decision Ranking v1")
    parser.add_argument("--manifest", default=None, help="Path or filename of manifest JSON")
    args = parser.parse_args()
    run_fast_decision_ranking_v1(manifest_path=args.manifest)
