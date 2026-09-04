import os
import sys
import json
import argparse
from datetime import datetime, timezone
from typing import Dict, Any, List

# Add repository root to pythonpath
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.engine.contracts.historical_consumption import HistoricalFinancialSeriesInput
from src.engine.contracts.fcff_assessment import HistoricalFcffMethodologyAssessment
from src.engine.contracts.historical_fcff import (
    HistoricalFcffPolicy,
    HistoricalFcffSeries,
    ValuationEligibilityEnum,
)
from src.engine.historical_fcff_builder import HistoricalFcffBuilder

def parse_args():
    parser = argparse.ArgumentParser(description="Build productive Historical FCFF series from manifest.")
    parser.add_argument("--input-manifest", required=True, help="Path to input manifest JSON file.")
    parser.add_argument("--output-run-id", required=True, help="Run ID for output persistence under data/runs/<output-run-id>/.")
    parser.add_argument("--policy-path", required=False, default=None, help="Optional path to custom HistoricalFcffPolicy JSON.")
    return parser.parse_args()

def main():
    args = parse_args()

    manifest_path = os.path.abspath(args.input_manifest)
    if not os.path.exists(manifest_path):
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    # Load policy
    if args.policy_path and os.path.exists(args.policy_path):
        with open(args.policy_path, "r", encoding="utf-8") as f:
            policy_data = json.load(f)
            policy = HistoricalFcffPolicy.model_validate(policy_data)
    else:
        policy = HistoricalFcffPolicy()

    builder = HistoricalFcffBuilder(policy=policy)
    output_run_id = args.output_run_id
    base_output_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data", "runs", output_run_id))
    os.makedirs(base_output_dir, exist_ok=True)

    entries = manifest.get("entries", manifest.get("tickers", []))
    ticker_summaries: List[Dict[str, Any]] = []
    available_tickers: List[str] = []
    partial_tickers: List[str] = []
    insufficient_tickers: List[str] = []
    invalid_tickers: List[str] = []

    for entry in entries:
        ticker = entry["ticker"]
        cik = entry["cik"]
        upstream_run_id = entry.get("upstream_run_id", "")
        contract_path = os.path.abspath(entry["historical_contract_reference"])
        assessment_path = os.path.abspath(entry["methodology_assessment_reference"])
        expected_hash = entry.get("expected_contract_hash")
        expected_assessment_version = entry.get("expected_assessment_version", "1.0.0")

        if not os.path.exists(contract_path):
            raise FileNotFoundError(f"Contract not found for {ticker}: {contract_path}")
        if not os.path.exists(assessment_path):
            raise FileNotFoundError(f"Assessment not found for {ticker}: {assessment_path}")

        with open(contract_path, "r", encoding="utf-8") as f:
            contract_dict = json.load(f)
            contract = HistoricalFinancialSeriesInput.model_validate(contract_dict)

        with open(assessment_path, "r", encoding="utf-8") as f:
            assessment_dict = json.load(f)
            assessment = HistoricalFcffMethodologyAssessment.model_validate(assessment_dict)

        # Verify expected contract hash
        if expected_hash and contract.artifact_content_hash != expected_hash:
            raise ValueError(f"Contract hash mismatch for {ticker}: expected {expected_hash}, got {contract.artifact_content_hash}")

        # Verify expected assessment version
        if assessment.assessment_version != expected_assessment_version:
            raise ValueError(f"Assessment version mismatch for {ticker}: expected {expected_assessment_version}, got {assessment.assessment_version}")

        # Build series
        series = builder.build_series(
            contract=contract,
            assessment=assessment,
            upstream_artifact_reference=contract_path,
        )

        # Persist series
        ticker_dir = os.path.join(base_output_dir, ticker)
        builder.save_series(series, ticker_dir)

        # Categorize
        if series.series_status.value == "AVAILABLE":
            available_tickers.append(ticker)
        elif series.series_status.value == "PARTIAL":
            partial_tickers.append(ticker)
        elif series.series_status.value == "INSUFFICIENT_DATA":
            insufficient_tickers.append(ticker)
        else:
            invalid_tickers.append(ticker)

        ticker_summaries.append({
            "ticker": ticker,
            "cik": cik,
            "upstream_run_id": upstream_run_id,
            "artifact_content_hash": series.artifact_content_hash,
            "series_status": series.series_status.value,
            "series_confidence": series.series_confidence.value,
            "valuation_eligibility": series.valuation_eligibility.value,
            "calculated_years": series.calculated_years,
            "non_calculated_years": series.non_calculated_years,
            "non_comparable_years": series.non_comparable_years,
            "blocking_issues": series.blocking_issues,
            "years_detail": [
                {
                    "fiscal_year": y.fiscal_year,
                    "production_status": y.production_status.value,
                    "fcff_method": y.fcff_method.value if y.fcff_method else None,
                    "historical_fcff": y.historical_fcff,
                    "confidence": y.confidence.value if y.confidence else None,
                    "applied_tax_rate": y.applied_tax_rate,
                    "tax_rate_source": y.tax_rate_source.value if y.tax_rate_source else None,
                    "blocking_reasons": y.blocking_reasons,
                }
                for y in series.years
            ],
        })

    summary_report = {
        "report_version": "1.0.0",
        "output_run_id": output_run_id,
        "policy_version": policy.policy_version,
        "policy_hash": builder.policy_hash,
        "valuation_eligibility": ValuationEligibilityEnum.NOT_AUTHORIZED.value,
        "total_tickers_requested": len(entries),
        "available_tickers_count": len(available_tickers),
        "available_tickers": available_tickers,
        "partial_tickers_count": len(partial_tickers),
        "partial_tickers": partial_tickers,
        "insufficient_data_tickers_count": len(insufficient_tickers),
        "insufficient_data_tickers": insufficient_tickers,
        "invalid_tickers_count": len(invalid_tickers),
        "invalid_tickers": invalid_tickers,
        "ticker_summaries": ticker_summaries,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

    # Save summary report in run directory and in data/runs
    run_summary_path = os.path.join(base_output_dir, "historical_fcff_production_summary.json")
    with open(run_summary_path, "w", encoding="utf-8") as f:
        json.dump(summary_report, f, indent=2)

    root_summary_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data", "runs", "historical_fcff_production_summary.json"))
    with open(root_summary_path, "w", encoding="utf-8") as f:
        json.dump(summary_report, f, indent=2)

    print(f"Phase 2C Build Completed for {len(entries)} tickers.")
    print(f"  AVAILABLE: {available_tickers}")
    print(f"  PARTIAL: {partial_tickers}")
    print(f"  INSUFFICIENT_DATA: {insufficient_tickers}")
    print(f"  INVALID: {invalid_tickers}")
    print(f"Summary persisted to {run_summary_path}")

if __name__ == "__main__":
    main()
