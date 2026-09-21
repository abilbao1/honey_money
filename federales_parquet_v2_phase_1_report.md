# Dictamen Técnico y Cierre de Fase 0 / Fase 1: Centralización Determinista y Contratos Parquet v2

**Fecha de Generación**: 2026-09-21T22:50:00Z  
**Autoridad Normativa**: Mandato de Dirección `DEC-20260921-010`  
**Estado Normativo**: `CONTRACT_AND_DUAL_CALCULATION_PREPARATION`  
**Autoridad Canónica Vigente**: `UNCHANGED` (`FEDERALES_CANONICAL_AUTHORITY_CHANGE = NOT_AUTHORIZED`)  

---

## 1. Registro de Decisiones de Gobernanza y Estado Actual

De acuerdo con el mandato de la Dirección, se han ejecutado los registros formales de gobernanza:

1. **Decisión de Dirección en Ledger Canónico** (`governance/director_decisions.jsonl`):
   - **`decision_id`**: `DEC-20260921-010`
   - **`status`**: `ACTIVE`
   - **`directive`**: Centralizar progresivamente en federales los cálculos deterministas y materializarlos mediante contratos Parquet canónicos.
   - **`authorized_actions`**: Diseño de contratos Parquet; congelación de baseline; benchmark end-to-end; preparación de dual calculation; implementación aislada del writer y reader canónicos.
   - **`prohibited_actions`**: Cambio de autoridad de cálculo; modificación de FAST 2.0.0; sustitución de consumidores; eliminación de cálculos legacy; cambios metodológicos; migración de Investment OS.
2. **Estado Normativo Actualizado** (`governance/current_state.json`):
   - `federales_centralization`: `"CONTRACT_AND_DUAL_CALCULATION_PREPARATION"`
   - `federales_canonical_authority_change`: `"NOT_AUTHORIZED"`
3. **Promoción de Skill** (`governance/skill_candidates.json`):
   - `parquet-contract-audit`: Promovida de `OBSERVED` a `AUTHORIZED`.
   - `report-evidence-validation` y `canary-rollback-drill`: Mantenidas sin cambios en su estado actual.

---

## 2. Reconciliación Metodológica de Fórmulas

Se ha generado el artefacto de reconciliación formal [federales_formula_contract_reconciliation.json](file:///c:/Users/angel/Desktop/merkel/federales/federales_formula_contract_reconciliation.json) resolviendo las tres discrepancias identificadas por la Dirección:

### 2.1 Cash Conversion
- **Situación Confirmada**: **Situación B** (`Existe una implementación legacy no canónica`).
  - En [fast_scoring_engine_v2.py:L272](file:///c:/Users/angel/Desktop/merkel/federales/src/engine/scoring/fast_scoring_engine_v2.py#L272) se encuentra `cc_val = float(np.median(cc_ratios))`.
  - Esta función se clasifica formalmente como:
    $$\text{status} = \text{LEGACY\_NONCANONICAL}, \quad \text{migration\_authority} = \text{PROHIBITED}$$
- **Contrato Canónico FAST 2.0.0 Congelado**:
  $$\text{working\_capital\_adjusted\_cash\_conversion} = \frac{\sum_{t=1}^5 w_t \cdot \text{working\_capital\_adjusted\_CFO}_t}{\sum_{t=1}^5 w_t \cdot \text{operating\_income}_t}$$
  con ponderaciones por periodo (más reciente primero):
  $$w = [0.35, 0.25, 0.20, 0.12, 0.08]$$
  Quedan expresamente excluidos de la autoridad canónica: ratios de mediana anual, medias aritméticas simples, CFO/EBITDA y agregados no ponderados.

### 2.2 Incremental Cash Conversion
- **Contrato Canónico**:
  $$\text{incremental\_cash\_conversion} = \frac{\sum_{k=1}^4 w_k \cdot \Delta \text{working\_capital\_adjusted\_CFO}_k}{\sum_{k=1}^4 w_k \cdot \Delta \text{revenue}_k}$$
  con ponderaciones de transición:
  $$w = [0.40, 0.30, 0.20, 0.10]$$
  y 6 guards deterministas: `NEGATIVE_REVENUE_GROWTH`, `UNRELIABLE_GROWTH_DENOMINATOR`, `M_AND_A_DISTORTED`, `WORKING_CAPITAL_UNRELIABLE`, `WORKING_CAPITAL_DISTORTED`, `INSUFFICIENT_TRANSITIONS`.
- **Desacoplamiento de Capas**:
  1. `raw_metric`: Ratio económica continua y no acotada ($\Delta \text{CFO} / \Delta \text{Rev}$).
  2. `guard_status`: Estado cualificador discreto (uno de los 6 guards o `VALID`).
  3. `curve_input`: Entrada a la curva de puntuación (sólo puntúa si `status == VALID`).
  4. `bounded_score`: Puntuación $[0.0, 100.0]$ producida por la curva de interpolación lineal.
  5. `contribution`: `bounded_score * metric_weight`.
  *El acotamiento $[0.0, 100.0]$ pertenece estrictamente a la curva de scoring, no a la fórmula económica subyacente.*

### 2.3 Tratamiento Single-Step (FICO)
- **Contrato Canónico Growth V2**:
  Para entidades con cuenta de resultados de un solo paso (sin margen bruto separado):
  $$\text{gross\_margin\_trend.status} = \text{ECONOMICALLY\_APPLICABLE\_NOT\_SEPARATELY\_REPORTED}$$
  $$\text{metric\_score} = \text{null}, \quad \text{contribution} = 0.0, \quad \text{coverage} = 0.0$$
  $$\text{unallocated\_reporting\_model\_weight} = 0.25$$
- **Dictamen**: El peso no asignado **NO se redistribuye** en el score primario. La "redistribución single-step" pertenece exclusivamente a una sensibilidad diagnóstica (`company_score_v2_full_redistribution_diagnostic = 84.00` frente a score primario `70.22`).
- **Regla de Conflicto**: Si un cálculo redistribuyera peso en el score primario, $\text{FAST\_CONTRACT\_CONFLICT} = \text{TRUE}$ y queda excluido de la migración canónica.

---

## 3. Clasificación de Viabilidad Arquitectónica

Se sustituye la declaración "100% viable" por:
$$\text{ARCHITECTURALLY\_VIABLE\_PENDING\_CONTRACT\_RECONCILIATION}$$

Se dividen las operaciones en 5 categorías cerradas:

| Categoría | Alcance | Destino Arquitectónico |
| :--- | :--- | :--- |
| **`DETERMINISTIC_AND_ENTITY_LOCAL`** | Hechos normalizados, series históricas, ratios, CAGR, pendientes, ROIC, márgenes, working capital adjustment, cash conversion ponderada, incremental cash conversion, persistencia, drawdown, dilución, guards, statuses, coverage, curvas congeladas, scores primarios, lineage y hashes. | Centralizar en Federales Parquet v2. |
| **`DETERMINISTIC_CROSS_SECTIONAL`** | Percentiles de corte, rankings de universo, comparaciones entre políticas y normalizaciones dependientes del conjunto. | Centralizar mediante contrato adicional (`universe_id`, `universe_hash`, `universe_cutoff`, `benchmark_version`). |
| **`DETERMINISTIC_BUT_CONSUMER_SPECIFIC`** | Reglas de routing hacia Deep Research, umbrales de elegibilidad de cartera y filtros downstream. | Aislar en políticas de consumidores; no hardcodear en el core de almacenamiento. |
| **`DIAGNOSTIC_ONLY`** | Sensibilidades diagnósticas (redistribución single-step), escenarios de estrés, legacy median cash conversion. | Aislar en tablas o artefactos de auditoría; prohibidos del score primario canónico. |
| **`QUALITATIVE`** | Tesis de inversión, síntesis cualitativa, Deep Research, fosos económicos (moat), calidad de management, bull/bear cases y recomendaciones. | Mantener estrictamente fuera de Federales. |

---

## 4. Benchmark Estable de Compresión: ZSTD frente a Snappy y None

Se ejecutó un benchmark riguroso de 25 iteraciones (5 warm-up excluidas, 20 medidas) sobre 10.000 filas de features con codificación por diccionario ([federales_compression_benchmark_stable.json](file:///c:/Users/angel/Desktop/merkel/federales/federales_compression_benchmark_stable.json)):

| Métrica | `NONE` (Sin compresión) | `SNAPPY` | `ZSTD_LEVEL_3` | Ventaja / Determinación |
| :--- | :---: | :---: | :---: | :--- |
| **Tamaño en disco** | 42,437 bytes | 8,307 bytes | **6,161 bytes** | **ZSTD es 1.35x menor que Snappy** y 6.89x menor que uncompressed |
| **Ratio de compresión vs memoria bruta** | 27.45x | 140.25x | **189.11x** | Ahorro de espacio en disco del **99.47%** |
| **Escritura (p50)** | 3.65 ms | 3.85 ms | **3.72 ms** | Sobrecarga de escritura de ZSTD indistinguible (<0.13 ms) |
| **Escritura (p90)** | 4.07 ms | 4.11 ms | **4.00 ms** | Variabilidad muy estable en 20 iteraciones |
| **Lectura completa (p50)** | 1.25 ms | 1.22 ms | **1.24 ms** | Rendimiento equivalente |
| **Lectura pruned (2 columnas)** | 0.92 ms | 0.90 ms | **0.91 ms** | Eficiencia de poda de columnas del **26.3%** sobre lectura completa |
| **Dictamen de Codec** | - | Aceptable para CPU limitada | **RECOMENDADO** | **ZSTD Nivel 3 confirmado como estándar canónico** |

---

## 5. Benchmark Genuino End-to-End

De conformidad con el mandato, se reclasifica formalmente la métrica previa de 4,726.7 evals/sec:
$$\text{4,726.7 evals/sec} = \text{SCORING\_KERNEL\_THROUGHPUT (FastScoringEngineV2 sobre memoria residente)}$$

El rendimiento genuino de Federales se midió a través de las 9 etapas completas del pipeline ([federales_end_to_end_benchmark.json](file:///c:/Users/angel/Desktop/merkel/federales/federales_end_to_end_benchmark.json)):

| Escenario | Tamaño Lote | Tiempo Total (ms) | Throughput End-to-End | Peak RSS (MB) | Cuello de Botella Dominante |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Cold Run** | 10 entidades | 679.03 ms | 14.7 evals/sec | 28.42 MB | Inicialización de runtime PyArrow / OS buffers (652 ms en Parquet write) |
| **Warm Run** | 10 entidades | 27.92 ms | 358.1 evals/sec | 0.14 MB | Escritura Parquet multitabla (20.5 ms) |
| **Batch 100** | 100 entidades | 104.88 ms | 953.5 evals/sec | 1.52 MB | Escritura Parquet (52.6 ms) + Fact Selection (16.6 ms) |
| **Max Batch** | 250 entidades | 246.69 ms | **1,013.4 evals/sec** | 3.75 MB | Pipeline completo balanceado (~0.98 ms / entidad) |

### Desglose por Etapas en Lote Máximo (250 entidades, 246.7 ms total):
1. **Source Loading**: 28.63 ms (11.6%)
2. **Identity Resolution**: 0.68 ms (0.3%)
3. **Fact Selection**: 40.05 ms (16.2%)
4. **Historical Reconstruction**: 5.39 ms (2.2%)
5. **Feature Calculation**: 16.84 ms (6.8%)
6. **Score Calculation**: 45.80 ms (18.6%)
7. **Lineage Generation**: 0.01 ms (<0.1%)
8. **Parquet Write (4 tablas)**: 106.68 ms (43.2%)
9. **Parquet Read Pruned**: 2.09 ms (0.8%)

---

## 6. Arquitectura Parquet v2: Esquemas, Particionado y Row Groups

Se diseñó e implementó la arquitectura columnar desacoplada de 4 tablas:

1. [company_facts.parquet](file:///c:/Users/angel/Desktop/merkel/federales/parquet_v2_facts_schema.json) (Capa A: formato long, grano `cik, fact_id, fiscal_period, data_cutoff, accession`).
2. [company_features.parquet](file:///c:/Users/angel/Desktop/merkel/federales/parquet_v2_features_schema.json) (Capa B: formato long/híbrido, grano `cik, feature_id, data_cutoff, calculation_version`).
3. [company_scores.parquet](file:///c:/Users/angel/Desktop/merkel/federales/parquet_v2_scores_schema.json) (Capa C: formato wide, grano `cik, policy_version, data_cutoff`).
4. [company_lineage.parquet](file:///c:/Users/angel/Desktop/merkel/federales/parquet_v2_lineage_schema.json) (Capa D: formato normalizado con listas nativas Arrow `pa.list_()`, sin JSON textual).

### Determinación de Particionado y Row Groups:
- **Particionado por CIK**: **ESTRICTAMENTE PROHIBIDO** (generaría miles de archivos microscópicos de <10 KB, recreando el cuello de botella de filesystem I/O).
- **Particionado Recomendado**: Por `policy_version` y `data_cutoff_year`.
- **Row Group Sizing ([benchmark](file:///c:/Users/angel/Desktop/merkel/federales/parquet_v2_partition_and_rowgroup_benchmark.json))**:
  - Row groups de 1.000 filas generan un 15x de sobrecarga de metadatos Thrift en disco.
  - Se calibran: **50.000 filas** para `company_facts`, **25.000 filas** para `company_features` y **10.000 filas** para `company_scores`.

---

## 7. Baseline Canónica Fase 0: 7 Empresas Representativas

Se congeló el manifiesto formal [federales_parquet_v2_baseline_manifest.json](file:///c:/Users/angel/Desktop/merkel/federales/federales_parquet_v2_baseline_manifest.json) conteniendo las 7 entidades requeridas con CIKs de 10 dígitos, cortes temporales, hechos, features, scores, routing y hashes:

| Ticker | CIK | Arquetipo Representativo | Score Primario | Cobertura | Routing Status |
| :--- | :---: | :--- | :---: | :---: | :--- |
| **MSFT** | `0000789019` | Compounder (alta rentabilidad, software) | 80.90 | 1.0000 | `ROUTED_TO_DEEP_RESEARCH` |
| **NVDA** | `0001045810` | Compounder / Hipercrecimiento | 73.75 | 1.0000 | `ROUTED_TO_DEEP_RESEARCH` |
| **FICO** | `0000814547` | Single-step (sin margen bruto separado, peso no redistribuido) | 70.22 | 0.8375 | `ROUTED_TO_DEEP_RESEARCH` |
| **MNST** | `0000865752` | Compounder Asset-Light (bebidas/consumo) | 70.95 | 1.0000 | `ROUTED_TO_DEEP_RESEARCH` |
| **CROX** | `0001334036` | Cíclica / Consumo discrecional | 76.46 | 1.0000 | `ROUTED_TO_DEEP_RESEARCH` |
| **VRM** | `0001580864` | Empresa con pérdidas / coexistencia warrant (`VRMWW`) | 35.98 | 0.7200 | `NOT_ROUTED` (Failed Gate) |
| **ATRO** | `0000008063` | Distorsión working capital / múltiples clases (`ATRO` / `ATROB`) | 61.20 | 0.9200 | `NOT_ROUTED` |

---

## 8. Nueva Skill Implementada: `parquet-contract-audit`

Se implementó la skill autorizada en [.agents/skills/parquet-contract-audit/](file:///c:/Users/angel/Desktop/merkel/federales/.agents/skills/parquet-contract-audit/SKILL.md) junto con sus recursos:
- `parquet_contract_schema.json`: Esquema JSON formal de salida de la auditoría.
- `audit_check_matrix.json`: Matriz de 11 reglas de auditoría (ausencia de `pa.null()`, preservación de `NULL`, unicidad de clave primaria, codificación por diccionario, tamaño de row groups, prohibición de tiny files, hashes distintos).

---

## 9. Implementación Aislada de Fase 1 e Interfaz de Comparación Dual

Se implementó el módulo de persistencia experimental en `src/engine/storage/parquet_v2/`:
- `schemas.py`: Definiciones explícitas PyArrow con `dict_id` (`pa.int32()`) y `dict_cat` (`pa.int8()`).
- `validator.py`: Validador de esquemas, unicidad de grano y restricción física estricta.
- `writer.py`: Escritor Parquet con ordenación segura (`cik, data_cutoff, feature_id`), ZSTD nivel 3 y row groups calibrados.
- `reader.py`: Lector columnar con predicate pushdown por CIK / versión y column pruning.
- `dual_comparator.py`: Interfaz de comparación dual con taxonomía de 6 estados (`MATCH`, `VALUE_MISMATCH`, `STATUS_MISMATCH`, `COVERAGE_MISMATCH`, `INPUT_MISMATCH`, `SCHEMA_ERROR`) y umbral de residual continuo $\le 0.0001$.

**Aislamiento Físico Verificado**:
Todos los artefactos prototipo se generan exclusivamente en:
`data/experimental/parquet_v2/`
Queda terminantemente prohibida cualquier escritura en `data/production/` o modificación de consumidores productivos.

---

## 10. Resultados de Tests Proporcionales

Se implementaron exactamente las 12 pruebas mandatadas por la Dirección en [tests/governance/test_parquet_v2_contracts.py](file:///c:/Users/angel/Desktop/merkel/federales/tests/governance/test_parquet_v2_contracts.py):

| Test | Propósito | Resultado |
| :--- | :--- | :---: |
| `test_cash_conversion_contract_matches_fast_2` | Valida fórmula canónica ponderada FAST 2 y exclusión de mediana legacy | **PASSED** |
| `test_incremental_cash_conversion_contract_is_unambiguous` | Valida 6 guards, ratio continua no acotada y acotamiento en curva | **PASSED** |
| `test_single_step_weight_is_not_redistributed` | Valida preservación de peso no asignado sin redistribución en score primario | **PASSED** |
| `test_scoring_kernel_benchmark_is_not_labeled_end_to_end` | Valida etiquetado riguroso de 4.7k evals/sec como scoring kernel throughput | **PASSED** |
| `test_parquet_schema_has_no_untyped_null_columns` | Valida ausencia absoluta de columnas de tipo `pa.null()` | **PASSED** |
| `test_parquet_null_is_not_zero` | Valida que valores `NULL` no se convierten en `0.0` en lectura/escritura | **PASSED** |
| `test_parquet_grain_is_unique` | Valida que duplicados en clave primaria lanzan `ContractViolationError` | **PASSED** |
| `test_parquet_preserves_cutoff_and_policy_version` | Valida obligatoriedad de `policy_version` y `data_cutoff` | **PASSED** |
| `test_parquet_preserves_status_and_coverage` | Valida preservación de estados y métricas de cobertura | **PASSED** |
| `test_parquet_input_and_output_hashes_are_distinct` | Valida que hashes idénticos en transformación lanzan error de linaje | **PASSED** |
| `test_experimental_writer_does_not_modify_production` | Valida que intentos de escribir fuera de experimental son bloqueados | **PASSED** |
| `test_no_consumer_reads_parquet_v2_yet` | Valida que FAST 2.0.0 productivo no lee Parquet v2 | **PASSED** |

**Resultado Global de la Suite**:
**1,113 tests pasados, 0 fallados en 7.83 segundos.**
(23 tests de gobernanza y contratos + 1,090 tests de validación económica y motores).

---

## 11. Conclusión y Recomendación para Siguiente Etapa

1. **Estado del Proyecto**: Fase 0 (Baseline canónica congelada) y Fase 1 (Contratos Parquet v2, escritor/lector experimental e interfaz dual aislados) han quedado **100% completadas y verificadas**.
2. **Determinación Definitiva**:
   - `CENTRALIZATION_ARCHITECTURAL_DECISION` = `APPROVED`
   - `CENTRALIZATION_IMPLEMENTATION_APPROACH` = `INCREMENTAL_DUAL_CALCULATION`
   - `BIG_BANG_MIGRATION` = `PROHIBITED`
   - `FEDERALES_PARQUET_V2` = `AUTHORIZED_EXPERIMENTAL`
   - `FEDERALES_CANONICAL_AUTHORITY_CHANGE` = `NOT_AUTHORIZED`
3. **Próximo Paso Sometido a Decisión de la Dirección**:
   - Con los contratos, la baseline y el arnés dual listos y probados sin riesgo operativo, la Dirección puede evaluar si autoriza la **Fase 2: Ejecución Real de Dual Calculation por Grupos de Métricas** (iniciando por Layer A: Hechos Normalizados y Discrete Quarters) para verificar convergencia matemática estricta ($\Delta \le 0.0001$) antes de cualquier cambio de autoridad canónica.
