import os
import sys
import json
from datetime import datetime

# Add project root to sys.path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src.engine.auditors.marginal_tax_auditor import MarginalTaxAuditor
from src.engine.contracts.historical_consumption import HistoricalFinancialSeriesInput
from src.engine.contracts.historical_fcff import HistoricalFcffSeries
from src.engine.contracts.marginal_tax_assessment import MarginalTaxDiagnosticReport
from src.engine.security_master import SecurityMaster

def run_diagnostic_audit(manifest_path: str = None) -> None:
    if manifest_path is None:
        manifest_path = os.path.join(BASE_DIR, "data", "manifests", "phase3b_diagnostic_manifest.json")

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    run_id = manifest["run_id"]
    statutory_file = os.path.join(BASE_DIR, manifest["statutory_tax_reference_file"])
    auditor = MarginalTaxAuditor(statutory_reference_path=statutory_file)

    # Initialize SecurityMaster
    SecurityMaster.load_and_validate_snapshot()

    upstream_base_dirs = [
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_repx_capex_verified"),
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_identity_verified"),
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_fase2a"),
    ]
    p2c_base_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified")
    out_run_dir = os.path.join(BASE_DIR, "data", "runs", run_id)
    os.makedirs(out_run_dir, exist_ok=True)

    evaluated_cases = []
    global_blocking_reasons = []

    print(f"=== EXECUTING PHASE 3B DIAGNOSTIC AUDIT ({run_id}) ===")
    print(f"Statutory Reference ID: {auditor.statutory_reference.statutory_reference_id} ({auditor.statutory_reference.rate * 100}%)")

    for item in manifest["target_universe"]:
        ticker = item["ticker"]
        target_fys = set(item["target_fiscal_years"])

        # 1. Locate upstream contract
        upstream_contract_path = None
        for bdir in upstream_base_dirs:
            cand = os.path.join(bdir, ticker, "historical_financial_series.json")
            if os.path.exists(cand):
                upstream_contract_path = cand
                break

        if not upstream_contract_path:
            raise FileNotFoundError(f"Missing upstream contract for {ticker}")

        with open(upstream_contract_path, "r", encoding="utf-8") as f:
            up_data = json.load(f)
        upstream_contract = HistoricalFinancialSeriesInput(**up_data)

        # 2. Locate Phase 2C series
        p2c_path = os.path.join(p2c_base_dir, ticker, "historical_fcff_series.json")
        if not os.path.exists(p2c_path):
            raise FileNotFoundError(f"Missing Phase 2C series for {ticker}")

        with open(p2c_path, "r", encoding="utf-8") as f:
            p2c_data = json.load(f)
        p2c_series = HistoricalFcffSeries(**p2c_data)

        # 3. Execute audit
        series_assessment = auditor.audit_series(
            ticker=ticker,
            upstream_contract=upstream_contract,
            p2c_series=p2c_series,
            run_id=run_id,
        )

        # 4. Save ticker assessment artifact
        ticker_out_dir = os.path.join(out_run_dir, ticker)
        os.makedirs(ticker_out_dir, exist_ok=True)
        assessment_file = os.path.join(ticker_out_dir, "marginal_tax_assessment.json")
        with open(assessment_file, "w", encoding="utf-8") as f:
            f.write(series_assessment.model_dump_json(indent=2))

        # 5. Collect target years for diagnostic report
        for y in series_assessment.years:
            if y.fiscal_year in target_fys:
                summary_entry = {
                    "ticker": ticker,
                    "fiscal_year": y.fiscal_year,
                    "cfo": y.original_cfo,
                    "capex": y.original_capex,
                    "eligible_interest_expense": y.original_eligible_interest_expense,
                    "interest_paid": y.original_interest_paid,
                    "reported_tax_rate_usable": y.reported_tax_rate_usable,
                    "realization_status": y.realization_status.value,
                    "period_comparability_status": y.period_comparability_status.value,
                    "recommended_tax_rate": y.recommended_tax_rate,
                    "recommended_diagnostic_fcff": y.recommended_diagnostic_fcff,
                    "tax_policy_recommendation": y.tax_policy_recommendation.value,
                    "valuation_eligibility": y.valuation_eligibility,
                    "blocking_reasons": y.blocking_reasons,
                    "candidates": {k: v.model_dump() for k, v in y.candidates.items()},
                }
                evaluated_cases.append(summary_entry)
                if y.blocking_reasons:
                    global_blocking_reasons.extend([f"{ticker} FY{y.fiscal_year}: {r}" for r in y.blocking_reasons])

                print(f"[{ticker} FY{y.fiscal_year}] Realization: {y.realization_status.value} | Recommendation: {y.tax_policy_recommendation.value}")

    # 6. Generate consolidated report
    report = MarginalTaxDiagnosticReport(
        run_id=run_id,
        phase3b_status="DIAGNOSTIC_COMPLETED",
        production_tax_policy="NOT_SELECTED",
        valuation_eligibility="NOT_AUTHORIZED",
        evaluated_cases=evaluated_cases,
        global_blocking_reasons=global_blocking_reasons,
    )
    report_path = os.path.join(out_run_dir, "marginal_tax_diagnostic_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report.model_dump_json(indent=2))

    print(f"\nAudit complete. Artifacts written to {out_run_dir}:")
    print(f" - Report: {report_path}")
    print(f" - Evaluated Cases: {len(evaluated_cases)}")

if __name__ == "__main__":
    run_diagnostic_audit()
