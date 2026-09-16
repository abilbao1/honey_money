import os
import json
import pytest

RUN3_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'runs', 'run_20260916_cohort_3_blind_validation')


def test_git_chain_unavailable_when_artifacts_gitignored():
    p = os.path.join(RUN3_DIR, 'cohort_3_test_assertion_truth_audit.json')
    assert os.path.exists(p), 'cohort_3_test_assertion_truth_audit.json must exist'
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    git_test = next(t for t in data['audited_tests'] if 'protocol_commit_is_ancestor' in t['test_name'])
    assert git_test['canonical_classification'] == 'NOT_APPLICABLE'
    assert git_test['reason'] == 'ARTIFACTS_GITIGNORED_NOT_COMMITTED'

    ev_path = os.path.join(RUN3_DIR, 'cohort_3_preregistration_immutable_evidence.json')
    with open(ev_path, 'r', encoding='utf-8') as f:
        ev_data = json.load(f)

    git_audit = ev_data['immutability_systems_audit']['git_commit_chain']
    assert git_audit['is_tracked_in_git'] is False
    assert git_audit['ancestor_descendant_commit_chain_present'] is False
    assert git_audit['protocol_commit'] is None
    assert git_audit['selection_commit'] is None


def test_final_protocol_preselection_hash_is_unverifiable():
    p = os.path.join(RUN3_DIR, 'cohort_3_test_assertion_truth_audit.json')
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    proto_test = next(t for t in data['audited_tests'] if 'final_protocol_bytes' in t['test_name'])
    assert proto_test['canonical_classification'] == 'UNVERIFIABLE'
    assert proto_test['reason'] == 'FINAL_FILE_BYTE_HASH_NOT_REGISTERED_IN_PRESELECTION_LOG'

    ev_path = os.path.join(RUN3_DIR, 'cohort_3_preregistration_immutable_evidence.json')
    with open(ev_path, 'r', encoding='utf-8') as f:
        ev_data = json.load(f)

    proto_analysis = ev_data['protocol_file_analysis']
    assert proto_analysis['file_byte_sha256'] == 'aba92ade816b5643b2ddf26e961913ff3c7f25170dd3da19bd7ce4264ed558e6'
    assert proto_analysis['reported_subdictionary_hash'] == '397ea81dfb19fbb8730bbdd37ecf2e1329c362153c3065a6e87900b957636e78'
    assert proto_analysis['file_byte_sha256'] != proto_analysis['reported_subdictionary_hash']
    assert ev_data['normative_status']['PREREGISTRATION_TEMPORAL_ORDER'] == 'NOT_CRYPTOGRAPHICALLY_VERIFIED'


def test_agent_log_does_not_equal_cryptographic_seal():
    p = os.path.join(RUN3_DIR, 'cohort_3_validation_gate_result_summary.json')
    assert os.path.exists(p), 'cohort_3_validation_gate_result_summary.json must exist'
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    log_gate = data['analytical_validation_gates']['process_order_agent_log']
    assert log_gate['status'] == 'SUPPORTED_NON_CRYPTOGRAPHIC'
    assert log_gate['status'] != 'CRYPTOGRAPHICALLY_VERIFIED'
    assert 'MONOTONIC_AGENT_STEPS_WITHOUT_EXTERNAL_TSA' in log_gate['reason']


def test_unverifiable_gate_cannot_be_marked_passed():
    p = os.path.join(RUN3_DIR, 'cohort_3_validation_gate_result_summary.json')
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    gates = data['analytical_validation_gates']
    assert gates['final_protocol_preselection_hash']['status'] == 'UNVERIFIABLE'
    assert gates['final_protocol_preselection_hash']['status'] != 'PASSED'
    assert gates['cohort_3_confirmatory_validation']['status'] == 'FAILED'
    assert 'INVALID_PREREGISTRATION_EVIDENCE' in gates['cohort_3_confirmatory_validation']['independent_failure_causes']
    assert gates['cohort_3_confirmatory_validation']['confirmatory_recovery_possible'] is False


def test_software_test_pass_does_not_imply_validation_gate_pass():
    p = os.path.join(RUN3_DIR, 'cohort_3_validation_gate_result_summary.json')
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    soft = data['software_regression_suite']
    assert soft['status'] == 'PASS'
    assert soft['total_software_tests_passed'] >= 959
    assert soft['total_failures'] == 0

    gates = data['analytical_validation_gates']
    assert gates['spearman_rank_stability_gate']['status'] == 'FAILED'
    assert gates['cohort_3_confirmatory_validation']['status'] == 'FAILED'
    assert soft['status'] != gates['cohort_3_confirmatory_validation']['status']


def test_xbrl_classification_completion_differs_from_value_match():
    p = os.path.join(RUN3_DIR, 'cohort_3_xbrl_corrected_metrics.json')
    assert os.path.exists(p), 'cohort_3_xbrl_corrected_metrics.json must exist'
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    assert data['observations_expected'] == 170
    assert data['observations_value_compared'] == 143
    assert data['ledger_classification_completion_rate'] == 1.0
    assert data['value_match_rate_among_compared'] == 1.0
    assert data['observations_value_compared'] < data['observations_expected']


def test_xbrl_comparison_coverage_uses_only_compared_values():
    p = os.path.join(RUN3_DIR, 'cohort_3_xbrl_corrected_metrics.json')
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    assert data['value_comparison_coverage'] == 0.8412
    assert data['non_disclosure_rate_among_applicable'] == 0.0654
    assert data['verdict_declaration']['COHORT_3_XBRL_SUBSAMPLE_VALIDATION'] == 'PASSED_WITH_DISCLOSURE_LIMITATIONS'
    assert data['verdict_declaration']['COHORT_3_XBRL_COMPARISON_COVERAGE'] == '84.12%'


def test_not_disclosed_not_counted_as_exact_match():
    p = os.path.join(RUN3_DIR, 'cohort_3_xbrl_corrected_metrics.json')
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    assert data['exact_matches'] == 143
    assert data['not_disclosed'] == 10
    assert data['exact_matches'] + data['not_disclosed'] == data['observations_applicable']

    ledger_path = os.path.join(RUN3_DIR, 'cohort_3_xbrl_fact_level_reconciliation.json')
    with open(ledger_path, 'r', encoding='utf-8') as f:
        ledger = json.load(f)

    nd_obs = [o for o in ledger['observations'] if o['reconciliation_status'] == 'NOT_DISCLOSED']
    assert len(nd_obs) == 10
    for o in nd_obs:
        assert o['primary_artifact_value'] is None
        assert o['reconciliation_status'] != 'MATCHED_EXACT'


def test_not_applicable_requires_structural_evidence():
    p = os.path.join(RUN3_DIR, 'cohort_3_xbrl_noncompared_observation_audit.json')
    assert os.path.exists(p), 'cohort_3_xbrl_noncompared_observation_audit.json must exist'
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    na_obs = data['not_applicable_observations']
    assert len(na_obs) == 17
    for item in na_obs:
        assert len(item['positive_absence_evidence']) > 0
        assert len(item['filing_sections_checked']) > 0
        assert len(item['tags_searched']) > 0
        assert len(item['downstream_treatment']) > 0
        assert item['status'] == 'NOT_APPLICABLE'


def test_future_seal_registry_is_hash_chained():
    p = os.path.join(RUN3_DIR, 'future_validation_immutable_seal_specification.json')
    assert os.path.exists(p), 'future_validation_immutable_seal_specification.json must exist'
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    assert data['registry_filename'] == 'validation_seal_registry.jsonl'
    expected_chain = [
        'PROTOCOL_SEALED',
        'UNIVERSE_SEALED',
        'SELECTION_SEALED',
        'EXECUTION_STARTED',
        'RESULTS_SEALED'
    ]
    assert data['phase_chain'] == expected_chain
    assert 'SHA256' in data['hash_chaining_formula']
    assert 'data/runs/' in data['storage_invariants']['protocol_location']


def test_cohort_4_remains_unauthorized():
    p = os.path.join(RUN3_DIR, 'cohort_3_final_normative_status.json')
    assert os.path.exists(p), 'cohort_3_final_normative_status.json must exist'
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    matrix = data['status_matrix']
    assert matrix['COHORT_4'] == 'NOT_AUTHORIZED'
    assert matrix['GROWTH_REDESIGN'] == 'DEFERRED'
    assert matrix['PRODUCTION_ACTIVATION'] == 'NOT_AUTHORIZED'
    assert matrix['FULL_UNIVERSE_EXECUTION'] == 'NOT_AUTHORIZED'
    assert matrix['ROUTING_CONSUMPTION'] == 'DISABLED'
    assert matrix['FAST_OUTPUTS_ACTIONABLE'] is False
    assert matrix['COHORT_3_CONFIRMATORY_USE'] == 'INVALID'
    assert matrix['COHORT_3_STATISTICAL_GATE_RESULT'] == 'FAILED'
