"""Synthetic FAST run directories for the passive-reader tests.

Two layouts are produced: the pre-H3 `LEGACY` execution layout (mirrors a real persisted run) and the
`CURRENT` isolation layout (built from the H3C/H3D/H4C governance contracts; no real example exists).
Companies are fictional and use the reserved synthetic CIK range. Hooks let a test corrupt exactly one
thing; manifest hashes are computed AFTER the hooks, so a corruption shows up only as the intended defect.
"""

import copy
import json
import shutil
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import pyarrow as pa
import pyarrow.parquet as pq

from src.deep.hashing import canonical_sha256, sha256_file

RUN_ID = "FIX_RUN_20261201_001"
POLICY_VERSION = "9.9.9"
POLICY_OBJECT = {"contract_id": "fixture_policy", "policy_version": POLICY_VERSION, "score_weight_distribution": {"x": 1}}
POLICY_HASH = canonical_sha256(POLICY_OBJECT)
BUNDLE_HASH = "b" * 64
SCORED = ["9999990001", "9999990002", "9999990003"]
BLOCKED = ["9999990004"]
ALL = SCORED + BLOCKED
DATA_CUTOFF = "2026-12-01"

Hook = Optional[Callable[[Any], None]]


def write_policy(root: Path, *, status: str = "RATIFIED_PRODUCTION_POLICY") -> Path:
    """Governance manifest + policy file under `root`; returns the manifest path."""
    (root / "config" / "policies").mkdir(parents=True, exist_ok=True)
    (root / "governance").mkdir(parents=True, exist_ok=True)
    (root / "config" / "policies" / "fixture_policy.json").write_text(json.dumps(POLICY_OBJECT), encoding="utf-8")
    manifest = {
        "manifest_id": "fixture_policy_manifest",
        "policy_version": POLICY_VERSION,
        "policy_file": "config/policies/fixture_policy.json",
        "policy_payload_hash": POLICY_HASH,
        "canonical_policy_payload_hash": POLICY_HASH,
        "runtime_bundle_hash": BUNDLE_HASH,
        "canonical_runtime_bundle_hash": BUNDLE_HASH,
        "policy_status": status,
        "authorizations": {"downstream_consumers": {"DEEP_RESEARCH": "BLOCKED"}},
    }
    path = root / "governance" / "fixture_policy_manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return path


def _component(cid: str, status: str, score: Optional[float], weight: float) -> Dict[str, Any]:
    return {
        "component_id": cid,
        "dimension_id": "DIM",
        "component_score": score,
        "overall_weight": weight,
        "status": status,
        "confidence": "HIGH",
        "input_provenance": "PRIMARY_FILING",
    }


def record(cik: str, ticker: str, *, scored: bool = True, run_id: str = RUN_ID) -> Dict[str, Any]:
    base: Dict[str, Any] = {
        "cik": cik,
        "canonical_ticker": ticker,
        "legal_entity_name": f"Fixture {ticker} Corp",
        "run_id": run_id,
        "data_cutoff": DATA_CUTOFF,
        "policy_version": POLICY_VERSION,
        "policy_hash": POLICY_HASH,
        "policy_payload_hash": POLICY_HASH,
        "runtime_bundle_hash": BUNDLE_HASH,
        "profile_applicability_status": "ELIGIBLE_FAST_STANDARD" if scored else "PROFILE_UNRESOLVED",
        "final_gate_status": "ELIGIBLE_FAST_STANDARD" if scored else "PROFILE_UNRESOLVED",
        "result_status": "SCORED" if scored else "PROFILE_UNRESOLVED",
        "score_route": "RUN_DEEP" if scored else "BLOCKED",
        "validated_coverage": 0.8 if scored else 0.0,
        "activation_eligible_coverage": 0.85 if scored else 0.0,
        "applicable_data_denominator": 0.9 if scored else 0.0,
        "activation_eligible_denominator": 0.9 if scored else 0.0,
        "policy_maturity_denominator": 1.0,
        "coverage_tier": "HIGH" if scored else "BLOCKED",
        "input_bundle_hash": (cik[-1] * 64) if scored else "N/A",
        "output_payload_hash": (cik[-2] * 64),
        "score_primary": 71.25 if scored else None,
        "score_sensitivity": 71.25 if scored else None,
        "D1": 80.0 if scored else None,
        "D2": 70.0 if scored else None,
        "D3": 65.0 if scored else None,
        "D4": 60.0 if scored else None,
        "warnings": ["W1"] if scored else [],
    }
    if scored:
        base["detailed_evaluation"] = {
            "dimensions": {
                "DIM": {
                    "metrics": {
                        "operating_margin": _component("operating_margin", "IMPLEMENTED_VALID", 80.0, 0.5),
                        "accounting_and_disclosure_integrity": _component("accounting_and_disclosure_integrity", "IMPLEMENTED_VALID", 90.0, 0.3),
                        "revenue_cagr": _component("revenue_cagr", "IMPLEMENTED_PROVISIONAL", 70.0, 0.2),
                    }
                }
            }
        }
    return base


def default_records(run_id: str = RUN_ID) -> List[Dict[str, Any]]:
    tickers = {"9999990001": "FXA", "9999990002": "FXB", "9999990003": "FXC", "9999990004": "FXD"}
    return [record(c, tickers[c], scored=c in SCORED, run_id=run_id) for c in ALL]


def _write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=1, sort_keys=True), encoding="utf-8")


def _write_parquet(path: Path, rows: List[Dict[str, Any]]) -> None:
    flat = []
    for r in rows:
        flat.append({k: (json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in r.items() if k != "detailed_evaluation"})
    pq.write_table(pa.Table.from_pylist(flat), path)


def _recon_legacy(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    sc = [r["cik"] for r in records if r["result_status"] == "SCORED"]
    bl = [r["cik"] for r in records if r["result_status"] != "SCORED"]
    return {
        "artifact_id": "screen_and_score_population_reconciliation",
        "counts": {"selected_count": len(records), "scored_count": len(sc), "blocked_count": len(bl), "failed_count": 0},
        "completion_invariant_passed": True,
        "scored_ciks": sc,
        "blocked_ciks": bl,
        "failed_ciks": [],
    }


def _recon_six(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    sc = [r["cik"] for r in records if r["result_status"] == "SCORED"]
    oos = [r["cik"] for r in records if r["result_status"] != "SCORED"]
    return {
        "artifact_id": "screen_and_score_population_reconciliation",
        "counts": {
            "selected_count": len(records),
            "scored_count": len(sc),
            "gate_blocked_count": 0,
            "out_of_scope_count": len(oos),
            "input_failed_count": 0,
            "system_failed_count": 0,
            "unscored_eligible_count": 0,
        },
        "invariant_passed": True,
        "scored_ciks": sc,
        "gate_blocked_ciks": [],
        "out_of_scope_ciks": oos,
        "input_failed_ciks": [],
        "system_failed_ciks": [],
        "unscored_eligible_ciks": [],
    }


def fast_input_rows(records: List[Dict[str, Any]], *, coverage: str = "COMPLETE") -> List[Dict[str, Any]]:
    return [
        {
            "cik": r["cik"],
            "ticker": r["canonical_ticker"],
            "distress_evidence_coverage": coverage,
            "distress_gate_result": "NO_BLOCKING_EVIDENCE_FOUND",
            "distress_snapshot_sha256": "d" * 64,
        }
        for r in records
    ]


def write_run(
    runs_dir: Path,
    *,
    layout: str = "legacy",  # "legacy" | "current"
    run_id: str = RUN_ID,
    run_class: Optional[str] = None,  # current layout only: value for the manifest's run_class
    records: Optional[List[Dict[str, Any]]] = None,
    records_hook: Hook = None,  # mutate the list of records before they are written (json AND parquet)
    json_hook: Hook = None,  # mutate company_scores.json payload only
    parquet_hook: Hook = None,  # mutate parquet rows only
    recon_hook: Hook = None,
    manifest_hook: Hook = None,
    fast_input_hook: Hook = None,
    after_hook: Hook = None,  # runs after every hash is recorded (tamper with a file on disk)
    distress_coverage: str = "COMPLETE",
) -> Path:
    run = runs_dir / run_id
    run.mkdir(parents=True)
    recs = copy.deepcopy(records if records is not None else default_records(run_id))
    if records_hook:
        records_hook(recs)

    recon = _recon_legacy(recs) if layout == "legacy" else _recon_six(recs)
    if recon_hook:
        recon_hook(recon)
    scores = {
        "artifact_id": "company_scores_v2_evaluation",
        "population_reconciliation": dict(recon["counts"], invariant_passed=True),
        "scores": copy.deepcopy(recs),
    }
    if json_hook:
        json_hook(scores)
    rows = copy.deepcopy(recs)
    if parquet_hook:
        parquet_hook(rows)

    _write_json(run / "company_scores.json", scores)
    _write_parquet(run / "company_scores.parquet", rows)
    _write_json(run / "screen_and_score_population_reconciliation.json", recon)
    _write_json(run / "screen_and_score_validation_report.json", {"post_conditions": {"rows_match_selected": True, "null_preservation_enforced": True}})

    h = lambda name: sha256_file(run / name)  # noqa: E731
    if layout == "legacy":
        manifest: Dict[str, Any] = {
            "artifact_id": "screen_and_score_execution_manifest",
            "data_cutoff": DATA_CUTOFF,
            "policy_version": POLICY_VERSION,
            "execution_classification": {"execution_type": "CONTROLLED_FIXTURE_SCORING", "cli_certification_fixture_cutoff": DATA_CUTOFF},
            "input_hashes": {"policy_payload_hash": POLICY_HASH, "runtime_bundle_sha256": BUNDLE_HASH},
            "output_hashes": {
                "company_scores_parquet_sha256": h("company_scores.parquet"),
                "company_scores_json_sha256": h("company_scores.json"),
                "population_reconciliation_json_sha256": h("screen_and_score_population_reconciliation.json"),
            },
            "execution_summary": {
                "total_selected": recon["counts"]["selected_count"],
                "total_scored": recon["counts"]["scored_count"],
                "total_blocked": recon["counts"]["blocked_count"],
                "total_failed": 0,
                "status": "SUCCESS",
            },
        }
        name = "screen_and_score_execution_manifest.json"
    else:
        _write_parquet(run / "candidates_enriched.parquet", [{"cik": r["cik"]} for r in recs])
        fi = fast_input_rows(recs, coverage=distress_coverage)
        if fast_input_hook:
            fast_input_hook(fi)
        _write_parquet(run / "fast_input.parquet", fi)
        _write_json(run / "screen_and_score_execution_manifest.json", {"artifact_id": "screen_and_score_execution_manifest", "data_cutoff": DATA_CUTOFF, "policy_version": POLICY_VERSION,
                                                                      "execution_summary": {"status": "SUCCESS"}})
        manifest = {
            "artifact_id": "fast_run_isolation_manifest",
            "manifest_version": "1.0.0",
            "run_id": run_id,
            "data_cutoff": DATA_CUTOFF,
            "policy_version": POLICY_VERSION,
            "offline_isolation_enforced": True,
            "raw_sec_access_during_fast_scoring": False,
            "snapshot_hashes": {"sec_snapshot_sha256": "1" * 64, "universe_snapshot_sha256": "2" * 64, "market_snapshot_sha256": "3" * 64},
            "input_hashes": {
                "candidates_enriched_parquet_sha256": h("candidates_enriched.parquet"),
                "fast_input_parquet_sha256": h("fast_input.parquet"),
            },
            "output_hashes": {
                "company_scores_parquet_sha256": h("company_scores.parquet"),
                "company_scores_json_sha256": h("company_scores.json"),
                "population_reconciliation_sha256": h("screen_and_score_population_reconciliation.json"),
                "screen_and_score_execution_manifest_sha256": h("screen_and_score_execution_manifest.json"),
            },
        }
        if run_class:
            manifest["run_class"] = run_class
        name = "run_manifest.json"
    if manifest_hook:
        manifest_hook(manifest)
    _write_json(run / name, manifest)
    if after_hook:
        after_hook(run)
    return run


def tree_snapshot(path: Path) -> Dict[str, str]:
    return {str(p.relative_to(path)): sha256_file(p) for p in sorted(path.rglob("*")) if p.is_file()}


def copy_run(src: Path, dst: Path) -> Path:
    shutil.copytree(src, dst)
    return dst
