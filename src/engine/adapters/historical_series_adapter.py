import os
import json
import hashlib
import math
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional, Tuple

from src.engine.contracts.enums import (
    AvailabilityStatusEnum,
    HistoricalSeriesStatusEnum,
    IssueSeverityEnum,
)
from src.engine.contracts.historical_consumption import (
    HistoricalFinancialSeriesInput,
    HistoricalYearInput,
    HistoricalObservationInput,
    HistoricalDerivedMetricInput,
    CashFlowComponentCoverageInput,
    HistoricalContractAuditResult,
    HistoricalArtifactReference,
)
from src.engine.contracts.fcf_audit import FcfSemanticAuditReport
from src.engine.contracts.economic_behavior import EconomicBehaviorSignals
from src.engine.security_master import SecurityMaster

class HistoricalFinancialSeriesAdapter:
    """
    Adapter in federales to consume, validate, and audit the canonical 
    HistoricalFinancialSeriesContract v1.0.0 exported by investment_os.
    Strictly read-only: does not invent values, does not default nulls to zero,
    and performs semantic audit of FCF without premature economic normalization.
    """

    ADAPTER_VERSION = "1.0.0"

    def load_and_validate(
        self,
        series_file_path: str,
        expected_ticker: Optional[str] = None,
        expected_cik: Optional[str] = None,
        valuation_data_cutoff: Optional[str] = None,
        raise_on_blocking: bool = False,
    ) -> Tuple[Optional[HistoricalFinancialSeriesInput], HistoricalContractAuditResult]:
        """
        Loads and validates a HistoricalFinancialSeriesContract artifact from an explicit path.
        Returns the parsed contract and the structured audit result.
        Does not alter Valuation Engine states directly.
        """
        if not os.path.exists(series_file_path):
            blocking_issues = [f"ERR_INCOMPATIBLE_HISTORICAL_CONTRACT: File not found: {series_file_path}"]
            audit_res = HistoricalContractAuditResult(
                ticker=expected_ticker or "UNKNOWN",
                cik=expected_cik or "UNKNOWN",
                upstream_run_id="UNKNOWN",
                contract_version="UNKNOWN",
                contract_file_path=os.path.abspath(series_file_path),
                artifact_content_hash="",
                calculated_content_hash="",
                hash_verified=False,
                ticker_cik_verified=False,
                cutoff_verified=False,
                is_compatible=False,
                source_dataset_hash="",
                data_cutoff="",
                valuation_data_cutoff=valuation_data_cutoff,
                blocking_issues=blocking_issues,
                has_blocking=True,
                historical_series_status=HistoricalSeriesStatusEnum.INVALID_CONTRACT,
                adapter_version=self.ADAPTER_VERSION,
            )
            if raise_on_blocking:
                raise FileNotFoundError(f"Historical series artifact not found: {series_file_path}")
            return None, audit_res

        with open(series_file_path, "r", encoding="utf-8") as f:
            raw_content = f.read()

        try:
            data = json.loads(raw_content)
        except json.JSONDecodeError as e:
            blocking_issues = [f"ERR_INCOMPATIBLE_HISTORICAL_CONTRACT: Malformed JSON: {e}"]
            audit_res = HistoricalContractAuditResult(
                ticker=expected_ticker or "UNKNOWN",
                cik=expected_cik or "UNKNOWN",
                upstream_run_id="UNKNOWN",
                contract_version="UNKNOWN",
                contract_file_path=os.path.abspath(series_file_path),
                artifact_content_hash="",
                calculated_content_hash="",
                hash_verified=False,
                ticker_cik_verified=False,
                cutoff_verified=False,
                is_compatible=False,
                source_dataset_hash="",
                data_cutoff="",
                valuation_data_cutoff=valuation_data_cutoff,
                blocking_issues=blocking_issues,
                has_blocking=True,
                historical_series_status=HistoricalSeriesStatusEnum.INVALID_CONTRACT,
                adapter_version=self.ADAPTER_VERSION,
            )
            if raise_on_blocking:
                raise ValueError(blocking_issues[0])
            return None, audit_res

        contract_ver = data.get("contract_version", "")
        lineage = data.get("lineage", {})
        ticker = lineage.get("ticker", "")
        cik = lineage.get("cik", "")
        upstream_run_id = lineage.get("upstream_run_id", "")
        data_cutoff = lineage.get("data_cutoff", "")
        source_dataset_hash = lineage.get("source_dataset_hash", "")
        expected_content_hash = data.get("artifact_content_hash") or ""

        blocking_issues: List[str] = []
        warning_issues: List[str] = []
        info_issues: List[str] = []

        # 1. Contract Version Validation
        if contract_ver not in ("1.0.0", "1.1.0"):
            msg = f"ERR_INCOMPATIBLE_CONTRACT_VERSION: Unsupported contract version '{contract_ver}'. Expected '1.0.0' or '1.1.0'."
            blocking_issues.append(msg)
            if raise_on_blocking:
                raise ValueError(msg)

        # 2. Canonical Artifact Content Hash Verification
        data_copy = dict(data)
        data_copy["artifact_content_hash"] = None
        canonical_bytes = json.dumps(data_copy, sort_keys=True, indent=2).encode("utf-8")
        calculated_hash = hashlib.sha256(canonical_bytes).hexdigest()

        hash_verified = (expected_content_hash == calculated_hash)
        if not hash_verified:
            msg = (
                f"ERR_ARTIFACT_HASH_MISMATCH: Calculated content hash ({calculated_hash}) "
                f"does not match artifact_content_hash ({expected_content_hash}). Artifact integrity violated."
            )
            blocking_issues.append(msg)
            if raise_on_blocking:
                raise ValueError(msg)

        # 3. Triple Identity Validation (requested, contract, canonical Security Master)
        ticker_cik_verified = True
        if expected_ticker:
            id_res = SecurityMaster.validate_triple_identity(
                requested_ticker=expected_ticker,
                contract_ticker=ticker,
                contract_cik=cik,
                requested_cik=expected_cik,
            )
            if not id_res.is_valid:
                ticker_cik_verified = False
                blocking_issues.append(id_res.diagnostic_message)
                if raise_on_blocking:
                    raise ValueError(id_res.diagnostic_message)
        elif expected_cik and cik.lstrip("0") != expected_cik.lstrip("0"):
            ticker_cik_verified = False
            msg = f"ERR_TICKER_CIK_MISMATCH: Contract CIK '{cik}' does not match expected '{expected_cik}'."
            blocking_issues.append(msg)
            if raise_on_blocking:
                raise ValueError(msg)

        # 4. Cutoff and Temporal Invariant Validation
        cutoff_verified = True
        if valuation_data_cutoff:
            norm_val = valuation_data_cutoff[:10] if len(valuation_data_cutoff) >= 10 else valuation_data_cutoff
            norm_art = data_cutoff[:10] if len(data_cutoff) >= 10 else data_cutoff
            if norm_art > norm_val:
                cutoff_verified = False
                msg = f"ERR_HISTORICAL_CUTOFF_VIOLATION: Artifact data_cutoff ({data_cutoff}) > valuation cutoff ({valuation_data_cutoff})."
                blocking_issues.append(msg)
                if raise_on_blocking:
                    raise ValueError(msg)

        # 5. Parse Contract into typed Pydantic Model
        contract: Optional[HistoricalFinancialSeriesInput] = None
        try:
            contract = HistoricalFinancialSeriesInput.model_validate(data)
        except Exception as e:
            msg = f"ERR_INCOMPATIBLE_HISTORICAL_CONTRACT: Schema validation failed: {e}"
            blocking_issues.append(msg)
            if raise_on_blocking:
                raise ValueError(msg)

        years_received: List[int] = []
        years_comparable: List[int] = []
        years_excluded: List[int] = []
        unresolved_obs_count = 0

        # Metrics families tracking
        families = {
            "income_statement": ["revenue", "operating_income", "gross_profit", "net_income"],
            "cash_flow": ["cfo", "capex", "interest_paid", "cash_taxes_paid"],
            "balance_sheet_and_capital": ["cash_and_equivalents", "total_debt", "diluted_shares"],
        }
        family_counts: Dict[str, Dict[str, int]] = {fam: {"reported": 0, "missing": 0} for fam in families}

        if contract:
            # Validate observation dates against historical cutoff
            norm_cutoff = data_cutoff[:10] if len(data_cutoff) >= 10 else data_cutoff
            for p in contract.annual_periods:
                years_received.append(p.fiscal_year)
                if p.comparability_status == "COMPARABLE":
                    years_comparable.append(p.fiscal_year)
                else:
                    years_excluded.append(p.fiscal_year)
                    warning_issues.append(f"WARN_NON_COMPARABLE_PERIODS: Fiscal year {p.fiscal_year} is marked {p.comparability_status}.")

                # Check observations
                for m_name, m_obs in p.metrics.items():
                    if m_obs.filed_date:
                        norm_filed = m_obs.filed_date[:10] if len(m_obs.filed_date) >= 10 else m_obs.filed_date
                        if norm_filed > norm_cutoff:
                            cutoff_verified = False
                            msg = f"ERR_HISTORICAL_CUTOFF_VIOLATION: Observation FY{p.fiscal_year} '{m_name}' filed_date ({m_obs.filed_date}) > cutoff ({data_cutoff})."
                            blocking_issues.append(msg)
                            if raise_on_blocking:
                                raise ValueError(msg)

                    if m_obs.availability_status == AvailabilityStatusEnum.UNRESOLVED:
                        unresolved_obs_count += 1

                for fam, metric_keys in families.items():
                    for k in metric_keys:
                        obs = p.metrics.get(k)
                        if obs and obs.value is not None:
                            family_counts[fam]["reported"] += 1
                        else:
                            family_counts[fam]["missing"] += 1

            if unresolved_obs_count > 0:
                warning_issues.append(f"WARN_UNRESOLVED_HISTORICAL_OBSERVATIONS: {unresolved_obs_count} unresolved observations detected.")

            # Check coverage status
            cov_status = contract.coverage.coverage_status
            if cov_status in ("PARTIAL", "INSUFFICIENT"):
                warning_issues.append(f"WARN_PARTIAL_HISTORICAL_COVERAGE: Upstream coverage status is {cov_status} ({len(contract.annual_periods)}/{contract.coverage.requested_years} years).")

        has_blocking = len(blocking_issues) > 0
        is_compatible = hash_verified and cutoff_verified and ticker_cik_verified and not has_blocking

        # Status determination
        if has_blocking:
            series_status = HistoricalSeriesStatusEnum.INVALID_CONTRACT
        elif contract and len(contract.annual_periods) < contract.coverage.requested_years:
            series_status = HistoricalSeriesStatusEnum.PARTIAL
        elif warning_issues:
            series_status = HistoricalSeriesStatusEnum.PARTIAL
        else:
            series_status = HistoricalSeriesStatusEnum.AVAILABLE

        audit_result = HistoricalContractAuditResult(
            ticker=ticker,
            cik=cik,
            upstream_run_id=upstream_run_id,
            contract_version=contract_ver,
            contract_file_path=os.path.abspath(series_file_path),
            artifact_content_hash=expected_content_hash,
            calculated_content_hash=calculated_hash,
            hash_verified=hash_verified,
            ticker_cik_verified=ticker_cik_verified,
            cutoff_verified=cutoff_verified,
            is_compatible=is_compatible,
            source_dataset_hash=source_dataset_hash,
            data_cutoff=data_cutoff,
            valuation_data_cutoff=valuation_data_cutoff,
            years_received=years_received,
            years_comparable=years_comparable,
            years_excluded=years_excluded,
            coverage_by_metric_family=family_counts,
            unresolved_observations_count=unresolved_obs_count,
            blocking_issues=blocking_issues,
            warning_issues=warning_issues,
            info_issues=info_issues,
            has_blocking=has_blocking,
            historical_series_status=series_status,
            adapter_version=self.ADAPTER_VERSION,
            # compatibility fields
            periods_count=len(years_received),
            fiscal_years=years_received,
            coverage_status=contract.coverage.coverage_status if contract else "INSUFFICIENT",
            audit_findings=warning_issues + blocking_issues,
        )

        return contract, audit_result

    def load_and_audit(
        self,
        series_file_path: str,
        expected_run_id: Optional[str] = None,
        max_allowed_cutoff: Optional[str] = None,
        output_dir: Optional[str] = None,
    ) -> Tuple[
        HistoricalFinancialSeriesInput,
        HistoricalContractAuditResult,
        FcfSemanticAuditReport,
        EconomicBehaviorSignals,
        Dict[str, str],
    ]:
        """
        Backwards-compatible interface for loading, auditing, generating exploratory
        economic signals, and persisting outputs if output_dir is given.
        Raises on blocking errors as expected by existing Phase 2A suite.
        """
        contract, contract_audit = self.load_and_validate(
            series_file_path=series_file_path,
            valuation_data_cutoff=max_allowed_cutoff,
            raise_on_blocking=True,
        )

        assert contract is not None  # Guaranteed by raise_on_blocking=True

        ticker = contract.lineage.ticker
        cik = contract.lineage.cik
        upstream_run_id = contract.lineage.upstream_run_id
        data_cutoff = contract.lineage.data_cutoff
        expected_content_hash = contract.artifact_content_hash or ""

        # FCF Semantic Audit
        has_int_exp = any(p.metrics.get("interest_expense") and p.metrics["interest_expense"].value is not None for p in contract.annual_periods)
        has_int_paid = any(p.metrics.get("interest_paid") and p.metrics["interest_paid"].value is not None for p in contract.annual_periods)
        has_tax_exp = any(p.metrics.get("income_tax_expense") and p.metrics["income_tax_expense"].value is not None for p in contract.annual_periods)
        has_cash_taxes = any(p.metrics.get("cash_taxes_paid") and p.metrics["cash_taxes_paid"].value is not None for p in contract.annual_periods)

        fcf_audit_findings = [
            "Current observed flow is strictly labeled as LEVERED_CASH_FLOW_PROXY (formula: CFO - abs(CapEx)).",
            "Under US-GAAP (ASC 230), CFO already deducts contractual interest paid to debtholders.",
            "Discounting CFO - CapEx at WACC and subsequent subtraction of Net Debt constitutes double-counting of debt obligations.",
        ]
        if has_int_exp:
            fcf_audit_findings.append("interest_expense is available upstream to construct true FCFF.")
        if has_int_paid:
            fcf_audit_findings.append("interest_paid (cash interest) is available upstream.")
        if has_tax_exp:
            fcf_audit_findings.append("income_tax_expense is available upstream.")
        if has_cash_taxes:
            fcf_audit_findings.append("cash_taxes_paid is available upstream.")

        candidate_summary = None
        for p in contract.annual_periods:
            if "fcff_candidate" in p.derived_metrics and p.derived_metrics["fcff_candidate"].value is not None:
                cand = p.derived_metrics["fcff_candidate"]
                candidate_summary = {
                    "sample_fiscal_year": p.fiscal_year,
                    "sample_value": cand.value,
                    "formula": cand.formula,
                    "tax_rate_applied": cand.tax_rate_applied,
                    "status": cand.status,
                    "note": cand.note,
                }
                break

        fcf_semantic_audit = FcfSemanticAuditReport(
            ticker=ticker,
            cik=cik,
            upstream_run_id=upstream_run_id,
            data_cutoff=data_cutoff,
            artifact_content_hash=expected_content_hash,
            current_flow_label="LEVERED_CASH_FLOW_PROXY",
            current_flow_formula="cfo - abs(capex)",
            current_flow_classification="LEVERED_AFTER_DEBT_INTEREST",
            is_valid_as_unlevered_fcff=False,
            unlevered_fcff_prerequisites={
                "has_interest_expense": has_int_exp,
                "has_interest_paid": has_int_paid,
                "has_income_tax_expense": has_tax_exp,
                "has_cash_taxes_paid": has_cash_taxes,
            },
            exploratory_fcff_candidate_summary=candidate_summary,
            audit_findings=fcf_audit_findings,
        )

        # Economic Behavior Signals
        ebit_margins = []
        fcf_vals = []
        capex_vals = []
        da_vals = []
        revs = []

        for p in contract.annual_periods:
            r_val = p.metrics.get("revenue")
            if r_val and r_val.value:
                revs.append(r_val.value)
            op_m = p.derived_metrics.get("operating_margin")
            if op_m and op_m.value is not None:
                ebit_margins.append(op_m.value)
            fcf_m = p.derived_metrics.get("observed_levered_fcf")
            if fcf_m and fcf_m.value is not None:
                fcf_vals.append(fcf_m.value)
            c_val = p.metrics.get("capex")
            if c_val and c_val.value is not None:
                capex_vals.append(abs(c_val.value))
            d_val = p.metrics.get("depreciation_amortization")
            if d_val and d_val.value is not None:
                da_vals.append(d_val.value)

        margin_peak = max(ebit_margins) if ebit_margins else None
        margin_trough = min(ebit_margins) if ebit_margins else None
        margin_range = (margin_peak - margin_trough) if (margin_peak is not None and margin_trough is not None) else None
        margin_mean = (sum(ebit_margins) / len(ebit_margins)) if ebit_margins else None
        margin_std = None
        margin_cv = None
        if len(ebit_margins) > 1 and margin_mean is not None:
            variance = sum((m - margin_mean) ** 2 for m in ebit_margins) / (len(ebit_margins) - 1)
            margin_std = math.sqrt(variance)
            if abs(margin_mean) > 1e-6:
                margin_cv = margin_std / abs(margin_mean)

        capex_mean = (sum(capex_vals) / len(capex_vals)) if capex_vals else None
        da_mean = (sum(da_vals) / len(da_vals)) if da_vals else None
        capex_da_ratio = (capex_mean / da_mean) if (capex_mean and da_mean and da_mean > 0) else None

        rev_cagr = None
        if len(revs) >= 3 and revs[-1] > 0 and revs[0] > 0:
            n_years = len(revs) - 1
            rev_cagr = (revs[0] / revs[-1]) ** (1.0 / n_years) - 1.0

        signals_summary = [
            f"Observed {len(contract.annual_periods)} fiscal years ({contract.coverage.coverage_status}).",
            f"Operating margin through periods: mean={margin_mean*100:.2f}%, CV={margin_cv:.2f}, range={margin_range*100:.2f}%." if margin_mean is not None and margin_cv is not None else "Insufficient margin series.",
            f"Average CapEx / D&A ratio: {capex_da_ratio:.2f}x (growth investment indicator)." if capex_da_ratio is not None else "CapEx or D&A series partial.",
            "Descriptive signals only: definitive cyclicality classification and FCF normalization not executed in Phase 2A.",
        ]

        economic_signals = EconomicBehaviorSignals(
            ticker=ticker,
            cik=cik,
            run_id=upstream_run_id,
            data_cutoff=data_cutoff,
            status="DESCRIPTIVE_SIGNALS_ONLY",
            revenue_cagr_available_years=rev_cagr,
            margin_peak=margin_peak,
            margin_trough=margin_trough,
            margin_peak_trough_range=margin_range,
            margin_mean=margin_mean,
            margin_std=margin_std,
            margin_cv=margin_cv,
            fcf_min=min(fcf_vals) if fcf_vals else None,
            fcf_max=max(fcf_vals) if fcf_vals else None,
            capex_mean=capex_mean,
            da_mean=da_mean,
            capex_to_da_ratio_mean=capex_da_ratio,
            temporal_coverage_years=len(contract.annual_periods),
            signals_summary=signals_summary,
        )

        persisted_paths = {}
        if output_dir:
            run_ticker_dir = os.path.join(output_dir, upstream_run_id, ticker)
            os.makedirs(run_ticker_dir, exist_ok=True)

            audit_out_path = os.path.join(run_ticker_dir, "upstream_historical_contract_audit.json")
            fcf_audit_out_path = os.path.join(run_ticker_dir, "fcf_semantic_audit.json")
            signals_out_path = os.path.join(run_ticker_dir, "economic_behavior_signals.json")

            with open(audit_out_path, "w", encoding="utf-8") as f:
                f.write(json.dumps(contract_audit.model_dump(mode="json"), indent=2))
            with open(fcf_audit_out_path, "w", encoding="utf-8") as f:
                f.write(json.dumps(fcf_semantic_audit.model_dump(mode="json"), indent=2))
            with open(signals_out_path, "w", encoding="utf-8") as f:
                f.write(json.dumps(economic_signals.model_dump(mode="json"), indent=2))

            persisted_paths = {
                "upstream_historical_contract_audit": audit_out_path,
                "fcf_semantic_audit": fcf_audit_out_path,
                "economic_behavior_signals": signals_out_path,
            }

        return contract, contract_audit, fcf_semantic_audit, economic_signals, persisted_paths
