import os
import json
import hashlib
import time
import subprocess
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple

ALLOWED_EVENT_TYPES = [
    "PROTOCOL_SEALED",
    "UNIVERSE_SEALED",
    "EXCLUSIONS_SEALED",
    "SELECTION_SEALED",
    "EXECUTION_STARTED",
    "RESULTS_SEALED",
    "VALIDATION_VERDICT_SEALED"
]

CANONICAL_VERIFIER_STATUSES = [
    "VERIFIED_LOCAL_CHAIN_ONLY",
    "VERIFIED_WITH_EXTERNAL_GIT_ANCHOR",
    "BROKEN_HASH_CHAIN",
    "ARTIFACT_HASH_MISMATCH",
    "EXTERNAL_ANCHOR_MISMATCH",
    "INVALID_EVENT_ORDER",
    "POLICY_MUTATION",
    "DIRTY_WORKING_TREE",
    "INCOMPLETE_CHAIN",
    "CROSS_VALIDATION_PARENT_REFERENCE",
    "UNSUPPORTED_SCHEMA_VERSION"
]

GENESIS_PARENT_HASH = "0" * 64
SUPPORTED_SCHEMA_VERSION = "1.0.0"


def canonical_json(data: Dict[str, Any]) -> str:
    """Produces strict canonical JSON: UTF-8, sorted keys, minimal separators, no NaN/Infinity."""
    return json.dumps(
        data,
        sort_keys=True,
        separators=(',', ':'),
        ensure_ascii=False,
        allow_nan=False
    )


def compute_file_sha256(file_path: str) -> str:
    """Computes exact SHA-256 over physical file bytes on disk."""
    hasher = hashlib.sha256()
    with open(file_path, 'rb') as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def compute_event_hash(event_payload: Dict[str, Any], parent_event_hash: str) -> str:
    """Computes event_hash = SHA256(canonical_payload_bytes + parent_event_hash_bytes)."""
    payload_clean = {k: v for k, v in event_payload.items() if k != "event_hash"}
    canonical_str = canonical_json(payload_clean)
    hasher = hashlib.sha256()
    hasher.update(canonical_str.encode('utf-8'))
    hasher.update(parent_event_hash.encode('utf-8'))
    return hasher.hexdigest()


def capture_git_state(repo_dir: Optional[str] = None) -> Dict[str, Any]:
    """Captures real Git telemetry directly from local repository commands."""
    cwd = repo_dir or os.getcwd()
    try:
        commit_sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=cwd, stderr=subprocess.DEVNULL
        ).decode().strip()
    except Exception:
        commit_sha = "0" * 40

    try:
        branch = subprocess.check_output(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=cwd, stderr=subprocess.DEVNULL
        ).decode().strip()
    except Exception:
        branch = "UNKNOWN_BRANCH"

    try:
        porcelain = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=cwd, stderr=subprocess.DEVNULL
        ).decode().strip()
    except Exception:
        porcelain = ""

    is_clean = (len(porcelain) == 0)
    porcelain_hash = hashlib.sha256(porcelain.encode('utf-8')).hexdigest() if porcelain else "0" * 64

    try:
        diff_out = subprocess.check_output(
            ["git", "diff", "HEAD"], cwd=cwd, stderr=subprocess.DEVNULL
        )
        tracked_diff_hash = hashlib.sha256(diff_out).hexdigest() if diff_out else "0" * 64
    except Exception:
        tracked_diff_hash = "0" * 64

    try:
        untracked = subprocess.check_output(
            ["git", "ls-files", "--others", "--exclude-standard"], cwd=cwd, stderr=subprocess.DEVNULL
        )
        untracked_hash = hashlib.sha256(untracked).hexdigest() if untracked else "0" * 64
    except Exception:
        untracked_hash = "0" * 64

    return {
        "source_code_commit": commit_sha,
        "git_branch": branch,
        "working_tree_clean": is_clean,
        "git_status_porcelain_hash": porcelain_hash,
        "tracked_diff_hash": tracked_diff_hash,
        "untracked_file_manifest_hash": untracked_hash
    }


class ValidationSealRegistry:
    """Append-only, cryptographically hash-chained registry for validation phase seals."""

    def __init__(self, registry_path: str, repo_dir: Optional[str] = None):
        self.registry_path = registry_path
        self.repo_dir = repo_dir or os.path.dirname(os.path.abspath(registry_path))
        os.makedirs(os.path.dirname(os.path.abspath(registry_path)), exist_ok=True)

    def get_events_for_validation(self, validation_id: str) -> List[Dict[str, Any]]:
        """Reads all events for a given validation_id."""
        if not os.path.exists(self.registry_path):
            return []
        events = []
        with open(self.registry_path, 'r', encoding='utf-8') as f:
            for line in f:
                line_str = line.strip()
                if line_str:
                    evt = json.loads(line_str)
                    if evt.get("validation_id") == validation_id:
                        events.append(evt)
        return events

    def append_event(
        self,
        validation_id: str,
        event_type: str,
        artifact_path: str,
        artifact_size: int,
        artifact_byte_hash: str,
        code_commit: Optional[str] = None,
        working_tree_status: Optional[str] = None,
        policy_hash: Optional[str] = None,
        schema_version: str = SUPPORTED_SCHEMA_VERSION,
        host_fingerprint: Optional[str] = None,
        custom_monotonic_timestamp: Optional[float] = None,
        custom_process_id: Optional[int] = None,
        custom_created_at_utc: Optional[str] = None,
        enforce_clean_working_tree: bool = False
    ) -> Dict[str, Any]:
        """Appends a cryptographically verified and hash-chained event to the registry."""
        if event_type not in ALLOWED_EVENT_TYPES:
            raise ValueError(f"Invalid event_type: {event_type}. Must be one of {ALLOWED_EVENT_TYPES}")

        # Capture real Git state
        git_state = capture_git_state(self.repo_dir)
        source_commit = code_commit or git_state["source_code_commit"]
        is_clean = git_state["working_tree_clean"]
        wt_status = working_tree_status or ("CLEAN" if is_clean else "DIRTY")

        if enforce_clean_working_tree and wt_status != "CLEAN":
            raise ValueError("DIRTY_WORKING_TREE: Confirmatory seal emission blocked because Git working tree is dirty.")

        existing_events = self.get_events_for_validation(validation_id)
        if not existing_events:
            event_sequence = 1
            parent_event_hash = GENESIS_PARENT_HASH
        else:
            last_event = existing_events[-1]
            event_sequence = last_event["event_sequence"] + 1
            parent_event_hash = last_event["event_hash"]

        created_at_utc = custom_created_at_utc or datetime.now(timezone.utc).isoformat()
        monotonic_ts = custom_monotonic_timestamp if custom_monotonic_timestamp is not None else time.monotonic()
        pid = custom_process_id if custom_process_id is not None else os.getpid()
        host = host_fingerprint or os.environ.get("COMPUTERNAME", "UNKNOWN_HOST")

        event_payload = {
            "schema_version": schema_version,
            "validation_id": validation_id,
            "event_sequence": event_sequence,
            "event_type": event_type,
            "artifact_path": artifact_path,
            "artifact_size": artifact_size,
            "artifact_byte_hash": artifact_byte_hash,
            "parent_event_hash": parent_event_hash,
            "created_at_utc": created_at_utc,
            "monotonic_timestamp": monotonic_ts,
            "process_id": pid,
            "host_fingerprint": host,
            "code_commit": source_commit,
            "working_tree_status": wt_status,
            "git_telemetry": {
                "source_code_commit": source_commit,
                "git_branch": git_state["git_branch"],
                "working_tree_clean": (wt_status == "CLEAN"),
                "git_status_porcelain_hash": git_state["git_status_porcelain_hash"],
                "tracked_diff_hash": git_state["tracked_diff_hash"],
                "untracked_file_manifest_hash": git_state["untracked_file_manifest_hash"]
            }
        }
        if policy_hash is not None:
            event_payload["policy_hash"] = policy_hash

        # Compute deterministic event_hash
        event_hash = compute_event_hash(event_payload, parent_event_hash)
        event_payload["event_hash"] = event_hash

        # Write canonical line to append-only file
        line_to_write = canonical_json(event_payload) + "\n"
        with open(self.registry_path, 'a', encoding='utf-8') as f:
            f.write(line_to_write)
            f.flush()
            os.fsync(f.fileno())

        return event_payload


def verify_validation_seal_registry(
    registry_path: str,
    base_dir: Optional[str] = None,
    target_validation_id: Optional[str] = None,
    verify_disk_artifacts: bool = True,
    require_full_lifecycle: bool = True,
    external_anchor: Optional[Dict[str, Any]] = None,
    external_repo_dir: Optional[str] = None
) -> Dict[str, Any]:
    """
    Independent validator of the validation seal registry.
    Executes exactly 13 canonical checks covering all 11 canonical statuses.
    """
    report = {
        "seal_chain_status": "VERIFIED_LOCAL_CHAIN_ONLY",
        "first_invalid_event": None,
        "invalid_reason": None,
        "total_events_verified": 0,
        "target_validation_id": target_validation_id,
        "declared_check_count": 13,
        "implemented_check_count": 13,
        "checks_executed": [],
        "artifact_mismatches": [],
        "sequence_gaps": [],
        "policy_mutations": [],
        "temporal_order_violations": [],
        "external_anchor_verified": False,
        "verified_events": []
    }

    if not os.path.exists(registry_path):
        report["seal_chain_status"] = "INCOMPLETE_CHAIN"
        report["invalid_reason"] = f"Registry file not found at {registry_path}"
        return report

    all_raw_lines = []
    with open(registry_path, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, start=1):
            s = line.strip()
            if s:
                all_raw_lines.append((line_num, s))

    if not all_raw_lines:
        report["seal_chain_status"] = "INCOMPLETE_CHAIN"
        report["invalid_reason"] = "Registry file is empty"
        return report

    # Parse JSON
    parsed_events = []
    for line_num, raw in all_raw_lines:
        try:
            evt = json.loads(raw)
            parsed_events.append((line_num, evt))
        except Exception as e:
            report["seal_chain_status"] = "BROKEN_HASH_CHAIN"
            report["first_invalid_event"] = line_num
            report["invalid_reason"] = f"JSON parse error at line {line_num}: {str(e)}"
            return report

    # Group by validation_id
    grouped_by_val: Dict[str, List[Tuple[int, Dict[str, Any]]]] = {}
    for line_num, evt in parsed_events:
        vid = evt.get("validation_id", "UNKNOWN")
        grouped_by_val.setdefault(vid, []).append((line_num, evt))

    # Determine target validation
    if target_validation_id:
        if target_validation_id not in grouped_by_val:
            report["seal_chain_status"] = "INCOMPLETE_CHAIN"
            report["invalid_reason"] = f"Target validation_id {target_validation_id} not found in registry"
            return report
        val_list = [target_validation_id]
    else:
        val_list = list(grouped_by_val.keys())

    # Verify each validation group
    for vid in val_list:
        evts = grouped_by_val[vid]
        expected_parent_hash = GENESIS_PARENT_HASH
        last_seq = 0
        type_order_index = -1
        active_policy_hash = None
        protocol_idx = None
        selection_idx = None
        execution_idx = None
        results_idx = None
        verdict_seen = False

        for line_num, evt in evts:
            seq = evt.get("event_sequence")
            etype = evt.get("event_type")
            parent_h = evt.get("parent_event_hash")
            e_hash = evt.get("event_hash")
            s_ver = evt.get("schema_version")
            art_path = evt.get("artifact_path")
            art_hash = evt.get("artifact_byte_hash")
            art_size = evt.get("artifact_size")
            pol_hash = evt.get("policy_hash")
            wt_status = evt.get("working_tree_status", "CLEAN")

            # CHK_01_SCHEMA_VERSION
            if s_ver != SUPPORTED_SCHEMA_VERSION:
                report["seal_chain_status"] = "UNSUPPORTED_SCHEMA_VERSION"
                report["first_invalid_event"] = seq
                report["invalid_reason"] = f"Unsupported schema version: {s_ver}"
                return report

            # CHK_02_VALIDATION_ID_ISOLATION
            if seq == 1 and parent_h != GENESIS_PARENT_HASH:
                report["seal_chain_status"] = "CROSS_VALIDATION_PARENT_REFERENCE"
                report["first_invalid_event"] = seq
                report["invalid_reason"] = f"Event 1 in validation {vid} has non-genesis parent hash"
                return report

            # CHK_03_CONTIGUOUS_SEQUENCE
            if seq != last_seq + 1:
                report["seal_chain_status"] = "INVALID_EVENT_ORDER"
                report["first_invalid_event"] = seq
                report["invalid_reason"] = f"Sequence gap or duplicate: expected {last_seq + 1}, found {seq}"
                report["sequence_gaps"].append({"line": line_num, "expected": last_seq + 1, "found": seq})
                return report
            last_seq = seq

            # CHK_04_LIFECYCLE_ORDER
            if etype not in ALLOWED_EVENT_TYPES:
                report["seal_chain_status"] = "INVALID_EVENT_ORDER"
                report["first_invalid_event"] = seq
                report["invalid_reason"] = f"Unknown event type: {etype}"
                return report

            current_type_idx = ALLOWED_EVENT_TYPES.index(etype)
            if current_type_idx < type_order_index:
                report["seal_chain_status"] = "INVALID_EVENT_ORDER"
                report["first_invalid_event"] = seq
                report["invalid_reason"] = f"Event type {etype} appeared out of required lifecycle order"
                report["temporal_order_violations"].append({"sequence": seq, "event_type": etype})
                return report
            type_order_index = current_type_idx

            if etype == "PROTOCOL_SEALED":
                protocol_idx = seq
            elif etype == "SELECTION_SEALED":
                selection_idx = seq
            elif etype == "EXECUTION_STARTED":
                execution_idx = seq
            elif etype == "RESULTS_SEALED":
                results_idx = seq
            elif etype == "VALIDATION_VERDICT_SEALED":
                verdict_seen = True

            # CHK_05_POLICY_HASH_INVARIANCE
            if pol_hash is not None:
                if active_policy_hash is None:
                    active_policy_hash = pol_hash
                elif active_policy_hash != pol_hash:
                    report["seal_chain_status"] = "POLICY_MUTATION"
                    report["first_invalid_event"] = seq
                    report["invalid_reason"] = f"Policy hash mutated during run: {active_policy_hash} -> {pol_hash}"
                    report["policy_mutations"].append({"sequence": seq, "expected": active_policy_hash, "found": pol_hash})
                    return report

            # CHK_06_DISK_ARTIFACT_SIZE_AND_HASH (mtime is completely ignored)
            if verify_disk_artifacts and art_path:
                resolved = art_path
                if base_dir and not os.path.isabs(resolved):
                    resolved = os.path.join(base_dir, resolved)

                if not os.path.exists(resolved):
                    report["seal_chain_status"] = "ARTIFACT_HASH_MISMATCH"
                    report["first_invalid_event"] = seq
                    report["invalid_reason"] = f"Artifact not found on disk at {resolved}"
                    report["artifact_mismatches"].append({"sequence": seq, "path": resolved, "error": "NOT_FOUND"})
                    return report

                disk_size = os.path.getsize(resolved)
                if disk_size != art_size:
                    report["seal_chain_status"] = "ARTIFACT_HASH_MISMATCH"
                    report["first_invalid_event"] = seq
                    report["invalid_reason"] = f"Artifact size mismatch for {art_path}: registered {art_size}, disk has {disk_size}"
                    report["artifact_mismatches"].append({"sequence": seq, "path": resolved, "registered_size": art_size, "disk_size": disk_size})
                    return report

                disk_hash = compute_file_sha256(resolved)
                if disk_hash != art_hash:
                    report["seal_chain_status"] = "ARTIFACT_HASH_MISMATCH"
                    report["first_invalid_event"] = seq
                    report["invalid_reason"] = f"Artifact byte hash mismatch for {art_path}: registered {art_hash}, disk has {disk_hash}"
                    report["artifact_mismatches"].append({"sequence": seq, "path": resolved, "registered_hash": art_hash, "disk_hash": disk_hash})
                    return report

            # CHK_07_PARENT_HASH_CHAIN
            if parent_h != expected_parent_hash:
                report["seal_chain_status"] = "BROKEN_HASH_CHAIN"
                report["first_invalid_event"] = seq
                report["invalid_reason"] = f"Parent hash mismatch at event {seq}: expected {expected_parent_hash}, found {parent_h}"
                return report

            # CHK_08_EVENT_HASH_RECOMPUTATION
            recomputed = compute_event_hash(evt, parent_h)
            if recomputed != e_hash:
                report["seal_chain_status"] = "BROKEN_HASH_CHAIN"
                report["first_invalid_event"] = seq
                report["invalid_reason"] = f"Event hash recomputation failed at event {seq}: expected {recomputed}, found {e_hash}"
                return report

            # CHK_10_WORKING_TREE_CLEANLINESS
            if wt_status != "CLEAN":
                report["seal_chain_status"] = "DIRTY_WORKING_TREE"
                report["first_invalid_event"] = seq
                report["invalid_reason"] = f"Event {seq} was sealed with a dirty Git working tree"
                return report

            expected_parent_hash = e_hash
            report["total_events_verified"] += 1
            report["verified_events"].append({"sequence": seq, "event_type": etype, "event_hash": e_hash})

        # CHK_09_STAGE_PRECEDENCE
        if protocol_idx and selection_idx and protocol_idx >= selection_idx:
            report["seal_chain_status"] = "INVALID_EVENT_ORDER"
            report["invalid_reason"] = "Protocol must precede selection in lifecycle"
            return report

        if selection_idx and execution_idx and selection_idx >= execution_idx:
            report["seal_chain_status"] = "INVALID_EVENT_ORDER"
            report["invalid_reason"] = "Selection must precede execution in lifecycle"
            return report

        if execution_idx and results_idx and execution_idx >= results_idx:
            report["seal_chain_status"] = "INVALID_EVENT_ORDER"
            report["invalid_reason"] = "Execution must precede results in lifecycle"
            return report

        # CHK_11_LIFECYCLE_COMPLETION
        if require_full_lifecycle and not verdict_seen:
            report["seal_chain_status"] = "INCOMPLETE_CHAIN"
            report["invalid_reason"] = f"Validation chain {vid} did not reach VALIDATION_VERDICT_SEALED"
            return report

    # CHK_12_EXTERNAL_GIT_ANCHOR_ANCESTRY & CHK_13_EXTERNAL_GIT_ANCHOR_ARTIFACT_MATCH
    if external_anchor is not None:
        commit_a = external_anchor.get("commit_a_protocol")
        commit_b = external_anchor.get("commit_b_selection")
        commit_c = external_anchor.get("commit_c_results")
        repo_cwd = external_repo_dir or base_dir or os.getcwd()

        if not (commit_a and commit_b and commit_c):
            report["seal_chain_status"] = "EXTERNAL_ANCHOR_MISMATCH"
            report["invalid_reason"] = "External anchor specification missing commit hashes A, B, or C"
            return report

        # Test A is ancestor of B
        try:
            r_ab = subprocess.run(
                ["git", "merge-base", "--is-ancestor", commit_a, commit_b],
                cwd=repo_cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            if r_ab.returncode != 0:
                report["seal_chain_status"] = "EXTERNAL_ANCHOR_MISMATCH"
                report["invalid_reason"] = f"Commit A ({commit_a[:8]}) is not an ancestor of Commit B ({commit_b[:8]})"
                return report
        except Exception as e:
            report["seal_chain_status"] = "EXTERNAL_ANCHOR_MISMATCH"
            report["invalid_reason"] = f"Failed executing git merge-base for A->B: {str(e)}"
            return report

        # Test B is ancestor of C
        try:
            r_bc = subprocess.run(
                ["git", "merge-base", "--is-ancestor", commit_b, commit_c],
                cwd=repo_cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            if r_bc.returncode != 0:
                report["seal_chain_status"] = "EXTERNAL_ANCHOR_MISMATCH"
                report["invalid_reason"] = f"Commit B ({commit_b[:8]}) is not an ancestor of Commit C ({commit_c[:8]})"
                return report
        except Exception as e:
            report["seal_chain_status"] = "EXTERNAL_ANCHOR_MISMATCH"
            report["invalid_reason"] = f"Failed executing git merge-base for B->C: {str(e)}"
            return report

        # CHK_13: Verify artifact bytes in Git commits match sealed hashes
        expected_artifacts = external_anchor.get("expected_commit_artifacts", {})
        for commit_ref, art_items in expected_artifacts.items():
            for art_rel_path, expected_hash in art_items.items():
                try:
                    git_blob = subprocess.check_output(
                        ["git", "show", f"{commit_ref}:{art_rel_path}"],
                        cwd=repo_cwd, stderr=subprocess.DEVNULL
                    )
                    blob_hash = hashlib.sha256(git_blob).hexdigest()
                    if blob_hash != expected_hash:
                        report["seal_chain_status"] = "EXTERNAL_ANCHOR_MISMATCH"
                        report["invalid_reason"] = f"Git object {commit_ref[:8]}:{art_rel_path} byte hash mismatch: expected {expected_hash}, found {blob_hash}"
                        return report
                except Exception as e:
                    report["seal_chain_status"] = "EXTERNAL_ANCHOR_MISMATCH"
                    report["invalid_reason"] = f"Failed retrieving git object {commit_ref[:8]}:{art_rel_path}: {str(e)}"
                    return report

        report["external_anchor_verified"] = True
        report["seal_chain_status"] = "VERIFIED_WITH_EXTERNAL_GIT_ANCHOR"

    return report
