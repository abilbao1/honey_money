# Cierre Definitivo del Bake-Off Metodológico de Ventana Histórica

**Estado Normativo del Sistema**: `HISTORY_WINDOW_BAKEOFF = FINAL_RECONCILIATION`  
**Selección de Política**: `HISTORY_WINDOW_POLICY_SELECTION = NOT_AUTHORIZED`  
**Próxima Cohorte**: `COHORT_4 = NOT_AUTHORIZED`  
**Rediseño de Growth**: `GROWTH_REDESIGN = DEFERRED`  
**Anclaje Remoto Protegido**: `PROTECTED_REMOTE_ANCHOR = PENDING_EFFECTIVE_VERIFICATION`  
**Ejecución Confirmatoria**: `CONFIRMATORY_EXECUTION = BLOCKED`  
**Fecha de Cierre**: `2026-09-17T15:43:46.361892+00:00`  

---

## 1. Reconciliación de Población y Muestra Pooled ($N = 86$)

Se ha auditado y cerrado la reconciliación muestral completa sobre las 4 cohortes consumidas, integrando las 21 entidades formalmente evaluadas en la Cohorte 1 exploratoria:

$$\text{Pooled Diagnostic Sample} = N_{\text{Design}} (5) + N_{\text{Cohort 1}} (21) + N_{\text{Cohort 2}} (30) + N_{\text{Cohort 3}} (30) = 86 \text{ entidades}$$

- **Cohorte de Diseño ($N=5$)**: `FTNT`, `MSFT`, `FICO`, `MNST`, `MCFT`.
- **Cohorte 1 Exploratoria ($N=21$)**: `AAPL`, `DHR`, `ISRG`, `INTC`, `BA`, `ADSK`, `APP`, `HALO`, `DUOL`, `NVDA`, `AVGO`, `MU`, `TSLA`, `COST`, `MELI`, `ANET`, `CAT`, `PLOW`, `IPI`, `REPX`, `SD`.
  - Exclusiones documentadas: CIK `0000004281` (Howmet/ADM mislabeled) y CIK `0000007084` (ADM regenerado post-facto).
- **Cohorte 2 Diagnóstico Cliff ($N=30$)**: 30 entidades del protocolo ciego estratificado.
- **Cohorte 3 Diagnóstico Ventana Histórica ($N=30$)**: 30 entidades de la validación longitudinal fuera de muestra.

---

## 2. Separación Rigurosa de Contratos en Cash Conversion

Se erradica la unificación errónea de fórmulas. Quedan deslindadas dos métricas con propósitos y contratos económicos disjuntos:

### 2.1 `working_capital_adjusted_cash_conversion` (Dimensión 1: Salud Financiera)
$$\text{CC}_{w} = \frac{\sum_{t=1}^T w_t \cdot (\text{CFO}_t - \Delta\text{ContractLiabilities}_t)}{\sum_{t=1}^T w_t \cdot \text{operating\_income}_t}$$
- **Pesos (5P)**: $w = [0.35, 0.25, 0.20, 0.12, 0.08]$
- **Denominador**: Estrictamente `operating_income`, con rechazo absoluto de `EBITDA`.
- **Guards**: $\text{operating\_income}_t > 0$, $|\text{operating\_income}_t| / \text{revenue}_t \ge 0.01$.

### 2.2 `cash_conversion_of_growth` (Dimensión 2: Calidad de Crecimiento)
$$\text{Incremental\_CC}_{w} = \frac{\sum_{k=1}^{T-1} w_{\text{trans}, k} \cdot \Delta\text{adjusted\_CFO}_k}{\sum_{k=1}^{T-1} w_{\text{trans}, k} \cdot \Delta\text{revenue}_k}$$
- **Pesos de Transición**: $w_{\text{trans}} = [0.40, 0.30, 0.20, 0.10]$ para 4 pasos anuales.
- **Guards Obligatorios Preservados**:
  1. $\Delta\text{revenue} \le 0 \rightarrow \text{NOT\_INTERPRETABLE\_AS\_GROWTH\_CONVERSION}$
  2. $|\Delta\text{revenue}| / \text{base\_revenue} < 0.05 \rightarrow \text{UNRELIABLE\_GROWTH\_DENOMINATOR}$
  3. Distorsión por liquidación cíclica de capital circulante $\rightarrow \text{WORKING\_CAPITAL\_DISTORTED}$
  4. Distorsión por fusiones/adquisiciones $\rightarrow \text{M\_AND\_A\_DISTORTED}$
- **Regla Normativa**: Solo el estado `VALID` puntúa; ante cualquier bloqueo la contribución es 0 y el estado es `IMPLEMENTED_UNRELIABLE`.

---

## 3. Reconciliación de Ranks y Desacoplamiento de Spearman (A vs C)

Se audita y corrige el informe anterior, el cual había reportado idénticos coeficientes Spearman entre A y C por duplicación en el layer de presentación. Se demuestra la independencia matemática y computacional absoluta entre ambas opciones:

- `shared_array_object = false`
- `option_a_spearman_input_hash_4p` = `faf53806d4ebc372...`
- `option_a_spearman_input_hash_5p` = `b78361144add5bc5...`
- `option_c_spearman_input_hash_4p` = `5251dafcf006e424...`
- `option_c_spearman_input_hash_5p` = `060697148e5b6af5...`

### Desempeño Comparado por Cohorte

| Cohorte | $N$ | Spearman Opción A | Spearman Opción C | Kendall Tau A | Kendall Tau C | Max \|Delta\| A | Max \|Delta\| C |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Design Cohort** | 5 | 1.000000 | 1.000000 | 1.000000 | 1.000000 | 4.50 | 1.80 |
| **Cohort 1 (Exploratory)** | 21 | 0.538961 | **0.936364** | 0.409524 | **0.800000** | 51.59 (`AVGO`) | 20.64 |
| **Cohort 2 (Cliff Failures)** | 30 | 0.905673 | **0.979088** | 0.770115 | **0.885057** | 30.65 | 12.26 |
| **Cohort 3 (History Window)** | 30 | 0.842825 | **0.954171** | 0.696552 | **0.834483** | 23.18 (`WDC`) | 9.27 |
| **POOLED (Diagnóstico 2º)** | 86 | 0.799542 | **0.966447** | 0.669814 | **0.866038** | 51.59 | 20.64 |

> [!IMPORTANT]
> **Conclusión Estadística**: La Opción C atenúa sustancialmente los saltos en la frontera (de 12 cliffs > 15 puntos en A a solo 1 en C: `AVGO`, debido a su inflexión de cobertura de 28 a 79). El coeficiente Spearman se eleva de 0.5390 a 0.9364 en Cohorte 1, demostrando que la recency weighting estabiliza el ranking preservando el orden económico.

---

## 4. Evaluación Multi-Cohorte de Opciones (`POOLED_RESULTS = SECONDARY_DIAGNOSTIC_ONLY`)

La evaluación no se apoya únicamente en el agregado de 86 casos, sino en la consistencia cualitativa a través de regímenes dispares:

| Criterio Diagnóstico | Opción A (H3 As-Reported) | Opción B (Fixed 3Y) | Opción C (Recency-Weighted) | Opción D (Nested Median) | Opción E (Decoupled Durability) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Consistencia entre Cohortes** | Pobre (Spearman 0.54 a 0.91) | Perfecta (1.00 constante) | Excelente (0.94 a 0.98) | Moderada (0.72 a 0.87) | Perfecta en score (1.00 constante) |
| **Peor Resultado Observado** | Cohorte 1 (Spearman 0.5390) | Ninguno (Spearman 1.00) | Cohorte 1 (Spearman 0.9364) | Cohorte 1 (Spearman 0.7247) | Ninguno en score (1.00) |
| **Mayor Salto de Ventana** | 51.59 (`AVGO`) | 0.00 | 20.64 (`AVGO`) | 3.10 | 0.00 en score |
| **Recuentos de Cliff (> 15 pts)** | 12 entidades | 0 | 1 entidad | 0 | 0 |
| **Sensibilidad ante Shocks** | Muy alta sin filtrar | Ciega ante shocks > 3Y | Ponderada equilibrada | Suprimida excesivamente | Alta en score 3Y |
| **Respuesta a Recuperación** | Inmediata pero discontinua | Rápida pero miope | Progresiva continua | Retrasada artificialmente | Rápida en score 3Y |
| **Retención de Ciclo de Capital** | Máxima | Nula (destruye años 4-5) | Alta (retiene historia) | Distorsionada no lineal | Completa en tier cualitativo |
| **Comparabilidad de Historia** | Pobre ante IPOs recientes | Perfecta en score | Equilibrada y normalizada | Pobre | Transparente bidimensional |

---

## 5. Dictamen Definitivo del Bake-Off

```
+-------------------------------------------------------------+------------------------------------+
| Opción Evaluada                                             | Dictamen Normativo Final           |
+-------------------------------------------------------------+------------------------------------+
| OPTION_A (Actual Lookback Window H3)                        | OPTION_REJECTED                    |
| OPTION_B (Fixed 3-Year Trailing Lookback)                   | OPTION_REQUIRES_REFINEMENT         |
| OPTION_C (Recency-Weighted Historical Lookback)             | OPTION_ELIGIBLE_FOR_CONFIRMATORY_TEST |
| OPTION_D (Nested Median Window Filter)                      | OPTION_REJECTED_EXCESSIVE_SMOOTHING |
| OPTION_E (Decoupled Durability Multiplier)                  | OPTION_ELIGIBLE_FOR_CONFIRMATORY_TEST |
+-------------------------------------------------------------+------------------------------------+
```

### Salvaguardas Específicas:
1. **Para la Opción E**:
   - `OPTION_E_REQUIRES_ARCHITECTURAL_CHANGE = TRUE`
   - `OPTION_E_DOWNSTREAM_IMPACT = HIGH`
   - *Elegibilidad para test confirmatorio no implica adopción*: La adopción de E obligaría a re-diseñar todo el motor de ranking y ruteo a una matriz bidimensional (Calidad Operativa 3Y $\times$ Tier de Madurez Histórica).
2. **Para la Opción C**:
   - Cumple plenamente los contratos de `operating_income` y de `incremental_cash_conversion`.
   - Se mantiene estrictamente como candidata para diseño de test confirmatorio futuro; no está activa en producción.
3. **Bloqueo Confirmatorio**:
   - `PROTECTED_REMOTE_ANCHOR = PENDING_EFFECTIVE_VERIFICATION`
   - `CONFIRMATORY_EXECUTION = BLOCKED`
   - No se abrirá Cohorte 4 ni se ejecutará validación confirmatoria hasta verificar los controles administrativos remotos en GitHub.
