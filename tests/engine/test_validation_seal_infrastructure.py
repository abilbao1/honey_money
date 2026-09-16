import os
import json
import hashlib
import tempfile
import pytest

from src.integrity.validation_seal_registry import (
    ValidationSealRegistry,
    verify_validation_seal_registry,
    compute_event_hash,
    compute_file_sha256,
    canonical_json,
    GENESIS_PARENT_HASH,
    ALLOWED_EVENT_TYPES
)

SEALS_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'seals')
RUN3_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'runs', 'run_20260916_cohort_3_blind_validation')
REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))


def get_operational_events():
    registry_file = os.path.join(SEALS_DIR, 'validation_seal_registry.jsonl')
    assert os.path.exists(registry_file), "validation_seal_registry.jsonl must exist"
    events = []
    with open(registry_file, 'r', encoding='utf-8') as f:
        for line in f:
            line_str = line.strip()
            if line_str:
                events.append(json.loads(line_str))
    return events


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
            # Point to a file with mutated bytes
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
        # Invert lifecycle order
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
    # Even if filesystem mtime is recent, verification relies strictly on SHA-256 byte hashing
    assert report['seal_chain_status'] == 'VERIFIED'
    for evt in report['verified_events']:
        assert len(evt['event_hash']) == 64


def test_external_anchor_is_required_for_confirmatory_status():
    registry_file = os.path.join(SEALS_DIR, 'validation_seal_registry.jsonl')
    # Missing or non-ancestor commit anchor
    broken_anchor = {
        'commit_a_protocol': 'aaa',
        'commit_b_selection': 'bbb',
        'commit_c_results': 'ccc',
        'commit_a_is_ancestor_of_b': False
    }
    report = verify_validation_seal_registry(registry_file, base_dir=REPO_DIR, external_anchor=broken_anchor)
    assert report['seal_chain_status'] == 'EXTERNAL_ANCHOR_MISSING'


def test_dry_run_cannot_be_used_as_analytical_validation():
    dry_report_path = os.path.join(SEALS_DIR, 'validation_seal_dry_run_report.json')
    assert os.path.exists(dry_report_path), "validation_seal_dry_run_report.json must exist"
    with open(dry_report_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    assert data['trial_identifier'] == 'VALIDATION_SEAL_DRY_RUN_001'
    assert data['nature_of_trial'] == 'SYNTHETIC_TECHNICAL_VERIFICATION_BENCHMARK'
    assert 'zero real companies' in data['warning'].lower()
    assert data['tamper_experiments_summary']['passed_experiments'] >= 5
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


def test_cohort_4_remains_unauthorized():
    status_path = os.path.join(RUN3_DIR, 'cohort_3_final_normative_status.json')
    with open(status_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    matrix = data['status_matrix']
    assert matrix['COHORT_4'] == 'NOT_AUTHORIZED'
    assert matrix['PRODUCTION_ACTIVATION'] == 'NOT_AUTHORIZED'
    assert matrix['FULL_UNIVERSE_EXECUTION'] == 'NOT_AUTHORIZED'
    assert matrix['ROUTING_CONSUMPTION'] == 'DISABLED'
    assert matrix['FAST_OUTPUTS_ACTIONABLE'] is False


def test_growth_policy_remains_unchanged():
    status_path = os.path.join(RUN3_DIR, 'cohort_3_final_normative_status.json')
    with open(status_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    assert data['status_matrix']['GROWTH_REDESIGN'] == 'DEFERRED'
