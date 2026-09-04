import os
import sys
import json
from datetime import datetime
from typing import List, Dict, Any, Optional
import hashlib

# Add project root to sys.path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src.engine.auditors.marginal_tax_auditor import MarginalTaxAuditor
from src.engine.contracts.historical_consumption import HistoricalFinancialSeriesInput
from src.engine.contracts.historical_fcff import HistoricalFcffSeries
from src.engine.contracts.marginal_tax_assessment import MarginalTaxDiagnosticReport
from src.engine.security_master import SecurityMaster

PHASE2C_EXPECTED_HASHES = {
    "AVGO": "48873100292d7c6b07789237fd989f8ea0984df59b0fde06b5b5763463904506",
    "DUOL": "7c42151d1c26e18d8f15a206c997a56c12c18cbf34e1f294bd2da18806d0c3c2",
    "IPI": "ea369a8ea17b2074393b98020db7789f03229c63c07e62e9cb18bf2c55931dce",
    "MCFT": "1a8dbfe7947c437fbf9ec9185de1aedbd16a04991d2ba631d192c261f7589412",
    "MSFT": "bf0842f0201df9c7e363be02493bf1bc649e475243af2b7b43d08706878d06cd",
    "MU": "78912e0530599d94d82f15774dcaa1fa10a913a805c24a6ad6cf435341bb2545",
    "NVDA": "d20c213343a94f5d863a3b3524806667737ddd26bfbe698e837c33e08080d842",
    "PLOW": "b51ca359cd45126aa12796224b00c562cbc2a742bcc42e5705d13b353526eee1",
    "REPX": "0a941dcae852427b4cf92cfff4a242fd96aba7aedfe27404e40636a453907313",
}

FORBIDDEN_TICKERS = {"CRS", "DOCS", "INMD", "LANC", "MEDP"}

UPSTREAM_VERIFIED_BASELINES = {
    ("MU", 2023): {"pretax": -5658000000.0, "tax_exp": 177000000.0, "cfo": 1559000000.0, "capex": 7676000000.0, "eligible_int": 388000000.0, "interest_paid": 323000000.0},
    ("AVGO", 2025): {"pretax": 22729000000.0, "tax_exp": -397000000.0, "cfo": 27537000000.0, "capex": 623000000.0, "eligible_int": 3210000000.0, "interest_paid": 2672000000.0},
    ("REPX", 2021): {"pretax": -33853000.0, "tax_exp": 13016000.0, "cfo": 86073000.0, "capex": 58329000.0, "eligible_int": 4534000.0, "interest_paid": 3234000.0},
    ("IPI", 2021): {"pretax": 40965000.0, "tax_exp": -208869000.0, "cfo": 79067000.0, "capex": 19789000.0, "eligible_int": 1468000.0, "interest_paid": 875000.0},
    ("IPI", 2023): {"pretax": -44062000.0, "tax_exp": -8389000.0, "cfo": 43229000.0, "capex": 65060000.0, "eligible_int": 0.0, "interest_paid": 411000.0},
    ("IPI", 2024): {"pretax": -18512000.0, "tax_exp": 194333000.0, "cfo": 72495000.0, "capex": 38706000.0, "eligible_int": 112000.0, "interest_paid": 503000.0},
}

UPSTREAM_METHODOLOGY_BASELINES = {
    ("MU", 2023): {"debt_status": "DEBT_STATUS_UNRESOLVED", "interest_semantics": "INTEREST_EXPENSE_RECONCILED", "eligible_int": 388000000.0},
    ("AVGO", 2025): {"debt_status": "DEBT_PRESENT_INTEREST_REPORTED", "interest_semantics": "INTEREST_EXPENSE_RECONCILED", "eligible_int": 3210000000.0},
    ("REPX", 2021): {"debt_status": "DEBT_STATUS_UNRESOLVED", "interest_semantics": "INTEREST_EXPENSE_RECONCILED", "eligible_int": 4534000.0},
    ("IPI", 2021): {"debt_status": "DEBT_PRESENT_INTEREST_REPORTED", "interest_semantics": "INTEREST_EXPENSE_RECONCILED", "eligible_int": 1468000.0},
    ("IPI", 2023): {"debt_status": "DEBT_STATUS_UNRESOLVED", "interest_semantics": "INTEREST_EXPENSE_RECONCILED", "eligible_int": 0.0},
    ("IPI", 2024): {"debt_status": "DEBT_STATUS_UNRESOLVED", "interest_semantics": "INTEREST_EXPENSE_RECONCILED", "eligible_int": 112000.0},
}

def verify_phase2c_hash_mapping(p2c_base_dir: str) -> Dict[str, str]:
    actual_dirs = sorted([d for d in os.listdir(p2c_base_dir) if os.path.isdir(os.path.join(p2c_base_dir, d))])
    if set(actual_dirs) != set(PHASE2C_EXPECTED_HASHES.keys()):
        raise ValueError(f"ERR_PHASE2C_DIRECTORIES_MISMATCH: Found {actual_dirs}, expected {list(PHASE2C_EXPECTED_HASHES.keys())}")

    verified_hashes = {}
    for d in actual_dirs:
        if d in FORBIDDEN_TICKERS:
            raise ValueError(f"ERR_PHASE2C_FORBIDDEN_TICKER: Forbidden foreign ticker {d} found in Phase 2C directories.")

        json_path = os.path.join(p2c_base_dir, d, "historical_fcff_series.json")
        if not os.path.exists(json_path):
            raise FileNotFoundError(f"Missing historical_fcff_series.json for {d}")

        with open(json_path, "rb") as f:
            raw_bytes = f.read()

        file_hash = hashlib.sha256(raw_bytes).hexdigest()
        data = json.loads(raw_bytes.decode("utf-8"))
        ticker_in_json = (data.get("lineage", {}).get("ticker") or data.get("ticker") or "").strip().upper()

        if ticker_in_json != d:
            raise ValueError(f"ERR_PHASE2C_TICKER_MISMATCH: Directory {d} contains internal ticker {ticker_in_json}.")

        if file_hash != PHASE2C_EXPECTED_HASHES[d]:
            raise ValueError(f"ERR_PHASE2C_HASH_TAMPERED: Ticker {d} has hash {file_hash}, expected {PHASE2C_EXPECTED_HASHES[d]}.")

        verified_hashes[d] = file_hash

    return verified_hashes

def verify_source_financial_values_reconciliation(
    ticker: str,
    target_fys: set,
    upstream_contract: HistoricalFinancialSeriesInput,
    p2c_series: HistoricalFcffSeries,
) -> str:
    p2c_by_fy = {y.fiscal_year: y for y in p2c_series.years}
    upstream_by_fy = {p.fiscal_year: p for p in upstream_contract.annual_periods}

    for fy in target_fys:
        key = (ticker, fy)
        if key not in UPSTREAM_VERIFIED_BASELINES:
            continue
        base = UPSTREAM_VERIFIED_BASELINES[key]

        up_p = upstream_by_fy.get(fy)
        if not up_p:
            raise ValueError(f"ERR_UPSTREAM_PERIOD_MISSING: {ticker} FY{fy} missing in upstream contract.")

        p2c_y = p2c_by_fy.get(fy)
        if not p2c_y:
            raise ValueError(f"ERR_P2C_PERIOD_MISSING: {ticker} FY{fy} missing in Phase 2C series.")

        m = up_p.metrics
        pretax = m.get("pretax_income").value if m.get("pretax_income") else None
        tax_exp = m.get("income_tax_expense").value if m.get("income_tax_expense") else None
        cfo = m.get("cfo").value if m.get("cfo") else None
        capex = abs(m.get("capex").value) if (m.get("capex") and m.get("capex").value is not None) else None
        int_exp = m.get("interest_expense").value if (m.get("interest_expense") and m.get("interest_expense").value is not None) else None
        int_paid = m.get("interest_paid").value if (m.get("interest_paid") and m.get("interest_paid").value is not None) else None

        if pretax != base["pretax"]:
            raise ValueError(f"VALUE_MISMATCH for {ticker} FY{fy} pretax_income: got {pretax}, expected {base['pretax']}.")
        if tax_exp != base["tax_exp"]:
            raise ValueError(f"VALUE_MISMATCH for {ticker} FY{fy} income_tax_expense: got {tax_exp}, expected {base['tax_exp']}.")
        if cfo != base["cfo"]:
            raise ValueError(f"VALUE_MISMATCH for {ticker} FY{fy} cfo: upstream={cfo}, expected={base['cfo']}.")
        if capex != base["capex"]:
            raise ValueError(f"VALUE_MISMATCH for {ticker} FY{fy} capex: upstream={capex}, expected={base['capex']}.")
        if int_exp != base["eligible_int"]:
            raise ValueError(f"VALUE_MISMATCH for {ticker} FY{fy} eligible_interest_expense: upstream={int_exp}, expected={base['eligible_int']}.")
        if int_paid != base["interest_paid"]:
            raise ValueError(f"VALUE_MISMATCH for {ticker} FY{fy} interest_paid: upstream={int_paid}, expected={base['interest_paid']}.")

        if p2c_y.operating_cash_flow is not None and p2c_y.operating_cash_flow != base["cfo"]:
            raise ValueError(f"VALUE_MISMATCH for {ticker} FY{fy} p2c operating_cash_flow: got {p2c_y.operating_cash_flow}, expected {base['cfo']}.")

    return "EXACT_MATCH"

def verify_interest_methodology_source_status(
    ticker: str,
    target_fys: set,
    p2c_series: HistoricalFcffSeries,
) -> str:
    p2c_by_fy = {y.fiscal_year: y for y in p2c_series.years}
    for fy in target_fys:
        key = (ticker, fy)
        if key not in UPSTREAM_METHODOLOGY_BASELINES:
            continue
        expected = UPSTREAM_METHODOLOGY_BASELINES[key]
        p2c_y = p2c_by_fy.get(fy)
        if not p2c_y:
            raise ValueError(f"ERR_P2C_PERIOD_MISSING: {ticker} FY{fy} missing in Phase 2C series.")

        debt_st = p2c_y.debt_and_interest_status.value if hasattr(p2c_y.debt_and_interest_status, "value") else str(p2c_y.debt_and_interest_status)
        int_sem = p2c_y.interest_semantics_status.value if hasattr(p2c_y.interest_semantics_status, "value") else str(p2c_y.interest_semantics_status)

        if debt_st != expected["debt_status"]:
            raise ValueError(f"DEBT_STATUS_MISMATCH for {ticker} FY{fy}: got {debt_st}, expected {expected['debt_status']}.")
        if int_sem != expected["interest_semantics"]:
            raise ValueError(f"INTEREST_SEMANTICS_MISMATCH for {ticker} FY{fy}: got {int_sem}, expected {expected['interest_semantics']}.")

    return "EXACT_MATCH"

def run_diagnostic_audit(manifest_path: str = None) -> None:
    if manifest_path is None:
        manifest_path = os.path.join(BASE_DIR, "data", "manifests", "phase3b_diagnostic_manifest_final.json")

    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    run_id = manifest["run_id"]
    statutory_file = os.path.join(BASE_DIR, manifest["statutory_tax_reference_file"])
    auditor = MarginalTaxAuditor(statutory_reference_path=statutory_file)

    SecurityMaster.load_and_validate_snapshot()

    upstream_base_dirs = [
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_repx_capex_verified"),
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_identity_verified"),
        os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical", "upstream_run_20260904_fase2a"),
    ]
    p2c_base_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified")

    # PRE-FLIGHT REQUIREMENT 1: Verify Phase 2C Hash Mapping
    p2c_hashes = verify_phase2c_hash_mapping(p2c_base_dir)
    print(f"Pre-flight Gate passed: phase2c_hash_mapping_status = EXACT_MATCH ({len(p2c_hashes)} verified series)")

    out_run_dir = os.path.join(BASE_DIR, "data", "runs", run_id)
    os.makedirs(out_run_dir, exist_ok=True)

    evaluated_cases = []
    global_blocking_reasons = []

    print(f"=== EXECUTING PHASE 3B DIAGNOSTIC AUDIT ({run_id}) ===")
    print(f"Statutory Reference ID: {auditor.statutory_reference.statutory_reference_id} ({auditor.statutory_reference.rate * 100}%)")

    for item in manifest["target_universe"]:
        ticker = item["ticker"]
        target_fys = set(item["target_fiscal_years"])

        # Locate upstream contract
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

        # Locate Phase 2C series
        p2c_path = os.path.join(p2c_base_dir, ticker, "historical_fcff_series.json")
        if not os.path.exists(p2c_path):
            raise FileNotFoundError(f"Missing Phase 2C series for {ticker}")

        with open(p2c_path, "r", encoding="utf-8") as f:
            p2c_data = json.load(f)
        p2c_series = HistoricalFcffSeries(**p2c_data)

        # PRE-FLIGHT REQUIREMENT 2: Reconcile source financial values
        reconcil_status = verify_source_financial_values_reconciliation(
            ticker=ticker,
            target_fys=target_fys,
            upstream_contract=upstream_contract,
            p2c_series=p2c_series,
        )
        print(f"[{ticker}] Pre-flight Gate passed: source_financial_values_reconciliation = {reconcil_status}")

        # PRE-FLIGHT REQUIREMENT 3: Verify interest methodology source status
        interest_status = verify_interest_methodology_source_status(
            ticker=ticker,
            target_fys=target_fys,
            p2c_series=p2c_series,
        )
        print(f"[{ticker}] Pre-flight Gate passed: interest_methodology_source_status = {interest_status}")

        # Execute audit
        series_assessment = auditor.audit_series(
            ticker=ticker,
            upstream_contract=upstream_contract,
            p2c_series=p2c_series,
            run_id=run_id,
        )

        # Save ticker assessment artifact
        ticker_out_dir = os.path.join(out_run_dir, ticker)
        os.makedirs(ticker_out_dir, exist_ok=True)
        assessment_file = os.path.join(ticker_out_dir, "marginal_tax_assessment.json")
        with open(assessment_file, "w", encoding="utf-8") as f:
            f.write(series_assessment.model_dump_json(indent=2))

        # Collect target years for diagnostic report
        for y in series_assessment.years:
            if y.fiscal_year in target_fys:
                summary_entry = {
                    "ticker": ticker,
                    "fiscal_year": y.fiscal_year,
                    "pretax_income": y.pretax_income,
                    "income_tax_expense": y.income_tax_expense,
                    "observed_rate": y.observed_rate,
                    "observed_tax_rate_status": y.observed_tax_rate_status,
                    "observed_tax_anomaly_type": y.observed_tax_anomaly_type.value,
                    "economic_tax_anomaly_cause": y.economic_tax_anomaly_cause,
                    "debt_and_interest_status": y.debt_and_interest_status,
                    "interest_semantics_status": y.interest_semantics_status,
                    "assessment_status": y.assessment_status,
                    "cfo": y.original_cfo,
                    "capex": y.original_capex,
                    "eligible_interest_expense": y.original_eligible_interest_expense,
                    "interest_paid": y.original_interest_paid,
                    "interest_paid_participates_in_calculation": y.interest_paid_participates_in_calculation,
                    "reported_tax_rate_usable": y.reported_tax_rate_usable,
                    "realization_status": y.realization_status.value,
                    "period_comparability_status": y.period_comparability_status.value,
                    "normalized_series_inclusion": y.normalized_series_inclusion,
                    "interest_methodology_source_artifact": y.interest_methodology_source_artifact,
                    "interest_methodology_source_field": y.interest_methodology_source_field,
                    "interest_methodology_source_value": y.interest_methodology_source_value,
                    "interest_methodology_source_hash": y.interest_methodology_source_hash,
                    "cash_tax_reconciliation": y.cash_tax_reconciliation.model_dump() if y.cash_tax_reconciliation else None,
                    "tax_candidates": [c.model_dump() for c in y.tax_candidates],
                    "diagnostic_fcff_candidates": [c.model_dump() for c in y.diagnostic_fcff_candidates],
                    "recommended_tax_rate": y.recommended_tax_rate,
                    "recommended_diagnostic_fcff": y.recommended_diagnostic_fcff,
                    "tax_policy_recommendation": y.tax_policy_recommendation.value,
                    "valuation_eligibility": y.valuation_eligibility,
                    "blocking_reasons": y.blocking_reasons,
                }
                evaluated_cases.append(summary_entry)
                if y.blocking_reasons:
                    global_blocking_reasons.extend([f"{ticker} FY{y.fiscal_year}: {r}" for r in y.blocking_reasons])

                print(f"[{ticker} FY{y.fiscal_year}] Status: {y.assessment_status} | Anomaly: {y.observed_tax_anomaly_type.value} | Tax Cand: {len(y.tax_candidates)} | FCFF Cand: {len(y.diagnostic_fcff_candidates)}")

    # Generate consolidated report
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
    cli_manifest = sys.argv[1] if len(sys.argv) > 1 else None
    run_diagnostic_audit(cli_manifest)
