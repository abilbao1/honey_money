---
name: change-reconciliation
description: >-
  Decomposes and attributes 100% of variance in scores, routing, or coverage between runs, enforcing mathematical reproducibility and blocking unexplained drift.
  Use when tasks involve score changes, routing changes, coverage changes, canary vs production, shadow vs canary, unexplained diff, reconciliation, delta analysis, or hash discrepancy.
---

# Change Reconciliation

## Responsabilidad
Cuando dos corridas, entornos o fases difieran en puntuaciones, decisiones de enrutamiento o cobertura de datos, atribuir el **100% de la varianza** a causas conocidas, medibles y auditables. Queda terminantemente prohibido cerrar una discrepancia con causas no demostradas o residuos inexplicados.

## Verificación Estricta de Invariantes
1. **Invariante Fundamental de Reproducibilidad**:
   $$\text{same\_policy\_hash} \land \text{same\_input\_bundle\_hash} \implies \text{same\_output\_payload\_hash} \land (\Delta = 0)$$
   Si la política y las entradas son idénticas, cualquier variación en los resultados constituye una violación del determinismo del sistema.

2. **Descomposición Exacta de Varianza**:
   Si $\Delta \neq 0$, la varianza total observada debe descomponerse exhaustivamente en:
   $$\text{Total Variance} = \text{policy\_change} + \text{input\_data\_change} + \text{cutoff\_change} + \text{coverage\_change} + \text{floating\_point\_epsilon} + \text{residual}$$

3. **Regla del Residuo Cero**:
   $$\text{residual} > 0.0001 \implies \text{BLOCKER}$$
   Cualquier varianza no atribuible con precisión matemática superior a $10^{-4}$ detiene de inmediato la promoción a producción.

## Taxonomía de Clasificación de Incidentes
- **`TRUE_CODE_OR_DATA_DEFECT`**: Defecto en la lógica algorítmica, corrupción de almacenamiento o fallo de ingestión de datos crudos. Requiere fix en código o datos y nueva validación.
- **`PRESENTATION_SELECTION_MISALIGNMENT`**: Discrepancia originada por desalineación en filtros de presentación, ordenamiento o truncamiento visual en el reporte sin alteración de datos subyacentes.
- **`REPORTING_TERMINOLOGY_ERROR`**: Error tipográfico, de etiquetado o denominación incorrecta en el informe narrativo que no afecta los artefactos JSON persistidos.
- **`PROMPT_DRIFT_NON_DETERMINISM`**: Variabilidad introducida por modelos probabilísticos en capas no acotadas por temperatura cero o esquemas estrictos.

## Salida Estándar
```json
{
  "reconciliation_id": "REC-20260921-CANARY4-PROD",
  "comparison": {
    "run_a": "canary_phase_4_observation_run_005",
    "run_b": "production_observation_run_005",
    "sample_size": 20
  },
  "invariant_checks": {
    "same_policy_hash": true,
    "same_input_bundle_hash": false,
    "same_output_payload_hash": false
  },
  "variance_decomposition": {
    "policy_change": 0.0,
    "input_data_change": 0.985,
    "cutoff_change": 0.0,
    "coverage_change": 0.015,
    "floating_point_epsilon": 0.0,
    "residual": 0.0
  },
  "classification": "PRESENTATION_SELECTION_MISALIGNMENT",
  "is_reconciled": true,
  "incident_type": "REPORTING_ERROR",
  "action_required": "CORRECT_PRESENTATION_REPORT_ONLY"
}
```

## Recursos
- [reconciliation_attribution_schema.json](./resources/reconciliation_attribution_schema.json) — Esquema formal de validación de la descomposición de varianza.
