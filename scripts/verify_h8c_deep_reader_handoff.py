# -*- coding: utf-8 -*-
"""Passive src.deep.fast_reader Verification & H8C Reconciliation Builder (WP-H8C).

Exercises src.deep.fast_reader strictly read-only against
data/runs/SCREEN_AND_SCORE_CANONICAL_20261008_H8_001/ using an in-memory RunRegistry
extension without modifying src/deep/, config/deep/, tests/deep/, or data/runs/*.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

FEDERALES_DIR = Path(__file__).resolve().parents[1]
if str(FEDERALES_DIR) not in sys.path:
    sys.path.insert(0, str(FEDERALES_DIR))

from src.deep import fast_reader as fr
from src.deep.cutoffs import Cutoffs
from src.deep.fast_reader import RunClass
from src.deep.identity import EntityIdentity, Security
from src.deep.intake import evaluate_eligibility
from src.deep.registry import load_registry
from src.engine.runtime_manifest_builder import RuntimeManifestBuilder

TARGET_RUN_ID = "SCREEN_AND_SCORE_CANONICAL_20261008_H8_001"
SUCCESSOR_RUN_ID = "SCREEN_AND_SCORE_CANONICAL_20261008_H8_002"
TARGET_CUTOFF = "2026-10-08"

CANONICAL_RUN_REGISTRY_SNIPPET = {
    "run_id": TARGET_RUN_ID,
    "run_class": "CANONICAL",
    "reason": (
        "First full offline canonical execution under FAST 2.1.1 at data_cutoff 2026-10-08 "
        "(5,890 canonical issuers -> 76 Stage 1 survivors -> 73 SCORED + 3 OUT_OF_SCOPE "
        "[SCCO, NEM, ENVA], 0 INPUT_FAILED, 0 SYSTEM_FAILED)."
    ),
    "authority_ref": "DEC-20261115-049",
}

SUCCESSOR_CANONICAL_RUN_REGISTRY_SNIPPET = {
    "run_id": SUCCESSOR_RUN_ID,
    "run_class": "CANONICAL",
    "reason": (
        "WP-H8D corrective canonical successor at data_cutoff 2026-10-08 under FAST 2.1.1 "
        "(5,890 canonical issuers -> 77 Stage 1 survivors -> 74 SCORED [including MPWR at 69.52 LIMITED] "
        "+ 3 OUT_OF_SCOPE [SCCO, NEM, ENVA], 0 INPUT_FAILED, 0 SYSTEM_FAILED; HEI-A excluded explicitly as "
        "INSUFFICIENT_MULTI_CLASS_DATA; distress_snapshot_provenance persisted in meta and manifests)."
    ),
    "authority_ref": "DEC-20261118-050",
}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def snapshot_directory_tree(root_dir: Path) -> Dict[str, str]:
    """Captures relative-POSIX-path -> SHA-256 map for every file in a directory tree."""
    return {
        p.relative_to(root_dir).as_posix(): _sha256_file(p)
        for p in sorted(root_dir.rglob("*"))
        if p.is_file()
    }


def verify_passive_deep_reader_handoff(
    repo_root: Path = FEDERALES_DIR,
    run_id: str = TARGET_RUN_ID,
) -> Dict[str, Any]:
    """Verifies passive src.deep.fast_reader compatibility strictly read-only."""
    abs_root = Path(repo_root).resolve()
    run_dir = abs_root / "data" / "runs" / run_id
    policy_manifest_path = abs_root / "governance" / "fast_211_production_policy_manifest.json"
    registry_path = abs_root / "config" / "deep" / "fast_run_registry.json"

    tree_before = snapshot_directory_tree(run_dir)
    registry_sha_before = _sha256_file(registry_path)

    authority, auth_rep = fr.load_policy_authority(policy_manifest_path, abs_root)
    if authority is None or not auth_rep.ok:
        raise RuntimeError(f"Policy authority failed: {auth_rep.issues}")

    base_registry = fr.load_run_registry(registry_path)

    # 1. Confirm default unregistered registry rejects CANONICAL run fail-closed
    unreg_res = fr.read_fast_run(run_dir, authority=authority, registry=base_registry)
    unreg_blocking_codes = [issue.code for issue in unreg_res.report.blocking]
    if unreg_res.report.ok or "R-CANONICAL-UNREGISTERED" not in unreg_blocking_codes:
        raise RuntimeError(
            f"Expected unregistered canonical rejection R-CANONICAL-UNREGISTERED, got {unreg_blocking_codes}"
        )

    # 2. Extend registry purely in memory
    snippet = (
        SUCCESSOR_CANONICAL_RUN_REGISTRY_SNIPPET
        if run_id == SUCCESSOR_RUN_ID
        else CANONICAL_RUN_REGISTRY_SNIPPET
    )
    temp_entry = fr.RegisteredRun(**snippet)
    temp_registry = base_registry.model_copy(update={"runs": base_registry.runs + (temp_entry,)})

    read_res = fr.read_fast_run(run_dir, authority=authority, registry=temp_registry)
    if not read_res.report.ok or len(read_res.report.blocking) != 0 or read_res.view is None:
        raise RuntimeError(f"read_fast_run failed under temp_registry: {read_res.report.issues}")

    view = read_res.view
    assert view.run_class is RunClass.CANONICAL
    assert view.manifest_kind == "ISOLATION"
    assert view.recon_format == "SIX_BUCKET"
    assert view.data_cutoff.isoformat() == TARGET_CUTOFF
    expected_scored = 74 if run_id == SUCCESSOR_RUN_ID else 73
    expected_buckets = {
        "SCORED": expected_scored,
        "GATE_BLOCKED": 0,
        "OUT_OF_SCOPE": 3,
        "INPUT_FAILED": 0,
        "SYSTEM_FAILED": 0,
        "UNSCORED_ELIGIBLE": 0,
    }
    if dict(view.bucket_counts) != expected_buckets:
        raise RuntimeError(f"Unexpected bucket_counts: {dict(view.bucket_counts)}")

    # 3. Exercise build_fast_layer & in-memory build_deep0 across all 73 SCORED and 3 OUT_OF_SCOPE CIKs
    intake_registry = load_registry(abs_root / "config" / "deep" / "intake_registry.json")
    cuts = Cutoffs(
        financial_cutoff=date(2026, 10, 8),
        filings_cutoff=date(2026, 10, 8),
        market_cutoff=date(2026, 10, 8),
        price_date=date(2026, 10, 8),
    )
    now_utc = datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc)

    scored_ciks = [c for c in view.ciks if view.bucket_by_cik[c] == "SCORED"]
    oos_ciks = [c for c in view.ciks if view.bucket_by_cik[c] == "OUT_OF_SCOPE"]

    deep0_warnings: set[str] = set()
    deep0_verdicts: set[str] = set()
    component_counts: set[int] = set()

    for cik in scored_ciks:
        rec = view.records[cik]
        layer, layer_rep = fr.build_fast_layer(view, cik)
        if not layer_rep.ok or layer is None or layer.result_status != "SCORED":
            raise RuntimeError(f"build_fast_layer failed for SCORED CIK {cik}: {layer_rep.issues}")
        if layer.score_primary != rec["score_primary"]:
            raise RuntimeError(f"score_primary mismatch for {cik}: {layer.score_primary} != {rec['score_primary']}")
        component_counts.add(len(layer.components))

        ident = EntityIdentity(
            cik=cik,
            legal_name=rec["legal_entity_name"],
            securities=(Security(ticker=rec["canonical_ticker"]),),
            reference_ticker=rec["canonical_ticker"],
        )
        pkg, pkg_rep = fr.build_deep0(
            view,
            cik,
            artifact_id=f"h8c-deep0-{cik}",
            generated_at=now_utc,
            cutoffs=cuts,
            identity=ident,
            registry=intake_registry,
            authority=authority,
            verified_at=now_utc,
            synthetic=False,
        )
        if not pkg_rep.ok or pkg is None:
            raise RuntimeError(f"build_deep0 failed for SCORED CIK {cik}: {pkg_rep.issues}")
        deep0_warnings.update(issue.code for issue in pkg_rep.warnings)
        deep0_verdicts.add(evaluate_eligibility(pkg, intake_registry).verdict.value)

    oos_rejection_codes: Dict[str, List[str]] = {}
    for cik in oos_ciks:
        layer, layer_rep = fr.build_fast_layer(view, cik)
        codes = layer_rep.codes()
        if layer is not None or layer_rep.ok or codes != ["R-ENTITY-NOT-SCORED"]:
            raise RuntimeError(f"Expected R-ENTITY-NOT-SCORED for OUT_OF_SCOPE {cik}, got {codes}")
        oos_rejection_codes[cik] = codes

    tree_after = snapshot_directory_tree(run_dir)
    registry_sha_after = _sha256_file(registry_path)
    tree_unchanged = tree_before == tree_after
    registry_unchanged = registry_sha_before == registry_sha_after
    if not tree_unchanged:
        raise RuntimeError("INVARIANT_VIOLATION: Canonical run directory tree changed during passive read!")
    if not registry_unchanged:
        raise RuntimeError("INVARIANT_VIOLATION: config/deep/fast_run_registry.json changed during passive read!")

    return {
        "policy_authority_ok": auth_rep.ok,
        "policy_version": authority.policy_version,
        "policy_payload_hash": authority.policy_payload_hash,
        "policy_authority_warnings": [i.code for i in auth_rep.warnings],
        "default_unregistered_rejected": True,
        "default_unregistered_blocking_codes": unreg_blocking_codes,
        "temp_registry_read_ok": read_res.report.ok,
        "temp_registry_blocking_count": len(read_res.report.blocking),
        "temp_registry_warnings": [i.code for i in read_res.report.warnings],
        "run_class": view.run_class.value,
        "manifest_kind": view.manifest_kind,
        "recon_format": view.recon_format,
        "data_cutoff": view.data_cutoff.isoformat(),
        "bucket_counts": dict(view.bucket_counts),
        "build_fast_layer_scored_passed_count": len(scored_ciks),
        "build_fast_layer_component_counts": sorted(component_counts),
        "build_fast_layer_oos_rejected": oos_rejection_codes,
        "build_deep0_scored_passed_count": len(scored_ciks),
        "build_deep0_warning_codes": sorted(deep0_warnings),
        "build_deep0_eligibility_verdicts": sorted(deep0_verdicts),
        "run_directory_file_count": len(tree_before),
        "tree_unchanged": tree_unchanged,
        "fast_run_registry_sha256": registry_sha_after,
        "fast_run_registry_unchanged": registry_unchanged,
    }


def build_h8_reconciliation_payload(repo_root: Path = FEDERALES_DIR) -> Dict[str, Any]:
    """Builds the complete WP-H8C reconciliation payload from on-disk artifacts."""
    abs_root = Path(repo_root).resolve()
    run_dir = abs_root / "data" / "runs" / TARGET_RUN_ID

    passive_proof = verify_passive_deep_reader_handoff(abs_root)

    rt_manifest = RuntimeManifestBuilder(abs_root).build_full_runtime_manifest()
    rt_integrity = RuntimeManifestBuilder(abs_root).verify_runtime_manifest_integrity(rt_manifest)

    run_manifest = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    exec_manifest = json.loads((run_dir / "screen_and_score_execution_manifest.json").read_text(encoding="utf-8"))
    reconciliation = json.loads((run_dir / "screen_and_score_population_reconciliation.json").read_text(encoding="utf-8"))
    company_scores = json.loads((run_dir / "company_scores.json").read_text(encoding="utf-8"))
    h8a_gate = json.loads(
        (abs_root / "governance" / "h8a_zero_overrides_and_pre_execution_gate.json").read_text(encoding="utf-8")
    )

    h67_by_cik = {
        e["cik"]: e
        for e in h8a_gate["funnel_and_population"]["fast_211_terminal_reconciliation"]["entities_table"]
    }
    h76_by_cik = {r["cik"]: r for r in company_scores["scores"]}

    overlap_ciks = sorted(set(h67_by_cik) & set(h76_by_cik))
    added_ciks = sorted(set(h76_by_cik) - set(h67_by_cik))
    removed_ciks = sorted(set(h67_by_cik) - set(h76_by_cik))

    overlap_status_diffs = []
    overlap_score_diffs = []
    for c in overlap_ciks:
        old_r = h67_by_cik[c]
        new_r = h76_by_cik[c]
        if old_r["result_status"] != new_r["result_status"]:
            overlap_status_diffs.append({
                "cik": c,
                "canonical_ticker": new_r["canonical_ticker"],
                "historical_status": old_r["result_status"],
                "canonical_2026_10_08_status": new_r["result_status"],
            })
        if old_r["score_primary"] != new_r["score_primary"]:
            overlap_score_diffs.append({
                "cik": c,
                "canonical_ticker": new_r["canonical_ticker"],
                "legal_entity_name": new_r["legal_entity_name"],
                "historical_score_2026_09_08": old_r["score_primary"],
                "canonical_score_2026_10_08": new_r["score_primary"],
                "historical_tier": old_r["coverage_tier"],
                "canonical_tier": new_r["coverage_tier"],
                "explanation": (
                    "FY2026 Form 10-K (period end 2026-07-31, Revenues 1,475,363,000) filed on 2026-09-11 "
                    "(after 2026-09-08 baseline cutoff and <= 2026-10-08 canonical cutoff)."
                    if c == "0001528396"
                    else "Point-in-time cutoff delta."
                ),
            })

    added_entities = [
        {
            "cik": c,
            "canonical_ticker": h76_by_cik[c]["canonical_ticker"],
            "legal_entity_name": h76_by_cik[c]["legal_entity_name"],
            "population_bucket": h76_by_cik[c]["population_bucket"],
            "result_status": h76_by_cik[c]["result_status"],
            "score_primary": h76_by_cik[c]["score_primary"],
            "coverage_tier": h76_by_cik[c]["coverage_tier"],
            "blocking_reason": h76_by_cik[c].get("blocking_reason"),
        }
        for c in added_ciks
    ]

    removed_delta_details = {
        r["cik"]: r
        for r in h8a_gate["funnel_and_population"]["stage1_2026_10_08_delta_vs_67"]["removed_entities"]
    }
    removed_entities = [
        {
            "cik": c,
            "canonical_ticker": h67_by_cik[c]["canonical_ticker"],
            "legal_entity_name": h67_by_cik[c]["legal_entity_name"],
            "historical_population_bucket": h67_by_cik[c]["population_bucket"],
            "historical_result_status": h67_by_cik[c]["result_status"],
            "historical_score_primary": h67_by_cik[c]["score_primary"],
            "stage1_2026_10_08_exclusion_cause": (
                "Offline single-class SEC shares absent for HEI-A yielding Market Cap < $3.6B "
                f"(offline_reasons_failed={removed_delta_details[c].get('offline_reasons_failed', [])}; "
                "historically INSUFFICIENT_MULTI_CLASS_DATA -> BLOCKED_INPUT_FAILED)."
                if c == "0000046619"
                else (
                    "Revenues XBRL unit conflict {'AFN': 1, 'USD': 73} in companyfacts.zip at 2026-10-08 "
                    "causing revenue_growth_yoy=None / fcf_margin=None in calculate_edgar_metrics."
                    if c == "0001280452"
                    else str(removed_delta_details.get(c, {}))
                )
            ),
        }
        for c in removed_ciks
    ]

    market_probe = h8a_gate["offline_market_data_gap_probe"]
    market_manifest = h8a_gate["funnel_and_population"]["market_data_2026_10_08_manifest"]

    return {
        "artifact_id": "h8_canonical_execution_and_deep_handoff_reconciliation",
        "schema_version": "1.0.0",
        "work_package_id": "WP-H8C",
        "mandate": "DEC-20261115-049",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "commit_lineage": {
            "wp_h8a_commit": "3db024c124548dc2bde7a232776c683e2bb38be6",
            "wp_h8a2_commit": "3733102d89fd53e748b7f42bec1a4c0a49185225",
            "wp_h8b_commit": "c7befd09809bb7aee80a5bda3b4003879c169a85",
            "wp_h8c_commit": "PENDING_FINAL_H8C_COMMIT",
        },
        "runtime_bundle_hashes": {
            "stage1_runtime_hash": rt_manifest["stage1_runtime_hash"],
            "fast_runtime_hash": rt_manifest["fast_runtime_hash"],
            "reporter_runtime_hash": rt_manifest["reporter_runtime_hash"],
            "data_fast_release_hash": rt_manifest["data_fast_release_hash"],
            "environment_lock_sha256": rt_manifest["environment_contract"]["environment_lock_sha256"],
            "bundle_file_counts": {
                b: int(rt_manifest["bundles"][b]["file_count"])
                for b in ("stage1_runtime", "fast_runtime", "reporter_runtime")
            },
            "manifest_integrity_verified": bool(rt_integrity.get("verified")),
        },
        "canonical_run_summary": {
            "run_id": TARGET_RUN_ID,
            "run_dir": f"data/runs/{TARGET_RUN_ID}",
            "run_class": run_manifest["run_class"],
            "data_cutoff": run_manifest["data_cutoff"],
            "max_effective_input_date": run_manifest["max_effective_input_date"],
            "market_snapshot_effective_cutoff": run_manifest["market_snapshot_effective_cutoff"],
            "policy_version": run_manifest["policy_version"],
            "policy_payload_hash": run_manifest["input_hashes"]["policy_payload_hash"],
            "primary_weight_set": run_manifest["primary_weight_set"],
            "offline_isolation_enforced": run_manifest["offline_isolation_enforced"],
            "raw_sec_access_during_fast_scoring": run_manifest["raw_sec_access_during_fast_scoring"],
            "execution_classification": exec_manifest["execution_classification"],
            "snapshot_hashes": run_manifest["snapshot_hashes"],
            "distress_snapshot_sha256": run_manifest["input_hashes"]["distress_snapshot_sha256"],
            "sec_documentary_snapshot_sha256": run_manifest["input_hashes"]["sec_documentary_snapshot_sha256"],
            "population_reconciliation": reconciliation["counts"],
            "out_of_scope_ciks": reconciliation["out_of_scope_ciks"],
        },
        "end_to_end_funnel_2026_10_08": {
            "canonical_universe_issuers": 5890,
            "reit_sic_6798_excluded": 0,
            "vr_common_equity_dropped": 0,
            "sec_companyfacts_pre_filter_passed": 5434,
            "sec_companyfacts_pre_filter_excluded_no_xbrl": 456,
            "market_data_snapshot_covered_issuers": market_probe["market_snapshot_covered_ciks_count"],
            "market_data_terminal_status_counts": market_manifest["terminal_market_status_counts"],
            "stage1_fundamental_survivors": 76,
            "fast_211_terminal_buckets": {
                "SCORED": reconciliation["counts"]["scored_count"],
                "OUT_OF_SCOPE": reconciliation["counts"]["out_of_scope_count"],
                "GATE_BLOCKED": reconciliation["counts"]["gate_blocked_count"],
                "INPUT_FAILED": reconciliation["counts"]["input_failed_count"],
                "SYSTEM_FAILED": reconciliation["counts"]["system_failed_count"],
                "UNSCORED_ELIGIBLE": reconciliation["counts"]["unscored_eligible_count"],
            },
        },
        "comparison_vs_67_historical_survivors": {
            "historical_count": len(h67_by_cik),
            "canonical_2026_10_08_count": len(h76_by_cik),
            "intersection_count": len(overlap_ciks),
            "added_count": len(added_ciks),
            "removed_count": len(removed_ciks),
            "overlap_summary": {
                "total_common_entities": len(overlap_ciks),
                "identical_result_status_count": len(overlap_ciks) - len(overlap_status_diffs),
                "status_diffs": overlap_status_diffs,
                "identical_score_count": len(overlap_ciks) - len(overlap_score_diffs),
                "score_diffs_count": len(overlap_score_diffs),
                "score_diffs": overlap_score_diffs,
            },
            "added_entities_11": added_entities,
            "removed_entities_2": removed_entities,
        },
        "passive_deep_reader_verification": passive_proof,
        "claude_deep_registry_handoff_snippet": {
            "target_registry_file": "config/deep/fast_run_registry.json",
            "target_registry_sha256_untouched": passive_proof["fast_run_registry_sha256"],
            "runs_entry_to_insert": CANONICAL_RUN_REGISTRY_SNIPPET,
        },
        "governance_guards": {
            "routing_status": "DISABLED",
            "new_canonical_scoring_run": "NOT_AUTHORIZED",
            "deep_company_execution": "BLOCKED",
            "H9": "NOT_AUTHORIZED",
        },
    }


def build_h8_closure_addendum_payload(repo_root: Path = FEDERALES_DIR) -> Dict[str, Any]:
    """Builds WP-H8D external closure addendum & Run 002 succession reconciliation."""
    abs_root = Path(repo_root).resolve()
    run1_dir = abs_root / "data" / "runs" / TARGET_RUN_ID
    run2_dir = abs_root / "data" / "runs" / SUCCESSOR_RUN_ID

    passive_001 = verify_passive_deep_reader_handoff(abs_root, run_id=TARGET_RUN_ID)
    passive_002 = verify_passive_deep_reader_handoff(abs_root, run_id=SUCCESSOR_RUN_ID)

    rt_manifest = RuntimeManifestBuilder(abs_root).build_full_runtime_manifest()
    rt_integrity = RuntimeManifestBuilder(abs_root).verify_runtime_manifest_integrity(rt_manifest)

    rm1 = json.loads((run1_dir / "run_manifest.json").read_text(encoding="utf-8"))
    rm2 = json.loads((run2_dir / "run_manifest.json").read_text(encoding="utf-8"))
    em2 = json.loads((run2_dir / "screen_and_score_execution_manifest.json").read_text(encoding="utf-8"))
    rec2 = json.loads((run2_dir / "screen_and_score_population_reconciliation.json").read_text(encoding="utf-8"))
    cs1 = json.loads((run1_dir / "company_scores.json").read_text(encoding="utf-8"))
    cs2 = json.loads((run2_dir / "company_scores.json").read_text(encoding="utf-8"))
    h8a_gate = json.loads(
        (abs_root / "governance" / "h8a_zero_overrides_and_pre_execution_gate.json").read_text(encoding="utf-8")
    )
    h8c_doc = json.loads(
        (abs_root / "governance" / "h8_canonical_execution_and_deep_handoff_reconciliation.json").read_text(encoding="utf-8")
    )

    s1_by_cik = {r["cik"]: r for r in cs1["scores"]}
    s2_by_cik = {r["cik"]: r for r in cs2["scores"]}
    common_ciks = sorted(set(s1_by_cik) & set(s2_by_cik))
    added_002_ciks = sorted(set(s2_by_cik) - set(s1_by_cik))
    removed_002_ciks = sorted(set(s1_by_cik) - set(s2_by_cik))

    common_diffs = []
    for c in common_ciks:
        if (
            s1_by_cik[c]["result_status"] != s2_by_cik[c]["result_status"]
            or s1_by_cik[c]["score_primary"] != s2_by_cik[c]["score_primary"]
            or s1_by_cik[c]["coverage_tier"] != s2_by_cik[c]["coverage_tier"]
        ):
            common_diffs.append({"cik": c, "ticker": s2_by_cik[c]["canonical_ticker"]})

    h67_by_cik = {
        e["cik"]: e
        for e in h8a_gate["funnel_and_population"]["fast_211_terminal_reconciliation"]["entities_table"]
    }
    overlap_67 = sorted(set(h67_by_cik) & set(s2_by_cik))
    added_67 = sorted(set(s2_by_cik) - set(h67_by_cik))
    removed_67 = sorted(set(h67_by_cik) - set(s2_by_cik))
    score_diffs_67 = [
        {
            "cik": c,
            "canonical_ticker": s2_by_cik[c]["canonical_ticker"],
            "historical_score_2026_09_08": h67_by_cik[c]["score_primary"],
            "canonical_002_score_2026_10_08": s2_by_cik[c]["score_primary"],
        }
        for c in overlap_67
        if h67_by_cik[c]["score_primary"] != s2_by_cik[c]["score_primary"]
    ]

    delta_info = h8a_gate["funnel_and_population"]["stage1_2026_10_08_delta_vs_67"]

    return {
        "artifact_id": "h8_closure_addendum_and_run_succession_reconciliation",
        "schema_version": "1.0.0",
        "work_package_id": "WP-H8D",
        "mandate": "DEC-20261118-050",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "h8c_external_commit_resolution": {
            "source_artifact": "governance/h8_canonical_execution_and_deep_handoff_reconciliation.json",
            "source_placeholder_value": h8c_doc.get("commit_lineage", {}).get("wp_h8c_commit"),
            "resolved_wp_h8c_commit_sha": "65cb1fea4fe841f5cd6e97a6b0d486db33035d40",
            "commit_lineage": {
                "wp_h8a_commit": "3db024c124548dc2bde7a232776c683e2bb38be6",
                "wp_h8a2_commit": "3733102d89fd53e748b7f42bec1a4c0a49185225",
                "wp_h8b_commit": "c7befd09809bb7aee80a5bda3b4003879c169a85",
                "wp_h8c_commit": "65cb1fea4fe841f5cd6e97a6b0d486db33035d40",
            },
        },
        "superseded_run_001_immutability": {
            "run_id": TARGET_RUN_ID,
            "run_dir": f"data/runs/{TARGET_RUN_ID}",
            "succession_status": "SUPERSEDED_BY_H8_002_IMMUTABLE_ON_DISK",
            "run_directory_file_count": passive_001["run_directory_file_count"],
            "tree_unchanged": passive_001["tree_unchanged"],
            "preserved_pre_h8d_runtime_hashes": {
                k: rm1["input_hashes"][k]
                for k in ("stage1_runtime_hash", "fast_runtime_hash", "reporter_runtime_hash", "data_fast_release_hash")
            },
        },
        "runtime_bundle_hashes": {
            "stage1_runtime_hash": rt_manifest["stage1_runtime_hash"],
            "fast_runtime_hash": rt_manifest["fast_runtime_hash"],
            "reporter_runtime_hash": rt_manifest["reporter_runtime_hash"],
            "data_fast_release_hash": rt_manifest["data_fast_release_hash"],
            "environment_lock_sha256": rt_manifest["environment_contract"]["environment_lock_sha256"],
            "bundle_file_counts": {
                b: int(rt_manifest["bundles"][b]["file_count"])
                for b in ("stage1_runtime", "fast_runtime", "reporter_runtime")
            },
            "manifest_integrity_verified": bool(rt_integrity.get("verified")),
        },
        "canonical_successor_run_002": {
            "run_id": SUCCESSOR_RUN_ID,
            "run_dir": f"data/runs/{SUCCESSOR_RUN_ID}",
            "run_class": rm2["run_class"],
            "data_cutoff": rm2["data_cutoff"],
            "max_effective_input_date": rm2["max_effective_input_date"],
            "market_snapshot_effective_cutoff": rm2["market_snapshot_effective_cutoff"],
            "policy_version": rm2["policy_version"],
            "policy_payload_hash": rm2["input_hashes"]["policy_payload_hash"],
            "primary_weight_set": rm2["primary_weight_set"],
            "offline_isolation_enforced": rm2["offline_isolation_enforced"],
            "raw_sec_access_during_fast_scoring": rm2["raw_sec_access_during_fast_scoring"],
            "snapshot_hashes": rm2["snapshot_hashes"],
            "input_hashes": rm2["input_hashes"],
            "output_hashes": rm2["output_hashes"],
            "distress_snapshot_provenance_run_manifest": rm2.get("distress_snapshot_provenance"),
            "distress_snapshot_provenance_exec_manifest": em2.get("distress_snapshot_provenance"),
            "population_reconciliation": rec2["counts"],
            "out_of_scope_ciks": rec2["out_of_scope_ciks"],
        },
        "reconciliation_002_vs_001": {
            "run_001_selected_count": len(s1_by_cik),
            "run_002_selected_count": len(s2_by_cik),
            "common_entities_count": len(common_ciks),
            "common_entities_zero_diffs": len(common_diffs) == 0,
            "common_diffs": common_diffs,
            "added_in_002": [
                {
                    "cik": c,
                    "canonical_ticker": s2_by_cik[c]["canonical_ticker"],
                    "result_status": s2_by_cik[c]["result_status"],
                    "score_primary": s2_by_cik[c]["score_primary"],
                    "coverage_tier": s2_by_cik[c]["coverage_tier"],
                    "D1": s2_by_cik[c]["D1"],
                    "D2": s2_by_cik[c]["D2"],
                    "D3": s2_by_cik[c]["D3"],
                    "D4": s2_by_cik[c]["D4"],
                }
                for c in added_002_ciks
            ],
            "removed_in_002": removed_002_ciks,
        },
        "reconciliation_002_vs_67_historical": {
            "historical_count": len(h67_by_cik),
            "run_002_count": len(s2_by_cik),
            "intersection_count": len(overlap_67),
            "added_count": len(added_67),
            "removed_count": len(removed_67),
            "added_tickers": sorted(s2_by_cik[c]["canonical_ticker"] for c in added_67),
            "removed_entities": delta_info.get("removed_entities", []),
            "overlap_score_diffs": score_diffs_67,
        },
        "passive_deep_reader_verification_002": passive_002,
        "documented_limitation_and_claude_proposals": {
            "documented_limitation_code": "R-DISTRESS-SNAPSHOT-CUTOFF-ASSUMED",
            "limitation_explanation": (
                "src/deep/fast_reader.py (_distress_ref, lines 841-849) remains unmodified per WP-H8D "
                "prohibition and emits R-DISTRESS-SNAPSHOT-CUTOFF-ASSUMED because it only inspects top-level "
                "fast_input columns and does not yet read distress_snapshot_provenance from precomputed_meta_json "
                "or run_manifest.json / screen_and_score_execution_manifest.json."
            ),
            "claude_fast_run_registry_proposal": {
                "target_file": "config/deep/fast_run_registry.json",
                "target_file_sha256_untouched": passive_002["fast_run_registry_sha256"],
                "recommended_action": "Register SCREEN_AND_SCORE_CANONICAL_20261008_H8_002 as the active CANONICAL entry; keep SCREEN_AND_SCORE_CANONICAL_20261008_H8_001 unregistered/superseded.",
                "runs_entry_to_insert": SUCCESSOR_CANONICAL_RUN_REGISTRY_SNIPPET,
            },
            "claude_fast_reader_contract_proposal": {
                "target_file": "src/deep/fast_reader.py",
                "target_function": "_distress_ref",
                "contract_specification": (
                    "Parse distress_snapshot_provenance from row['precomputed_meta_json'] (falling back to "
                    "view.run_manifest.get('distress_snapshot_provenance') / execution manifest); verify "
                    "effective_cutoff <= view.data_cutoff.isoformat(), post_cutoff_signals_remaining_count == 0, "
                    "and snapshot_raw_file_sha256 == row['distress_snapshot_sha256']; set "
                    "DistressRef.snapshot_cutoff = date.fromisoformat(effective_cutoff); emit "
                    "R-DISTRESS-SNAPSHOT-CUTOFF-ASSUMED only when explicit distress_snapshot_provenance.effective_cutoff is absent."
                ),
            },
        },
        "governance_guards": {
            "routing_status": "DISABLED",
            "new_canonical_scoring_run": "NOT_AUTHORIZED",
            "deep_company_execution": "BLOCKED",
            "H9": "NOT_AUTHORIZED",
            "global_fast_audit": "DEFERRED_UNTIL_AFTER_H9",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify passive src.deep.fast_reader compatibility for WP-H8C/H8D")
    parser.add_argument(
        "--run-id",
        type=str,
        default=TARGET_RUN_ID,
        help=f"Target run ID under data/runs/ (default: {TARGET_RUN_ID}; successor: {SUCCESSOR_RUN_ID})",
    )
    parser.add_argument(
        "--write-reconciliation",
        action="store_true",
        help="Write governance/h8_canonical_execution_and_deep_handoff_reconciliation.json",
    )
    parser.add_argument(
        "--write-addendum",
        action="store_true",
        help="Write governance/h8_closure_addendum_and_run_succession_reconciliation.json",
    )
    args = parser.parse_args()

    if args.write_reconciliation:
        payload = build_h8_reconciliation_payload(FEDERALES_DIR)
        out_path = FEDERALES_DIR / "governance" / "h8_canonical_execution_and_deep_handoff_reconciliation.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
            f.write("\n")
        print(json.dumps(payload["passive_deep_reader_verification"], indent=2))
        return 0

    if args.write_addendum:
        addendum = build_h8_closure_addendum_payload(FEDERALES_DIR)
        out_path = FEDERALES_DIR / "governance" / "h8_closure_addendum_and_run_succession_reconciliation.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(addendum, f, indent=2)
            f.write("\n")
        print(json.dumps(addendum["passive_deep_reader_verification_002"], indent=2))
        return 0

    proof = verify_passive_deep_reader_handoff(FEDERALES_DIR, run_id=args.run_id)
    print(json.dumps(proof, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
