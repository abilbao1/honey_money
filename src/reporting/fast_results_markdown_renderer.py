# -*- coding: utf-8 -*-
"""Deterministic Fast Results Markdown Renderer.

Transforms canonical FAST JSON evaluation outputs into human-readable Markdown reports.
Strictly adheres to governance constraints:
- Zero LLM usage (100% deterministic Jinja2 templates with StrictUndefined).
- Zero economic recalculation.
- Zero gate inferences.
- Isolation: reads only from run directory.
- Fixed primary sort by canonical_ticker ASC, secondary by CIK ASC.
- Strict distinction between null ("No calculado") and absent ("Campo no incluido...").
"""

import os
import json
import hashlib
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

import jinja2

from src.reporting.fast_result_contract_validator import (
    FastResultContractValidator,
    ContractValidationResult,
)

MODULE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(MODULE_DIR, "templates")
DICTIONARY_PATH = os.path.join(MODULE_DIR, "status_display_dictionary.json")


def compute_string_sha256(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class FastResultsMarkdownRenderer:
    """Renders deterministic Markdown reports for FAST runs."""

    def __init__(self, templates_dir: Optional[str] = None, dictionary_path: Optional[str] = None):
        self.templates_dir = templates_dir or TEMPLATES_DIR
        self.dictionary_path = dictionary_path or DICTIONARY_PATH

        # Load status display dictionary
        with open(self.dictionary_path, "r", encoding="utf-8") as f:
            self.status_display = json.load(f)

        # Set up strict Jinja2 environment
        self.env = jinja2.Environment(
            loader=jinja2.FileSystemLoader(self.templates_dir),
            undefined=jinja2.StrictUndefined,
            autoescape=False,
            trim_blocks=True,
            lstrip_blocks=True,
        )

        self.scored_template = self.env.get_template("scored_entity_template.md.j2")
        self.blocked_template = self.env.get_template("blocked_entity_template.md.j2")
        self.summary_template = self.env.get_template("run_summary_template.md.j2")

    def _format_status_label(self, status: Optional[str], reason: Optional[str] = None) -> str:
        """Applies STATUS_DISPLAY_DICTIONARY_V1 formatting rules."""
        if not status:
            return self.status_display["labels"]["null_value"]

        # Rule for NOT_APPLICABLE
        if status == "NOT_APPLICABLE":
            if reason == "CERTIFIED_DEBT_FREE":
                return self.status_display["rule_not_applicable_certified_debt_free"]["display_text"]
            elif reason:
                return f"{self.status_display['default_not_applicable_prefix']} ({reason})"
            return self.status_display["default_not_applicable_prefix"]

        return self.status_display["statuses"].get(status, status)

    def _format_gate_field(self, record: Dict[str, Any], key: str) -> str:
        """Formats gate fields preserving absent vs null distinction."""
        if key not in record:
            return self.status_display["labels"]["missing_gate_details"]
        val = record[key]
        if val is None:
            return self.status_display["labels"]["null_value"]
        if isinstance(val, list):
            return ", ".join(val) if val else "Ninguna"
        return self.status_display["statuses"].get(val, str(val))

    def _format_denominator_field(self, record: Dict[str, Any], key: str) -> str:
        """Formats denominator fields preserving absent vs null distinction."""
        if key not in record:
            return self.status_display["labels"]["absent_field"]
        val = record[key]
        if val is None:
            return self.status_display["labels"]["null_value"]
        return f"{val:.4f}"

    def render_entity_report(
        self,
        record: Dict[str, Any],
        validation_result: ContractValidationResult,
    ) -> str:
        """Renders individual entity report using either scored or blocked template."""
        res_status = record.get("result_status", "")
        is_scored = (res_status == "SCORED")

        # Format gate fields
        prof_app_fmt = self._format_gate_field(record, "profile_applicability_status")
        distress_fmt = self._format_gate_field(record, "distress_status")
        final_gate_fmt = self._format_gate_field(record, "final_gate_status")
        authority_fmt = self._format_gate_field(record, "final_status_authority")
        sec_statuses_fmt = self._format_gate_field(record, "secondary_statuses")

        # Basic identification
        context = {
            "status_display": self.status_display,
            "report_profile": validation_result.report_profile,
            "cik": record.get("cik", "0000000000"),
            "canonical_ticker": record.get("canonical_ticker", "UNKNOWN"),
            "legal_entity_name": str(record.get("legal_entity_name", "Unknown Entity")).replace("\n", " ").replace("\r", " "),
            "run_id": record.get("run_id") or validation_result.run_id,
            "data_cutoff": record.get("data_cutoff") or validation_result.data_cutoff,
            "strategy_id": record.get("strategy_id", "mid-large"),
            "strategy_version": record.get("strategy_version", "1.0.0"),
            "strategy_hash": record.get("strategy_hash", "UNKNOWN_STRATEGY_HASH"),
            "universe_hash": record.get("universe_hash", "UNKNOWN_UNIVERSE_HASH"),
            "preliminary_output_hash": record.get("preliminary_output_hash", "UNKNOWN_PRELIM_HASH"),
            "policy_version": validation_result.policy_version,
            "policy_payload_hash": validation_result.policy_hash,
            "runtime_bundle_hash": record.get("runtime_bundle_hash") or validation_result.runtime_bundle_hash or "Campo no incluido en el artefacto histórico de la corrida",
            "weight_set": record.get("weight_set", "B1"),
            "adapter_version": record.get("adapter_version", "1.0.0"),
            "calculated_at": record.get("calculated_at", "Fecha no registrada en el artefacto"),
            "policy_verdict": validation_result.policy_verdict,
            "source_policy_version": validation_result.source_policy_version,
            "result_status": res_status,
            "fast_result_status": record.get("fast_result_status", "UNKNOWN"),
            "coverage_tier": record.get("coverage_tier", "UNKNOWN"),
            "internal_coverage_band": record.get("internal_coverage_band", "T_LOW"),
            "score_route": record.get("score_route", "BLOCKED"),
            "production_route": record.get("production_route", "BLOCKED"),
            "routing_eligibility_reason": str(record.get("routing_eligibility_reason", "Sin especificar")).replace("\n", " ").replace("\r", " "),
            "blocking_reason": str(record.get("blocking_reason", "Entidad bloqueada")).replace("\n", " ").replace("\r", " "),
            "warning_summary": str(record.get("warning_summary", "Ninguna")).replace("\n", " ").replace("\r", " "),
            "input_bundle_hash": record.get("input_bundle_hash", "N/A"),
            "output_payload_hash": record.get("output_payload_hash", "N/A"),
            "profile_applicability_status_fmt": prof_app_fmt,
            "distress_status_fmt": distress_fmt,
            "final_gate_status_fmt": final_gate_fmt,
            "final_status_authority_fmt": authority_fmt,
            "secondary_statuses_fmt": sec_statuses_fmt,
            "reporting_profile": record.get("reporting_profile") or "DOMESTIC_SEC_FILER",
            "accounting_taxonomy": record.get("accounting_taxonomy") or "US_GAAP",
            "reporting_currency": record.get("reporting_currency") or "USD",
        }

        if is_scored:
            score_prim = record.get("score_primary")
            score_sens = record.get("score_sensitivity")
            val_cov = record.get("validated_coverage")
            act_cov = record.get("activation_eligible_coverage")

            context["score_primary_fmt"] = f"{score_prim:.2f}" if score_prim is not None else "No calculado"
            context["score_sensitivity_fmt"] = f"{score_sens:.2f}" if score_sens is not None else "No calculado"
            context["validated_coverage_fmt"] = f"{val_cov:.2%}" if val_cov is not None else "No calculado"
            context["activation_eligible_coverage_fmt"] = f"{act_cov:.2%}" if act_cov is not None else "No calculado"

            # Parse detailed_evaluation for dimension and component tables
            det = record.get("detailed_evaluation", {})
            dims_data = det.get("dimensions", {})

            dimensions_table = []
            components_table = []

            for dim_key, dim_val in dims_data.items():
                raw_s = dim_val.get("raw_dimension_score")
                w_s = dim_val.get("weighted_score")
                if w_s is None:
                    w_s = dim_val.get("dimension_weighted_score")
                w = dim_val.get("dimension_weight")
                if w is None:
                    w = dim_val.get("weight")
                status = dim_val.get("status", "VALID")

                dimensions_table.append({
                    "name": dim_key,
                    "raw_score_fmt": f"{raw_s:.2f}" if raw_s is not None else "No calculado",
                    "weight_fmt": f"{w:.2%}" if w is not None else "0.00%",
                    "weighted_score_fmt": f"{w_s:.2f}" if w_s is not None else "0.00",
                    "status_label": self._format_status_label(status),
                })

                # Components
                metrics = dim_val.get("metrics", {})
                for m_key, m_val in metrics.items():
                    m_stat = m_val.get("component_status") or m_val.get("status") or "VALID"
                    m_reason = m_val.get("component_status_reason")
                    obs_val = m_val.get("observed_value")
                    if obs_val is None:
                        obs_val = m_val.get("input_value")
                    c_score = m_val.get("component_score")
                    c_weight = m_val.get("overall_weight")
                    if c_weight is None:
                        c_weight = m_val.get("weight")
                    c_contrib = m_val.get("weighted_contribution")

                    if obs_val is None:
                        obs_val_fmt = "No observado"
                    elif isinstance(obs_val, (int, float)):
                        obs_val_fmt = f"{obs_val:.4f}"
                    elif isinstance(obs_val, dict):
                        primary_keys = [
                            "median_roic",
                            "interest_coverage",
                            "incremental_cash_conversion",
                            "diluted_share_cagr",
                            "audit_opinion",
                            "loss_frequency",
                            "concentration_status",
                        ]
                        found = None
                        for pk in primary_keys:
                            if pk in obs_val and obs_val[pk] is not None:
                                found = obs_val[pk]
                                break
                        if found is not None:
                            if isinstance(found, (int, float)):
                                obs_val_fmt = f"{found:.4f}"
                            else:
                                obs_val_fmt = str(found)
                        else:
                            obs_val_fmt = "Multivariante"
                    else:
                        obs_val_fmt = str(obs_val)

                    # Determine score formatting according to profile (Req 7)
                    if m_stat == "NOT_APPLICABLE":
                        if validation_result.report_profile == "FAST_2_1_1_REPORT_PROFILE" or c_score is None:
                            score_fmt = "No calculado"
                        else:
                            score_fmt = f"{c_score:.2f}"
                    elif c_score is None:
                        score_fmt = "No calculado"
                    else:
                        score_fmt = f"{c_score:.2f}"

                    # Detail shown separately from status (Req 6: distinct JSON paths, zero collapsing)
                    status_lbl = self.status_display["statuses"].get(m_stat, str(m_stat) if m_stat else self.status_display["labels"]["null_value"])
                    if not m_reason or m_reason in ["-", "Normal", "NORMAL", m_stat, status_lbl]:
                        detail_label = "-"
                    else:
                        detail_label = str(m_reason).replace("\n", " ").replace("\r", " ").strip()

                    components_table.append({
                        "dimension_name": dim_key,
                        "metric_id": m_key,
                        "observed_value_fmt": obs_val_fmt,
                        "score_fmt": score_fmt,
                        "weight_fmt": f"{c_weight:.2%}" if c_weight is not None else "0.00%",
                        "contribution_fmt": f"{c_contrib:.4f}" if c_contrib is not None else "0.0000",
                        "status_label": status_lbl,
                        "detail_label": detail_label,
                    })

            context["dimensions_table"] = dimensions_table
            context["components_table"] = components_table

            # Denominators
            context["val_cov_num_fmt"] = f"{val_cov:.4f}" if val_cov is not None else "No calculado"
            context["act_cov_num_fmt"] = f"{act_cov:.4f}" if act_cov is not None else "No calculado"
            context["applicable_data_denom_fmt"] = self._format_denominator_field(record, "applicable_data_denominator")
            context["activation_eligible_denom_fmt"] = self._format_denominator_field(record, "activation_eligible_denominator")
            context["policy_maturity_denom_fmt"] = self._format_denominator_field(record, "policy_maturity_denominator")

            if "applicable_data_denominator" in record and record["applicable_data_denominator"] is not None:
                context["policy_maturity_cov_fmt"] = f"{record['applicable_data_denominator']:.2%}"
            else:
                context["policy_maturity_cov_fmt"] = "Campo no incluido en el resultado FAST"

            # Warnings
            warns = record.get("warnings", "[]")
            if isinstance(warns, str):
                try:
                    warns_list = json.loads(warns)
                except Exception:
                    warns_list = [warns] if warns else []
            elif isinstance(warns, list):
                warns_list = warns
            else:
                warns_list = []

            context["warnings_list"] = warns_list
            context["warning_summary_fmt"] = record.get("warning_summary") or "Sin advertencias registradas"

            rendered = self.scored_template.render(context)
        else:
            rendered = self.blocked_template.render(context)

        if context.get("reporting_profile") == "FOREIGN_PRIVATE_ISSUER":
            fpi_meta_rows = (
                f"\n| **Perfil de Emisor** | `{context['reporting_profile']}` |"
                f"\n| **Taxonomía Contable** | `{context['accounting_taxonomy']}` |"
                f"\n| **Moneda de Reporte** | `{context['reporting_currency']}` |"
            )
            target = f"| **Conjunto de Ponderación** | `{context['weight_set']}` |"
            if target in rendered:
                rendered = rendered.replace(target, target + fpi_meta_rows, 1)

        return rendered

    def render_run_summary(
        self,
        validation_result: ContractValidationResult,
    ) -> str:
        """Renders run summary strictly sorted by canonical_ticker ASC, CIK ASC."""
        scores_records = validation_result.scores_data

        # Strict sort: primary canonical_ticker ASC, secondary CIK ASC. Empty tickers at end.
        def _sort_key(r: Dict[str, Any]):
            ticker = r.get("canonical_ticker") or ""
            cik = r.get("cik") or ""
            return (0 if ticker else 1, ticker, cik)

        sorted_records = sorted(scores_records, key=_sort_key)

        consolidated_table = []
        tier_counts = {"HIGH": 0, "LIMITED": 0, "INSUFFICIENT": 0, "BLOCKED": 0}
        route_counts = {"ROUTED_TO_DEEP_RESEARCH": 0, "NOT_ROUTED": 0, "BLOCKED": 0}
        blocked_entities = []

        total_cand = len(sorted_records)
        scored_cand = 0
        blocked_cand = 0

        for r in sorted_records:
            res_status = r.get("result_status", "")
            cov_tier = r.get("coverage_tier", "INSUFFICIENT")
            prod_route = r.get("production_route", "BLOCKED")

            if res_status == "SCORED":
                scored_cand += 1
                tier_counts[cov_tier] = tier_counts.get(cov_tier, 0) + 1
                route_counts[prod_route] = route_counts.get(prod_route, 0) + 1

                score_prim = r.get("score_primary")
                val_cov = r.get("validated_coverage")
                act_cov = r.get("activation_eligible_coverage")

                consolidated_table.append({
                    "ticker": r.get("canonical_ticker", "UNKNOWN"),
                    "cik": r.get("cik", "0000000000"),
                    "legal_name": r.get("legal_entity_name", "Unknown"),
                    "score_fmt": f"{score_prim:.2f}" if score_prim is not None else "No calculado",
                    "val_cov_fmt": f"{val_cov:.2%}" if val_cov is not None else "No calculado",
                    "act_cov_fmt": f"{act_cov:.2%}" if act_cov is not None else "No calculado",
                    "coverage_tier": cov_tier,
                    "result_status_label": self.status_display["statuses"].get(res_status, res_status),
                    "production_route": prod_route,
                })
            else:
                blocked_cand += 1
                tier_counts["BLOCKED"] = tier_counts.get("BLOCKED", 0) + 1
                route_counts["BLOCKED"] = route_counts.get("BLOCKED", 0) + 1

                consolidated_table.append({
                    "ticker": r.get("canonical_ticker", "UNKNOWN"),
                    "cik": r.get("cik", "0000000000"),
                    "legal_name": r.get("legal_entity_name", "Unknown"),
                    "score_fmt": "*Bloqueado*",
                    "val_cov_fmt": "0.00%",
                    "act_cov_fmt": "0.00%",
                    "coverage_tier": "BLOCKED",
                    "result_status_label": self.status_display["statuses"].get(res_status, res_status),
                    "production_route": "BLOCKED",
                })

                blocked_entities.append({
                    "ticker": r.get("canonical_ticker", "UNKNOWN"),
                    "cik": r.get("cik", "0000000000"),
                    "legal_name": r.get("legal_entity_name", "Unknown"),
                    "result_status": res_status,
                    "final_gate_status": r.get("final_gate_status") or self._format_gate_field(r, "final_gate_status"),
                    "blocking_reason": r.get("blocking_reason", "Bloqueado por compuerta"),
                })

        # Calculate percentages
        tier_pcts = {k: f"{(v / total_cand * 100):.2f}" if total_cand > 0 else "0.00" for k, v in tier_counts.items()}
        route_pcts = {k: f"{(v / total_cand * 100):.2f}" if total_cand > 0 else "0.00" for k, v in route_counts.items()}
        pct_scored = f"{(scored_cand / total_cand * 100):.2f}" if total_cand > 0 else "0.00"
        pct_blocked = f"{(blocked_cand / total_cand * 100):.2f}" if total_cand > 0 else "0.00"

        # Deterministic generation timestamp: derived from frozen run artifact (Req 9)
        gen_timestamp = (
            validation_result.manifest_data.get("created_at_utc")
            or (scores_records[0].get("calculated_at") if scores_records else None)
            or "Fecha no registrada en el artefacto"
        )

        context = {
            "run_id": validation_result.run_id,
            "data_cutoff": validation_result.data_cutoff,
            "strategy_id": validation_result.manifest_data.get("strategy_id", "mid-large"),
            "policy_version": validation_result.policy_version,
            "report_profile": validation_result.report_profile,
            "policy_payload_hash": validation_result.policy_hash,
            "runtime_bundle_hash": validation_result.runtime_bundle_hash or "Campo no incluido en el artefacto histórico de la corrida",
            "weight_set": validation_result.manifest_data.get("primary_weight_set", "B1"),
            "generated_at": gen_timestamp,
            "total_selected": total_cand,
            "total_scored": scored_cand,
            "total_blocked": blocked_cand,
            "total_failed": 0,
            "pct_scored": pct_scored,
            "pct_blocked": pct_blocked,
            "tier_counts": tier_counts,
            "tier_pcts": tier_pcts,
            "route_counts": route_counts,
            "route_pcts": route_pcts,
            "consolidated_table": consolidated_table,
            "blocked_entities": blocked_entities,
            "output_hashes": validation_result.manifest_data.get("output_hashes", {}),
            "execution_manifest_hash": compute_string_sha256(json.dumps(validation_result.manifest_data, sort_keys=True)),
        }

        return self.summary_template.render(context)

    def render_run(
        self,
        run_dir: str,
        output_reports_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Renders all reports for a given run directory and generates generation manifest."""
        validator = FastResultContractValidator(run_dir)
        val_res = validator.validate()

        if not val_res.is_valid:
            return {
                "status": "FAILED_CONTRACT_VALIDATION",
                "run_id": val_res.run_id,
                "errors": val_res.errors,
                "warnings": val_res.warnings,
                "total_reports_generated": 0,
            }

        reports_dir = output_reports_dir or os.path.join(validator.run_dir, "reports")
        os.makedirs(reports_dir, exist_ok=True)

        manifest_reports: List[Dict[str, Any]] = []

        # Enrich records with foreign metadata if fast_input.parquet exists
        fast_input_p = os.path.join(validator.run_dir, "fast_input.parquet")
        fast_input_meta: Dict[str, Dict[str, Any]] = {}
        if os.path.exists(fast_input_p):
            try:
                import pyarrow.parquet as pq
                fi_tbl = pq.read_table(fast_input_p)
                for r in fi_tbl.to_pylist():
                    c = str(r.get("cik") or "").zfill(10)
                    meta_d = {}
                    raw_meta = r.get("precomputed_meta_json")
                    if raw_meta:
                        try:
                            meta_d = json.loads(raw_meta) if isinstance(raw_meta, str) else raw_meta
                        except Exception:
                            meta_d = {}
                    fast_input_meta[c] = {
                        "reporting_profile": r.get("reporting_profile") or meta_d.get("reporting_profile"),
                        "accounting_taxonomy": r.get("accounting_taxonomy") or meta_d.get("accounting_taxonomy"),
                        "reporting_currency": r.get("reporting_currency") or meta_d.get("reporting_currency"),
                    }
            except Exception:
                pass

        # 1. Render entity reports
        for rec in val_res.scores_data:
            ticker = rec.get("canonical_ticker") or "UNKNOWN"
            cik = rec.get("cik") or "0000000000"
            res_status = rec.get("result_status", "UNKNOWN")

            if cik in fast_input_meta:
                f_m = fast_input_meta[cik]
                for k in ("reporting_profile", "accounting_taxonomy", "reporting_currency"):
                    if not rec.get(k) and f_m.get(k):
                        rec[k] = f_m[k]

            md_content = self.render_entity_report(rec, val_res)
            filename = f"FAST_REPORT_{ticker}_{cik}.md"
            filepath = os.path.join(reports_dir, filename)

            with open(filepath, "w", encoding="utf-8") as f:
                f.write(md_content)

            sha = compute_string_sha256(md_content)
            manifest_reports.append({
                "type": "ENTITY_REPORT",
                "ticker": ticker,
                "cik": cik,
                "result_status": res_status,
                "filename": filename,
                "filepath": filepath,
                "sha256": sha,
            })

        # 2. Render summary report
        summary_md = self.render_run_summary(val_res)
        summary_filename = f"FAST_RUN_SUMMARY_{val_res.run_id}.md"
        summary_filepath = os.path.join(reports_dir, summary_filename)

        with open(summary_filepath, "w", encoding="utf-8") as f:
            f.write(summary_md)

        summary_sha = compute_string_sha256(summary_md)
        manifest_reports.append({
            "type": "RUN_SUMMARY",
            "run_id": val_res.run_id,
            "filename": summary_filename,
            "filepath": summary_filepath,
            "sha256": summary_sha,
        })

        # Deterministic generation timestamp: derived from frozen run artifact
        gen_timestamp = (
            val_res.manifest_data.get("created_at_utc")
            or (val_res.scores_data[0].get("calculated_at") if val_res.scores_data else None)
            or datetime.now(timezone.utc).isoformat()
        )

        manifest_data = {
            "artifact_id": "fast_report_generation_manifest",
            "version": "1.0.0",
            "run_id": val_res.run_id,
            "policy_version": val_res.policy_version,
            "report_profile": val_res.report_profile,
            "policy_payload_hash": val_res.policy_hash,
            "runtime_bundle_hash": val_res.runtime_bundle_hash,
            "generated_at_utc": gen_timestamp,
            "validation_status": "PASSED",
            "total_reports_generated": len(manifest_reports),
            "reports": manifest_reports,
        }

        manifest_filename = f"FAST_REPORT_GENERATION_MANIFEST_{val_res.run_id}.json"
        manifest_filepath = os.path.join(reports_dir, manifest_filename)

        with open(manifest_filepath, "w", encoding="utf-8") as f:
            json.dump(manifest_data, f, indent=2)

        return {
            "status": "SUCCESS",
            "run_id": val_res.run_id,
            "policy_version": val_res.policy_version,
            "report_profile": val_res.report_profile,
            "total_reports_generated": len(manifest_reports),
            "reports_dir": reports_dir,
            "manifest_filepath": manifest_filepath,
            "summary_filepath": summary_filepath,
            "warnings": val_res.warnings,
        }
