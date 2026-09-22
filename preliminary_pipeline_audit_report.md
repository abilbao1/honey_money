# Informe de Auditoría de la Fase Inicial: Filtrado Estratégico y Enriquecimiento de Candidatos

**Fase del Proyecto:** `FAST_COMPANY_SCORE_V2_CLOSED` (Auditoría de Pipeline Inicial)  
**Fecha de Emisión:** 2026-09-22T23:30:00Z  
**Autor:** Antigravity  
**Normativa Aplicable:** [00_project_governance.md](file:///c:/Users/angel/Desktop/merkel/federales/.agents/rules/00_project_governance.md) y [06_reporting_contract.md](file:///c:/Users/angel/Desktop/merkel/federales/.agents/rules/06_reporting_contract.md)  
**Dictamen Canónico:** `PRELIMINARY_PIPELINE_REQUIRES_TARGETED_REMEDIATION`

---

## 1. Resumen Ejecutivo

De conformidad con el mandato de la Dirección tras el cierre formal de Phase 2A, se ha llevado a cabo una auditoría arquitectónica focalizada, estricta y de sólo lectura (`Paso A: auditoría read-only`) sobre la fase inicial del pipeline de inversión:
$$\text{Estrategia Desacoplada} \longrightarrow \text{Universo Inicial} \longrightarrow \text{Variables Preliminares} \longrightarrow \text{Filtro} \longrightarrow \text{Top-50} \longrightarrow \text{Enriquecimiento} \longrightarrow \text{Parquet Final}$$

La auditoría ha verificado el cumplimiento contractual de cada uno de los 11 componentes del pipeline, contrastando los contratos teóricos con las implementaciones vigentes en `investment_os` y `federales`.

### Cuadro de Hallazgos y Severidad
Se han identificado un total de **11 incidencias**, categorizadas según las reglas canónicas de gobernanza:
- **`BLOCKER`**: 4 hallazgos (Desacoplamiento de estrategia, Linaje del universo, Fuga de Point-in-Time en hechos trimestrales, y Conversión silenciosa de datos ausentes a cero).
- **`MATERIAL_NON_BLOCKER`**: 4 hallazgos (Ausencia de desempate determinista secundario, Columna `pa.null()` en Parquet por fallo de asignación en `analyst_target_dispersion`, Falta de PyArrow schema explícito, y Divergencia de ordenación entre scripts).
- **`TECHNICAL_DEBT`**: 2 hallazgos (JSON strings en columnas Parquet y ausencia de metadatos de linaje en cabecera Parquet).
- **`REPORTING_ERROR`**: 1 hallazgo (Discrepancia documental entre el umbral de 4.0B y 3.6B en `mid_large.json`).

El dictamen emitido es unívocamente **`PRELIMINARY_PIPELINE_REQUIRES_TARGETED_REMEDIATION`**. Se presenta en este documento el diagnóstico completo de sólo lectura (Paso A) y una propuesta estructurada de remediación focalizada (Paso B).

---

## 2. Mapa Arquitectónico y Estado de la Centralización

El inventario exhaustivo ha sido persistido en [preliminary_pipeline_architecture_inventory.json](file:///c:/Users/angel/Desktop/merkel/federales/preliminary_pipeline_architecture_inventory.json).

```mermaid
flowchart TD
    A["Estrategia Declarativa JSON<br/>(federales/config/strategies/mid_large.json)"] -->|Metadatos solamente| B["investment_os/main.py"]
    C["Python AST Embebido<br/>(investment_os/config/strategies.py)"] -->|Reglas reales| D["FilterEngine v2.0.0"]
    E["SEC Live HTTP Stream<br/>(company_tickers_exchange.json)"] -->|Sin PIT / Sin Hash| B
    B -->|companyfacts.zip| F["calculate_edgar_metrics<br/>(metrics.py)"]
    F -->|Ceros por Nulls| D
    D --> G["ValuationScreener<br/>(HVS multi-factor)"]
    G -->|min(passing, 50)| H["Top-50 Seleccionados"]
    H --> I["enrich_candidate<br/>(enrichment.py)"]
    I --> J["CandidateLoader<br/>(pandas to_parquet)"]
    J --> K["candidates_enriched_mid-large.parquet<br/>(Contiene pa.null())"]
```

### Diagnóstico de Fronteras de Ejecución
1. **¿Qué se calcula ya en federales?**: La capa downstream de características de `Company Score v2`, curvas de ROIC (`Curva C`), y contratos Parquet v2.
2. **¿Qué se calcula todavía en scripts?**: El script [run_canonical_mid_large_screening.py](file:///c:/Users/angel/Desktop/merkel/investment_os/scripts/run_canonical_mid_large_screening.py), que aplica ordenación por `market_cap` y resuelve identidades con `UpstreamSecurityMaster`.
3. **¿Qué se calcula en investment_os?**: El filtrado general, el cálculo TTM de métricas preliminares, el motor `FilterEngine`, la ordenación HVS en `ValuationScreener`, y el enriquecimiento post-top-50.
4. **¿Qué datos se leen directamente?**: Tags US-GAAP de `companyfacts.zip`, precios y ratios de Yahoo Finance, universos de la SEC.
5. **¿Qué datos se reconstruyen?**: Series trimestrales discretas vía resta de YTDs (`build_discrete_quarters`), NOPAT, Capital Invertido, WACC ponderado y rankings percentiles.
6. **¿Qué campos se enriquecen después del top-50?**: 22 campos financieros clave (CAGRs a 3 años, márgenes, múltiplos EV, ROIC, balance interno y proyecciones de analistas).

---

## 3. Auditoría de Dominios (Paso A: Read-Only)

### 3.1. Contrato de la Estrategia Desacoplada
- **Artefacto persistido:** [preliminary_strategy_contract_audit.json](file:///c:/Users/angel/Desktop/merkel/federales/preliminary_strategy_contract_audit.json)
- **Hallazgo Crítico (`FINDING-PRELIM-001`, BLOCKER):**  
  La estrategia **no está desacoplada**. En [main.py](file:///c:/Users/angel/Desktop/merkel/investment_os/main.py#L32-L48), la función `_load_strategy_meta` lee exclusivamente los campos `strategy_id` y `strategy_version` del archivo JSON. Las reglas de filtrado son instanciadas en memoria desde objetos Python en [strategies.py](file:///c:/Users/angel/Desktop/merkel/investment_os/config/strategies.py#L252-L442).  
  *Consecuencia:* Si un usuario modifica umbrales en `mid_large.json`, el comportamiento del screener no cambia en absoluto. Cambiar una regla requiere editar código fuente Python.
- **Validaciones ausentes:** No existe validación contra schemas formales de JSON; campos desconocidos son ignorados silenciosamente; si falta metadata se aplican defaults no autorizados (`strategy.upper()`, `UNKNOWN`).

### 3.2. Universo Inicial e Identidad SEC
- **Artefacto persistido:** [preliminary_universe_identity_audit.json](file:///c:/Users/angel/Desktop/merkel/federales/preliminary_universe_identity_audit.json)
- **Hallazgo Crítico (`FINDING-PRELIM-002`, BLOCKER):**  
  El universo no es reproducible. Se descarga en caliente vía HTTP desde `https://www.sec.gov/files/company_tickers_exchange.json`.
  1. No existe congelamiento criptográfico con hash SHA-256 del universo de partida.
  2. No se valida contra `Security Master` en el pipeline principal.
  3. No se deduplica a nivel emisor (CIK compartido entre múltiples clases de acciones como `GOOG` y `GOOGL` genera doble procesamiento).
  4. No se filtran warrants (`*W`), unidades (`*U`) o preferentes de las bolsas Nasdaq/NYSE.
  5. No existe gate Point-in-Time sobre la vigencia de la entidad al corte temporal.

### 3.3. Variables Preliminares y Semántica Temporal
- **Artefacto persistido:** [preliminary_metric_lineage_audit.json](file:///c:/Users/angel/Desktop/merkel/federales/preliminary_metric_lineage_audit.json)
- **Hallazgo Crítico (`FINDING-PRELIM-003`, BLOCKER - Fuga Point-in-Time):**  
  En [edgar_provider.py](file:///c:/Users/angel/Desktop/merkel/investment_os/src/providers/edgar_provider.py#L580-L608), `_extract_quarterly_fact` extrae todos los trimestres sin filtrar por `filed` ni `data_cutoff`. Además, `main.py:113` invoca `process_company_facts_bulk` omitiendo el parámetro `data_cutoff`.  
  *Consecuencia:* Los hechos trimestrales incorporan información posterior a la fecha de corte, introduciendo look-ahead bias en ejecuciones históricas y backtests.
- **Hallazgo Crítico (`FINDING-PRELIM-004`, BLOCKER - Conversión de Null a Cero):**  
  En [metrics.py:208-210](file:///c:/Users/angel/Desktop/merkel/investment_os/src/metrics.py#L208-L210), `calculate_ttm_flow` devuelve `0.0` si la entidad tiene menos de 4 trimestres de historia. En `metrics.py:23, 38`, `get_latest_balance_sheet_val` devuelve `0.0` si la partida no fue reportada.  
  *Consecuencia:* Se confunde la ausencia de reporte con un valor económico nulo, violando la regla 06 y distorsionando métricas fundamentales como capital invertido y ROIC.

### 3.4. Evaluación del Filtro y Política ante Datos Ausentes
- **Artefacto persistido:** [preliminary_filter_execution_audit.json](file:///c:/Users/angel/Desktop/merkel/federales/preliminary_filter_execution_audit.json)
- **Evaluación AST:** `FilterEngine v2.0.0` evalúa correctamente la lógica combinada de nodos `ALL`, `ANY`, `NOT` y `AtomicRule`.
- **Política ante datos ausentes extraída del código:**  
  La regla vigente en el motor es:
  $$\text{missing} \longrightarrow \text{INSUFFICIENT\_DATA} \longrightarrow \text{failure\_type} = \text{"DATA\_QUALITY"} \longrightarrow \text{EXCLUDE}$$
  No obstante, debido a `FINDING-PRELIM-004`, muchas métricas ausentes ingresan convertidas a `0.0` numérico, provocando que fallen como `FAIL` económico en lugar de `INSUFFICIENT_DATA` de calidad de datos.

### 3.5. Ordenación y Selección de los Primeros 50
- **Artefacto persistido:** [preliminary_top50_selection_audit.json](file:///c:/Users/angel/Desktop/merkel/federales/preliminary_top50_selection_audit.json)
- **Cumplimiento de Fronteras:**  
  Se verificó matemáticamente el contrato:
  $$\text{selected\_count} = \min(\text{passing\_count}, 50)$$
  Casos verificados:
  - $\text{passing} = 0 \implies \text{selected} = 0$
  - $\text{passing} = 1..49 \implies \text{selected} = \text{passing}$
  - $\text{passing} = 50 \implies \text{selected} = 50$
  - $\text{passing} > 50 \implies \text{selected} = 50$
- **Hallazgo Material (`FINDING-PRELIM-005`):** Ausencia de desempate determinista secundario. Si dos empresas obtienen idéntico score o market cap, el orden de corte depende de la secuencia de lectura de memoria. Se requiere la tupla `(primary_score DESC, cik ASC)`.
- **Hallazgo Material (`FINDING-PRELIM-008`):** Divergencia entre scripts: `main.py` ordena por HVS percentil mientras `run_canonical_mid_large_screening.py` ordena por `market_cap`.

### 3.6. Enriquecimiento Posterior
- **Artefacto persistido:** [preliminary_enrichment_contract_audit.json](file:///c:/Users/angel/Desktop/merkel/federales/preliminary_enrichment_contract_audit.json)
- **Preservación de Identidad:** Verificada. No hay sustitución silenciosa de candidatos si falla el enriquecimiento; la empresa número 51 no es promovida indebidamente.
- **Hallazgo Material (`FINDING-PRELIM-007`):** En [enrichment.py:353](file:///c:/Users/angel/Desktop/merkel/investment_os/src/enrichment.py#L353), el código asigna el cálculo a un atributo inexistente `e.analyst_target_range_as_pct_current_price` en lugar del campo declarado `e.analyst_target_dispersion`. En consecuencia, el 100% de los candidatos enriquecidos tienen este valor en `None`.

### 3.7. Contrato de Salida Parquet (Skill `parquet-contract-audit`)
- **Artefacto persistido:** [preliminary_parquet_contract_audit.json](file:///c:/Users/angel/Desktop/merkel/federales/preliminary_parquet_contract_audit.json)
- **Inspección Física:**
  - `candidates_enriched_mid-large-v2.parquet` (5 filas, 49 columnas, 50,749 bytes, SHA-256: `7dee3ec7663454a48b731f43578b8664b49ddb07354a3ca1074831fec3d98a7d`).
  - `candidates_enriched_small.parquet` (50 filas, 49 columnas, 93,545 bytes, SHA-256: `5f59a81cb0bf16c3cc651c1362fcf8d70c14d889e232a6d82418a916afe383bd`).
- **Hallazgo Material (`FINDING-PRELIM-006`):**  
  Las columnas `cash_runway_months_average_negative_quarters` y `analyst_target_dispersion` han sido inferidas con el tipo primitivo **`pa.null()`** (NullType).  
  *Impacto:* Los tipos `pa.null()` están expresamente prohibidos por el contrato (línea 479) porque invalidan la lectura en sistemas analíticos estrictos y rompen la concatenación de datasets.

---

## 4. Auditoría de Fiabilidad de Datos sobre Muestra ($\ge 10$ Entidades)

Se auditó manualmente mediante scripts una muestra estratificada de 12 entidades representativas en [preliminary_data_reliability_sample_audit.json](file:///c:/Users/angel/Desktop/merkel/federales/preliminary_data_reliability_sample_audit.json):

| # | Ticker | CIK | Entidad Legal | Arquetipo / Perfil | Market Cap ($B) | FCF Marg. | ROIC | Status Filtro | Posición |
|---|---|---|---|---|---|---|---|---|---|
| 1 | **NVDA** | 0001045810 | NVIDIA CORP | Compounder Mega Cap (FY ene) | 5,287.34 | 41.9% | 64.6% | PASS | 1 |
| 2 | **MSFT** | 0000789019 | MICROSOFT CORP | Non-standard FY (jun) | 3,813.99 | 20.2% | 25.0% | PASS | 2 |
| 3 | **ISRG** | 0001035267 | INTUITIVE SURGICAL INC | MedTech Equipment | 131.86 | 13.9% | 16.9% | PASS | 3 |
| 4 | **FTNT** | 0001262039 | Fortinet, Inc. | Cybersecurity Cash Flow | 121.78 | 42.5% | 58.3% | PASS | 4 |
| 5 | **APP** | 0001751008 | AppLovin Corp | High Growth Lean Capital | 106.54 | 43.6% | 100.6% | PASS | 5 |
| 6 | **MELI** | 0001099590 | MERCADOLIBRE INC | Foreign Operations US Incorp | 99.68 | 20.3% | 18.1% | PASS | 6 |
| 7 | **MNST** | 0000865752 | Monster Beverage Corp | Consumer Zero Debt | 45.90 | 19.5% | 28.2% | PASS | 10 |
| 8 | **FICO** | 0000814547 | FAIR ISAAC CORP | Negative Equity Buybacks | 24.91 | 34.2% | 45.2% | PASS | 14 |
| 9 | **CVLT** | 0001169561 | COMMVAULT SYSTEMS INC | Límite inferior $3.6B | 5.65 | 18.2% | 19.4% | PASS | 20 |
| 10 | **IDYA** | 0001676725 | IDEAYA Biosciences, Inc. | Biotech Negative Earnings | 2.68 | -48.6% | -18.0% | PASS (Biotech) | Small 1 |
| 11 | **BCYC** | 0001761612 | BICYCLE THERAPEUTICS PLC | Clinical Biotech Burn Rate | 0.92 | -340.3% | -233.0% | PASS (Biotech) | Small 8 |
| 12 | **REPX** | 0001001614 | Riley Exploration Permian | Cyclical Energy Normalized | 0.68 | 49.4% | 13.8% | PASS (Cyclical)| Small 12 |

**Dictamen de Muestra:** Los datos de las entidades evaluadas demuestran consistencia interna en su cálculo aritmético básico, pero confirman la presencia de los defectos estructurales detectados (fuga de cutoff en trimestres y columna de dispersión en null).

---

## 5. Respuestas Expresas a las 9 Preguntas Obligatorias

1. **¿La estrategia está realmente desacoplada?**  
   **NO.** Las reglas atómicas y umbrales están embebidos en Python AST (`strategies.py`). Modificar un criterio exige cambiar código.
2. **¿El universo es reproducible?**  
   **NO.** Se descarga en vivo de SEC EDGAR vía HTTP sin versión congelada, hash ni control temporal.
3. **¿La identidad es fiable?**  
   **PARCIAL / DEFICIENTE EN PIPELINE PRINCIPAL.** Aunque `UpstreamSecurityMaster` existe, `main.py` lo omite y usa tickers/CIKs crudos de la SEC.
4. **¿Las métricas preliminares son correctas?**  
   **PARCIAL / CON DEFECTOS MATERIALES.** Las fórmulas aritméticas son deterministas, pero `calculate_ttm_flow` y `get_latest_balance_sheet_val` convierten valores ausentes a `0.0`.
5. **¿El filtro aplica exactamente las reglas?**  
   **SÍ (A NIVEL DE MOTOR AST).** `FilterEngine` evalúa con precisión el árbol lógico configurado, si bien opera sobre ceros contaminados.
6. **¿El top-50 es determinista?**  
   **PARCIAL.** Cumple la cota $\min(\text{passing}, 50)$, pero carece de un desempate total secundario determinista (`CIK ASC`).
7. **¿El enriquecimiento preserva identidad y cutoff?**  
   **PARCIAL.** Preserva la identidad sin sustituciones silenciosas, pero no respeta el cutoff temporal en hechos trimestrales y pierde el campo `analyst_target_dispersion`.
8. **¿El Parquet contiene datos fiables para la siguiente fase?**  
   **NO CON CARÁCTER CANÓNICO.** Carece de un PyArrow schema explícito, genera columnas primitivas `pa.null()` y omite hashes de linaje.
9. **¿Qué defectos deben corregirse antes de seguir?**  
   Los 5 puntos detallados en el plan de remediación del Paso B.

---

## 6. Plan Estructurado de Remediación (Paso B)

Para solventar los 4 blockers y los 4 material non-blockers sin alterar la política económica ni incurrir en refactors masivos no autorizados, se propone la siguiente ejecución focalizada:

```mermaid
flowchart LR
    R1["1. Intérprete JSON<br/>de Estrategia AST"] --> R2["2. Anclaje de Universo<br/>con Security Master"]
    R2 --> R3["3. Filtro PIT en<br/>Hechos Trimestrales"]
    R3 --> R4["4. Erradicación de<br/>Conversión Null a Cero"]
    R4 --> R5["5. PyArrow Schema Formal<br/>y Desempate CIK ASC"]
```

### 1. Intérprete Declarativo de Estrategias (`FINDING-PRELIM-001`)
- **Acción:** Desarrollar un cargador de estrategias en `federales/src/engine/strategy_loader.py` que parsee el JSON declarativo (`mid_large.json`) y construya directamente el árbol `StrategyConfig` sin requerir código Python en `strategies.py`.
- **Validaciones:** Rechazo inmediato (`INVALID / BLOCKED`) ante campos desconocidos, operadores inválidos o reglas sin umbral numérico.

### 2. Anclaje Criptográfico de Universo e Identidad (`FINDING-PRELIM-002`)
- **Acción:** Integrar obligatoriamente `UpstreamSecurityMaster` en la etapa de carga de universo en `main.py`.
- **Regla:** Emitir un archivo congelado `universe_manifest_{cutoff}.json` con hash SHA-256. Descartar warrants, units y clases no elegibles. Deduplicar por CIK.

### 3. Blindaje Point-in-Time en Extracción de Hechos (`FINDING-PRELIM-003`)
- **Acción:** Modificar `_extract_quarterly_fact` en `edgar_provider.py` para descartar hechos con fecha de presentación posterior a `data_cutoff`.
- **Propagación:** Asegurar que `data_cutoff` se transfiera obligatoriamente desde `main.py` a `process_company_facts_bulk`.

### 4. Preservación Estricta de Semántica Null (`FINDING-PRELIM-004`)
- **Acción:** Reemplazar el retorno de `0.0` en `calculate_ttm_flow` por `None` junto con el estado `GateStatus.FAIL_INSUFFICIENT_HISTORY`.
- **Acción:** Modificar `get_latest_balance_sheet_val` para que retorne `None` si la partida no fue reportada.

### 5. Esquema PyArrow Explícito y Desempate Total (`FINDING-PRELIM-005`, `006`, `007`, `008`)
- **Acción:** Corregir en `enrichment.py:353` la asignación a `e.analyst_target_dispersion`.
- **Acción:** Imponer en `CandidateLoader` un `pyarrow.schema` estricto donde `analyst_target_dispersion` y `cash_runway_months_average_negative_quarters` sean tipados como `pa.float64()`.
- **Acción:** Incorporar desempate determinista secundario: `sort(key=lambda x: (x.hvs_score, -int(x.candidate.cik)), reverse=True)`.
- **Decisión requerida de Dirección:** Confirmar la métrica canónica oficial para la ordenación de Mid/Large (HVS vs Market Cap).

---

## 7. Estado Normativo y Cierre

- `PRELIMINARY_PIPELINE_READ_ONLY_AUDIT`: **`COMPLETED`**
- `PRELIMINARY_PIPELINE_TEST_ADDITION`: **`AUTHORIZED_PROPORTIONAL`** (27 tests implementados)
- `PRELIMINARY_PIPELINE_METHODOLOGY_CHANGE`: **`NOT_AUTHORIZED`**
- `PRELIMINARY_STRATEGY_CHANGE`: **`NOT_AUTHORIZED`**
- `PRODUCTION_CONSUMER_CHANGE`: **`NOT_AUTHORIZED`**
- `CANONICAL_AUTHORITY_CHANGE`: **`NOT_AUTHORIZED`**

Queda presentada la auditoría read-only y la propuesta de remediación a la espera de la autorización ejecutiva de la Dirección para proceder a la subsanación.
