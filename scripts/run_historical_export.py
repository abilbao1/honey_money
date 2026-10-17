import os
import sys
import argparse

# Ensure federales root is in path
FEDERALES_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.stage1.providers.edgar_provider import EdgarProvider
from src.stage1.historical_exporter import HistoricalExporter
from src.stage1.security_master import UpstreamSecurityMaster

# Verified canonical universe
VERIFIED_UNIVERSE = [
    {"symbol": "MU", "cik": "0000723125"},
    {"symbol": "MSFT", "cik": "0000789019"},
    {"symbol": "NVDA", "cik": "0001045810"},
    {"symbol": "AVGO", "cik": "0001730168"},
    {"symbol": "MCFT", "cik": "0001638290"},
    {"symbol": "PLOW", "cik": "0001287213"},  # Douglas Dynamics, Inc. (verified SEC CIK)
    {"symbol": "DUOL", "cik": "0001562088"},
    {"symbol": "REPX", "cik": "0001001614"},  # Riley Exploration Permian, Inc. (verified SEC CIK)
    {"symbol": "SD", "cik": "0001389030"},
    {"symbol": "IPI", "cik": "0001421461"},
]

def run_export(
    upstream_run_id: str = "upstream_run_20260904_identity_verified",
    target_tickers: list = None,
    universe: list = None,
    data_cutoff: str = "2026-09-04T00:00:00Z",
):
    if universe is None:
        universe = VERIFIED_UNIVERSE

    sec_master = UpstreamSecurityMaster(require_production=True)
    ep = EdgarProvider()
    exporter = HistoricalExporter()

    if target_tickers:
        universe = [u for u in universe if u["symbol"].upper() in [t.upper() for t in target_tickers]]

    print(f"--- Upstream Historical Export Run: {upstream_run_id} ---")
    print(f"Target count: {len(universe)} | Cutoff: {data_cutoff}")

    # Mandatory Identity Control BEFORE reading companyfacts or creating directories
    valid_universe = []
    rejected_entities = []

    for item in universe:
        ticker = item["symbol"].strip().upper()
        cik = str(item["cik"]).strip().zfill(10)

        is_valid, issue_id, msg, canonical = sec_master.validate_identity(ticker, cik)
        if not is_valid:
            print(f"[REJECTED] {ticker} (CIK: {cik}): {issue_id} -> {msg}")
            rejected_entities.append({
                "symbol": ticker,
                "cik": cik,
                "issue_id": issue_id,
                "export_status": "NOT_RUN",
                "reason": msg,
            })
            continue

        print(f"[VERIFIED] {ticker} <-> CIK {cik} ({canonical.legal_name})")
        valid_universe.append(item)

    if not valid_universe:
        print("No valid entities to extract. Export halted.")
        return [], None, rejected_entities

    print(f"\nExtracting SEC facts for {len(valid_universe)} verified companies from companyfacts.zip...")
    facts_bulk = ep.process_company_facts_bulk(valid_universe)

    contracts = []
    print("\nExporting canonical HistoricalFinancialSeriesContracts...")
    for item in valid_universe:
        ticker = item["symbol"]
        cik = item["cik"]
        sec_facts = facts_bulk.get(ticker, {})

        contract, audit_rep, paths = exporter.export_series(
            ticker=ticker,
            cik=cik,
            sec_raw_facts=sec_facts,
            upstream_run_id=upstream_run_id,
            data_cutoff=data_cutoff,
            requested_years=5,
        )
        contracts.append(contract)
        print(f"[{ticker}] Status: {contract.coverage.coverage_status} | Years: {contract.coverage.available_fiscal_years} | Hash: {contract.artifact_content_hash[:16]}... | Path: {paths['series_path']}")

    # Generate aggregated coverage report
    report, report_path = exporter.generate_coverage_report(
        contracts=contracts,
        upstream_run_id=upstream_run_id,
        data_cutoff=data_cutoff,
    )
    print(f"\nCoverage Report Generated: {report_path}")
    print(f"Total Evaluated: {report.total_companies_evaluated}")
    print(f"Full 5Y: {report.full_5y_count} | Full 3Y: {report.full_3y_count} | Partial: {report.partial_count} | Insufficient: {report.insufficient_count}")

    return contracts, report_path, rejected_entities

def main():
    parser = argparse.ArgumentParser(description="Export canonical SEC EDGAR historical financial series contracts.")
    parser.add_argument("--run_id", default="upstream_run_20260904_identity_verified", help="Identifier for upstream run")
    parser.add_argument("--tickers", default="PLOW,REPX", help="Comma-separated tickers to export (e.g. PLOW,REPX or ALL)")
    args = parser.parse_args()

    targets = None
    if args.tickers and args.tickers.upper() != "ALL":
        targets = [t.strip().upper() for t in args.tickers.split(",")]

    run_export(upstream_run_id=args.run_id, target_tickers=targets)

if __name__ == "__main__":
    main()
