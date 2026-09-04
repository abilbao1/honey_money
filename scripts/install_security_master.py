"""
install_security_master.py
==========================
Deterministic installation and verification script for the authoritative SEC Security Master snapshot.
Validates canonical hash, schema version, and cutoff against data/manifests/security_master_requirement.json.

Strict rules:
- Requires an explicit source path to an existing snapshot.
- Zero network downloads during production execution.
- Emits blocking errors:
    ERR_SECURITY_MASTER_NOT_PROVIDED
    ERR_SECURITY_MASTER_HASH_MISMATCH
    ERR_SECURITY_MASTER_VERSION_MISMATCH
"""

import os
import sys
import json
import shutil
import hashlib
import argparse
from typing import Dict, Any

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_REQUIREMENT_PATH = os.path.join(REPO_ROOT, "data", "manifests", "security_master_requirement.json")

def verify_and_install_snapshot(
    source_path: str,
    target_path: str = None,
    requirement_path: str = None,
) -> Dict[str, Any]:
    req_path = requirement_path or DEFAULT_REQUIREMENT_PATH
    if not os.path.exists(req_path):
        raise FileNotFoundError(f"Requirement manifest not found at: {req_path}")

    with open(req_path, "r", encoding="utf-8") as f:
        req = json.load(f)

    if not source_path:
        raise RuntimeError(
            "ERR_SECURITY_MASTER_NOT_PROVIDED: No source snapshot path was provided. "
            "Production security master must be explicitly supplied."
        )

    if not os.path.exists(source_path):
        raise RuntimeError(
            f"ERR_SECURITY_MASTER_NOT_PROVIDED: Source snapshot not found at provided path: '{source_path}'."
        )

    dest_rel = req.get("expected_runtime_path", "data/security_master/sec_security_master_snapshot_v1.json")
    dest_path = target_path or os.path.join(REPO_ROOT, dest_rel)

    # 1. Read source
    try:
        with open(source_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        raise ValueError(f"ERR_SECURITY_MASTER_HASH_MISMATCH: Could not parse snapshot JSON: {e}")

    # 2. Verify Version
    src_version = data.get("version")
    exp_version = req.get("version", "1.0.0")
    if src_version != exp_version:
        raise ValueError(
            f"ERR_SECURITY_MASTER_VERSION_MISMATCH: Snapshot version '{src_version}' "
            f"does not match required version '{exp_version}'."
        )

    # 3. Verify Cutoff
    src_cutoff = data.get("data_cutoff")
    exp_cutoff = req.get("data_cutoff")
    if exp_cutoff and src_cutoff != exp_cutoff:
        raise ValueError(
            f"ERR_SECURITY_MASTER_VERSION_MISMATCH: Snapshot cutoff '{src_cutoff}' "
            f"does not match required cutoff '{exp_cutoff}'."
        )

    # 4. Verify Embedded Snapshot Hash
    embedded_hash = data.get("snapshot_hash")
    exp_hash = req.get("snapshot_hash")
    if not embedded_hash:
        raise ValueError("ERR_SECURITY_MASTER_HASH_MISMATCH: Missing embedded snapshot_hash in file.")

    data_copy = dict(data)
    data_copy["snapshot_hash"] = None
    canonical_bytes = json.dumps(data_copy, sort_keys=True, indent=2).encode("utf-8")
    calculated_hash = hashlib.sha256(canonical_bytes).hexdigest()

    if calculated_hash != exp_hash or embedded_hash != exp_hash:
        raise ValueError(
            f"ERR_SECURITY_MASTER_HASH_MISMATCH: Canonical snapshot hash mismatch!\n"
            f"  Calculated: {calculated_hash}\n"
            f"  Embedded:   {embedded_hash}\n"
            f"  Required:   {exp_hash}"
        )

    # 5. Verify Physical File SHA256 if recorded
    if "physical_sha256" in req:
        h_phys = hashlib.sha256()
        with open(source_path, "rb") as f:
            while chunk := f.read(65536):
                h_phys.update(chunk)
        if h_phys.hexdigest() != req["physical_sha256"]:
            raise ValueError(
                f"ERR_SECURITY_MASTER_HASH_MISMATCH: Physical byte hash mismatch! "
                f"Got {h_phys.hexdigest()}, expected {req['physical_sha256']}."
            )

    # 6. Install
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    if os.path.abspath(source_path) != os.path.abspath(dest_path):
        shutil.copy2(source_path, dest_path)

    receipt = {
        "status": "INSTALLED_AND_VERIFIED",
        "snapshot_id": data.get("snapshot_id"),
        "version": src_version,
        "data_cutoff": src_cutoff,
        "entities_count": data.get("entities_count"),
        "snapshot_hash": calculated_hash,
        "installed_path": dest_path
    }
    return receipt

def main():
    parser = argparse.ArgumentParser(description="Install and verify canonical SEC Security Master snapshot.")
    parser.add_argument("--source", "-s", required=False, default=None, help="Path to existing canonical security master snapshot JSON.")
    parser.add_argument("--target", "-t", required=False, default=None, help="Target runtime installation path.")
    parser.add_argument("--requirement", "-r", required=False, default=None, help="Path to security_master_requirement.json.")
    args = parser.parse_args()

    if not args.source:
        print("Error: ERR_SECURITY_MASTER_NOT_PROVIDED: --source argument is required.", file=sys.stderr)
        sys.exit(2)

    try:
        receipt = verify_and_install_snapshot(
            source_path=args.source,
            target_path=args.target,
            requirement_path=args.requirement
        )
        print(json.dumps(receipt, indent=2))
        print(f"\nSUCCESS: Installed Security Master ({receipt['entities_count']} entities) to {receipt['installed_path']}")
        sys.exit(0)
    except Exception as e:
        print(f"FAILED: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
