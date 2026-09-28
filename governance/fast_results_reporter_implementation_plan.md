# Plan Técnico de Implementación: FastResultsMarkdownRenderer / fast-results-reporter (Revisado)

**Estado:** CANONICAL_PLANNING_SPECIFICATION  
**Estado de planificación:** APPROVED_WITH_MANDATORY_INPUT_CONTRACT_REMEDIATION  
**Versión:** 1.1.0  
**Fecha:** 2026-09-28  
**Autor:** Antigravity  
**Fase autorizada inmediata:** FAST_REPORTER_INPUT_CONTRACT_REMEDIATION = AUTHORIZED  
**Fase subsiguiente:** FAST_REPORTER_IMPLEMENTATION = AUTHORIZED_AFTER_INPUT_CONTRACT_VALIDATION  

---

## 1. Correcciones Metodológicas Obligatorias Incorporadas

1. **Aislamiento absoluto de metadatos:** Toda la información del reporte proviene exclusivamente de los artefactos congelados dentro de `<RUN_DIR>/`. Queda terminantemente prohibido acceder a `governance/current_state.json`, manifiestos globales mutables o entornos activos.
2. **Cero inferencias en gates:** No se deducen ni reconstruyen campos multi-eje a partir de `result_status` o `blocking_reason`. Si un campo no está serializado, se indica `"Estado detallado del gate no incluido en esta corrida"`.
3. **Corrección del serializador de FAST:** `run_company_score_from_parquet.py` debe eliminar constantes fijas y serializar `policy_version`, `policy_payload_hash` y `runtime_bundle_hash` verificados por `verify_triple_compatibility()`.
4. **Denominadores de cobertura no recalculados:** Solo se muestran si están presentes en el JSON canónico.
5. **Reconciliación pasiva autoritativa vs informativa:** Tolerancia 0 para sumas de dimensiones; tolerancia de serialización (0.02) para componentes redondeados.
6. **Precisión en NOT_APPLICABLE:** Solo se presenta como *"deuda cero certificada"* cuando `component_status_reason == 'CERTIFIED_DEBT_FREE'`.
7. **Distinción estricta null vs ausente:** Campo con null = `"No calculado"`; campo ausente = `"Campo no incluido en el resultado FAST"`.
8. **Perfiles de reporte por versión de política:** `FAST_2_0_REPORT_PROFILE`, `FAST_2_1_0_REPORT_PROFILE`, `FAST_2_1_1_REPORT_PROFILE`.
9. **Plantillas dedicadas:** `SCORED_ENTITY_TEMPLATE` para entidades evaluadas; `BLOCKED_ENTITY_TEMPLATE` para entidades bloqueadas.
10. **Ordenación inmutable del summary:** Primaria por `canonical_ticker ASC`, secundaria por `CIK ASC`.
11. **Desacoplamiento de lifecycle:** `SCORING_STATUS` y `REPORTING_STATUS` son completamente independientes.

---

## 2. Hoja de Ruta Secuencial de Ejecución

```mermaid
flowchart TD
    Fase0["Fase 0: Remediación del Contrato de Salida FAST (Autorizada)"]
    Fase1["Fase 1: Implementación de FastResultContractValidator"]
    Fase2["Fase 2: STATUS_DISPLAY_DICTIONARY_V1 y Plantillas Jinja2"]
    Fase3["Fase 3: Implementación de FastResultsMarkdownRenderer"]
    Fase4["Fase 4: CLI fast_results_reporter_cli y Hook Desacoplado"]
    Fase5["Fase 5: Skill mínima fast-results-reporter"]
    Fase6["Fase 6: Suite Completa de Tests y Validación en Corridas"]

    Fase0 --> Fase1
    Fase1 --> Fase2
    Fase2 --> Fase3
    Fase3 --> Fase4
    Fase4 --> Fase5
    Fase5 --> Fase6
```

### Fase 0: Remediación del Contrato de Salida FAST (`FAST_REPORTER_INPUT_CONTRACT_REMEDIATION`)
- Actualizar `federales/scripts/run_company_score_from_parquet.py`:
  1. Eliminar constante hardcodeada `CANONICAL_POLICY_HASH`.
  2. Poblar `policy_version`, `policy_payload_hash` y `runtime_bundle_hash` desde el manifiesto de runtime.
  3. Asegurar triple igualdad entre `company_scores.json` y `screen_and_score_execution_manifest.json`.
  4. Traspasar campos de gates de `cand_meta` al registro: `profile_applicability_status`, `distress_status`, `final_gate_status`, `final_status_authority`, `secondary_statuses`, `is_eligible_for_fast_standard`.
  5. Serializar denominadores de cobertura: `applicable_data_denominator`, `activation_eligible_denominator`, `activation_eligible_numerator`, `policy_maturity_denominator`.
  6. Enriquecer los artefactos de la corrida canónica `SCREEN_AND_SCORE_MANUAL_20260927_001` sin reejecutar scoring ni alterar resultados cuantitativos.

### Fase 1: Implementación de `FastResultContractValidator`
- Implementar validación estricta de aislamiento de directorio de corrida.
- Verificar triple compatibilidad criptográfica de hashes.
- Aplicar perfiles de reporte por versión de política (`FAST_2_0`, `FAST_2_1_0`, `FAST_2_1_1`).
- Ejecutar reconciliaciones matemáticas con tolerancias contractuales.

### Fase 2: Diccionario de Estados y Plantillas Jinja2
- Crear `federales/src/reporting/status_display_dictionary.json`.
- Crear plantilla `SCORED_ENTITY_TEMPLATE` (`federales/src/reporting/templates/scored_entity_template.md.j2`).
- Crear plantilla `BLOCKED_ENTITY_TEMPLATE` (`federales/src/reporting/templates/blocked_entity_template.md.j2`).
- Crear plantilla `RUN_SUMMARY_TEMPLATE` (`federales/src/reporting/templates/run_summary_template.md.j2`).

### Fase 3: Implementación de `FastResultsMarkdownRenderer`
- Crear `federales/src/reporting/fast_results_markdown_renderer.py`.
- Integrar selección determinista de plantilla según `result_status`.
- Implementar formateo estricto de números, porcentajes, CIKs y etiquetas condicionales de NOT_APPLICABLE.
- Generar SHA-256 de cada archivo Markdown.

### Fase 4: CLI `fast_results_reporter_cli` y Hook Desacoplado
- Crear `federales/src/reporting/fast_results_reporter_cli.py`.
- Crear `federales/src/reporting/post_scoring_hook.py` con desacoplamiento total de estados (`SCORING_STATUS` vs `REPORTING_STATUS`).

### Fase 5: Skill Mínima de Envoltura
- Crear `federales/.agents/skills/fast-results-reporter/SKILL.md`.

### Fase 6: Suite Completa de Tests y Validación en Corridas
- Implementar `federales/tests/reporting/test_fast_results_reporter.py` cubriendo los 12 tests obligatorios de gobernanza.
- Ejecutar suite completa con pytest y verificar 100% de tests aprobados.
- Ejecutar el reporter sobre las corridas persistidas `SCREEN_AND_SCORE_MANUAL_20260927_001`, `SCREEN_AND_SCORE_MANUAL_20260923_001`, y `FAST_COVERAGE_RECOVERY_20260924_001`.
