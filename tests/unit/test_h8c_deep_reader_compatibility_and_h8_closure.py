"""Verification tests for WP-H8C: Passive DEEP Reader Compatibility & Full H8 Closure."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from scripts.verify_h8c_deep_reader_handoff import (
    CANONICAL_RUN_REGISTRY_SNIPPET,
    TARGET_RUN_ID,
    build_h8_reconciliation_payload,
    snapshot_directory_tree,
    verify_passive_deep_reader_handoff,
)
from scripts.verify_wp_delivery import scan_python_ast_invariants
from src.engine.runtime_manifest_builder import RuntimeManifestBuilder

REPO_ROOT = Path(__file__).resolve().parents[2]
RUN_DIR = REPO_ROOT / "data" / "runs" / TARGET_RUN_ID


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def test_h8c_passive_deep_reader_compatibility_zero_mutations() -> None:
    """src.deep.fast_reader reads SCREEN_AND_SCORE_CANONICAL_20261008_H8_001 passively with 0 mutations."""
    proof = verify_passive_deep_reader_handoff(REPO_ROOT)

    assert proof["policy_authority_ok"] is True
    assert proof["policy_version"] == "2.1.1"
    assert proof["policy_payload_hash"] == "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5"
    assert proof["default_unregistered_rejected"] is True
    assert "R-CANONICAL-UNREGISTERED" in proof["default_unregistered_blocking_codes"]

    assert proof["temp_registry_read_ok"] is True
    assert proof["temp_registry_blocking_count"] == 0
    assert proof["run_class"] == "CANONICAL"
    assert proof["manifest_kind"] == "ISOLATION"
    assert proof["recon_format"] == "SIX_BUCKET"
    assert proof["data_cutoff"] == "2026-10-08"
    assert proof["bucket_counts"] == {
        "SCORED": 73,
        "GATE_BLOCKED": 0,
        "OUT_OF_SCOPE": 3,
        "INPUT_FAILED": 0,
        "SYSTEM_FAILED": 0,
        "UNSCORED_ELIGIBLE": 0,
    }
    assert proof["build_fast_layer_scored_passed_count"] == 73
    assert proof["build_fast_layer_component_counts"] == [17]
    assert proof["build_fast_layer_oos_rejected"] == {
        "0001001838": ["R-ENTITY-NOT-SCORED"],
        "0001164727": ["R-ENTITY-NOT-SCORED"],
        "0001529864": ["R-ENTITY-NOT-SCORED"],
    }
    assert proof["build_deep0_scored_passed_count"] == 73
    assert proof["build_deep0_warning_codes"] == ["R-DISTRESS-SNAPSHOT-CUTOFF-ASSUMED"]
    assert proof["build_deep0_eligibility_verdicts"] == ["ELIGIBLE_WITH_LIMITATIONS"]
    assert proof["tree_unchanged"] is True
    assert proof["fast_run_registry_unchanged"] is True

    # Ensure config/deep, src/deep, tests/deep, docs/deep, and data/runs remain clean in git
    if (REPO_ROOT / ".git").exists():
        deep_dirty = subprocess.check_output(
            ["git", "status", "--porcelain", "src/deep", "config/deep", "tests/deep", "docs/deep", "data/runs"],
            cwd=str(REPO_ROOT),
            text=True,
        ).strip()
        assert deep_dirty == ""


def test_h8c_reconciliation_artifact_and_entity_deltas() -> None:
    """Reconciliation JSON matches live disk artifacts across funnel, 65 overlap, +11, -2, and handoff snippet."""
    recon_path = REPO_ROOT / "governance" / "h8_canonical_execution_and_deep_handoff_reconciliation.json"
    assert recon_path.is_file()
    persisted = json.loads(recon_path.read_text(encoding="utf-8"))
    live = build_h8_reconciliation_payload(REPO_ROOT)

    assert persisted["work_package_id"] == "WP-H8C"
    assert persisted["mandate"] == "DEC-20261115-049"
    assert persisted["commit_lineage"]["wp_h8a_commit"] == "3db024c124548dc2bde7a232776c683e2bb38be6"
    assert persisted["commit_lineage"]["wp_h8a2_commit"] == "3733102d89fd53e748b7f42bec1a4c0a49185225"
    assert persisted["commit_lineage"]["wp_h8b_commit"] == "c7befd09809bb7aee80a5bda3b4003879c169a85"

    rt_live = RuntimeManifestBuilder(REPO_ROOT).build_full_runtime_manifest()
    h7_recon = json.loads(
        (REPO_ROOT / "governance" / "h7_runtime_metadata_and_immutability_reconciliation.json").read_text(
            encoding="utf-8"
        )
    )
    pre_h8d_bundles = h7_recon["pre_h8d_closure_runtime_bundles"]
    for key in ("stage1_runtime_hash", "fast_runtime_hash", "reporter_runtime_hash", "data_fast_release_hash"):
        assert persisted["runtime_bundle_hashes"][key] == pre_h8d_bundles[key]
        assert live["runtime_bundle_hashes"][key] == rt_live[key]

    funnel = persisted["end_to_end_funnel_2026_10_08"]
    assert funnel["canonical_universe_issuers"] == 5890
    assert funnel["vr_common_equity_dropped"] == 0
    assert funnel["sec_companyfacts_pre_filter_passed"] == 5434
    assert funnel["market_data_snapshot_covered_issuers"] == 5890
    assert funnel["market_data_terminal_status_counts"] == {
        "AVAILABLE": 5858,
        "NO_PRE_CUTOFF_BARS_BEFORE_2026_10_08": 32,
    }
    assert funnel["stage1_fundamental_survivors"] == 76
    assert funnel["fast_211_terminal_buckets"] == {
        "SCORED": 73,
        "OUT_OF_SCOPE": 3,
        "GATE_BLOCKED": 0,
        "INPUT_FAILED": 0,
        "SYSTEM_FAILED": 0,
        "UNSCORED_ELIGIBLE": 0,
    }

    cmp_67 = persisted["comparison_vs_67_historical_survivors"]
    assert cmp_67["historical_count"] == 67
    assert cmp_67["canonical_2026_10_08_count"] == 76
    assert cmp_67["intersection_count"] == 65
    assert cmp_67["added_count"] == 11
    assert cmp_67["removed_count"] == 2
    assert cmp_67["overlap_summary"]["identical_result_status_count"] == 65
    assert cmp_67["overlap_summary"]["identical_score_count"] == 64
    assert cmp_67["overlap_summary"]["score_diffs_count"] == 1
    assert cmp_67["overlap_summary"]["score_diffs"][0]["canonical_ticker"] == "GWRE"
    assert cmp_67["overlap_summary"]["score_diffs"][0]["historical_score_2026_09_08"] == 59.93
    assert cmp_67["overlap_summary"]["score_diffs"][0]["canonical_score_2026_10_08"] == 68.2

    added_tickers = {e["canonical_ticker"] for e in cmp_67["added_entities_11"]}
    assert added_tickers == {"ARM", "AROC", "BDX", "CRWD", "CSW", "FIS", "NFLX", "NOW", "POWL", "SCCO", "TEL"}
    removed_tickers = {e["canonical_ticker"] for e in cmp_67["removed_entities_2"]}
    assert removed_tickers == {"HEI-A", "MPWR"}

    snippet = persisted["claude_deep_registry_handoff_snippet"]
    reg_path = REPO_ROOT / snippet["target_registry_file"]
    assert snippet["target_registry_sha256_untouched"] == _sha256(reg_path)
    assert snippet["runs_entry_to_insert"] == CANONICAL_RUN_REGISTRY_SNIPPET
    reg_json = json.loads(reg_path.read_text(encoding="utf-8"))
    assert all(r["run_id"] != TARGET_RUN_ID for r in reg_json["runs"])


def test_h8c_current_state_governance_and_ast_guards() -> None:
    """current_state.json closes H8 execution pending acceptance without unlocking routing, DEEP, or H9."""
    cs = json.loads((REPO_ROOT / "governance" / "current_state.json").read_text(encoding="utf-8"))
    coord = cs["consolidation_and_deep_coordination"]

    assert coord["mandate"] == "DEC-20261118-050"
    assert coord["active_phase"] == "H7_CLOSED_H8_PRE_EXECUTION_VERIFICATION"
    assert coord["H7"] == "ACCEPTED_AND_CLOSED"
    assert coord["H8"] in {
        "WP_H8D_IMPLEMENTED_PENDING_DIRECTOR_ACCEPTANCE",
        "ACCEPTED_AND_CLOSED",
    }
    assert coord["H9"] in {
        "NOT_AUTHORIZED",
        "IMPLEMENTED_PENDING_FINAL_GLOBAL_FAST_AUDIT",
    }
    assert coord["master_plan_h0_h8"]["phase_statuses"]["H7"] == "ACCEPTED_AND_CLOSED"
    assert coord["master_plan_h0_h8"]["phase_statuses"]["H8"] in {
        "IMPLEMENTED_PENDING_DIRECTOR_ACCEPTANCE",
        "ACCEPTED_AND_CLOSED",
    }
    assert coord["routing_status"] == "DISABLED"
    assert coord["new_canonical_scoring_run"] == "NOT_AUTHORIZED"
    assert coord["deep_company_execution"] == "BLOCKED"
    assert (
        coord["canonical_artifacts"]["h8_canonical_execution_and_deep_handoff_reconciliation"]
        == "governance/h8_canonical_execution_and_deep_handoff_reconciliation.json"
    )
    assert (
        coord["canonical_artifacts"]["h8_closure_addendum_and_run_succession_reconciliation"]
        == "governance/h8_closure_addendum_and_run_succession_reconciliation.json"
    )
    handoff = coord["wp_h8c_deep_handoff"]
    assert handoff["passive_reader_verified"] is True
    assert handoff["build_fast_layer_scored_count"] == 73
    assert handoff["build_fast_layer_oos_rejected_count"] == 3
    assert handoff["build_deep0_scored_count"] == 73
    assert handoff["canonical_run_tree_unchanged"] is True

    assert scan_python_ast_invariants("scripts/verify_h8c_deep_reader_handoff.py") == []
    assert len(snapshot_directory_tree(RUN_DIR)) == 90
