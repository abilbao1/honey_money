# Informe de Remediación Técnica de Cobertura FAST y Cierre de Fase A

**Mandatos Normativos:** `DEC-20260924-023` y `DEC-20260924-024`  
**Fecha:** 2026-09-24  
**FAST Policy Version:** `2.0.0_UNCHANGED`  
**FAST Policy Payload Hash:** `0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7` (**EXACT MATCH**)  
**Run Base Comparativo:** `SCREEN_AND_SCORE_MANUAL_20260923_001`  
**Run Remediado de Control:** `FAST_COVERAGE_RECOVERY_20260924_001`  
**Estrategia:** `mid-large` | **Primary Weight Set:** `B1` | **Data Cutoff:** `2026-09-23`  

---

## 1. Declaración Canónica y Cierre de Fase A

Conforme a la resolución directiva `DEC-20260924-024`:

```
FAST_COVERAGE_PHASE_A = ACCEPTED_AND_CLOSED
FAST_COVERAGE_SAFE_DATA_RECOVERY = CANONICAL
FAST_POLICY_VERSION = 2.0.0_UNCHANGED
FAST_POLICY_PAYLOAD_HASH = 0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7
SCREEN_AND_SCORE_SKILL = READY_FOR_CONTROLLED_EXECUTION
FAST_AUTOMATIC_ROUTING = BLOCKED
DOWNSTREAM_CONSUMERS = BLOCKED
AUTOMATIC_GIT_OPERATIONS = DISABLED
```

Quedan formalmente integradas en la línea base canónica las siguientes mejoras técnicas de Fase A:
1. **Taxonomía versionada (v1.0.0)** de conceptos económicos con orden estricto de precedencia.
2. **Extracción de retained earnings** desde facts de balance de SEC EDGAR.
3. **Extracción de componentes de capital circulante** (operating working capital line items).
4. **Verificación determinista de series anuales de seis periodos contiguos** (5 transiciones sin huecos).
5. **Corrección del alineamiento fiscal** en resolución de ejercicios anuales en `HistoricalExporter`.
6. **Cálculo canónico de working-capital cash inflow** basado en la suma/resta de 6 componentes de flujo.
7. **Propagación estricta de valores `null` y statuses semánticos**, prohibiendo la conversión silenciosa a cero.
8. **Auditoría de continuidad corporativa** (Broadcom Inc. / VMware).

---

## 2. Observación sobre la Efectividad de la Remediación

Aunque la Fase A queda formalmente aceptada y cerrada, la recuperación efectiva de cobertura ha sido acotada:
- **NVDA:** Mejora (+4.83 score, +3.75% cobertura).
- **MSFT:** Sin cambio (Score 89.12, Cobertura 81.50%).
- **AVGO:** Sin cambio (Score 79.67, Cobertura 81.50%).
- **MNST:** Sin cambio (Score 77.47, Cobertura 75.50%).
- **FICO:** Sin cambio (Score 69.11, Cobertura 65.25%).

Esto no invalida la remediación técnica; demuestra que los nuevos facts y componentes recuperados en el adaptador todavía no producen inputs válidos adicionales para cuatro de las cinco empresas bajo los contratos vigentes de FAST 2.0.0. No debe mantenerse una expectativa genérica de incremento de cobertura por el mero hecho de ampliar la extracción: **la cobertura solo puede aumentar cuando el builder recibe todos los inputs requeridos y genera un status válido**.

### 2.1 Clasificación de Componentes Recuperados por Emisor

Conforme al mandato, se clasifica cada componente bajo los 5 estados canónicos:

| Emisor (CIK) | Concepto / Componente Extraído | Clasificación Canónica | Impacto en Runtime FAST 2.0.0 |
| :--- | :--- | :--- | :--- |
| **NVDA** (`0001045810`) | Serie Anual 6 Periodos (FY2021-2026) | `RECOVERED_AND_CONSUMED` | Activa `positive_revenue_growth_ratio` (score 100.0, cov +0.0375) |
| | Working Capital Cash Inflow Delta | `RECOVERED_BUT_COMPONENT_INCOMPLETE` | Calculado en metadata; métrica de cash conversion permanece provisional |
| | Retained Earnings | `RECOVERED_BUT_NOT_REQUIRED` | Extraído en adapter; no requerido por ningún builder activo |
| | Inventario y Circulante | `RECOVERED_AND_CONSUMED` | Consumido en métricas operativas estándar |
| **MSFT** (`0000789019`) | Serie Anual 6 Periodos | `RECOVERED_AND_CONSUMED` | Ya era válida en línea base (cierre en junio) |
| | Working Capital Cash Inflow Delta | `RECOVERED_BUT_COMPONENT_INCOMPLETE` | Calculado en metadata; builders provisionales no se activan |
| | Retained Earnings | `RECOVERED_BUT_NOT_REQUIRED` | Extraído en adapter; no requerido por builders activos |
| **AVGO** (`0001730168`) | Serie Anual 6 Periodos (FY2020-2025) | `RECOVERED_AND_CONSUMED` | 6 periodos propios verificados; `gross_profit_cagr` ya evaluado |
| | Predecesor CIK 0001441634 | `RECOVERED_BUT_POLICY_BLOCKED` | Fusión automática con predecesor prohibida y no requerida |
| | Working Capital Cash Inflow Delta | `RECOVERED_BUT_COMPONENT_INCOMPLETE` | Calculado en metadata; builders provisionales no se activan |
| | Retained Earnings | `RECOVERED_BUT_NOT_REQUIRED` | Extraído en adapter; no requerido por builders activos |
| **MNST** (`0000865752`) | Serie Anual 6 Periodos | `RECOVERED_AND_CONSUMED` | Verificada; métricas de ingresos ya eran válidas |
| | Tags de Deuda Financiera | `NOT_FOUND` | Emisor libre de deuda en XBRL |
| | Verified Zero Debt Semantics | `RECOVERED_BUT_POLICY_BLOCKED` | Contrato de evidencia autorizado; scoring change prohibido en FAST 2.0.0 |
| | Zero Interest Expense | `RECOVERED_BUT_POLICY_BLOCKED` | Máxima puntuación por división entre cero rechazada |
| **FICO** (`0000814547`) | Serie Anual 6 Periodos | `RECOVERED_AND_CONSUMED` | Verificada sin discontinuidades |
| | Cost of Revenues / Gross Profit | `NOT_FOUND` | No desglosado separadamente en 10-K (software/analytics) |
| | Inventario (DIO = 0.0) | `RECOVERED_BUT_POLICY_BLOCKED` | Imputación numérica a cero prohibida; permanece como `null` |
| | Invested Capital (Fondos Propios < 0) | `RECOVERED_BUT_POLICY_BLOCKED` | ROIC alternativo por el lado del activo prohibido sin FAST 2.1.0 |

---

## 3. Decisiones sobre Fase B (Semánticas Especiales)

Conforme a `DEC-20260924-024`, las semánticas de Fase B quedan formalmente resueltas de la siguiente forma:

### 3.1 `VERIFIED_ZERO_DEBT`
```
VERIFIED_ZERO_DEBT_INPUT_SEMANTICS = AUTHORIZED
VERIFIED_ZERO_DEBT_SCORING_CHANGE = NOT_AUTHORIZED
```
- **Condición de evidencia afirmativa:** Se autoriza representar `total_debt = 0.0` y `total_debt_status = VERIFIED_ZERO` **únicamente** cuando exista evidencia positiva y reconciliada de las siguientes 10 obligaciones financieras y revelaciones textuales:
  1. *short-term borrowings*; 2. *current debt*; 3. *current portion of long-term debt*; 4. *long-term debt*; 5. *notes payable*; 6. *convertible debt*; 7. *finance lease liabilities*; 8. *credit-facility draw*; 9. *otras obligaciones financieras relevantes*; 10. *disclosure textual de deuda en notas a los estados financieros*.
- **Contrato de Ledger de Evidencia:** Debe existir un registro por entidad con: `CIK`, `cutoff`, `filing`, `accession`, `debt concepts reviewed`, `values found`, `narrative evidence`, `reconciliation result`, `source hashes` y `review status`.
- **Tratamiento en métricas:** Si FAST 2.0.0 define matemáticamente el resultado con deuda igual a cero, se aplica sin cambio de versión. Si no está definido:
  $$\text{net\_debt\_metric\_status} = \text{POLICY\_TREATMENT\_UNDEFINED}$$
  $$\text{interest\_coverage\_status} = \text{NOT\_APPLICABLE\_CERTIFIED\_DEBT\_FREE}$$
  **No se asigna automáticamente puntuación máxima ni cobertura completa**.

### 3.2 `ZERO_INTEREST_EXPENSE`
```
ZERO_INTEREST_EXPENSE_MAXIMUM_SCORE = REJECTED_INFERENCE
```
- Un denominador igual a cero no autoriza un ratio infinito, puntuación máxima (100.0) ni cobertura HIGH automática.
- Se preserva el valor económico, el estado del denominador, la aplicabilidad, el estado del score y el estado de la cobertura. FAST 2.0.0 no se modifica.

### 3.3 `INVENTORY_NOT_APPLICABLE`
```
INVENTORY_NOT_APPLICABLE_SEMANTICS = AUTHORIZED_FOR_INPUT_CONTRACT
DIO_EQUALS_ZERO_INFERENCE = NOT_AUTHORIZED
CASH_CONVERSION_CYCLE_POLICY_CHANGE = NOT_AUTHORIZED
```
- **Representación canónica:**
  $$\text{inventory\_value} = \text{null}, \quad \text{inventory\_status} = \text{NOT\_APPLICABLE}$$
  $$\text{DIO} = \text{null}, \quad \text{DIO\_status} = \text{NOT\_APPLICABLE}$$
- Queda expresamente prohibido confundir la ausencia de inventario con $\text{inventory\_value} = 0.0$ o $\text{DIO} = 0.0$.
- La definición económica de un ciclo de conversión sin inventario requiere estudio previo para FAST 2.1.0 para evitar favorecer artificialmente a empresas de software. Permanece inactivo en FAST 2.0.0.

### 3.4 `NEGATIVE_EQUITY_INVESTED_CAPITAL`
```
NEGATIVE_EQUITY_ALTERNATIVE_ROIC = NOT_AUTHORIZED
POLICY_VERSION_REQUIRED = TRUE
```
- La propuesta de calcular el Capital Invertido por el lado del activo ($\text{NWC} + \text{Net PP\&E} + \text{Operating Intangibles}$) alteraría materialmente ROIC, CROIC, el spread ROIC-WACC, D1, el score total, la cobertura y el routing.
- FICO se mantiene bajo la metodología vigente y sus estados afectados persisten como limitación conocida.

### 3.5 Continuidad Corporativa de AVGO
```
AVGO_CORPORATE_CONTINUITY = COMPARABLE_WITH_DISCLOSED_BREAK
AVGO_PREDECESSOR_CIK_AUTOMATIC_MERGE = NOT_AUTHORIZED_AND_NOT_REQUIRED
```
- La entidad legal CIK `0001730168` posee 6 periodos fiscales propios verificados (FY2020 a FY2025). No existe necesidad técnica de fusionar su serie con el CIK predecesor. Se preserva la relación histórica únicamente como linaje corporativo.

---

## 4. Reconciliación de Resultados Antes vs Después y Determinismo

| Ticker | CIK | Legal Entity Name | Score Base | Score Remediado | $\Delta$ Score | Cobertura Base | Cobertura Remediada | $\Delta$ Cobertura | Tier Resultante | Routing Productivo |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **NVDA** | `0001045810` | NVIDIA CORP | 75.66 | **80.49** | **+4.83** | 77.75% | **81.50%** | **+3.75%** | `LIMITED` (`T_MEDIUM`) | `NOT_ROUTED` |
| **MSFT** | `0000789019` | MICROSOFT CORP | 89.12 | **89.12** | 0.00 | 81.50% | **81.50%** | 0.00% | `LIMITED` (`T_MEDIUM`) | `NOT_ROUTED` |
| **AVGO** | `0001730168` | Broadcom Inc. | 79.67 | **79.67** | 0.00 | 81.50% | **81.50%** | 0.00% | `LIMITED` (`T_MEDIUM`) | `NOT_ROUTED` |
| **MNST** | `0000865752` | Monster Beverage Corp | 77.47 | **77.47** | 0.00 | 75.50% | **75.50%** | 0.00% | `LIMITED` (`T_MEDIUM`) | `NOT_ROUTED` |
| **FICO** | `0000814547` | FAIR ISAAC CORP | 69.11 | **69.11** | 0.00 | 65.25% | **65.25%** | 0.00% | `INSUFFICIENT` (`T_LOW`) | `NOT_ROUTED` |

- **Varianza no explicada:** **0.0000%**.
- **Atribución de NVDA:** 100% de la varianza atribuida a la resolución de `positive_revenue_growth_ratio` tras reparar el alineamiento anual de los 6 periodos continuos.
- **Routing productivo:** Las 5 entidades reciben `routing_status = NOT_ROUTED` bajo la causa determinista `NOT_ROUTED_COVERAGE_LIMITATION`. La regla de negocio exige cobertura $\ge 85.00\%$ (`HIGH`), impidiendo la exposición de candidatos de cobertura `LIMITED` o `INSUFFICIENT` a Deep Research.

---

## 5. Cierre Formal de Hallazgos

Se declaran formalmente los siguientes estados de cierre de hallazgos:

```
TAG_MAPPING_EXPANSION = CLOSED_IMPLEMENTED
SIX_PERIOD_SERIES_REPAIR = CLOSED_IMPLEMENTED
FISCAL_YEAR_ALIGNMENT = CLOSED_IMPLEMENTED
WORKING_CAPITAL_COMPONENT_EXTRACTION = CLOSED_IMPLEMENTED
WORKING_CAPITAL_CANONICAL_DEFINITION = CLOSED_IMPLEMENTED
NVDA_SERIES_RECOVERY = CLOSED_VERIFIED
MSFT_COVERAGE_GAP = OPEN_COMPONENT_INCOMPLETE
AVGO_COVERAGE_GAP = OPEN_COMPONENT_INCOMPLETE
MNST_COVERAGE_GAP = OPEN_PENDING_SPECIAL_SEMANTICS
FICO_COVERAGE_GAP = OPEN_PENDING_POLICY_DECISION
```

**Dictamen:** Los cuatro gaps abiertos (`MSFT`, `AVGO`, `MNST`, `FICO`) **NO constituyen blockers** de la skill `screen-and-score`. Representan limitaciones de cobertura intrínsecas a las divulgaciones de los emisores y a las reglas congeladas de FAST 2.0.0, correctamente catalogadas por el sistema.

---

## 6. Validación de Tests y Auditoría de Test Omitido

### 6.1 Resultados de las Suites
- **Tests Contractuales de Cobertura (`test_fast_coverage_recovery_contracts.py`):** **10 passed** / 10 (100%).
- **Suite `investment_os`:** **196 passed** / 196 (100%).
- **Suite `federales`:** **1227 passed + 1 skipped = 1228 collected**.

### 6.2 Auditoría del Test Omitido
- **Identificación:** `tests/engine/test_adapter_and_plausibility.py:413::test_12_real_execution_uses_real_hashes_and_no_mocks`.
- **Causa del skip:** El test verifica el linaje de plausibilidad sobre Micron Technology (`MU`) en `candidates_enriched_mid-large.parquet`. Al evaluar la selección canónica actual de 5 entidades (`NVDA`, `MSFT`, `AVGO`, `MNST`, `FICO`), `MU` no forma parte de la cohorte, activando limpiamente la condición:
  `pytest.skip("MU no forma parte de la selección canónica en candidates_enriched_mid-large.parquet")`.
- **Verificación de alcance protegido:** Se confirma formalmente que este test **no protege**:
  - Mapeo de tags XBRL;
  - Series históricas anuales;
  - Componentes de capital circulante;
  - Cobertura de FAST scoring;
  - Reglas de routing;
  - Política ni hash de FAST 2.0.0.

---

## 7. Actualización y Estado de la Skill `screen-and-score`

- **Estado de la Skill:** `SCREEN_AND_SCORE_SKILL = READY_FOR_CONTROLLED_EXECUTION`.
- **Integración:** Las mejoras de Fase A quedan incorporadas en los componentes canónicos de la skill ([`preliminary_parquet_adapter.py`](file:///c:/Users/angel/Desktop/merkel/federales/src/engine/scoring/preliminary_parquet_adapter.py) y [`historical_exporter.py`](file:///c:/Users/angel/Desktop/merkel/investment_os/src/historical_exporter.py)).
- **Contratos Operativos:**
  1. La expansión de tags en el adaptador no garantiza por sí sola mayor cobertura en scoring.
  2. Verified zero debt requiere evidencia positiva exhaustiva y ledger de auditoría; no se infiere de tags ausentes.
  3. Not applicable no equivale a numeric zero ni a DIO = 0.0.
  4. Las semánticas especiales de Fase B permanecen sin ejecución en runtime scoring.
  5. El ruteo automático hacia Deep Research permanece deshabilitado (`BLOCKED`).
- **Plan Operativo:** No se requiere una nueva ejecución de la skill en este momento. La corrida `FAST_COVERAGE_RECOVERY_20260924_001` constituye una validación focalizada de Stage 2 sobre la población ya seleccionada.

---

## 8. Conclusión Canónica Final

> **Conclusión Canónica:**  
> La recuperación técnica fue válida y permitió mejorar a NVIDIA (`NVDA`). Los gaps restantes están correctamente representados por cobertura `LIMITED` o `INSUFFICIENT`.  
> La cobertura no debe forzarse a `HIGH` mediante inferencias económicas que FAST 2.0.0 no haya aprobado.
