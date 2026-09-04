import os
import sys
import json
import argparse

def main():
    parser = argparse.ArgumentParser(description="Read Business Agent Context for Growth & Moat")
    parser.add_argument('--run-dir', required=True, help="Path to the specific run directory")
    parser.add_argument('--ticker', required=True, help="Ticker to extract")
    args = parser.parse_args()

    business_file = os.path.join(args.run_dir, "companies", args.ticker, "business.json")
    
    if not os.path.exists(business_file):
        print(f"Error: {business_file} not found. Ensure Business Agent has run.", file=sys.stderr)
        sys.exit(1)

    try:
        with open(business_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        # Extract only the relevant historical growth and profitability sections
        context = {
            "ticker": data.get("ticker"),
            "evidence_reliability": data.get("evidence_reliability"),
            "demonstrated_growth": data.get("demonstrated_growth", {}),
            "per_share_growth": data.get("per_share_growth", {}),
            "profitability_quality": data.get("profitability_quality", {}),
            "business_model_summary": data.get("business_model_summary", {})
        }
        
        print(json.dumps(context, indent=2))
        
    except Exception as e:
        print(f"Error processing business.json: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
