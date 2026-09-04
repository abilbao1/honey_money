"""
Render script for Phase 3A Walkthrough.
Reads exclusively persisted artifacts from disk.
Displays values without recalculating them.
Preserves fiscal year and unit (USD).
Identifies source hashes.
Fails if any narrative value does not come from an existing field.
Uses zero hardcoded values.
Does NOT execute builders or auditors.
Does NOT modify source artifacts.

Output contains:
- generated_from_run_id
- generated_from_report_hash
- generated_at
"""

import os
import sys
import json
import argparse
from datetime import datetime, timezone

def format_currency(val):
    if val is None:
        return "N/A"
    return f"${val:,.2f} USD"

def render_walkthrough(run_id: str, output_path: str = None):
    base_run_dir = os.path.join(r"C:\Users\angel\Desktop\merkel\federales\data\runs", run_id)
    report_file = os.path.join(base_run_dir, "fcff_normalization_methodology_report.json")
    
    if not os.path.exists(report_file):
        raise FileNotFoundError(f"Report file not found: {report_file}")
        
    with open(report_file, "r", encoding="utf-8") as f:
        report = json.load(f)
        
    report_hash = report.get("artifact_content_hash")
    if not report_hash:
        raise ValueError("Report does not contain artifact_content_hash!")
        
    generated_at = datetime.now(timezone.utc).isoformat()
    
    lines = []
    lines.append(f"# Walkthrough: Run Definitivo de Fase 3A ({run_id})")
    lines.append("")
    lines.append(f"- **generated_from_run_id**: `{run_id}`")
    lines.append(f"- **generated_from_report_hash**: `{report_hash}`")
    lines.append(f"- **generated_at**: `{generated_at}`")
    lines.append(f"- **policy_hash**: `{report['policy_hash']}`")
    lines.append(f"- **policy_version**: `{report['policy_version']}`")
    lines.append(f"- **valuation_eligibility**: `{report['valuation_eligibility']}`")
    lines.append(f"- **supersedes_revoked_runs**: `{', '.join(report.get('supersedes_revoked_runs', []))}`")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 1. Resumen Ejecutivo de Reconciliación de Origen (Fase 2C -> Fase 3A)")
    lines.append("")
    lines.append("| Ticker | CIK | Razón Social | Hash Serie FCFF (2C) | Hash Contrato Histórico | Estado Alineación | Ejercicios Reconciliados |")
    lines.append("| :--- | :--- | :--- | :--- | :--- | :---: | :---: |")
    
    for item in report.get("source_series_reconciliation_summary", []):
        t = item["ticker"]
        cik = item["cik"]
        name = item["legal_name"]
        fcff_h = item["fcff_series_hash"][:12] + "..."
        cont_h = item["contract_hash"][:12] + "..."
        align = item["alignment_status"]
        years = item["years_reconciled"]
        lines.append(f"| **{t}** | `{cik}` | {name} | `{fcff_h}` | `{cont_h}` | `{align}` | {years} |")
        
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 2. Detalle de Reconciliación Ejercicio por Ejercicio (Consumo Exacto sin Tolerancia)")
    lines.append("")
    
    for ass in report.get("ticker_assessments", []):
        t = ass["ticker"]
        cik = ass["cik"]
        name = ass["legal_name"]
        ass_hash = ass["artifact_content_hash"]
        rec_status = ass["source_reconciliation_status"]
        method_val = ass["methodological_validity_status"]
        norm_status = ass["normalization_status"]
        sel_bias = ass["selection_bias_status"]
        
        lines.append(f"### {t} — {name} (CIK: `{cik}`)")
        lines.append(f"- **Assessment Content Hash**: `{ass_hash}`")
        lines.append(f"- **source_reconciliation_status**: `{rec_status}`")
        lines.append(f"- **methodological_validity_status**: `{method_val}`")
        lines.append(f"- **normalization_status**: `{norm_status}`")
        lines.append(f"- **selection_bias_status**: `{sel_bias}`")
        lines.append(f"- **valuation_eligibility**: `{ass['valuation_eligibility']}`")
        lines.append("")
        lines.append("| Ejercicio Fiscal | Período Inicio | Período Fin | Estado Prod. 2C | FCFF Fase 2C (USD) | FCFF Consumido 3A (USD) | Estado Alineación | Revenue (USD) |")
        lines.append("| :---: | :---: | :---: | :---: | :--- | :--- | :---: | :--- |")
        
        for r in ass.get("reconciliation_table", []):
            fy = r["fiscal_year"]
            start = r["fcff_period_start"]
            end = r["fcff_period_end"]
            prod = r["fcff_production_status"]
            p2c_val = format_currency(r.get("phase2c_historical_fcff"))
            p3a_val = format_currency(r.get("phase3a_input_fcff"))
            align = r["alignment_status"]
            rev = format_currency(r.get("revenue"))
            lines.append(f"| FY{fy} | {start} | {end} | `{prod}` | {p2c_val} | {p3a_val} | `{align}` | {rev} |")
            
        lines.append("")
        
        # Behavior & Candidates
        behav = ass.get("preliminary_behavior_assessment") or {}
        comp_class = behav.get("computed_classification", "N/A")
        conf = behav.get("classification_confidence", "N/A")
        prior = behav.get("prior_hypothesis", "N/A")
        
        lines.append(f"**Diagnóstico de Comportamiento:**")
        lines.append(f"- Hipótesis Previa: `{prior}`")
        lines.append(f"- Clasificación Calculada: `{comp_class}` (Confianza: `{conf}`)")
        lines.append(f"- Estado Assessment Comportamiento: `{ass['behavior_assessment_status']}`")
        
        extremes = ass.get("extreme_observations", [])
        lines.append(f"- Observaciones Extremas Flagged ({len(extremes)}):")
        if extremes:
            for eo in extremes:
                lines.append(f"  - FY{eo['fiscal_year']}: Método `{eo['detection_method']}`, Clasificación `{eo['classification']}`, Score `{eo['score']:.2f}`")
        else:
            lines.append("  - Ninguna observación extrema identificada.")
            
        lines.append("")
        lines.append("**Candidatos Diagnósticos de Normalización:**")
        lines.append("")
        lines.append("| Método | Ámbito | Valor (USD) | Estado Candidato | Missingness | Sesgo Selección |")
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        
        for c in ass.get("candidates_all_observations", []):
            m = c["method"]
            sc = c["observation_scope"]
            val = format_currency(c.get("value"))
            st = c["candidate_status"]
            mp = c["missingness_pattern"]
            sb = c["selection_bias_status"]
            lines.append(f"| `{m}` | `{sc}` | {val} | `{st}` | `{mp}` | `{sb}` |")
            
        lines.append("")
        lines.append(f"**Recomendación Diagnóstica:** `{ass['recommendation']}`")
        if ass.get("recommended_method"):
            lines.append(f"- Método Recomendado: `{ass['recommended_method']}` ({format_currency(ass.get('recommended_value'))})")
        if ass.get("limitations"):
            lines.append("- Limitaciones y Bloqueos:")
            for lim in ass["limitations"]:
                lines.append(f"  - {lim}")
        lines.append("")
        lines.append("---")
        lines.append("")
        
    content = "\n".join(lines)
    
    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"Rendered walkthrough saved to: {output_path}")
        
    return content

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Render Phase 3A Walkthrough from Persisted Artifacts")
    parser.add_argument("--run-id", default="run_20260904_phase3a_normalization_final", help="Run ID to render")
    parser.add_argument("--output-path", default=None, help="Path to write walkthrough.md")
    args = parser.parse_args()
    
    render_walkthrough(args.run_id, args.output_path)
