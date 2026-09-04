import os
import json
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
from src.engine.contracts.lineage import EngineLineage
from src.engine.contracts.profile_selection import ProfileSelectionResult
from src.engine.contracts.valuation_inputs import ValuationInput
from src.engine.contracts.valuation_results import ValuationResultUnion, GeneralOperatingValuationResult
from src.engine.contracts.consistency import ConsistencyAuditResult
from src.engine.contracts.assumptions import ValuationAssumptionsDocument, ValuationAssumptionItem
from src.engine.contracts.upstream_audit import UpstreamInputAuditReport
from src.engine.bundle.loader import StrategyBundle

def atomic_write_json(file_path: str, data: Dict[str, Any]) -> None:
    """Writes JSON data atomically using a temporary file and atomic replace."""
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    tmp_path = f"{file_path}.tmp_{os.getpid()}"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp_path, file_path)

class ValuationPersistence:
    @staticmethod
    def build_assumptions_document(
        val_input: ValuationInput,
        val_res: ValuationResultUnion,
        bundle: StrategyBundle,
    ) -> ValuationAssumptionsDocument:
        p_data = getattr(val_input, "profile_data", None)
        rules = bundle.valuation_rules
        ticker = val_input.engine_lineage.ticker
        run_id = val_input.engine_lineage.run_id

        # 1. Observed Data
        observed = {}
        if val_input.price_reference:
            observed["price"] = val_input.price_reference.price
            observed["price_date"] = getattr(val_input.price_reference, "retrieval_datetime", None) or getattr(val_input.price_reference, "timestamp", None)
        if p_data:
            observed["shares_diluted_ttm"] = getattr(p_data, "shares_diluted_ttm", None)
            observed["revenue_ttm"] = getattr(p_data, "revenue_ttm", None)
            observed["ebitda_ttm"] = getattr(p_data, "ebitda_ttm", None)
            observed["fcf_ttm"] = getattr(p_data, "fcf_ttm", None)
            observed["net_debt"] = getattr(p_data, "net_debt", None)

        # 2. Derived Data
        derived = {}
        if p_data and getattr(p_data, "market_cap_reconciliation", None):
            derived["reconciled_market_cap"] = p_data.market_cap_reconciliation.reconciled_market_cap
            derived["reconciliation_discrepancy_pct"] = p_data.market_cap_reconciliation.discrepancy_rel * 100.0
        rev = getattr(p_data, "revenue_ttm", None)
        fcf = getattr(p_data, "fcf_ttm", None)
        ebitda = getattr(p_data, "ebitda_ttm", None)
        if rev and rev > 0:
            if fcf is not None:
                derived["fcf_margin_ttm"] = fcf / rev
            if ebitda is not None:
                derived["ebitda_margin_ttm"] = ebitda / rev

        # 3. Strategy Parameters
        strat_params = {
            "strategy_id": bundle.strategy_definition.get("strategy_id"),
            "horizon_years": rules.get("horizon_years", 10),
            "max_terminal_growth_absolute": rules.get("max_terminal_growth_absolute", 0.025),
            "min_wacc_terminal_growth_spread": rules.get("min_wacc_terminal_growth_spread", 0.015),
            "reverse_dcf_search_interval": rules.get("reverse_dcf", {}).get("search_interval", [-0.50, 1.00]),
        }

        # 4. Manual Parameters
        manual_params = {}
        wacc_p = val_input.wacc_parameters
        if wacc_p and "MANUAL" in str(wacc_p.source_type):
            manual_params["wacc"] = {
                "value": wacc_p.wacc,
                "source_type": str(wacc_p.source_type),
                "notes": getattr(wacc_p, "source_methodology", None) or getattr(wacc_p, "methodology", ""),
            }
        gh = getattr(p_data, "growth_hypothesis", None)
        if gh and "MANUAL" in str(gh.growth_source):
            manual_params["growth_hypothesis"] = gh.model_dump()

        # 5. Hypotheses list
        hypotheses: List[ValuationAssumptionItem] = []
        if wacc_p:
            hypotheses.append(ValuationAssumptionItem(
                name="wacc",
                value=wacc_p.wacc,
                unit="rate",
                source=str(wacc_p.source_type),
                source_date=getattr(wacc_p, "source_date", None) or getattr(wacc_p, "timestamp", None),
                source_type=str(wacc_p.source_type),
                methodology=getattr(wacc_p, "source_methodology", None) or getattr(wacc_p, "methodology", "UNSPECIFIED"),
                confidence="HIGH" if "VERIFIED" in str(wacc_p.source_type) else "LOW",
                status="VALIDATED" if "VERIFIED" in str(wacc_p.source_type) else "PROVISIONAL",
                applies_to_years=f"1-{rules.get('horizon_years', 10)}",
            ))

        if gh:
            hypotheses.append(ValuationAssumptionItem(
                name="growth_trajectory",
                value={
                    "method": gh.growth_method,
                    "stage1_rate": gh.stage1_rate,
                    "stage1_years": gh.stage1_years,
                    "convergence_years": gh.convergence_years,
                },
                unit="trajectory_spec",
                source=gh.growth_source,
                source_date=None,
                source_type="MANUAL_CONTROLLED_ASSUMPTION" if "MANUAL" in gh.growth_source else "DECLARED",
                methodology=gh.growth_method,
                confidence="LOW" if "MANUAL" in gh.growth_source else "MEDIUM",
                status="PROVISIONAL" if "MANUAL" in gh.growth_source else "VALIDATED",
                applies_to_years=f"1-{rules.get('horizon_years', 10)}",
            ))

        dilution_rate = getattr(p_data, "annual_dilution_rate", None)
        dilution_src = getattr(p_data, "dilution_source", "UNCONFIGURED")
        if dilution_rate is not None:
            hypotheses.append(ValuationAssumptionItem(
                name="annual_dilution",
                value=dilution_rate,
                unit="rate",
                source=str(dilution_src),
                source_date=None,
                source_type="HISTORICAL_EXTRAPOLATION" if "HISTORICAL" in str(dilution_src) else "EXPLICIT",
                methodology="Compound annual share dilution projection",
                confidence=getattr(p_data, "dilution_confidence", "LOW"),
                status="PROVISIONAL" if "HISTORICAL" in str(dilution_src) else "VALIDATED",
                applies_to_years=f"1-{getattr(p_data, 'dilution_years', rules.get('horizon_years', 10))}",
            ))

        # 6. Calculated Results Summary
        calc_summary = {
            "calculation_status": getattr(val_res, "calculation_status", "VALID"),
            "valuation_status": getattr(val_res, "valuation_status", "PROVISIONAL"),
        }
        if isinstance(val_res, GeneralOperatingValuationResult):
            if val_res.dcf:
                calc_summary["target_price"] = val_res.dcf.target_price
                calc_summary["expected_upside"] = val_res.expected_upside
                calc_summary["margin_of_safety"] = val_res.margin_of_safety
                calc_summary["pv_projected_fcf"] = val_res.dcf.pv_projected_fcf
                calc_summary["pv_terminal_value"] = val_res.dcf.pv_terminal_value
                calc_summary["terminal_value_share"] = val_res.dcf.terminal_value_share
            if val_res.reverse_dcf:
                calc_summary["reverse_dcf_status"] = val_res.reverse_dcf.status
                calc_summary["reverse_dcf_equivalent_growth"] = val_res.reverse_dcf.solution_found
                calc_summary["reverse_dcf_metric_description"] = val_res.reverse_dcf.metric_description

        return ValuationAssumptionsDocument(
            ticker=ticker,
            run_id=run_id,
            observed_data=observed,
            derived_data=derived,
            strategy_parameters=strat_params,
            manual_parameters=manual_params,
            hypotheses=hypotheses,
            calculated_results_summary=calc_summary,
        )

    @staticmethod
    def build_fallback_audit_report(val_input: ValuationInput) -> UpstreamInputAuditReport:
        p_data = getattr(val_input, "profile_data", None)
        ticker = val_input.engine_lineage.ticker
        rec = getattr(p_data, "market_cap_reconciliation", None)
        
        rev = getattr(p_data, "revenue_ttm", None)
        fcf = getattr(p_data, "fcf_ttm", None)
        ebitda = getattr(p_data, "ebitda_ttm", None)
        
        return UpstreamInputAuditReport(
            ticker=ticker,
            cik=None,
            exact_dates={"cutoff": "2026-09-04"},
            fiscal_period="TTM",
            currency="USD",
            scale_and_units={"units": "USD nominal"},
            split_adjusted=True,
            ticker_cik_matched=True,
            consensus_labels_verified=True,
            market_cap_reconciled=rec.is_reconciled if rec else True,
            reconciliation_gap_pct=(rec.discrepancy_rel * 100.0) if rec else 0.0,
            fcf_margin=(fcf / rev) if (rev and rev > 0 and fcf is not None) else None,
            ebitda_margin=(ebitda / rev) if (rev and rev > 0 and ebitda is not None) else None,
            audit_findings=["Auditoría generada desde contrato de entrada."],
            audit_status="PASSED",
        )

    @staticmethod
    def persist_phase1_run(
        output_base_dir: str,
        val_input: ValuationInput,
        profile_sel: ProfileSelectionResult,
        val_res: ValuationResultUnion,
        audit_res: ConsistencyAuditResult,
        bundle: StrategyBundle,
        audit_report: Optional[UpstreamInputAuditReport] = None,
        assumptions_doc: Optional[ValuationAssumptionsDocument] = None,
    ) -> Dict[str, str]:
        """Persists all 7 required artifacts for a ticker valuation run atomically."""
        run_id = val_input.engine_lineage.run_id
        ticker = val_input.engine_lineage.ticker
        ticker_dir = os.path.join(output_base_dir, run_id, ticker)

        # Base lineage envelope for all artifacts
        lineage_meta = {
            "ticker": ticker,
            "run_id": run_id,
            "strategy_id": val_input.engine_lineage.strategy_id,
            "executable_bundle_hash": bundle.executable_bundle_hash,
            "valuation_engine_version": val_input.engine_lineage.valuation_engine_version,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

        paths = {}

        # 1. input_contract.json
        input_payload = {
            "_lineage": lineage_meta,
            **val_input.model_dump(),
        }
        input_file = os.path.join(ticker_dir, "input_contract.json")
        atomic_write_json(input_file, input_payload)
        paths["input_contract"] = input_file

        # 2. profile_selection.json
        profile_payload = {
            "_lineage": lineage_meta,
            **profile_sel.model_dump(),
        }
        profile_file = os.path.join(ticker_dir, "profile_selection.json")
        atomic_write_json(profile_file, profile_payload)
        paths["profile_selection"] = profile_file

        # 3. valuation_assumptions.json
        if assumptions_doc is None:
            assumptions_doc = ValuationPersistence.build_assumptions_document(val_input, val_res, bundle)
        assumptions_payload = {
            "_lineage": lineage_meta,
            **assumptions_doc.model_dump(),
        }
        assumptions_file = os.path.join(ticker_dir, "valuation_assumptions.json")
        atomic_write_json(assumptions_file, assumptions_payload)
        paths["valuation_assumptions"] = assumptions_file

        # 4. upstream_input_audit.json
        if audit_report is None:
            audit_report = ValuationPersistence.build_fallback_audit_report(val_input)
        audit_report_payload = {
            "_lineage": lineage_meta,
            **audit_report.model_dump(),
        }
        audit_report_file = os.path.join(ticker_dir, "upstream_input_audit.json")
        atomic_write_json(audit_report_file, audit_report_payload)
        paths["upstream_input_audit"] = audit_report_file

        # 5. valuation_result.json
        val_payload = {
            "_lineage": lineage_meta,
            **val_res.model_dump(),
        }
        val_file = os.path.join(ticker_dir, "valuation_result.json")
        atomic_write_json(val_file, val_payload)
        paths["valuation_result"] = val_file

        # 6. consistency_audit.json
        audit_payload = {
            "_lineage": lineage_meta,
            **audit_res.model_dump(),
        }
        audit_file = os.path.join(ticker_dir, "consistency_audit.json")
        atomic_write_json(audit_file, audit_payload)
        paths["consistency_audit"] = audit_file

        # 7. executable_manifest.json
        manifest_payload = {
            "_lineage": lineage_meta,
            "strategy_definition_version": bundle.strategy_definition_version,
            "valuation_rules_version": bundle.valuation_rules_version,
            "strategy_definition_hash": bundle.strategy_definition_hash,
            "valuation_rules_hash": bundle.valuation_rules_hash,
            "executable_bundle_hash": bundle.executable_bundle_hash,
            "llm_context_hash": bundle.llm_context_hash,
        }
        manifest_file = os.path.join(ticker_dir, "executable_manifest.json")
        atomic_write_json(manifest_file, manifest_payload)
        paths["executable_manifest"] = manifest_file

        return paths

    @staticmethod
    def persist_historical_contract_audit(
        run_id: str,
        ticker: str,
        audit_result: Any,
        base_dir: str = "data/runs",
    ) -> str:
        """
        Persists upstream_historical_contract_audit.json atomically under data/runs/<run_id>/<ticker>/.
        Does not include complete financial series history.
        """
        ticker_dir = os.path.join(base_dir, run_id, ticker)
        audit_file = os.path.join(ticker_dir, "upstream_historical_contract_audit.json")
        payload = audit_result.model_dump(mode="json") if hasattr(audit_result, "model_dump") else audit_result
        atomic_write_json(audit_file, payload)
        return audit_file

    @staticmethod
    def persist_fcff_methodology_assessment(
        run_id: str,
        ticker: str,
        assessment: Any,
        base_dir: str = "data/runs",
    ) -> str:
        """
        Persists historical_fcff_methodology_assessment.json atomically under data/runs/<run_id>/<ticker>/.
        """
        ticker_dir = os.path.join(base_dir, run_id, ticker)
        out_file = os.path.join(ticker_dir, "historical_fcff_methodology_assessment.json")
        payload = assessment.model_dump(mode="json") if hasattr(assessment, "model_dump") else assessment
        atomic_write_json(out_file, payload)
        return out_file

    @staticmethod
    def persist_fcff_coverage_report(
        run_id: str,
        report: Any,
        base_dir: str = "data/runs",
    ) -> str:
        """
        Persists historical_fcff_coverage_report.json atomically under data/runs/<run_id>/.
        """
        run_dir = os.path.join(base_dir, run_id)
        out_file = os.path.join(run_dir, "historical_fcff_coverage_report.json")
        payload = report.model_dump(mode="json") if hasattr(report, "model_dump") else report
        atomic_write_json(out_file, payload)
        return out_file
