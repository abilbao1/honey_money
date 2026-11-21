# -*- coding: utf-8 -*-
"""Markdown reports for a FAST run.

Reads company_scores.json from a run directory and writes, into <run_dir>/reports,
one report per company plus a run summary. Deterministic Jinja2 templates; no
recalculation. The summary table is sorted by ticker and CIK, not by score.
"""

import os
import json
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional

import jinja2

MODULE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(MODULE_DIR, "templates")
DICTIONARY_PATH = os.path.join(MODULE_DIR, "status_display_dictionary.json")


@dataclass
class RunInfo:
    run_id: str
    data_cutoff: str
    strategy_id: str
    policy_version: str
    weight_set: str
    scores_data: List[Dict[str, Any]] = field(default_factory=list)


def load_run(run_dir: str) -> RunInfo:
    run_dir = os.path.abspath(run_dir)
    with open(os.path.join(run_dir, "company_scores.json"), "r", encoding="utf-8") as f:
        payload = json.load(f)
    records = payload.get("scores", [])
    if not records:
        raise ValueError(f"company_scores.json in {run_dir} has no records")
    return RunInfo(
        run_id=os.path.basename(run_dir),
        data_cutoff=payload.get("data_cutoff") or records[0].get("data_cutoff", ""),
        strategy_id=payload.get("strategy") or records[0].get("strategy_id", ""),
        policy_version=payload.get("policy_version") or records[0].get("policy_version", ""),
        weight_set=payload.get("weight_set") or records[0].get("weight_set", "B1"),
        scores_data=records,
    )


class MarkdownReportRenderer:
    """Renders Markdown reports for FAST runs."""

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
        run: RunInfo,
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
            "cik": record.get("cik", "0000000000"),
            "canonical_ticker": record.get("canonical_ticker", "UNKNOWN"),
            "legal_entity_name": str(record.get("legal_entity_name", "Unknown Entity")).replace("\n", " ").replace("\r", " "),
            "run_id": record.get("run_id") or run.run_id,
            "data_cutoff": record.get("data_cutoff") or run.data_cutoff,
            "strategy_id": record.get("strategy_id", "mid-large"),
            "strategy_version": record.get("strategy_version", "1.0.0"),
            "policy_version": run.policy_version,
            "weight_set": record.get("weight_set", "B1"),
            "adapter_version": record.get("adapter_version", "1.0.0"),
            "result_status": res_status,
            "coverage_tier": record.get("coverage_tier", "UNKNOWN"),
            "deep_selected": "Sí" if record.get("deep_selected") else "No",
            "deep_selection_reason": str(record.get("deep_selection_reason", "")).replace("\n", " ").replace("\r", " "),
            "blocking_reason": str(record.get("blocking_reason", "Entidad bloqueada")).replace("\n", " ").replace("\r", " "),
            "warning_summary": str(record.get("warning_summary", "Ninguna")).replace("\n", " ").replace("\r", " "),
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
                            "recency_weighted_roic",
                            "interest_coverage",
                            "incremental_cash_conversion",
                            "diluted_share_cagr",
                            "audit_opinion",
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
                        score_fmt = "No calculado"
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

    @staticmethod
    def _tiers() -> Dict[str, float]:
        """Coverage tiers of the scoring policy (config/policies/fast_scoring.json)."""
        import json
        from pathlib import Path
        path = Path(__file__).resolve().parents[3] / "config" / "policies" / "fast_scoring.json"
        return json.loads(path.read_text(encoding="utf-8"))["coverage"]

    def render_run_summary(
        self,
        run: RunInfo,
    ) -> str:
        """Renders run summary strictly sorted by canonical_ticker ASC, CIK ASC."""
        scores_records = run.scores_data

        # Strict sort: primary canonical_ticker ASC, secondary CIK ASC. Empty tickers at end.
        def _sort_key(r: Dict[str, Any]):
            ticker = r.get("canonical_ticker") or ""
            cik = r.get("cik") or ""
            return (0 if ticker else 1, ticker, cik)

        sorted_records = sorted(scores_records, key=_sort_key)

        consolidated_table = []
        tier_counts = {"HIGH": 0, "LIMITED": 0, "INSUFFICIENT": 0, "BLOCKED": 0}
        deep_counts = {"SELECTED": 0, "NOT_SELECTED": 0, "BLOCKED": 0}
        blocked_entities = []

        total_cand = len(sorted_records)
        scored_cand = 0
        blocked_cand = 0

        for r in sorted_records:
            res_status = r.get("result_status", "")
            cov_tier = r.get("coverage_tier", "INSUFFICIENT")
            deep_flag = "SELECTED" if r.get("deep_selected") else "NOT_SELECTED"

            if res_status == "SCORED":
                scored_cand += 1
                tier_counts[cov_tier] = tier_counts.get(cov_tier, 0) + 1
                deep_counts[deep_flag] += 1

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
                    "deep_selected": "Sí" if r.get("deep_selected") else "No",
                })
            else:
                blocked_cand += 1
                tier_counts["BLOCKED"] = tier_counts.get("BLOCKED", 0) + 1
                deep_counts["BLOCKED"] += 1

                consolidated_table.append({
                    "ticker": r.get("canonical_ticker", "UNKNOWN"),
                    "cik": r.get("cik", "0000000000"),
                    "legal_name": r.get("legal_entity_name", "Unknown"),
                    "score_fmt": "*Bloqueado*",
                    "val_cov_fmt": "0.00%",
                    "act_cov_fmt": "0.00%",
                    "coverage_tier": "BLOCKED",
                    "result_status_label": self.status_display["statuses"].get(res_status, res_status),
                    "deep_selected": "No",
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
        deep_pcts = {k: f"{(v / total_cand * 100):.2f}" if total_cand > 0 else "0.00" for k, v in deep_counts.items()}
        pct_scored = f"{(scored_cand / total_cand * 100):.2f}" if total_cand > 0 else "0.00"
        pct_blocked = f"{(blocked_cand / total_cand * 100):.2f}" if total_cand > 0 else "0.00"


        context = {
            "run_id": run.run_id,
            "data_cutoff": run.data_cutoff,
            "strategy_id": run.strategy_id,
            "policy_version": run.policy_version,
            "weight_set": run.weight_set,
            "total_selected": total_cand,
            "total_scored": scored_cand,
            "total_blocked": blocked_cand,
            "total_failed": 0,
            "pct_scored": pct_scored,
            "pct_blocked": pct_blocked,
            "tier_counts": tier_counts,
            "tier_pcts": tier_pcts,
            "tier_high": f"{self._tiers()['high'] * 100:g}",
            "tier_low": f"{self._tiers()['low'] * 100:g}",
            "deep_counts": deep_counts,
            "deep_pcts": deep_pcts,
            "consolidated_table": consolidated_table,
            "blocked_entities": blocked_entities,
        }

        return self.summary_template.render(context)

    def render_run(self, run_dir: str, output_reports_dir: Optional[str] = None) -> Dict[str, Any]:
        """Renders every company report and the run summary for a run directory."""
        run = load_run(run_dir)
        run_dir = os.path.abspath(run_dir)
        reports_dir = output_reports_dir or os.path.join(run_dir, "reports")
        os.makedirs(reports_dir, exist_ok=True)

        # Issuer profile metadata (foreign issuers) lives in fast_input.parquet
        fast_input_p = os.path.join(run_dir, "fast_input.parquet")
        fast_input_meta: Dict[str, Dict[str, Any]] = {}
        if os.path.exists(fast_input_p):
            import pyarrow.parquet as pq
            for r in pq.read_table(fast_input_p).to_pylist():
                c = str(r.get("cik") or "").zfill(10)
                raw_meta = r.get("precomputed_meta_json")
                try:
                    meta_d = (json.loads(raw_meta) if isinstance(raw_meta, str) else raw_meta) or {}
                except ValueError:
                    meta_d = {}
                fast_input_meta[c] = {
                    k: r.get(k) or meta_d.get(k)
                    for k in ("reporting_profile", "accounting_taxonomy", "reporting_currency")
                }

        written = []
        for rec in run.scores_data:
            ticker = rec.get("canonical_ticker") or "UNKNOWN"
            cik = rec.get("cik") or "0000000000"
            for k, v in fast_input_meta.get(cik, {}).items():
                if not rec.get(k) and v:
                    rec[k] = v
            filename = f"FAST_REPORT_{ticker}_{cik}.md"
            with open(os.path.join(reports_dir, filename), "w", encoding="utf-8") as f:
                f.write(self.render_entity_report(rec, run))
            written.append(filename)

        summary_filepath = os.path.join(reports_dir, "run_summary.md")
        with open(summary_filepath, "w", encoding="utf-8") as f:
            f.write(self.render_run_summary(run))
        written.append("run_summary.md")
        return {"run_id": run.run_id, "reports_dir": reports_dir, "files": written}


def render_run(run_dir: str) -> Dict[str, Any]:
    return MarkdownReportRenderer().render_run(run_dir)
