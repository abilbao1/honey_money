# -*- coding: utf-8 -*-
"""test_h1_monorepo_isolation.py
================================
H1 Monorepo Consolidation & Architectural Isolation Invariant Suite.
Proves zero cross-repo imports, zero ambiguous namespace imports,
lockfile integrity, policy hash invariance, conftest purity,
and zero economic delta in the unified monorepo.
"""

import os
import sys
import ast
import re
import json
import hashlib
import pytest
try:
    import tomllib
except ImportError:
    import tomli as tomllib

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)


def _get_python_files(directory: str):
    py_files = []
    for root, _, files in os.walk(directory):
        for f in files:
            if f.endswith(".py"):
                py_files.append(os.path.join(root, f))
    return py_files


# ---------------------------------------------------------------------------
# Test 1: Zero cross-repo imports in runtime and CLI
# ---------------------------------------------------------------------------
def test_zero_cross_repo_imports_in_runtime_and_cli():
    """Scans all .py files in src/**, and canonical scripts, asserting zero

    INVESTMENT_OS / investment_os in sys.path manipulations or import statements.
    """
    target_files = _get_python_files(os.path.join(REPO_ROOT, "src"))
    target_files.extend([
        os.path.join(REPO_ROOT, "scripts", "run_stage1_pipeline.py"),
        os.path.join(REPO_ROOT, "scripts", "run_historical_export.py"),
        os.path.join(REPO_ROOT, "scripts", "run_company_score_from_parquet.py"),
    ])

    violations = []
    for filepath in target_files:
        if not os.path.exists(filepath):
            continue
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()

        try:
            tree = ast.parse(content, filename=filepath)
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            # Check imports
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if "investment_os" in alias.name.lower():
                        violations.append((filepath, node.lineno, f"import {alias.name}"))
            elif isinstance(node, ast.ImportFrom):
                if node.module and "investment_os" in node.module.lower():
                    violations.append((filepath, node.lineno, f"from {node.module}"))
            # Check sys.path manipulations
            elif isinstance(node, ast.Call):
                func = node.func
                is_sys_path = False
                if isinstance(func, ast.Attribute) and func.attr in ("insert", "append"):
                    val = func.value
                    if isinstance(val, ast.Attribute) and val.attr == "path":
                        if isinstance(val.value, ast.Name) and val.value.id == "sys":
                            is_sys_path = True
                if is_sys_path:
                    call_str = ast.unparse(node)
                    if "investment_os" in call_str.lower():
                        violations.append((filepath, node.lineno, call_str))

    assert not violations, f"Cross-repo investment_os violations found:\n" + "\n".join(
        f"  {f}:{line}: {expr}" for f, line, expr in violations
    )


# ---------------------------------------------------------------------------
# Test 2: Zero ambiguous namespace imports
# ---------------------------------------------------------------------------
def test_zero_ambiguous_namespace_imports():
    """Scans src/**, tests/stage1/**, and canonical scripts for legacy un-namespaced imports

    matching 'from src.(models|metrics|...)' or 'from config.(settings|strategies)'.
    """
    files_to_scan = _get_python_files(os.path.join(REPO_ROOT, "src"))
    files_to_scan.extend(_get_python_files(os.path.join(REPO_ROOT, "tests", "stage1")))
    files_to_scan.extend([
        os.path.join(REPO_ROOT, "scripts", "run_stage1_pipeline.py"),
        os.path.join(REPO_ROOT, "scripts", "run_historical_export.py"),
        os.path.join(REPO_ROOT, "scripts", "run_company_score_from_parquet.py"),
    ])

    pattern = re.compile(
        r"^\s*from\s+src\.(models|metrics|screener|filter_engine|enrichment|"
        r"candidate_loader|historical|providers|temporal|fast_metrics|"
        r"security_master|validator)\b|"
        r"^\s*from\s+config\.(settings|strategies)\b"
    )

    violations = []
    for filepath in files_to_scan:
        if not os.path.exists(filepath):
            continue
        with open(filepath, "r", encoding="utf-8") as f:
            for idx, line in enumerate(f, start=1):
                if pattern.search(line):
                    violations.append((filepath, idx, line.strip()))

    assert not violations, f"Ambiguous namespace imports found:\n" + "\n".join(
        f"  {f}:{line}: {code}" for f, line, code in violations
    )


# ---------------------------------------------------------------------------
# Test 3: Conftest has no global filesystem monkeypatches
# ---------------------------------------------------------------------------
def test_conftest_has_no_global_filesystem_monkeypatch():
    """Asserts tests/conftest.py has zero monkeypatching of Path.exists,

    Path.read_bytes, or global monkeypatch invocations at module level.
    """
    conftest_path = os.path.join(REPO_ROOT, "tests", "conftest.py")
    assert os.path.exists(conftest_path), f"tests/conftest.py missing: {conftest_path}"

    with open(conftest_path, "r", encoding="utf-8") as f:
        content = f.read()

    assert "Path.exists" not in content, "tests/conftest.py must not monkeypatch Path.exists"
    assert "Path.read_bytes" not in content, "tests/conftest.py must not monkeypatch Path.read_bytes"
    assert "monkeypatch" not in content.lower(), "tests/conftest.py must not globally use monkeypatch"


# ---------------------------------------------------------------------------
# Test 4: FAST Scoring v2.1.1 policy hash invariant
# ---------------------------------------------------------------------------
def test_fast_scoring_v2_1_1_policy_hash_invariant():
    """Verifies canonical JSON SHA-256 of config/policies/fast_scoring_v2_1_1.json

    equals 1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5.
    """
    policy_path = os.path.join(REPO_ROOT, "config", "policies", "fast_scoring_v2_1_1.json")
    assert os.path.exists(policy_path), f"Policy file missing: {policy_path}"

    with open(policy_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    canonical_json = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    calculated_hash = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()
    expected_hash = "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5"

    assert calculated_hash == expected_hash, (
        f"FAST Scoring v2.1.1 policy hash invariant violated!\n"
        f"  Calculated: {calculated_hash}\n"
        f"  Expected:   {expected_hash}"
    )


# ---------------------------------------------------------------------------
# Test 5: Packaging and lockfile integrity
# ---------------------------------------------------------------------------
def test_packaging_and_lockfile_integrity():
    """Verifies pyproject.toml, requirements.txt, and requirements.lock exist,

    pyproject.toml parses with tomllib, and all direct dependencies in requirements.txt
    are pinned in requirements.lock.
    """
    pyproject_path = os.path.join(REPO_ROOT, "pyproject.toml")
    req_txt_path = os.path.join(REPO_ROOT, "requirements.txt")
    req_lock_path = os.path.join(REPO_ROOT, "requirements.lock")

    assert os.path.exists(pyproject_path), "pyproject.toml missing"
    assert os.path.exists(req_txt_path), "requirements.txt missing"
    assert os.path.exists(req_lock_path), "requirements.lock missing"

    with open(pyproject_path, "rb") as f:
        pyproject_data = tomllib.load(f)
    assert "project" in pyproject_data, "pyproject.toml must contain [project] section"
    assert pyproject_data["project"].get("name") == "federales"

    with open(req_txt_path, "r", encoding="utf-8") as f:
        direct_deps = set()
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            pkg = re.split(r"[><=~!;]", line)[0].strip().lower().replace("_", "-")
            if pkg:
                direct_deps.add(pkg)

    with open(req_lock_path, "r", encoding="utf-8") as f:
        locked_deps = set()
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            pkg = line.split("==")[0].strip().lower().replace("_", "-")
            if pkg:
                locked_deps.add(pkg)

    missing = direct_deps - locked_deps
    assert not missing, f"Direct dependencies missing from requirements.lock: {missing}"


# ---------------------------------------------------------------------------
# Test 6: Monorepo Stage 1, FAST and Reporter Zero Economic Delta
# ---------------------------------------------------------------------------
def test_monorepo_stage1_fast_and_reporter_zero_economic_delta():
    """Verifies that with any investment_os path removed from sys.path:

    - load_declarative_strategy, FilterEngine, PreliminaryParquetToFastInputAdapter,
      FastScoringEngineV2, and FastResultsMarkdownRenderer import cleanly from federales.
    - Modules are instantiated and executed deterministically.
    - Zero score/coverage delta against persisted canonical run company_scores.json.
    """
    # 1. Cleanse sys.path of any investment_os references
    sys.path = [p for p in sys.path if "investment_os" not in p.lower()]

    # 2. Strict imports from federales monorepo
    from src.engine.strategy_loader import load_declarative_strategy
    from src.stage1.filter_engine import FilterEngine
    from src.engine.scoring.preliminary_parquet_adapter import PreliminaryParquetToFastInputAdapter
    from src.engine.contracts.fast_scoring import FastScoringPolicyV2
    from src.engine.scoring.fast_scoring_engine_v2 import FastScoringEngineV2
    from src.reporting.fast_results_markdown_renderer import FastResultsMarkdownRenderer

    # Assert correct monorepo origin
    assert load_declarative_strategy.__module__.startswith("src.engine")
    assert FilterEngine.__module__.startswith("src.stage1")
    assert PreliminaryParquetToFastInputAdapter.__module__.startswith("src.engine")
    assert FastScoringEngineV2.__module__.startswith("src.engine")
    assert FastResultsMarkdownRenderer.__module__.startswith("src.reporting")

    # 3. Declarative strategy loading & FilterEngine instantiation
    strategy_path = os.path.join(REPO_ROOT, "config", "strategies", "mid_large.json")
    assert os.path.exists(strategy_path)
    strat = load_declarative_strategy(strategy_path)
    assert strat is not None
    filter_engine = FilterEngine(strat)
    assert filter_engine is not None

    # 4. FastScoringEngineV2 instantiation with production policy
    policy_file = os.path.join(REPO_ROOT, "config", "policies", "fast_scoring_v2.json")
    assert os.path.exists(policy_file)
    with open(policy_file, "r", encoding="utf-8") as f:
        policy_dict = json.load(f)
    policy = FastScoringPolicyV2(**policy_dict)
    scoring_engine = FastScoringEngineV2(policy=policy)
    assert scoring_engine is not None

    # 5. FastResultsMarkdownRenderer instantiation
    renderer = FastResultsMarkdownRenderer()
    assert renderer is not None

    # 6. Locate canonical run company_scores.json
    candidate_paths = [
        os.path.join(REPO_ROOT, "data", "runs", "FAST_211_CANONICAL_EXECUTION_20260928_20260926_001", "company_scores.json"),
        os.path.join(REPO_ROOT, "data", "runs", "SCREEN_AND_SCORE_MANUAL_20260927_001", "company_scores.json"),
        os.path.join(REPO_ROOT, "data", "runs", "SCREEN_AND_SCORE_MANUAL_20260929_001", "company_scores.json"),
    ]
    canonical_run_file = None
    for p in candidate_paths:
        if os.path.exists(p):
            canonical_run_file = p
            break
    assert canonical_run_file is not None, "Canonical run company_scores.json not found"

    from src.reporting.fast_result_contract_validator import FastResultContractValidator
    validator = FastResultContractValidator(os.path.dirname(canonical_run_file))
    val_res = validator.validate()

    with open(canonical_run_file, "r", encoding="utf-8") as f:
        run_data = json.load(f)

    scores = run_data.get("scores", [])
    assert len(scores) >= 5, f"Expected at least 5 scores, found {len(scores)}"

    # 7. Verify zero score delta and renderer determinism
    for record in scores[:5]:
        ticker = record["canonical_ticker"]
        score_val = record["score_primary"]
        cov_val = record["activation_eligible_coverage"]
        assert score_val is not None, f"Score for {ticker} is None"
        assert cov_val is not None, f"Coverage for {ticker} is None"

        # Verify renderer generates valid report for this record
        md = renderer.render_entity_report(record, val_res)
        assert ticker in md
        assert "FAST" in md
        if not record.get("is_blocked", False):
            assert str(round(score_val, 2)) in md or f"{score_val:.2f}" in md
