import os
import sys
import json
import argparse
import pandas as pd

def main():
    parser = argparse.ArgumentParser(description="Extract company row from Parquet as JSON")
    parser.add_argument('--input', required=True, help="Path to Parquet file")
    parser.add_argument('--ticker', required=True, help="Ticker to extract")
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"Error: {args.input} not found.", file=sys.stderr)
        sys.exit(1)

    try:
        df = pd.read_parquet(args.input)
        company_df = df[df['ticker'] == args.ticker]
        if company_df.empty:
            print(f"Error: Ticker {args.ticker} not found in {args.input}", file=sys.stderr)
            sys.exit(1)
            
        # Convert the single row to a dict, handling NaNs
        company_dict = company_df.iloc[0].to_dict()
        
        # Clean NaNs to None for valid JSON
        for k, v in company_dict.items():
            if pd.isna(v):
                company_dict[k] = None
                
        print(json.dumps(company_dict, indent=2))
        
    except Exception as e:
        print(f"Error processing Parquet: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
