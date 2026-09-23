# Canonical FAST Scoring CLI (Option A) Validation Report

**Artifact ID**: `fast_scoring_cli_validation_report`  
**Governance Mandate**: `DEC-20260923-020`  
**Execution Timestamp**: 2026-09-23T20:00:00Z  
**Verdict**: `READY_FOR_CONTROLLED_EXECUTION`  

---

## 1. Mandato Ejecutivo y Decisión de Arquitectura

En cumplimiento de la resolución de la Dirección sobre la Opción A (`DEC-20260923-020`), se ha diseñado, implementado y certificado el pipeline canónico y unificado que conecta la selección preliminar de empresas con el motor cuantitativo formal `FastScoringEngineV2`:

- **CLI Canónico Dedicado**: `federales/scripts/run_company_score_from_parquet.py`
- **Adaptador Mecánico Certificado**: `federales/src/engine/scoring/preliminary_parquet_adapter.py`
- **Reconciliación Criptográfica de Política**: `fast_scoring_cli_policy_hash_reconciliation.json`
- **Corrección de Evidencia de Dry-Run**: `screen_and_score_dry_run_correction.json`
- **Contratos de Entrada y Salida**: `fast_scoring_cli_input_mapping_contract.json` y `fast_scoring_cli_output_contract.json`
- **Estado de la Skill `screen-and-score`**: Promovida de `BLOCKED_MISSING_CANONICAL_SCORING_ENTRYPOINT` a `READY_FOR_CONTROLLED_EXECUTION`.

---

## 2. Reconciliación Exhaustiva del Policy Hash

Se ha resuelto la ambigüedad entre los hashes de política observados, delimitando con precisión su naturaleza criptográfica y fuente de autoridad:

| Hash SHA-256 | Tipo de Objeto | Fuente de Autoridad | Función en el Sistema |
| :--- | :--- | :--- | :--- |
| **`0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7`** | `POLICY_PAYLOAD_HASH` | `fast_activation_policy.py`, `fast_v2_production_policy_manifest.json`, `parquet_v2_scores_schema.json`, `DEC-20260921-002` | **Hash Canónico de Runtime**. Exigido por el CLI y verificado contra el manifiesto antes de evaluar cualquier empresa. |
| **`7015a5c9e5be64da0cd1ecf3a1e72446beb0e7ea1d3ede18cddd059c603e10a8`** | `MANIFEST_FILE_HASH` | `fast_company_score_v2_final_closure_manifest.json` | Hash SHA-256 de los bytes del archivo manifiesto sellado. |
| **`9928640f0efd62575d0d611915ffea5dc28698184d5ed400743a8b2127c379ed`** | `LOCAL_CONFIG_BYTE_HASH` | `config/policies/fast_scoring_v2.json` | Hash crudo del archivo JSON local en disco, utilizado anteriormente en el harness de pruebas ciegas de la Cohorte 2. |

**Norma Canónica**: El CLI `run_company_score_from_parquet.py` valida obligatoriamente que el manifiesto canónico de política contenga `0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7`. Si se suministra un manifiesto divergente, aborta con código de salida `2` (`POLICY_HASH_MISMATCH`).

---

## 3. Corrección de Discrepancias del Dry-Run

En conformidad con las Reglas 00 y 06 de Gobernanza, se auditaron y corrigieron las 4 discrepancias detectadas en el informe preliminar de dry-run, clasificadas formalmente como `REPORTING_ERROR`:

1. **Hash de Estrategia**:
   - *Reportado incorrectamente*: `8e3716c4...` (que correspondía al archivo Parquet de salida).
   - *Valor canónico verificado*: `be6800cf50ef62402efe30d925e4c123b9e2b2e53170dde4a61d31e1c5d565ae` (SHA-256 de `federales/config/strategies/mid_large.json`).
2. **Hash del Snapshot de Universo**:
   - *Reportado incorrectamente*: `d5c80877...`
   - *Valor canónico verificado*: `32146273e363cc0eeec1f4dca7d891c002ddbc5ad285d7a0be80178d2d3a5ebd` (SHA-256 de `investment_os/data/universe/universe_snapshot_2026-09-04.json`).
3. **Market Caps de Candidatas**:
   - Se reemplazaron las cifras ilustrativas no etiquetadas por las capitalizaciones reales persistidas en el snapshot sellado al corte 2026-09-04:
     - **NVDA** (CIK 0001045810): \$5,484,835,688,000.00
     - **MSFT** (CIK 0000789019): \$3,674,598,397,000.00
     - **AVGO** (CIK 0001730168): \$1,750,713,975,000.00
     - **MNST** (CIK 0000865752): \$42,260,000,000.00
     - **FICO** (CIK 0000814547): \$20,160,000,000.00
4. **Clarificación Semántica**: La población del dry-run fue estrictamente simulada bajo `validate-only`, no ejecutada en producción.

---

## 4. Arquitectura de Entrada y Salida

### A. Adaptador Mecánico (`PreliminaryParquetToFastInputAdapter`)
- Consume exclusivamente la población seleccionada en `candidates_enriched_mid-large.parquet`.
- Valida identidades canónicas mediante `SecurityMaster` y `EntityIdentityGate`.
- Extrae hechos de `companyfacts.zip` mediante el parser certificado de `EdgarProvider` con filtrado estricto point-in-time (`data_cutoff`) y **cero llamadas a la red**.
- Construye las series financieras históricas de 5 años con `HistoricalExporter`.
- Calcula `FastMetricPackV1` mediante `calculate_fast_metrics`.
- Genera `FastScoringEntityInput` con hashes criptográficos del bundle de entrada.
- Si una entidad no supera los requisitos (e.g. SIC 6798 REIT, historial insuficiente), la marca con estado explícito `BLOCKED_*` sin sustitución ni alteración de población.

### B. Salidas y Contrato PyArrow (`company_scores.parquet`)
Cumple estrictamente el contrato de Layer C (`parquet_v2_scores_schema.json` y `fast_scoring_cli_output_contract.json`):
- `cik`, `canonical_ticker`, `legal_entity_name`, `data_cutoff`, `strategy_id`, `strategy_version`, `strategy_hash`, `universe_hash`, `preliminary_output_hash`, `policy_version`, `policy_hash`, `adapter_version`, `score_primary`, `score_sensitivity`, `D1`, `D2`, `D3`, `D4`, `validated_coverage`, `activation_eligible_coverage`, `coverage_tier`, `result_status`, `routing_status`, `blocking_reason`, `warning_summary`, `warnings`, `input_bundle_hash`, `output_payload_hash`, `calculated_at`.
- Preservación estricta de nulos: los candidatos bloqueados contienen `null` en puntuaciones y dimensiones, prohibiendo taxativamente la sustitución por 0.0.

### C. Publicación Segura en Staging y Promoción Atómica
- Todo artefacto se genera en `<output_dir>.staging/`.
- Tras validar invariantes de población, esquemas y límites, se promueve atómicamente a `<output_dir>/`.
- En caso de `--dry-run`, no se toca el directorio productivo y se conservan los artefactos en staging para auditoría.

---

## 5. Reconciliación de Población

La invariante matemática de población:
$$\text{selected\_count} = \text{scored\_count} + \text{blocked\_count} + \text{failed\_count}$$
$$\text{failed\_count} = 0$$

Resultados verificados en corrida de prueba sobre `candidates_enriched_mid-large.parquet`:
- **Selected Count**: 5
- **Scored Count**: 5
  - **NVDA** (CIK 0001045810): Score = 75.66 | Validated Coverage = 77.75% | Tier = T_MEDIUM
  - **MSFT** (CIK 0000789019): Score = 76.80 | Validated Coverage = 68.00% | Tier = T_LOW
  - **AVGO** (CIK 0001730168): Score = 69.32 | Validated Coverage = 68.00% | Tier = T_LOW
  - **MNST** (CIK 0000865752): Score = 61.33 | Validated Coverage = 59.25% | Tier = T_LOW
  - **FICO** (CIK 0000814547): Score = 63.93 | Validated Coverage = 59.25% | Tier = T_LOW
- **Blocked Count**: 0
- **Failed Count**: 0
- **Invariante Verificada**: `5 == 5 + 0 + 0` (100% de conservación y trazabilidad).

---

## 6. Evidencia de Tests Contractuales

Se ejecutaron 20 tests contractuales exhaustivos en `federales`:

### Suite 1: `test_company_score_from_parquet_cli.py` (12/12 PASSED)
1. `test_scoring_cli_accepts_preliminary_parquet`: PASSED
2. `test_scoring_cli_requires_explicit_cutoff`: PASSED
3. `test_scoring_cli_reconciles_policy_hash_from_canonical_manifest`: PASSED
4. `test_scoring_cli_rejects_policy_hash_mismatch`: PASSED
5. `test_scoring_cli_preserves_exact_selected_population`: PASSED
6. `test_scoring_cli_rejects_duplicate_ciks`: PASSED
7. `test_scoring_cli_generates_record_for_every_selected_cik`: PASSED
8. `test_scoring_cli_does_not_replace_blocked_candidate`: PASSED
9. `test_scoring_cli_does_not_use_enrichment_only_fields_for_score`: PASSED
10. `test_scoring_cli_preserves_null_and_status`: PASSED
11. `test_scoring_cli_publishes_only_after_validation`: PASSED
12. `test_scoring_cli_performs_no_git_operations`: PASSED

### Suite 2: `test_screen_and_score_skill.py` (8/8 PASSED)
1. `test_screen_and_score_skill_is_discoverable`: PASSED
2. `test_screen_and_score_skill_references_real_preliminary_entrypoint`: PASSED
3. `test_screen_and_score_skill_references_real_scoring_entrypoint`: PASSED
4. `test_screen_and_score_requires_explicit_cutoff_or_canonical_resolution_rule`: PASSED
5. `test_screen_and_score_preserves_selected_population`: PASSED
6. `test_screen_and_score_rejects_policy_hash_mismatch`: PASSED
7. `test_screen_and_score_does_not_modify_code`: PASSED
8. `test_screen_and_score_does_not_run_git_commands`: PASSED

---

## 7. Dictamen Final y Límites de Activación

- **Dictamen**: `CANONICAL_FAST_SCORING_CLI_IMPLEMENTED_AND_CERTIFIED`
- **Estado de la Skill**: `READY_FOR_CONTROLLED_EXECUTION`
- **Operaciones Git**: 0 commits, 0 pushes ejecutados.
- **Acceso a Red**: 0 descargas SEC en vivo.
- **Consumidores Downstream**: Permanecen estrictamente `BLOCKED`.
