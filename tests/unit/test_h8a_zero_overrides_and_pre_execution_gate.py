"""Unit tests for WP-H8A: D-04 Zero-Overrides AST Audit and H8 Pre-Execution Gate."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.verify_wp_delivery import scan_python_ast_invariants
from src.stage1.h8_pre_execution_gate import (
    EXPECTED_BUNDLE_HASHES,
    audit_runtime_bundles_zero_overrides,
    evaluate_h8_pre_execution_gate,
    reconcile_runtime_hashes_and_policy_authority,
    reconstruct_on_disk_funnel_and_population,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
EXPECTED_BUNDLE_FILE_COUNTS = {
    "stage1_runtime": 24,
    "fast_runtime": 42,
    "reporter_runtime": 7,
}


def test_d04_zero_overrides_ast_and_runtime_bundles() -> None:
    """D-04 static AST audit verifies 0 production company-specific overrides across runtime bundles."""
    audit = audit_runtime_bundles_zero_overrides(REPO_ROOT)

    assert audit["d04_invariant_passed"] is True
    assert audit["production_overrides_count"] == 0
    assert audit["ast_violations_count"] == 0
    assert audit["ast_violations"] == []
    assert audit["bundles_file_counts"] == EXPECTED_BUNDLE_FILE_COUNTS
    assert audit["unique_bundle_files_count"] == 60
    assert audit["unique_bundle_py_files_count"] == 53
    assert audit["unique_bundle_non_py_files_count"] == 7
    assert audit["ast_scanned_py_files_count"] == 54
    assert "src/stage1/h8_pre_execution_gate.py" in audit["ast_scanned_py_files"]

    # Direct check via delivery verifier AST scanner
    assert scan_python_ast_invariants("src/stage1/h8_pre_execution_gate.py") == []

    metadata_by_path = {item["path"]: item for item in audit["declarative_metadata_checks"]}
    assert metadata_by_path["config/auditor_tier_dictionary.json"]["exists_on_disk"] is False
    assert metadata_by_path["src/reporting/status_display_dictionary.json"]["is_production_company_rule"] is False
    assert metadata_by_path["config/policies/fast_scoring_v2_1_1.json"]["is_production_company_rule"] is False


def test_four_runtime_hashes_invariant_and_policy_authority() -> None:
    """All 4 H7 runtime bundle hashes remain invariant and FAST 2.1.1 policy authority reconciles."""
    result = reconcile_runtime_hashes_and_policy_authority(REPO_ROOT)

    assert result["hashes_match_ratified_h7_closure"] is True
    assert result["manifest_integrity_verified"] is True
    assert result["runtime_hashes"] == EXPECTED_BUNDLE_HASHES
    assert result["bundle_file_counts"] == EXPECTED_BUNDLE_FILE_COUNTS

    policy = result["policy_authority"]
    assert policy["authoritative_policy_file"] == "config/policies/fast_scoring_v2_1_1.json"
    assert policy["authoritative_policy_exists"] is True
    assert (
        policy["canonical_json_sha256"]
        == "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5"
    )
    assert policy["legacy_misnamed_policy_exists"] is False
    assert policy["policy_authority_verified"] is True

    hh = result["hash_evolution_history"]
    assert hh["unpersisted_preflight_hash"]["present_in_git_history"] is False
    by_rev = {row["commit"]: row["data_fast_release_hash"] for row in hh["git_commit_history"]}
    assert by_rev["06d1d39"] == "153c9e0bd0328d1da8ed193c3f5d4fd5e95610da5e8d6a5f747956487a4235b4"
    assert by_rev["cba197b"] == "011af56f7395931ea1645d1db505c0ecb168d9509ed77190907b1cef4aab5cb5"
    assert by_rev["60e270f"] == "f059b4f41daea15629288265738875fefc725597b6a15800f647506a81bd6bdc"
    assert by_rev["65432ed"] == "f059b4f41daea15629288265738875fefc725597b6a15800f647506a81bd6bdc"


def test_on_disk_funnel_and_67_survivor_terminal_reconciliation() -> None:
    """On-disk universe, market snapshot, 67 survivors, and FAST 2.1.1 terminal split reconcile 100%."""
    funnel = reconstruct_on_disk_funnel_and_population(
        REPO_ROOT,
        expected_absent_ciks=["0000908937"],
    )

    uf = funnel["universe_funnel"]
    snaps = {s["data_cutoff"]: s for s in uf["snapshots"]}
    assert snaps["2026-09-08"]["canonical_issuers_count"] == 5887
    assert snaps["2026-09-08"]["rebuilt_non_persisted_count"] == 5874
    assert snaps["2026-09-08"]["second_pass_rebuilt_delta"] == -13
    assert len(snaps["2026-09-08"]["second_pass_dropped_symbols"]) == 13
    assert all(sym.endswith("VR") for sym in snaps["2026-09-08"]["second_pass_dropped_symbols"])
    assert snaps["2026-09-08"]["total_raw_securities"] == 7658
    assert snaps["2026-09-08"]["excluded_derivatives_count"] == 164
    assert snaps["2026-09-08"]["issuers_present_in_companyfacts_zip"] == 5727

    assert snaps["2026-10-08"]["canonical_issuers_count"] == 5890
    assert snaps["2026-10-08"]["rebuilt_non_persisted_count"] == 5877
    assert snaps["2026-10-08"]["second_pass_rebuilt_delta"] == -13
    assert len(snaps["2026-10-08"]["second_pass_dropped_symbols"]) == 13
    assert all(sym.endswith("VR") for sym in snaps["2026-10-08"]["second_pass_dropped_symbols"])
    assert snaps["2026-10-08"]["total_raw_securities"] == 7663
    assert snaps["2026-10-08"]["excluded_derivatives_count"] == 161
    assert snaps["2026-10-08"]["issuers_present_in_companyfacts_zip"] == 5729

    assert uf["excluded_by_sic_csv_rows"] == 41
    assert uf["companyfacts_zip_total_entries"] == 20501
    assert uf["cik_quarantine_exists_on_disk"] is False
    assert uf["quarantined_ciks_count"] == 0
    assert uf["narrative_5401_exists_in_any_universe_snapshot"] is False
    assert uf["narrative_5401_exists_in_adapter_recovery_doc"] is False
    assert uf["narrative_5401_present_in_git_history"] is False
    assert uf["narrative_5401_classification"] == "REPORTING_ERROR_ONLY"

    assert funnel["market_data_unique_ciks_total"] == 23
    for ms in funnel["market_data_snapshots"]:
        assert ms["raw_file_sha256"] == "3767c12bd3854d1094109817a12e16f56f86380a0ae115f9ca4fe0ebccc60024"
        assert ms["unique_entities_count"] == 23
        assert ms["data_cutoff"] == "2026-09-08"

    surv = funnel["stage1_persisted_survivors"]
    assert surv["outputs_candidates_mid_large_rows"] == 67
    assert surv["fixture_reference_rows"] == 67
    assert surv["cik_sets_identical"] is True

    term = funnel["fast_211_terminal_reconciliation"]
    assert term["primary_stage1_source_parquet"] == "outputs/candidates_mid-large.parquet"
    assert (
        term["primary_stage1_source_sha256"]
        == "ae9b2ecb8b4ffe18b2222e2826d752d782991a1a22bb35879ea79a1a8dfd34d1"
    )
    assert term["used_fixture_for_primary_reconciliation"] is False
    assert term["operational_sec_inputs_used"] == [
        "data/sec_edgar/companyfacts.zip",
        "data/sec_edgar/sic_cache.json",
        "data/sec_edgar/sec_documentary_evidence_snapshot_v1.json",
        "data/sec_edgar/distress_evidence_snapshot_v2.json",
    ]
    assert term["fixture_cross_check_parity"]["parity_verified"] is True
    assert term["fixture_cross_check_parity"]["status_mismatches_count"] == 0
    assert term["fixture_cross_check_parity"]["score_diffs_count"] == 0
    assert term["selected_count"] == 67
    assert term["scored_count"] == 64
    assert term["out_of_scope_count"] == 2
    assert term["input_failed_count"] == 1
    assert term["gate_blocked_count"] == 0
    assert term["system_failed_count"] == 0
    assert term["unscored_eligible_count"] == 0
    assert term["population_reconciled"] is True
    assert len(term["entities_table"]) == 67

    non_scored = {row["cik"]: row for row in term["non_scored_entities"]}
    assert set(non_scored.keys()) == {"0000046619", "0001164727", "0001529864"}
    assert non_scored["0001529864"]["canonical_ticker"] == "ENVA"
    assert non_scored["0001529864"]["result_status"] == "OUT_OF_SCOPE_COMMERCIAL_BANK"
    assert non_scored["0001164727"]["canonical_ticker"] == "NEM"
    assert non_scored["0001164727"]["result_status"] == "BLOCKED_UNSUPPORTED_PROFILE"
    assert non_scored["0000046619"]["canonical_ticker"] == "HEI-A"
    assert non_scored["0000046619"]["result_status"] == "BLOCKED_INPUT_FAILED"

    absent = term["expected_absent_cik_checks"]["0000908937"]
    assert absent["present_in_outputs_candidates_mid_large"] is False
    assert absent["present_in_fast_input_67_survivors"] is False

    deep_compat = funnel["deep_reader_compatibility"]
    assert deep_compat["authority_ok"] is True
    assert deep_compat["read_fast_run_ok"] is True
    assert deep_compat["blocking_issues_count"] == 0


def test_h8a_fail_closed_gate_and_persisted_artifact_parity() -> None:
    """WP-H8A holds fail-closed before WP-H8B and matches persisted canonical JSON artifact."""
    live = evaluate_h8_pre_execution_gate(
        REPO_ROOT,
        expected_absent_ciks=["0000908937"],
    )

    artifact_path = REPO_ROOT / "governance" / "h8a_zero_overrides_and_pre_execution_gate.json"
    assert artifact_path.exists()
    persisted = json.loads(artifact_path.read_text(encoding="utf-8"))

    for report in (live, persisted):
        assert report["work_package_id"] == "WP-H8A"
        assert report["mandate"] == "DEC-20261114-048"
        assert report["target_run_id"] == "SCREEN_AND_SCORE_CANONICAL_20260327_H8_001"
        assert report["target_cutoff"] == "2026-03-27"
        assert report["target_run_exists_on_disk"] is False
        assert report["gate_passed"] is False
        assert report["wp_h8b_authorized_to_open"] is False
        assert report["gate_verdict"] == "HOLD_FAIL_CLOSED_BEFORE_WP_H8B"
        assert report["blocker_codes"] == [
            "CUTOFF_INCOMPATIBILITY_WITH_2026_03_27",
            "STAGE1_FULL_UNIVERSE_OFFLINE_MARKET_DATA_GAP",
        ]

        sc = report["stopping_conditions"]
        assert sc["population_reconciled"] is True
        assert sc["all_inputs_within_cutoff"] is False
        assert sc["policy_unchanged"] is True
        assert sc["zero_open_incidents"] is True
        assert sc["target_run_does_not_exist"] is True
        assert sc["offline_execution_without_network"] is False
        assert sc["zero_unexplained_drift"] is True
        assert sc["deep_reader_compatible_without_modification"] is True

        probe = report["offline_market_data_gap_probe"]
        assert probe["canonical_universe_issuers_count"] == 5890
        assert probe["market_snapshot_covered_ciks_count"] == 23
        assert probe["uncovered_issuers_count"] == 5867
        assert probe["offline_probe_triggered_isolation_error"] is True
        assert probe["full_universe_stage1_offline_possible"] is False
        assert probe["stage2_fast_offline_from_67_survivors_possible"] is True

    # Ensure no target run directory or extra universe snapshot leaked
    assert not (REPO_ROOT / "data" / "runs" / "SCREEN_AND_SCORE_CANONICAL_20260327_H8_001").exists()


def test_director_decisions_and_current_state_h8a_governance() -> None:
    """Governance JSONL has zero blank lines, ends on DEC-20261114-048, and current_state matches."""
    jsonl_lines = (REPO_ROOT / "governance" / "director_decisions.jsonl").read_text(encoding="utf-8").splitlines()
    assert jsonl_lines, "director_decisions.jsonl must not be empty"
    parsed = []
    for idx, line in enumerate(jsonl_lines, 1):
        assert line.strip(), f"Blank line found at line {idx} in director_decisions.jsonl"
        parsed.append(json.loads(line))

    latest = parsed[-1]
    assert latest["decision_id"] == "DEC-20261114-048"
    assert latest["status"] == "ACTIVE"
    assert latest["supersedes"] == "DEC-20261114-047"
    assert latest["project_phase"] == "H7_FINAL_ACCEPTANCE_AND_H8_PRE_EXECUTION_GATE"

    cs = json.loads((REPO_ROOT / "governance" / "current_state.json").read_text(encoding="utf-8"))
    coord = cs["consolidation_and_deep_coordination"]
    assert coord["mandate"] == "DEC-20261114-048"
    assert coord["active_phase"] == "H7_CLOSED_H8_PRE_EXECUTION_VERIFICATION"
    assert coord["H7"] == "ACCEPTED_AND_CLOSED"
    assert coord["master_plan_h0_h8"]["phase_statuses"]["H7"] == "ACCEPTED_AND_CLOSED"
    assert coord["H8"] == "WP_H8A_COMPLETED_HOLD_BEFORE_WP_H8B_CUTOFF_AND_OFFLINE_MARKET_DATA_BLOCKERS"
    assert (
        coord["master_plan_h0_h8"]["phase_statuses"]["H8"]
        == "WP_H8A_PRE_EXECUTION_GATE_BLOCKED_PENDING_DIRECTOR_DECISION"
    )
    assert (
        coord["canonical_artifacts"]["h8a_zero_overrides_and_pre_execution_gate"]
        == "governance/h8a_zero_overrides_and_pre_execution_gate.json"
    )
    assert coord["wp_h8a_pre_execution_gate"]["gate_passed"] is False
    assert coord["wp_h8a_pre_execution_gate"]["wp_h8b_authorized_to_open"] is False
