# -*- coding: utf-8 -*-
"""Mechanical Delivery Receipt Generator for Work Packages (DEC-20261025-037).

Executed by wp_implementer after completing code/test changes and before handing off to wp_auditor.
Generates `governance/receipts/<WP_ID>.attempt_<N>.receipt.json` capturing:
- baseline_commit_sha and current HEAD SHA;
- exact modified, created, and deleted files from `git status --porcelain` with SHA-256 hashes;
- execution result of the contract's `required_tests`;
- cryptographic receipt_sha256 over the canonical receipt payload.
"""

import os
import sys
import json
import hashlib
import argparse
import subprocess
from datetime import datetime, timezone
from typing import Dict, Any, List, Tuple

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def compute_file_sha256(filepath: str) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def parse_git_status_porcelain(repo_dir: str = FEDERALES_DIR) -> List[Tuple[str, str]]:
    out = subprocess.check_output(
        ["git", "status", "--porcelain", "-uall"], cwd=repo_dir, text=True, encoding="utf-8"
    )
    entries: List[Tuple[str, str]] = []
    for raw_line in out.splitlines():
        if not raw_line.strip():
            continue
        status_code = raw_line[:2].strip()
        rel_path = raw_line[3:].strip().strip('"').replace("\\", "/")
        if " -> " in rel_path:
            rel_path = rel_path.split(" -> ", 1)[1].strip().strip('"')
        entries.append((status_code, rel_path))
    return entries


def generate_receipt(
    wp_id: str,
    contract_path: str,
    attempt: int,
    repo_dir: str = FEDERALES_DIR,
    run_pytest: bool = True,
) -> Tuple[bool, str, Dict[str, Any]]:
    abs_contract = contract_path if os.path.isabs(contract_path) else os.path.join(repo_dir, contract_path)
    if not os.path.exists(abs_contract):
        return False, f"Contract not found: {contract_path}", {}

    with open(abs_contract, "r", encoding="utf-8") as f:
        contract = json.load(f)

    if contract.get("work_package_id") != wp_id:
        return False, f"Contract work_package_id mismatch: {contract.get('work_package_id')} != {wp_id}", {}

    head_sha = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=repo_dir, text=True, encoding="utf-8"
    ).strip()

    rel_contract = os.path.relpath(abs_contract, repo_dir).replace("\\", "/")
    ignored_infra_prefixes = (
        "governance/locks/wp_tree_mutex.json",
        f"governance/receipts/{wp_id}.",
        f"governance/audits/{wp_id}.",
        rel_contract,
    )

    status_entries = parse_git_status_porcelain(repo_dir)
    modified_files: Dict[str, str] = {}
    created_files: Dict[str, str] = {}
    deleted_files: List[str] = []

    for code, rel_p in status_entries:
        if any(rel_p == p or rel_p.startswith(p) for p in ignored_infra_prefixes):
            continue
        abs_p = os.path.join(repo_dir, rel_p)
        if "D" in code or not os.path.exists(abs_p):
            deleted_files.append(rel_p)
        elif code == "??" or "A" in code:
            if os.path.isfile(abs_p):
                created_files[rel_p] = compute_file_sha256(abs_p)
        else:
            if os.path.isfile(abs_p):
                modified_files[rel_p] = compute_file_sha256(abs_p)

    req_tests = contract.get("required_tests", [])
    pytest_cmd = [sys.executable, "-m", "pytest"] + req_tests + ["-q"]
    pytest_exit_code = 0
    pytest_output = "SKIPPED_BY_FLAG"

    if run_pytest and req_tests:
        proc = subprocess.run(
            pytest_cmd, cwd=repo_dir, capture_output=True, text=True, encoding="utf-8"
        )
        pytest_exit_code = proc.returncode
        pytest_output = (proc.stdout + "\n" + proc.stderr).strip()[-4000:]

    receipt_payload: Dict[str, Any] = {
        "receipt_version": "1.0.0",
        "work_package_id": wp_id,
        "hito_id": contract.get("hito_id"),
        "attempt": attempt,
        "contract_path": rel_contract,
        "contract_sha256": compute_file_sha256(abs_contract),
        "baseline_commit_sha": contract.get("baseline_commit_sha"),
        "head_commit_sha": head_sha,
        "head_matches_baseline": head_sha == contract.get("baseline_commit_sha"),
        "modified_files": dict(sorted(modified_files.items())),
        "created_files": dict(sorted(created_files.items())),
        "deleted_files": sorted(deleted_files),
        "pytest_command": " ".join(pytest_cmd),
        "pytest_exit_code": pytest_exit_code,
        "pytest_output_tail": pytest_output,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    }

    canon_bytes = json.dumps(receipt_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    receipt_payload["receipt_sha256"] = hashlib.sha256(canon_bytes).hexdigest()

    receipt_dir = os.path.join(repo_dir, "governance", "receipts")
    os.makedirs(receipt_dir, exist_ok=True)
    receipt_path = os.path.join(receipt_dir, f"{wp_id}.attempt_{attempt}.receipt.json")
    with open(receipt_path, "w", encoding="utf-8") as f:
        json.dump(receipt_payload, f, indent=2)
        f.write("\n")

    ok = (head_sha == contract.get("baseline_commit_sha")) and (pytest_exit_code == 0)
    msg = f"Receipt generated at {os.path.relpath(receipt_path, repo_dir)} (ok={ok})"
    return ok, msg, receipt_payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate mechanical delivery receipt for a Work Package")
    parser.add_argument("--wp-id", required=True)
    parser.add_argument("--contract", required=True)
    parser.add_argument("--attempt", type=int, required=True)
    parser.add_argument("--skip-pytest", action="store_true")
    args = parser.parse_args()

    ok, msg, payload = generate_receipt(
        wp_id=args.wp_id,
        contract_path=args.contract,
        attempt=args.attempt,
        run_pytest=not args.skip_pytest,
    )
    print(json.dumps({"ok": ok, "message": msg, "receipt_sha256": payload.get("receipt_sha256")}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
