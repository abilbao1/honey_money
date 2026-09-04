"""
Manifest provenance audit.
For each ticker in phase3a_normalization_manifest.json:
- manifest_fcff_reference
- resolved_absolute_path
- manifest_expected_fcff_hash (canonical embedded)
- actual_embedded_fcff_hash
- actual_filesystem_sha256 (physical file bytes)
- assessment_source_fcff_hash (recorded in Phase 3A assessment)

Demonstrates:
manifest_expected_fcff_hash == actual_embedded_fcff_hash == assessment_source_fcff_hash.
Persists to data/audits/phase3a_manifest_provenance_audit.json.
"""

import os
import json
import hashlib
from datetime import datetime, timezone

def run_manifest_provenance_audit():
    manifest_path = r"C:\Users\angel\Desktop\merkel\federales\data\manifests\phase3a_normalization_manifest.json"
    p3a_dir = r"C:\Users\angel\Desktop\merkel\federales\data\runs\run_20260904_phase3a_normalization_corrected"
    output_path = r"C:\Users\angel\Desktop\merkel\federales\data\audits\phase3a_manifest_provenance_audit.json"
    
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)
        
    records = []
    all_matched = True
    
    for entry in manifest.get("entries", []):
        ticker = entry["ticker"]
        ref = entry["historical_fcff_series_reference"]
        resolved_path = os.path.abspath(ref)
        manifest_expected_hash = entry["expected_fcff_series_artifact_hash"]
        manifest_expected_file_sha = entry.get("expected_fcff_series_file_hash")
        
        # Read physical file
        with open(resolved_path, "rb") as f:
            raw_bytes = f.read()
        actual_file_sha = hashlib.sha256(raw_bytes).hexdigest()
        
        data = json.loads(raw_bytes.decode("utf-8"))
        actual_embedded_hash = data.get("artifact_content_hash")
        
        # Read Phase 3A assessment
        assessment_file = os.path.join(p3a_dir, ticker, "fcff_normalization_assessment.json")
        with open(assessment_file, "r", encoding="utf-8") as f:
            ass_data = json.load(f)
        assessment_source_hash = ass_data.get("source_fcff_artifact_hash") or ass_data.get("source_historical_fcff_series_hash")
        
        hashes_match = (
            manifest_expected_hash == actual_embedded_hash == assessment_source_hash
        )
        file_sha_matches = (manifest_expected_file_sha == actual_file_sha)
        
        if not hashes_match or not file_sha_matches:
            all_matched = False
            
        records.append({
            "ticker": ticker,
            "manifest_fcff_reference": ref,
            "resolved_absolute_path": resolved_path,
            "manifest_expected_fcff_hash": manifest_expected_hash,
            "actual_embedded_fcff_hash": actual_embedded_hash,
            "actual_filesystem_sha256": actual_file_sha,
            "manifest_expected_file_sha256": manifest_expected_file_sha,
            "assessment_source_fcff_hash": assessment_source_hash,
            "canonical_hashes_triple_match": hashes_match,
            "physical_sha256_matches_manifest": file_sha_matches,
        })
        
    payload = {
        "audit_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "manifest_path": manifest_path,
        "all_records_valid": all_matched,
        "records": records,
    }
    
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
        
    print(f"Manifest provenance audit saved to {output_path}")
    print(f"All records valid: {all_matched}")

if __name__ == "__main__":
    run_manifest_provenance_audit()
