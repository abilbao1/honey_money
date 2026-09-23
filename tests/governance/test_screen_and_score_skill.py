# -*- coding: utf-8 -*-
"""Contractual test suite for screen-and-score workspace skill.

Verifies the 8 mandatory contractual requirements established in DEC-20260923-019
and the Director's mandate:
1. test_screen_and_score_skill_is_discoverable
2. test_screen_and_score_skill_references_real_preliminary_entrypoint
3. test_screen_and_score_skill_references_real_scoring_entrypoint
4. test_screen_and_score_requires_explicit_cutoff_or_canonical_resolution_rule
5. test_screen_and_score_preserves_selected_population
6. test_screen_and_score_rejects_policy_hash_mismatch
7. test_screen_and_score_does_not_modify_code
8. test_screen_and_score_does_not_run_git_commands
"""

import os
import sys
import json
import re
import hashlib
import yaml
import pytest

# Repository root paths
FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
INVESTMENT_OS_DIR = os.path.abspath(os.path.join(FEDERALES_DIR, "..", "investment_os"))

SKILL_DIR = os.path.join(FEDERALES_DIR, ".agents", "skills", "screen-and-score")
SKILL_MD = os.path.join(SKILL_DIR, "SKILL.md")
EXECUTION_CONTRACT_PATH = os.path.join(SKILL_DIR, "resources", "execution_contract.json")
OUTPUT_CONTRACT_PATH = os.path.join(SKILL_DIR, "resources", "output_contract.json")
ENTRYPOINT_AUDIT_PATH = os.path.join(FEDERALES_DIR, "screen_and_score_skill_entrypoint_audit.json")
DRY_RUN_PATH = os.path.join(FEDERALES_DIR, "screen_and_score_skill_dry_run.json")

EXPECTED_FROZEN_POLICY_HASH = "9928640f0efd62575d0d611915ffea5dc28698184d5ed400743a8b2127c379ed"
CANONICAL_RUNTIME_POLICY_HASH = "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7"


def _load_skill_frontmatter_and_content():
    """Helper to parse YAML frontmatter and markdown body of SKILL.md."""
    assert os.path.exists(SKILL_MD), f"SKILL.md missing at {SKILL_MD}"
    with open(SKILL_MD, "r", encoding="utf-8") as f:
        content = f.read()

    parts = content.split("---")
    assert len(parts) >= 3, "SKILL.md must have valid YAML frontmatter demarcated by ---"
    frontmatter = yaml.safe_load(parts[1])
    body = "---".join(parts[2:])
    return frontmatter, body


# ---------------------------------------------------------------------------
# Test 1: Discoverability
# ---------------------------------------------------------------------------
def test_screen_and_score_skill_is_discoverable():
    """Verify skill declares correct name and description containing required trigger keywords."""
    frontmatter, body = _load_skill_frontmatter_and_content()
    assert frontmatter.get("name") == "screen-and-score", "Skill name must be 'screen-and-score'"

    description = frontmatter.get("description", "")
    assert description, "Skill frontmatter must include a non-empty description"

    # Required discovery triggers per mandate
    required_triggers = [
        "ejecutar filtrado",
        "actualizar candidatos",
        "obtener candidatas",
        "correr el screener",
        "filtrar y puntuar empresas",
        "screen and score",
        "calcular Company Score",
    ]
    # Check that either the description or body covers these discoverability keywords
    combined_text = (description + "\n" + body).lower()
    for trigger in required_triggers:
        assert trigger.lower() in combined_text, f"Discovery trigger missing from skill: '{trigger}'"


# ---------------------------------------------------------------------------
# Test 2: Stage 1 Canonical Entrypoint Verification
# ---------------------------------------------------------------------------
def test_screen_and_score_skill_references_real_preliminary_entrypoint():
    """Verify skill references real production screener script and valid CLI arguments."""
    frontmatter, body = _load_skill_frontmatter_and_content()
    assert "main.py" in body, "SKILL.md must reference main.py as Stage 1 entrypoint"
    assert "--run-screener" in body, "SKILL.md must reference --run-screener flag"
    assert "--strategy mid-large" in body, "SKILL.md must reference --strategy mid-large"

    # Verify investment_os/main.py exists on disk
    main_py_path = os.path.join(INVESTMENT_OS_DIR, "main.py")
    assert os.path.exists(main_py_path), f"Real entrypoint script missing: {main_py_path}"

    with open(main_py_path, "r", encoding="utf-8") as f:
        main_code = f.read()

    assert "def run_screener" in main_code, "main.py must define run_screener"
    assert "--run-screener" in main_code, "main.py argument parser must support --run-screener"
    assert "--strategy" in main_code, "main.py argument parser must support --strategy"
    assert "--data-cutoff" in main_code, "main.py argument parser must support --data-cutoff"

    # Verify declarative strategy JSON exists
    strategy_json = os.path.join(FEDERALES_DIR, "config", "strategies", "mid_large.json")
    assert os.path.exists(strategy_json), f"Declarative strategy missing: {strategy_json}"


# ---------------------------------------------------------------------------
# Test 3: Stage 2 Canonical Scoring Entrypoint Discovery & Status
# ---------------------------------------------------------------------------
def test_screen_and_score_skill_references_real_scoring_entrypoint():
    """Verify that skill and audit documents reflect FastScoringEngineV2 and declare missing CLI blocker."""
    frontmatter, body = _load_skill_frontmatter_and_content()
    assert os.path.exists(ENTRYPOINT_AUDIT_PATH), "entrypoint audit JSON missing"

    with open(ENTRYPOINT_AUDIT_PATH, "r", encoding="utf-8") as f:
        audit = json.load(f)

    # Real FastScoringEngineV2 kernel exists in federales
    engine_path = os.path.join(FEDERALES_DIR, "src", "engine", "scoring", "fast_scoring_engine_v2.py")
    assert os.path.exists(engine_path), f"FastScoringEngineV2 file missing: {engine_path}"

    # Real canonical entrypoint CLI exists in federales
    cli_path = os.path.join(FEDERALES_DIR, "scripts", "run_company_score_from_parquet.py")
    assert os.path.exists(cli_path), f"Canonical CLI missing: {cli_path}"

    # Verify status is declared as READY_FOR_CONTROLLED_EXECUTION per DEC-20260923-020
    assert audit.get("skill_implementation_status") == "READY_FOR_CONTROLLED_EXECUTION"
    assert "READY_FOR_CONTROLLED_EXECUTION" in body
    assert "run_company_score_from_parquet.py" in body


# ---------------------------------------------------------------------------
# Test 4: Data Cutoff Requirement & Resolution Rule
# ---------------------------------------------------------------------------
def test_screen_and_score_requires_explicit_cutoff_or_canonical_resolution_rule():
    """Verify cutoff is required in execution contract and uncontracted datetime.now() is prohibited."""
    assert os.path.exists(EXECUTION_CONTRACT_PATH), "execution_contract.json missing"
    with open(EXECUTION_CONTRACT_PATH, "r", encoding="utf-8") as f:
        exec_contract = json.load(f)

    assert exec_contract.get("data_cutoff_required") is True, "data_cutoff_required must be true"

    with open(OUTPUT_CONTRACT_PATH, "r", encoding="utf-8") as f:
        output_contract = json.load(f)

    props = output_contract.get("properties", {})
    assert "data_cutoff" in output_contract.get("required", []), "data_cutoff must be required in output_contract"
    assert props.get("data_cutoff", {}).get("pattern") == r"^\d{4}-\d{2}-\d{2}$"

    _, body = _load_skill_frontmatter_and_content()
    assert "BLOCKED_MISSING_DATA_CUTOFF" in body, "SKILL.md must specify BLOCKED_MISSING_DATA_CUTOFF status"
    assert "datetime.now()" in body, "SKILL.md must document prohibition of uncontracted datetime.now()"


# ---------------------------------------------------------------------------
# Test 5: Preservation of Selected Population & Reconciled Formula
# ---------------------------------------------------------------------------
def test_screen_and_score_preserves_selected_population():
    """Verify that scoring input population matches selected population and formula reconciles."""
    with open(OUTPUT_CONTRACT_PATH, "r", encoding="utf-8") as f:
        output_contract = json.load(f)

    reconciliation_def = output_contract.get("properties", {}).get("population_reconciliation", {})
    assert reconciliation_def, "population_reconciliation must be defined in output_contract"

    formula_spec = reconciliation_def.get("properties", {}).get("reconciliation_formula", {}).get("const")
    assert formula_spec == "selected_count == scored_count + blocked_count"

    _, body = _load_skill_frontmatter_and_content()
    assert "selected_count" in body
    assert "scored_count" in body
    assert "blocked_count" in body
    assert "scoring_input_CIKs" in body


# ---------------------------------------------------------------------------
# Test 6: Policy Hash Verification & Mismatch Rejection
# ---------------------------------------------------------------------------
def test_screen_and_score_rejects_policy_hash_mismatch():
    """Verify FAST 2.0.0 policy hash matches frozen value and mismatches are rejected."""
    policy_path = os.path.join(FEDERALES_DIR, "config", "policies", "fast_scoring_v2.json")
    assert os.path.exists(policy_path), f"Policy file missing: {policy_path}"

    with open(policy_path, "rb") as f:
        actual_hash = hashlib.sha256(f.read()).hexdigest()

    assert actual_hash == EXPECTED_FROZEN_POLICY_HASH, (
        f"Policy hash violation: actual {actual_hash} != expected {EXPECTED_FROZEN_POLICY_HASH}"
    )

    with open(OUTPUT_CONTRACT_PATH, "r", encoding="utf-8") as f:
        output_contract = json.load(f)

    policy_hash_prop = (
        output_contract.get("properties", {})
        .get("company_score", {})
        .get("properties", {})
        .get("policy_hash", {})
    )
    allowed_hashes = policy_hash_prop.get("enum", [policy_hash_prop.get("const")])
    assert CANONICAL_RUNTIME_POLICY_HASH in allowed_hashes, (
        f"Output contract must permit canonical runtime policy hash {CANONICAL_RUNTIME_POLICY_HASH}"
    )


# ---------------------------------------------------------------------------
# Test 7: Automatic Code Modification Prohibition
# ---------------------------------------------------------------------------
def test_screen_and_score_does_not_modify_code():
    """Verify contract forbids automatic code modifications and skill mandates zero mutations."""
    with open(EXECUTION_CONTRACT_PATH, "r", encoding="utf-8") as f:
        exec_contract = json.load(f)

    assert exec_contract.get("automatic_code_changes") is False, (
        "automatic_code_changes must be false in execution contract"
    )

    _, body = _load_skill_frontmatter_and_content()
    body_l = body.lower()
    assert "prohibido" in body_l
    assert "recalcular" in body_l
    assert "modificar" in body_l and ("estrategia" in body_l or "política" in body_l)


# ---------------------------------------------------------------------------
# Test 8: Git Commands Execution Prohibition
# ---------------------------------------------------------------------------
def test_screen_and_score_does_not_run_git_commands():
    """Verify contract forbids automatic git operations (commit, push, checkout)."""
    with open(EXECUTION_CONTRACT_PATH, "r", encoding="utf-8") as f:
        exec_contract = json.load(f)

    assert exec_contract.get("automatic_git_operations") is False, (
        "automatic_git_operations must be false in execution contract"
    )

    _, body = _load_skill_frontmatter_and_content()
    assert "git" in body.lower()
    assert "commit" in body.lower()
    assert "push" in body.lower()
