# -*- coding: utf-8 -*-
"""Independent Mechanical Verifier for Work Package Deliveries (DEC-20261025-037).

Validates a Work Package delivery against its closed contract before/during wp_auditor evaluation:
1. Contract schema & identity validity.
2. Git HEAD == contract.baseline_commit_sha.
3. Mutex state validity (attempt <= 3, not ESCALATED_LOCKED).
4. Mechanical receipt presence & SHA-256 reconciliation against actual working tree files.
5. Strict file scope: all touched files in `allowed_files` and zero in `prohibited_files` or `data/runs/`.
6. Protected canonical policy hash check:
   - `config/policies/fast_scoring_v2_1_1.json` canonical JSON SHA-256 == `1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5`
   - `config/policies/fast_scoring_v2.json` canonical JSON SHA-256 == `7a2b05363e659510e9f3fb0203529997e1dc80bcf12b7c840fb81672c5790e9b`
7. AST static scan on touched `src/` Python files:
   - Zero company-specific conditionals (`ticker == '...'`, `cik == '...'`).
   - Zero `pa.null()` column types.
8. Required artifacts existence & structural validity.
9. Focalized pytest execution (`exit_code == 0`).
"""

import os
import sys
import ast
import json
import hashlib
import argparse
import subprocess
from datetime import datetime, timezone
from typing import Dict, Any, List, Tuple

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from scripts.generate_wp_receipt import compute_file_sha256, parse_git_status_porcelain
from scripts.wp_mutex import load_mutex, DEFAULT_MUTEX_PATH, MAX_ATTEMPTS

CANONICAL_FAST_2_1_1_POLICY_PATH = "config/policies/fast_scoring_v2_1_1.json"
CANONICAL_FAST_2_1_1_POLICY_SHA256 = "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5"

STRUCTURAL_FAST_V2_POLICY_PATH = "config/policies/fast_scoring_v2.json"
STRUCTURAL_FAST_V2_POLICY_SHA256 = "7a2b05363e659510e9f3fb0203529997e1dc80bcf12b7c840fb81672c5790e9b"


def compute_canonical_json_sha256(filepath: str) -> str:
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    canon = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canon).hexdigest()


ALLOWED_BENCHMARK_OR_SENTINEL_ID_LITERALS = {
    "SPY",
    "NAN",
    "NONE",
    "NULL",
    "UNKNOWN",
    "N/A",
    "NA",
    "",
}

ALLOWED_GENERIC_ENTITY_NAME_KEYWORDS = {
    "REIT",
    "REAL ESTATE INVESTMENT TRUST",
    "BANK",
    "BANCORP",
    "BANKSHARES",
    "NATIONAL BANK",
    "COMMERCIAL BANK",
    "FINANCIAL",
    "INSURANCE",
    "ASSURANCE",
    "REINSURANCE",
    "LIQUIDATING TRUST",
    "LIQUIDATION CO",
    "LIQUIDATING",
    "LIQUIDATION",
    "RECEIVERSHIP",
    "TRUST",
    "ACQUISITION",
    "ACQUISITION CORP",
    "BLANK CHECK",
    "SPAC",
}

ALLOWED_NON_TICKER_DICT_KEYS = {
    "USD", "EUR", "CAD", "GBP", "CHF", "JPY", "CNY", "SEK", "AUD",
    "PURE", "RATIO", "SHARES",
    "HIGH", "MEDIUM", "LOW", "INSUFFICIENT",
    "CLEAN", "SCORED", "PASS", "FAIL", "VALID", "MISSING", "ERROR", "WARNING", "INFO",
    "ACTIVE", "RESOLVED", "SUPERSEDED", "UNKNOWN",
    "COMPLETE", "PARTIAL", "UNAVAILABLE",
    "B1", "B2", "D1", "D2", "D3", "D4", "D5", "A", "B", "C",
    "Q1", "Q2", "Q3", "Q4", "FY", "TTM", "YTD",
    "10-K", "10-Q", "20-F", "40-F", "8-K", "6-K",
    "NYSE", "NASDAQ", "AMEX", "BATS", "IEX", "OTC",
    "GT", "GTE", "LT", "LTE", "EQ", "NE", "IN", "NOT_IN", "ALL", "ANY", "NOT",
}

FROZEN_SECURITY_INSTRUMENT_CATALOGS = {
    "src/engine/security_selector.py",
}


def _is_ticker_or_cik_literal(val: str) -> bool:
    s = val.strip()
    if not s or s.upper() in ALLOWED_BENCHMARK_OR_SENTINEL_ID_LITERALS:
        return False
    if s.isdigit() and 7 <= len(s) <= 10:
        return True
    if s.isupper() and s.isalpha() and 1 <= len(s) <= 6 and s not in ALLOWED_NON_TICKER_DICT_KEYS:
        return True
    return False


def _extract_id_name(expr: ast.AST) -> str:
    if isinstance(expr, ast.Name):
        return expr.id.lower()
    if isinstance(expr, ast.Attribute):
        return expr.attr.lower()
    if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Attribute):
        return _extract_id_name(expr.func.value)
    return ""


def scan_python_ast_invariants(
    filepath: str,
    forbid_company_specific: bool = True,
    forbid_pa_null: bool = True,
    repo_dir: str = FEDERALES_DIR,
) -> List[str]:
    violations: List[str] = []
    try:
        with open(filepath, "r", encoding="utf-8-sig") as f:
            source = f.read()
        tree = ast.parse(source, filename=filepath)
    except Exception as e:
        return [f"AST_PARSE_ERROR in {filepath}: {e}"]

    rel_p = os.path.relpath(filepath, repo_dir).replace("\\", "/") if os.path.isabs(filepath) else filepath.replace("\\", "/")
    is_frozen_security_catalog = rel_p in FROZEN_SECURITY_INSTRUMENT_CATALOGS

    suspect_id_names = {
        "ticker", "sym", "symbol", "cik", "raw_cik", "cik_norm",
        "canonical_ticker", "norm_ticker", "norm_cik",
    }
    suspect_name_vars = {
        "company_name", "legal_name", "legal_entity_name", "norm_name", "name_upper", "entity_name",
    }
    suspect_dict_target_tokens = (
        "ticker", "cik", "firm", "auditor", "exemption", "override", "concentration_profile",
    )
    suspect_entity_keyword_tokens = (
        "entity_keyword", "name_keyword",
    )

    compare_call_ids = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            for op in [node.left] + list(node.comparators):
                if isinstance(op, ast.Call):
                    compare_call_ids.add(id(op))

    for node in ast.walk(tree):
        if forbid_company_specific and isinstance(node, ast.Compare):
            all_operands = [node.left] + list(node.comparators)
            op_names = {_extract_id_name(op) for op in all_operands}
            has_id_var = bool(op_names & suspect_id_names)
            has_name_var = bool(op_names & suspect_name_vars)

            if has_id_var:
                for op in all_operands:
                    if isinstance(op, ast.Constant) and isinstance(op.value, str):
                        val = op.value.strip()
                        if _is_ticker_or_cik_literal(val):
                            violations.append(
                                f"COMPANY_SPECIFIC_RULE_VIOLATION in {filepath}:{node.lineno} comparing identifier against literal '{val}'"
                            )
                    elif isinstance(op, (ast.Tuple, ast.List, ast.Set)):
                        for elt in op.elts:
                            if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                val = elt.value.strip()
                                if _is_ticker_or_cik_literal(val):
                                    violations.append(
                                        f"COMPANY_SPECIFIC_RULE_VIOLATION in {filepath}:{node.lineno} membership test against literal '{val}'"
                                    )

            if has_name_var:
                for op in all_operands:
                    if isinstance(op, ast.Constant) and isinstance(op.value, str):
                        val = op.value.strip().upper()
                        if val and len(val) >= 3 and val not in ALLOWED_GENERIC_ENTITY_NAME_KEYWORDS:
                            violations.append(
                                f"COMPANY_SPECIFIC_NAME_RULE_VIOLATION in {filepath}:{node.lineno} comparing entity name against specific literal '{op.value}'"
                            )

        if forbid_company_specific and not is_frozen_security_catalog and isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            target_names = [_extract_id_name(t) for t in targets]
            val_node = node.value
            if isinstance(val_node, ast.Dict):
                str_keys = [
                    k.value.strip()
                    for k in val_node.keys
                    if isinstance(k, ast.Constant) and isinstance(k.value, str)
                ]
                ticker_like_keys = [k for k in str_keys if _is_ticker_or_cik_literal(k)]
                has_suspect_target = any(
                    any(tok in tn for tok in suspect_dict_target_tokens)
                    for tn in target_names
                )
                if ticker_like_keys and (has_suspect_target or len(ticker_like_keys) >= 2):
                    violations.append(
                        f"COMPANY_SPECIFIC_DICT_VIOLATION in {filepath}:{node.lineno} dictionary keyed by company identifiers {ticker_like_keys[:5]}"
                    )
            elif isinstance(val_node, (ast.Set, ast.Tuple, ast.List)):
                has_suspect_target = any(
                    any(tok in tn for tok in suspect_dict_target_tokens)
                    for tn in target_names
                )
                has_entity_kw_target = any(
                    any(tok in tn for tok in suspect_entity_keyword_tokens)
                    for tn in target_names
                )
                if has_suspect_target:
                    elts = [
                        e.value.strip()
                        for e in val_node.elts
                        if isinstance(e, ast.Constant) and isinstance(e.value, str) and _is_ticker_or_cik_literal(e.value)
                    ]
                    if elts:
                        violations.append(
                            f"COMPANY_SPECIFIC_COLLECTION_VIOLATION in {filepath}:{node.lineno} collection of company identifiers {elts[:5]}"
                        )
                if has_entity_kw_target:
                    specific_kws = [
                        e.value.strip()
                        for e in val_node.elts
                        if isinstance(e, ast.Constant)
                        and isinstance(e.value, str)
                        and e.value.strip().upper() not in ALLOWED_GENERIC_ENTITY_NAME_KEYWORDS
                    ]
                    if specific_kws:
                        violations.append(
                            f"COMPANY_SPECIFIC_NAME_RULE_VIOLATION in {filepath}:{node.lineno} entity keyword collection contains specific name {specific_kws}"
                        )

        if forbid_pa_null and isinstance(node, ast.Call) and id(node) not in compare_call_ids:
            if (
                isinstance(node.func, ast.Attribute)
                and node.func.attr == "null"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id in ("pa", "pyarrow")
            ):
                violations.append(f"PYARROW_NULL_VIOLATION in {filepath}:{node.lineno} call to pa.null()")

    return violations


def scan_productive_directories_ast(
    repo_dir: str = FEDERALES_DIR,
    subdirs: Tuple[str, ...] = ("src/engine", "src/stage1"),
    excluded_isolated_paths: Tuple[str, ...] = (),
) -> List[str]:
    """Scans all Python modules in productive directories for AST invariant violations."""
    norm_excluded = {p.replace("\\", "/").strip("/") for p in excluded_isolated_paths}
    all_violations: List[str] = []
    for sub in subdirs:
        base = os.path.join(repo_dir, sub)
        if not os.path.isdir(base):
            continue
        for root_dir, _, files in os.walk(base):
            if "__pycache__" in root_dir:
                continue
            for fn in sorted(files):
                if not fn.endswith(".py"):
                    continue
                abs_p = os.path.join(root_dir, fn)
                rel_p = os.path.relpath(abs_p, repo_dir).replace("\\", "/")
                if rel_p in norm_excluded or any(rel_p.startswith(ex + "/") for ex in norm_excluded):
                    continue
                all_violations.extend(scan_python_ast_invariants(abs_p))
    return all_violations


def _path_matches_rule(rel_path: str, rule: str) -> bool:
    norm_p = rel_path.replace("\\", "/").rstrip("/")
    norm_r = rule.replace("\\", "/").rstrip("/")
    if norm_p == norm_r:
        return True
    if rule.endswith("/") and norm_p.startswith(norm_r + "/"):
        return True
    if norm_p.startswith(norm_r + "/"):
        return True
    return False


def verify_delivery(
    wp_id: str,
    contract_path: str,
    attempt: int,
    repo_dir: str = FEDERALES_DIR,
    mutex_path: str = DEFAULT_MUTEX_PATH,
    run_pytest: bool = True,
) -> Tuple[bool, List[str], Dict[str, Any]]:
    errors: List[str] = []
    abs_contract = contract_path if os.path.isabs(contract_path) else os.path.join(repo_dir, contract_path)
    if not os.path.exists(abs_contract):
        return False, [f"CONTRACT_NOT_FOUND: {contract_path}"], {}

    with open(abs_contract, "r", encoding="utf-8") as f:
        contract = json.load(f)

    if contract.get("work_package_id") != wp_id:
        errors.append(f"CONTRACT_WP_MISMATCH: expected '{wp_id}', got '{contract.get('work_package_id')}'")

    # 1. Check HEAD == baseline_commit_sha
    head_sha = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=repo_dir, text=True, encoding="utf-8"
    ).strip()
    baseline_sha = contract.get("baseline_commit_sha")
    if head_sha != baseline_sha:
        errors.append(f"BASELINE_COMMIT_MISMATCH: HEAD '{head_sha}' != baseline_commit_sha '{baseline_sha}'")

    # 2. Check Mutex State
    mutex_state = load_mutex(mutex_path)
    if mutex_state.get("status") == "ESCALATED_LOCKED":
        errors.append(f"MUTEX_ESCALATED_LOCKED: {mutex_state.get('escalation_reason')}")
    if attempt > MAX_ATTEMPTS or attempt > contract.get("max_attempts", MAX_ATTEMPTS):
        errors.append(f"MAX_ATTEMPTS_EXCEEDED: attempt {attempt} > {MAX_ATTEMPTS}")
    if mutex_state.get("active_wp_id") != wp_id or mutex_state.get("attempt") != attempt:
        errors.append(
            f"MUTEX_STATE_MISMATCH: active_wp_id='{mutex_state.get('active_wp_id')}', attempt={mutex_state.get('attempt')} (expected {wp_id}, attempt {attempt})"
        )

    # 3. Check Receipt Exists and Matches Disk
    receipt_path = os.path.join(repo_dir, "governance", "receipts", f"{wp_id}.attempt_{attempt}.receipt.json")
    receipt_data: Dict[str, Any] = {}
    if not os.path.exists(receipt_path):
        errors.append(f"RECEIPT_MISSING: {receipt_path}")
    else:
        with open(receipt_path, "r", encoding="utf-8") as f:
            receipt_data = json.load(f)
        if receipt_data.get("work_package_id") != wp_id or receipt_data.get("attempt") != attempt:
            errors.append("RECEIPT_IDENTITY_MISMATCH")

    # 4. Inspect git status --porcelain and verify against receipt & allowed/prohibited files
    rel_contract = os.path.relpath(abs_contract, repo_dir).replace("\\", "/")
    rel_mutex = os.path.relpath(mutex_path, repo_dir).replace("\\", "/")
    ignored_infra_prefixes = (
        rel_mutex,
        "governance/locks/wp_tree_mutex.json",
        f"governance/receipts/{wp_id}.",
        f"governance/audits/{wp_id}.",
        rel_contract,
    )

    status_entries = parse_git_status_porcelain(repo_dir)
    actual_touched: Dict[str, str] = {}
    actual_deleted: List[str] = []

    for code, rel_p in status_entries:
        if any(rel_p == p or rel_p.startswith(p) for p in ignored_infra_prefixes):
            continue
        abs_p = os.path.join(repo_dir, rel_p)
        if "D" in code or not os.path.exists(abs_p):
            actual_deleted.append(rel_p)
        elif os.path.isfile(abs_p):
            actual_touched[rel_p] = compute_file_sha256(abs_p)

    if receipt_data:
        expected_touched = {}
        expected_touched.update(receipt_data.get("modified_files", {}))
        expected_touched.update(receipt_data.get("created_files", {}))
        if actual_touched != expected_touched:
            errors.append(
                f"RECEIPT_DISK_DRIFT: receipt files {sorted(expected_touched.keys())} != disk files {sorted(actual_touched.keys())} or SHA-256 mismatch"
            )
        if sorted(actual_deleted) != sorted(receipt_data.get("deleted_files", [])):
            errors.append("RECEIPT_DELETED_FILES_DRIFT")

    allowed_files = contract.get("allowed_files", [])
    prohibited_files = contract.get("prohibited_files", [])

    all_changed_paths = sorted(list(actual_touched.keys()) + actual_deleted)
    for rel_p in all_changed_paths:
        if _path_matches_rule(rel_p, "data/runs/"):
            errors.append(f"HISTORICAL_RUN_MUTATION_PROHIBITED: {rel_p}")
        if any(_path_matches_rule(rel_p, pr) for pr in prohibited_files):
            errors.append(f"PROHIBITED_FILE_TOUCHED: {rel_p}")
        if not any(_path_matches_rule(rel_p, al) for al in allowed_files):
            errors.append(f"UNAUTHORIZED_FILE_TOUCHED: '{rel_p}' not in contract.allowed_files")

    # 5. Protected canonical policy hash check (Mandatory Adjustment #2)
    protected_hashes = dict(contract.get("protected_file_hashes", {}))
    protected_hashes.setdefault(
        CANONICAL_FAST_2_1_1_POLICY_PATH,
        {
            "hash_mode": "canonical_json_sha256",
            "expected_sha256": CANONICAL_FAST_2_1_1_POLICY_SHA256,
        },
    )
    protected_hashes.setdefault(
        STRUCTURAL_FAST_V2_POLICY_PATH,
        {
            "hash_mode": "canonical_json_sha256",
            "expected_sha256": STRUCTURAL_FAST_V2_POLICY_SHA256,
        },
    )

    verified_protected_hashes: Dict[str, str] = {}
    for rel_prot, spec in protected_hashes.items():
        abs_prot = os.path.join(repo_dir, rel_prot)
        if not os.path.exists(abs_prot):
            errors.append(f"PROTECTED_FILE_MISSING: {rel_prot}")
            continue
        mode = spec.get("hash_mode", "canonical_json_sha256")
        expected_h = spec.get("expected_sha256")
        actual_h = (
            compute_canonical_json_sha256(abs_prot)
            if mode == "canonical_json_sha256"
            else compute_file_sha256(abs_prot)
        )
        verified_protected_hashes[rel_prot] = actual_h
        if actual_h != expected_h:
            errors.append(
                f"PROTECTED_HASH_VIOLATION: {rel_prot} ({mode}) actual='{actual_h}' != expected='{expected_h}'"
            )

    # 6. AST static scan on touched Python files under src/
    invariants = contract.get("invariants", {})
    forbid_company = invariants.get("forbid_company_specific_rules", True)
    forbid_null = invariants.get("forbid_pyarrow_null_columns", True)

    for rel_p in actual_touched:
        if rel_p.startswith("src/") and rel_p.endswith(".py"):
            abs_p = os.path.join(repo_dir, rel_p)
            ast_errs = scan_python_ast_invariants(
                abs_p,
                forbid_company_specific=forbid_company,
                forbid_pa_null=forbid_null,
            )
            errors.extend(ast_errs)

    # 7. Required artifacts check
    for req_art in contract.get("required_artifacts", []):
        abs_art = os.path.join(repo_dir, req_art)
        if not os.path.exists(abs_art):
            errors.append(f"REQUIRED_ARTIFACT_MISSING: {req_art}")
        elif req_art.endswith(".json"):
            try:
                with open(abs_art, "r", encoding="utf-8") as f:
                    json.load(f)
            except Exception as e:
                errors.append(f"REQUIRED_ARTIFACT_INVALID_JSON: {req_art}: {e}")

    # 8. Focalized pytest execution
    req_tests = contract.get("required_tests", [])
    pytest_exit_code = 0
    pytest_output = "SKIPPED_BY_FLAG"
    if run_pytest and req_tests:
        pytest_cmd = [sys.executable, "-m", "pytest"] + req_tests + ["-q"]
        proc = subprocess.run(
            pytest_cmd, cwd=repo_dir, capture_output=True, text=True, encoding="utf-8"
        )
        pytest_exit_code = proc.returncode
        pytest_output = (proc.stdout + "\n" + proc.stderr).strip()[-4000:]
        if pytest_exit_code != 0:
            errors.append(f"PYTEST_FAILED: exit_code={pytest_exit_code}")

    passed = len(errors) == 0
    report = {
        "verification_version": "1.0.0",
        "work_package_id": wp_id,
        "attempt": attempt,
        "passed": passed,
        "errors": errors,
        "head_commit_sha": head_sha,
        "baseline_commit_sha": baseline_sha,
        "touched_files_count": len(all_changed_paths),
        "touched_files": all_changed_paths,
        "verified_protected_hashes": verified_protected_hashes,
        "pytest_exit_code": pytest_exit_code,
        "pytest_output_tail": pytest_output,
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
    }

    audit_dir = os.path.join(repo_dir, "governance", "audits")
    os.makedirs(audit_dir, exist_ok=True)
    verif_path = os.path.join(audit_dir, f"{wp_id}.attempt_{attempt}.verification.json")
    with open(verif_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
        f.write("\n")

    return passed, errors, report


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Work Package delivery against contract")
    parser.add_argument("--wp-id", required=True)
    parser.add_argument("--contract", required=True)
    parser.add_argument("--attempt", type=int, required=True)
    parser.add_argument("--mutex-path", default=DEFAULT_MUTEX_PATH)
    parser.add_argument("--skip-pytest", action="store_true")
    args = parser.parse_args()

    passed, errors, report = verify_delivery(
        wp_id=args.wp_id,
        contract_path=args.contract,
        attempt=args.attempt,
        mutex_path=args.mutex_path,
        run_pytest=not args.skip_pytest,
    )
    print(json.dumps({"passed": passed, "errors": errors, "verified_protected_hashes": report.get("verified_protected_hashes")}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
