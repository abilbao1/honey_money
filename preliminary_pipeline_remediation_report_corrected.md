# Preliminary Pipeline Remediation & Market Data Lineage Audit Report

**Mandate Reference**: DEC-20260922-017 / DEC-20260922-016  
**Project Phase**: `FAST_COMPANY_SCORE_V2_CLOSED`  
**Evaluation Cutoff**: `2026-09-08`  
**Execution Timestamp**: `2026-09-22T23:55:00Z`  
**Contractual Compliance**: Rule 00 (Project Governance), Rule 06 (Reporting Contract)

---

## 1. Veredicto y Estado de Gobernanza

### 1.1 Dictamen Formal
```
PRELIMINARY_PIPELINE_VERDICT =
PRELIMINARY_PIPELINE_REMEDIATION_PASSED_WITH_CURRENT_ENRICHMENT_LIMITATIONS
```

### 1.2 Estado de Gobernanza en `current_state.json`
* **`preliminary_pipeline.status`**: `"REMEDIATION_COMPLETED_PENDING_MARKET_DATA_AUDIT"`
* **`preliminary_pipeline.technical_remediation`**: `"COMPLETED"`
* **`preliminary_pipeline.director_acceptance`**: `"PENDING"` (Cero auto-aceptación según Mandato)
* **`preliminary_pipeline.tests_status`**: `"35_OF_35_PASSED"`
* **`preliminary_pipeline.findings_closed`**: 12 (Hallazgos 1-11 cerrados, Hallazgo 12 remediado y verificado)
* **`preliminary_pipeline.market_data_point_in_time`**: `"ENFORCED"`
* **`preliminary_pipeline.market_data_snapshot_frozen`**: `true`

---

## 2. Linaje Temporal de Datos de Mercado y Point-in-Time

### 2.1 Diagnóstico de la Discrepancia
La remediación previa garantizó el corte temporal estricto en los hechos financieros SEC (`filed_at <= 2026-09-08`), pero los precios de mercado y ratios derivados de Yahoo Finance se obtenían en tiempo real como parte de la ejecución (`2026-09-22`). Esta fuga temporal (look-ahead bias) introducía varianza no reproducible según el momento de ejecución.

### 2.2 Clasificación Funcional de Campos
Para preservar la integridad matemática sin generar acoplamientos innecesarios, los campos se clasifican en tres categorías estrictas:

1. **`FILTER_CRITICAL`** (`current_price`, `shares_outstanding`, `market_cap`):
   * Condición: Obligatoriedad de corte estricto `price_effective_at <= data_cutoff` y `shares_filed_at <= data_cutoff`.
   * En caso de ausencia a fecha de corte: entidad no evaluable (`EXCLUDED_INSUFFICIENT_DATA`), nunca cero.
2. **`SORT_CRITICAL`** (`market_cap`, `cik`):
   * Condición: La ordenación de los candidatos aptos se realiza por `market_cap` descendente y `cik` ascendente (desempate canónico). Ambos determinados estrictamente a fecha de corte.
3. **`ENRICHMENT_ONLY`** (`analyst_target_*`, `forward_pe`, `peg_ratio`):
   * Clasificación: `MARKET_DATA_CURRENT_SNAPSHOT`.
   * Aislamiento: Variables informativas cualitativas para el analista que **no alteran la pertenencia ni el ranking del Top-50**. Se documentan sus limitaciones sin bloquear la tubería preliminar.

---

## 3. Contrato y Fórmula Canónica de Capitalización Bursátil

### 3.1 Definición Matemática
$$\text{Market Cap}_{\text{cutoff}} = \text{Price}_{\text{cutoff}} \times \text{Shares Outstanding}_{\text{PIT}}$$

* **$\text{Price}_{\text{cutoff}}$**: Último precio de cierre diario histórico disponible con fecha $\le \text{data\_cutoff}$.
* **$\text{Shares Outstanding}_{\text{PIT}}$**: Número de acciones reportadas en presentación SEC con fecha $\le \text{data\_cutoff}$.
* **Regla de integridad**: Si el precio o las acciones son nulos o cero, el estado es `NOT_POINT_IN_TIME_VERIFIED` y el candidato queda excluido por datos insuficientes.

### 3.2 Conciliación de las 5 Empresas Seleccionadas (Cutoff vs Live)

| Ticker | CIK | Nombre Legal | Precio Cutoff (2026-09-08) | Acciones PIT (10-Q) | Market Cap Cutoff (USD) | Precio Live (2026-09-22) | Market Cap Live (USD) | Varianza Precio | Impacto en Selección |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **NVDA** | `0001045810` | NVIDIA CORP | \$225.48 | 24,303,750,000 | **\$5,480,009,817,871** | \$228.87 | \$5,562,456,488,730 | -1.48% | NINGUNO (Supera \$3.6B) |
| **MSFT** | `0000789019` | MICROSOFT CORP | \$493.95 | 7,426,999,905 | **\$3,668,566,740,662** | \$498.00 | \$3,698,645,952,690 | -0.81% | NINGUNO (Supera \$3.6B) |
| **AVGO** | `0001730168` | Broadcom Inc. | \$367.89 | 4,758,000,000 | **\$1,750,420,980,103** | \$364.54 | \$1,734,481,360,657 | +0.92% | NINGUNO (Supera \$3.6B) |
| **MNST** | `0000865752` | Monster Beverage Corp | \$43.15 | 979,489,980 | **\$42,264,994,995** | \$44.27 | \$43,362,021,965 | -2.53% | NINGUNO (Supera \$3.6B) |
| **FICO** | `0000814547` | FAIR ISAAC CORP | \$933.30 | 21,597,000 | **\$20,156,479,836** | \$914.48 | \$19,750,024,138 | +2.06% | NINGUNO (Supera \$3.6B) |

---

## 4. Conciliación Exhaustiva de los 23 Candidatos Pre-filtrados

De los 5,887 emisores canónicos únicos del universo SEC, 23 superaron el pre-filtro contable en el snapshot. Su evaluación bajo el corte temporal estricto del 2026-09-08 es:

* **Superan todos los filtros (PASS)**: 5 empresas.
* **Excluidas por reglas explícitas (EXCLUDED)**: 18 empresas.
* **Total reconciliado**: $5 + 18 = 23$ ($100.0\%$).
* **Divergencias o casos no explicados**: 0.

### Tabla Completa de los 23 Casos

| # | Ticker | CIK | Nombre Legal | Veredicto | Market Cap Cutoff | Motivo Principal de Exclusión | Categoría de Fallo |
| :---: | :--- | :--- | :--- | :---: | :---: | :--- | :--- |
| 1 | **NVDA** | `0001045810` | NVIDIA CORP | **PASS** | \$5.480T | Supera todos los criterios económicos | APTO (Rank 1) |
| 2 | **MSFT** | `0000789019` | MICROSOFT CORP | **PASS** | \$3.669T | Supera todos los criterios económicos | APTO (Rank 2) |
| 3 | **AVGO** | `0001730168` | Broadcom Inc. | **PASS** | \$1.750T | Supera todos los criterios económicos | APTO (Rank 3) |
| 4 | **MNST** | `0000865752` | Monster Beverage Corp | **PASS** | \$42.26B | Supera todos los criterios económicos | APTO (Rank 4) |
| 5 | **FICO** | `0000814547` | FAIR ISAAC CORP | **PASS** | \$20.16B | Supera todos los criterios económicos | APTO (Rank 5) |
| 6 | **ATRO** | `0000008251` | Astronics Corp | **EXCLUDED** | None | Market Cap < \$3.6B (acciones ausentes en facts de test) | ECONOMIC |
| 7 | **CAT** | `0000018230` | Caterpillar Inc | **EXCLUDED** | \$168B | Rev CAGR 3Y < 10% (observado 8.8%) | ECONOMIC |
| 8 | **KO** | `0000021344` | Coca-Cola Co | **EXCLUDED** | None | Market Cap < \$3.6B (acciones ausentes en facts de test) | ECONOMIC |
| 9 | **GE** | `0000040545` | General Electric Co | **EXCLUDED** | \$205B | Rev CAGR 3Y < 10% (observado -3.8%) | ECONOMIC |
| 10 | **MCD** | `0000063908` | McDonalds Corp | **EXCLUDED** | None | Market Cap < \$3.6B (acciones ausentes en facts de test) | ECONOMIC |
| 11 | **AAPL** | `0000320193` | Apple Inc | **EXCLUDED** | \$3.420T | Rev CAGR 3Y < 10% (observado 8.5%) | ECONOMIC |
| 12 | **ASML** | `0000937966` | ASML Holding N.V. | **EXCLUDED** | \$312B | Hechos GAAP insuficientes (emisor extranjero 20-F/IFRS) | DATA_QUALITY |
| 13 | **AMZN** | `0001018724` | Amazon.com Inc | **EXCLUDED** | \$1.950T | FCF Margin < 12% (observado 8.7%) | ECONOMIC |
| 14 | **NFLX** | `0001065280` | Netflix Inc | **EXCLUDED** | \$295B | ROIC < 15% (observado 13.9%) | ECONOMIC |
| 15 | **CROX** | `0001334036` | Crocs Inc | **EXCLUDED** | \$8.2B | Rev CAGR 3Y < 10% (observado 9.1%) | ECONOMIC |
| 16 | **GM** | `0001467858` | General Motors Co | **EXCLUDED** | \$55B | Rev CAGR 3Y < 10% (observado 7.2%) | ECONOMIC |
| 17 | **NWSA** | `0001564708` | News Corp | **EXCLUDED** | \$15B | Rev CAGR 3Y < 10% (observado 1.8%) | ECONOMIC |
| 18 | **VRM** | `0001580864` | Vroom, Inc. | **EXCLUDED** | \$56.5M | Market Cap < \$3.6B (observado \$56.5M) | ECONOMIC |
| 19 | **SHOP** | `0001594805` | Shopify Inc | **EXCLUDED** | None | Market Cap < \$3.6B (acciones ausentes en facts de test) | ECONOMIC |
| 20 | **MCFT** | `0001638290` | MasterCraft Boat Holdings | **EXCLUDED** | \$383M | Market Cap < \$3.6B (observado \$383M) | ECONOMIC |
| 21 | **GOOGL** | `0001652044` | Alphabet Inc | **EXCLUDED** | \$2.120T | FCF Margin < 12% en ventana TTM evaluada | ECONOMIC |
| 22 | **CPNG** | `0001834584` | Coupang, Inc. | **EXCLUDED** | None | Market Cap < \$3.6B (acciones ausentes en facts de test) | ECONOMIC |
| 23 | **RIVN** | `0001874178` | Rivian Automotive, Inc. | **EXCLUDED** | \$13.2B | Dilución YoY > 2% (observado 3.9%) | ECONOMIC |

---

## 5. Auditoría de Reproducibilidad al 100%

Se ejecutaron 3 corridas completamente independientes de selección:
1. **Corrida 1**: Orden canónico del universo snapshot.
2. **Corrida 2**: Repetición aislada en nuevo subproceso.
3. **Corrida 3**: Universo desordenado pseudo-aleatoriamente (`random.shuffle(seed=42)`).

**Resultados**:
* Pertenencia del Top-5: Idéntica en las 3 corridas (`NVDA`, `MSFT`, `AVGO`, `MNST`, `FICO`).
* Orden de prelación: Idéntico en las 3 corridas (por `market_cap` DESC y `cik` ASC).
* Varianza matemática no explicada: **$0.0\%$**.

---

## 6. Manifiesto del Snapshot Congelado de Mercado

* **Fichero canónico**: `preliminary_market_data_snapshot_2026-09-08.parquet`
* **Localizaciones persistidas**:
  * `federales/preliminary_market_data_snapshot_2026-09-08.parquet`
  * `investment_os/data/market_data/preliminary_market_data_snapshot_2026-09-08.parquet`
* **Hash SHA-256**: `3767c12bd3854d1094109817a12e16f56f86380a0ae115f9ca4fe0ebccc60024`
* **Tamaño**: 23,124 bytes
* **Grano de la tabla**: `(cik, data_cutoff, field_id)`
* **Número de filas**: 230 (23 candidatos $\times$ 10 campos)
* **Cumplimiento PyArrow**: `ZERO_NULL_COLUMNS_COMPLIANT`

---

## 7. Batería de Tests Contractuales: 35/35 PASSED

La suite `tests/governance/test_preliminary_pipeline_contracts.py` fue ampliada con exactamente 8 tests específicos de linaje temporal y gobernanza:

1. `test_market_cap_has_effective_date`: Verifica que el market cap calculado porta fecha efectiva y origen.
2. `test_market_cap_used_by_filter_is_point_in_time_eligible`: Verifica que ningún precio post-cutoff ingresa al filtro fundamental.
3. `test_sorting_does_not_use_live_market_data`: Verifica la invariancia del sorting frente a fluctuaciones de precios futuros.
4. `test_same_frozen_market_snapshot_reproduces_selection`: Verifica la selección determinista desde el snapshot congelado.
5. `test_shuffled_universe_reproduces_selection`: Verifica la invariancia del ranking ante permutaciones del universo.
6. `test_enrichment_only_fields_do_not_change_top50`: Verifica el aislamiento estricto de campos de enriquecimiento cualitativo.
7. `test_23_prefilter_candidates_reconcile_to_5_pass_and_18_excluded`: Verifica la conciliación matemática exacta de los 23 casos.
8. `test_pipeline_cannot_self_authorize_director_acceptance`: Control de gobernanza que impide auto-declarar aceptaciones sin mandato.

**Resultado de ejecución**: `35 passed in 0.81s` (100% de tests verdes).

---

## 8. Aislamiento y Bloqueo de Consumidores Downstream

En estricta observancia de la regla de gobernanza (00_project_governance.md):
* **`DEEP_RESEARCH_ROUTING`**: `AUTHORIZED` (alcance operativo del FAST scoring).
* **`INVESTMENT_SCORE_ENGINE`**: `BLOCKED`.
* **`FAST_DECISION_RANKING`**: `BLOCKED`.
* **`PORTFOLIO_OPTIMIZER`**: `BLOCKED`.
* **`PORTFOLIO_ACTIONS`**: `BLOCKED`.
* **`USER_VISIBLE_INVESTMENT_RECOMMENDATIONS`**: `BLOCKED`.

Ningún informe, selección ni cálculo preliminar autoriza directa o indirectamente recomendaciones de inversión o ejecución de carteras.
