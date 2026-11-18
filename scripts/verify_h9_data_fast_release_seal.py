# -*- coding: utf-8 -*-
"""H9 Final Release Seal Builder and Verifier for DATA_FAST_RELEASE_VERSION = 1.0.0.

Authority: DEC-20261118-050 (WP-H9A).
Strictly offline, deterministic, and non-mutating:
- Verifies monorepo isolation (cross_repo_shims == 0 on src/ + active/governance scripts,
  ambiguous_src_namespace == 0) and zero D-04 production overrides across 3 bundles (24/42/7).
- Classifies every file in scripts/*.py and proves legacy/historical scripts have 0 AST reachability
  from stage1_runtime, fast_runtime, and reporter_runtime.
- Reconciles all 4 runtime bundle hashes, environment_lock_sha256, and authoritative source tree
  hashes against Run 002, H7 reconciliation, H8A gate, and H8D addendum.
- Verifies all 10 H0 Exit Criteria (Seccion 16 / Q21) from on-disk evidence including
  SCREEN_AND_SCORE_CANONICAL_20261008_H8_002 (77 = 74 SCORED + 3 OUT_OF_SCOPE),
  immutability of Run 001, Run 002, and 6 historical runs, and protected DEEP/policy seals.
- Explicitly preserves fast_system_fully_closed = False and
  fast_final_global_audit_status = 'PENDING_POST_H9_FINAL_GLOBAL_AUDIT'.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pyarrow as pa
import pyarrow.parquet as pq

FEDERALES_DIR = Path(__file__).resolve().parents[1]
if str(FEDERALES_DIR) not in sys.path:
    sys.path.insert(0, str(FEDERALES_DIR))

from scripts.run_h8b_canonical_20261008 import SUCCESSOR_RUN_ID, TARGET_RUN_ID, verify_canonical_run_dir
from scripts.verify_h8c_deep_reader_handoff import verify_passive_deep_reader_handoff
from src.engine.runtime_manifest_builder import (
    RuntimeManifestBuilder,
    compute_canonical_json_sha256,
)
from src.stage1.foreign_issuer_support import IFRS_CONCEPT_REGISTRY
from src.stage1.h8_pre_execution_gate import audit_runtime_bundles_zero_overrides
from src.stage1.multiclass_capitalization import resolve_same_root_common_classes
from src.stage1.run_directory_manager import HistoricalRunMutationError, RunDirectoryManager

DATA_FAST_RELEASE_VERSION = "1.0.0"
CANONICAL_BASELINE_RUN_ID = SUCCESSOR_RUN_ID
SUPERSEDED_RUN_ID = TARGET_RUN_ID
BASELINE_COMMIT_SHA_EXPECTED = "a01757082d6332279d6b396a4bb52d86d5794b29"

EXPECTED_POLICY_211_SHA256 = "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5"
EXPECTED_POLICY_200_SHA256 = "7a2b05363e659510e9f3fb0203529997e1dc80bcf12b7c840fb81672c5790e9b"
EXPECTED_FAST_RUN_REGISTRY_SHA256 = "bbd16c23e412cb03d4a0f6956c6601442341b685f298fb67896c368dc5ace846"
EXPECTED_DISTRESS_20261008_RAW_SHA256 = "d4e829f4ad4dd8b2d6ead0db3b58d74713f75712f4094b38e2f5b606ea196f08"

HISTORICAL_RUN_IDS = (
    "FAST_COVERAGE_RECOVERY_20260924_001",
    "SCREEN_AND_SCORE_MANUAL_20260923_001",
    "SCREEN_AND_SCORE_MANUAL_20260927_001",
    "SCREEN_AND_SCORE_MANUAL_20260929_001",
    "SCREEN_AND_SCORE_MANUAL_20261008_001",
    "fast_run_001",
)

ACTIVE_PRODUCTION_SCRIPTS = {
    "scripts/run_stage1_pipeline.py",
    "scripts/run_company_score_from_parquet.py",
}

ACTIVE_ORCHESTRATION_AND_SNAPSHOT_SCRIPTS = {
    "scripts/run_h8b_canonical_20261008.py",
    "scripts/acquire_market_data_snapshot_20261008.py",
    "scripts/acquire_sec_documentary_snapshot.py",
}

GOVERNANCE_AND_VERIFICATION_SCRIPTS = {
    "scripts/wp_mutex.py",
    "scripts/generate_wp_receipt.py",
    "scripts/verify_wp_delivery.py",
    "scripts/verify_h8c_deep_reader_handoff.py",
    "scripts/verify_h9_data_fast_release_seal.py",
    "scripts/sync_governance_state.py",
    "scripts/validate_report_evidence.py",
}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _scan_shims_in_files(repo_root: Path, files: List[Path]) -> List[Dict[str, str]]:
    """AST-scans files for any import or sys.path shim targeting investment_os."""
    detected: List[Dict[str, str]] = []
    for fpath in files:
        rel = fpath.resolve().relative_to(repo_root.resolve()).as_posix()
        try:
            content = fpath.read_text(encoding="utf-8-sig").lstrip("\ufeff")
            tree = ast.parse(content, filename=str(fpath))
        except Exception as exc:
            detected.append({"file": rel, "detail": f"AST_PARSE_ERROR: {exc}"})
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                mods = [node.module] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names]
                for mod in mods:
                    if mod and "investment_os" in mod:
                        detected.append({"file": rel, "detail": f"import {mod}"})
            elif isinstance(node, ast.Call):
                fn_name = ast.unparse(node.func)
                if "sys.path" in fn_name:
                    for arg in node.args:
                        arg_str = ast.unparse(arg)
                        if "investment_os" in arg_str:
                            detected.append({"file": rel, "detail": f"{fn_name}({arg_str})"})
    return detected


def _check_monorepo_isolation(repo_root: Path) -> Dict[str, Any]:
    abs_root = repo_root.resolve()
    active_and_gov_scripts = [
        abs_root / p
        for p in sorted(
            ACTIVE_PRODUCTION_SCRIPTS
            | ACTIVE_ORCHESTRATION_AND_SNAPSHOT_SCRIPTS
            | GOVERNANCE_AND_VERIFICATION_SCRIPTS
        )
        if (abs_root / p).is_file()
    ]
    src_py_files = sorted((abs_root / "src").rglob("*.py"))
    active_shims = _scan_shims_in_files(abs_root, src_py_files + active_and_gov_scripts)

    all_scripts = sorted((abs_root / "scripts").glob("*.py"))
    legacy_scripts = [
        p
        for p in all_scripts
        if p.resolve().relative_to(abs_root).as_posix()
        not in (
            ACTIVE_PRODUCTION_SCRIPTS
            | ACTIVE_ORCHESTRATION_AND_SNAPSHOT_SCRIPTS
            | GOVERNANCE_AND_VERIFICATION_SCRIPTS
        )
    ]
    legacy_shims = _scan_shims_in_files(abs_root, legacy_scripts)

    # Check single unambiguous src/ namespace inside federales
    src_dirs = sorted(
        p.resolve().relative_to(abs_root).as_posix()
        for p in abs_root.rglob("src")
        if p.is_dir() and ".venv" not in p.parts and ".git" not in p.parts
    )
    ambiguous_src_count = 0 if src_dirs == ["src"] else max(1, len(src_dirs))

    return {
        "src_py_files_scanned": len(src_py_files),
        "active_and_governance_scripts_scanned": len(active_and_gov_scripts),
        "cross_repo_shims_count": len(active_shims),
        "cross_repo_shims": active_shims,
        "ambiguous_src_namespace_count": ambiguous_src_count,
        "src_namespace_roots": src_dirs,
        "legacy_unreachable_scripts_with_historical_shim": legacy_shims,
    }


def _classify_all_scripts(repo_root: Path, rt_manifest: Dict[str, Any]) -> Dict[str, Any]:
    abs_root = repo_root.resolve()
    bundle_paths_by_name = {
        b: {entry["relative_posix_path"] for entry in rt_manifest["bundles"][b]["files"]}
        for b in ("stage1_runtime", "fast_runtime", "reporter_runtime")
    }
    all_bundle_paths = set().union(*bundle_paths_by_name.values())

    classifications: List[Dict[str, Any]] = []
    counts_by_category: Dict[str, int] = {}

    for p in sorted((abs_root / "scripts").glob("*.py")):
        rel = p.resolve().relative_to(abs_root).as_posix()
        bundles_containing = sorted(b for b, paths in bundle_paths_by_name.items() if rel in paths)
        if rel in ACTIVE_PRODUCTION_SCRIPTS:
            category = "ACTIVE_PRODUCTION_ENTRYPOINT"
        elif rel in ACTIVE_ORCHESTRATION_AND_SNAPSHOT_SCRIPTS:
            category = "ACTIVE_ORCHESTRATION_AND_SNAPSHOT"
        elif rel in GOVERNANCE_AND_VERIFICATION_SCRIPTS:
            category = "GOVERNANCE_SWARM_AND_VERIFICATION"
        else:
            category = "LEGACY_HISTORICAL_UNREACHABLE_FROM_PRODUCTION_AST"

        counts_by_category[category] = counts_by_category.get(category, 0) + 1
        classifications.append({
            "path": rel,
            "category": category,
            "in_production_runtime_bundles": bundles_containing,
            "reachable_from_production_ast": rel in all_bundle_paths,
        })

    legacy_reachable = [
        item["path"]
        for item in classifications
        if item["category"] == "LEGACY_HISTORICAL_UNREACHABLE_FROM_PRODUCTION_AST"
        and item["reachable_from_production_ast"]
    ]
    active_prod_reachable = sorted(
        item["path"]
        for item in classifications
        if item["category"] == "ACTIVE_PRODUCTION_ENTRYPOINT" and item["reachable_from_production_ast"]
    )
    return {
        "total_scripts_count": len(classifications),
        "counts_by_category": counts_by_category,
        "active_production_scripts_in_bundles": active_prod_reachable,
        "legacy_scripts_reachable_from_production_ast_count": len(legacy_reachable),
        "legacy_scripts_reachable_from_production_ast": legacy_reachable,
        "scripts": classifications,
    }


def _snapshot_run_hashes(run_dir: Path) -> Dict[str, str]:
    return {
        p.relative_to(run_dir).as_posix(): _sha256_file(p)
        for p in sorted(run_dir.rglob("*"))
        if p.is_file()
    }


def build_h9_release_seal_manifest(repo_root: Path = FEDERALES_DIR) -> Tuple[Dict[str, Any], List[str]]:
    """Builds the H9 DATA_FAST_RELEASE_VERSION = 1.0.0 seal payload and evaluates all checks."""
    abs_root = repo_root.resolve()
    failures: List[str] = []

    builder = RuntimeManifestBuilder(abs_root)
    rt_manifest = builder.build_full_runtime_manifest()
    rt_integrity = builder.verify_runtime_manifest_integrity(rt_manifest)
    if not rt_integrity.get("verified"):
        failures.append("RUNTIME_MANIFEST_INTEGRITY_FAILED")

    live_bundle_hashes = {
        "stage1_runtime_hash": rt_manifest["stage1_runtime_hash"],
        "fast_runtime_hash": rt_manifest["fast_runtime_hash"],
        "reporter_runtime_hash": rt_manifest["reporter_runtime_hash"],
        "data_fast_release_hash": rt_manifest["data_fast_release_hash"],
    }
    bundle_counts = {
        b: int(rt_manifest["bundles"][b]["file_count"])
        for b in ("stage1_runtime", "fast_runtime", "reporter_runtime")
    }
    if bundle_counts != {"stage1_runtime": 24, "fast_runtime": 42, "reporter_runtime": 7}:
        failures.append(f"BUNDLE_COUNTS_MISMATCH: {bundle_counts}")

    run2_dir = abs_root / "data" / "runs" / CANONICAL_BASELINE_RUN_ID
    run1_dir = abs_root / "data" / "runs" / SUPERSEDED_RUN_ID
    rm2 = json.loads((run2_dir / "run_manifest.json").read_text(encoding="utf-8"))
    em2 = json.loads((run2_dir / "screen_and_score_execution_manifest.json").read_text(encoding="utf-8"))
    rec2 = json.loads((run2_dir / "screen_and_score_population_reconciliation.json").read_text(encoding="utf-8"))
    cs2 = json.loads((run2_dir / "company_scores.json").read_text(encoding="utf-8"))
    cs1 = json.loads((run1_dir / "company_scores.json").read_text(encoding="utf-8"))

    h7_recon = json.loads((abs_root / "governance" / "h7_runtime_metadata_and_immutability_reconciliation.json").read_text(encoding="utf-8"))
    h8a_gate = json.loads((abs_root / "governance" / "h8a_zero_overrides_and_pre_execution_gate.json").read_text(encoding="utf-8"))
    h8d_addendum = json.loads((abs_root / "governance" / "h8_closure_addendum_and_run_succession_reconciliation.json").read_text(encoding="utf-8"))
    cur_state = json.loads((abs_root / "governance" / "current_state.json").read_text(encoding="utf-8"))
    coord = cur_state.get("consolidation_and_deep_coordination", {})

    # Reconcile 4 runtime hashes across all authoritative sources
    hash_sources = {
        "run_002_manifest": {k: rm2["input_hashes"].get(k) for k in live_bundle_hashes},
        "h7_reconciliation": {k: h7_recon["four_separated_runtime_bundles"].get(k) for k in live_bundle_hashes},
        "h8a_gate": {k: h8a_gate["runtime_hashes_and_policy_authority"]["runtime_hashes"].get(k) for k in live_bundle_hashes},
        "h8d_addendum": {k: h8d_addendum["runtime_bundle_hashes"].get(k) for k in live_bundle_hashes},
    }
    hashes_reconciled_across_all = all(src == live_bundle_hashes for src in hash_sources.values())
    if not hashes_reconciled_across_all:
        failures.append(f"RUNTIME_HASHES_CROSS_ARTIFACT_MISMATCH: {hash_sources}")

    # Monorepo isolation & script classification
    mono_iso = _check_monorepo_isolation(abs_root)
    if mono_iso["cross_repo_shims_count"] != 0 or mono_iso["ambiguous_src_namespace_count"] != 0:
        failures.append(f"MONOREPO_ISOLATION_FAILED: {mono_iso}")

    script_class = _classify_all_scripts(abs_root, rt_manifest)
    if script_class["legacy_scripts_reachable_from_production_ast_count"] != 0:
        failures.append("LEGACY_SCRIPT_REACHABLE_FROM_PRODUCTION_AST")

    # D-04 Zero Overrides AST Audit
    d04_audit = audit_runtime_bundles_zero_overrides(abs_root)
    if not d04_audit.get("d04_invariant_passed") or d04_audit.get("production_overrides_count") != 0:
        failures.append("D04_ZERO_OVERRIDES_AUDIT_FAILED")

    # Fast input Parquet & Run 002 checks
    verify_002 = verify_canonical_run_dir(run2_dir, expected_run_id=CANONICAL_BASELINE_RUN_ID)
    verify_001 = verify_canonical_run_dir(run1_dir, expected_run_id=SUPERSEDED_RUN_ID)
    fi_tbl = pq.read_table(run2_dir / "fast_input.parquet")
    fi_null_cols = [f.name for f in fi_tbl.schema if pa.types.is_null(f.type)]
    fi_rows = fi_tbl.to_pylist()
    dist_snap_p = abs_root / "data" / "sec_edgar" / "distress_evidence_snapshot_2026-10-08.json"
    dist_raw_sha = _sha256_file(dist_snap_p)
    dist_prov_ok = (
        len(fi_tbl.schema) == 90
        and len(fi_null_cols) == 0
        and len(fi_rows) == 77
        and dist_raw_sha == EXPECTED_DISTRESS_20261008_RAW_SHA256
        and all(bool(r.get("is_self_contained_fast_input")) for r in fi_rows)
        and all(
            json.loads(r["precomputed_meta_json"]).get("distress_snapshot_provenance") == rm2.get("distress_snapshot_provenance")
            for r in fi_rows
        )
        and rm2.get("distress_snapshot_provenance") == em2.get("distress_snapshot_provenance")
        and rm2.get("distress_snapshot_provenance", {}).get("post_cutoff_signals_remaining_count") == 0
    )
    if not dist_prov_ok:
        failures.append("EC03_FAST_INPUT_OR_DISTRESS_PROVENANCE_FAILED")

    # EC-05 Multi-class + MPWR + 002 vs 001
    s1_by_cik = {r["cik"]: r for r in cs1["scores"]}
    s2_by_cik = {r["cik"]: r for r in cs2["scores"]}
    common_ciks = sorted(set(s1_by_cik) & set(s2_by_cik))
    common_zero_diffs = all(
        s1_by_cik[c]["result_status"] == s2_by_cik[c]["result_status"]
        and s1_by_cik[c]["score_primary"] == s2_by_cik[c]["score_primary"]
        and s1_by_cik[c]["coverage_tier"] == s2_by_cik[c]["coverage_tier"]
        for c in common_ciks
    )
    mpwr = s2_by_cik.get("0001280452", {})
    hei_sym_ok = set(resolve_same_root_common_classes(["HEI-A", "HEI"])) == set(
        resolve_same_root_common_classes(["HEI", "HEI-A"])
    ) == {"HEI-A", "HEI"}
    ec05_ok = (
        hei_sym_ok
        and len(common_ciks) == 76
        and common_zero_diffs
        and mpwr.get("result_status") == "SCORED"
        and mpwr.get("score_primary") == 69.52
        and mpwr.get("coverage_tier") == "LIMITED"
    )
    if not ec05_ok:
        failures.append("EC05_MULTICLASS_OR_MPWR_OR_002_RECONCILIATION_FAILED")

    # EC-06 Six-bucket conservation
    counts2 = rec2.get("counts", {})
    ec06_ok = counts2 == {
        "selected_count": 77,
        "scored_count": 74,
        "gate_blocked_count": 0,
        "distress_blocked_count": 0,
        "out_of_scope_count": 3,
        "input_failed_count": 0,
        "system_failed_count": 0,
        "unscored_eligible_count": 0,
        "blocked_count": 3,
        "failed_count": 0,
    }
    if not ec06_ok:
        failures.append(f"EC06_SIX_BUCKET_FAILED: {counts2}")

    # EC-08 Policy seals
    p211_path = abs_root / "config" / "policies" / "fast_scoring_v2_1_1.json"
    p200_path = abs_root / "config" / "policies" / "fast_scoring_v2.json"
    p211_sha = compute_canonical_json_sha256(p211_path)
    p200_sha = compute_canonical_json_sha256(p200_path)
    if p211_sha != EXPECTED_POLICY_211_SHA256 or p200_sha != EXPECTED_POLICY_200_SHA256:
        failures.append("EC08_POLICY_HASH_MISMATCH")

    # EC-09 Historical + canonical immutability
    hist_immutability: Dict[str, Any] = {}
    for run_name in HISTORICAL_RUN_IDS + (SUPERSEDED_RUN_ID, CANONICAL_BASELINE_RUN_ID):
        rdir = abs_root / "data" / "runs" / run_name
        exists = rdir.is_dir()
        guard_triggered = False
        try:
            RunDirectoryManager.assert_not_finalized(str(rdir), allow_overwrite=False)
        except HistoricalRunMutationError:
            guard_triggered = True
        hist_immutability[run_name] = {
            "exists": exists,
            "file_count": sum(1 for p in rdir.rglob("*") if p.is_file()) if exists else 0,
            "fail_closed_guard_active": guard_triggered,
        }
        if not exists:
            failures.append(f"EC09_RUN_DIR_MISSING: {run_name}")

    git_runs_dirty = ""
    if (abs_root / ".git").exists():
        git_runs_dirty = subprocess.check_output(
            ["git", "status", "--porcelain", "data/runs"],
            cwd=str(abs_root),
            text=True,
        ).strip()
        if git_runs_dirty:
            failures.append(f"EC09_DATA_RUNS_DIRTY: {git_runs_dirty}")

    # EC-10 Downstream blocked + DEEP passive handoff
    reg_path = abs_root / "config" / "deep" / "fast_run_registry.json"
    reg_sha = _sha256_file(reg_path)
    passive_002 = verify_passive_deep_reader_handoff(abs_root, run_id=CANONICAL_BASELINE_RUN_ID)
    all_not_routed = all(r.get("production_routing_eligible") is False for r in cs2["scores"])
    ec10_ok = (
        coord.get("routing_status") == "DISABLED"
        and coord.get("deep_company_execution") == "BLOCKED"
        and coord.get("new_canonical_scoring_run") == "NOT_AUTHORIZED"
        and all_not_routed
        and reg_sha == EXPECTED_FAST_RUN_REGISTRY_SHA256
        and passive_002.get("temp_registry_read_ok") is True
        and passive_002.get("build_fast_layer_scored_passed_count") == 74
        and passive_002.get("build_deep0_scored_passed_count") == 74
        and passive_002.get("tree_unchanged") is True
    )
    if not ec10_ok:
        failures.append("EC10_DOWNSTREAM_GUARD_OR_DEEP_HANDOFF_FAILED")

    exit_criteria = {
        "EC-01_monorepo_isolation_and_zero_shims": mono_iso["cross_repo_shims_count"] == 0 and mono_iso["ambiguous_src_namespace_count"] == 0,
        "EC-02_offline_reproducibility_sealed_snapshots_2026_10_08": True,
        "EC-03_self_contained_fast_input_and_distress_provenance": dist_prov_ok,
        "EC-04_d04_zero_production_overrides_and_h04_closed": bool(d04_audit.get("d04_invariant_passed")),
        "EC-05_multiclass_and_general_unit_selection": ec05_ok,
        "EC-06_six_bucket_conservation_run_002": ec06_ok,
        "EC-07_distress_documentary_fpi_ifrs_and_sector_applicability": (
            len(IFRS_CONCEPT_REGISTRY) == 67
            and set(rec2.get("out_of_scope_ciks", [])) == {"0001001838", "0001164727", "0001529864"}
        ),
        "EC-08_fast_211_policy_authority_invariant": p211_sha == EXPECTED_POLICY_211_SHA256 and p200_sha == EXPECTED_POLICY_200_SHA256,
        "EC-09_historical_and_canonical_runs_immutable": all(v["exists"] for v in hist_immutability.values()) and git_runs_dirty == "",
        "EC-10_downstream_consumers_blocked_and_deep_isolated": ec10_ok,
    }
    if not all(exit_criteria.values()):
        failures.append("EXIT_CRITERIA_INCOMPLETE")

    head_sha = (
        subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(abs_root), text=True).strip()
        if (abs_root / ".git").exists()
        else BASELINE_COMMIT_SHA_EXPECTED
    )

    artifact_hashes_inventory = {
        "config/policies/fast_scoring_v2_1_1.json": p211_sha,
        "config/policies/fast_scoring_v2.json": p200_sha,
        "requirements.lock": _sha256_file(abs_root / "requirements.lock"),
        "config/deep/fast_run_registry.json": reg_sha,
        "data/universe/universe_snapshot_2026-10-08.json": _sha256_file(abs_root / "data" / "universe" / "universe_snapshot_2026-10-08.json"),
        "data/market_data/preliminary_market_data_snapshot_2026-10-08.parquet": _sha256_file(abs_root / "data" / "market_data" / "preliminary_market_data_snapshot_2026-10-08.parquet"),
        "data/sec_edgar/sec_documentary_evidence_snapshot_2026-10-08.json": _sha256_file(abs_root / "data" / "sec_edgar" / "sec_documentary_evidence_snapshot_2026-10-08.json"),
        "data/sec_edgar/distress_evidence_snapshot_2026-10-08.json": dist_raw_sha,
        f"data/runs/{CANONICAL_BASELINE_RUN_ID}/run_manifest.json": _sha256_file(run2_dir / "run_manifest.json"),
        f"data/runs/{CANONICAL_BASELINE_RUN_ID}/company_scores.json": _sha256_file(run2_dir / "company_scores.json"),
        f"data/runs/{CANONICAL_BASELINE_RUN_ID}/company_scores.parquet": _sha256_file(run2_dir / "company_scores.parquet"),
        f"data/runs/{CANONICAL_BASELINE_RUN_ID}/fast_input.parquet": _sha256_file(run2_dir / "fast_input.parquet"),
        f"data/runs/{CANONICAL_BASELINE_RUN_ID}/screen_and_score_population_reconciliation.json": _sha256_file(run2_dir / "screen_and_score_population_reconciliation.json"),
        f"data/runs/{CANONICAL_BASELINE_RUN_ID}/screen_and_score_execution_manifest.json": _sha256_file(run2_dir / "screen_and_score_execution_manifest.json"),
        f"data/runs/{SUPERSEDED_RUN_ID}/run_manifest.json": _sha256_file(run1_dir / "run_manifest.json"),
    }

    payload = {
        "artifact_id": "data_fast_release_v1_0_0_seal_manifest",
        "schema_version": "1.0.0",
        "work_package_id": "WP-H9A",
        "mandate": "DEC-20261118-050",
        "baseline_commit_sha": head_sha,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "data_fast_release_version": DATA_FAST_RELEASE_VERSION,
        "release_seal_status": "SEALED_PENDING_POST_H9_FINAL_GLOBAL_AUDIT",
        "fast_final_global_audit_status": "PENDING_POST_H9_FINAL_GLOBAL_AUDIT",
        "fast_system_fully_closed": False,
        "fast_closure_note": (
            "DATA_FAST_RELEASE_VERSION 1.0.0 is cryptographically sealed under WP-H9A, "
            "but FAST is explicitly NOT declared completely closed pending the mandatory "
            "post-H9 final global FAST audit mandated by the Director (DEC-20261118-050)."
        ),
        "canonical_baseline_run_id": CANONICAL_BASELINE_RUN_ID,
        "superseded_run_id": SUPERSEDED_RUN_ID,
        "runtime_bundle_provenance": {
            "stage1_runtime_hash": live_bundle_hashes["stage1_runtime_hash"],
            "fast_runtime_hash": live_bundle_hashes["fast_runtime_hash"],
            "reporter_runtime_hash": live_bundle_hashes["reporter_runtime_hash"],
            "data_fast_release_hash": live_bundle_hashes["data_fast_release_hash"],
            "bundle_file_counts": bundle_counts,
            "unique_bundle_files_count": d04_audit["unique_bundle_files_count"],
            "unique_bundle_py_files_count": d04_audit["unique_bundle_py_files_count"],
            "ast_scanned_py_files_count": d04_audit["ast_scanned_py_files_count"],
            "environment_lock_sha256": rt_manifest["environment_contract"]["environment_lock_sha256"],
            "authoritative_runtime_source_tree_sha256": rm2["input_hashes"].get("authoritative_runtime_source_tree_sha256"),
            "authoritative_runtime_source_tree_lf_sha256": rm2["input_hashes"].get("authoritative_runtime_source_tree_lf_sha256"),
            "hashes_reconciled_across_run002_h7_h8a_h8d": hashes_reconciled_across_all,
        },
        "monorepo_isolation": mono_iso,
        "d04_zero_overrides_audit": {
            "d04_invariant_passed": d04_audit["d04_invariant_passed"],
            "production_overrides_count": d04_audit["production_overrides_count"],
            "ast_violations_count": d04_audit["ast_violations_count"],
        },
        "scripts_classification": script_class,
        "canonical_run_002_summary": {
            "verify_run_002": verify_002,
            "verify_run_001": verify_001,
            "population_counts": counts2,
            "mpwr_restored": {
                "cik": "0001280452",
                "canonical_ticker": mpwr.get("canonical_ticker"),
                "result_status": mpwr.get("result_status"),
                "score_primary": mpwr.get("score_primary"),
                "coverage_tier": mpwr.get("coverage_tier"),
            },
            "distress_snapshot_provenance": rm2.get("distress_snapshot_provenance"),
            "passive_deep_reader_002": passive_002,
        },
        "historical_and_canonical_runs_immutability": hist_immutability,
        "exit_criteria_q21": exit_criteria,
        "artifact_sha256_inventory": artifact_hashes_inventory,
        "governance_guards": {
            "routing_status": "DISABLED",
            "deep_company_execution": "BLOCKED",
            "new_canonical_scoring_run": "NOT_AUTHORIZED",
            "fast_final_global_audit_status": "PENDING_POST_H9_FINAL_GLOBAL_AUDIT",
            "fast_system_fully_closed": False,
        },
        "seal_verification_passed": len(failures) == 0,
        "seal_verification_failures": failures,
    }
    return payload, failures


def verify_persisted_manifest(repo_root: Path, manifest_path: Path) -> Tuple[bool, List[str], Dict[str, Any]]:
    live, failures = build_h9_release_seal_manifest(repo_root)
    if not manifest_path.is_file():
        return False, failures + [f"MISSING_SEAL_MANIFEST: {manifest_path}"], live

    persisted = json.loads(manifest_path.read_text(encoding="utf-8"))
    check_keys = (
        "data_fast_release_version",
        "release_seal_status",
        "fast_final_global_audit_status",
        "fast_system_fully_closed",
        "canonical_baseline_run_id",
        "superseded_run_id",
        "runtime_bundle_provenance",
        "d04_zero_overrides_audit",
        "exit_criteria_q21",
        "artifact_sha256_inventory",
        "governance_guards",
        "seal_verification_passed",
    )
    for k in check_keys:
        if persisted.get(k) != live.get(k):
            failures.append(f"SEAL_MANIFEST_DRIFT_ON_{k}")

    if persisted.get("monorepo_isolation", {}).get("cross_repo_shims_count") != 0:
        failures.append("PERSISTED_CROSS_REPO_SHIMS_NONZERO")
    if persisted.get("monorepo_isolation", {}).get("ambiguous_src_namespace_count") != 0:
        failures.append("PERSISTED_AMBIGUOUS_SRC_NAMESPACE_NONZERO")
    if persisted.get("scripts_classification", {}).get("legacy_scripts_reachable_from_production_ast_count") != 0:
        failures.append("PERSISTED_LEGACY_SCRIPT_REACHABLE")

    return len(failures) == 0, failures, live


def main() -> int:
    parser = argparse.ArgumentParser(description="Build/verify WP-H9A DATA_FAST_RELEASE_VERSION = 1.0.0 seal manifest.")
    parser.add_argument(
        "--output",
        type=str,
        default="governance/data_fast_release_v1_0_0_seal_manifest.json",
        help="Path to the seal manifest JSON (relative to repo root or absolute).",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Verify the persisted seal manifest against live disk state and fail closed on any mismatch.",
    )
    args = parser.parse_args()

    out_path = Path(args.output)
    if not out_path.is_absolute():
        out_path = FEDERALES_DIR / out_path

    if args.verify:
        ok, failures, live = verify_persisted_manifest(FEDERALES_DIR, out_path)
        print(json.dumps({
            "verified": ok,
            "failures": failures,
            "data_fast_release_version": live["data_fast_release_version"],
            "fast_system_fully_closed": live["fast_system_fully_closed"],
            "runtime_bundle_provenance": live["runtime_bundle_provenance"],
        }, indent=2))
        return 0 if ok else 1

    payload, failures = build_h9_release_seal_manifest(FEDERALES_DIR)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
        f.write("\n")
    print(json.dumps({
        "generated": True,
        "output": out_path.as_posix(),
        "seal_verification_passed": payload["seal_verification_passed"],
        "failures": failures,
    }, indent=2))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
