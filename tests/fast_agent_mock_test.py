import json
import pandas as pd
import os
import datetime

# This script simulates the orchestrator passing the parquet data to the Context FAST Agent and validating the data contract.

def check_missing_or_unexpected(ticker, baseline):
    """
    Checks the quantitative_baseline against what Context FAST expects.
    """
    errors = []
    
    # Check Business Context
    if "business_metrics" not in baseline:
        errors.append("Missing 'business_metrics'")
    else:
        if baseline["business_metrics"].get("fcf") is None:
            errors.append("business_metrics.fcf is None (UNKNOWN)")
            
    # Check Growth Context
    if "growth_and_per_share" not in baseline:
        errors.append("Missing 'growth_and_per_share'")
    else:
        if baseline["growth_and_per_share"].get("fcf_per_share_cagr_3y") is None:
            errors.append("growth_and_per_share.fcf_per_share_cagr_3y is None (UNKNOWN)")

    # Check Profitability
    if "profitability_and_stability" not in baseline:
        errors.append("Missing 'profitability_and_stability'")
        
    # Check Valuation Expectations (Crucial for Context FAST Block 7)
    # The agent expects implied growth and margins to contextualize.
    if "valuation_metrics" not in baseline and "implied_expectations" not in baseline:
        errors.append("CRITICAL: Missing 'implied_expectations' (Reverse DCF). Context FAST cannot interpret what the price demands without this.")
        
    return errors

def run_fast_orchestrator_mock(parquet_path):
    print("--- Starting FAST Orchestrator Mock ---")
    df = pd.read_parquet(parquet_path)
    
    # 1. Validation Gate
    print(f"Loaded {len(df)} candidates. Running Validation Gate...")
    valid_candidates = []
    
    for idx, row in df.iterrows():
        ticker = row['ticker']
        baseline_str = row['quantitative_baseline']
        
        try:
            baseline = json.loads(baseline_str)
            errors = check_missing_or_unexpected(ticker, baseline)
            
            if any("CRITICAL" in e for e in errors):
                print(f"[{ticker}] BLOCKED at Validator Gate due to: {[e for e in errors if 'CRITICAL' in e]}")
            else:
                if errors:
                    print(f"[{ticker}] VALIDATED_WITH_WARNINGS: {errors}")
                else:
                    print(f"[{ticker}] VALIDATED")
                
                valid_candidates.append((ticker, baseline))
                
        except json.JSONDecodeError:
            print(f"[{ticker}] BLOCKED: Invalid JSON in quantitative_baseline")
            
    print(f"\n--- FAST Pipeline Ready: {len(valid_candidates)}/{len(df)} companies ---")
    
if __name__ == "__main__":
    run_fast_orchestrator_mock(r"C:\Users\angel\Desktop\merkel\investment_os\outputs\candidates_enriched_mid-large.parquet")
