import os
import sys
import json
import hashlib
from datetime import datetime, timezone

def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

def get_embedded_hash(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if "artifact_content_hash" in data:
            return data["artifact_content_hash"]
        if "metadata" in data and "manifest_hash" in data["metadata"]:
            return data["metadata"]["manifest_hash"]
        return None
    except Exception:
        return None

def main():
    repo_federales = r"C:\Users\angel\Desktop\merkel\federales"
    repo_investment = r"C:\Users\angel\Desktop\merkel\investment_os"
    
    out_manifest_path = os.path.join(repo_federales, "data", "audits", "canonical_untracked_artifacts_manifest.json")
    
    manifest_entries = [
        # 1. Security Master Snapshots
        {
            "project": "investment_os",
            "absolute_or_project_relative_path": "data/security_master/sec_security_master_snapshot_v1.json",
            "artifact_type": "SECURITY_MASTER_SNAPSHOT",
            "physical_sha256": file_sha256(os.path.join(repo_investment, "data", "security_master", "sec_security_master_snapshot_v1.json")),
            "artifact_hash": file_sha256(os.path.join(repo_investment, "data", "security_master", "sec_security_master_snapshot_v1.json")),
            "producer_commit": "a8702a4",
            "contract_version": "1.0.0",
            "run_id": "security_master_snapshot_v1",
            "data_cutoff": "2026-09-04T00:00:00Z",
            "data_status": "PRODUCTION",
            "valuation_eligibility": "NOT_APPLICABLE",
            "status": "CANONICAL_REFERENCE_DATA"
        },
        {
            "project": "federales",
            "absolute_or_project_relative_path": "data/security_master/sec_security_master_snapshot_v1.json",
            "artifact_type": "SECURITY_MASTER_SNAPSHOT",
            "physical_sha256": file_sha256(os.path.join(repo_federales, "data", "security_master", "sec_security_master_snapshot_v1.json")),
            "artifact_hash": file_sha256(os.path.join(repo_federales, "data", "security_master", "sec_security_master_snapshot_v1.json")),
            "producer_commit": "75b9ad0",
            "contract_version": "1.0.0",
            "run_id": "security_master_snapshot_v1",
            "data_cutoff": "2026-09-04T00:00:00Z",
            "data_status": "PRODUCTION",
            "valuation_eligibility": "NOT_APPLICABLE",
            "status": "CANONICAL_REFERENCE_DATA_MIRROR"
        }
    ]
    
    # 2. Phase 2C FCFF Series
    phase2c_dir = os.path.join(repo_federales, "data", "runs", "run_20260904_phase2c_verified")
    tickers_2c = ["MSFT", "MU", "AVGO", "NVDA", "MCFT", "REPX"]
    for t in tickers_2c:
        p = os.path.join(phase2c_dir, t, "historical_fcff_series.json")
        if os.path.exists(p):
            manifest_entries.append({
                "project": "federales",
                "absolute_or_project_relative_path": f"data/runs/run_20260904_phase2c_verified/{t}/historical_fcff_series.json",
                "artifact_type": "HISTORICAL_FCFF_SERIES",
                "physical_sha256": file_sha256(p),
                "artifact_hash": get_embedded_hash(p),
                "producer_commit": "75b9ad0",
                "contract_version": "1.0.0",
                "run_id": "run_20260904_phase2c_verified",
                "data_cutoff": "2026-09-04T00:00:00Z",
                "data_status": "PRODUCTION",
                "valuation_eligibility": "NOT_AUTHORIZED",
                "status": "VALID_BASELINE"
            })
            
    # 3. Phase 3A Diagnostic Normalization Final
    phase3a_dir = os.path.join(repo_federales, "data", "runs", "run_20260904_phase3a_normalization_final")
    for t in tickers_2c:
        p = os.path.join(phase3a_dir, t, "fcff_normalization_assessment.json")
        if os.path.exists(p):
            manifest_entries.append({
                "project": "federales",
                "absolute_or_project_relative_path": f"data/runs/run_20260904_phase3a_normalization_final/{t}/fcff_normalization_assessment.json",
                "artifact_type": "FCFF_NORMALIZATION_ASSESSMENT",
                "physical_sha256": file_sha256(p),
                "artifact_hash": get_embedded_hash(p),
                "producer_commit": "75b9ad0",
                "contract_version": "1.0.0",
                "run_id": "run_20260904_phase3a_normalization_final",
                "data_cutoff": "2026-09-04T00:00:00Z",
                "data_status": "DIAGNOSTIC",
                "valuation_eligibility": "NOT_AUTHORIZED",
                "status": "VALID_DIAGNOSTIC"
            })
            
    p_report = os.path.join(phase3a_dir, "fcff_normalization_methodology_audit_report.json")
    if os.path.exists(p_report):
        manifest_entries.append({
            "project": "federales",
            "absolute_or_project_relative_path": "data/runs/run_20260904_phase3a_normalization_final/fcff_normalization_methodology_audit_report.json",
            "artifact_type": "AGGREGATED_NORMALIZATION_AUDIT_REPORT",
            "physical_sha256": file_sha256(p_report),
            "artifact_hash": get_embedded_hash(p_report),
            "producer_commit": "75b9ad0",
            "contract_version": "1.0.0",
            "run_id": "run_20260904_phase3a_normalization_final",
            "data_cutoff": "2026-09-04T00:00:00Z",
            "data_status": "DIAGNOSTIC",
            "valuation_eligibility": "NOT_AUTHORIZED",
            "status": "VALID_DIAGNOSTIC_REPORT"
        })

    # 4. Upstream Historical Series in investment_os
    upstream_dir = os.path.join(repo_investment, "outputs", "historical")
    if os.path.exists(upstream_dir):
        for run_id in ["upstream_run_20260904_identity_verified", "upstream_run_20260904_repx_capex_verified"]:
            rpath = os.path.join(upstream_dir, run_id)
            if os.path.exists(rpath):
                for item in os.listdir(rpath):
                    p = os.path.join(rpath, item, "historical_financial_series.json")
                    if os.path.exists(p):
                        manifest_entries.append({
                            "project": "investment_os",
                            "absolute_or_project_relative_path": f"outputs/historical/{run_id}/{item}/historical_financial_series.json",
                            "artifact_type": "HISTORICAL_FINANCIAL_SERIES_CONTRACT",
                            "physical_sha256": file_sha256(p),
                            "artifact_hash": get_embedded_hash(p),
                            "producer_commit": "a8702a4",
                            "contract_version": "1.0.0",
                            "run_id": run_id,
                            "data_cutoff": "2026-09-04T00:00:00Z",
                            "data_status": "PRODUCTION",
                            "valuation_eligibility": "NOT_AUTHORIZED",
                            "status": "VALID_BASELINE"
                        })
                        
    manifest_doc = {
        "manifest_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "purpose": "Canonical untracked artifacts manifest for reproducible baselines",
        "definitions": {
            "fcf_ttm_classification": "LEVERED_CASH_FLOW_PROXY",
            "fcf_ttm_note": "CFO - CapEx is a levered cash flow proxy, not formal FCFE as it lacks net debt borrowing integration.",
            "historical_fcff_series_classification": {
                "data_status": "PRODUCTION",
                "valuation_eligibility": "NOT_AUTHORIZED",
                "note": "Artifact is a verified production historical series, but is strictly isolated from DCF valuation until normalization is resolved."
            },
            "investment_os_categories": {
                "tracked_source": "src/",
                "tracked_configuration": "config/",
                "tracked_contracts": "src/historical_contracts.py, src/models.py, src/historical/models.py",
                "tracked_fixtures": "tests/",
                "untracked_runtime_data": "data/ (e.g. companyfacts.zip, security_master/)",
                "untracked_generated_outputs": "outputs/ (e.g. historical/, screener runs/)"
            },
            "federales_categories": {
                "tracked_source": "src/",
                "tracked_configuration": "config/",
                "tracked_contracts": "src/engine/contracts/",
                "tracked_fixtures": "tests/",
                "untracked_runtime_data": "data/security_master/, data/validated/, data/valued/",
                "untracked_generated_outputs": "data/runs/"
            }
        },
        "total_canonical_artifacts": len(manifest_entries),
        "artifacts": manifest_entries
    }
    
    with open(out_manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest_doc, f, indent=2)
        
    print(f"Canonical untracked artifacts manifest generated with {len(manifest_entries)} entries at {out_manifest_path}")

if __name__ == "__main__":
    main()
