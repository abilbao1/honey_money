import os
import sys
import uuid
import hashlib
import json
import argparse
import pandas as pd
from datetime import datetime

def hash_file(filepath):
    hasher = hashlib.sha256()
    with open(filepath, 'rb') as afile:
        buf = afile.read()
        hasher.update(buf)
    return hasher.hexdigest()

def main():
    parser = argparse.ArgumentParser(description="Initialize a new Investment OS Run")
    parser.add_argument('--input', required=True, help="Path to input Parquet")
    parser.add_argument('--strategy', required=True, help="Strategy ID")
    parser.add_argument('--mode', required=True, help="Analysis Mode")
    parser.add_argument('--output-dir', required=True, help="Base runs directory")
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"Error: Input file {args.input} not found.")
        sys.exit(1)

    # Generate Run ID and Hash
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + str(uuid.uuid4())[:8]
    file_hash = hash_file(args.input)

    # Read Parquet to get companies
    try:
        df = pd.read_parquet(args.input)
        if 'ticker' not in df.columns:
            print("Error: 'ticker' column not found in Parquet.")
            sys.exit(1)
        companies = df['ticker'].dropna().unique().tolist()
    except Exception as e:
        print(f"Error reading parquet file: {e}")
        sys.exit(1)
                
    # Validate bounds
    if not (1 <= len(companies) <= 50):
        print(f"Error: Number of companies ({len(companies)}) must be between 1 and 50.")
        sys.exit(1)

    # Create directories
    run_dir = os.path.join(args.output_dir, run_id)
    os.makedirs(run_dir, exist_ok=True)
    os.makedirs(os.path.join(run_dir, "validation"), exist_ok=True)
    os.makedirs(os.path.join(run_dir, "ranking"), exist_ok=True)
    
    for ticker in companies:
        os.makedirs(os.path.join(run_dir, "companies", ticker), exist_ok=True)

    # Read lineage fields from Parquet if present (added in Etapa 2)
    strategy_version = "UNKNOWN"
    data_cutoff = ""
    if "strategy_version" in df.columns:
        versions = df["strategy_version"].dropna().unique().tolist()
        strategy_version = versions[0] if versions else "UNKNOWN"
    if "data_cutoff" in df.columns:
        cutoffs = df["data_cutoff"].dropna().unique().tolist()
        data_cutoff = cutoffs[0] if cutoffs else ""

    # If strategy_id not passed explicitly, try to read from Parquet
    parquet_strategy_id = args.strategy
    if "strategy_id" in df.columns:
        parquet_ids = df["strategy_id"].dropna().unique().tolist()
        if parquet_ids:
            parquet_strategy_id = parquet_ids[0]
            if parquet_strategy_id != args.strategy:
                print(
                    f"[WARNING] --strategy arg '{args.strategy}' differs from "
                    f"Parquet strategy_id '{parquet_strategy_id}'. Using Parquet value."
                )

    # Generate Manifest
    manifest = {
        "run_id": run_id,
        "strategy_id": parquet_strategy_id,
        "strategy_version": strategy_version,
        "data_cutoff": data_cutoff,
        "analysis_mode": args.mode,
        "input_file": args.input,
        "input_hash": file_hash,
        "initialized_at": datetime.now(tz=None).isoformat(),
        "companies_received": len(companies),
        "status": "INITIALIZED"
    }

    manifest_path = os.path.join(run_dir, "manifest.json")
    with open(manifest_path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2)


    # Print JSON output for Orchestrator to parse
    print(json.dumps({"run_id": run_id, "run_dir": run_dir, "companies": companies, "manifest_path": manifest_path}))

if __name__ == "__main__":
    main()
