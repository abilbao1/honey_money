import os
import sys
import json
import argparse

__test__ = False

def test_output_contract(run_dir, ticker, agent_file, schema_file_name):
    # Basic output contract test: ensures JSON exists and parses correctly.
    # In a full setup, we would use jsonschema library.
    filepath = os.path.join(run_dir, "companies", ticker, agent_file)
    if not os.path.exists(filepath):
        print(f"[FAIL] Output Contract: {filepath} is missing.")
        return False
        
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        # Example hardcoded rule: No 'business_quality_score' in Business Agent
        if agent_file == "business.json":
            if "business_quality_score" in data or "company_score" in data:
                print(f"[FAIL] Scope Leakage: {agent_file} contains forbidden scoring fields.")
                return False
                
        # Check claims structure
        if "claims" in data:
            for claim in data["claims"]:
                if "observation_type" not in claim:
                    print(f"[FAIL] Output Contract: Missing 'observation_type' in claim.")
                    return False
                    
        print(f"[PASS] Output Contract & Scope Leakage (Basic) for {agent_file}")
        return True
        
    except json.JSONDecodeError:
        print(f"[FAIL] Output Contract: {filepath} is not valid JSON.")
        return False

def test_numerical_reconciliation(run_dir, ticker):
    filepath = os.path.join(run_dir, "companies", ticker, "valuation.json")
    if not os.path.exists(filepath):
        return
        
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        # Very basic mock check for probabilities
        scenarios = data.get("scenario_valuation", {})
        if "bear" in scenarios and "base" in scenarios and "bull" in scenarios:
            # If probabilities exist, they must sum to 100%
            probs = []
            for k in ["bear", "base", "bull"]:
                p = scenarios[k].get("probability")
                if p is not None:
                    probs.append(p)
            
            if len(probs) == 3:
                if abs(sum(probs) - 1.0) > 0.01:
                    print(f"[FAIL] Numerical Reconciliation: Probabilities sum to {sum(probs)}, expected 1.0")
                    return False
        
        print(f"[PASS] Numerical Reconciliation for valuation.json")
        return True
    except Exception as e:
        print(f"[FAIL] Error checking numerical reconciliation: {e}")
        return False

def main():
    parser = argparse.ArgumentParser(description="Investment OS Test Runner")
    parser.add_argument('--run-dir', required=True)
    parser.add_argument('--ticker', required=True)
    args = parser.parse_args()

    print(f"--- Running Tests for {args.ticker} in {args.run_dir} ---")
    
    test_output_contract(args.run_dir, args.ticker, "business.json", "business_schema.json")
    test_output_contract(args.run_dir, args.ticker, "growth_moat.json", "growth_moat_schema.json")
    test_output_contract(args.run_dir, args.ticker, "valuation.json", "valuation_schema.json")
    
    test_numerical_reconciliation(args.run_dir, args.ticker)
    
if __name__ == "__main__":
    main()
