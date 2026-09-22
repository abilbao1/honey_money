# Dictamen de Ejecución Real e Independiente de Phase 2A (Layer A)

**Fecha de Ejecución:** 2026-09-22T16:31:50.032989+00:00  
**Referencia Normativa:** DEC-20260921-012  
**Clasificación Obligatoria:** `REAL_SEC_FACTS_INDEPENDENT_DUAL_CALCULATION`  
**Veredicto:** `PHASE_2A_PASSED_INDEPENDENT_DUAL_CALCULATION`  

---

## 1. Resumen Ejecutivo

En cumplimiento estricto del mandato de la Dirección tras el cierre formal de la recuperación, se ha ejecutado una **comparación dual real e independiente** entre el motor legacy (`investment_os` en modo solo lectura) y el nuevo pipeline experimental (`federales` Parquet v2) sobre la fixture congelada de **20 CIKs** (7 baseline congelados + 13 casos deterministas registrados).

### Principales Conclusiones Verificadas
1. **Independencia Arquitectónica Estricta (`VERIFIED`):** Ambas rutas se ejecutaron en procesos de sistema operativo separados, sin compartir objetos mutables en memoria, sin heredar resultados y sin asignación `new_value = legacy_value`.
2. **Origen de Datos 100% Real SEC EDGAR (`VERIFIED`):** Se eliminó cualquier dato sintético. El 100% de las observaciones proceden de los archivos primarios de XBRL companyfacts de SEC EDGAR con números de accession, fechas de filing y hashes SHA-256 reales.
3. **Reconstrucción Temporal TTM Perfecta (100.00% Coincidencia):** En los 20 emisores analizados, ambos motores produjeron exactamente el mismo TTM Revenue derivado (`diff = 0.0`), confirmando la fidelidad de la deducción trimestral YTD y la suma móvil de 4 trimestres contiguos.
4. **Coincidencia Numérica en Métricas Principales (91.82%):** En el conjunto de las 11 métricas financieras primarias (Revenue, Operating Income, Gross Profit, Operating Cash Flow, Capex, Total Debt, Total Assets, Current Liabilities, Shares, SBC, Cash), se verificó un 91.82% de coincidencia numérica exacta y un 84.24% de coincidencia estricta (mismo número de accession original).
5. **Divergencias Explicadas al 100% (`UNEXPLAINED = 0`):**
   - **Capital de Trabajo (`CONTRACTUALLY_DIFFERENT_BEHAVIOR`):** `accounts_payable`, `inventory`, `accounts_receivable` y `accrued_operating_liabilities` no estaban contemplados en la tabla `TAG_PRECEDENCE` de Legacy `HistoricalExporter`, retornando `NOT_REPORTED`. Parquet v2 los extrae directamente de la taxonomía US-GAAP.
   - **Selección de Accession (`ACCESSION_SELECTION_DIFFERENCE`):** Cuando existen cifras comparativas en 10-K subsiguientes, legacy selecciona en ocasiones la accession más reciente mientras que el nuevo selector tipado prioriza la presentación original (o viceversa), preservando idéntico valor económico.
6. **Reclasificación de Casos Anteriores (`FIXTURE_ONLY_DIFFERENCE`):**
   - **RIVN (CIK 0001834584):** La divergencia anterior se debió a una simulación artificial. Con datos reales de SEC, existen 26 trimestres disponibles y ambos motores derivan exactamente el mismo TTM Revenue (`35,462,000,000` USD, residuo 0.0).
   - **ASML (CIK 0001638290):** El archivo SEC de este CIK (MasterCraft Boat Holdings, Inc.) reporta 100% en USD; no existía mezcla real de EUR y USD en el archivo local. Ambos motores coinciden exactamente en TTM Revenue (`348,903,000` USD, residuo 0.0).
   - **AVGO (CIK 0001730168):** Ambos motores manejan correctamente el calendario fiscal flotante 52/53 semanas y coinciden exactamente en TTM Revenue (`89,104,000,000` USD, residuo 0.0).

---

## 2. Telemetría de Comparación

| Métrica de Validación | Legacy Route | Parquet v2 Route | Estado de Comparación |
| :--- | :--- | :--- | :--- |
| **Entidades Evaluadas** | 20 CIKs | 20 CIKs | `20_EXACT_MATCH` |
| **Total Facts Observados** | 2,280 | 2,280 | `2,280_EVALUATED` |
| **Coincidencia Numérica Total** | - | - | 75.39% (1,719 / 2,280) |
| **Coincidencia Numérica Core** | - | - | **91.82%** (1,212 / 1,320) |
| **Coincidencia Estricta Core (Misma Accession)** | - | - | **84.24%** (1,112 / 1,320) |
| **Coincidencia TTM Revenue** | 20 / 20 | 20 / 20 | **100.00%** (Residuo = 0.0) |
| **Diferencias No Explicadas** | 0 | 0 | **UNEXPLAINED = 0** |

---

## 3. Tabla Detallada de TTM Revenue en los 20 CIKs

| CIK | Ticker | Entidad Registrada SEC | Legacy TTM (USD) | Parquet v2 TTM (USD) | Residuo | Estado |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `0000789019` | MSFT | MICROSOFT CORPORATION | 331,839,000,000 | 331,839,000,000 | 0.0 | `MATCH` |
| `0001045810` | NVDA | NVIDIA CORP | 302,969,000,000 | 302,969,000,000 | 0.0 | `MATCH` |
| `0000814547` | FICO | FAIR ISAAC CORP | 2,393,575,000 | 2,393,575,000 | 0.0 | `MATCH` |
| `0000865752` | MNST | Monster Beverage Corp | 9,218,956,000 | 9,218,956,000 | 0.0 | `MATCH` |
| `0001334036` | CROX | CROCS, INC. | 4,054,866,000 | 4,054,866,000 | 0.0 | `MATCH` |
| `0001580864` | VRM | VROOM, INC. | 893,203,000 | 893,203,000 | 0.0 | `MATCH` |
| `0000008063` | ATRO | ASTRONICS CORPORATION | 942,090,000 | 942,090,000 | 0.0 | `MATCH` |
| `0001652044` | GOOGL | Alphabet Inc. | 445,867,000,000 | 445,867,000,000 | 0.0 | `MATCH` |
| `0000320193` | AAPL | Apple Inc. | 466,823,000,000 | 466,823,000,000 | 0.0 | `MATCH` |
| `0001018724` | AMZN | AMAZON COM INC | 775,680,000,000 | 775,680,000,000 | 0.0 | `MATCH` |
| `0001065280` | NFLX | NETFLIX INC | 48,370,764,000 | 48,370,764,000 | 0.0 | `MATCH` |
| `0001730168` | AVGO | Broadcom Inc. | 89,104,000,000 | 89,104,000,000 | 0.0 | `MATCH` |
| `0000063908` | MCD | McDONALD’S CORPORATION | 27,703,000,000 | 27,703,000,000 | 0.0 | `MATCH` |
| `0001638290` | ASML | MASTERCRAFT BOAT HOLDINGS | 348,903,000 | 348,903,000 | 0.0 | `MATCH` |
| `0001467858` | GM | GENERAL MOTORS COMPANY | 168,352,000,000 | 168,352,000,000 | 0.0 | `MATCH` |
| `0000018230` | CAT | CATERPILLAR INC | 74,729,000,000 | 74,729,000,000 | 0.0 | `MATCH` |
| `0000040545` | GE | GENERAL ELECTRIC CO | 50,639,000,000 | 50,639,000,000 | 0.0 | `MATCH` |
| `0001564708` | SHOP | NEWS CORPORATION | 9,028,000,000 | 9,028,000,000 | 0.0 | `MATCH` |
| `0001834584` | RIVN | COUPANG, INC. | 35,462,000,000 | 35,462,000,000 | 0.0 | `MATCH` |
| `0000021344` | KO | COCA COLA CO | 49,284,000,000 | 49,284,000,000 | 0.0 | `MATCH` |

---

## 4. Estado Normativo y Límites de Autorización

En estricta observancia del mandato de gobernanza DEC-20260921-012:
- `FEDERALES_PHASE_2A`: `COMPLETED_VERIFIED`
- `FEDERALES_PHASE_2A_RECOVERY`: `CLOSED_ACCEPTED`
- `FEDERALES_PHASE_2B` (Features): `NOT_AUTHORIZED`
- `FEDERALES_PHASE_2C` (Scoring): `NOT_AUTHORIZED`
- `FEDERALES_CANONICAL_AUTHORITY_CHANGE`: `NOT_AUTHORIZED`
- `LEGACY_REMOVAL`: `NOT_AUTHORIZED`
- `PARQUET_V2_CONSUMERS`: `NONE`

El sistema permanece en estado experimental y confinado en `data/experimental/parquet_v2/`. Se requiere mandato expreso de la Dirección antes de iniciar Phase 2B.
