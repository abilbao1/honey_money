# -*- coding: utf-8 -*-
"""Full Offline Canonical Execution Script for WP-H8B (DEC-20261115-049).

Executes SCREEN_AND_SCORE_CANONICAL_20261008_H8_001 at data_cutoff='2026-10-08'
100% offline under OfflineNetworkGuard from the full 5,890-issuer canonical universe
-> Stage 1 mid-large filtering & enrichment -> FAST 2.1.1 scoring (B1, CANONICAL)
-> deterministic FastResultsMarkdownRenderer -> atomic promotion into
data/runs/SCREEN_AND_SCORE_CANONICAL_20261008_H8_001.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from scripts.run_company_score_from_parquet import run_company_score_from_parquet
from scripts.run_stage1_pipeline import run_screener
from src.reporting.fast_results_markdown_renderer import FastResultsMarkdownRenderer
from src.stage1.snapshot_manager import OfflineNetworkGuard

logger = logging.getLogger("run_h8b_canonical_20261008")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

TARGET_RUN_ID = "SCREEN_AND_SCORE_CANONICAL_20261008_H8_001"
SUCCESSOR_RUN_ID = "SCREEN_AND_SCORE_CANONICAL_20261008_H8_002"
TARGET_CUTOFF = "2026-10-08"
EXPECTED_POLICY_HASH = "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5"


def required_run_files_for(run_id: str) -> tuple[str, ...]:
    base = [
        "candidates_stage1.parquet",
        "candidates_enriched.parquet",
        "fast_input.parquet",
        "company_scores.json",
        "company_scores.parquet",
        "screen_and_score_population_reconciliation.json",
        "screen_and_score_execution_manifest.json",
        "screen_and_score_validation_report.json",
        "run_manifest.json",
        f"reports/FAST_RUN_SUMMARY_{run_id}.md",
        f"reports/FAST_REPORT_GENERATION_MANIFEST_{run_id}.json",
    ]
    if run_id != TARGET_RUN_ID:
        base.append("reports/run_summary.md")
    return tuple(base)


REQUIRED_RUN_FILES = required_run_files_for(TARGET_RUN_ID)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def verify_canonical_run_dir(run_dir: Path, expected_run_id: str | None = None) -> Dict[str, Any]:
    """Verifies completeness, hash parity, 6-bucket conservation, and reporting of the run directory."""
    expected_id = expected_run_id or run_dir.name
    req_files = required_run_files_for(expected_id)
    missing = [rel for rel in req_files if not (run_dir / rel).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing required run artifacts in {run_dir}: {missing}")

    run_manifest = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    exec_manifest = json.loads((run_dir / "screen_and_score_execution_manifest.json").read_text(encoding="utf-8"))
    reconciliation = json.loads((run_dir / "screen_and_score_population_reconciliation.json").read_text(encoding="utf-8"))
    company_scores = json.loads((run_dir / "company_scores.json").read_text(encoding="utf-8"))
    report_manifest = json.loads(
        (run_dir / "reports" / f"FAST_REPORT_GENERATION_MANIFEST_{expected_id}.json").read_text(encoding="utf-8")
    )

    # Check manifest declarations
    if run_manifest.get("run_id") != expected_id:
        raise ValueError(f"run_id mismatch: {run_manifest.get('run_id')} != {expected_id}")
    if run_manifest.get("run_class") != "CANONICAL":
        raise ValueError(f"run_class mismatch: {run_manifest.get('run_class')}")
    if str(run_manifest.get("data_cutoff", ""))[:10] != TARGET_CUTOFF:
        raise ValueError(f"data_cutoff mismatch: {run_manifest.get('data_cutoff')}")
    if str(run_manifest.get("max_effective_input_date", ""))[:10] != TARGET_CUTOFF:
        raise ValueError(f"max_effective_input_date mismatch: {run_manifest.get('max_effective_input_date')}")
    if run_manifest.get("policy_version") != "2.1.1":
        raise ValueError(f"policy_version mismatch: {run_manifest.get('policy_version')}")
    if run_manifest.get("offline_isolation_enforced") is not True:
        raise ValueError("offline_isolation_enforced must be True")
    if run_manifest.get("raw_sec_access_during_fast_scoring") is not False:
        raise ValueError("raw_sec_access_during_fast_scoring must be False")

    # Verify input/output hash parity against disk files
    in_hashes = run_manifest.get("input_hashes", {})
    out_hashes = run_manifest.get("output_hashes", {})
    if in_hashes.get("policy_payload_hash") != EXPECTED_POLICY_HASH:
        raise ValueError(f"policy_payload_hash mismatch: {in_hashes.get('policy_payload_hash')}")

    disk_checks = {
        "candidates_enriched_parquet_sha256": (in_hashes.get("candidates_enriched_parquet_sha256"), run_dir / "candidates_enriched.parquet"),
        "fast_input_parquet_sha256": (in_hashes.get("fast_input_parquet_sha256"), run_dir / "fast_input.parquet"),
        "company_scores_parquet_sha256": (out_hashes.get("company_scores_parquet_sha256"), run_dir / "company_scores.parquet"),
        "company_scores_json_sha256": (out_hashes.get("company_scores_json_sha256"), run_dir / "company_scores.json"),
        "population_reconciliation_json_sha256": (out_hashes.get("population_reconciliation_json_sha256"), run_dir / "screen_and_score_population_reconciliation.json"),
        "execution_manifest_json_sha256": (out_hashes.get("execution_manifest_json_sha256"), run_dir / "screen_and_score_execution_manifest.json"),
        "validation_report_json_sha256": (out_hashes.get("validation_report_json_sha256"), run_dir / "screen_and_score_validation_report.json"),
    }
    for label, (expected_h, fpath) in disk_checks.items():
        actual_h = _sha256_file(fpath)
        if expected_h != actual_h:
            raise ValueError(f"Hash mismatch for {label}: expected={expected_h}, actual={actual_h}")

    # Verify 6-bucket conservation & NOT_ROUTED
    counts = reconciliation.get("counts", {})
    selected_count = int(counts.get("selected_count", 0))
    bucket_sum = (
        int(counts.get("scored_count", 0))
        + int(counts.get("gate_blocked_count", 0))
        + int(counts.get("out_of_scope_count", 0))
        + int(counts.get("input_failed_count", 0))
        + int(counts.get("system_failed_count", 0))
        + int(counts.get("unscored_eligible_count", 0))
    )
    if selected_count != bucket_sum or selected_count <= 0:
        raise ValueError(f"6-bucket conservation failed: selected={selected_count} != sum={bucket_sum}")
    if int(counts.get("system_failed_count", -1)) != 0 or int(counts.get("unscored_eligible_count", -1)) != 0:
        raise ValueError(f"Unexpected failed/unscored counts: {counts}")

    scores_records = company_scores.get("scores", [])
    if len(scores_records) != selected_count:
        raise ValueError(f"scores_records len {len(scores_records)} != selected_count {selected_count}")
    routed_or_eligible = [
        r.get("canonical_ticker")
        for r in scores_records
        if r.get("production_routing_eligible") is not False
        or r.get("production_route") not in ("NOT_ROUTED", "BLOCKED")
        or (r.get("population_bucket") == "SCORED" and r.get("production_route") != "NOT_ROUTED")
    ]
    if routed_or_eligible:
        raise ValueError(f"Routing disabled violation on records: {routed_or_eligible}")

    entity_reports = [r for r in report_manifest.get("reports", []) if r.get("type") == "ENTITY_REPORT"]
    if len(entity_reports) != selected_count:
        raise ValueError(f"Expected {selected_count} entity reports, got {len(entity_reports)}")
    for rep_entry in entity_reports:
        rep_file = run_dir / "reports" / rep_entry["filename"]
        if not rep_file.is_file():
            raise FileNotFoundError(f"Missing entity markdown report: {rep_file}")

    return {
        "run_id": expected_id,
        "data_cutoff": TARGET_CUTOFF,
        "selected_count": selected_count,
        "counts": counts,
        "entity_reports_count": len(entity_reports),
        "exec_manifest_created_at_utc": exec_manifest.get("created_at_utc"),
        "snapshot_hashes": run_manifest.get("snapshot_hashes"),
        "verified": True,
    }


def _snapshot_protected_state(federales_root: Path) -> Dict[str, Any]:
    runs_dir = federales_root / "data" / "runs"
    existing_runs: Dict[str, str] = {}
    if runs_dir.is_dir():
        for entry in sorted(runs_dir.iterdir()):
            if entry.is_dir():
                rm = entry / "run_manifest.json"
                existing_runs[entry.name] = _sha256_file(rm) if rm.is_file() else "DIR_NO_MANIFEST"
    outputs_ml = federales_root / "outputs" / "candidates_mid-large.parquet"
    outputs_sha = _sha256_file(outputs_ml) if outputs_ml.is_file() else None
    return {"existing_runs": existing_runs, "outputs_candidates_mid_large_sha256": outputs_sha}


def execute_canonical_h8b_run(run_id: str = TARGET_RUN_ID) -> int:
    federales_root = Path(FEDERALES_DIR)
    target_run_dir = federales_root / "data" / "runs" / run_id

    if target_run_dir.exists():
        logger.error(
            f"CANONICAL_DESTINATION_ALREADY_EXISTS: {target_run_dir} already exists on disk. Aborting fail-closed."
        )
        return 1

    before_state = _snapshot_protected_state(federales_root)
    policy_manifest_path = str(federales_root / "governance" / "fast_211_production_policy_manifest.json")
    policy_file_path = str(federales_root / "config" / "policies" / "fast_scoring_v2_1_1.json")

    with OfflineNetworkGuard():
        with tempfile.TemporaryDirectory(prefix="h8b_stage1_") as stage1_dir, tempfile.TemporaryDirectory(
            prefix="h8b_run_"
        ) as run_parent:
            logger.info("Step 1/4: Running full offline Stage 1 (mid-large, 5,890 issuers, cutoff=2026-10-08)...")
            run_screener(
                strategy="mid-large",
                limit=0,
                data_cutoff=TARGET_CUTOFF,
                offline_mode=True,
                output_dir=stage1_dir,
            )

            stage1_path = Path(stage1_dir)
            parquet_enriched = stage1_path / "candidates_enriched_mid-large.parquet"
            parquet_metrics = stage1_path / "candidate_preliminary_metrics.parquet"
            parquet_stage1 = stage1_path / "candidates_stage1.parquet"
            parquet_selected = stage1_path / "candidates_mid-large.parquet"

            for req_p in (parquet_enriched, parquet_metrics, parquet_stage1, parquet_selected):
                if not req_p.is_file():
                    logger.error(f"Missing isolated Stage 1 output: {req_p}")
                    return 1

            isolated_run_dir = Path(run_parent) / run_id
            logger.info("Step 2/4: Executing FAST 2.1.1 CANONICAL scoring in isolated staging...")
            rc = run_company_score_from_parquet(
                parquet_path=str(parquet_enriched),
                metrics_parquet_path=str(parquet_metrics),
                candidates_stage1_parquet_path=str(parquet_stage1),
                data_cutoff=TARGET_CUTOFF,
                policy_manifest_path=policy_manifest_path,
                policy_file_path=policy_file_path,
                policy_version="2.1.1",
                strategy_id="mid-large",
                primary_weight_set="B1",
                run_class="CANONICAL",
                output_dir=str(isolated_run_dir),
            )
            if rc != 0:
                logger.error(f"run_company_score_from_parquet returned non-zero exit code: {rc}")
                return rc

            # Preserve supplementary Stage 1 parquet files without touching hashed run artifacts
            rm_data = json.loads((isolated_run_dir / "run_manifest.json").read_text(encoding="utf-8"))
            existing_names = {p.name for p in isolated_run_dir.iterdir()}
            for extra_src in (parquet_selected, parquet_enriched, parquet_metrics):
                if extra_src.name not in existing_names:
                    shutil.copy2(extra_src, isolated_run_dir / extra_src.name)
                else:
                    logger.info(f"Skipped copying {extra_src.name} to avoid colliding with manifest artifact.")
            assert _sha256_file(isolated_run_dir / "candidates_enriched.parquet") == rm_data["input_hashes"]["candidates_enriched_parquet_sha256"]

            logger.info("Step 3/4: Rendering deterministic Markdown reports via FastResultsMarkdownRenderer...")
            renderer = FastResultsMarkdownRenderer()
            render_res = renderer.render_run(run_dir=str(isolated_run_dir))
            if render_res.get("status") != "SUCCESS":
                logger.error(f"Markdown rendering failed: {render_res}")
                return 1
            if run_id != TARGET_RUN_ID:
                fast_sum_p = isolated_run_dir / "reports" / f"FAST_RUN_SUMMARY_{run_id}.md"
                alias_sum_p = isolated_run_dir / "reports" / "run_summary.md"
                if fast_sum_p.is_file():
                    shutil.copy2(fast_sum_p, alias_sum_p)

            logger.info("Step 4/4: Verifying isolated run completeness and promoting atomically...")
            verify_canonical_run_dir(isolated_run_dir, expected_run_id=run_id)
            if target_run_dir.exists():
                logger.error(f"Destination {target_run_dir} appeared unexpectedly before promotion.")
                return 1
            target_run_dir.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(isolated_run_dir), str(target_run_dir))

    after_state = _snapshot_protected_state(federales_root)
    if after_state["outputs_candidates_mid_large_sha256"] != before_state["outputs_candidates_mid_large_sha256"]:
        logger.error("INVARIANT_VIOLATION: outputs/candidates_mid-large.parquet was modified!")
        return 1
    for run_name, prev_sha in before_state["existing_runs"].items():
        if after_state["existing_runs"].get(run_name) != prev_sha:
            logger.error(f"INVARIANT_VIOLATION: Historical run {run_name} was modified!")
            return 1

    summary = verify_canonical_run_dir(target_run_dir, expected_run_id=run_id)
    logger.info(f"CANONICAL H8 RUN COMPLETED AND VERIFIED: {json.dumps(summary)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="WP-H8B/H8D Full Offline Canonical Execution (2026-10-08)")
    parser.add_argument(
        "--run-id",
        type=str,
        default=TARGET_RUN_ID,
        help=f"Target canonical run ID (default: {TARGET_RUN_ID}; successor: {SUCCESSOR_RUN_ID})",
    )
    parser.add_argument(
        "--verify-existing",
        action="store_true",
        help="Verify the already-promoted canonical run directory without re-executing.",
    )
    args = parser.parse_args()

    target_run_dir = Path(FEDERALES_DIR) / "data" / "runs" / args.run_id
    if args.verify_existing:
        summary = verify_canonical_run_dir(target_run_dir, expected_run_id=args.run_id)
        print(json.dumps(summary, indent=2))
        return 0
    return execute_canonical_h8b_run(run_id=args.run_id)


if __name__ == "__main__":
    sys.exit(main())
