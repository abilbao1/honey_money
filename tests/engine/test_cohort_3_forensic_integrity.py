import os
import json
import hashlib
import pytest

RUN3_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'runs', 'run_20260916_cohort_3_blind_validation')


def test_repx_has_single_canonical_cik():
    p = os.path.join(RUN3_DIR, 'repx_identity_reconciliation.json')
    assert os.path.exists(p), "repx_identity_reconciliation.json must exist"
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    assert data['canonical_identity']['ticker'] == 'REPX'
    assert data['canonical_identity']['SEC_resolved_CIK'] == '0001001614'
    assert 'Riley Exploration Permian' in data['canonical_identity']['legal_entity_name']
    assert data['unrelated_entity']['ticker'] == 'APP'
    assert data['unrelated_entity']['SEC_resolved_CIK'] == '0001751008'
    assert data['metric_pack_CIK'] == '0001001614'
    assert data['filing_CIK'] == '0001001614'
    assert data['forensic_root_cause_analysis']['is_selection_contaminated'] is False


def test_waterfall_examples_match_assigned_categories():
    p = os.path.join(RUN3_DIR, 'eligible_universe_waterfall_identity_audit.json')
    assert os.path.exists(p), "eligible_universe_waterfall_identity_audit.json must exist"
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    records = data['records']
    assert len(records) == 10414, "Must classify all 10,414 SEC security master records"

    # Specific assertions required by contract
    fico_records = [r for r in records if r['CIK'] == '0000814547']
    assert len(fico_records) > 0
    for r in fico_records:
        assert r['assigned_primary_category'] != 'insurance', "CIK 0000814547 (FICO) must not be classified as insurance"
        assert 'insurance' not in r['all_matching_categories']

    mnst_records = [r for r in records if r['CIK'] == '0000865752']
    assert len(mnst_records) > 0
    for r in mnst_records:
        assert r['assigned_primary_category'] != 'regulated_utility', "CIK 0000865752 (MNST) must not be classified as regulated utility"
        assert 'regulated_utility' not in r['all_matching_categories']

    # Design cohort CIKs canonical identity
    design_ciks = {'0000789019', '0001262039', '0000814547', '0000865752', '0001638290'}
    for dcik in design_ciks:
        drecs = [r for r in records if r['CIK'] == dcik]
        assert len(drecs) > 0
        for dr in drecs:
            assert dr['assigned_primary_category'] == 'prior_cohort'

    # Examples match assigned categories
    examples = data['audit_summary']['dynamically_extracted_examples_per_category']
    for cat, ex_list in examples.items():
        for ex in ex_list:
            matching = [r for r in records if r['CIK'] == ex['cik'] and r['active_ticker'] == ex['ticker']]
            assert len(matching) > 0
            assert matching[0]['assigned_primary_category'] == cat


def test_prior_cohort_count_respects_precedence():
    p = os.path.join(RUN3_DIR, 'prior_cohort_precedence_reconciliation.json')
    assert os.path.exists(p), "prior_cohort_precedence_reconciliation.json must exist"
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    summary = data['summary']
    assert summary['previously_observed_unique_CIKs'] == 58
    assert summary['previously_observed_CIKs_already_excluded_by_earlier_rule'] == 0
    assert summary['previously_observed_CIKs_reaching_prior_cohort_stage'] == 58
    assert summary['cohort_2_CIKs_already_excluded_by_earlier_rule'] == 0
    assert summary['newly_assigned_prior_cohort_CIKs'] == 30
    assert summary['prior_cohort_count_in_waterfall'] == 58

    # Table per CIK
    table = data['per_cik_classification_table']
    assert len(table) == 58
    for row in table:
        assert row['survived_rules_1_to_13'] is True
        assert row['first_matching_waterfall_rule'] == 'RULE_14_PRIOR_COHORT'
        assert row['final_waterfall_category'] == 'prior_cohort'
        assert row['eligible_before_prior_exclusion'] is True
        assert row['eligible_after_prior_exclusion'] is False


def test_protocol_hash_matches_final_file_bytes():
    protocol_path = os.path.join(RUN3_DIR, 'company_score_v2_cohort_3_preregistered_protocol.json')
    assert os.path.exists(protocol_path), "Protocol file must exist"

    with open(protocol_path, 'rb') as f:
        actual_bytes = f.read()
    actual_hash = hashlib.sha256(actual_bytes).hexdigest()

    rec_path = os.path.join(RUN3_DIR, 'validation_protocol_hash_reconciliation.json')
    with open(rec_path, 'r', encoding='utf-8') as f:
        rec_data = json.load(f)

    cohort_3_entry = next(p for p in rec_data['protocols'] if 'Final Sealed' in p['protocol_name'])
    assert cohort_3_entry['file_byte_sha256'] == actual_hash
    assert cohort_3_entry['file_size_bytes'] == len(actual_bytes)
    assert actual_hash == 'aba92ade816b5643b2ddf26e961913ff3c7f25170dd3da19bd7ce4264ed558e6'


def test_protocol_sealed_before_selection():
    p = os.path.join(RUN3_DIR, 'cohort_3_preregistration_temporal_order.json')
    assert os.path.exists(p), "cohort_3_preregistration_temporal_order.json must exist"
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    milestones = data['milestones']
    t_proto = milestones['protocol_sealed_at']
    t_sel = milestones['selection_generated_at']
    t_score = milestones['first_score_generated_at']

    assert t_proto < t_sel, f"Protocol must be sealed before selection: {t_proto} vs {t_sel}"
    assert t_sel < t_score, f"Selection must occur before scoring: {t_sel} vs {t_score}"
    assert data['verdict']['strict_temporal_precedence_verified'] is True


def test_same_cutoff_history_window_change_not_called_new_information():
    p = os.path.join(RUN3_DIR, 'cohort_3_residual_change_causal_reclassification.json')
    assert os.path.exists(p), "cohort_3_residual_change_causal_reclassification.json must exist"
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    for entity in data['entities_reclassified']:
        assert entity['cutoff_comparison']['same_cutoff'] is True
        assert entity['cutoff_comparison']['financial_facts_newly_available_between_runs'] is False
        assert entity['reclassified_cause']['cause_type'] == 'HISTORY_WINDOW_COMPOSITION_CHANGE'
        assert entity['original_classification']['dominant_cause'] != entity['reclassified_cause']['cause_type']


def test_spearman_rank_order_is_explicit():
    p = os.path.join(RUN3_DIR, 'cohort_3_rank_convention_reconciliation.json')
    assert os.path.exists(p), "cohort_3_rank_convention_reconciliation.json must exist"
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    assert data['normative_rank_order_convention'] == 'DESCENDING_SCORE'
    assert len(data['rankings_table']) == 30
    for row in data['rankings_table']:
        assert 'descending_rank' in row
        assert 'ascending_rank' in row
        assert 'percentiles' in row
        assert 1.0 <= row['descending_rank']['rank_4p'] <= 30.0
        assert 1.0 <= row['descending_rank']['rank_5p'] <= 30.0


def test_wdc_rank_direction_is_consistent():
    p = os.path.join(RUN3_DIR, 'cohort_3_rank_convention_reconciliation.json')
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    wdc_rec = data['wdc_directional_reconciliation']['reconciliation']
    desc = wdc_rec['descending_convention']
    asc = wdc_rec['ascending_convention']
    pct = wdc_rec['percentile_convention']

    assert desc['rank_4p'] == 9.0
    assert desc['rank_5p'] == 28.0
    assert desc['rank_delta'] == 19.0

    assert asc['rank_4p'] == 22.0
    assert asc['rank_5p'] == 3.0
    assert asc['rank_delta'] == -19.0

    assert pct['percentile_4p'] == 73.3
    assert pct['percentile_5p'] == 10.0
    assert pct['percentile_delta'] == -63.3


def test_spearman_leave_one_out_reconciles():
    p = os.path.join(RUN3_DIR, 'cohort_3_spearman_influence_audit.json')
    assert os.path.exists(p), "cohort_3_spearman_influence_audit.json must exist"
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    summary = data['summary']
    assert summary['spearman_full_sample'] == 0.8428
    assert summary['required_threshold'] == 0.8500
    assert summary['gate_status'] == 'FAILED'
    assert summary['largest_contributor_share_pct'] > 50.0

    wdc_entry = next(r for r in data['leave_one_out_analysis'] if r['ticker'] == 'WDC')
    assert wdc_entry['squared_rank_difference'] == 361.0
    assert wdc_entry['spearman_leave_one_out'] == 0.9201
    assert wdc_entry['delta_spearman_when_removed'] == 0.0773
    assert wdc_entry['influence_on_spearman'] == 'PRIMARY_DESTABILIZING_OUTLIER'


def test_cohort_3_xbrl_audit_covers_score_driving_facts():
    p = os.path.join(RUN3_DIR, 'cohort_3_extended_xbrl_fact_audit.json')
    assert os.path.exists(p), "cohort_3_extended_xbrl_fact_audit.json must exist"
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    assert data['audit_scope']['total_entities_audited'] == 10
    assert data['audit_scope']['concepts_per_entity_count'] == 17
    assert data['normative_contractual_status']['COHORT_3_XBRL_VALIDATION'] == 'PARTIAL'

    required_concepts = {
        'revenue', 'gross_profit', 'operating_income', 'pretax_income', 'tax_expense',
        'operating_cash_flow', 'capex', 'total_assets', 'current_liabilities',
        'cash_and_short_term_investments', 'short_term_debt', 'long_term_debt',
        'shares', 'sbc', 'contract_liabilities', 'operating_lease_liabilities',
        'finance_lease_liabilities'
    }
    assert set(data['audit_scope']['concepts_list']) == required_concepts

    for entity in data['audits']:
        assert entity['concepts_audited_count'] == 17
        for cname in required_concepts:
            assert cname in entity['concepts']
            c_info = entity['concepts'][cname]
            assert 'reconciliation_status' in c_info
            assert 'selection_reason' in c_info


def test_selected_security_active_at_cutoff():
    p = os.path.join(RUN3_DIR, 'cohort_3_security_identity_audit.json')
    assert os.path.exists(p), "cohort_3_security_identity_audit.json must exist"
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    entities = data['entities']
    assert len(entities) == 30
    for e in entities:
        assert e['active_at_cutoff'] is True, f"Security {e['ticker_at_cutoff']} must be active at cutoff"
        assert e['identity_gate_status'] == 'PASSED_CANONICAL_IDENTITY_VERIFIED'


def test_selected_security_class_is_supported():
    p = os.path.join(RUN3_DIR, 'cohort_3_security_identity_audit.json')
    assert os.path.exists(p)
    with open(p, 'r', encoding='utf-8') as f:
        data = json.load(f)

    entities = data['entities']
    for e in entities:
        assert e['security_type'] == 'COMMON_EQUITY', f"Security {e['ticker_at_cutoff']} must be COMMON_EQUITY"
        assert any(term in e['share_class'].upper() for term in ['COMMON', 'ORDINARY', 'SUBORDINATE', 'UNITS'])
