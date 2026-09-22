# Dictamen de Cierre de Phase 2A con Defectos Legacy Documentados

**Fecha de Evaluación:** 2026-09-22T20:15:44.543750+00:00  
**Referencia Normativa:** DEC-20260921-012 / DEC-20260922-014 / DEC-20260922-015  
**ID de Ejecución:** `PHASE_2A_REAL_IDENTITY_CORRECTED_RUN_002`  
**Data Cutoff:** `2026-09-18T00:00:00Z`  
**Clasificación Obligatoria:** `REAL_SEC_FACTS_INDEPENDENT_DUAL_CALCULATION`  
**Veredicto Formal:** `PHASE_2A_PASSED_WITH_DOCUMENTED_LEGACY_DEFECTS`  

---

## 1. Resumen Ejecutivo y Reclasificación de ASML (0.0 vs null)

En estricta conformidad con el mandato de la Dirección, se ha auditado y cerrado la comparación dual independiente de Phase 2A.

### Reclasificación Formal de ASML: Semántica Null y Defecto Legacy
ASML presenta en la reconstrucción del periodo TTM de Revenue:
- `legacy_value = 0.0`
- `parquet_v2_value = null`
- Ambos motores asignan idéntico estado diagnóstico: `UNRELIABLE_PERIOD_RECONSTRUCTION`.

El contrato exige coincidencia exacta de semántica null para declarar `MATCH`. La coincidencia en el estado de diagnóstico no compensa la diferencia sustantiva entre un valor numérico cero (`0.0`) y la ausencia de dato (`null`).

Se ha verificado en el código fuente de producción legacy ([`investment_os/src/metrics.py:208-210`](file:///c:/Users/angel/Desktop/merkel/investment_os/src/metrics.py#L208-L210)):
```python
    if len(qs) >= 4:
        return sum(q['val'] for q in qs[:4])
    return 0.0
```
Este bloque confirma la conversión sistemática de historia insuficiente (`len(qs) < 4`) a cero numérico en el motor legacy. Como ASML presenta Form 20-F y 6-K en EUR y no dispone de 4 trimestres 10-Q discretos en SEC EDGAR, legacy asignó `0.0`. Por el contrario, el nuevo motor Parquet v2 preserva estrictamente el valor `null`.

Por tanto, el caso queda reclasificado de forma obligatoria como:
- `comparison_status = NULL_SEMANTICS_MISMATCH`
- `classification = LEGACY_DEFECT_CONFIRMED`
Queda eliminada la etiqueta provisional `MATCH_STATUS_CONFIRMED`.

---

## 2. Reconciliación Exacta de Agregados y Clasificaciones

### Agregados de Hechos Anuales (2,280 Hechos Evaluados)
$$\sum \text{Classifications} = 1333 + 446 + 268 + 216 + 17 = 2,280 \quad | \quad \text{UNEXPLAINED} = 0$$

| Clasificación de Comparación de Hechos | Conteo | Porcentaje | Justificación Contractual |
| :--- | :--- | :--- | :--- |
| **`MATCH` (Strict Match)** | 1,333 | 58.46% | Idéntico valor, accession, unidad, periodo y estado. |
| **`CONTRACTUALLY_DIFFERENT_BEHAVIOR`** | 446 | 19.56% | Capital de trabajo ausente en `TAG_PRECEDENCE` de legacy. |
| **`ACCESSION_SELECTION_DIFFERENCE`** | 268 | 11.75% | Mismo valor numérico, diferente filing accession (comparativas 10-K). |
| **`SOURCE_SELECTION_DIFFERENCE`** | 216 | 9.47% | Formularios 20-F/40-F, alineación de año flotante, Deuda/Caja. |
| **`METADATA_VARIATION`** | 17 | 0.75% | Mismo valor numérico con sutil variación de fecha fin en balance instantáneo. |
| **`UNEXPLAINED`** | **0** | **0.00%** | **Cero diferencias no explicadas.** |
| **Total Hechos Reconciliados** | **2,280** | **100.00%** | Cobertura exhaustiva verificada al 100%. |

- **Coincidencia Numérica Total en Hechos:** 1,618 / 2,280 (70.96%)
- **Coincidencia Numérica en 11 Métricas Core:** 1,127 / 1,320 (85.38%)
- **Coincidencia Estricta en 11 Métricas Core:** 1,020 / 1,320 (77.27%)

### Agregados de Periodos TTM (20 Emisores Evaluados)
$$\sum \text{Period Classifications} = 19 \, (\text{MATCH}) + 1 \, (\text{NULL\_SEMANTICS\_MISMATCH}) = 20 \quad | \quad \text{UNEXPLAINED} = 0$$

| Clasificación de Periodos | Conteo | Porcentaje | Detalle |
| :--- | :--- | :--- | :--- |
| **`MATCH` (Coincidencia Numérica Exacta)** | 19 | 95.00% | Residuo = 0.0 entre Legacy y Parquet v2. |
| **`NULL_SEMANTICS_MISMATCH`** | 1 | 5.00% | ASML: Legacy 0.0 vs Parquet v2 null. |
| **`LEGACY_DEFECT_CONFIRMED`** | 1 | 5.00% | Defecto verificado en `metrics.py:208-210`. |
| **`UNEXPLAINED`** | **0** | **0.00%** | **Cero periodos inexplicados.** |

---

## 3. Tabla Completa de Conciliación de Identidad y Periodos TTM (20 Emisores)

| CIK | Ticker | Entidad Legal Registrada SEC | Legacy TTM (USD) | Parquet v2 TTM (USD) | Residuo | Estado de Comparación | Clasificación |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `0000789019` | **MSFT** | MICROSOFT CORP | 331,839,000,000 | 331,839,000,000 | 0.0 | `MATCH` | `MATCH` |
| `0001045810` | **NVDA** | NVIDIA CORP | 302,969,000,000 | 302,969,000,000 | 0.0 | `MATCH` | `MATCH` |
| `0000814547` | **FICO** | FAIR ISAAC CORP | 2,393,575,000 | 2,393,575,000 | 0.0 | `MATCH` | `MATCH` |
| `0000865752` | **MNST** | Monster Beverage Corp | 9,218,956,000 | 9,218,956,000 | 0.0 | `MATCH` | `MATCH` |
| `0001334036` | **CROX** | Crocs, Inc. | 4,054,866,000 | 4,054,866,000 | 0.0 | `MATCH` | `MATCH` |
| `0001580864` | **VRM** | Vroom, Inc. | 893,203,000 | 893,203,000 | 0.0 | `MATCH` | `MATCH` |
| `0000008063` | **ATRO** | ASTRONICS CORP | 942,090,000 | 942,090,000 | 0.0 | `MATCH` | `MATCH` |
| `0001652044` | **GOOGL** | Alphabet Inc. | 445,867,000,000 | 445,867,000,000 | 0.0 | `MATCH` | `MATCH` |
| `0000320193` | **AAPL** | Apple Inc. | 466,823,000,000 | 466,823,000,000 | 0.0 | `MATCH` | `MATCH` |
| `0001018724` | **AMZN** | AMAZON COM INC | 775,680,000,000 | 775,680,000,000 | 0.0 | `MATCH` | `MATCH` |
| `0001065280` | **NFLX** | NETFLIX INC | 48,370,764,000 | 48,370,764,000 | 0.0 | `MATCH` | `MATCH` |
| `0001730168` | **AVGO** | Broadcom Inc. | 89,104,000,000 | 89,104,000,000 | 0.0 | `MATCH` | `MATCH` |
| `0000063908` | **MCD** | MCDONALDS CORP | 27,703,000,000 | 27,703,000,000 | 0.0 | `MATCH` | `MATCH` |
| `0000937966` | **ASML** | ASML HOLDING NV | 0 | NULL | - | `NULL_SEMANTICS_MISMATCH` | `LEGACY_DEFECT_CONFIRMED` |
| `0001467858` | **GM** | General Motors Co | 168,352,000,000 | 168,352,000,000 | 0.0 | `MATCH` | `MATCH` |
| `0000018230` | **CAT** | CATERPILLAR INC | 74,729,000,000 | 74,729,000,000 | 0.0 | `MATCH` | `MATCH` |
| `0000040545` | **GE** | GENERAL ELECTRIC CO | 50,639,000,000 | 50,639,000,000 | 0.0 | `MATCH` | `MATCH` |
| `0001594805` | **SHOP** | Shopify Inc. | 13,269,000,000 | 13,269,000,000 | 0.0 | `MATCH` | `MATCH` |
| `0001874178` | **RIVN** | Rivian Automotive, Inc. / DE | 5,883,000,000 | 5,883,000,000 | 0.0 | `MATCH` | `MATCH` |
| `0000021344` | **KO** | COCA COLA CO | 49,284,000,000 | 49,284,000,000 | 0.0 | `MATCH` | `MATCH` |

---

## 4. Análisis Específico de Casos Clave con Datos Reales de SEC EDGAR

### ASML (CIK 0000937966 - ASML HOLDING NV)
- **Arquetipo:** `UNIT_VARIATION_FOREIGN_CURRENCY`.
- **Estructura Real:** Foreign private issuer con hechos XBRL en EUR. 0 trimestres 10-Q disponibles.
- **Veredicto:** `NULL_SEMANTICS_MISMATCH` / `LEGACY_DEFECT_CONFIRMED`.
- **Demostración Contractual:** El nuevo pipeline Parquet v2 cumple rigurosamente el contrato `NULL_IS_NOT_ZERO`, preservando `null` frente al defecto histórico de conversión a cero en legacy.

### RIVN (CIK 0001874178 - Rivian Automotive, Inc. / DE)
- **Arquetipo:** `SHORT_HISTORY_INSUFFICIENT_PERIODS`.
- **Estructura Real:** 24 trimestres discretos registrados en SEC EDGAR desde IPO.
- **TTM Revenue Real:** **5,883,000,000 USD** exacto en ambos motores (`residuo = 0.0`).
- **Estado:** `MATCH`.

### SHOP (CIK 0001594805 - Shopify Inc.)
- **Arquetipo:** `FOREIGN_ISSUER_US_FILING`.
- **Estructura Real:** Presentación Form 40-F en USD con 10 trimestres discretos.
- **TTM Revenue Real:** **13,269,000,000 USD** exacto en ambos motores (`residuo = 0.0`).
- **Estado:** `MATCH`.

### AVGO (CIK 0001730168 - Broadcom Inc.)
- **Arquetipo:** `FLOATING_52_53_WEEK_CALENDAR`.
- **Estructura Real:** Calendario flotante 52/53 semanas resuelto a través de 39 trimestres discretos.
- **TTM Revenue Real:** **89,104,000,000 USD** exacto en ambos motores (`residuo = 0.0`).
- **Estado:** `MATCH`.

---

## 5. Preservación Histórica de Run 001

En cumplimiento de la orden de la Dirección:
- La ejecución previa Run 001 se conserva con el estado inmutable:
  $$\mathbf{PHASE\_2A\_RUN\_001 = FAILED\_POPULATION\_OR\_IDENTITY}$$
- No se utiliza la denominación `ANNULLED`. La ejecución permanece en disco como evidencia histórica fallida auditable.
- Ningún artefacto de Run 001 es admisible como evidencia de migración técnica.

---

## 6. Estado Normativo Final y Prohibiciones Vigentes

En estricta observancia de las directivas DEC-20260921-012 y DEC-20260922-014:
- `FEDERALES_PHASE_2A`: **`PASSED_WITH_DOCUMENTED_LEGACY_DEFECTS`**
- `FEDERALES_PHASE_2A_RUN_001`: **`FAILED_POPULATION_OR_IDENTITY`**
- `FEDERALES_PHASE_2A_RECOVERY`: **`CLOSED`**
- `FEDERALES_PHASE_2B` (Features): **`NOT_AUTHORIZED`**
- `FEDERALES_PHASE_2C` (Scoring): **`NOT_AUTHORIZED`**
- `FEDERALES_CANONICAL_AUTHORITY_CHANGE`: **`NOT_AUTHORIZED`**
- `LEGACY_REMOVAL`: **`NOT_AUTHORIZED`**
- `FAST_2_0_0_CHANGE`: **`NOT_AUTHORIZED`**
- `INVESTMENT_OS_CHANGE`: **`NOT_AUTHORIZED`**
- `PARQUET_V2_CONSUMERS`: **`NONE`**

El sistema experimental Parquet v2 permanece confinado en `data/experimental/parquet_v2/`. Se requiere mandato expreso y específico de la Dirección antes de autorizar cualquier avance a Phase 2B.
