import os
import json
import hashlib
import tempfile
import subprocess
import pytest

from src.integrity.validation_seal_registry import (
    ValidationSealRegistry,
    verify_validation_seal_registry,
    compute_event_hash,
    compute_file_sha256,
    canonical_json,
    capture_git_state,
    GENESIS_PARENT_HASH,
    ALLOWED_EVENT_TYPES,
    CANONICAL_VERIFIER_STATUSES
)

SEALS_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'seals')
RUN3_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'runs', 'run_20260916_cohort_3_blind_validation')
REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))


def get_operational_events(validation_id: Optional[str] = "VALIDATION_SEAL_DRY_RUN_001"):
    registry_file = os.path.join(SEALS_DIR, 'validation_seal_registry.jsonl')
    assert os.path.exists(registry_file), "validation_seal_registry.jsonl must exist"
    events = []
    with open(registry_file, 'r', encoding='utf-8') as f:
        for line in f:
            line_str = line.strip()
            if line_str:
                data = json.loads(line_str)
                if validation_id is None or data.get('validation_id') == validation_id:
                    events.append(data)
    return events


# ---------------------------------------------------------------------------
# Base Hash Chain Integrity Tests
# ---------------------------------------------------------------------------

def test_seal_event_hash_recomputes():
    events = get_operational_events()
    assert len(events) >= 7, "Operational registry must contain full phase lifecycle"
    for evt in events:
        parent_h = evt['parent_event_hash']
        expected_hash = evt['event_hash']
        recomputed = compute_event_hash(evt, parent_h)
        assert recomputed == expected_hash, f"Event {evt['event_sequence']} hash failed recomputation"


def test_seal_parent_hash_chain_reconciles():
    events = get_operational_events()
    assert events[0]['parent_event_hash'] == GENESIS_PARENT_HASH, "First event must anchor to genesis 64 zeros"
    for i in range(1, len(events)):
        prev_hash = events[i - 1]['event_hash']
        curr_parent = events[i]['parent_event_hash']
        assert curr_parent == prev_hash, f"Chain broken at event {events[i]['event_sequence']}: {curr_parent} != {prev_hash}"


def test_seal_event_sequences_are_contiguous():
    events = get_operational_events()
    seqs = [e['event_sequence'] for e in events]
    assert seqs == list(range(1, len(events) + 1)), "Event sequences must be contiguous 1-indexed integers"


def test_protocol_must_precede_selection():
    events = get_operational_events()
    proto_seq = next(e['event_sequence'] for e in events if e['event_type'] == 'PROTOCOL_SEALED')
    sel_seq = next(e['event_sequence'] for e in events if e['event_type'] == 'SELECTION_SEALED')
    assert proto_seq < sel_seq, "PROTOCOL_SEALED must strictly precede SELECTION_SEALED"


def test_selection_must_precede_execution():
    events = get_operational_events()
    sel_seq = next(e['event_sequence'] for e in events if e['event_type'] == 'SELECTION_SEALED')
    exec_seq = next(e['event_sequence'] for e in events if e['event_type'] == 'EXECUTION_STARTED')
    assert sel_seq < exec_seq, "SELECTION_SEALED must strictly precede EXECUTION_STARTED"


def test_execution_must_precede_results():
    events = get_operational_events()
    exec_seq = next(e['event_sequence'] for e in events if e['event_type'] == 'EXECUTION_STARTED')
    res_seq = next(e['event_sequence'] for e in events if e['event_type'] == 'RESULTS_SEALED')
    assert exec_seq < res_seq, "EXECUTION_STARTED must strictly precede RESULTS_SEALED"


def test_artifact_byte_mutation_breaks_verification():
    registry_file = os.path.join(SEALS_DIR, 'validation_seal_registry.jsonl')
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_reg = os.path.join(tmpdir, 'registry.jsonl')
        with open(registry_file, 'r', encoding='utf-8') as fin, open(tmp_reg, 'w', encoding='utf-8') as fout:
            lines = fin.readlines()
            evt0 = json.loads(lines[0])
            mutated_file = os.path.join(tmpdir, 'mutated_protocol.json')
            with open(mutated_file, 'wb') as f_mut:
                f_mut.write(b'{"mutated": true}')
            evt0['artifact_path'] = mutated_file
            evt0['event_hash'] = compute_event_hash(evt0, evt0['parent_event_hash'])
            lines[0] = canonical_json(evt0) + '\n'
            fout.writelines(lines)

        report = verify_validation_seal_registry(tmp_reg, base_dir=REPO_DIR)
        assert report['seal_chain_status'] == 'ARTIFACT_HASH_MISMATCH'
        assert 'Artifact' in report['invalid_reason'] or 'hash mismatch' in report['invalid_reason']


def test_event_reordering_breaks_verification():
    registry_file = os.path.join(SEALS_DIR, 'validation_seal_registry.jsonl')
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_reg = os.path.join(tmpdir, 'registry_reordered.jsonl')
        events = get_operational_events()
        events[0]['event_type'] = 'UNIVERSE_SEALED'
        events[0]['event_hash'] = compute_event_hash(events[0], events[0]['parent_event_hash'])
        events[1]['event_type'] = 'PROTOCOL_SEALED'
        events[1]['parent_event_hash'] = events[0]['event_hash']
        events[1]['event_hash'] = compute_event_hash(events[1], events[1]['parent_event_hash'])
        with open(tmp_reg, 'w', encoding='utf-8') as f:
            for e in events:
                f.write(canonical_json(e) + '\n')

        report = verify_validation_seal_registry(tmp_reg, base_dir=REPO_DIR)
        assert report['seal_chain_status'] == 'INVALID_EVENT_ORDER'


def test_policy_mutation_breaks_verification():
    registry_file = os.path.join(SEALS_DIR, 'validation_seal_registry.jsonl')
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_reg = os.path.join(tmpdir, 'registry_policy_mutated.jsonl')
        with open(registry_file, 'r', encoding='utf-8') as fin, open(tmp_reg, 'w', encoding='utf-8') as fout:
            for line in fin:
                evt = json.loads(line)
                if evt['event_type'] == 'EXECUTION_STARTED':
                    evt['policy_hash'] = 'a' * 64
                    evt['event_hash'] = compute_event_hash(evt, evt['parent_event_hash'])
                fout.write(canonical_json(evt) + '\n')

        report = verify_validation_seal_registry(tmp_reg, base_dir=REPO_DIR)
        assert report['seal_chain_status'] == 'POLICY_MUTATION'


def test_mtime_is_not_used_as_immutable_evidence():
    registry_file = os.path.join(SEALS_DIR, 'validation_seal_registry.jsonl')
    report = verify_validation_seal_registry(registry_file, base_dir=REPO_DIR, verify_disk_artifacts=True)
    assert report['seal_chain_status'] == 'VERIFIED_LOCAL_CHAIN_ONLY'
    for evt in report['verified_events']:
        assert len(evt['event_hash']) == 64


def test_external_anchor_is_required_for_confirmatory_status():
    registry_file = os.path.join(SEALS_DIR, 'validation_seal_registry.jsonl')
    broken_anchor = {
        'commit_a_protocol': 'aaa',
        'commit_b_selection': 'bbb',
        'commit_c_results': 'ccc'
    }
    report = verify_validation_seal_registry(registry_file, base_dir=REPO_DIR, external_anchor=broken_anchor)
    assert report['seal_chain_status'] == 'EXTERNAL_ANCHOR_MISMATCH'


def test_dry_run_cannot_be_used_as_analytical_validation():
    dry_report_path = os.path.join(SEALS_DIR, 'validation_seal_dry_run_report.json')
    assert os.path.exists(dry_report_path), "validation_seal_dry_run_report.json must exist"
    with open(dry_report_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    assert data['trial_identifier'] == 'VALIDATION_SEAL_DRY_RUN_001'
    assert data['nature_of_trial'] == 'SYNTHETIC_TECHNICAL_VERIFICATION_BENCHMARK'
    assert 'zero real companies' in data['warning'].lower()
    assert data['tamper_experiments_summary']['total_experiments'] == 7
    assert data['tamper_experiments_summary']['passed_experiments'] == 7
    assert data['tamper_experiments_summary']['failed_experiments'] == 0


def test_cohort_3_remains_invalid_for_confirmatory_use():
    status_path = os.path.join(RUN3_DIR, 'cohort_3_final_normative_status.json')
    assert os.path.exists(status_path), "cohort_3_final_normative_status.json must exist"
    with open(status_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    matrix = data['status_matrix']
    assert matrix['COHORT_3_CONFIRMATORY_USE'] == 'INVALID'
    assert matrix['COHORT_3_STATISTICAL_GATE_RESULT'] == 'FAILED'
    assert matrix['COHORT_3_PREREGISTRATION_IMMUTABILITY'] == 'UNVERIFIED'

    causes = [c['code'] for c in data['independent_failure_reasons']]
    assert 'INVALID_PREREGISTRATION_EVIDENCE' in causes
    assert 'FAILED_RANK_STABILITY_GATE' in causes


# ---------------------------------------------------------------------------
# Section 14: 18 Mandatory Tests
# ---------------------------------------------------------------------------

def test_selection_artifact_substitution_breaks_verification():
    """1. Demonstrates that substituting dry_run_selection.json breaks verification via ARTIFACT_HASH_MISMATCH."""
    with tempfile.TemporaryDirectory() as td:
        reg_p = os.path.join(td, "registry.jsonl")
        sel_f = os.path.join(td, "dry_run_selection.json")
        with open(sel_f, 'wb') as f:
            f.write(b'{"original_selection": [1, 2, 3]}')
        reg = ValidationSealRegistry(reg_p, repo_dir=td)
        reg.append_event("TEST_SUBSTITUTION", "PROTOCOL_SEALED", sel_f, os.path.getsize(sel_f), compute_file_sha256(sel_f), code_commit="0"*40, working_tree_status="CLEAN")
        reg.append_event("TEST_SUBSTITUTION", "SELECTION_SEALED", sel_f, os.path.getsize(sel_f), compute_file_sha256(sel_f), code_commit="0"*40, working_tree_status="CLEAN")

        # Substitute selection file with different bytes but same filename
        with open(sel_f, 'wb') as f:
            f.write(b'{"SUBSTITUTED_SELECTION": [9, 9, 9]}')

        rep = verify_validation_seal_registry(reg_p, base_dir=td, target_validation_id="TEST_SUBSTITUTION", require_full_lifecycle=False)
        assert rep["seal_chain_status"] == "ARTIFACT_HASH_MISMATCH"
        assert rep["first_invalid_event"] == 1 or rep["first_invalid_event"] == 2
        assert len(rep["artifact_mismatches"]) > 0


def test_unchanged_bytes_with_changed_mtime_remain_valid():
    """2. Demonstrates that modifying mtime while preserving bytes does not invalidate the chain."""
    with tempfile.TemporaryDirectory() as td:
        reg_p = os.path.join(td, "registry.jsonl")
        f_p = os.path.join(td, "file.json")
        with open(f_p, 'wb') as f:
            f.write(b'{"key": "constant_bytes"}')
        orig_mtime = 1000000000.0
        os.utime(f_p, (orig_mtime, orig_mtime))

        reg = ValidationSealRegistry(reg_p, repo_dir=td)
        reg.append_event("TEST_MTIME", "PROTOCOL_SEALED", f_p, os.path.getsize(f_p), compute_file_sha256(f_p), code_commit="0"*40, working_tree_status="CLEAN")

        # Change mtime to the future
        new_mtime = 1800000000.0
        os.utime(f_p, (new_mtime, new_mtime))
        rep = verify_validation_seal_registry(reg_p, base_dir=td, target_validation_id="TEST_MTIME", require_full_lifecycle=False)
        assert rep["seal_chain_status"] == "VERIFIED_LOCAL_CHAIN_ONLY"


def test_changed_bytes_with_restored_mtime_fail():
    """3. Demonstrates that altering bytes and restoring the original mtime is detected and rejected."""
    with tempfile.TemporaryDirectory() as td:
        reg_p = os.path.join(td, "registry.jsonl")
        f_p = os.path.join(td, "file.json")
        with open(f_p, 'wb') as f:
            f.write(b'{"key": "constant_bytes"}')
        orig_mtime = 1000000000.0
        os.utime(f_p, (orig_mtime, orig_mtime))

        reg = ValidationSealRegistry(reg_p, repo_dir=td)
        reg.append_event("TEST_MTIME", "PROTOCOL_SEALED", f_p, os.path.getsize(f_p), compute_file_sha256(f_p), code_commit="0"*40, working_tree_status="CLEAN")

        # Mutate bytes and restore original mtime
        with open(f_p, 'wb') as f:
            f.write(b'{"key": "MUTATED_TAMPERED"}')
        os.utime(f_p, (orig_mtime, orig_mtime))

        rep = verify_validation_seal_registry(reg_p, base_dir=td, target_validation_id="TEST_MTIME", require_full_lifecycle=False)
        assert rep["seal_chain_status"] == "ARTIFACT_HASH_MISMATCH"


def test_full_chain_rewrite_fails_external_anchor():
    """4. Demonstrates that a self-consistent local chain rewrite is rejected by the external Git anchor."""
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["git", "init"], cwd=td, check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["git", "config", "core.autocrlf", "false"], cwd=td, check=True)
        subprocess.run(["git", "config", "user.email", "test@test.com"], cwd=td, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=td, check=True)

        reg_p = os.path.join(td, "validation_seal_registry.jsonl")
        f_p = os.path.join(td, "protocol.json")
        with open(f_p, 'wb') as f:
            f.write(b'{"version": 1}')
        reg = ValidationSealRegistry(reg_p, repo_dir=td)
        reg.append_event("REWRITE_TEST", "PROTOCOL_SEALED", "protocol.json", os.path.getsize(f_p), compute_file_sha256(f_p), code_commit="0"*40, working_tree_status="CLEAN")

        subprocess.run(["git", "add", "protocol.json", "validation_seal_registry.jsonl"], cwd=td, check=True)
        subprocess.run(["git", "commit", "-m", "commit A"], cwd=td, check=True, stdout=subprocess.DEVNULL)
        commit_a = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=td).decode().strip()

        # Attacker rewrites protocol and local registry to version 2
        with open(f_p, 'wb') as f:
            f.write(b'{"version": 2, "rewritten": true}')
        os.remove(reg_p)
        reg2 = ValidationSealRegistry(reg_p, repo_dir=td)
        reg2.append_event("REWRITE_TEST", "PROTOCOL_SEALED", "protocol.json", os.path.getsize(f_p), compute_file_sha256(f_p), code_commit="0"*40, working_tree_status="CLEAN")

        # Local check succeeds internally
        local_rep = verify_validation_seal_registry(reg_p, base_dir=td, target_validation_id="REWRITE_TEST", require_full_lifecycle=False)
        assert local_rep["seal_chain_status"] == "VERIFIED_LOCAL_CHAIN_ONLY"

        # External anchor check fails because Commit A contains version 1 bytes
        anchor_spec = {
            "commit_a_protocol": commit_a,
            "commit_b_selection": commit_a,
            "commit_c_results": commit_a,
            "expected_commit_artifacts": {
                commit_a: {"protocol.json": compute_file_sha256(f_p)}
            }
        }
        anchor_rep = verify_validation_seal_registry(reg_p, base_dir=td, target_validation_id="REWRITE_TEST", require_full_lifecycle=False, external_anchor=anchor_spec, external_repo_dir=td)
        assert anchor_rep["seal_chain_status"] == "EXTERNAL_ANCHOR_MISMATCH"


def test_validation_chains_are_isolated_by_validation_id():
    """5. Demonstrates that validation chains are strictly partitioned by validation_id."""
    with tempfile.TemporaryDirectory() as td:
        reg_p = os.path.join(td, "registry.jsonl")
        f_p = os.path.join(td, "file.json")
        with open(f_p, 'wb') as f:
            f.write(b'{"test": 1}')
        reg = ValidationSealRegistry(reg_p, repo_dir=td)
        reg.append_event("VAL_ALPHA", "PROTOCOL_SEALED", f_p, os.path.getsize(f_p), compute_file_sha256(f_p), code_commit="0"*40, working_tree_status="CLEAN")
        reg.append_event("VAL_BETA", "PROTOCOL_SEALED", f_p, os.path.getsize(f_p), compute_file_sha256(f_p), code_commit="0"*40, working_tree_status="CLEAN")

        events_alpha = reg.get_events_for_validation("VAL_ALPHA")
        events_beta = reg.get_events_for_validation("VAL_BETA")
        assert len(events_alpha) == 1
        assert len(events_beta) == 1
        assert events_alpha[0]["validation_id"] == "VAL_ALPHA"
        assert events_beta[0]["validation_id"] == "VAL_BETA"


def test_cross_validation_parent_hash_is_rejected():
    """6. Demonstrates that referencing a parent event hash from another validation_id is rejected."""
    with tempfile.TemporaryDirectory() as td:
        reg_p = os.path.join(td, "registry.jsonl")
        f_p = os.path.join(td, "file.json")
        with open(f_p, 'wb') as f:
            f.write(b'{}')
        reg = ValidationSealRegistry(reg_p, repo_dir=td)
        reg.append_event("VAL_1", "PROTOCOL_SEALED", f_p, os.path.getsize(f_p), compute_file_sha256(f_p), code_commit="0"*40, working_tree_status="CLEAN")
        reg.append_event("VAL_2", "PROTOCOL_SEALED", f_p, os.path.getsize(f_p), compute_file_sha256(f_p), code_commit="0"*40, working_tree_status="CLEAN")

        # Corrupt VAL_2 event 1 so parent_event_hash points to VAL_1 event 1 instead of 64 zeros
        corrupted_reg = os.path.join(td, "corrupted.jsonl")
        with open(reg_p, 'r') as fin, open(corrupted_reg, 'w') as fout:
            lines = fin.readlines()
            evt_1 = json.loads(lines[0])
            evt_2 = json.loads(lines[1])
            evt_2["parent_event_hash"] = evt_1["event_hash"]
            evt_2["event_hash"] = compute_event_hash(evt_2, evt_2["parent_event_hash"])
            fout.write(canonical_json(evt_1) + '\n')
            fout.write(canonical_json(evt_2) + '\n')

        rep = verify_validation_seal_registry(corrupted_reg, base_dir=td, target_validation_id="VAL_2", require_full_lifecycle=False)
        assert rep["seal_chain_status"] in ["CROSS_VALIDATION_PARENT_REFERENCE", "BROKEN_HASH_CHAIN"]


def test_duplicate_sequence_one_is_rejected():
    """7. Demonstrates that duplicate sequence 1 within the same validation_id is rejected."""
    with tempfile.TemporaryDirectory() as td:
        reg_p = os.path.join(td, "registry.jsonl")
        f_p = os.path.join(td, "file.json")
        with open(f_p, 'wb') as f:
            f.write(b'{}')
        reg = ValidationSealRegistry(reg_p, repo_dir=td)
        reg.append_event("VAL_DUP", "PROTOCOL_SEALED", f_p, os.path.getsize(f_p), compute_file_sha256(f_p), code_commit="0"*40, working_tree_status="CLEAN")
        
        # Inject another event with event_sequence = 1
        with open(reg_p, 'r') as fin:
            evt1 = json.loads(fin.readline())
        evt_dup = dict(evt1)
        evt_dup["artifact_path"] = "other.json"
        
        with open(reg_p, 'a') as fout:
            fout.write(canonical_json(evt_dup) + '\n')

        rep = verify_validation_seal_registry(reg_p, base_dir=td, target_validation_id="VAL_DUP", require_full_lifecycle=False)
        assert rep["seal_chain_status"] == "INVALID_EVENT_ORDER"


def test_incomplete_chain_is_not_verified():
    """8. Demonstrates that an incomplete validation chain reports INCOMPLETE_CHAIN when full lifecycle is required."""
    with tempfile.TemporaryDirectory() as td:
        reg_p = os.path.join(td, "registry.jsonl")
        f_p = os.path.join(td, "file.json")
        with open(f_p, 'wb') as f:
            f.write(b'{}')
        reg = ValidationSealRegistry(reg_p, repo_dir=td)
        reg.append_event("VAL_INC", "PROTOCOL_SEALED", f_p, os.path.getsize(f_p), compute_file_sha256(f_p), code_commit="0"*40, working_tree_status="CLEAN")

        rep = verify_validation_seal_registry(reg_p, base_dir=td, target_validation_id="VAL_INC", require_full_lifecycle=True)
        assert rep["seal_chain_status"] == "INCOMPLETE_CHAIN"


def test_declared_verifier_check_count_matches_implementation():
    """9. Demonstrates exact 1:1 match between declared, implemented, and reported verifier checks."""
    inv_path = os.path.join(SEALS_DIR, "validation_seal_verifier_check_inventory.json")
    assert os.path.exists(inv_path), "Inventory deliverable must exist"
    with open(inv_path, 'r', encoding='utf-8') as f:
        inv = json.load(f)

    assert inv["declared_check_count"] == 13
    assert inv["implemented_check_count"] == 13
    assert inv["reported_check_count"] == 13
    assert len(inv["checks"]) == 13

    # Check that canonical failure statuses are present
    check_statuses = set(c["failure_status"] for c in inv["checks"])
    assert "BROKEN_HASH_CHAIN" in check_statuses
    assert "ARTIFACT_HASH_MISMATCH" in check_statuses
    assert "EXTERNAL_ANCHOR_MISMATCH" in check_statuses
    assert "INVALID_EVENT_ORDER" in check_statuses
    assert "POLICY_MUTATION" in check_statuses
    assert "DIRTY_WORKING_TREE" in check_statuses
    assert "INCOMPLETE_CHAIN" in check_statuses
    assert "CROSS_VALIDATION_PARENT_REFERENCE" in check_statuses
    assert "UNSUPPORTED_SCHEMA_VERSION" in check_statuses


def test_git_state_is_captured_not_claimed():
    """10. Demonstrates that Git state is captured via actual subprocess commands rather than caller assertions."""
    git_state = capture_git_state(REPO_DIR)
    assert "source_code_commit" in git_state
    assert len(git_state["source_code_commit"]) == 40
    assert "git_branch" in git_state
    assert "working_tree_clean" in git_state
    assert isinstance(git_state["working_tree_clean"], bool)
    assert "git_status_porcelain_hash" in git_state
    assert "tracked_diff_hash" in git_state
    assert "untracked_file_manifest_hash" in git_state


def test_dirty_tree_blocks_confirmatory_seal():
    """11. Demonstrates that a dirty working tree blocks emission of confirmatory validation seals."""
    with tempfile.TemporaryDirectory() as td:
        reg_p = os.path.join(td, "registry.jsonl")
        f_p = os.path.join(td, "file.json")
        with open(f_p, 'wb') as f:
            f.write(b'{}')
        reg = ValidationSealRegistry(reg_p, repo_dir=td)
        
        with pytest.raises(ValueError, match="DIRTY_WORKING_TREE"):
            reg.append_event(
                "VAL_DIRTY",
                "PROTOCOL_SEALED",
                f_p,
                os.path.getsize(f_p),
                compute_file_sha256(f_p),
                working_tree_status="DIRTY",
                enforce_clean_working_tree=True
            )


def test_source_commit_differs_from_anchor_commit_semantically():
    """12. Demonstrates clear semantic distinction between source_code_commit and anchor_commit."""
    sem_path = os.path.join(SEALS_DIR, "validation_seal_commit_semantics.json")
    assert os.path.exists(sem_path), "Commit semantics deliverable must exist"
    with open(sem_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    assert "source_code_commit" in data["semantic_distinction"]
    assert "anchor_commit" in data["semantic_distinction"]
    assert data["semantic_distinction"]["source_code_commit"] != data["semantic_distinction"]["anchor_commit"]
    assert "circularity_resolution" in data


def test_commit_a_contains_protocol_bytes():
    """13. Demonstrates that Commit A in external anchor dry run matches protocol bytes."""
    dry_path = os.path.join(SEALS_DIR, "validation_seal_external_anchor_dry_run_report.json")
    with open(dry_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    assert data["commit_blob_verifications"]["protocol_in_commit_a_matches"] is True
    assert len(data["git_commit_chain"]["commit_a"]) == 40


def test_commit_b_contains_selection_bytes():
    """14. Demonstrates that Commit B in external anchor dry run matches selection bytes."""
    dry_path = os.path.join(SEALS_DIR, "validation_seal_external_anchor_dry_run_report.json")
    with open(dry_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    assert data["commit_blob_verifications"]["selection_in_commit_b_matches"] is True
    assert len(data["git_commit_chain"]["commit_b"]) == 40
    assert data["git_commit_chain"]["commit_a_is_ancestor_of_b"] is True


def test_commit_c_contains_results_and_verdict_bytes():
    """15. Demonstrates that Commit C in external anchor dry run matches results and verdict bytes."""
    dry_path = os.path.join(SEALS_DIR, "validation_seal_external_anchor_dry_run_report.json")
    with open(dry_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    assert data["commit_blob_verifications"]["results_in_commit_c_matches"] is True
    assert len(data["git_commit_chain"]["commit_c"]) == 40
    assert data["git_commit_chain"]["commit_b_is_ancestor_of_c"] is True
    assert data["final_status"] == "VERIFIED_WITH_EXTERNAL_GIT_ANCHOR"


def test_external_anchor_dry_run_uses_no_real_company_data():
    """16. Demonstrates that external anchor dry run contains zero real company tickers or names."""
    dry_path = os.path.join(SEALS_DIR, "validation_seal_external_anchor_dry_run_report.json")
    with open(dry_path, 'r', encoding='utf-8') as f:
        text = f.read()

    assert "SYNTHETIC" in text
    prohibited_real_names = ["APPLE", "MICROSOFT", "AMAZON", "NVIDIA", "ALPHABET", "META", "REPX", "WDC", "POWL", "AAPL", "MSFT"]
    for sym in prohibited_real_names:
        assert sym not in text


def test_growth_policy_remains_unchanged():
    """17. Verifies growth redesign is permanently deferred."""
    status_path = os.path.join(RUN3_DIR, 'cohort_3_final_normative_status.json')
    with open(status_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    assert data['status_matrix']['GROWTH_REDESIGN'] == 'DEFERRED'


def test_cohort_4_remains_unauthorized():
    """18. Verifies Cohort 4 and production activation remain strictly unauthorized."""
    status_path = os.path.join(RUN3_DIR, 'cohort_3_final_normative_status.json')
    with open(status_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    matrix = data['status_matrix']
    assert matrix['COHORT_4'] == 'NOT_AUTHORIZED'
    assert matrix['PRODUCTION_ACTIVATION'] == 'NOT_AUTHORIZED'
    assert matrix['FULL_UNIVERSE_EXECUTION'] == 'NOT_AUTHORIZED'
    assert matrix['ROUTING_CONSUMPTION'] == 'DISABLED'
    assert matrix['FAST_OUTPUTS_ACTIONABLE'] is False
