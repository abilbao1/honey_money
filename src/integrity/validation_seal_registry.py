import os
import json
import hashlib
import time
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

ALLOWED_EVENT_TYPES = [
    "PROTOCOL_SEALED",
    "UNIVERSE_SEALED",
    "EXCLUSIONS_SEALED",
    "SELECTION_SEALED",
    "EXECUTION_STARTED",
    "RESULTS_SEALED",
    "VALIDATION_VERDICT_SEALED"
]

GENESIS_PARENT_HASH = "0" * 64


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


class ValidationSealRegistry:
    """Append-only, cryptographically hash-chained registry for validation phase seals."""

    def __init__(self, registry_path: str):
        self.registry_path = registry_path
        os.makedirs(os.path.dirname(os.path.abspath(registry_path)), exist_ok=True)

    def get_last_event(self) -> Optional[Dict[str, Any]]:
        """Reads the last recorded event in the registry file."""
        if not os.path.exists(self.registry_path):
            return None
        last_line = None
        with open(self.registry_path, 'r', encoding='utf-8') as f:
            for line in f:
                line_str = line.strip()
                if line_str:
                    last_line = line_str
        if last_line:
            return json.loads(last_line)
        return None

    def append_event(
        self,
        validation_id: str,
        event_type: str,
        artifact_path: str,
        artifact_size: int,
        artifact_byte_hash: str,
        code_commit: str,
        working_tree_status: str,
        policy_hash: Optional[str] = None,
        schema_version: str = "1.0.0",
        host_fingerprint: Optional[str] = None,
        custom_monotonic_timestamp: Optional[float] = None,
        custom_process_id: Optional[int] = None,
        custom_created_at_utc: Optional[str] = None
    ) -> Dict[str, Any]:
        """Appends a cryptographically verified and hash-chained event to the registry."""
        if event_type not in ALLOWED_EVENT_TYPES:
            raise ValueError(f"Invalid event_type: {event_type}. Must be one of {ALLOWED_EVENT_TYPES}")

        last_event = self.get_last_event()
        if last_event is None:
            event_sequence = 1
            parent_event_hash = GENESIS_PARENT_HASH
        else:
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
            "code_commit": code_commit,
            "working_tree_status": working_tree_status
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
    verify_disk_artifacts: bool = True,
    external_anchor: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Independent validator of the validation seal registry.
    Operates without trusting generation environment or filesystem mtime.
    """
    report = {
        "seal_chain_status": "VERIFIED",
        "first_invalid_event": None,
        "invalid_reason": None,
        "total_events_verified": 0,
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

    events = []
    with open(registry_path, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, start=1):
            line_str = line.strip()
            if not line_str:
                continue
            try:
                evt = json.loads(line_str)
                events.append((line_num, evt))
            except Exception as e:
                report["seal_chain_status"] = "BROKEN_HASH_CHAIN"
                report["first_invalid_event"] = line_num
                report["invalid_reason"] = f"JSON parse error on line {line_num}: {str(e)}"
                return report

    if not events:
        report["seal_chain_status"] = "INCOMPLETE_CHAIN"
        report["invalid_reason"] = "Registry file is empty"
        return report

    expected_parent_hash = GENESIS_PARENT_HASH
    last_seq = 0
    type_order_index = -1
    active_policy_hash = None

    # Precedence checkpoints
    protocol_event_idx = None
    selection_event_idx = None
    execution_event_idx = None
    results_event_idx = None

    for line_num, evt in events:
        seq = evt.get("event_sequence")
        etype = evt.get("event_type")
        parent_h = evt.get("parent_event_hash")
        e_hash = evt.get("event_hash")
        art_path = evt.get("artifact_path")
        art_hash = evt.get("artifact_byte_hash")
        art_size = evt.get("artifact_size")
        pol_hash = evt.get("policy_hash")

        # 1. Contiguous sequence check
        if seq != last_seq + 1:
            report["seal_chain_status"] = "INVALID_EVENT_ORDER"
            report["first_invalid_event"] = seq
            report["invalid_reason"] = f"Sequence gap detected: expected {last_seq + 1}, got {seq}"
            report["sequence_gaps"].append({"line": line_num, "expected": last_seq + 1, "found": seq})
            return report
        last_seq = seq

        # 2. Event type allowed & lifecycle order check
        if etype not in ALLOWED_EVENT_TYPES:
            report["seal_chain_status"] = "INVALID_EVENT_ORDER"
            report["first_invalid_event"] = seq
            report["invalid_reason"] = f"Event type {etype} is not in ALLOWED_EVENT_TYPES"
            return report

        current_type_idx = ALLOWED_EVENT_TYPES.index(etype)
        if current_type_idx < type_order_index:
            report["seal_chain_status"] = "INVALID_EVENT_ORDER"
            report["first_invalid_event"] = seq
            report["invalid_reason"] = f"Event type {etype} appeared out of required lifecycle order"
            report["temporal_order_violations"].append({"sequence": seq, "event_type": etype})
            return report
        type_order_index = current_type_idx

        # Precedence tracking
        if etype == "PROTOCOL_SEALED":
            protocol_event_idx = seq
        elif etype == "SELECTION_SEALED":
            selection_event_idx = seq
        elif etype == "EXECUTION_STARTED":
            execution_event_idx = seq
        elif etype == "RESULTS_SEALED":
            results_event_idx = seq

        # 3. Policy hash mutation check
        if pol_hash is not None:
            if active_policy_hash is None:
                active_policy_hash = pol_hash
            elif active_policy_hash != pol_hash:
                report["seal_chain_status"] = "POLICY_MUTATION"
                report["first_invalid_event"] = seq
                report["invalid_reason"] = f"Policy hash mutated during run at event {seq}: {active_policy_hash} -> {pol_hash}"
                report["policy_mutations"].append({"sequence": seq, "expected": active_policy_hash, "found": pol_hash})
                return report

        # 4. Physical disk artifact verification (mtime is ignored; physical bytes are verified)
        if verify_disk_artifacts and art_path:
            resolved_path = art_path
            if base_dir and not os.path.isabs(resolved_path):
                resolved_path = os.path.join(base_dir, resolved_path)

            if not os.path.exists(resolved_path):
                report["seal_chain_status"] = "ARTIFACT_HASH_MISMATCH"
                report["first_invalid_event"] = seq
                report["invalid_reason"] = f"Physical artifact not found on disk at {resolved_path}"
                report["artifact_mismatches"].append({"sequence": seq, "path": resolved_path, "error": "NOT_FOUND"})
                return report

            disk_size = os.path.getsize(resolved_path)
            if disk_size != art_size:
                report["seal_chain_status"] = "ARTIFACT_HASH_MISMATCH"
                report["first_invalid_event"] = seq
                report["invalid_reason"] = f"Artifact size mismatch for {art_path}: registered {art_size}, disk has {disk_size}"
                report["artifact_mismatches"].append({"sequence": seq, "path": resolved_path, "registered_size": art_size, "disk_size": disk_size})
                return report

            disk_hash = compute_file_sha256(resolved_path)
            if disk_hash != art_hash:
                report["seal_chain_status"] = "ARTIFACT_HASH_MISMATCH"
                report["first_invalid_event"] = seq
                report["invalid_reason"] = f"Artifact byte hash mismatch for {art_path}: registered {art_hash}, disk bytes yield {disk_hash}"
                report["artifact_mismatches"].append({"sequence": seq, "path": resolved_path, "registered_hash": art_hash, "disk_hash": disk_hash})
                return report

        # 5. Parent hash chain reconciliation
        if parent_h != expected_parent_hash:
            report["seal_chain_status"] = "BROKEN_HASH_CHAIN"
            report["first_invalid_event"] = seq
            report["invalid_reason"] = f"Parent hash mismatch at event {seq}: expected {expected_parent_hash}, got {parent_h}"
            return report

        # 6. Event hash recomputes exactly
        recomputed_hash = compute_event_hash(evt, parent_h)
        if recomputed_hash != e_hash:
            report["seal_chain_status"] = "BROKEN_HASH_CHAIN"
            report["first_invalid_event"] = seq
            report["invalid_reason"] = f"Event hash recomputation failed at event {seq}: expected {recomputed_hash}, got {e_hash}"
            return report

        expected_parent_hash = e_hash
        report["total_events_verified"] += 1
        report["verified_events"].append({"sequence": seq, "event_type": etype, "event_hash": e_hash})

    # Precedence order validations
    if protocol_event_idx and selection_event_idx:
        if protocol_event_idx >= selection_event_idx:
            report["seal_chain_status"] = "INVALID_EVENT_ORDER"
            report["invalid_reason"] = "Protocol must precede selection in sealed events"
            return report

    if selection_event_idx and execution_event_idx:
        if selection_event_idx >= execution_event_idx:
            report["seal_chain_status"] = "INVALID_EVENT_ORDER"
            report["invalid_reason"] = "Selection must precede execution in sealed events"
            return report

    if execution_event_idx and results_event_idx:
        if execution_event_idx >= results_event_idx:
            report["seal_chain_status"] = "INVALID_EVENT_ORDER"
            report["invalid_reason"] = "Execution must precede results in sealed events"
            return report

    # 7. External anchor verification
    if external_anchor is not None:
        commit_a = external_anchor.get("commit_a_protocol")
        commit_b = external_anchor.get("commit_b_selection")
        commit_c = external_anchor.get("commit_c_results")
        a_ancestor_of_b = external_anchor.get("commit_a_is_ancestor_of_b", False)
        b_ancestor_of_c = external_anchor.get("commit_b_is_ancestor_of_c", False)

        if not (commit_a and commit_b and commit_c and a_ancestor_of_b and b_ancestor_of_c):
            report["seal_chain_status"] = "EXTERNAL_ANCHOR_MISSING"
            report["invalid_reason"] = "External Git commit ancestor chain (A -> B -> C) is missing or broken"
            return report
        report["external_anchor_verified"] = True

    return report
