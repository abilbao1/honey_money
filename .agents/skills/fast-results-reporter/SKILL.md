---
name: fast-results-reporter
description: |
  Generates deterministic, human-readable Markdown reports from canonical FAST scoring JSON runs.
  Transforms <RUN_DIR>/company_scores.json into individual entity reports, a consolidated run summary,
  and a cryptographic generation manifest. Strictly enforces zero LLM inference, immutable historical isolation,
  and fixed canonical ordering (Ticker ASC, CIK ASC).
license: Proprietary
metadata:
  version: 1.0.0
  governance_mandate: DEC-20260928-REPORTER-V1
  author: Antigravity
---

# FAST Results Reporter Skill

## 1. Propósito y Alcance

Esta skill proporciona una envoltura operativa sobre el componente determinista `fast_results_reporter_cli.py`.
Su única función es transformar artefactos canónicos JSON de evaluaciones FAST (FAST 2.0.0, FAST 2.1.0, FAST 2.1.1) en informes estructurados en Markdown legibles por humanos, garantizando reproducibilidad absoluta byte a byte.

### Principios Fundamentales
- **Cero Uso de LLMs**: El renderizado se ejecuta exclusivamente mediante plantillas Jinja2 con `StrictUndefined`.
- **Cero Recálculo Económico**: Los scores, coberturas, pesos y denominadores se leen pasivamente desde los artefactos congelados de la corrida.
- **Aislamiento Estricto de la Corrida**: El reporter lee únicamente dentro de `<RUN_DIR>/`. Queda estrictamente prohibido consultar `governance/current_state.json`, variables de entorno activas o configuraciones globales mutables.
- **Ordenación Fija y Anti-Ranking**: El resumen de corrida se ordena estrictamente por `canonical_ticker ASC`, secundario por `CIK ASC`. Queda prohibido cualquier ordenamiento basado en puntuación.
- **Desacoplamiento Operativo**: El fallo del reporter nunca invalida retrospectivamente el estado de scoring (`SCORING_STATUS` y `REPORTING_STATUS` son independientes).

---

## 2. Invocación Operativa

### Comando Canónico
```bash
python src/reporting/fast_results_reporter_cli.py --run-dir <PATH_AL_DIRECTORIO_DE_LA_CORRIDA>
```

### Argumentos
- `--run-dir` *(Requerido)*: Ruta al directorio congelado que contiene `company_scores.json` y `screen_and_score_execution_manifest.json`.
- `--output-reports-dir` *(Opcional)*: Directorio de destino para los reportes generados. Por defecto se crean en `<RUN_DIR>/reports/`.
- `--validate-only` *(Opcional)*: Ejecuta únicamente la validación contractual sin generar archivos Markdown.

---

## 3. Artefactos Producidos

En `<RUN_DIR>/reports/`:
1. **Informes Individuales por Empresa**:
   - Para entidades puntuadas (`SCORED`): `FAST_REPORT_{TICKER}_{CIK}.md` (utiliza `scored_entity_template.md.j2`).
   - Para entidades bloqueadas (`BLOCKED_*`): `FAST_REPORT_{TICKER}_{CIK}.md` (utiliza `blocked_entity_template.md.j2`, sin tablas vacías ni scores ficticios).
2. **Resumen de la Corrida**:
   - `FAST_RUN_SUMMARY_{RUN_ID}.md` (utiliza `run_summary_template.md.j2`, con tabla consolidada ordenada estrictamente por Ticker ASC y CIK ASC).
3. **Manifiesto Estructurado de Generación**:
   - `FAST_REPORT_GENERATION_MANIFEST_{RUN_ID}.json` (contiene hashes SHA-256 de todos los informes generados para auditoría y verificación de idempotencia).

---

## 4. Códigos de Retorno y Diagnóstico

- `0`: Generación exitosa de todos los reportes y manifiesto validado.
- `1`: Violación contractual o discrepancia matemática pasiva (fallo cerrado, scoring previo intacto).
- `2`: Error de argumentos o ruta de directorio no encontrada.
