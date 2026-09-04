import os
import sys
import json
import hashlib
import argparse
from datetime import datetime, timezone
from typing import Dict, Any, List

# Add repository root to pythonpath
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.engine.security_master import SecurityMaster
from src.engine.contracts.historical_consumption import HistoricalFinancialSeriesInput
from src.engine.contracts.historical_fcff import HistoricalFcffSeries, ProductionFcffStatusEnum
from src.engine.contracts.fcff_normalization_assessment import (
    FcffNormalizationDiagnosticPolicy,
    FcffNormalizationMethodAssessment,
    FcffNormalizationReport,
    ValuationEligibilityEnum,
    AlignmentStatusEnum,
    TickerNormalizationAssessmentStatusEnum,
    SourceSeriesReconciliationSummary,
)
from src.engine.auditors.fcff_normalization_auditor import FcffNormalizationMethodologyAuditor

EXCLUDED_TICKERS = {"PLOW", "DUOL", "IPI"}

def check_for_revoked_source(path: str):
    """Verifies that the source path is not within a revoked run."""
    dir_path = os.path.dirname(os.path.abspath(path))
    while dir_path and os.path.splitdrive(dir_path)[1] != os.sep:
        revocation_file = os.path.join(dir_path, "phase3a_revocation.json")
        if os.path.exists(revocation_file):
            with open(revocation_file, "r", encoding="utf-8") as f:
                rev_data = json.load(f)
            if rev_data.get("status") == "REVOKED":
                raise ValueError(
                    f"ERR_CONSUMING_REVOKED_RUN: Input file '{path}' belongs to revoked run '{rev_data.get('run_id')}'. "
                    f"Revocation reason: {rev_data.get('reason')}."
                )
        parent = os.path.dirname(dir_path)
        if parent == dir_path:
            break
        dir_path = parent

def parse_args():
    parser = argparse.ArgumentParser(description="Run Phase 3A Historical FCFF Normalization Audit from manifest.")
    parser.add_argument("--input-manifest", required=True, help="Path to input manifest JSON file.")
    parser.add_argument("--output-run-id", required=True, help="Run ID for output persistence under data/runs/<output-run-id>/.")
    parser.add_argument("--policy-path", required=False, default=None, help="Optional path to custom FcffNormalizationDiagnosticPolicy JSON.")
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
            policy = FcffNormalizationDiagnosticPolicy.model_validate(policy_data)
    else:
        policy = FcffNormalizationDiagnosticPolicy()

    auditor = FcffNormalizationMethodologyAuditor(policy=policy)
    output_run_id = args.output_run_id
    base_output_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data", "runs", output_run_id))
    os.makedirs(base_output_dir, exist_ok=True)

    entries = manifest.get("entries", [])
    ticker_assessments: List[FcffNormalizationMethodAssessment] = []

    print(f"=== Starting Phase 3A Historical FCFF Normalization Audit [Run ID: {output_run_id}] ===")
    print(f"Policy version: {policy.policy_version}, Policy Hash: {policy.compute_policy_hash()}")
    print(f"Total entries in manifest: {len(entries)}\n")

    for entry in entries:
        ticker = entry["ticker"]
        cik = entry["cik"]
        prior_hypothesis = entry.get("prior_hypothesis", "UNSPECIFIED")
        upstream_run_id = entry.get("upstream_run_id", "")
        contract_path = os.path.abspath(entry["historical_contract_reference"])
        fcff_series_path = os.path.abspath(entry["historical_fcff_series_reference"])

        expected_contract_file_hash = entry.get("expected_contract_file_hash")
        expected_contract_artifact_hash = entry.get("expected_contract_artifact_hash")
        expected_fcff_file_hash = entry.get("expected_fcff_series_file_hash")
        expected_fcff_artifact_hash = entry.get("expected_fcff_series_artifact_hash")

        if ticker in EXCLUDED_TICKERS:
            raise ValueError(f"Ticker {ticker} is strictly excluded from Phase 3A normalization audit!")

        # Check for consumption of revoked runs
        check_for_revoked_source(contract_path)
        check_for_revoked_source(fcff_series_path)

        if not os.path.exists(contract_path):
            raise FileNotFoundError(f"Contract not found for {ticker}: {contract_path}")
        if not os.path.exists(fcff_series_path):
            raise FileNotFoundError(f"FCFF series not found for {ticker}: {fcff_series_path}")

        # 1. Cryptographic file hash verification
        with open(contract_path, "rb") as f:
            actual_contract_file_hash = hashlib.sha256(f.read()).hexdigest()
        if expected_contract_file_hash and actual_contract_file_hash != expected_contract_file_hash:
            raise ValueError(f"Contract file hash mismatch for {ticker}: expected {expected_contract_file_hash}, got {actual_contract_file_hash}")

        with open(fcff_series_path, "rb") as f:
            actual_fcff_file_hash = hashlib.sha256(f.read()).hexdigest()
        if expected_fcff_file_hash and actual_fcff_file_hash != expected_fcff_file_hash:
            raise ValueError(f"FCFF series file hash mismatch for {ticker}: expected {expected_fcff_file_hash}, got {actual_fcff_file_hash}")

        # 2. Parse models
        with open(contract_path, "r", encoding="utf-8") as f:
            contract_dict = json.load(f)
            contract = HistoricalFinancialSeriesInput.model_validate(contract_dict)

        with open(fcff_series_path, "r", encoding="utf-8") as f:
            fcff_series_dict = json.load(f)
            fcff_series = HistoricalFcffSeries.model_validate(fcff_series_dict)

        # 3. Artifact content hash verification
        if expected_contract_artifact_hash and contract.artifact_content_hash != expected_contract_artifact_hash:
            raise ValueError(f"Contract artifact content hash mismatch for {ticker}: expected {expected_contract_artifact_hash}, got {contract.artifact_content_hash}")

        if expected_fcff_artifact_hash and fcff_series.artifact_content_hash != expected_fcff_artifact_hash:
            raise ValueError(f"FCFF series artifact content hash mismatch for {ticker}: expected {expected_fcff_artifact_hash}, got {fcff_series.artifact_content_hash}")

        # 4. Audit ticker
        assessment = auditor.audit_ticker(
            series=fcff_series,
            contract=contract,
            prior_hypothesis=prior_hypothesis,
            expected_legal_name=entry.get("legal_name"),
        )

        # Invariant: valuation_eligibility must be NOT_AUTHORIZED
        if assessment.valuation_eligibility != ValuationEligibilityEnum.NOT_AUTHORIZED:
            raise ValueError(f"Valuation eligibility must be NOT_AUTHORIZED for diagnostic candidate {ticker}!")

        # Invariant: source_series_reconciliation_status must be EXACT_MATCH
        if assessment.source_series_reconciliation_status != AlignmentStatusEnum.EXACT_MATCH:
            raise ValueError(f"Reconciliation failed for {ticker}: {assessment.source_series_reconciliation_status}!")

        ticker_assessments.append(assessment)

        # Persist per-ticker assessment
        ticker_dir = os.path.join(base_output_dir, ticker)
        os.makedirs(ticker_dir, exist_ok=True)
        assessment_path = os.path.join(ticker_dir, "fcff_normalization_assessment.json")
        with open(assessment_path, "w", encoding="utf-8") as f:
            f.write(assessment.model_dump_json(indent=2))

        rec_val_str = f"${assessment.recommended_value:,.2f}" if assessment.recommended_value is not None else "N/A"
        print(f"[{ticker}] (CIK: {cik} | Legal Name: {assessment.legal_name})")
        print(f"  Reconciliation: {assessment.source_series_reconciliation_status.value} ({len(assessment.reconciliation_table)} periods)")
        print(f"  Calculated Years: {assessment.behavior_assessment.signals.calculated_years_count}")
        print(f"  Prior Hypothesis: {assessment.behavior_assessment.prior_hypothesis}")
        print(f"  Computed Classification: {assessment.behavior_assessment.computed_classification.value} (Confidence: {assessment.behavior_assessment.classification_confidence.value})")
        print(f"  Outliers Flagged: {len(assessment.behavior_assessment.outliers)}")
        print(f"  Structural Break: {assessment.behavior_assessment.structural_break.status.value}")
        print(f"  Recommendation: {assessment.recommendation.value} (Method: {assessment.recommended_method.value if assessment.recommended_method else 'None'}, Value: {rec_val_str})")
        print(f"  Sensitivity: {assessment.sensitivity_analysis.sensitivity_level.value}")
        print(f"  Valuation Eligibility: {assessment.valuation_eligibility.value}")
        print(f"  Assessment Content Hash: {assessment.artifact_content_hash}")
        print("-" * 60)

    # Build and persist aggregate report
    report = FcffNormalizationReport(
        report_version="1.0.0",
        output_run_id=output_run_id,
        policy_version=policy.policy_version,
        policy_hash=policy.compute_policy_hash(),
        valuation_eligibility=ValuationEligibilityEnum.NOT_AUTHORIZED,
        total_tickers_evaluated=len(ticker_assessments),
        supersedes_revoked_runs=[
            "run_20260904_phase3a_normalization",
            "run_20260904_phase3a_normalization_corrected",
        ],
        assessment_hashes={
            a.ticker: (a.artifact_content_hash or "") for a in ticker_assessments
        },
        source_series_reconciliation_summary=[
            SourceSeriesReconciliationSummary(
                ticker=a.ticker,
                cik=a.cik,
                legal_name=a.legal_name,
                contract_hash=a.source_historical_contract_hash,
                fcff_series_hash=a.source_historical_fcff_series_hash,
                alignment_status=a.source_series_reconciliation_status,
                years_reconciled=len(a.reconciliation_table),
                blocking_issues=[l for l in a.limitations if "MULTIPLE_PERIODS" in l or "UNALIGNED" in l],
            )
            for a in ticker_assessments
        ],
        ticker_assessments=ticker_assessments,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
    report.artifact_content_hash = report.compute_canonical_content_hash()

    report_path = os.path.join(base_output_dir, "fcff_normalization_methodology_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report.model_dump_json(indent=2))

    print(f"\nPhase 3A Audit Complete. Evaluated {len(ticker_assessments)} tickers.")
    print(f"Report Content Hash: {report.artifact_content_hash}")
    print(f"Aggregate report saved to: {report_path}")

if __name__ == "__main__":
    main()
