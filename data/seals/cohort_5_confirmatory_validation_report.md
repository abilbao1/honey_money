# Cohort 5 Final Confirmatory Validation Report
**Final Identity-Repaired Confirmatory Validation of Shadow.4 (Option C + Growth V2)**

- **Authoritative Date**: 2026-09-18
- **Validation ID**: `VAL-20260918-CONFIRMATORY-COHORT5-SHADOW4`
- **Validation Verdict**: `SHADOW_4_COHORT_5_CONFIRMATORY_VALIDATION_PASSED_WITH_LIMITATIONS`
- **Readiness Status**: `ANALYTICAL_VALIDATION_CLOSED_PROCEED_TO_ACTIVATION_DESIGN`
- **Final Planned Cohort**: `TRUE` (No additional validation cohorts required)
- **Triple Identity Gate**: `40_OF_40_PASS` (100.0%)
- **Cryptographic Reproducibility**: `PASSED` (Zero Residual, diff = 0.000000)
- **Temporal Option C Stability**: `PASSED` (Spearman = 0.9768, Kendall = 0.8890, Severe Drift = 0.00%)
- **Growth V2 Orthogonality**: `PASSED` (Max Pearson = 0.4449, Std Dev = 26.39, Ceiling Rate = 0.00%)
- **Primary XBRL Fact Audit**: `PASSED_WITH_DISCLOSURE_LIMITATIONS` (201/201 numeric match, 27 legitimate GAAP omissions)
- **Shadow Integration & Isolation**: `PASSED` (40/40 published & verified, 0 downstream events)
- **Production Activation Posture**: `SHADOW_ONLY` (Routing: DISABLED, Investment Score: DISABLED, Fallback: PRESERVED)

---

## 1. Executive Summary & Dictamen Final

Tras la formalización de Cohorte 4 como fallo de elegibilidad (`VRMWW` warrant) y la reparación exhaustiva del selector de securities en dos niveles, la **Cohorte 5** fue ejecutada como la última validación confirmatoria combinada de Shadow.4.

> [!IMPORTANT]

> ### Dictamen Oficial: SHADOW_4_COHORT_5_CONFIRMATORY_VALIDATION_PASSED_WITH_LIMITATIONS

> 1. **Puertas de Identidad Impecables**: Las 40 entidades seleccionadas son acciones ordinarias comunes (`COMMON_EQUITY`). Cero warrants, cero unidades, cero derechos, cero preferentes.

> 2. **Reproducibilidad Criptográfica Absoluta**: Cero diferencia aritmética ($0.000000$) entre ejecuciones independientes a partir de facts primarios de SEC EDGAR.

> 3. **Estabilidad Temporal Sobresaliente (Opción C)**: Correlación de rangos Spearman de **0.9768** (umbral $\ge 0.85$), tau de Kendall de **0.8890** (umbral $\ge 0.70$) y **0.00%** de deriva severa (umbral $\le 10\%$).

> 4. **Comportamiento Ortogonal de Growth V2**: Máxima correlación entre componentes de **0.4449** (umbral $\le 0.80$), dispersión de **26.39** puntos (umbral $\ge 10.0$) y tasa de saturación de techo del **0.00%** (umbral $\le 10\%$).

> 5. **Auditoría de Hechos XBRL en Submuestra**: 100% de coincidencia en los valores comparables ($201/201$). Las 27 omisiones corresponden a conceptos no exigibles bajo US-GAAP para emisores de servicios/software (p. ej. inventario), dictaminándose `PASSED_WITH_DISCLOSURE_LIMITATIONS`.

> 6. **Aislamiento Negativo Verificado**: 40 payloads en shadow store; cero eventos hacia routing, investment score u optimizadores. FAST V1 fallback garantizado.


---

## 2. Tabla Consolidada de las 40 Entidades de Cohorte 5

La tabla se presenta ordenada descendentemente por puntuación Shadow.4 (`score_rank_descending`), diferenciando estrictamente el orden de preselección (`selection_order`).

| Score Rank | Sel. Order | Ticker | CIK | Razón Social | Título del Título | Exchange | Clase | Modelo | Score v1 | Score Shadow.4 | Delta | Cobertura |
| :---: | :---: | :---: | :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 01 | 18 | `PLAB` | `0000810136` | PHOTRONICS INC | Common Stock, $0.01 par v | Nasdaq | Common Stock | 5P_COMPLETE | 72.27 | **76.34** | +4.07 | 39% |
| 02 | 34 | `USLM` | `0000082020` | UNITED STATES LIME & MINER | Common Stock, $0.10 par v | Nasdaq | Common Stock | 5P_COMPLETE | 74.92 | **73.28** | -1.64 | 39% |
| 03 | 13 | `ATEN` | `0001580808` | A10 Networks, Inc. | Common Stock, $0.00001 pa | NYSE | Common Stock | 5P_COMPLETE | 76.64 | **70.75** | -5.89 | 33% |
| 04 | 10 | `CSCO` | `0000858877` | CISCO SYSTEMS, INC. | Common Stock, $0.001 par  | Nasdaq | Common Stock | 5P_COMPLETE | 72.92 | **69.31** | -3.61 | 33% |
| 05 | 31 | `EPAC` | `0000006955` | ENERPAC TOOL GROUP CORP | Class A Common Stock, $0. | NYSE | Class A Common  | 5P_COMPLETE | 70.21 | **68.97** | -1.24 | 39% |
| 06 | 33 | `ADUS` | `0001468328` | Addus HomeCare Corp | Common Stock, $0.001 par  | Nasdaq | Common Stock | 5P_COMPLETE | 68.28 | **68.34** | +0.06 | 41% |
| 07 | 01 | `QCOM` | `0000804328` | QUALCOMM INC/DE | Common Stock, $0.0001 par | Nasdaq | Common Stock | 5P_COMPLETE | 67.12 | **68.08** | +0.96 | 39% |
| 08 | 36 | `GIC` | `0000945114` | GLOBAL INDUSTRIAL Co | Common Stock, $0.01 par v | NYSE | Common Stock | 5P_COMPLETE | 64.37 | **66.30** | +1.93 | 39% |
| 09 | 12 | `FIZZ` | `0000069891` | NATIONAL BEVERAGE CORP | Common Stock, $0.01 par v | Nasdaq | Common Stock | 5P_COMPLETE | 62.09 | **64.78** | +2.69 | 32% |
| 10 | 04 | `ATR` | `0000896622` | APTARGROUP, INC. | Common Stock, $0.01 par v | NYSE | Common Stock | 5P_COMPLETE | 60.81 | **63.88** | +3.07 | 39% |
| 11 | 14 | `EFOR` | `0000890564` | Everforth Inc | Common Stock, $0.001 par  | Nasdaq | Common Stock | 5P_COMPLETE | 57.60 | **63.72** | +6.12 | 41% |
| 12 | 40 | `MTDR` | `0001520006` | Matador Resources Co | Common Stock, $0.01 par v | NYSE | Common Stock | 5P_COMPLETE | 62.04 | **62.34** | +0.30 | 39% |
| 13 | 38 | `AMRX` | `0001723128` | Amneal Pharmaceuticals, In | Class A Common Stock, $0. | NYSE | Class A Common  | 5P_COMPLETE | 57.43 | **61.42** | +3.99 | 39% |
| 14 | 24 | `REZI` | `0001740332` | RESIDEO TECHNOLOGIES, INC. | Common Stock, $0.001 par  | NYSE | Common Stock | 5P_COMPLETE | 59.46 | **60.87** | +1.41 | 41% |
| 15 | 21 | `NTCT` | `0001078075` | NETSCOUT SYSTEMS INC | Common Stock, $0.001 par  | Nasdaq | Common Stock | 5P_COMPLETE | 58.60 | **60.40** | +1.80 | 33% |
| 16 | 35 | `HIMS` | `0001773751` | Hims & Hers Health, Inc. | Class A Common Stock, $0. | NYSE | Class A Common  | 5P_COMPLETE | 60.05 | **59.55** | -0.50 | 39% |
| 17 | 03 | `SM` | `0000893538` | SM Energy Co | Common Stock, $0.01 par v | NYSE | Common Stock | 5P_COMPLETE | 56.65 | **56.99** | +0.34 | 39% |
| 18 | 16 | `WMT` | `0000104169` | Walmart Inc. | Common Stock, $0.10 par v | NYSE | Common Stock | 5P_COMPLETE | 53.06 | **56.17** | +3.11 | 39% |
| 19 | 30 | `SXT` | `0000310142` | SENSIENT TECHNOLOGIES CORP | Common Stock, $0.10 par v | NYSE | Common Stock | 5P_COMPLETE | 56.72 | **54.76** | -1.96 | 31% |
| 20 | 05 | `ALKT` | `0001529274` | ALKAMI TECHNOLOGY, INC. | Common Stock, $0.001 par  | Nasdaq | Common Stock | 5P_COMPLETE | 56.20 | **53.99** | -2.21 | 37% |
| 21 | 08 | `SCCO` | `0001001838` | SOUTHERN COPPER CORP/ | Common Stock, $0.01 par v | NYSE | Common Stock | 5P_COMPLETE | 60.09 | **53.30** | -6.79 | 29% |
| 22 | 07 | `XERS` | `0001867096` | Xeris Biopharma Holdings,  | Common Stock, $0.0001 par | Nasdaq | Common Stock | 5P_COMPLETE | 52.09 | **52.54** | +0.45 | 37% |
| 23 | 15 | `RES` | `0000742278` | RPC INC | Common Stock, $0.10 par v | NYSE | Common Stock | 5P_COMPLETE | 46.60 | **50.72** | +4.12 | 37% |
| 24 | 28 | `VSH` | `0000103730` | VISHAY INTERTECHNOLOGY INC | Common Stock, $0.10 par v | NYSE | Common Stock | 5P_COMPLETE | 47.75 | **50.66** | +2.91 | 41% |
| 25 | 39 | `SAH` | `0001043509` | SONIC AUTOMOTIVE INC | Class A Common Stock, $0. | NYSE | Class A Common  | 5P_COMPLETE | 52.93 | **50.38** | -2.55 | 39% |
| 26 | 20 | `CNR` | `0001710366` | Core Natural Resources, In | Common Stock, $0.01 par v | NYSE | Common Stock | 5P_COMPLETE | 40.15 | **45.10** | +4.95 | 35% |
| 27 | 27 | `ANDE` | `0000821026` | Andersons, Inc. | Common Stock, no par valu | Nasdaq | Common Stock | 5P_COMPLETE | 37.66 | **42.14** | +4.48 | 33% |
| 28 | 11 | `PXLW` | `0001040161` | PIXELWORKS, INC | Common Stock, $0.001 par  | Nasdaq | Common Stock | 5P_COMPLETE | 33.90 | **39.97** | +6.07 | 30% |
| 29 | 09 | `DK` | `0001694426` | Delek US Holdings, Inc. | Common Stock, $0.01 par v | NYSE | Common Stock | 5P_COMPLETE | 36.69 | **39.09** | +2.40 | 37% |
| 30 | 02 | `PTON` | `0001639825` | PELOTON INTERACTIVE, INC. | Class A Common Stock, $0. | Nasdaq | Class A Common  | 5P_COMPLETE | 35.83 | **38.80** | +2.97 | 33% |
| 31 | 37 | `JBTM` | `0001433660` | JBT MAREL Corp | Common Stock, $0.01 par v | NYSE | Common Stock | 5P_COMPLETE | 43.47 | **37.80** | -5.67 | 31% |
| 32 | 22 | `FTEK` | `0000846913` | FUEL TECH, INC. | Common Stock, $0.01 par v | Nasdaq | Common Stock | 5P_COMPLETE | 46.41 | **35.98** | -10.43 | 30% |
| 33 | 17 | `NIQ` | `0002054696` | NIQ Global Intelligence pl | Ordinary Shares, $0.01 pa | NYSE | Ordinary Shares | INSUFFICIENT | 30.98 | **27.41** | -3.57 | 15% |
| 34 | 29 | `MGTX` | `0001735438` | MeiraGTx Holdings plc | Ordinary Shares, $0.00003 | Nasdaq | Ordinary Shares | 5P_COMPLETE | 29.23 | **25.67** | -3.56 | 35% |
| 35 | 19 | `DNTH` | `0001690585` | Dianthus Therapeutics, Inc | Common Stock, $0.001 par  | Nasdaq | Common Stock | 5P_COMPLETE | 20.93 | **23.85** | +2.92 | 28% |
| 36 | 25 | `PLSE` | `0001625101` | PULSE BIOSCIENCES, INC. | Common Stock, $0.001 par  | Nasdaq | Common Stock | 5P_COMPLETE | 18.76 | **19.59** | +0.83 | 18% |
| 37 | 26 | `SNDA` | `0001043000` | SONIDA SENIOR LIVING, INC. | Common Stock, $0.01 par v | NYSE | Common Stock | 5P_COMPLETE | 18.47 | **17.99** | -0.48 | 25% |
| 38 | 23 | `LION` | `0002052959` | Lionsgate Studios Corp. | Common Shares, no par val | NYSE | Common Shares | 5P_COMPLETE | 16.21 | **16.22** | +0.01 | 28% |
| 39 | 06 | `XENE` | `0001582313` | Xenon Pharmaceuticals Inc. | Common Shares, no par val | Nasdaq | Common Shares | 5P_COMPLETE | 15.52 | **15.89** | +0.37 | 20% |
| 40 | 32 | `MREO` | `0001719714` | Mereo BioPharma Group plc | Ordinary Shares, GBP 0.00 | Nasdaq | Ordinary Shares | 4P_SUFFICIENT | 13.95 | **15.56** | +1.61 | 17% |

---

## 3. Verificación de Puertas Metodológicas Congeladas

### 3.1 Puertas de Identidad y Elegibilidad de Títulos (Triple Gate)
| Puerta Contractual | Requerimiento | Resultado Observado | Estado |
| :--- | :---: | :---: | :---: |
| **Identidad del Emisor Legal (Nivel 1)** | 40 de 40 | 40 de 40 verificados | **PASS** |
| **Identidad de Security Canónica (Nivel 2)** | 40 de 40 | 40 de 40 verificados | **PASS** |
| **Elegibilidad de Common Equity (Sin Warrants/Derivados)** | 40 de 40 | 40 de 40 comunes | **PASS** |
| **Unicidad y Cero Solapamiento de CIKs** | 0 en previas 126 | 0 solapamientos | **PASS** |

### 3.2 Puertas de Estabilidad Temporal (Política Opción C, N=38)
| Métrica de Estabilidad | Umbral Exigido | Valor Observado | Estado |
| :--- | :---: | :---: | :---: |
| **Correlación de Rangos de Spearman** | $\ge 0.85$ | **0.9768** | **PASS** |
| **Tau de Kendall** | $\ge 0.70$ | **0.8890** | **PASS** |
| **Tasa de Deriva Severa ($> 15.0$ pts)** | $\le 10.0\%$ | **0.00%** (0/38) | **PASS** |
| **Deriva Absoluta Mediana** | $\le 5.0$ pts | **1.20** pts | **PASS** |
| **Movimiento Absoluto de Rango Mediano** | $\le 4.0$ posiciones | **1.0** pos | **PASS** |
| **Movimiento de Rango Percentil 90 (P90)** | $\le 10.0$ posiciones | **4.0** pos | **PASS** |
| **Deriva Severa por Cobertura No Justificada** | $0.0\%$ | **0.0%** | **PASS** |

### 3.3 Puertas de Arquitectura de Crecimiento (Growth V2)
| Criterio de Arquitectura Growth V2 | Umbral Exigido | Valor Observado | Estado |
| :--- | :---: | :---: | :---: |
| **Máxima Correlación Par a Par (Pearson)** | $\le 0.80$ | **0.4449** | **PASS** |
| **Desviación Estándar de la Dimensión** | $\ge 10.0$ | **26.39** | **PASS** |
| **Tasa de Saturación de Techo ($\ge 99.0$)** | $\le 10.0\%$ | **0.00%** (0/40) | **PASS** |
| **Incremental Cash Conversion Bloqueado** | `score = None` | Cumplido | **PASS** |
| **Peso de Margen Bruto No Distorsionado** | Sin sustitución | Cumplido | **PASS** |
| **Sustitución Heurística por Margen Operativo** | Prohibida | Cero proxies | **PASS** |

### 3.4 Auditoría de Hechos Primarios XBRL (Submuestra de 12 Entidades, 19 Conceptos)
| Concepto de Auditoría XBRL | Métrica / Ratio | Porcentaje | Dictamen |
| :--- | :---: | :---: | :---: |
| **Clasificación en Libro Contable** | 228 / 228 | 100.0% | Completo |
| **Cobertura de Comparación Numérica** | 201 / 228 | 88.16% | Informado |
| **Coincidencia Exacta en Comparables** | 201 / 201 | 100.0% | **Exact Match** |
| **Omisiones Estructurales Legítimas** | 27 conceptos | 11.84% | Sin revelación requerida |
| **Discrepancias No Resueltas** | 0 conceptos | 0.0% | **Zero Residual** |
| **Discrepancias Materiales** | 0 conceptos | 0.0% | **Zero Error** |
| **Dictamen de Submuestra XBRL** | — | — | **PASSED_WITH_DISCLOSURE_LIMITATIONS** |

### 3.5 Integración Shadow y Aislamiento Negativo
| Verificación de Integración | Eventos / Estado | Umbral | Resultado |
| :--- | :---: | :---: | :---: |
| **Eventos Shadow Publicados** | 40 payloads | 40 | **VERIFIED** |
| **Verificación de Consulta en Store por Clave** | 40 de 40 | 40 | **VERIFIED** |
| **Eventos de Routing hacia Producción** | 0 eventos | 0 | **ISOLATED** |
| **Eventos hacia Investment Score Engine** | 0 eventos | 0 | **ISOLATED** |
| **Eventos hacia Portfolio Optimizer** | 0 eventos | 0 | **ISOLATED** |
| **Modificación de Archivos de Producción** | 0 archivos | 0 | **ISOLATED** |
| **Motor de Fallback FAST V1** | Activo e Invariante | Disponible | **PRESERVED** |

---

## 4. Cadena de Custodia Criptográfica y Sellado en Registro Git

Todos los eventos de la validación se encuentran registrados secuencialmente en `validation_seal_registry.jsonl` bajo `VAL-20260918-CONFIRMATORY-COHORT5-SHADOW4`:

| Secuencia | Tipo de Evento | Commit Fuente | Hash del Evento | Artefacto Sellado |
| :---: | :--- | :---: | :---: | :--- |
| 1 | `PROTOCOL_SEALED` | `bdbe7c2` | `41dc7b2a...` | `company_score_v2_shadow_4_cohort_5_confirmatory_protocol.json` |
| 2 | `UNIVERSE_SEALED` | `bdbe7c2` | `c0061fa7...` | `eligible_universe_after_security_selector_repair.json` |
| 3 | `EXCLUSIONS_SEALED` | `bdbe7c2` | `2d3b304c...` | `cohort_5_previous_cik_exclusion_manifest.json` |
| 4 | `SELECTION_SEALED` | `73b75ad` | `3ab26c05...` | `cohort_5_selection.json` |
| 5 | `EXECUTION_STARTED` | `15c8733` | `f316e0b9...` | `cohort_5_selection.json` |
| 6 | `RESULTS_SEALED` | `pending` | `207c6c6f...` | `cohort_5_results.json` |
| 7 | `VALIDATION_VERDICT_SEALED` | `pending` | `8d277ca2...` | `cohort_5_validation_verdict.json` |

Estado de verificación de la cadena: `VERIFIED_LOCAL_CHAIN_ONLY` (7/7 eventos verificados sin rupturas de hash ni saltos de secuencia).

---

## 5. Postura Contractual y Conclusión Final

La validación confirmatoria combinada de Shadow.4 queda formalmente **superada y cerrada** tras la ejecución exitosa de Cohorte 5.

- No se requieren ni autorizan más cohortes de validación analítica.

- La política temporal (Opción C) y el motor de crecimiento (Growth V2) quedan definitivamente confirmados como robustos, reproducibles y estables.

- El entorno permanece contractualmente en `FAST_ACTIVATION_STATE = SHADOW_ONLY` hasta que se disponga el protocolo de canary y la calibración formal de umbrales de cobertura para producción.
