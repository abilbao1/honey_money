import json
import pandas as pd

def test_fast_input_contract_and_structure(parquet_path):
    print(f"--- Loading and testing {parquet_path} ---")
    df = pd.read_parquet(parquet_path)
    
    required_top_level = [
        "ticker", "company_name", "current_price", 
        "quantitative_baseline"
    ]
    
    # 1. Top Level Column Check
    for col in required_top_level:
        if col not in df.columns:
            print(f"[FAIL] Missing critical top-level column: {col}")
            assert False, f"Missing {col}"
            
    # 2. Check quantitative baseline structure
    for idx, row in df.iterrows():
        ticker = row['ticker']
        baseline_str = row['quantitative_baseline']
        
        if pd.isna(baseline_str) or not isinstance(baseline_str, str) or not baseline_str.strip():
            print(f"[FAIL] {ticker}: quantitative_baseline is missing or empty.")
            continue
            
        try:
            baseline = json.loads(baseline_str)
        except Exception as e:
            print(f"[FAIL] {ticker}: quantitative_baseline is not valid JSON. Error: {e}")
            continue
            
        # 3. Check for specific nested metrics required by FAST agents
        if "business_metrics" not in baseline:
            print(f"[WARNING] {ticker}: missing 'business_metrics' in baseline.")
            
        if "financial_resilience" not in baseline:
            print(f"[WARNING] {ticker}: missing 'financial_resilience'.")
            
        # The new FAST Context and Synthesizer expect implied expectations (reverse DCF) calculated by Python
        has_expectations = False
        if "valuation_metrics" in baseline:
            has_expectations = True
        elif "market_reconciliation" in baseline: # Current schema provides this, but no reverse DCF
            pass
            
        if not has_expectations:
            print(f"[CRITICAL WARNING] {ticker}: No 'valuation_metrics' or reverse DCF expectations found in baseline. The Context FAST and Synthesizer FAST need expectations context.")
            
        # Check for Nulls in critical fields
        fcf = baseline.get("business_metrics", {}).get("fcf")
        if fcf is None:
            print(f"[INFO] {ticker}: FCF is null. The agents must gracefully handle UNKNOWN.")
            
    print(f"[PASS] Successfully processed {len(df)} records. Review any warnings above.")

if __name__ == "__main__":
    test_fast_input_contract_and_structure(r"C:\Users\angel\Desktop\merkel\investment_os\outputs\candidates_enriched_mid-large.parquet")
