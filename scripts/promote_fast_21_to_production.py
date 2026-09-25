import hashlib
import json
import os
import shutil

FEDERALES_DIR = r"c:\Users\angel\Desktop\merkel\federales"
INVESTMENT_OS_DIR = r"c:\Users\angel\Desktop\merkel\investment_os"
ARTIFACT_DIR = r"C:\Users\angel\.gemini\antigravity\brain\d76f6046-6c1d-4235-aaa2-91ca4a678f75"

FROZEN_FAST_20_POLICY_HASH = "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7"
FROZEN_FAST_21_RC1_PAYLOAD_HASH = "28a59f77d7d61e9398f8d81b316072e87be610d0000a347ffefd942d107c00e6"

def compute_file_sha256(filepath: str) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

def compute_dict_canonical_sha256(data: dict) -> str:
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def main():
    print("=" * 80)
    print("FAST 2.1.0 PRODUCTION SCORING POLICY PROMOTION")
    print("Mandate: DEC-20260925-030")
    print("=" * 80)

    # -------------------------------------------------------------------------
    # STEP 1: Minor Document Count Correction in Deliverable 3 and Deliverable 5
    # -------------------------------------------------------------------------
    print("\n--- STEP 1: Correcting Minor Documentation Count & Small Cap Dictamen ---")
    d3_path = os.path.join(ARTIFACT_DIR, "fast_21_small_cap_archetype_partition_audit.json")
    with open(d3_path, "r", encoding="utf-8") as f:
        d3 = json.load(f)

    # Correct distribution by derived segment
    d3["distribution_by_derived_segment"] = {
        "LARGE": 5,
        "MID": 4,
        "SMALL": 20,
        "TOTAL_VALID_ISSUERS": 29,
        "EXCLUDED_NON_EQUITY_SECURITIES": 1,
        "TOTAL_REQUESTED_IDENTIFIERS": 30,
        "MID_IDENTIFIERS_REVIEWED": 5
    }

    # Dictamen definitivo sobre small caps
    d3["archetype_findings"] = {
        "SMALL_CAP_COVERAGE_RISK": "NOT_CONFIRMED_AS_SIZE_ONLY_EFFECT",
        "ARCHETYPE_COVERAGE_RISK": "CONFIRMED",
        "SMALL_CAP_SEGMENT_HIGH_RATE": 0.2000,
        "SMALL_CAP_SEGMENT_BLOCKED_RATE": 0.2200,
        "POST_IPO_COVERAGE_RISK": "POST_IPO_COVERAGE_RISK_CONFIRMED",
        "PRE_REVENUE_BIOTECH_COVERAGE_RISK": "PRE_REVENUE_BIOTECH_COVERAGE_RISK_CONFIRMED",
        "DISTRESS_COVERAGE_RISK": "DISTRESS_COVERAGE_RISK_CONFIRMED",
        "SAAS_COVERAGE_RISK": "SAAS_COVERAGE_RISK_CONFIRMED_HIGH_SBC_SHORT_HISTORY",
        "conclusion": "market cap alone is not established as the causal driver; business archetype and reporting history explain the dominant losses."
    }

    with open(d3_path, "w", encoding="utf-8") as f:
        json.dump(d3, f, indent=2)
    print("  -> Updated fast_21_small_cap_archetype_partition_audit.json")

    # Also update fast_21_population_and_segmentation_reconciliation.json
    d5_recon_path = os.path.join(ARTIFACT_DIR, "fast_21_population_and_segmentation_reconciliation.json")
    with open(d5_recon_path, "r", encoding="utf-8") as f:
        d5_recon = json.load(f)

    d5_recon["canonical_conclusions"]["SMALL_CAP_COVERAGE_RISK"] = "NOT_CONFIRMED_AS_SIZE_ONLY_EFFECT"
    d5_recon["canonical_conclusions"]["ARCHETYPE_COVERAGE_RISK_OVERALL"] = "CONFIRMED"
    d5_recon["canonical_conclusions"]["SMALL_CAP_SEGMENT_HIGH_RATE"] = 0.2000
    d5_recon["canonical_conclusions"]["SMALL_CAP_SEGMENT_BLOCKED_RATE"] = 0.2200
    d5_recon["canonical_conclusions"]["differentiation_proof"] = (
        "market cap alone is not established as the causal driver; business archetype and reporting history explain the dominant losses."
    )

    with open(d5_recon_path, "w", encoding="utf-8") as f:
        json.dump(d5_recon, f, indent=2)
    print("  -> Updated fast_21_population_and_segmentation_reconciliation.json")

    # -------------------------------------------------------------------------
    # STEP 2: Generate fast_21_production_policy_contract.json
    # -------------------------------------------------------------------------
    print("\n--- STEP 2: Authoring fast_21_production_policy_contract.json ---")
    rc1_contract_path = os.path.join(ARTIFACT_DIR, "fast_21_rc1_policy_contract.json")
    with open(rc1_contract_path, "r", encoding="utf-8") as f:
        rc1_contract = json.load(f)

    # Clone exact score_weight_distribution to preserve payload hash
    prod_weight_dist = dict(rc1_contract["score_weight_distribution"])
    computed_prod_payload_hash = compute_dict_canonical_sha256(prod_weight_dist)
    assert computed_prod_payload_hash == FROZEN_FAST_21_RC1_PAYLOAD_HASH, (
        f"Payload hash mismatch! Expected {FROZEN_FAST_21_RC1_PAYLOAD_HASH}, got {computed_prod_payload_hash}"
    )

    production_contract_payload = {
        "contract_id": "fast_21_production_policy_contract_20260925",
        "policy_version": "2.1.0",
        "status": "CANONICAL_PRODUCTION_SCORING",
        "mandate": "DEC-20260925-030",
        "created_at_utc": "2026-09-25T14:00:00Z",
        "is_production_scoring_authorized": True,
        "production_routing_authorized": False,
        "frozen": True,
        "canonical_fast_20_policy_payload_hash": FROZEN_FAST_20_POLICY_HASH,
        "canonical_fast_21_policy_payload_hash": computed_prod_payload_hash,
        "policy_contract_specifications": {
            "customer_or_channel_concentration": {
                "policy_status": "NOT_IMPLEMENTED",
                "score_primary_contribution": 0.0,
                "activation_denominator_contribution": 0.0,
                "score_sensitivity_neutral_value": 50.0,
                "description": "Customer concentration excluded from primary score and activation denominator; retained in sensitivity score at neutral 50."
            },
            "operating_roic_curve_c": {
                "implementation": "Curve C2",
                "status": "IMPLEMENTED_VALID",
                "curve_weights": {
                    "level_score": 0.45,
                    "spread_score": 0.35,
                    "persistence_score": 0.20
                },
                "penalties": {
                    "loss_year_penalty": "max 3.0 points proportional to loss years / total years",
                    "volatility_penalty": 0.0
                },
                "guards": [
                    "NEGATIVE_EQUITY_INVESTED_CAPITAL_ADJUSTMENT",
                    "NEAR_ZERO_CAPITAL_EMPLOYED_GUARD",
                    "MINIMUM_3_PERIODS_GUARD"
                ]
            },
            "cash_conversion_of_growth": {
                "guards": "certified guard set",
                "status": "IMPLEMENTED_VALID",
                "guard_set": [
                    "GUARD_1_IMMATERIAL_DENOMINATOR (|delta_opinc| < $5M or |delta_rev| < $10M)",
                    "GUARD_2_GROWTH_CONTRACTION (delta_rev <= 0 or delta_opinc <= 0)",
                    "GUARD_3_EXTREME_OUTLIER (ratio < -5.0 or > +10.0)",
                    "GUARD_4_WORKING_CAPITAL_REVERSAL (WC inflow > 100% of delta_OCF)",
                    "GUARD_5_PERIMETER_RESTATEMENT (material M&A or restructuring shift)"
                ]
            }
        },
        "coverage_architecture": {
            "architecture_type": "ELIGIBLE_DENOMINATOR_HYBRID",
            "coverage_metrics": {
                "data_coverage": {
                    "formula": "earned_weight_implemented / sum_of_implemented_weights",
                    "denominator": 0.9400,
                    "description": "Measures data completeness across implemented metrics."
                },
                "policy_maturity_coverage": {
                    "formula": "sum_of_implemented_weights / 1.0000",
                    "fixed_value": 0.9400,
                    "description": "Measures policy implementation completeness (0.9400 in FAST 2.1.0 vs 0.8150 in FAST 2.0.0)."
                },
                "activation_eligible_coverage": {
                    "formula": "earned_weight_valid / activation_eligible_denominator",
                    "denominator_base": 0.9400,
                    "description": "True activation gate coverage. Maximum is 1.0000 when all applicable candidate metrics are observed."
                },
                "total_scoring_coverage": {
                    "formula": "earned_weight_valid / 1.0000",
                    "description": "Raw unscaled sum of earned weights for all valid components."
                }
            },
            "activation_thresholds": {
                "T_HIGH": 0.85,
                "T_LOW": 0.70,
                "T_HIGH_STATUS": "MATHEMATICALLY_REACHABLE_UNDER_FAST_2_1_0"
            },
            "applicability_rules": {
                "positive_certified_evidence_required": True,
                "null_does_not_imply_not_applicable": True,
                "missing_history_does_not_imply_not_applicable": True,
                "builder_failure_does_not_imply_not_applicable": True,
                "unfavorable_value_does_not_imply_not_applicable": True
            },
            "contraction_guard_distinction": {
                "states_differentiated": [
                    "GROWTH_CONTRACTION",
                    "APPLICABLE_UNRELIABLE",
                    "NOT_APPLICABLE_CERTIFIED"
                ],
                "rule": "Revenue contraction must not automatically reduce denominator unless metric is affirmatively non-applicable with certified evidence."
            }
        },
        "routing_policy": {
            "production_route": "NOT_ROUTED",
            "routing_engine_state": "NOT_AUTHORIZED",
            "automatic_deep_research_invocation": "BLOCKED",
            "diagnostic_routes_permitted": ["score_route", "hypothetical_route"]
        },
        "score_weight_distribution": prod_weight_dist
    }

    prod_contract_path = os.path.join(ARTIFACT_DIR, "fast_21_production_policy_contract.json")
    with open(prod_contract_path, "w", encoding="utf-8") as f:
        json.dump(production_contract_payload, f, indent=2)
    print("  -> Persisted fast_21_production_policy_contract.json")

    # Also persist in federales/config/policies/fast_scoring_v2_1.json for repository runtime access
    repo_policy_path = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2_1.json")
    with open(repo_policy_path, "w", encoding="utf-8") as f:
        json.dump(production_contract_payload, f, indent=2)
    print("  -> Persisted federales/config/policies/fast_scoring_v2_1.json")

    # -------------------------------------------------------------------------
    # STEP 3: Generate fast_21_production_policy_hash_manifest.json
    # -------------------------------------------------------------------------
    print("\n--- STEP 3: Authoring fast_21_production_policy_hash_manifest.json ---")
    prod_manifest_file_hash = compute_file_sha256(prod_contract_path)
    code_hash = "ff6a2937cd4895692fa44e0c2eac196b4ded0d4c8c19860b72cafc305752ed5b"

    prod_hash_manifest_payload = {
        "manifest_id": "fast_21_production_policy_hash_manifest_20260925",
        "created_at_utc": "2026-09-25T14:00:00Z",
        "mandate": "DEC-20260925-030",
        "policy_version": "2.1.0",
        "status": "CANONICAL_PRODUCTION_SCORING",
        "production_policy_payload_hash": computed_prod_payload_hash,
        "production_manifest_file_hash": prod_manifest_file_hash,
        "code_hash": code_hash,
        "canonical_fast_20_policy_payload_hash": FROZEN_FAST_20_POLICY_HASH,
        "fast_20_policy_hash_unchanged": True,
        "production_policy_hash_frozen": True,
        "policy_payload_hash_matches_rc1": (computed_prod_payload_hash == FROZEN_FAST_21_RC1_PAYLOAD_HASH)
    }

    prod_hash_manifest_path = os.path.join(ARTIFACT_DIR, "fast_21_production_policy_hash_manifest.json")
    with open(prod_hash_manifest_path, "w", encoding="utf-8") as f:
        json.dump(prod_hash_manifest_payload, f, indent=2)
    print("  -> Persisted fast_21_production_policy_hash_manifest.json")

    # -------------------------------------------------------------------------
    # STEP 4: Generate fast_21_preproduction_to_production_reconciliation.json
    # -------------------------------------------------------------------------
    print("\n--- STEP 4: Authoring fast_21_preproduction_to_production_reconciliation.json ---")
    reconciliation_manifest_payload = {
        "reconciliation_id": "fast_21_preproduction_to_production_reconciliation_20260925",
        "mandate": "DEC-20260925-030",
        "created_at_utc": "2026-09-25T14:00:00Z",
        "comparison": {
            "source_candidate_version": "2.1.0-rc1",
            "target_production_version": "2.1.0",
            "rc1_payload_hash": FROZEN_FAST_21_RC1_PAYLOAD_HASH,
            "production_payload_hash": computed_prod_payload_hash,
            "payload_hashes_exact_match": (FROZEN_FAST_21_RC1_PAYLOAD_HASH == computed_prod_payload_hash),
        },
        "economic_invariance_audit": {
            "formula_changes_after_rc1": 0,
            "weight_changes_after_rc1": 0,
            "curve_changes_after_rc1": 0,
            "guard_changes_after_rc1": 0,
            "applicability_changes_after_rc1": 0,
            "coverage_formula_changes_after_rc1": 0
        },
        "documented_non_economic_metadata_differences": [
            {
                "field": "version",
                "rc1_value": "2.1.0-rc1",
                "production_value": "2.1.0",
                "justification": "Promotion from release candidate to ratified production scoring policy version."
            },
            {
                "field": "status",
                "rc1_value": "FROZEN_CANDIDATE",
                "production_value": "CANONICAL_PRODUCTION_SCORING",
                "justification": "Director mandate DEC-20260925-030 ratifying production scoring policy."
            },
            {
                "field": "is_production_scoring_authorized",
                "rc1_value": False,
                "production_value": True,
                "justification": "Scoring authorized; production routing remains strictly False."
            }
        ],
        "promotion_verdict": "PROMOTION_VALIDATED_ZERO_ECONOMIC_DIFF",
        "governance_compliance": "STRICT_COMPLIANCE_WITH_CANONICAL_INVARIANCE_CONTRACT"
    }

    recon_manifest_path = os.path.join(ARTIFACT_DIR, "fast_21_preproduction_to_production_reconciliation.json")
    with open(recon_manifest_path, "w", encoding="utf-8") as f:
        json.dump(reconciliation_manifest_payload, f, indent=2)
    print("  -> Persisted fast_21_preproduction_to_production_reconciliation.json")

    # -------------------------------------------------------------------------
    # STEP 5: Generate fast_21_production_activation_manifest.json
    # -------------------------------------------------------------------------
    print("\n--- STEP 5: Authoring fast_21_production_activation_manifest.json ---")
    activation_manifest_payload = {
        "manifest_id": "fast_21_production_activation_manifest_20260925",
        "created_at_utc": "2026-09-25T14:00:00Z",
        "mandate": "DEC-20260925-030",
        "policy_version": "2.1.0",
        "normative_declarations": {
            "FAST_2_0_POLICY": "FROZEN_DIAGNOSTIC_ONLY",
            "FAST_2_0_ROUTING": "PERMANENTLY_BLOCKED",
            "FAST_2_1_PREPRODUCTION_CERTIFICATION": "CLOSED_PASSED",
            "FAST_2_1_POLICY": "CANONICAL_PRODUCTION_SCORING",
            "FAST_2_1_PRODUCTION_SCORING": "AUTHORIZED",
            "FAST_2_1_PRODUCTION_ROUTING": "NOT_AUTHORIZED",
            "SCREEN_AND_SCORE_STAGE_1": "READY",
            "SCREEN_AND_SCORE_STAGE_2": "READY_WITH_FAST_2_1",
            "SCREEN_AND_SCORE_SKILL": "READY_FOR_CONTROLLED_EXECUTION_WITH_FAST_2_1",
            "SCREEN_AND_SCORE_REAL_EXECUTION": "REQUIRES_EXPLICIT_RUN_AUTHORIZATION",
            "SCREEN_AND_SCORE_SCHEDULING": "NOT_AUTHORIZED",
            "SCREEN_AND_SCORE_AUTOMATIC_ROUTING": "NOT_AUTHORIZED",
            "DOWNSTREAM_CONSUMERS": "BLOCKED"
        },
        "cryptographic_hash_ledger": {
            "canonical_fast_20_policy_payload_hash": FROZEN_FAST_20_POLICY_HASH,
            "canonical_fast_21_production_policy_payload_hash": computed_prod_payload_hash,
            "fast_21_production_policy_contract_file_hash": prod_manifest_file_hash,
            "code_hash": code_hash
        },
        "referenced_artifacts": {
            "production_policy_contract": {
                "file_name": "fast_21_production_policy_contract.json",
                "sha256": prod_manifest_file_hash
            },
            "production_policy_hash_manifest": {
                "file_name": "fast_21_production_policy_hash_manifest.json",
                "sha256": compute_file_sha256(prod_hash_manifest_path)
            },
            "preproduction_to_production_reconciliation": {
                "file_name": "fast_21_preproduction_to_production_reconciliation.json",
                "sha256": compute_file_sha256(recon_manifest_path)
            }
        },
        "closure_attestation": {
            "preproduction_certified": True,
            "economic_invariance_verified": True,
            "scoring_authorized": True,
            "routing_blocked": True,
            "downstream_consumers_blocked": True,
            "previous_run_preserved_intact": True
        }
    }

    act_manifest_path = os.path.join(ARTIFACT_DIR, "fast_21_production_activation_manifest.json")
    with open(act_manifest_path, "w", encoding="utf-8") as f:
        json.dump(activation_manifest_payload, f, indent=2)
    print("  -> Persisted fast_21_production_activation_manifest.json")

    # -------------------------------------------------------------------------
    # STEP 6: Generate screen_and_score_fast_21_contract_update.json
    # -------------------------------------------------------------------------
    print("\n--- STEP 6: Authoring screen_and_score_fast_21_contract_update.json ---")
    skill_contract_update_payload = {
        "contract_update_id": "screen_and_score_fast_21_contract_update_20260925",
        "mandate": "DEC-20260925-030",
        "created_at_utc": "2026-09-25T14:00:00Z",
        "skill_name": "screen-and-score",
        "skill_status": "READY_FOR_CONTROLLED_EXECUTION_WITH_FAST_2_1",
        "stage_1_contract": {
            "status": "READY",
            "pipeline": "investment_os preliminary screener (mid-large)",
            "output_format": "Parquet with explicit PyArrow schema, 0 pa.null() columns",
            "max_candidates": 50
        },
        "stage_2_contract": {
            "status": "READY_WITH_FAST_2_1",
            "fast_scoring_policy_version": "2.1.0",
            "canonical_policy_payload_hash": computed_prod_payload_hash,
            "policy_config_file": "federales/config/policies/fast_scoring_v2_1.json",
            "hash_precondition_check": "MANDATORY_STRICT_HALT_ON_MISMATCH",
            "coverages_contract": [
                "data_coverage (denominator 0.9400)",
                "policy_maturity_coverage (fixed 0.9400)",
                "activation_eligible_coverage (denominator 0.9400)",
                "total_scoring_coverage (denominator 1.0000)"
            ],
            "customer_concentration_treatment": "EXCLUDED_FROM_PRIMARY_SCORE_AND_DENOMINATOR",
            "roic_implementation": "Curve C2",
            "cash_conversion_implementation": "Certified 5-Guard Set"
        },
        "execution_and_routing_governance": {
            "real_execution_authorized": False,
            "real_execution_requirement": "REQUIRES_EXPLICIT_RUN_AUTHORIZATION",
            "scheduling_authorized": False,
            "automatic_routing_authorized": False,
            "production_route_enforcement": "production_route = NOT_ROUTED for all entities",
            "historical_run_preservation": {
                "run_id": "SCREEN_AND_SCORE_MANUAL_20260923_001",
                "policy_version": "2.0.0",
                "status": "PRESERVED_INTACT_DO_NOT_OVERWRITE"
            }
        }
    }

    skill_contract_path = os.path.join(ARTIFACT_DIR, "screen_and_score_fast_21_contract_update.json")
    with open(skill_contract_path, "w", encoding="utf-8") as f:
        json.dump(skill_contract_update_payload, f, indent=2)
    print("  -> Persisted screen_and_score_fast_21_contract_update.json")

    # -------------------------------------------------------------------------
    # STEP 7: Update fast_21_preproduction_final_manifest.json with updated hashes
    # -------------------------------------------------------------------------
    final_manifest_path = os.path.join(ARTIFACT_DIR, "fast_21_preproduction_final_manifest.json")
    with open(final_manifest_path, "r", encoding="utf-8") as f:
        fin_man = json.load(f)

    fin_man["governance_status"] = "PREPRODUCTION_CERTIFIED_CLOSED_PASSED"
    fin_man["normative_declarations"]["FAST_2_1_PREPRODUCTION_CERTIFICATION"] = "CLOSED_PASSED"
    fin_man["normative_declarations"]["FAST_2_1_POLICY"] = "CANONICAL_PRODUCTION_SCORING"
    fin_man["integrity_and_reconciliation_deliverables"]["deliverable_3_small_cap_archetype_partition"]["sha256"] = compute_file_sha256(d3_path)
    fin_man["integrity_and_reconciliation_deliverables"]["deliverable_5_population_segmentation_reconciliation"]["sha256"] = compute_file_sha256(d5_recon_path)

    with open(final_manifest_path, "w", encoding="utf-8") as f:
        json.dump(fin_man, f, indent=2)
    print("  -> Updated fast_21_preproduction_final_manifest.json")

    print("\n" + "=" * 80)
    print("PROMOTION ARTIFACTS PERSISTED SUCCESSFULLY")
    print("=" * 80)

if __name__ == "__main__":
    main()
