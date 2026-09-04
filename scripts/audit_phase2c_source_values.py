"""
Forensic audit script for Phase 2C source values.
Reads historical_fcff_series.json directly from disk.
Does NOT import builders, does NOT import normalizers, does NOT recalculate FCFF,
does NOT read CFO, CapEx, interest or tax components.
Emits strictly: ticker, fiscal_year, period_start, period_end, production_status, historical_fcff, artifact_content_hash.
Persists to data/audits/phase2c_source_values_audit.json.
"""

import os
import json
from datetime import datetime, timezone

def run_phase2c_source_audit():
    p2c_base = r"C:\Users\angel\Desktop\merkel\federales\data\runs\run_20260904_phase2c_verified"
    output_path = r"C:\Users\angel\Desktop\merkel\federales\data\audits\phase2c_source_values_audit.json"
    
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    
    tickers = ["MSFT", "MCFT", "MU", "AVGO", "NVDA", "REPX"]
    audit_results = []
    
    for ticker in tickers:
        series_file = os.path.join(p2c_base, ticker, "historical_fcff_series.json")
        if not os.path.exists(series_file):
            continue
            
        with open(series_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            
        artifact_content_hash = data.get("artifact_content_hash", "")
        years = data.get("years", [])
        
        for y in years:
            audit_results.append({
                "ticker": ticker,
                "fiscal_year": y.get("fiscal_year"),
                "period_start": y.get("period_start"),
                "period_end": y.get("period_end"),
                "production_status": y.get("production_status"),
                "historical_fcff": y.get("historical_fcff"),
                "artifact_content_hash": artifact_content_hash,
            })
            
    payload = {
        "audit_version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_run_id": "run_20260904_phase2c_verified",
        "description": "Direct forensic extraction of Phase 2C historical FCFF series without calculations or builders.",
        "records": audit_results,
    }
    
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
        
    print(f"Extracted {len(audit_results)} records across {len(tickers)} tickers to {output_path}")

if __name__ == "__main__":
    run_phase2c_source_audit()
