import os
import json
import hashlib
import pytest

RUN3_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'runs', 'run_20260916_cohort_3_blind_validation')


def test_final_protocol_bytes_exist_before_selection():
    chain_path = os.path.join(RUN3_DIR, 'cohort_3_protocol_selection_score_chain.json')
    assert os.path.exists(chain_path), 'cohort_3_protocol_selection_score_chain.json must exist'
    with open(chain_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    stages = data['chain_stages']
    proto = stages['stage_1_protocol']
    sel = stages['stage_2_selection']

    assert proto['file_byte_sha256'] == 'aba92ade816b5643b2ddf26e961913ff3c7f25170dd3da19bd7ce4264ed558e6'
    assert proto['process_step'] < sel['process_step'], 'Protocol process step must precede selection'
    assert proto['mtime_utc'] < sel['mtime_utc'], 'Protocol filesystem mtime must precede selection'
    assert data['forensic_chain_matrix']['final_protocol_bytes_exist_before_selection'] is True


def test_protocol_commit_is_ancestor_of_selection_commit():
    p = os.path.join(RUN3_DIR, 'cohort_3_preregistration_immutable_evidence.json')
    assert os.path.exists(p), 'cohort_3_preregistration_immutable_evidence.json must exist'
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    git_audit = data['immutability_systems_audit']['git_commit_chain']
    assert git_audit['is_tracked_in_git'] is False
    assert git_audit['ancestor_descendant_commit_chain_present'] is False
    assert git_audit['protocol_commit'] is None
    assert git_audit['selection_commit'] is None

    normative = data['normative_status']
    assert normative['PREREGISTRATION_TEMPORAL_ORDER'] == 'NOT_CRYPTOGRAPHICALLY_VERIFIED'
    assert normative['COHORT_3_CONFIRMATORY_USE'] == 'INVALID_PREREGISTRATION_EVIDENCE'
    assert normative['COHORT_3_PROTOCOL_TEMPORAL_SEAL'] == 'PENDING_IMMUTABLE_EVIDENCE'
    assert normative['COHORT_3_PREREGISTRATION_INTEGRITY'] == 'PENDING'


def test_selection_exists_before_score_generation():
    chain_path = os.path.join(RUN3_DIR, 'cohort_3_protocol_selection_score_chain.json')
    with open(chain_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    stages = data['chain_stages']
    sel = stages['stage_2_selection']
    res = stages['stage_3_results']

    assert sel['mtime_utc'] < res['mtime_utc']
    assert data['forensic_chain_matrix']['selection_exists_before_score_generation'] is True
    assert res['referenced_selection_hash'] == sel['file_byte_sha256']


def test_filesystem_mtime_alone_cannot_verify_preregistration():
    p = os.path.join(RUN3_DIR, 'cohort_3_preregistration_immutable_evidence.json')
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    chain_path = os.path.join(RUN3_DIR, 'cohort_3_protocol_selection_score_chain.json')
    with open(chain_path, 'r', encoding='utf-8') as f:
        chain_data = json.load(f)

    assert chain_data['forensic_chain_matrix']['filesystem_mtime_alone_sufficient'] is False
    assert data['immutability_systems_audit']['filesystem_metadata'] is not None
    assert data['normative_status']['PREREGISTRATION_TEMPORAL_ORDER'] == 'NOT_CRYPTOGRAPHICALLY_VERIFIED'


def test_xbrl_subsample_verdict_independent_of_spearman():
    verdict_path = os.path.join(RUN3_DIR, 'cohort_3_xbrl_subsample_verdict.json')
    assert os.path.exists(verdict_path), 'cohort_3_xbrl_subsample_verdict.json must exist'
    with open(verdict_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    assert data['independence_declaration']['decoupled_from_spearman'] is True
    assert data['independence_declaration']['spearman_result'] == 'FAILED'
    assert data['verdict'] == 'PASSED_SUBSAMPLE'
    assert data['normative_status']['COHORT_3_XBRL_SUBSAMPLE_VALIDATION'] == 'PASSED_SUBSAMPLE'
    assert data['normative_status']['COHORT_3_CONFIRMATORY_VALIDATION'] == 'FAILED'


def test_xbrl_fact_level_counts_reconcile():
    recon_path = os.path.join(RUN3_DIR, 'cohort_3_xbrl_fact_level_reconciliation.json')
    assert os.path.exists(recon_path), 'cohort_3_xbrl_fact_level_reconciliation.json must exist'
    with open(recon_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    summary = data['summary']
    assert summary['facts_expected'] == 170
    assert summary['exact_matches'] == 143
    assert summary['normalized_matches'] == 0
    assert summary['not_applicable'] == 17
    assert summary['not_disclosed'] == 10
    assert summary['unresolved'] == 0
    assert summary['material_mismatches'] == 0
    assert summary['reconciliation_rate_pct'] == 100.0

    obs = data['observations']
    assert len(obs) == 170
    valid_statuses = {
        'MATCHED_EXACT', 'MATCHED_WITH_UNIT_NORMALIZATION', 'NOT_APPLICABLE',
        'NOT_DISCLOSED', 'ALTERNATIVE_TAG_RESOLVED', 'VALUE_MISMATCH',
        'PERIOD_MISMATCH', 'ACCESSION_MISMATCH', 'UNRESOLVED'
    }
    for item in obs:
        assert item['reconciliation_status'] in valid_statuses
        assert 'ticker' in item
        assert 'CIK' in item
        assert 'concept' in item
        assert 'difference' in item
        if item['reconciliation_status'] == 'MATCHED_EXACT':
            assert item['difference'] == 0.0


def test_xbrl_material_mismatch_fails_subsample():
    recon_path = os.path.join(RUN3_DIR, 'cohort_3_xbrl_fact_level_reconciliation.json')
    with open(recon_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    assert data['summary']['material_mismatches'] == 0
    # If material mismatches were > 0, verdict must not be PASSED_SUBSAMPLE
    verdict_path = os.path.join(RUN3_DIR, 'cohort_3_xbrl_subsample_verdict.json')
    with open(verdict_path, 'r', encoding='utf-8') as f:
        vdata = json.load(f)

    if data['summary']['material_mismatches'] == 0:
        assert vdata['verdict'] == 'PASSED_SUBSAMPLE'
    else:
        assert vdata['verdict'] != 'PASSED_SUBSAMPLE'


def test_same_cutoff_window_extension_classified_as_history_composition():
    causal_path = os.path.join(RUN3_DIR, 'cohort_3_history_window_causality_correction.json')
    assert os.path.exists(causal_path), 'cohort_3_history_window_causality_correction.json must exist'
    with open(causal_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    reclass = data['causality_reclassification']
    prohibited = set(reclass['prohibited_expressions_removed'])
    assert '100% economic information change' in prohibited
    assert 'new economic information' in prohibited
    assert 'fundamental change between runs' in prohibited

    formulation = 'The additional historical period materially changed the multi-period estimator at the same information cutoff.'
    assert reclass['normative_causality_formulation'] == formulation

    for issuer in reclass['reclassified_issuers']:
        assert issuer['corrected_causal_classification'] == 'HISTORY_WINDOW_COMPOSITION_CHANGE'
        assert issuer['formulation'] == formulation


def test_h3_binary_cliff_reduction_not_equal_full_window_stability():
    causal_path = os.path.join(RUN3_DIR, 'cohort_3_history_window_causality_correction.json')
    with open(causal_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    sens = data['history_window_sensitivity_status']
    assert sens['policy'] == 'H3'
    assert sens['BINARY_HISTORY_ACTIVATION_CLIFF'] == 'SUBSTANTIALLY_REDUCED'
    assert sens['HISTORY_WINDOW_COMPOSITION_SENSITIVITY'] == 'STILL_PRESENT'
    assert sens['FAILURE_DOMAIN'] == 'HISTORY_WINDOW_STABILITY'
    assert sens['prohibited_domain_classification'] == 'UNRELATED_ECONOMIC_VOLATILITY'


def test_cohort_4_remains_unauthorized():
    closure_path = os.path.join(RUN3_DIR, 'company_score_v2_cohort_3_final_forensic_closure.md')
    assert os.path.exists(closure_path), 'Closure markdown report must exist'
    with open(closure_path, 'r', encoding='utf-8') as f:
        closure_text = f.read()

    assert 'COHORT_4 = NOT_AUTHORIZED' in closure_text or 'COHORT_4: NOT_AUTHORIZED' in closure_text
    assert 'GROWTH_REDESIGN: DEFERRED' in closure_text or 'GROWTH_REDESIGN = DEFERRED' in closure_text
    assert 'PRODUCTION_ACTIVATION: NOT_AUTHORIZED' in closure_text or 'PRODUCTION_ACTIVATION = NOT_AUTHORIZED' in closure_text
    assert 'ROUTING_CONSUMPTION: DISABLED' in closure_text or 'ROUTING_CONSUMPTION = DISABLED' in closure_text
    assert 'COHORT_3_CONFIRMATORY_VALIDATION: FAILED' in closure_text or 'COHORT_3_CONFIRMATORY_VALIDATION = FAILED' in closure_text
