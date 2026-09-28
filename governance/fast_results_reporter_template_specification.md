# Especificación de Plantillas Markdown para Resultados FAST (Revisada)

**Estado normativo:** CANONICAL_PLANNING_SPECIFICATION  
**Estado de planificación:** APPROVED_WITH_MANDATORY_INPUT_CONTRACT_REMEDIATION  
**Versión de especificación:** 1.1.0  
**Fecha:** 2026-09-28  
**Mandato:** PLANNING_FAST_RESULTS_MARKDOWN_RENDERER_REVISED  
**Componente:** `FastResultsMarkdownRenderer`  

---

## 1. Principios de diseño corregidos

1. **Aislamiento estricto de corrida:** Todos los metadatos expuestos proceden de los artefactos congelados dentro de `<RUN_DIR>/`. Queda prohibido consultar `current_state.json` o entornos globales activos.
2. **Plantillas diferenciadas por estado:**
   - Entidades con `result_status == "SCORED"` emplean `SCORED_ENTITY_TEMPLATE`.
   - Entidades con `detailed_evaluation == {}` o bloqueadas emplean `BLOCKED_ENTITY_TEMPLATE`. Queda prohibido presentar tablas vacías de dimensiones o componentes para entidades bloqueadas.
3. **Cero inferencias de gates:** Los campos no serializados se marcan como `"Estado detallado del gate no incluido en esta corrida"`.
4. **Denominadores aplicables estrictos:** Solo se muestran si aparecen serializados en el input. De lo contrario, se renderiza `"Campo no incluido en el resultado FAST"`.
5. **Ordenación inmutable del resumen:** La tabla de resumen por corrida se ordena de forma fija por **`canonical_ticker ASC` primario** y **`CIK ASC` secundario** (los tickers ausentes se ordenan al final). Queda prohibida la ordenación por mérito o score.
6. **Idempotencia:** La fecha de generación (`generated_at`) se almacena únicamente en el manifiesto JSON y se excluye de los informes Markdown.

---

## 2. NON_EXECUTABLE_LAYOUT_MOCKUP: Plantilla de Entidad Evaluada (SCORED_ENTITY_TEMPLATE)

```markdown
<!-- NON_EXECUTABLE_LAYOUT_MOCKUP -->
# Informe FAST: EXAMPLE CORPORATION

## Identificación y versión

| Concepto | Valor |
| :--- | :--- |
| **Legal Entity Name** | EXAMPLE CORPORATION |
| **Ticker Canónico** | EXMP |
| **CIK** | 0001234567 |
| **Fecha de Corte (Data Cutoff)** | 2026-09-27 |
| **ID de Corrida** | SCREEN_AND_SCORE_MANUAL_20260927_001 |
| **Versión de Política** | 2.1.1 |
| **Policy Hash** | 1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5 |
| **Runtime Bundle Hash** | a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96 |
| **Conjunto de Pesos** | B1 (Standard) |

---

## Resumen del resultado

| Métrica / Atributo | Valor Observado | Estado Contractual |
| :--- | :--- | :--- |
| **FAST Score Primary** | 75.50 / 100.00 | SCORED |
| **Score Sensitivity (B2)** | 76.20 / 100.00 | SCORED |
| **Validated Coverage** | 81.50% | T_MEDIUM |
| **Activation Eligible Coverage** | 81.50% | LIMITED |
| **Applicable Data Denominator** | 100.00% | SERIALIZED |
| **Activation Eligible Denominator** | 100.00% | SERIALIZED |
| **Coverage Tier** | LIMITED | Umbral HIGH: >= 85.00% |
| **Estado Final del Resultado** | SCORED (Válido implementado) | Válido |
| **Ruta de Producción** | NOT_ROUTED | Downstream Consumers Blocked |

> **Aviso de gobernanza:** Este informe refleja exclusivamente el cálculo cuantitativo estandarizado FAST. No constituye recomendación de inversión, orden de compra/venta ni calificación crediticia.

---

## Aplicabilidad y gates

| Gate / Eje | Estado Serializado |
| :--- | :--- |
| **Profile Applicability Status** | ELIGIBLE_FAST_STANDARD |
| **Distress Status** | Ninguno (Sin insolvencia detectada) |
| **Final Gate Status** | ELIGIBLE_FAST_STANDARD |
| **Final Status Authority** | FastApplicabilityGate |
| **Secondary Statuses** | Ninguno |
| **Motivo de Bloqueo** | Ninguno (Entidad no bloqueada) |

---

## Resultados por dimensión

| Dimensión | Ponderación | Score Bruto (0-100) | Puntuación Ponderada | Cobertura Validada |
| :--- | :---: | :---: | :---: | :---: |
| **Salud Financiera y Eficiencia de Capital** | 30.00% | 70.00 | 21.00 | 22.50% |
| **Calidad y Persistencia del Crecimiento** | 25.00% | 85.00 | 21.25 | 20.00% |
| **Economía Operativa y Captura de Valor** | 25.00% | 78.00 | 19.50 | 25.00% |
| **Gobernanza, Ejecución y Riesgo** | 20.00% | 68.75 | 13.75 | 14.00% |
| **TOTAL RECONCILIADO** | **100.00%** | — | **75.50** | **81.50%** |

*Invariante de dimensiones:* `sum(Puntuación Ponderada) = 75.50 == Score Primary (Residuo: 0.000000)`.

---

## Resumen de componentes

| Componente | Dimensión | Valor Económico | Score | Peso | Contribución | Estado |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **operating_roic_curve_c** | Salud Financiera | 18.5% | 85.00 | 7.50% | 6.3750 | Válido implementado |
| **working_capital_adjusted_cash_conversion** | Salud Financiera | 0.92 | 75.00 | 6.00% | 4.5000 | Válido implementado |
| **leverage_and_interest_capacity** | Salud Financiera | 12.5x | 90.00 | 6.00% | 5.4000 | Válido implementado |
| **liquidity_and_balance_resilience** | Salud Financiera | 2.10 | 80.00 | 4.50% | 3.6000 | Válido implementado |
| **net_dilution_and_sbc** | Salud Financiera | 1.2% | 60.00 | 6.00% | 3.6000 | Válido implementado |
| **revenue_cagr** | Crecimiento | 14.5% | 85.00 | 8.75% | 7.4375 | Válido implementado |
| **gross_profit_cagr** | Crecimiento | 15.0% | 88.00 | 7.50% | 6.6000 | Válido implementado |
| **cash_conversion_of_growth** | Crecimiento | 0.75 | 80.00 | 5.00% | 4.0000 | Provisional implementado |
| **positive_revenue_growth_ratio** | Crecimiento | 1.00 | 100.00 | 3.75% | 3.7500 | Válido implementado |
| **operating_margin** | Economía Operativa | 24.5% | 82.00 | 10.00% | 8.2000 | Válido implementado |
| **gross_margin** | Economía Operativa | 48.0% | 76.00 | 8.75% | 6.6500 | Válido implementado |
| **operating_margin_stability** | Economía Operativa | 0.15 | 74.40 | 6.25% | 4.6500 | Válido implementado |
| **accounting_and_disclosure_integrity** | Gobernanza | Clean / Clean | 90.00 | 7.00% | 6.3000 | Válido implementado |
| **observed_revenue_drawdown_resilience** | Gobernanza | 0.0% | 100.00 | 7.00% | 7.0000 | Válido implementado |
| **operating_loss_frequency** | Gobernanza | 0 / 6 periodos | 100.00 | 0.00% | 0.0000 | Diagnóstico únicamente |
| **balance_sheet_stress** | Gobernanza | 0 eventos | 100.00 | 0.00% | 0.0000 | Diagnóstico únicamente |
| **customer_or_channel_concentration** | Gobernanza | Delegado a Deep | No calculado | 0.00% | 0.0000 | No implementado en FAST primario |

---

## Cobertura

| Concepto de Cobertura | Valor | Descripción |
| :--- | :---: | :--- |
| **Validated Coverage** | 81.50% | Peso de componentes plenamente validados |
| **Provisional Coverage** | 12.50% | Peso de componentes con metodología provisional |
| **Missing Coverage** | 6.00% | Peso de componentes con datos primarios insuficientes |
| **Not Applicable Coverage** | 0.00% | Peso de componentes certificados como no aplicables |
| **Total Scoring Coverage** | 94.00% | Cobertura bruta combinada (Validada + Provisional) |
| **Denominador Aplicable** | 100.00% | Denominador de cobertura serializado |
| **Activation Eligible Coverage** | 81.50% | Cobertura efectiva para activación |

---

## Advertencias

1. `CONCEPTUAL_LABEL: observed_revenue_drawdown_resilience_score. Score 100 indicates no revenue drawdown observed in lookback window.`
2. `AUDIT_OPINION: CLEAN by Independent Registered Public Accounting Firm; ICFR: CLEAN. No restatements or late filings.`

---

## Trazabilidad del resultado

| Atributo | Identificador / Hash |
| :--- | :--- |
| **Run ID** | `SCREEN_AND_SCORE_MANUAL_20260927_001` |
| **Input Bundle Hash** | `a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef0` |
| **Output Payload Hash** | `f0e1d2c3b4a5968778695a4b3c2d1e0f0123456789abcdef0123456789abcdef` |
| **Versión de Política** | `2.1.1` |
| **Policy Hash** | `1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5` |
| **Runtime Bundle Hash** | `a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96` |
| **Versión del Adaptador** | `1.0.0` |
| **Versión del Reporter** | `1.0.0` |
| **Versión de Plantilla** | `1.1.0` |
```

---

## 3. NON_EXECUTABLE_LAYOUT_MOCKUP: Plantilla de Entidad Bloqueada (BLOCKED_ENTITY_TEMPLATE)

```markdown
<!-- NON_EXECUTABLE_LAYOUT_MOCKUP -->
# Informe FAST: BIOTECH RESEARCH INC

## Identificación y versión

| Concepto | Valor |
| :--- | :--- |
| **Legal Entity Name** | BIOTECH RESEARCH INC |
| **Ticker Canónico** | BRES |
| **CIK** | 0000318154 |
| **Fecha de Corte (Data Cutoff)** | 2026-09-27 |
| **ID de Corrida** | SCREEN_AND_SCORE_MANUAL_20260927_001 |
| **Versión de Política** | 2.1.1 |
| **Policy Hash** | 1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5 |
| **Runtime Bundle Hash** | a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96 |

---

## Estado del resultado

| Atributo | Estado Observado | Clasificación Contractual |
| :--- | :--- | :--- |
| **FAST Score Primary** | No calculado (Entidad bloqueada) | BLOCKED |
| **Estado Final del Resultado** | PROFILE_UNRESOLVED | Bloqueado por gate |
| **Coverage Tier** | BLOCKED | Bloqueado por gate |
| **Ruta de Producción** | BLOCKED | Downstream Consumers Blocked |

> **Aviso de bloqueo:** La entidad ha sido excluida del scoring cuantitativo por resolución determinista de gates de aplicabilidad o solvencia. No se calculan dimensiones ni puntuaciones individuales.

---

## Motivo de bloqueo

```
Unresolved biotech stage: insufficient disclosure to differentiate commercial sales from clinical collaboration
```

---

## Aplicabilidad y gates

| Eje Evaluado | Valor Serializado |
| :--- | :--- |
| **Profile Applicability Status** | PROFILE_UNRESOLVED |
| **Distress Status** | Ninguno |
| **Final Gate Status** | PROFILE_UNRESOLVED |
| **Final Status Authority** | FastApplicabilityGate |
| **Secondary Statuses** | Ninguno |
| **Elegible para FAST Standard** | No |

---

## Cobertura y routing

| Concepto | Valor |
| :--- | :---: |
| **Validated Coverage** | 0.00% |
| **Activation Eligible Coverage** | 0.00% |
| **Coverage Tier** | BLOCKED |
| **Elegibilidad para Routing** | No elegible |
| **Motivo de Routing** | ENTITY_BLOCKED: Unresolved biotech stage |

---

## Advertencias

1. `ENTITY_BLOCKED`

---

## Trazabilidad del resultado

| Atributo | Identificador / Hash |
| :--- | :--- |
| **Run ID** | `SCREEN_AND_SCORE_MANUAL_20260927_001` |
| **Input Bundle Hash** | `N/A` |
| **Output Payload Hash** | `3ba66625d8ebda23f21ce42b933fe93049f8d450bc04b4488c8e1d33d3c65b89` |
| **Versión de Política** | `2.1.1` |
| **Policy Hash** | `1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5` |
| **Runtime Bundle Hash** | `a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96` |
| **Versión del Adaptador** | `1.0.0` |
| **Versión del Reporter** | `1.0.0` |
| **Versión de Plantilla** | `1.1.0` |
```

---

## 4. NON_EXECUTABLE_LAYOUT_MOCKUP: Resumen de corrida (FAST_RUN_SUMMARY.md)

```markdown
<!-- NON_EXECUTABLE_LAYOUT_MOCKUP -->
# Resumen de Resultados FAST

## Identificación de la corrida

| Atributo | Detalle |
| :--- | :--- |
| **ID de Corrida** | `SCREEN_AND_SCORE_MANUAL_20260927_001` |
| **Fecha de Corte** | 2026-09-27 |
| **Estrategia** | mid-large |
| **Versión de Política** | 2.1.1 |
| **Policy Hash** | `1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5` |
| **Runtime Bundle Hash** | `a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96` |
| **Conjunto de Pesos** | B1 (Primary) |

---

## Reconciliación de población

| Categoría de Población | Cantidad | Porcentaje |
| :--- | :---: | :---: |
| **Entidades Seleccionadas (Entrada)** | 50 | 100.00% |
| **Entidades Evaluadas (Scored)** | 47 | 94.00% |
| **Entidades Bloqueadas (Gates)** | 3 | 6.00% |
| **Entidades Fallidas (Errores)** | 0 | 0.00% |
| **Informes Generados Satisfactoriamente** | 50 | 100.00% |

*Invariante de población:* `50 seleccionadas == 47 evaluadas + 3 bloqueadas + 0 fallidas` (**SUPERADO**).

---

## Distribución de estados

| Estado Contractual | Total Entidades | Porcentaje |
| :--- | :---: | :---: |
| **SCORED** (Evaluación completada) | 47 | 94.00% |
| **PROFILE_UNRESOLVED** (Bloqueo de aplicabilidad) | 3 | 6.00% |
| **OUT_OF_SCOPE** (Fuera de alcance) | 0 | 0.00% |
| **BLOCKED_DISTRESS** (Insolvencia / Quiebra) | 0 | 0.00% |
| **REPORT_FAILED** (Error en generación) | 0 | 0.00% |

---

## Resultados por empresa

> **Regla de presentación:** La tabla está ordenada estrictamente por orden alfabético de Ticker ascendente (`canonical_ticker ASC`) y desempate por CIK ascendente (`CIK ASC`). No representa ranking, orden de mérito, percentil ni recomendación de inversión.

| Ticker | Legal Entity Name | CIK | Score Primary | Activation Coverage | Coverage Tier | Estado Final | Ruta Producción | Informe |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- | :--- | :---: |
| **ADBE** | ADOBE INC. | `0000796343` | 74.20 | 81.50% | LIMITED | SCORED | NOT_ROUTED | [Ver informe](FAST_REPORT_ADBE_0000796343.md) |
| **ADI** | ANALOG DEVICES INC | `0000006281` | 68.40 | 81.50% | LIMITED | SCORED | NOT_ROUTED | [Ver informe](FAST_REPORT_ADI_0000006281.md) |
| **AMGN** | AMGEN INC | `0000318154` | N/A | 0.00% | BLOCKED | PROFILE_UNRESOLVED | BLOCKED | [Ver informe](FAST_REPORT_AMGN_0000318154.md) |
| **MSFT** | MICROSOFT CORP | `0000789019` | 75.99 | 81.50% | LIMITED | SCORED | NOT_ROUTED | [Ver informe](FAST_REPORT_MSFT_0000789019.md) |
| **NVDA** | NVIDIA CORP | `0001045810` | 75.99 | 81.50% | LIMITED | SCORED | NOT_ROUTED | [Ver informe](FAST_REPORT_NVDA_0001045810.md) |

---

## Informes generados

| Ticker | CIK | Archivo Markdown | SHA-256 Hash | Estado |
| :--- | :---: | :--- | :--- | :---: |
| **ADBE** | `0000796343` | `FAST_REPORT_ADBE_0000796343.md` | `a1b2c3d4...` | VÁLIDO |
| **ADI** | `0000006281` | `FAST_REPORT_ADI_0000006281.md` | `b2c3d4e5...` | VÁLIDO |
| **AMGN** | `0000318154` | `FAST_REPORT_AMGN_0000318154.md` | `c3d4e5f6...` | VÁLIDO (BLOQUEADO) |
| **MSFT** | `0000789019` | `FAST_REPORT_MSFT_0000789019.md` | `d4e5f6a1...` | VÁLIDO |
| **NVDA** | `0001045810` | `FAST_REPORT_NVDA_0001045810.md` | `e5f6a1b2...` | VÁLIDO |

---

## Manifiesto de generación

| Control de Integridad | Valor Registrado | Estado de Conformidad |
| :--- | :---: | :---: |
| **Campos de datos modificados** | `0` | CONFORME |
| **Inferencias o estimaciones generadas** | `0` | CONFORME |
| **Fuentes externas o red consultadas** | `0` | CONFORME |
| **Scores recalculados** | `0` | CONFORME |
| **Coberturas recalculadas** | `0` | CONFORME |
| **Eventos de activación de routing** | `0` | CONFORME |
```
