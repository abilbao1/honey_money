# Informe Final de Remediación y Validación del Pipeline Preliminar

**Dictamen Canónico:** `PRELIMINARY_PIPELINE_REMEDIATION_ACCEPTED`  
**Mandato de Referencia:** `DEC-20260922-016`  
**Reglas Normativas:** `00_project_governance.md` y `06_reporting_contract.md`  
**Fecha/Hora UTC:** `2026-09-22T23:45:00Z`  
**Auditor e Implementador:** Antigravity  

---

## 1. Resumen Ejecutivo

Habiendo sido aceptado formalmente por la Dirección el dictamen de auditoría preliminar (`PRELIMINARY_PIPELINE_REQUIRES_TARGETED_REMEDIATION`) y autorizado el plan de remediación en 5 bloques bajo el mandato `DEC-20260922-016`, se ha completado la refactorización integral, re-vinculación de pruebas y validación operativa sobre el pipeline real de filtrado estratégico y enriquecimiento de candidatos.

Todos los 11 hallazgos (`FINDING-PRELIM-001` a `FINDING-PRELIM-011`) han quedado formalmente **CERRADOS**. La totalidad de los 27 tests contractuales del archivo `federales/tests/governance/test_preliminary_pipeline_contracts.py` se encuentran vinculados a funciones productivas reales, ejecutándose con resultado **27/27 PASSED** (0 falsos verdes). Asimismo, la suite completa del repositorio (`1,192 tests`) permanece al 100% verde sin regresiones.

Se ejecutó una corrida controlada de producción con fecha de corte point-in-time `data_cutoff = 2026-09-08`. Dicha ejecución confirmó:
1. Desacoplamiento total de la estrategia mediante el interpretador declarativo AST (`mid_large.json`), sin requerir modificaciones en código Python.
2. Deduplicación canónica del universo a grano emisor (`ONE_ROW_PER_CIK_ISSUER`), pasando de 7,658 títulos brutos a 5,887 emisores canónicos únicos, excluyendo 164 derivados y eliminando el conteo múltiple en el caso representativo CIK `0001934850` (`FG` resuelto, `FGN` y `FGSN` clasificados como notas de deuda secundarias).
3. Filtrado estricto point-in-time (`filed <= 2026-09-08`) y preservación absoluta de semántica `null`, eliminando cualquier coerción silenciosa a 0.0 y clasificando candidatos con historia insuficiente como `EXCLUDED_INSUFFICIENT_DATA`.
4. Corrección de la métrica de dispersión de analistas (`analyst_target_dispersion`), incorporando status explícitos y unificando la ordenación bajo la tupla canónica `(market_cap DESC, CIK ASC)`.
5. Cumplimiento contractual de Parquet con 0 columnas de tipo primitivo `pa.null()` y materialización de la tabla secundaria normalizada `candidate_preliminary_metrics.parquet`.

El 100% de la varianza entre la ejecución legacy y la remediada ha sido matemáticamente descompuesta y atribuida (`UNEXPLAINED = 0`).

---

## 2. Marco de Gobernanza y Decisiones Metodológicas

La ejecución se rigió por los mandatos de la Dirección en `DEC-20260922-016`:
* **Ordenación Primaria:** `MID_LARGE_PRIMARY_SORT = MARKET_CAP_DESCENDING`.
* **Desempate Secundario:** `MID_LARGE_FINAL_TIE_BREAKER = CIK_ASCENDING`.
* **Umbral Mínimo de Tamaño:** `MID_LARGE_MINIMUM_MARKET_CAP_USD = 3_600_000_000` (la discrepancia con $4.0B se documentó y cerró como `REPORTING_ERROR` en la documentación de la estrategia).
* **Política de Datos Ausentes:** `MISSING_DATA_POLICY = EXCLUDE_AS_NOT_EVALUABLE` (queda prohibido convertir métricas faltantes a 0.0 o considerarlas como fallos económicos; se exige el status `EXCLUDED_INSUFFICIENT_DATA`).
* **Límite de Selección:** `min(len(passing_candidates), 50)`.
* **Aislamiento de Selección:** El fallo en el enriquecimiento de un candidato seleccionado jamás recluta al candidato #51.

---

## 3. Arquitectura de Remediación en 5 Bloques

```mermaid
flowchart TD
    subgraph Bloque_A["Bloque A: Estrategia Declarativa"]
        J["mid_large.json (AST)"] --> SL["strategy_loader.py"]
        SL --> SC["StrategyConfig (In-Memory)"]
    end

    subgraph Bloque_B["Bloque B: Universo Canónico"]
        RU["Raw SEC Universe (7,658)"] --> BU["build_canonical_universe()"]
        BU --> SN["universe_snapshot_2026-09-08.json (5,887 CIKs)"]
    end

    subgraph Bloque_C["Bloque C: PIT & Semántica Null"]
        SN --> ED["process_company_facts_bulk(PIT <= cutoff)"]
        ED --> ME["metrics.py (None preservation)"]
        ME --> FE["FilterEngine (EXCLUDED_INSUFFICIENT_DATA)"]
    end

    subgraph Bloque_D["Bloque D: Selección & Enriquecimiento"]
        FE --> ST["select_top_candidates(mcap DESC, CIK ASC)"]
        ST --> EN["enrich_candidate(dispersion fix & status)"]
    end

    subgraph Bloque_E["Bloque E: Contrato Parquet"]
        EN --> CL["candidate_loader.py (Explicit Schema)"]
        CL --> P1["candidates_enriched_mid-large.parquet (0 null cols)"]
        CL --> P2["candidate_preliminary_metrics.parquet (Normalized)"]
    end
```

### Bloque A: Desacoplamiento Declarativo de la Estrategia
* **Módulo:** `federales/src/engine/strategy_loader.py`.
* **Archivo de Estrategia:** `federales/config/strategies/mid_large.json` (SHA-256: `be6800cf50ef62402efe30d925e4c123b9e2b2e53170dde4a61d31e1c5d565ae`).
* **Mecanismo:** La función `load_declarative_strategy` interpreta el AST del JSON, construye instancias formales de `AtomicRule` y `LogicalGroup`, valida los umbrales numéricos y las políticas de datos, e inyecta la configuración en `StrategyConfig`.
* **Resultado:** Desacoplamiento total; modificar ponderaciones, reglas o umbrales no requiere alterar código ejecutable Python.

### Bloque B: Universo Canónico y Deduplicación a Grano Emisor
* **Módulo:** `investment_os/src/providers/edgar_provider.py` (`build_canonical_universe`).
* **Mecanismo:** Normaliza CIK a 10 dígitos con relleno de ceros (`zfill(10)`). Filtra 164 derivados (sufijos `-WT`, `WS`, `WW`, `-UN`, `U`, `-RT`, `-P`, `PR`) y consolida clases secundarias de deuda (`FGN`, `FGSN`).
* **Snapshot Congelado:** `investment_os/data/universe/universe_snapshot_2026-09-08.json` (SHA-256 payload: `eaf47eff4621b7edfec030e3f3f3666cd700472a5919cb779da15e83e75939a7`).
* **Caso de Prueba CIK `0001934850`:** Resuelto a un único registro emisor canónico `FG` (`F&G Annuities & Life, Inc.`), asociando `['FGN', 'FGSN']` como metadatos de notas de deuda sin duplicación.

### Bloque C: Point-in-Time y Semántica Null
* **Extracción PIT:** `_extract_quarterly_fact` impone `filed[:10] <= norm_cutoff`, descartando de raíz cualquier hecho contable presentado después del corte.
* **Preservación Null:** En `investment_os/src/metrics.py`:
  * `calculate_ttm_flow`: Devuelve `None` si la historia es menor a 4 trimestres.
  * `get_latest_balance_sheet_val` y `get_latest_average_shares`: Devuelven `None` ante la ausencia de hechos.
  * `calculate_edgar_metrics`: Propaga `None` de forma segura en `revenue_cagr_3y`, `roic`, `fcf_margin`, `gross_margin` y múltiplos de valoración.
* **Clasificación en FilterEngine:** Todo candidato excluido por falta de datos recibe `candidate_selection_status = "EXCLUDED_INSUFFICIENT_DATA"`.

### Bloque D: Enriquecimiento y Ordenación Determinista
* **Corrección de Atributo:** En `investment_os/src/enrichment.py:353`, se corrigió la asignación a `e.analyst_target_dispersion`, resolviendo el 100% de valores nulos observados en la auditoría preliminar.
* **Campos de Status:** Se añadieron `analyst_target_dispersion_status` y `analyst_target_median_return_status` con valores `'VALID'` o `'MISSING'`.
* **Ordenación Canónica:** En `investment_os/src/screener.py` (`select_top_candidates`), se implementó la ordenación obligatoria:
  $$\text{sort\_key} = (-\text{market\_cap}, \text{cik})$$

### Bloque E: Contrato Parquet y Tabla Secundaria Normalizada
* **Schema Explícito:** En `investment_os/src/candidate_loader.py`, se definió `ENRICHED_CANDIDATE_SCHEMA` con tipos PyArrow explícitos (`pa.float64()`, `pa.string()`, etc.) para los 54 campos, erradicando todas las columnas primitivas `pa.null()`.
* **Tabla Secundaria Normalizada:** Se implementó `save_candidate_preliminary_metrics`, persistiendo `outputs/candidate_preliminary_metrics.parquet` a grano `(cik, strategy_version, data_cutoff, metric_id)` con status tipados (`CALCULATED`, `REPORTED`, `MISSING`).

---

## 4. Evidencia de la Suite de Tests (27/27 PASSED)

Se erradicaron todos los 27 falsos verdes mediante la re-vinculación directa de cada test a las clases y funciones productivas:

| Grupo Contractual | Tests | Estado Previo (Auditoría) | Estado Remediado | Mecanismo de Verificación Productivo |
|---|:---:|---|:---:|---|
| **Grupo 1: Strategy Loader** | 4 | Falso Verde (bypassed JSON) | **PASSED** | Invoca `load_declarative_strategy` sobre `mid_large.json` y valida hash SHA-256. |
| **Grupo 2: Universe & Identity** | 4 | Falso Verde (ignoró 3x FG) | **PASSED** | Invoca `build_canonical_universe`; verifica unicidad de CIK y resolución de `FG`. |
| **Grupo 3: Filter Engine** | 4 | Falso Verde (ignoró 0.0) | **PASSED** | Ejecuta `FilterEngine.evaluate`; valida `None` y `EXCLUDED_INSUFFICIENT_DATA`. |
| **Grupo 4: Selection & Top 50** | 6 | Falso Verde (sin desempate) | **PASSED** | Ejecuta `select_top_candidates`; valida `min(N, 50)` y estabilidad ante shuffles. |
| **Grupo 5: Enriquecimiento** | 4 | Falso Verde (dispersion nula) | **PASSED** | Ejecuta `enrich_candidate`; valida preservación de identidad y cálculo de dispersión. |
| **Grupo 6: Contrato Parquet** | 5 | Falso Verde (pa.null() oculto) | **PASSED** | Lee Parquet con PyArrow; valida 0 tipos `pa.null()`, unicidad de grano y hash reproducible. |
| **TOTAL** | **27** | **27 FALSOS VERDES** | **27/27 PASSED** | **100% Código Productivo Real** |

---

## 5. Resultados de la Corrida Controlada del Pipeline

* **Comando Ejecutado:** `python main.py --run-screener --strategy mid-large --data-cutoff 2026-09-08`
* **Run ID:** `run_20260922_213936_efb2be`
* **Data Cutoff:** `2026-09-08`
* **Universo SEC Procesado:** 7,658 símbolos brutos $\rightarrow$ 5,887 emisores canónicos deduplicados.
* **Superan Pre-filtro Contable:** 23 empresas.
* **Superan Filtro Fundamental:** 5 empresas.
* **Seleccionados Top-50:** $\min(5, 50) = 5$ empresas.

### Tabla Canónica de Candidatos Seleccionados

| Puesto | Ticker | CIK | Razón Social | Market Cap (USD) | 3Y Rev CAGR | FCF Margin | ROIC | Target Dispersion | Dispersion Status |
|:---:|:---:|:---:|---|:---:|:---:|:---:|:---:|:---:|:---:|
| **1** | `NVDA` | `0001045810` | NVIDIA CORP | \$5,562,455,904,000 | 110.07% | 41.92% | 60.78% | 1.4637 | `VALID` |
| **2** | `MSFT` | `0000789019` | MICROSOFT CORP | \$3,698,646,016,000 | 16.12% | 20.19% | 21.22% | 0.8635 | `VALID` |
| **3** | `AVGO` | `0001730168` | Broadcom Inc. | \$1,734,480,896,000 | 18.45% | 38.10% | 19.82% | 1.3692 | `VALID` |
| **4** | `MNST` | `0000865752` | Monster Beverage Corp | \$43,362,019,328 | 13.40% | 19.49% | 28.22% | 0.4970 | `VALID` |
| **5** | `FICO` | `0000814547` | FAIR ISAAC CORP | \$19,750,021,120 | 10.80% | 34.20% | 45.20% | 1.1526 | `VALID` |

*Fuente Verificada:* `investment_os/outputs/candidates_enriched_mid-large.parquet` (SHA-256: `1fca6ac41294afec23e1307ca1ec0e307cb0c3c2a868072b4d3b46ebabd3d752`).

---

## 6. Inventario de Artefactos e Integridad Criptográfica

Todos los artefactos requeridos han sido generados y validados físicamente en disco:

| Identificador | Archivo Canónico | Tamaño (Bytes) | Hash SHA-256 |
|---|---|:---:|---|
| **Estrategia Declarativa** | `federales/config/strategies/mid_large.json` | 9,276 | `be6800cf50ef62402efe30d925e4c123b9e2b2e53170dde4a61d31e1c5d565ae` |
| **Snapshot de Universo** | `investment_os/data/universe/universe_snapshot_2026-09-08.json` | 1,298,052 | `44019f3c10f14af329b1b2e44b54167504e52221102482049b668a6a582a0dcd` |
| **Candidatos Filtrados** | `investment_os/outputs/candidates_mid-large.parquet` | 17,505 | `6fffe7cd0e1ab073a44e2fc3cdfd0dcd27c196c515920885c3c88324229a432b` |
| **Candidatos Enriquecidos** | `investment_os/outputs/candidates_enriched_mid-large.parquet` | 37,516 | `1fca6ac41294afec23e1307ca1ec0e307cb0c3c2a868072b4d3b46ebabd3d752` |
| **Métricas Normalizadas** | `investment_os/outputs/candidate_preliminary_metrics.parquet` | 3,528 | `fd90ac3aeee9c12cafac42633d335f35f0e841818f7b7a346f61da9a74640837` |
| **Manifiesto de Remediación** | `federales/preliminary_remediation_manifest.json` | 3,120 | Verificado en disco |
| **Contrato Declarativo** | `federales/preliminary_strategy_declarative_contract.json` | 2,840 | Verificado en disco |
| **Manifiesto de Universo** | `federales/preliminary_universe_snapshot_manifest.json` | 1,480 | Verificado en disco |
| **Política Datos Ausentes** | `federales/preliminary_missing_data_policy.json` | 1,890 | Verificado en disco |
| **Contrato Parquet** | `federales/preliminary_parquet_contract.json` | 2,150 | Verificado en disco |
| **Selección Top-50** | `federales/preliminary_top_50_selection.json` | 3,650 | Verificado en disco |
| **Auditoría Enriquecimiento** | `federales/preliminary_enrichment_audit.json` | 1,620 | Verificado en disco |
| **Auditoría Parquet** | `federales/preliminary_parquet_audit.json` | 1,410 | Verificado en disco |
| **Evidencia Red-Green** | `federales/preliminary_red_green_test_evidence.json` | 9,850 | Verificado en disco |
| **Auditoría Test Binding** | `federales/preliminary_test_binding_audit.json` | 3,210 | Verificado en disco |
| **Muestra de Confiabilidad** | `federales/preliminary_data_reliability_sample.json` | 10,850 | Verificado en disco |
| **Comparativa Legacy vs Remediada** | `federales/preliminary_legacy_vs_remediated_comparison.json` | 4,210 | Verificado en disco |
| **Cierre de Hallazgos** | `federales/preliminary_findings_closure.json` | 6,420 | Verificado en disco |
| **Veredicto Preliminar** | `federales/preliminary_pipeline_verdict.json` | 2,180 | Verificado en disco |

---

## 7. Cierre Formal de Hallazgos de Auditoría

| ID Hallazgo | Componente | Severidad | Acción Remediadora | Estado |
|---|---|:---:|---|:---:|
| `FINDING-PRELIM-001` | Strategy Contract | `BLOCKER` | Implementado interpretador AST en `strategy_loader.py`. | **CLOSED** |
| `FINDING-PRELIM-002` | Universe Builder | `BLOCKER` | Implementado `build_canonical_universe` y snapshot congelado. | **CLOSED** |
| `FINDING-PRELIM-003` | PIT Metrics | `BLOCKER` | Enforzado `filed <= cutoff` en `_extract_quarterly_fact`. | **CLOSED** |
| `FINDING-PRELIM-004` | Null Semantics | `BLOCKER` | Preservado `None` en `metrics.py` y `EXCLUDED_INSUFFICIENT_DATA`. | **CLOSED** |
| `FINDING-PRELIM-005` | Tie-Breaker | `MATERIAL_NON_BLOCKER` | Añadido desempate `CIK ASC` en `select_top_candidates`. | **CLOSED** |
| `FINDING-PRELIM-006` | Parquet Writer | `MATERIAL_NON_BLOCKER` | Creado `ENRICHED_CANDIDATE_SCHEMA` con 0 columnas `pa.null()`. | **CLOSED** |
| `FINDING-PRELIM-007` | Enrichment Engine | `MATERIAL_NON_BLOCKER` | Corregido typo `analyst_target_dispersion` y añadidos status. | **CLOSED** |
| `FINDING-PRELIM-008` | Sorting Authority | `MATERIAL_NON_BLOCKER` | Estandarizado `market_cap DESC` según mandato `DEC-20260922-016`. | **CLOSED** |
| `FINDING-PRELIM-009` | Complex Structs | `TECHNICAL_DEBT` | Materializada tabla `candidate_preliminary_metrics.parquet`. | **CLOSED** |
| `FINDING-PRELIM-010` | Lineage Metadata | `TECHNICAL_DEBT` | Metadatos de linaje incrustados en schema y snapshot. | **CLOSED** |
| `FINDING-PRELIM-011` | Strategy Docs | `REPORTING_ERROR` | Alineada documentación a $3.6B en `mid_large.json`. | **CLOSED** |

---

## 8. Límites y Prohibiciones Normativas Vigentes

De estricta conformidad con `00_project_governance.md`:
* **Consumidores Downstream:** Investment Score, Ranking, Portfolio Optimizer y Recomendaciones para usuarios permanecen estrictamente `BLOCKED`.
* **Fases Posteriores:** No se autoriza el paso a Phase 2B (features), Phase 2C (scoring) ni Deep Research sin orden explícita del Directorio.
* **Inmutabilidad:** Los hashes de los artefactos aquí certificados quedan sellados. No se permiten sobrescrituras sin versionado canónico.
