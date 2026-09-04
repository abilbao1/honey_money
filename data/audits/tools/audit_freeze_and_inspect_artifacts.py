"""
Forensic audit of frozen artifacts for Phase 2C and Phase 3A.
Calculates for each file:
- absolute_path
- file_size
- filesystem_sha256
- embedded_artifact_content_hash
- generated_at
- upstream_run_id
- methodology_version
- policy_hash

Persists to data/audits/phase2c_and_phase3a_frozen_artifacts_audit.json.
"""

import os
import json
import hashlib
from datetime import datetime, timezone

def inspect_file(filepath, is_phase2c=True):
    abs_path = os.path.abspath(filepath)
    file_size = os.path.getsize(abs_path)
    
    with open(abs_path, "rb") as f:
        raw_bytes = f.read()
    file_sha = hashlib.sha256(raw_bytes).hexdigest()
    
    data = json.loads(raw_bytes.decode("utf-8"))
    
    if is_phase2c:
        embedded_hash = data.get("artifact_content_hash")
        generated_at = data.get("generated_at")
        upstream_run_id = data.get("upstream_run_id")
        methodology_version = data.get("methodology_version")
        policy_hash = data.get("policy_hash")
    else:
        embedded_hash = data.get("source_fcff_artifact_hash")
        generated_at = data.get("generated_at")
        upstream_run_id = data.get("upstream_run_id")
        methodology_version = data.get("policy_version")
        policy_hash = data.get("policy_hash")
        
    return {
        "absolute_path": abs_path,
        "file_size": file_size,
        "filesystem_sha256": file_sha,
        "embedded_artifact_content_hash": embedded_hash,
        "generated_at": generated_at,
        "upstream_run_id": upstream_run_id,
        "methodology_version": methodology_version,
        "policy_hash": policy_hash,
    }

def run_freeze_inspection():
    p2c_dir = r"C:\Users\angel\Desktop\merkel\federales\data\runs\run_20260904_phase2c_verified"
    p3a_dir = r"C:\Users\angel\Desktop\merkel\federales\data\runs\run_20260904_phase3a_normalization_corrected"
    output_path = r"C:\Users\angel\Desktop\merkel\federales\data\audits\phase2c_and_phase3a_frozen_artifacts_audit.json"
    
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    tickers = ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX"]
    inspection_results = {
        "phase2c_artifacts": {},
        "phase3a_artifacts": {},
    }
    
    for t in tickers:
        p2c_f = os.path.join(p2c_dir, t, "historical_fcff_series.json")
        p3a_f = os.path.join(p3a_dir, t, "fcff_normalization_assessment.json")
        
        inspection_results["phase2c_artifacts"][t] = inspect_file(p2c_f, is_phase2c=True)
        inspection_results["phase3a_artifacts"][t] = inspect_file(p3a_f, is_phase2c=False)
        
    payload = {
        "audit_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "audit_description": "Frozen artifact cryptographic and metadata inspection for Phase 2C and Phase 3A.",
        "results": inspection_results,
    }
    
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
        
    print(f"Frozen artifact inspection saved to {output_path}")

if __name__ == "__main__":
    run_freeze_inspection()
