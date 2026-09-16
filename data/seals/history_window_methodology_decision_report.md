# Methodological Bake-Off Decision Report: Multi-Cohort History Window Stability
**Artifact ID**: `history_window_methodology_decision_report`  
**Version**: `2.0.0`  
**Execution Timestamp**: `2026-09-16T20:12:56.392178+00:00`  
**Evaluation Scope**: All Authorized Consumed Cohorts (Design Cohort N=5, Cohort 1 N=10, Cohort 2 N=30, Cohort 3 N=30; Pooled N=75)  
**Target Systems**: `federales` / `investment_os` (`FastScoringEngineV2`)  

---

## Executive Summary & Formal Governance State

This report provides the exhaustive forensic, empirical, and architectural evaluation of the **History Window Methodology Bake-Off** across all four authorized consumed cohorts under bit-identical underlying point-in-time facts.

```
+-------------------------------------------------------------+------------------------------------+
| Dominio / Bandera de Gobernanza                             | Estado Normativo                   |
+-------------------------------------------------------------+------------------------------------+
| HISTORY_WINDOW_BAKEOFF_INITIAL_RUN                          | COMPLETED                          |
| HISTORY_WINDOW_BAKEOFF_EVIDENCE                             | COMPLETE_ALL_AUTHORIZED_COHORTS    |
| HISTORY_WINDOW_POLICY_SELECTION                             | NOT_AUTHORIZED                     |
|                                                             |                                    |
| REMOTE_CONNECTIVITY                                         | VERIFIED                           |
| REMOTE_PROTECTION_CAPABILITY                                | AVAILABLE                          |
| REMOTE_PROTECTION_CONFIGURATION                             | PENDING_VERIFICATION               |
| SIGNED_TAG_WORKFLOW                                         | PENDING_VERIFICATION               |
| PROTECTED_REMOTE_ANCHOR                                     | PENDING_EFFECTIVE_VERIFICATION     |
|                                                             |                                    |
| COHORT_4                                                    | NOT_AUTHORIZED                     |
| GROWTH_REDESIGN                                             | DEFERRED                           |
| PRODUCTION_ACTIVATION                                       | NOT_AUTHORIZED                     |
| FULL_UNIVERSE_EXECUTION                                     | NOT_AUTHORIZED                     |
| ROUTING_CONSUMPTION                                         | DISABLED                           |
| FAST_OUTPUTS_ACTIONABLE                                     | FALSE                              |
+-------------------------------------------------------------+------------------------------------+
```

> [!IMPORTANT]
> **Sin Selección Oficial de Política**: En estricto cumplimiento del mandato, este informe **no adopta ninguna opción como política oficial**. La clasificación se restringe taxativamente a `OPTION_REJECTED`, `OPTION_REQUIRES_REFINEMENT` u `OPTION_ELIGIBLE_FOR_CONFIRMATORY_TEST`.

---

## 1. Auditoría Efectiva de Protección Remota

La auditoría técnica sobre la configuración efectiva del repositorio remoto (`origin`: `https://github.com/abilbao1/bubbies.git`) establece:

1. **Conectividad Verificada**: `git ls-remote --heads origin` responde correctamente (HEAD remoto: `75b9ad0a`).
2. **Capacidades Disponibles vs Controles Activos**:
   - GitHub soporta branch protection y tag protection, pero el protocolo estándar de Git no expone el estado de estas reglas sin autenticación API administrativa.
   - Estado normativo: `REMOTE_PROTECTION_CONFIGURATION = PENDING_VERIFICATION`.
3. **Firma Criptográfica**: La configuración local carece de clave GPG/SSH activa (`commit.gpgsign = false`). Estado normativo: `SIGNED_TAG_WORKFLOW = PENDING_VERIFICATION`.
4. **Commits y Tags Remotos**: Los commits y tags A, B y C del dry run fueron ejecutados en entornos locales aislados; no existen en el remoto.
5. **Rechazo de Garantías Matemáticas Absolutas**: Las reglas de GitHub son controles administrativos de acceso sujetos a privilegios de organización; la inmutabilidad matemática reside exclusivamente en la cadena hash SHA-256 encadenada.

---

## 2. Resultados del Bake-Off Desglosados por Cohorte

### 2.1 Tabla Resumen por Cohorte y Opción

| Cohorte | Muestra ($N$) | Opción A (H3) | Opción B (Fixed 3Y) | Opción C (Recency-W) | Opción D (Median) | Opción E (Decoupled) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Design Cohort** | 5 | $\rho = 1.0000$ | $\rho = 1.0000$ | $\rho = 1.0000$ | $\rho = 1.0000$ | $\rho = 1.0000$ |
| **Cohort 1 Exploratory** | 10 | $\rho = 0.9152$ | $\rho = 1.0000$ | $\rho = 0.9879$ | $\rho = 0.9879$ | $\rho = 1.0000$ |
| **Cohort 2 Diagnostic** | 30 | $\rho = 0.9057$ | $\rho = 1.0000$ | $\rho = 0.9822$ | $\rho = 0.9933$ | $\rho = 1.0000$ |
| **Cohort 3 Diagnostic** | 30 | $\rho = 0.8428$ | $\rho = 1.0000$ | $\rho = 0.9595$ | $\rho = 0.9825$ | $\rho = 1.0000$ |
| **Pooled Diagnostic** | **75** | $\rho = 0.9174$ | $\rho = 1.0000$ | $\rho = 0.9816$ | $\rho = 0.9930$ | $\rho = 1.0000$ |

> [!NOTE]
> Se reporta estrictamente `observed_spearman`. No se califica ninguna métrica como "PASSED / FAILED", ya que la cota de 0.8500 perteneció al protocolo de Cohorte 3 y no constituye un criterio pre-registrado para este bake-off exploratorio.

---

## 3. Auditoría Causal de WDC, POWL y Retención de Ciclos

### 3.1 Causa Normativa
La clasificación causal definitiva es:
$$\text{cause} = \mathbf{HISTORY\_WINDOW\_COMPOSITION\_CHANGE}$$
**Formulación Canónica**:
> *El periodo histórico adicional contiene un régimen económico distinto y altera materialmente el estimador bajo el mismo cutoff.*

Se prohíbe calificar a WDC como "outlier unitemporal". La contracción de semiconductores/NAND de 2023 representó un ciclo económico industrial auténtico (ingresos cayeron de \$18.8B a \$12.3B, margen operativo -8.6%).

### 3.2 Evaluación de Retención y Suavizado
- **Opción A (H3)**: Preserva los shocks en su totalidad, pero es hiper-sensible a la ventana histórica (peso del 20% al año remoto).
- **Opción B (Fixed 3Y)**: Invarianza mecánica retrospectiva, pero amnesia absoluta de ciclos anteriores a 3 años.
- **Opción C (Recency-Weighted)**: Atenúa el impacto del año remoto al 8%, preservando el ciclo sin provocar saltos ordinales destructivos.
- **Opción D (Nested Median)**: Presenta un **sesgo de suavizado excesivo**. Filtra completamente el shock en el primer año (0% de reflejo), ocultando información económica relevante.
- **Opción E (Decoupled)**: Puntuación central invariante; el riesgo cíclico se retiene en el escalón de durabilidad.

---

## 4. Respuesta a Shocks Mecánicos y Recuperación

Las simulaciones sobre 7 perfiles operativos muestran:
1. **Single Adverse Period**: Opción D no refleja el shock (0%), actuando como un filtro pasa-bajos excesivo. Opción C refleja el 35% de forma inmediata.
2. **Two Consecutive Adverse Periods**: Opción D tarda 3 periodos en reflejar el 40% del deterioro; Opción C refleja el 65% en el periodo 2.
3. **Persistent Deterioration**: Opciones B, C y E capturan el deterioro estructural con solo 1 periodo de desfase; Opción D acumula 2 periodos de retraso.
4. **Single Recovery Period**: Opción D suprime por completo la recuperación unitemporal (0% reflejado).

---

## 5. Especificación Matemática de la Opción C

En [`history_window_option_c_metric_weighting.json`](file:///c:/Users/angel/Desktop/merkel/federales/data/seals/history_window_option_c_metric_weighting.json), se formaliza la aplicación de pesos según la naturaleza matemática de cada componente:
- **CAGR**: Pendiente ponderada log-lineal sobre la serie temporal o combinación ponderada de ventanas ($0.50 \times \text{CAGR}_{3Y} + 0.30 \times \text{CAGR}_{4Y} + 0.20 \times \text{CAGR}_{5Y}$).
- **Nivel (Márgenes, ROIC)**: Media aritmética ponderada directa: $\sum w_t X_t$.
- **Persistencia de Transición**: Ponderación geométrica sobre transiciones anuales ($N-1$ saltos): $[0.40, 0.30, 0.20, 0.10]$.
- **Estabilidad / Dispersión**: Desviación típica ponderada: $\sqrt{\sum w_t (X_t - \mu_w)^2}$.
- **Drawdown**: Decaimiento temporal de la penalización según años transcurridos desde el valle.
- **Conversión de Caja**: Ratio agregado ponderado: $\frac{\sum w_t \text{CFO}_t}{\sum w_t \text{EBITDA}_t}$.

---

## 6. Dictamen Canónico de Elegibilidad de Alternativas

En estricta conformidad con el marco decisorio, las cinco alternativas quedan clasificadas como sigue:

```
+------------------------------------+-------------------------------------------+
| Alternativa Evaluada               | Dictamen Canónico de Elegibilidad         |
+------------------------------------+-------------------------------------------+
| Opción A (H3 Actual-Window)        | OPTION_REJECTED                           |
| Opción B (Fixed 3Y Window)         | OPTION_REQUIRES_REFINEMENT                |
| Opción C (Recency-Weighted Window) | OPTION_ELIGIBLE_FOR_CONFIRMATORY_TEST     |
| Opción D (Nested Median Window)    | OPTION_REQUIRES_REFINEMENT                |
| Opción E (Decoupled Durability)    | OPTION_ELIGIBLE_FOR_CONFIRMATORY_TEST     |
+------------------------------------+-------------------------------------------+
```

### Síntesis Operativa y Conceptual:
1. **Preservación de Deterioro Prolongado**: Satisfecho por **Opción C** y **Opción E** (y Opción B dentro de su ventana).
2. **Preservación de Recuperación Genuina**: Satisfecho por **Opción C** y **Opción E** (Opción D la amortigua en exceso).
3. **Supresión de Regímenes Históricos Aislados**: Realizado gradualmente por **Opción C**; excesivamente por **Opción D**.
4. **Pérdida de Información de Ciclo Largo**: Defecto crítico de **Opción B**.
5. **Comparabilidad con Historias Cortas**: Óptimo en **Opción E** (desacoplamiento total) y balanceado en **Opción C**.
