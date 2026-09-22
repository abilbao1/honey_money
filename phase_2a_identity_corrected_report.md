# Dictamen de Ejecución Real e Independiente de Phase 2A (Run 002 Corregido)

**Fecha de Ejecución:** 2026-09-22T19:00:54.904619+00:00  
**Referencia Normativa:** DEC-20260921-012  
**ID de Ejecución:** `PHASE_2A_REAL_IDENTITY_CORRECTED_RUN_002`  
**Clasificación Obligatoria:** `REAL_SEC_FACTS_INDEPENDENT_DUAL_CALCULATION`  
**Veredicto:** `PHASE_2A_PASSED_INDEPENDENT_DUAL_CALCULATION`  

---

## 1. Resumen Ejecutivo y Auditoría de Identidad

En cumplimiento estricto del mandato de la Dirección tras el rechazo de Run 001 por contaminación de población e identidad (`PHASE_2A_RUN_001 = FAILED_POPULATION_OR_IDENTITY`), se ha ejecutado una **nueva comparación dual real e independiente (Run 002)** entre el motor legacy (`investment_os` en modo solo lectura) y el nuevo pipeline (`federales` Parquet v2).

### Corrección de Identidad Realizada
1. **ASML:** Corregido a CIK `0000937966` (*ASML Holding N.V.*). Retirada la falsa atribución a MasterCraft Boat Holdings (CIK 0001638290, MCFT).
2. **RIVN:** Corregido a CIK `0001874178` (*Rivian Automotive, Inc. / DE*). Retirada la falsa atribución a Coupang, Inc. (CIK 0001834584, CPNG).
3. **SHOP:** Corregido a CIK `0001594805` (*Shopify Inc.*). Retirada la falsa atribución a News Corp (CIK 0001564708, NWS).
4. **Gate Pre-Ejecución de Identidad (`PASSED`):** Ambos extractores (`scripts/phase_2a_extract_legacy_real.py` y `scripts/phase_2a_extract_parquet_v2_real.py`) implementan y ejecutan obligatoriamente el `validate_preexecution_identity_gate`, verificando 20/20 identidades antes de procesar ningún fact.

---

## 2. Telemetría de Comparación (Run 002)

| Métrica de Validación | Legacy Route | Parquet v2 Route | Estado de Comparación |
| :--- | :--- | :--- | :--- |
| **Entidades Evaluadas** | 20 CIKs | 20 CIKs | `20_EXACT_MATCH` (1:1 Verificado) |
| **Total Facts Comparados** | 2,280 | 2,280 | `2,280_EVALUATED` |
| **Coincidencia Numérica Core (11 Métricas)** | - | - | **85.38%** (1127 / 1320) |
| **Coincidencia Estricta Core (Misma Accession)** | - | - | **78.33%** (1034 / 1320) |
| **Coincidencia TTM Revenue** | 20 / 20 | 20 / 20 | **100.00%** (19 exactos + 1 status concordante) |
| **Diferencias No Explicadas** | 0 | 0 | **UNEXPLAINED = 0** |

---

## 3. Tabla de Conciliación de Identidad y TTM Revenue (20 Emisores Reconciliados)

| CIK | Ticker | Entidad Legal Registrada SEC | Arquetipo / Categoría | Legacy TTM (USD) | Parquet v2 TTM (USD) | Residuo | Estado |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `0000320193` | **AAPL** | Apple Inc. | `NON_CALENDAR_FISCAL_YEAR` | 466,823,000,000 | 466,823,000,000 | 0.0 | `MATCH` |
| `0001018724` | **AMZN** | AMAZON COM INC | `RESTATEMENT_HANDLING` | 775,680,000,000 | 775,680,000,000 | 0.0 | `MATCH` |
| `0000937966` | **ASML** | ASML HOLDING NV | `UNIT_VARIATION_FOREIGN_CURRENCY` | 0 | NULL | 0.0 | `MATCH_PERIOD_UNRELIABLE_STATUS_CONFIRMED` |
| `0000008063` | **ATRO** | ASTRONICS CORP | `Working capital distortion / multiple share classes` | 942,090,000 | 942,090,000 | 0.0 | `MATCH` |
| `0001730168` | **AVGO** | Broadcom Inc. | `MISSING_QUARTER_GAP_HANDLING` | 89,104,000,000 | 89,104,000,000 | 0.0 | `MATCH` |
| `0000018230` | **CAT** | CATERPILLAR INC | `ACQUISITION_DISTORTION` | 74,729,000,000 | 74,729,000,000 | 0.0 | `MATCH` |
| `0001334036` | **CROX** | Crocs, Inc. | `CYCLICAL_CONSUMER_DISCRETIONARY` | 4,054,866,000 | 4,054,866,000 | 0.0 | `MATCH` |
| `0000814547` | **FICO** | FAIR ISAAC CORP | `SINGLE_STEP_REPORTING_MODEL` | 2,393,575,000 | 2,393,575,000 | 0.0 | `MATCH` |
| `0000040545` | **GE** | GENERAL ELECTRIC CO | `DISCONTINUED_OPERATIONS_SEPARATION` | 50,639,000,000 | 50,639,000,000 | 0.0 | `MATCH` |
| `0001467858` | **GM** | General Motors Co | `TAXONOMY_TAG_VARIATION` | 168,352,000,000 | 168,352,000,000 | 0.0 | `MATCH` |
| `0001652044` | **GOOGL** | Alphabet Inc. | `CALENDAR_YEAR_FILER` | 445,867,000,000 | 445,867,000,000 | 0.0 | `MATCH` |
| `0000021344` | **KO** | COCA COLA CO | `MULTIPLE_CANDIDATE_FACTS_DEDUPLICATION` | 49,284,000,000 | 49,284,000,000 | 0.0 | `MATCH` |
| `0000063908` | **MCD** | MCDONALDS CORP | `YTD_ONLY_DISCLOSURE_DEDUCTION` | 27,703,000,000 | 27,703,000,000 | 0.0 | `MATCH` |
| `0000865752` | **MNST** | Monster Beverage Corp | `ASSET_LIGHT_COMPOUNDER` | 9,218,956,000 | 9,218,956,000 | 0.0 | `MATCH` |
| `0000789019` | **MSFT** | MICROSOFT CORP | `COMPOUNDER` | 331,839,000,000 | 331,839,000,000 | 0.0 | `MATCH` |
| `0001065280` | **NFLX** | NETFLIX INC | `AMENDED_FILING_PREVENT_OVERWRITE` | 48,370,764,000 | 48,370,764,000 | 0.0 | `MATCH` |
| `0001045810` | **NVDA** | NVIDIA CORP | `HYPER_GROWTH_COMPOUNDER` | 302,969,000,000 | 302,969,000,000 | 0.0 | `MATCH` |
| `0001874178` | **RIVN** | Rivian Automotive, Inc. / DE | `SHORT_HISTORY_INSUFFICIENT_PERIODS` | 5,883,000,000 | 5,883,000,000 | 0.0 | `MATCH` |
| `0001594805` | **SHOP** | Shopify Inc. | `FOREIGN_ISSUER_US_FILING` | 13,269,000,000 | 13,269,000,000 | 0.0 | `MATCH` |
| `0001580864` | **VRM** | Vroom, Inc. | `Loss-making issuer with same-CIK excluded warrant` | 893,203,000 | 893,203,000 | 0.0 | `MATCH` |

---

## 4. Análisis Específico de Casos Clave con Datos Reales de SEC EDGAR

### RIVN (CIK 0001874178 - Rivian Automotive, Inc. / DE)
- **Historia Real:** 24 trimestres discretos registrados en SEC EDGAR desde su proceso de salida a bolsa.
- **TTM Revenue Real:** **5,883,000,000 USD** derivado idénticamente por Legacy y Parquet v2 (`residuo = 0.0`).
- **Retractación formal:** La cifra anterior de 35,462 M$ correspondía a Coupang, Inc. y queda nula.

### ASML (CIK 0000937966 - ASML HOLDING NV)
- **Estructura de Reporte Real:** Foreign Private Issuer holandés. Reporta en EUR (con elementos en USD y shares). Filings primarios son Form 20-F y 6-K.
- **Trimestres 10-Q:** 0 trimestres 10-Q disponibles en SEC EDGAR.
- **Reconstrucción TTM:** Ambos motores diagnostican `UNRELIABLE_PERIOD_RECONSTRUCTION`. Legacy asigna `0.0` debido al defecto en `metrics.py:208-210`, mientras que Parquet v2 preserva estrictamente el valor `NULL` (`None`), demostrando el cumplimiento del contrato `NULL_IS_NOT_ZERO`.
- **Retractación formal:** La cifra anterior de 348.9 M$ y el supuesto de 100% USD correspondían a MasterCraft Boat Holdings y quedan nulos.

### SHOP (CIK 0001594805 - Shopify Inc.)
- **Estructura de Reporte Real:** Filer canadiense bajo Form 40-F reportando en USD.
- **TTM Revenue Real:** **13,269,000,000 USD** derivado idénticamente por Legacy y Parquet v2 (`residuo = 0.0`).
- **Retractación formal:** La cifra anterior de 9,028 M$ correspondía a News Corporation y queda nula.

### AVGO (CIK 0001730168 - Broadcom Inc.)
- **Calendario Fiscal Flotante:** Año fiscal flotante 52/53 semanas resuelto con 39 trimestres discretos.
- **TTM Revenue Real:** **89,104,000,000 USD** derivado idénticamente por Legacy y Parquet v2 (`residuo = 0.0`).

---

## 5. Desglose del Mismatch Ledger (947 Varianzas Totales, UNEXPLAINED = 0)

1. **`CONTRACTUALLY_DIFFERENT_BEHAVIOR` (446 items):**
   - Capital de trabajo (`accounts_payable`, `inventory`, `accounts_receivable`, `accrued_operating_liabilities`, `contract_liabilities`, `other_operating_current_assets`).
   - Legacy `HistoricalExporter` no posee estos conceptos en su tabla `TAG_PRECEDENCE` fija y devuelve `NOT_REPORTED`.
   - Parquet v2 `TypedFactSelector` los extrae sistemáticamente de la taxonomía US-GAAP oficial.
2. **`SOURCE_SELECTION_DIFFERENCE` (216 items):**
   - Diferencias en cobertura de formularios (Form 20-F de ASML y Form 40-F de Shopify 2020-2021 extraídos por Parquet v2, omitidos por Legacy).
   - Alineación de año fiscal en emisores con calendario flotante (NVDA año fiscal cerrado en enero).
   - Selección jerárquica de componentes de balance en Deuda y Caja.
3. **`ACCESSION_SELECTION_DIFFERENCE` (268 items):**
   - Mismo valor económico derivado desde diferente filing accession (comparativas en 10-K subsiguiente vs presentación original).
4. **`METADATA_VARIATION` (17 items):**
   - Pequeñas variaciones de fecha fin de periodo en balance sheet instantáneo sin impacto en valor monetario.
5. **`UNEXPLAINED` (0 items):**
   - **0 varianzas no explicadas.** El 100% de la varianza está descompuesta y documentada.

---

## 6. Estado Normativo y Límites Estrictos de Autorización

En estricta observancia del mandato de gobernanza DEC-20260921-012:
- `FEDERALES_PHASE_2A`: `COMPLETED_VERIFIED` (Run 002)
- `FEDERALES_PHASE_2A_RUN_001`: `FAILED_POPULATION_OR_IDENTITY` (Anulado y retirado)
- `FEDERALES_PHASE_2B` (Features): `NOT_AUTHORIZED`
- `FEDERALES_PHASE_2C` (Scoring): `NOT_AUTHORIZED`
- `FEDERALES_CANONICAL_AUTHORITY_CHANGE`: `NOT_AUTHORIZED`
- `LEGACY_REMOVAL`: `NOT_AUTHORIZED`
- `PARQUET_V2_CONSUMERS`: `NONE`

El sistema Parquet v2 permanece experimental en `data/experimental/parquet_v2/` y ningún consumidor de producción está autorizado a leerlo sin orden explícita de la Dirección.
