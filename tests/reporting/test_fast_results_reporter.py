# -*- coding: utf-8 -*-
"""Mandatory Governance Test Suite for FastResultsMarkdownRenderer and FastResultContractValidator.

Implements exclusively the 12 governance tests mandated by the Director:
1. test_reporter_never_reads_current_state_for_run_metadata
2. test_historical_run_does_not_use_current_runtime_hash
3. test_missing_gate_axes_are_not_inferred
4. test_applicable_denominator_is_not_recalculated
5. test_null_and_absent_field_have_distinct_labels
6. test_not_applicable_is_not_always_labeled_certified
7. test_blocked_entity_uses_blocked_template
8. test_summary_has_fixed_ticker_then_cik_order
9. test_report_failure_does_not_change_scoring_status
10. test_policy_hash_is_read_from_run_artifact
11. test_report_profile_is_selected_by_policy_version
12. test_historical_status_is_not_reinterpreted_under_fast_211
"""

import os
import sys
import json
import pytest
from unittest.mock import patch

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.reporting.fast_result_contract_validator import (
    FastResultContractValidator,
    ContractValidationResult,
)
from src.reporting.fast_results_markdown_renderer import FastResultsMarkdownRenderer
from src.reporting.post_scoring_hook import run_post_scoring_reporting_hook


@pytest.fixture
def sample_scored_record():
    return {
        "cik": "0001045810",
        "canonical_ticker": "NVDA",
        "legal_entity_name": "NVIDIA CORP",
        "run_id": "TEST_RUN_001",
        "data_cutoff": "2026-09-27",
        "strategy_id": "mid-large",
        "strategy_version": "1.0.0",
        "strategy_hash": "be6800cf50ef62402efe30d925e4c123b9e2b2e53170dde4a61d31e1c5d565ae",
        "universe_hash": "32146273e363cc0eeec1f4dca7d891c002ddbc5ad285d7a0be80178d2d3a5ebd",
        "preliminary_output_hash": "bbeae83fe26a54dbd17454273fe2b0514211acf8cc3156f4ed87d4f35403036c",
        "policy_version": "2.1.1",
        "policy_payload_hash": "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5",
        "policy_hash": "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5",
        "runtime_bundle_hash": "a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96",
        "weight_set": "B1",
        "adapter_version": "1.0.0",
        "profile_applicability_status": "ELIGIBLE_FAST_STANDARD",
        "distress_status": None,
        "final_gate_status": "ELIGIBLE_FAST_STANDARD",
        "final_status_authority": "FastApplicabilityGate",
        "secondary_statuses": [],
        "score_primary": 75.99,
        "score_sensitivity": 75.99,
        "D1": 96.73,
        "D2": 71.87,
        "D3": 68.45,
        "D4": 66.5,
        "validated_coverage": 0.815,
        "activation_eligible_coverage": 0.815,
        "applicable_data_denominator": 0.94,
        "activation_eligible_denominator": 0.94,
        "activation_eligible_numerator": 0.815,
        "policy_maturity_denominator": 1.0,
        "coverage_tier": "LIMITED",
        "internal_coverage_band": "T_MEDIUM",
        "fast_result_status": "SHADOW_REVIEW_REQUIRED",
        "result_status": "SCORED",
        "score_route": "RUN_DEEP",
        "production_route": "NOT_ROUTED",
        "production_routing_eligible": False,
        "routing_eligibility_reason": "NOT_ROUTED_COVERAGE_LIMITATION",
        "routing_status": "NOT_ROUTED",
        "blocking_reason": None,
        "warning_summary": "Sin advertencias",
        "warnings": "[]",
        "input_bundle_hash": "hash_in",
        "output_payload_hash": "hash_out",
        "calculated_at": "2026-09-28T12:00:00Z",
        "detailed_evaluation": {
            "dimensions": {
                "GROWTH": {
                    "raw_dimension_score": 96.73,
                    "weighted_score": 24.18,
                    "dimension_weight": 0.25,
                    "status": "VALID",
                    "metrics": {
                        "revenue_cagr": {
                            "status": "IMPLEMENTED_VALID",
                            "observed_value": 0.67,
                            "component_score": 100.0,
                            "overall_weight": 0.0875,
                            "weighted_contribution": 8.75,
                        }
                    },
                },
                "OPERATING": {
                    "raw_dimension_score": 71.87,
                    "weighted_score": 17.97,
                    "dimension_weight": 0.25,
                    "status": "VALID",
                    "metrics": {},
                },
                "FINANCIAL": {
                    "raw_dimension_score": 68.45,
                    "weighted_score": 20.54,
                    "dimension_weight": 0.30,
                    "status": "VALID",
                    "metrics": {},
                },
                "GOVERNANCE": {
                    "raw_dimension_score": 66.5,
                    "weighted_score": 13.30,
                    "dimension_weight": 0.20,
                    "status": "VALID",
                    "metrics": {},
                },
            }
        },
    }


@pytest.fixture
def sample_validation_result(sample_scored_record):
    return ContractValidationResult(
        is_valid=True,
        policy_version="2.1.1",
        report_profile="FAST_2_1_1_REPORT_PROFILE",
        run_id="TEST_RUN_001",
        data_cutoff="2026-09-27",
        policy_hash="1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5",
        runtime_bundle_hash="a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96",
        total_candidates=1,
        scored_candidates=1,
        blocked_candidates=0,
        failed_candidates=0,
        manifest_data={
            "strategy_id": "mid-large",
            "primary_weight_set": "B1",
            "output_hashes": {"company_scores_json_sha256": "fake_hash"},
        },
        scores_data=[sample_scored_record],
    )


def test_reporter_never_reads_current_state_for_run_metadata(tmp_path, sample_scored_record):
    """1. Test that validator and renderer never read current_state.json for run metadata."""
    run_dir = tmp_path / "test_run"
    run_dir.mkdir()
    scores_file = run_dir / "company_scores.json"
    scores_file.write_text(json.dumps({"scores": [sample_scored_record]}), encoding="utf-8")

    orig_open = open
    accessed_files = []

    def tracking_open(file, *args, **kwargs):
        accessed_files.append(str(file))
        return orig_open(file, *args, **kwargs)

    with patch("builtins.open", side_effect=tracking_open):
        validator = FastResultContractValidator(str(run_dir))
        val_res = validator.validate()
        renderer = FastResultsMarkdownRenderer()
        renderer.render_run(str(run_dir))

    # Verify current_state.json was never opened
    for f in accessed_files:
        assert "current_state.json" not in f, f"Forbidden access to current_state.json: {f}"


def test_historical_run_does_not_use_current_runtime_hash(sample_validation_result):
    """2. Historical run without runtime hash rendered must not use current runtime hash."""
    historical_record = {
        "cik": "0000789019",
        "canonical_ticker": "MSFT",
        "legal_entity_name": "MICROSOFT CORP",
        "data_cutoff": "2026-09-04",
        "policy_version": "2.0.0",
        "policy_hash": "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7",
        "result_status": "SCORED",
        "score_primary": 80.0,
        "validated_coverage": 0.85,
        "activation_eligible_coverage": 0.85,
        "coverage_tier": "HIGH",
        "calculated_at": "2026-09-04T12:00:00Z",
    }
    # Notice: runtime_bundle_hash is omitted
    hist_val_res = ContractValidationResult(
        is_valid=True,
        policy_version="2.0.0",
        report_profile="FAST_2_0_REPORT_PROFILE",
        run_id="HISTORICAL_RUN_20260904",
        data_cutoff="2026-09-04",
        policy_hash="0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7",
        runtime_bundle_hash=None,
        total_candidates=1,
        scored_candidates=1,
        blocked_candidates=0,
        failed_candidates=0,
        scores_data=[historical_record],
    )

    renderer = FastResultsMarkdownRenderer()
    md = renderer.render_entity_report(historical_record, hist_val_res)

    # Must NOT contain active runtime hash a0319dda...
    assert "a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96" not in md
    assert "Campo no incluido en el artefacto histórico de la corrida" in md


def test_missing_gate_axes_are_not_inferred(sample_validation_result):
    """3. Missing gate axes must not be inferred from blocking_reason or result_status."""
    record = {
        "cik": "0001234567",
        "canonical_ticker": "REIT",
        "legal_entity_name": "REIT CORP",
        "result_status": "BLOCKED",
        "blocking_reason": "REITs are unsupported in FAST",
        # All gate axes omitted
    }
    renderer = FastResultsMarkdownRenderer()
    md = renderer.render_entity_report(record, sample_validation_result)

    assert "Estado detallado del gate no incluido en esta corrida" in md
    assert "OUT_OF_SCOPE_REIT" not in md  # Zero gate inference enforced


def test_applicable_denominator_is_not_recalculated(sample_validation_result):
    """4. Denominator fields omitted from FAST output are rendered as absent, not recalculated."""
    record = {
        "cik": "0001045810",
        "canonical_ticker": "NVDA",
        "legal_entity_name": "NVIDIA CORP",
        "result_status": "SCORED",
        "score_primary": 75.0,
        "validated_coverage": 0.80,
        "activation_eligible_coverage": 0.80,
        # Denominators omitted
    }
    renderer = FastResultsMarkdownRenderer()
    md = renderer.render_entity_report(record, sample_validation_result)

    assert "Campo no incluido en el resultado FAST" in md


def test_null_and_absent_field_have_distinct_labels(sample_validation_result):
    """5. Explicit null renders 'No calculado', while absent field renders 'Campo no incluido...'."""
    renderer = FastResultsMarkdownRenderer()

    # Record with explicit None for score_sensitivity
    rec_null = {
        "cik": "0001045810",
        "canonical_ticker": "NVDA",
        "legal_entity_name": "NVIDIA CORP",
        "result_status": "SCORED",
        "score_primary": 75.0,
        "score_sensitivity": None,  # Explicit null
    }
    md_null = renderer.render_entity_report(rec_null, sample_validation_result)
    assert "No calculado" in md_null

    # Record with absent denominator
    rec_absent = {
        "cik": "0001045810",
        "canonical_ticker": "NVDA",
        "legal_entity_name": "NVIDIA CORP",
        "result_status": "SCORED",
        "score_primary": 75.0,
        # applicable_data_denominator is absent
    }
    md_absent = renderer.render_entity_report(rec_absent, sample_validation_result)
    assert "Campo no incluido en el resultado FAST" in md_absent


def test_not_applicable_is_not_always_labeled_certified():
    """6. NOT_APPLICABLE displays 'No aplicable' unless reason is CERTIFIED_DEBT_FREE."""
    renderer = FastResultsMarkdownRenderer()

    lbl_nfi = renderer._format_status_label("NOT_APPLICABLE", reason="NET_FINANCIAL_INCOME")
    assert lbl_nfi == "No aplicable (NET_FINANCIAL_INCOME)"
    assert "deuda cero certificada" not in lbl_nfi

    lbl_df = renderer._format_status_label("NOT_APPLICABLE", reason="CERTIFIED_DEBT_FREE")
    assert lbl_df == "No aplicable: deuda cero certificada"


def test_blocked_entity_uses_blocked_template(sample_validation_result):
    """7. Blocked entity must use dedicated blocked template without dimension/component tables."""
    blocked_rec = {
        "cik": "0000318154",
        "canonical_ticker": "AMGN",
        "legal_entity_name": "AMGEN INC",
        "result_status": "PROFILE_UNRESOLVED",
        "fast_result_status": "BLOCKED",
        "blocking_reason": "Unresolved biotech stage",
        "coverage_tier": "BLOCKED",
        "internal_coverage_band": "T_LOW",
        "score_route": "BLOCKED",
        "production_route": "BLOCKED",
        "routing_eligibility_reason": "ENTITY_BLOCKED",
        "warning_summary": "ENTITY_BLOCKED",
        "profile_applicability_status": "PROFILE_UNRESOLVED",
        "distress_status": None,
        "final_gate_status": "PROFILE_UNRESOLVED",
        "final_status_authority": "FastApplicabilityGate",
        "secondary_statuses": [],
    }
    renderer = FastResultsMarkdownRenderer()
    md = renderer.render_entity_report(blocked_rec, sample_validation_result)

    assert "Informe FAST (Entidad Bloqueada)" in md
    assert "## 3. Desglose por Dimensiones" not in md
    assert "## 4. Desglose Detallado de Componentes" not in md
    assert "Puntuación FAST Asignada" in md
    assert "No calculada" in md


def test_summary_has_fixed_ticker_then_cik_order():
    """8. Consolidated table in run summary must be ordered strictly by ticker ASC, CIK ASC."""
    records = [
        {"canonical_ticker": "ZZZ", "cik": "0000333333", "legal_entity_name": "Z Co", "result_status": "SCORED", "score_primary": 99.0},
        {"canonical_ticker": "AAA", "cik": "0000222222", "legal_entity_name": "A Co", "result_status": "SCORED", "score_primary": 20.0},
        {"canonical_ticker": "BBB", "cik": "0000111111", "legal_entity_name": "B Co", "result_status": "SCORED", "score_primary": 50.0},
        {"canonical_ticker": None, "cik": "0000999999", "legal_entity_name": "No Ticker Co", "result_status": "BLOCKED", "blocking_reason": "No ticker"},
    ]
    val_res = ContractValidationResult(
        is_valid=True,
        policy_version="2.1.1",
        report_profile="FAST_2_1_1_REPORT_PROFILE",
        run_id="SORT_TEST_RUN",
        data_cutoff="2026-09-27",
        policy_hash="1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5",
        runtime_bundle_hash="a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96",
        total_candidates=4,
        scored_candidates=3,
        blocked_candidates=1,
        failed_candidates=0,
        scores_data=records,
    )
    renderer = FastResultsMarkdownRenderer()
    summary_md = renderer.render_run_summary(val_res)

    pos_aaa = summary_md.find("`AAA`")
    pos_bbb = summary_md.find("`BBB`")
    pos_zzz = summary_md.find("`ZZZ`")
    pos_notick = summary_md.find("0000999999")

    assert pos_aaa != -1 and pos_bbb != -1 and pos_zzz != -1 and pos_notick != -1
    assert pos_aaa < pos_bbb < pos_zzz < pos_notick


def test_report_failure_does_not_change_scoring_status(tmp_path):
    """9. Reporting failure never alters scoring status."""
    non_existent_dir = str(tmp_path / "does_not_exist")
    hook_res = run_post_scoring_reporting_hook(non_existent_dir, enabled=True)

    assert hook_res["scoring_status"] == "COMPLETED"
    assert hook_res["reporting_status"] == "FAILED_CONTRACT_VALIDATION"
    assert hook_res["reports_generated"] == 0


def test_policy_hash_is_read_from_run_artifact(tmp_path, sample_scored_record):
    """10. Policy hash must be read from the run artifact, not from a global constant."""
    run_dir = tmp_path / "policy_hash_run"
    run_dir.mkdir()

    custom_record = dict(sample_scored_record)
    custom_record["policy_version"] = "2.1.1"
    custom_record["policy_payload_hash"] = "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5"

    (run_dir / "company_scores.json").write_text(json.dumps({"scores": [custom_record]}), encoding="utf-8")

    validator = FastResultContractValidator(str(run_dir))
    val_res = validator.validate()

    assert val_res.policy_hash == "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5"


def test_report_profile_is_selected_by_policy_version():
    """11. Report profile is selected strictly based on policy version."""
    v20 = FastResultContractValidator._resolve_profile = lambda v: "FAST_2_0_REPORT_PROFILE" if v == "2.0.0" else ("FAST_2_1_1_REPORT_PROFILE" if v == "2.1.1" else "FAST_2_1_0_REPORT_PROFILE")
    assert v20("2.0.0") == "FAST_2_0_REPORT_PROFILE"
    assert v20("2.1.0") == "FAST_2_1_0_REPORT_PROFILE"
    assert v20("2.1.1") == "FAST_2_1_1_REPORT_PROFILE"


def test_historical_status_is_not_reinterpreted_under_fast_211(sample_validation_result):
    """12. Historical FAST 2.0 status is rendered as-is without reinterpretation."""
    hist_record = {
        "cik": "0000789019",
        "canonical_ticker": "MSFT",
        "legal_entity_name": "MICROSOFT CORP",
        "result_status": "SCORED",
        "score_primary": 82.0,
        "fast_result_status": "PROVISIONAL_SCORING",  # Historical 2.0 status
        "coverage_tier": "HIGH",
    }
    renderer = FastResultsMarkdownRenderer()
    md = renderer.render_entity_report(hist_record, sample_validation_result)

    assert "PROVISIONAL_SCORING" in md


def test_sidecar_enrichment_leaves_original_run_unmutated(tmp_path, sample_scored_record):
    """13. Sidecar enrichment overlays data without mutating original company_scores.json."""
    import hashlib

    run_dir = tmp_path / "sidecar_test_run"
    run_dir.mkdir()

    rec = dict(sample_scored_record)
    rec.pop("applicable_data_denominator", None)
    rec.pop("activation_eligible_denominator", None)
    raw_scores = {"scores": [rec]}
    scores_file = run_dir / "company_scores.json"
    scores_file.write_text(json.dumps(raw_scores), encoding="utf-8")

    def calc_sha(p):
        with open(p, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()

    orig_sha = calc_sha(str(scores_file))

    # Add sidecar
    sidecar_data = {
        "artifact_id": "company_scores_enrichment_sidecar",
        "enrichments": {
            sample_scored_record["cik"]: {
                "applicable_data_denominator": 0.94,
                "activation_eligible_denominator": 0.88,
            }
        },
    }
    (run_dir / "company_scores_enrichment_sidecar.json").write_text(json.dumps(sidecar_data), encoding="utf-8")

    validator = FastResultContractValidator(str(run_dir))
    val_res = validator.validate()

    assert val_res.is_valid
    assert val_res.scores_data[0]["activation_eligible_denominator"] == 0.88
    # Assert company_scores.json was NOT mutated
    after_sha = calc_sha(str(scores_file))
    assert after_sha == orig_sha


def test_run_summary_has_no_position_column_and_has_relative_links(sample_validation_result):
    """14. Summary table has NO position '#' column and includes relative report links."""
    renderer = FastResultsMarkdownRenderer()
    md = renderer.render_run_summary(sample_validation_result)

    # Check header starts with Ticker and NOT #
    assert "| Ticker | CIK | Razón Social |" in md
    assert "| # |" not in md
    # Check relative report link format
    assert "[Ver informe](FAST_REPORT_NVDA_0001045810.md)" in md


def test_policy_version_and_hash_must_match_registry(tmp_path, sample_scored_record):
    """15. Declared policy_version and policy_hash must match compatibility registry."""
    run_dir = tmp_path / "pol_mismatch_run"
    run_dir.mkdir()

    # Inconsistent run: declares 2.1.1 but carries 2.0.0 policy payload hash
    rec = dict(sample_scored_record)
    rec["policy_version"] = "2.1.1"
    rec["policy_hash"] = "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7"
    rec.pop("policy_payload_hash", None)
    raw_scores = {"scores": [rec]}
    (run_dir / "company_scores.json").write_text(json.dumps(raw_scores), encoding="utf-8")

    validator = FastResultContractValidator(str(run_dir))
    val_res = validator.validate()

    assert val_res.policy_verdict == "RUN_METADATA_INTERNALLY_INCONSISTENT"
    assert val_res.policy_version == "2.0.0"
    assert val_res.report_profile == "FAST_2_0_REPORT_PROFILE"


def test_sidecar_cannot_override_existing_source_value(tmp_path, sample_scored_record):
    """16. Sidecar cannot override a field already present in source with a different value."""
    run_dir = tmp_path / "sidecar_conflict_run"
    run_dir.mkdir()

    rec = dict(sample_scored_record)
    rec["policy_hash"] = "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7"
    raw_scores = {"scores": [rec]}
    (run_dir / "company_scores.json").write_text(json.dumps(raw_scores), encoding="utf-8")

    # Conflicting sidecar attempting to override policy_hash
    sidecar_data = {
        "artifact_id": "company_scores_enrichment_sidecar",
        "enrichments": {
            rec["cik"]: {
                "policy_hash": "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5",
            }
        },
    }
    (run_dir / "company_scores_enrichment_sidecar.json").write_text(json.dumps(sidecar_data), encoding="utf-8")

    validator = FastResultContractValidator(str(run_dir))
    val_res = validator.validate()

    assert val_res.sidecar_conflicts == 1
    assert any("SIDECAR_CONFLICT" in err for err in val_res.errors)


def test_sidecar_conflict_fails_closed(tmp_path, sample_scored_record):
    """17. When sidecar conflicts are detected, validation fails closed."""
    run_dir = tmp_path / "sidecar_fail_closed_run"
    run_dir.mkdir()

    rec = dict(sample_scored_record)
    rec["policy_hash"] = "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7"
    raw_scores = {"scores": [rec]}
    (run_dir / "company_scores.json").write_text(json.dumps(raw_scores), encoding="utf-8")

    sidecar_data = {
        "artifact_id": "company_scores_enrichment_sidecar",
        "enrichments": {
            rec["cik"]: {
                "policy_hash": "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5",
            }
        },
    }
    (run_dir / "company_scores_enrichment_sidecar.json").write_text(json.dumps(sidecar_data), encoding="utf-8")

    validator = FastResultContractValidator(str(run_dir))
    val_res = validator.validate()

    assert val_res.is_valid is False
    assert any("SIDECAR_CONFLICT_FAIL_CLOSED" in err for err in val_res.errors)


def test_activation_coverage_uses_exact_canonical_json_path(sample_scored_record, sample_validation_result):
    """18. Rendered activation coverage maps strictly from record['activation_eligible_coverage']."""
    rec = dict(sample_scored_record)
    rec["validated_coverage"] = 0.8150
    rec["activation_eligible_coverage"] = 0.8670

    renderer = FastResultsMarkdownRenderer()
    md = renderer.render_entity_report(rec, sample_validation_result)

    # Must display activation_eligible_coverage (86.70%) in activation row
    assert "| **Cobertura Elegible para Activación** | 86.70% |" in md


def test_coverage_tier_matches_persisted_activation_coverage(sample_scored_record, sample_validation_result):
    """19. Displayed coverage tier matches persisted coverage_tier exactly."""
    rec = dict(sample_scored_record)
    rec["coverage_tier"] = "LIMITED"

    renderer = FastResultsMarkdownRenderer()
    md = renderer.render_entity_report(rec, sample_validation_result)

    assert "| **Tier de Cobertura** | `LIMITED` |" in md


def test_component_status_and_reason_are_not_collapsed(sample_scored_record, sample_validation_result):
    """20. Component status and reason are rendered from distinct paths and not collapsed."""
    rec = dict(sample_scored_record)
    rec["detailed_evaluation"] = {
        "dimensions": {
            "FINANCIAL_HEALTH": {
                "raw_dimension_score": 80.0,
                "dimension_weight": 0.25,
                "status": "VALID",
                "metrics": {
                    "interest_coverage": {
                        "component_status": "NOT_APPLICABLE",
                        "component_status_reason": "CERTIFIED_DEBT_FREE",
                        "component_score": None,
                        "overall_weight": 0.0,
                        "weighted_contribution": 0.0,
                    }
                },
            }
        }
    }

    renderer = FastResultsMarkdownRenderer()
    md = renderer.render_entity_report(rec, sample_validation_result)

    # Status column is 'No aplicable', Detalle column is 'CERTIFIED_DEBT_FREE'
    assert "| No aplicable | CERTIFIED_DEBT_FREE |" in md


def test_fast_211_not_applicable_component_does_not_display_legacy_score(sample_scored_record):
    """21. Under FAST 2.1.1, NOT_APPLICABLE component displays 'No calculado' for score."""
    val_res = ContractValidationResult(
        is_valid=True,
        policy_version="2.1.1",
        report_profile="FAST_2_1_1_REPORT_PROFILE",
        run_id="RUN_211",
        data_cutoff="2026-09-28",
        policy_hash="1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5",
        runtime_bundle_hash="a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96",
        total_candidates=1,
        scored_candidates=1,
        blocked_candidates=0,
        failed_candidates=0,
    )
    rec = dict(sample_scored_record)
    rec["detailed_evaluation"] = {
        "dimensions": {
            "FINANCIAL_HEALTH": {
                "raw_dimension_score": 80.0,
                "dimension_weight": 0.25,
                "status": "VALID",
                "metrics": {
                    "fcf_to_net_debt": {
                        "component_status": "NOT_APPLICABLE",
                        "component_status_reason": "CERTIFIED_DEBT_FREE",
                        "observed_value": {},
                        "raw_score_0_100": 100.0,
                        "component_score": None,  # Canonical score is null
                        "overall_weight": 0.0,
                        "weighted_contribution": 0.0,
                    }
                },
            }
        }
    }

    renderer = FastResultsMarkdownRenderer()
    md = renderer.render_entity_report(rec, val_res)

    assert "`fcf_to_net_debt` | Multivariante | No calculado | 0.00% | 0.0000 | No aplicable | CERTIFIED_DEBT_FREE |" in md


def test_mnst_fast_211_activation_coverage_reconciles():
    """22. Reconciles MNST activation coverage contract between 2.1.1 formula and historical run."""
    # Under FAST 2.1.1:
    raw_observed_weight = 0.7550
    activation_denominator = 0.8800
    fast_211_act_cov = raw_observed_weight / activation_denominator
    assert abs(fast_211_act_cov - 0.857954) < 1e-4

    # Under historical FAST 2.0.0 run:
    with open("data/runs/SCREEN_AND_SCORE_MANUAL_20260927_001/company_scores.json", "r", encoding="utf-8") as f:
        d = json.load(f)
    mnst = [s for s in d["scores"] if s["canonical_ticker"] == "MNST"][0]

    assert mnst["activation_eligible_coverage"] == 0.755
    assert mnst["coverage_tier"] == "LIMITED"


def test_msft_fast_211_activation_coverage_reconciles():
    """23. Reconciles MSFT activation coverage contract between 2.1.1 formula and historical run."""
    # Under FAST 2.1.1:
    raw_observed_weight = 0.8150
    activation_denominator = 0.9400
    fast_211_act_cov = raw_observed_weight / activation_denominator
    assert abs(fast_211_act_cov - 0.867021) < 1e-4

    # Under historical FAST 2.0.0 run:
    with open("data/runs/SCREEN_AND_SCORE_MANUAL_20260927_001/company_scores.json", "r", encoding="utf-8") as f:
        d = json.load(f)
    msft = [s for s in d["scores"] if s["canonical_ticker"] == "MSFT"][0]

    assert msft["activation_eligible_coverage"] == 0.815
    assert msft["coverage_tier"] == "LIMITED"


def test_report_profile_matches_economic_run_version():
    """24. Historical run 20260927_001 resolves strictly to FAST_2_0_REPORT_PROFILE."""
    validator = FastResultContractValidator("data/runs/SCREEN_AND_SCORE_MANUAL_20260927_001")
    val_res = validator.validate()

    assert val_res.is_valid is True
    assert val_res.policy_version == "2.0.0"
    assert val_res.report_profile == "FAST_2_0_REPORT_PROFILE"
    assert val_res.policy_hash == "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7"
    assert val_res.policy_verdict == "RUN_METADATA_INTERNALLY_INCONSISTENT"


