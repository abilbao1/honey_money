import os
import json
import hashlib
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple

DEPRECATED_LEGACY_EXPORTER = True
IS_PRODUCTIVE_RUNTIME_EXPORTER = False
CANONICAL_EXPORTER = "src.stage1.historical_exporter.HistoricalExporter"

from src.stage1.historical.models import (
    HistoricalFinancialSeriesContract, HistoricalSeriesAudit,
    FiscalYearData, CoverageStatus, MetricAvailabilityState
)
from src.stage1.historical.extractor import HistoricalSeriesExtractor
from src.stage1.historical.derivations import derive_annual_metrics
from src.stage1.historical.fcff_auditor import audit_cash_flow_components
from src.stage1.historical.concept_catalog import CATALOG

def compute_content_hash(data_dict: Dict[str, Any]) -> str:
    """
    Computes a deterministic SHA-256 hash of a dictionary,
    strictly excluding 'artifact_content_hash' from the hashed payload.
    """
    clean_dict = {k: v for k, v in data_dict.items() if k != "artifact_content_hash"}
    json_bytes = json.dumps(clean_dict, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(json_bytes).hexdigest()

def verify_contract_hash(contract_dict: Dict[str, Any]) -> bool:
    """
    Validates that a contract's stored artifact_content_hash matches the SHA-256
    computed when excluding the artifact_content_hash field itself.
    """
    stored = contract_dict.get("artifact_content_hash", "")
    if not stored:
        return False
    recalculated = compute_content_hash(contract_dict)
    return stored == recalculated

class HistoricalSeriesExporter:
    CONTRACT_VERSION = "1.0.0"
    EXTRACTOR_VERSION = "1.0.0"
    METRICS_ENGINE_VERSION = "1.0.0"
    DEPRECATED_LEGACY_EXPORTER = True
    IS_PRODUCTIVE_RUNTIME_EXPORTER = False
    CANONICAL_EXPORTER = "src.stage1.historical_exporter.HistoricalExporter"

    def __init__(self, output_dir: str = "outputs/historical", allow_deprecated_legacy: bool = True):
        warnings.warn(
            "HistoricalSeriesExporter is deprecated and out of productive runtime. "
            "Use src.stage1.historical_exporter.HistoricalExporter instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        if not allow_deprecated_legacy:
            raise RuntimeError(
                "HistoricalSeriesExporter is deprecated and out of productive runtime. "
                "Use src.stage1.historical_exporter.HistoricalExporter (Canonical v1.5.0) instead."
            )
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def process_and_export(
        self,
        ticker: str,
        cik: str,
        raw_facts_data: Dict[str, Any],
        upstream_run_id: str,
        data_cutoff: str = ""
    ) -> Tuple[HistoricalFinancialSeriesContract, HistoricalSeriesAudit]:
        """
        Executes the complete pipeline for a single company:
        1. Extraction with cutoff, per-metric lineage, restatement tracking, and composition rules.
        2. Upstream derivations (with LEVERED_CASH_FLOW_PROXY label and overlap protection).
        3. Neutral cash flow component coverage audit.
        4. Packaging into HistoricalFinancialSeriesContract v1.0.0.
        5. Artifact content hash calculation and disk persistence.
        """
        if not data_cutoff:
            data_cutoff = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        extractor = HistoricalSeriesExtractor(data_cutoff=data_cutoff)
        selected_by_year, audit, year_metadata = extractor.extract(ticker, cik, raw_facts_data)

        # Permitted Upstream Derivations
        derived_by_year = derive_annual_metrics(selected_by_year)

        # Assemble FiscalYearData with per-metric lineage
        years_payload: Dict[str, Any] = {}
        sorted_fys = sorted(selected_by_year.keys())

        for fy in sorted_fys:
            p_quality, is_comp, start_d, end_d, days = year_metadata[fy]
            obs_map = selected_by_year[fy]
            der_map = derived_by_year.get(fy, {})
            cf_coverage = audit_cash_flow_components(fy, obs_map)

            # Serialize observations ensuring every metric has full lineage
            obs_dict_serialized: Dict[str, Any] = {}
            for m_id, o in obs_map.items():
                obs_dict_serialized[m_id] = o.to_dict()

            der_dict_serialized: Dict[str, Any] = {}
            for m_id, d in der_map.items():
                der_dict_serialized[m_id] = d.to_dict()

            fy_data = FiscalYearData(
                fiscal_year=fy,
                period_quality=p_quality.value,
                period_start=start_d,
                period_end=end_d,
                period_length_days=days,
                is_comparable=is_comp,
                observations=obs_dict_serialized,
                derived_metrics=der_dict_serialized,
                cash_flow_component_coverage=cf_coverage.to_dict()
            )
            years_payload[str(fy)] = fy_data.to_dict()

        # Compute metric coverage summary across all years
        coverage_summary: Dict[str, str] = {}
        all_metric_ids = list(CATALOG.keys())
        for m_id in all_metric_ids:
            years_with_obs = sum(1 for fy in sorted_fys if m_id in selected_by_year[fy] and selected_by_year[fy][m_id].value is not None)
            total_years = len(sorted_fys)
            if total_years == 0:
                coverage_summary[m_id] = CoverageStatus.NOT_AVAILABLE.value
            elif years_with_obs == total_years:
                coverage_summary[m_id] = CoverageStatus.AVAILABLE_AND_RELIABLE.value
            elif years_with_obs > 0:
                coverage_summary[m_id] = CoverageStatus.PARTIALLY_AVAILABLE.value
            else:
                coverage_summary[m_id] = CoverageStatus.NOT_AVAILABLE.value

        # Source dataset hash
        raw_bytes = json.dumps(raw_facts_data, sort_keys=True, default=str).encode("utf-8")
        src_hash = hashlib.sha256(raw_bytes).hexdigest()

        contract = HistoricalFinancialSeriesContract(
            ticker=ticker,
            cik=cik,
            upstream_run_id=upstream_run_id,
            contract_version=self.CONTRACT_VERSION,
            source_dataset_hash=src_hash,
            artifact_content_hash="",
            extractor_version=self.EXTRACTOR_VERSION,
            metrics_engine_version=self.METRICS_ENGINE_VERSION,
            data_cutoff=data_cutoff,
            generated_at=datetime.now(timezone.utc).isoformat(),
            years=years_payload,
            coverage_summary=coverage_summary
        )

        # Compute deterministic content hash (excluding artifact_content_hash itself)
        contract_dict = contract.to_dict()
        content_hash = compute_content_hash(contract_dict)
        contract.artifact_content_hash = content_hash
        contract_dict["artifact_content_hash"] = content_hash

        # Persist to disk
        company_dir = self.output_dir / upstream_run_id / ticker
        company_dir.mkdir(parents=True, exist_ok=True)

        series_path = company_dir / "historical_financial_series.json"
        with open(series_path, "w", encoding="utf-8") as f:
            json.dump(contract_dict, f, indent=2, ensure_ascii=False)

        audit_dict = audit.__dict__
        audit_path = company_dir / "historical_series_audit.json"
        with open(audit_path, "w", encoding="utf-8") as f:
            json.dump(audit_dict, f, indent=2, ensure_ascii=False)

        return contract, audit

    def generate_aggregated_coverage_report(
        self,
        upstream_run_id: str,
        contracts: List[HistoricalFinancialSeriesContract],
        audits: List[HistoricalSeriesAudit]
    ) -> Dict[str, Any]:
        """
        Generates and exports the comprehensive aggregated coverage report across all evaluated companies:
        outputs/historical/{upstream_run_id}/historical_coverage_report.json
        
        Guarantees the invariant:
        total_periods_comparable + total_periods_excluded == total_periods_assessed
        """
        evaluated_tickers = [c.ticker for c in contracts]
        all_metrics = list(CATALOG.keys())

        # Company-level coverage & period accounting
        coverage_by_company: Dict[str, Dict[str, Any]] = {}
        total_periods_assessed = 0
        total_periods_comparable = 0
        total_periods_excluded = 0
        comparable_periods_per_company: List[int] = []

        for c in contracts:
            c_assessed = len(c.years)
            c_comp = 0
            c_excl = 0
            excl_years = []
            years_list = sorted(int(fy) for fy in c.years.keys())

            for fy_str, fy_dict in c.years.items():
                if fy_dict.get("is_comparable", True):
                    c_comp += 1
                else:
                    c_excl += 1
                    excl_years.append(int(fy_str))

            total_periods_assessed += c_assessed
            total_periods_comparable += c_comp
            total_periods_excluded += c_excl
            comparable_periods_per_company.append(c_comp)

            coverage_by_company[c.ticker] = {
                "cik": c.cik,
                "total_periods_assessed": c_assessed,
                "comparable_periods_count": c_comp,
                "excluded_periods_count": c_excl,
                "excluded_periods": excl_years,
                "years_range": f"{years_list[0]}-{years_list[-1]}" if years_list else ""
            }

        # Verify invariant
        assert total_periods_comparable + total_periods_excluded == total_periods_assessed, \
            f"Invariant broken: comparable ({total_periods_comparable}) + excluded ({total_periods_excluded}) != assessed ({total_periods_assessed})"

        minimum_common_periods = min(comparable_periods_per_company) if comparable_periods_per_company else 0

        # Metric-level coverage accounting across all comparable periods
        coverage_by_metric: Dict[str, Dict[str, Any]] = {}
        family_aggregates: Dict[str, Dict[str, Any]] = {}

        for m_id in all_metrics:
            concept = CATALOG[m_id]
            family = concept.family

            years_reported = 0
            years_zero = 0
            years_not_reported = 0
            years_not_applicable = total_periods_excluded
            years_unresolved = 0
            companies_with_reported = 0
            tags_used: Dict[str, int] = {}

            for c in contracts:
                co_has_rep = False
                for fy_str, fy_dict in c.years.items():
                    if not fy_dict.get("is_comparable", True):
                        continue  # Counted in years_not_applicable

                    obs = fy_dict.get("observations", {}).get(m_id)
                    if obs and obs.get("value") is not None:
                        val = obs.get("value")
                        tag = obs.get("source_tag") or obs.get("source_concept") or "Unknown"
                        tags_used[tag] = tags_used.get(tag, 0) + 1
                        if val == 0.0:
                            years_zero += 1
                        else:
                            years_reported += 1
                            co_has_rep = True
                    else:
                        years_not_reported += 1

                if co_has_rep:
                    companies_with_reported += 1

            cov_pct = round(((years_reported + years_zero) / total_periods_comparable * 100.0), 2) if total_periods_comparable > 0 else 0.0

            if cov_pct >= 95.0:
                classification = CoverageStatus.AVAILABLE_AND_RELIABLE.value
            elif cov_pct >= 60.0:
                classification = CoverageStatus.PARTIALLY_AVAILABLE.value
            elif cov_pct > 0.0:
                classification = CoverageStatus.AVAILABLE_WITH_WARNINGS.value
            else:
                classification = CoverageStatus.NOT_AVAILABLE.value

            metric_entry = {
                "family": family,
                "classification": classification,
                "is_sporadic": concept.is_sporadic,
                "companies_with_reported_value": companies_with_reported,
                "total_companies": len(contracts),
                "years_reported_value_count": years_reported,
                "years_explicit_zero_count": years_zero,
                "years_not_reported_count": years_not_reported,
                "years_not_applicable_count": years_not_applicable,
                "years_unresolved_count": years_unresolved,
                "coverage_pct": cov_pct,
                "tags_used": tags_used
            }
            coverage_by_metric[m_id] = metric_entry

            # Aggregate into family
            fam_data = family_aggregates.setdefault(family, {
                "metric_count": 0,
                "total_reported_observations": 0,
                "total_explicit_zeros": 0,
                "coverage_pct_sum": 0.0
            })
            fam_data["metric_count"] += 1
            fam_data["total_reported_observations"] += years_reported
            fam_data["total_explicit_zeros"] += years_zero
            fam_data["coverage_pct_sum"] += cov_pct

        # Finalize coverage_by_metric_family
        coverage_by_metric_family: Dict[str, Any] = {}
        for fam, fdata in family_aggregates.items():
            count = fdata["metric_count"]
            coverage_by_metric_family[fam] = {
                "metric_count": count,
                "mean_coverage_pct": round(fdata["coverage_pct_sum"] / count, 2) if count > 0 else 0.0,
                "total_reported_observations": fdata["total_reported_observations"],
                "total_explicit_zeros": fdata["total_explicit_zeros"]
            }

        total_restatements = sum(len(a.restatements_detected) for a in audits)
        total_period_anomalies = sum(len(a.period_anomalies) for a in audits)

        report = {
            "upstream_run_id": upstream_run_id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "contract_version": self.CONTRACT_VERSION,
            "companies_evaluated_count": len(contracts),
            "companies_evaluated": evaluated_tickers,
            "total_periods_assessed": total_periods_assessed,
            "total_periods_comparable": total_periods_comparable,
            "total_periods_excluded": total_periods_excluded,
            "minimum_common_periods": minimum_common_periods,
            "coverage_by_company": coverage_by_company,
            "coverage_by_metric": coverage_by_metric,
            "coverage_by_metric_family": coverage_by_metric_family,
            "restatements_detected_total": total_restatements,
            "period_anomalies_total": total_period_anomalies
        }

        # Export coverage report
        report_path = self.output_dir / upstream_run_id / "historical_coverage_report.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)

        return report
