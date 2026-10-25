# -*- coding: utf-8 -*-
"""Mechanical On-Disk Working Tree Mutex for Multi-Agent Work Packages (DEC-20261025-037).

Enforces strict mutual exclusion between wp_implementer (Flash 3.8) and wp_auditor (Gemini Pro 3.1)
via the canonical on-disk state file `governance/locks/wp_tree_mutex.json`.

Invariants enforced:
1. wp_implementer and wp_auditor can never be active simultaneously.
2. No new Work Package (attempt 1) can start if `git status --porcelain` is dirty or `HEAD != baseline_commit_sha`.
3. Retry attempts (attempt > 1) require a persisted `REJECTED` audit artifact from `attempt - 1`.
4. Maximum 3 attempts per Work Package (`max_rejections_before_escalation = 2`). Attempt > 3 transitions to `ESCALATED_LOCKED`.
5. Auditor cannot transition to `AUDITING` unless a mechanical receipt exists for `(wp_id, attempt)` and `HEAD == baseline_commit_sha`.
6. Releasing mutex after approval requires a persisted `APPROVED` audit artifact for `(wp_id, attempt)`.
"""

import os
import sys
import json
import argparse
import subprocess
from datetime import datetime, timezone
from typing import Dict, Any, Optional, Tuple

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULT_MUTEX_PATH = os.path.join(FEDERALES_DIR, "governance", "locks", "wp_tree_mutex.json")
MAX_ATTEMPTS = 3

VALID_STATUSES = {
    "IDLE",
    "IMPLEMENTING",
    "READY_FOR_AUDIT",
    "AUDITING",
    "AWAITING_CORRECTION",
    "ESCALATED_LOCKED",
}


def get_git_head(repo_dir: str = FEDERALES_DIR) -> str:
    out = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=repo_dir, text=True, encoding="utf-8"
    )
    return out.strip()


def get_git_status_porcelain(repo_dir: str = FEDERALES_DIR) -> str:
    out = subprocess.check_output(
        ["git", "status", "--porcelain"], cwd=repo_dir, text=True, encoding="utf-8"
    )
    return out.strip()


def load_mutex(mutex_path: str = DEFAULT_MUTEX_PATH) -> Dict[str, Any]:
    if not os.path.exists(mutex_path):
        return {
            "schema_version": "1.0.0",
            "status": "IDLE",
            "active_wp_id": None,
            "active_owner": None,
            "attempt": 0,
            "baseline_commit_sha": None,
            "contract_path": None,
            "last_closed_wp_id": None,
            "last_closed_attempt": 0,
            "escalation_reason": None,
            "updated_at_utc": "2026-10-26T00:00:00Z",
        }
    with open(mutex_path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_mutex(state: Dict[str, Any], mutex_path: str = DEFAULT_MUTEX_PATH) -> None:
    os.makedirs(os.path.dirname(mutex_path), exist_ok=True)
    with open(mutex_path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
        f.write("\n")


def acquire_for_implementer(
    wp_id: str,
    contract_path: str,
    attempt: int,
    mutex_path: str = DEFAULT_MUTEX_PATH,
    repo_dir: str = FEDERALES_DIR,
) -> Tuple[bool, str, Dict[str, Any]]:
    state = load_mutex(mutex_path)

    if state.get("status") == "ESCALATED_LOCKED":
        return False, f"MUTEX_ESCALATED_LOCKED: {state.get('escalation_reason')}", state

    if state.get("status") in ("IMPLEMENTING", "AUDITING"):
        return (
            False,
            f"MUTEX_BUSY: Currently held by '{state.get('active_owner')}' in status '{state.get('status')}' for '{state.get('active_wp_id')}'",
            state,
        )

    abs_contract = contract_path if os.path.isabs(contract_path) else os.path.join(repo_dir, contract_path)
    if not os.path.exists(abs_contract):
        return False, f"CONTRACT_NOT_FOUND: {contract_path}", state

    with open(abs_contract, "r", encoding="utf-8") as f:
        contract = json.load(f)

    if contract.get("work_package_id") != wp_id:
        return False, f"CONTRACT_WP_MISMATCH: expected {wp_id}, got {contract.get('work_package_id')}", state

    expected_baseline = contract.get("baseline_commit_sha")
    current_head = get_git_head(repo_dir)
    if current_head != expected_baseline:
        return (
            False,
            f"BASELINE_SHA_MISMATCH: current HEAD '{current_head}' != contract baseline '{expected_baseline}'",
            state,
        )

    if attempt < 1:
        return False, f"INVALID_ATTEMPT: {attempt} (must be >= 1)", state

    if attempt > MAX_ATTEMPTS:
        state.update({
            "status": "ESCALATED_LOCKED",
            "active_wp_id": wp_id,
            "active_owner": "ARGON_4_0",
            "attempt": attempt,
            "escalation_reason": f"Attempt {attempt} exceeds MAX_ATTEMPTS={MAX_ATTEMPTS} for {wp_id}",
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        })
        save_mutex(state, mutex_path)
        return False, f"MAX_ATTEMPTS_EXCEEDED: Escalated {wp_id} to ARGON_4_0", state

    if attempt == 1:
        if state.get("status") != "IDLE":
            return False, f"MUTEX_NOT_IDLE: Attempt 1 requires IDLE status (got '{state.get('status')}')", state
        porcelain = get_git_status_porcelain(repo_dir)
        # Allow only the contract file itself to be untracked/modified before attempt 1 if Argon just created it
        rel_contract = os.path.relpath(abs_contract, repo_dir).replace("\\", "/")
        dirty_lines = [
            line for line in porcelain.splitlines()
            if line.strip() and not line.strip().endswith(rel_contract)
        ]
        if dirty_lines:
            return (
                False,
                f"DIRTY_WORKING_TREE_ON_NEW_WP: Working tree must be clean before attempt 1. Dirty: {dirty_lines}",
                state,
            )
    else:
        if state.get("status") != "AWAITING_CORRECTION" or state.get("active_wp_id") != wp_id:
            return (
                False,
                f"INVALID_RETRY_STATE: Attempt {attempt} requires AWAITING_CORRECTION for {wp_id} (got status='{state.get('status')}', wp='{state.get('active_wp_id')}')",
                state,
            )
        prev_audit_path = os.path.join(
            repo_dir, "governance", "audits", f"{wp_id}.attempt_{attempt - 1}.audit.json"
        )
        if not os.path.exists(prev_audit_path):
            return (
                False,
                f"MISSING_REJECTION_ARTIFACT: Cannot start attempt {attempt} without persisted audit artifact at {prev_audit_path}",
                state,
            )
        with open(prev_audit_path, "r", encoding="utf-8") as f:
            prev_audit = json.load(f)
        if prev_audit.get("verdict") != "REJECTED":
            return (
                False,
                f"INVALID_PREVIOUS_AUDIT_VERDICT: Expected REJECTED in {prev_audit_path}, got '{prev_audit.get('verdict')}'",
                state,
            )

    rel_contract_norm = os.path.relpath(abs_contract, repo_dir).replace("\\", "/")
    state.update({
        "status": "IMPLEMENTING",
        "active_wp_id": wp_id,
        "active_owner": "wp_implementer",
        "attempt": attempt,
        "baseline_commit_sha": expected_baseline,
        "contract_path": rel_contract_norm,
        "escalation_reason": None,
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
    })
    save_mutex(state, mutex_path)
    return True, f"Acquired IMPLEMENTING lock for {wp_id} (attempt {attempt})", state


def mark_ready_for_audit(
    wp_id: str,
    attempt: int,
    mutex_path: str = DEFAULT_MUTEX_PATH,
    repo_dir: str = FEDERALES_DIR,
) -> Tuple[bool, str, Dict[str, Any]]:
    state = load_mutex(mutex_path)
    if (
        state.get("status") != "IMPLEMENTING"
        or state.get("active_wp_id") != wp_id
        or state.get("active_owner") != "wp_implementer"
        or state.get("attempt") != attempt
    ):
        return (
            False,
            f"INVALID_HANDOFF_STATE: Expected IMPLEMENTING by wp_implementer for {wp_id} attempt {attempt}, got {state}",
            state,
        )

    receipt_path = os.path.join(repo_dir, "governance", "receipts", f"{wp_id}.attempt_{attempt}.receipt.json")
    if not os.path.exists(receipt_path):
        return False, f"MISSING_RECEIPT: Cannot hand off to audit without {receipt_path}", state

    state.update({
        "status": "READY_FOR_AUDIT",
        "active_owner": None,
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
    })
    save_mutex(state, mutex_path)
    return True, f"Marked {wp_id} (attempt {attempt}) READY_FOR_AUDIT", state


def acquire_for_auditor(
    wp_id: str,
    attempt: int,
    mutex_path: str = DEFAULT_MUTEX_PATH,
    repo_dir: str = FEDERALES_DIR,
) -> Tuple[bool, str, Dict[str, Any]]:
    state = load_mutex(mutex_path)
    if state.get("status") not in ("READY_FOR_AUDIT", "IMPLEMENTING") or state.get("active_wp_id") != wp_id or state.get("attempt") != attempt:
        return (
            False,
            f"INVALID_AUDIT_ACQUIRE_STATE: Expected READY_FOR_AUDIT for {wp_id} attempt {attempt}, got {state}",
            state,
        )

    receipt_path = os.path.join(repo_dir, "governance", "receipts", f"{wp_id}.attempt_{attempt}.receipt.json")
    if not os.path.exists(receipt_path):
        return False, f"MISSING_RECEIPT: Cannot start audit without {receipt_path}", state

    current_head = get_git_head(repo_dir)
    if current_head != state.get("baseline_commit_sha"):
        return (
            False,
            f"BASELINE_DRIFT_DETECTED: HEAD '{current_head}' != baseline '{state.get('baseline_commit_sha')}'",
            state,
        )

    state.update({
        "status": "AUDITING",
        "active_owner": "wp_auditor",
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
    })
    save_mutex(state, mutex_path)
    return True, f"Acquired AUDITING lock for {wp_id} (attempt {attempt})", state


def record_audit_verdict(
    wp_id: str,
    attempt: int,
    verdict: str,
    mutex_path: str = DEFAULT_MUTEX_PATH,
    repo_dir: str = FEDERALES_DIR,
) -> Tuple[bool, str, Dict[str, Any]]:
    state = load_mutex(mutex_path)
    if (
        state.get("status") != "AUDITING"
        or state.get("active_wp_id") != wp_id
        or state.get("active_owner") != "wp_auditor"
        or state.get("attempt") != attempt
    ):
        return False, f"INVALID_VERDICT_STATE: Auditor does not hold AUDITING lock for {wp_id} attempt {attempt}", state

    audit_path = os.path.join(repo_dir, "governance", "audits", f"{wp_id}.attempt_{attempt}.audit.json")
    if not os.path.exists(audit_path):
        return False, f"MISSING_AUDIT_ARTIFACT: Audit verdict requires persisted file at {audit_path}", state

    with open(audit_path, "r", encoding="utf-8") as f:
        audit_data = json.load(f)

    if audit_data.get("verdict") != verdict:
        return (
            False,
            f"AUDIT_VERDICT_MISMATCH: CLI verdict '{verdict}' != persisted audit.json verdict '{audit_data.get('verdict')}'",
            state,
        )

    if verdict == "REJECTED":
        if attempt >= MAX_ATTEMPTS:
            state.update({
                "status": "ESCALATED_LOCKED",
                "active_owner": "ARGON_4_0",
                "escalation_reason": f"Attempt {attempt} REJECTED (reached MAX_ATTEMPTS={MAX_ATTEMPTS}); escalated to Argon 4.0",
                "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            })
            save_mutex(state, mutex_path)
            return True, f"Attempt {attempt} REJECTED; max attempts reached -> ESCALATED_LOCKED", state
        else:
            state.update({
                "status": "AWAITING_CORRECTION",
                "active_owner": None,
                "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            })
            save_mutex(state, mutex_path)
            return True, f"Attempt {attempt} REJECTED; mutex transitioned to AWAITING_CORRECTION", state

    elif verdict == "APPROVED":
        state.update({
            "status": "IDLE",
            "active_wp_id": None,
            "active_owner": None,
            "attempt": 0,
            "baseline_commit_sha": None,
            "contract_path": None,
            "last_closed_wp_id": wp_id,
            "last_closed_attempt": attempt,
            "escalation_reason": None,
            "updated_at_utc": "2026-10-26T00:00:00Z",
        })
        save_mutex(state, mutex_path)
        return True, f"Attempt {attempt} APPROVED; mutex released to IDLE for commit", state

    return False, f"UNSUPPORTED_VERDICT: {verdict}", state


def main() -> int:
    parser = argparse.ArgumentParser(description="Work Package Tree Mutex Manager")
    sub = parser.add_subparsers(dest="command", required=True)

    p_impl = sub.add_parser("acquire-implementer")
    p_impl.add_argument("--wp-id", required=True)
    p_impl.add_argument("--contract", required=True)
    p_impl.add_argument("--attempt", type=int, required=True)
    p_impl.add_argument("--mutex-path", default=DEFAULT_MUTEX_PATH)

    p_ready = sub.add_parser("ready-for-audit")
    p_ready.add_argument("--wp-id", required=True)
    p_ready.add_argument("--attempt", type=int, required=True)
    p_ready.add_argument("--mutex-path", default=DEFAULT_MUTEX_PATH)

    p_aud = sub.add_parser("acquire-auditor")
    p_aud.add_argument("--wp-id", required=True)
    p_aud.add_argument("--attempt", type=int, required=True)
    p_aud.add_argument("--mutex-path", default=DEFAULT_MUTEX_PATH)

    p_verd = sub.add_parser("record-verdict")
    p_verd.add_argument("--wp-id", required=True)
    p_verd.add_argument("--attempt", type=int, required=True)
    p_verd.add_argument("--verdict", choices=["APPROVED", "REJECTED"], required=True)
    p_verd.add_argument("--mutex-path", default=DEFAULT_MUTEX_PATH)

    p_stat = sub.add_parser("status")
    p_stat.add_argument("--mutex-path", default=DEFAULT_MUTEX_PATH)

    args = parser.parse_args()
    if args.command == "status":
        st = load_mutex(args.mutex_path)
        print(json.dumps(st, indent=2))
        return 0

    if args.command == "acquire-implementer":
        ok, msg, st = acquire_for_implementer(args.wp_id, args.contract, args.attempt, args.mutex_path)
    elif args.command == "ready-for-audit":
        ok, msg, st = mark_ready_for_audit(args.wp_id, args.attempt, args.mutex_path)
    elif args.command == "acquire-auditor":
        ok, msg, st = acquire_for_auditor(args.wp_id, args.attempt, args.mutex_path)
    elif args.command == "record-verdict":
        ok, msg, st = record_audit_verdict(args.wp_id, args.attempt, args.verdict, args.mutex_path)
    else:
        return 1

    print(json.dumps({"ok": ok, "message": msg, "mutex_state": st}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
