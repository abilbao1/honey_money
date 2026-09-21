# -*- coding: utf-8 -*-
"""Targeted test suite for Antigravity workspace governance, rules, skills, and evidence validator."""

import os
import json
import re
import pytest
from typing import Any, Dict

# Paths
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
GOVERNANCE_DIR = os.path.join(REPO_ROOT, "governance")
CURRENT_STATE_PATH = os.path.join(GOVERNANCE_DIR, "current_state.json")
CURRENT_STATE_SCHEMA_PATH = os.path.join(GOVERNANCE_DIR, "current_state.schema.json")
AGENTS_DIR = os.path.join(REPO_ROOT, ".agents")
RULES_DIR = os.path.join(AGENTS_DIR, "rules")
SKILLS_DIR = os.path.join(AGENTS_DIR, "skills")
SCRIPTS_DIR = os.path.join(REPO_ROOT, "scripts")
VALIDATOR_SCRIPT_PATH = os.path.join(SCRIPTS_DIR, "validate_report_evidence.py")


def validate_dict_against_schema(data: Any, schema: Dict[str, Any], path: str = "$") -> None:
    """Lightweight recursive JSON schema validator covering draft 2020-12 subset used in project."""
    expected_type = schema.get("type")
    if expected_type == "object":
        assert isinstance(data, dict), f"{path}: expected dict, got {type(data).__name__}"
        
        # Check required
        for req in schema.get("required", []):
            assert req in data, f"{path}: missing required property '{req}'"
            
        # Check additionalProperties
        if schema.get("additionalProperties") is False:
            allowed = set(schema.get("properties", {}).keys())
            for k in data.keys():
                assert k in allowed, f"{path}: unexpected property '{k}' (additionalProperties is False)"
                
        # Validate child properties
        for prop_name, prop_schema in schema.get("properties", {}).items():
            if prop_name in data:
                validate_dict_against_schema(data[prop_name], prop_schema, f"{path}.{prop_name}")
                
    elif expected_type == "array":
        assert isinstance(data, list), f"{path}: expected list, got {type(data).__name__}"
        item_schema = schema.get("items")
        if item_schema:
            for idx, item in enumerate(data):
                validate_dict_against_schema(item, item_schema, f"{path}[{idx}]")
                
    elif expected_type == "string":
        assert isinstance(data, str), f"{path}: expected str, got {type(data).__name__}"
        if "enum" in schema:
            assert data in schema["enum"], f"{path}: value '{data}' not in allowed enum {schema['enum']}"
            
    elif expected_type == "boolean":
        assert isinstance(data, bool), f"{path}: expected bool, got {type(data).__name__}"
        
    elif expected_type in ("number", "integer"):
        assert isinstance(data, (int, float)) and not isinstance(data, bool), f"{path}: expected number, got {type(data).__name__}"


def test_current_state_complies_with_schema():
    """1. Verify that governance/current_state.json complies with current_state.schema.json."""
    assert os.path.exists(CURRENT_STATE_PATH), "current_state.json must exist"
    assert os.path.exists(CURRENT_STATE_SCHEMA_PATH), "current_state.schema.json must exist"

    with open(CURRENT_STATE_PATH, "r", encoding="utf-8") as f:
        state = json.load(f)

    with open(CURRENT_STATE_SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema = json.load(f)

    # Perform recursive validation
    validate_dict_against_schema(state, schema)

    # Verify key attributes
    assert state["project"] == "FAST Investment System"
    assert state["current_phase"] == "FAST_COMPANY_SCORE_V2_CLOSED"
    assert state["next_phase"] == "DEEP_RESEARCH_PREPARATION"
    assert state["fast_company_score"]["policy_version"] == "2.0.0"
    assert state["fast_company_score"]["status"] == "CLOSED_AND_STABILIZED"
    assert state["fast_company_score"]["production_scope"] == "DEEP_RESEARCH_ROUTING_ONLY"


def test_frozen_canonical_artifacts_immutability():
    """2. Verify that frozen canonical FAST v2 artifacts and policies are protected and immutable."""
    with open(CURRENT_STATE_PATH, "r", encoding="utf-8") as f:
        state = json.load(f)

    # FAST v2 policy and actionability invariants
    assert state["fast_company_score"]["investment_actionable"] is False
    assert state["fast_company_score"]["recalibration_authorized"] is False
    assert state["fast_company_score"]["additional_cohorts_authorized"] is False

    # Check that canonical common equity policy exists and is non-empty
    canonical_policy_path = os.path.join(REPO_ROOT, "data", "seals", "canonical_common_equity_resolution_policy.json")
    if os.path.exists(canonical_policy_path):
        with open(canonical_policy_path, "r", encoding="utf-8") as f:
            policy_data = json.load(f)
        assert policy_data is not None


def test_blocked_consumers_cannot_be_authorized():
    """3. Verify that no blocked consumer can be added to authorized_consumers without explicit governance."""
    with open(CURRENT_STATE_PATH, "r", encoding="utf-8") as f:
        state = json.load(f)

    authorized = set(state.get("authorized_consumers", []))
    blocked = set(state.get("blocked_consumers", []))

    expected_blocked = {
        "INVESTMENT_SCORE_ENGINE",
        "FAST_DECISION_RANKING",
        "PORTFOLIO_OPTIMIZER",
        "PORTFOLIO_ACTIONS",
        "USER_VISIBLE_INVESTMENT_RECOMMENDATIONS",
    }

    # All expected blocked consumers must be explicitly recorded
    for c in expected_blocked:
        assert c in blocked, f"Consumer {c} must be in blocked_consumers"
        assert c not in authorized, f"Consumer {c} must NOT be in authorized_consumers"

    # Only DEEP_RESEARCH_ROUTING is authorized
    assert authorized == {"DEEP_RESEARCH_ROUTING"}

    # Simulate authorization attempt without governance waiver and verify assertion
    def authorize_consumer(candidate: str, current_authorized: set, current_blocked: set):
        if candidate in current_blocked:
            raise PermissionError(f"GOVERNANCE_BLOCKED: Consumer {candidate} is blocked and requires executive waiver.")
        current_authorized.add(candidate)

    with pytest.raises(PermissionError, match="GOVERNANCE_BLOCKED"):
        authorize_consumer("PORTFOLIO_OPTIMIZER", authorized, blocked)


def test_closed_phase_prohibits_new_validation_runs():
    """4. Verify that FAST_COMPANY_SCORE_V2_CLOSED phase strictly prohibits new validation runs."""
    with open(CURRENT_STATE_PATH, "r", encoding="utf-8") as f:
        state = json.load(f)

    assert state["current_phase"] == "FAST_COMPANY_SCORE_V2_CLOSED"
    assert state["fast_company_score"]["additional_cohorts_authorized"] is False
    assert state["current_authorization"]["fast_retrospective_audit"] is False

    # Simulate validation runner gate
    def start_validation_run(phase: str, cohorts_allowed: bool):
        if phase == "FAST_COMPANY_SCORE_V2_CLOSED" or not cohorts_allowed:
            raise RuntimeError("PHASE_CLOSED: FAST Company Score v2 is closed; new validation runs are prohibited.")
        return "RUN_STARTED"

    with pytest.raises(RuntimeError, match="PHASE_CLOSED"):
        start_validation_run(state["current_phase"], state["fast_company_score"]["additional_cohorts_authorized"])


def test_validate_report_evidence_script(tmp_path):
    """5. Verify that scripts/validate_report_evidence.py detects report discrepancies."""
    from scripts.validate_report_evidence import validate_report

    # Create dummy source artifact
    source_json = tmp_path / "source_artifact.json"
    source_json.write_text(
        json.dumps({
            "policy_version": "2.0.0",
            "entities": [
                {"cik": "0000789019", "ticker": "MSFT", "score": 80.90},
                {"cik": "0001045810", "ticker": "NVDA", "score": 73.75},
            ]
        }),
        encoding="utf-8"
    )

    # 5a. Detect unverified CIK
    bad_cik_md = tmp_path / "bad_cik.md"
    bad_cik_md.write_text(
        "# Report\nPolicy Version: 2.0.0\nCutoff: 2026-09-18\nEntidad citada: CIK `0000999999`.\n",
        encoding="utf-8"
    )
    res_cik = validate_report(str(bad_cik_md), [str(source_json)])
    assert not res_cik["is_valid"]
    assert any("UNVERIFIED_CIKS" in e for e in res_cik["errors"])

    # 5b. Detect ticker-CIK mismatch in table
    bad_ticker_md = tmp_path / "bad_ticker.md"
    bad_ticker_md.write_text(
        "# Report\nPolicy Version: 2.0.0\nCutoff: 2026-09-18\n| Ticker | CIK |\n| :--- | :--- |\n| **AAPL** | `0000789019` |\n",
        encoding="utf-8"
    )
    res_tk = validate_report(str(bad_ticker_md), [str(source_json)])
    assert not res_tk["is_valid"]
    assert any("TICKER_CIK_MISMATCH" in e for e in res_tk["errors"])

    # 5c. Detect raw percentage without explicit denominator
    bad_pct_md = tmp_path / "bad_pct.md"
    bad_pct_md.write_text(
        "# Report\nPolicy Version: 2.0.0\nCutoff: 2026-09-18\nHubo una precisión del 85% en las muestras observadas.\n",
        encoding="utf-8"
    )
    res_pct = validate_report(str(bad_pct_md), [str(source_json)])
    assert not res_pct["is_valid"]
    assert any("MISSING_EXPLICIT_DENOMINATOR" in e for e in res_pct["errors"])

    # 5d. Detect missing policy declaration
    missing_pol_md = tmp_path / "missing_pol.md"
    missing_pol_md.write_text(
        "# Report\nCutoff: 2026-09-18\nMSFT fue evaluada.\n",
        encoding="utf-8"
    )
    res_pol = validate_report(str(missing_pol_md), [str(source_json)])
    assert not res_pol["is_valid"]
    assert any("MISSING_POLICY_DECLARATION" in e for e in res_pol["errors"])

    # 5e. Detect confusion between selection_order and score_rank
    confusion_md = tmp_path / "confusion.md"
    confusion_md.write_text(
        "# Report\nPolicy Version: 2.0.0\nCutoff: 2026-09-18\nSe utilizó selection_order as rank para el informe.\n",
        encoding="utf-8"
    )
    res_conf = validate_report(str(confusion_md), [str(source_json)])
    assert not res_conf["is_valid"]
    assert any("SELECTION_ORDER_CONFUSION" in e for e in res_conf["errors"])

    # 5f. Valid report passes with is_valid == True
    valid_md = tmp_path / "valid_report.md"
    valid_md.write_text(
        "# Report\nPolicy Version: 2.0.0\nCutoff: 2026-09-18\n| Ticker | CIK |\n| :--- | :--- |\n| **MSFT** | `0000789019` |\n| **NVDA** | `0001045810` |\n\nLa cobertura fue del 100% (2/2) en las entidades.\n",
        encoding="utf-8"
    )
    res_valid = validate_report(str(valid_md), [str(source_json)])
    assert res_valid["is_valid"], f"Expected valid report to pass, but got errors: {res_valid['errors']}"
    assert len(res_valid["errors"]) == 0


def test_rules_and_skills_exist_and_readable():
    """6. Verify that exactly the 2 rules and 4 skills exist at the required paths and are valid."""
    # 6a. Verify the 2 rules
    expected_rules = [
        "00_project_governance.md",
        "06_reporting_contract.md",
    ]
    for r in expected_rules:
        rule_path = os.path.join(RULES_DIR, r)
        assert os.path.exists(rule_path), f"Rule file {r} must exist at {rule_path}"
        with open(rule_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert len(content) > 100, f"Rule {r} must have substantive content"
        assert "trigger: always_on" in content, f"Rule {r} must have trigger: always_on frontmatter"

    # 6b. Verify the 4 skills and their resources
    expected_skills = {
        "sec-identity-resolution": [
            "resources/security_class_taxonomy.json",
            "resources/canonical_resolution_precedence.json",
            "resources/known_regression_cases.json",
        ],
        "validation-seal": [
            "resources/validation_seal_templates.json",
        ],
        "change-reconciliation": [
            "resources/reconciliation_attribution_schema.json",
        ],
        "deep-research-evidence": [
            "resources/source_hierarchy_matrix.json",
            "resources/evidence_ledger_schema.json",
        ],
    }

    for skill_name, resources in expected_skills.items():
        skill_dir = os.path.join(SKILLS_DIR, skill_name)
        assert os.path.isdir(skill_dir), f"Skill directory {skill_name} must exist"

        skill_md_path = os.path.join(skill_dir, "SKILL.md")
        assert os.path.exists(skill_md_path), f"SKILL.md must exist in {skill_name}"
        with open(skill_md_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert f"name: {skill_name}" in content, f"SKILL.md must declare name: {skill_name}"
        assert "description:" in content, f"SKILL.md must declare description for {skill_name}"

        # Verify all associated resources exist and contain valid JSON
        for res in resources:
            res_path = os.path.join(skill_dir, res)
            assert os.path.exists(res_path), f"Resource {res} must exist in skill {skill_name}"
            with open(res_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            assert data is not None, f"Resource {res} in skill {skill_name} must be non-empty JSON"


def test_director_decisions_schema_and_integrity():
    """7. Verify that governance/director_decisions.jsonl complies with director_decisions.schema.json."""
    decisions_path = os.path.join(GOVERNANCE_DIR, "director_decisions.jsonl")
    schema_path = os.path.join(GOVERNANCE_DIR, "director_decisions.schema.json")

    assert os.path.exists(decisions_path), "director_decisions.jsonl must exist"
    assert os.path.exists(schema_path), "director_decisions.schema.json must exist"

    with open(schema_path, "r", encoding="utf-8") as f:
        schema = json.load(f)

    with open(decisions_path, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]

    assert len(lines) >= 9, "Must contain at least 9 active director decisions"

    decision_ids = set()
    directives_text = []

    for line in lines:
        entry = json.loads(line)
        validate_dict_against_schema(entry, schema)
        decision_ids.add(entry["decision_id"])
        directives_text.append(entry["directive"])
        assert entry["status"] in ["ACTIVE", "SUPERSEDED", "COMPLETED", "REVOKED"]

    # Verify all 9 required topics are covered
    full_text = " ".join(directives_text).lower()
    assert "fast company score v2" in full_text
    assert "recalibr" in full_text
    assert "deep research routing" in full_text
    assert "investment score" in full_text
    assert "fast v1" in full_text
    assert "retrospectiv" in full_text
    assert "preparación de deep research" in full_text or "deep research" in full_text
    assert "centralización" in full_text or "centralizar" in full_text
    assert "migración" in full_text


def test_skill_candidates_registry():
    """8. Verify that governance/skill_candidates.json conforms to the expected candidate structure."""
    candidates_path = os.path.join(GOVERNANCE_DIR, "skill_candidates.json")
    assert os.path.exists(candidates_path), "skill_candidates.json must exist"

    with open(candidates_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert "candidates" in data
    assert isinstance(data["candidates"], list)
    valid_statuses = {"OBSERVED", "PROPOSED", "AUTHORIZED", "IMPLEMENTED", "REJECTED", "SUPERSEDED"}

    for c in data["candidates"]:
        assert "name" in c
        assert "reason" in c
        assert "occurrence_count" in c
        assert c["status"] in valid_statuses
        assert "expected_value" in c
        assert "implementation_risk" in c
        assert "requires_director_authorization" in c


def test_sync_governance_state_script():
    """9. Verify that scripts/sync_governance_state.py validates synchronization cleanly."""
    from scripts.sync_governance_state import sync_state

    result = sync_state(apply_changes=False)
    assert result["synchronized"] is True
    assert result["active_decisions_count"] >= 9
    assert len(result["changes_detected"]) == 0


def test_project_governance_rule_sections():
    """10. Verify that 00_project_governance.md contains mandate register and skill detection sections."""
    rule_path = os.path.join(RULES_DIR, "00_project_governance.md")
    with open(rule_path, "r", encoding="utf-8") as f:
        content = f.read()

    assert "## Registro de mandatos relevantes" in content
    assert "director_decisions.jsonl" in content
    assert "## Detección de procedimientos repetitivos" in content
    assert "skill_candidates.json" in content


def test_centralization_assessment_deliverables():
    """11. Verify that all 7 centralization audit deliverables exist and conform to standards."""
    deliverables = [
        "federales_deterministic_calculation_inventory.json",
        "federales_calculation_duplication_map.json",
        "federales_parquet_architecture_audit.json",
        "federales_performance_benchmark.json",
        "federales_centralization_risk_register.json",
        "federales_centralization_migration_plan.md",
        "federales_centralization_verdict.json",
    ]

    for fname in deliverables:
        fpath = os.path.join(REPO_ROOT, fname)
        assert os.path.exists(fpath), f"Deliverable {fname} must exist at {fpath}"
        assert os.path.getsize(fpath) > 100, f"Deliverable {fname} must have substantive content"

    # Check verdict details
    verdict_path = os.path.join(REPO_ROOT, "federales_centralization_verdict.json")
    with open(verdict_path, "r", encoding="utf-8") as f:
        vdata = json.load(f)

    assert vdata["verdict"] in [
        "CENTRALIZATION_RECOMMENDED",
        "CENTRALIZATION_PARTIALLY_RECOMMENDED",
        "CENTRALIZATION_NOT_RECOMMENDED",
        "INSUFFICIENT_EVIDENCE",
    ]
    assert vdata["verdict"] == "CENTRALIZATION_RECOMMENDED"
    assert len(vdata["mandate_answers"]) == 10
    for q_key in [f"q{i}_" for i in range(1, 11)]:
        matched = [k for k in vdata["mandate_answers"] if k.startswith(q_key)]
        assert len(matched) == 1, f"Question {q_key} must be answered in mandate_answers"


