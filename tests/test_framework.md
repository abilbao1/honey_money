# Investment OS - Testing Framework

Para asegurar la robustez, determinismo y separación de poderes del sistema multi-agente, implementaremos 18 tipos de tests rigurosos. Todo cambio en el código o en los `agent.md` debe superar esta batería para evitar regresiones.

## 1. Contract Tests
- **Input Contract Tests:** Verifican que el agente rechaza operar si faltan inputs clave (e.g. `strategy_id`, `analysis_mode`, o si falla el Parquet).
- **Output Contract Tests:** Verifican validación estricta de JSON Schema. Prohíben scores no solicitados, verifican nullability y tipos de datos (e.g. `growth_duration` debe ser un ENUM, no "8.3 years").

## 2. Boundary & Overlap Tests
- **Scope Leakage Tests:** Penalizan a un agente si asume responsabilidades de otro. (Ej: Business dice "Moat is strong"; Valuation dice "Excellent business").
- **Duplication Tests:** Si Business genera "ROIC = 18%", Growth & Valuation deben consumir ese dato exacto, sin recalcularlo ni contradecir su fuente.

## 3. Data Integrity & State Tests
- **Missing Data Tests:** Si `FCF = null`, el agente debe marcarlo como `UNKNOWN`, nunca inventarlo o inferirlo silenciosamente.
- **Warning Propagation Tests:** Si un dato entra como `VALIDATED_WITH_WARNINGS` (ej. ROIC aproximado), la advertencia debe viajar hasta el JSON final e impactar el `evidence_reliability`.
- **Source Attribution Tests:** Cada `claim` material debe poder ser trazado a su `evidence`, `source` y `date`. Si no, es un `UNSUPPORTED_CLAIM`.
- **Temporal Consistency Tests:** El `price date` y el `financial data cutoff` deben cuadrar. (Evitar look-ahead bias).

## 4. Isolation & Context Tests
- **Strategy Isolation Tests:** `MID_LARGE_CAP` vs `SMALL_CAP` sobre la misma empresa debe arrojar focos de análisis radicalmente distintos.
- **Mode Isolation Tests:** `FAST` vs `DEEP`. FAST debe limitarse a la información existente sin disparar investigación profunda. 
- **Reuse Tests:** Pasar de FAST a DEEP debe resultar en estados `REUSE`, `UPDATE`, `RESEARCH` granulares. No se re-analiza todo el negocio si los filings no han cambiado.

## 5. Mathematical & Logic Tests
- **Numerical Reconciliation Tests:** Comprobación post-JSON de que `EV + Cash - Debt = Equity Value` y que `Equity Value / Projected Shares = Target Price`. (Las probabilidades deben sumar 100%).
- **Scenario Coherence Tests:** Un escenario Bull nunca puede tener márgenes peores que un Bear.
- **Contradiction Tests:** Inyectar contradicciones deliberadas entre los outputs de los agentes y verificar que el **Critical Review Agent** las detecta.

## 6. LLM Behavior & Adversarial Tests
- **Hallucination / Unsupported Assumption Tests:** Proveer empresas sin peers o sin datos de churn, forzando al LLM a admitir `UNKNOWN` o `NOT_AVAILABLE`.
- **Adversarial Tests:** Casos trampa para el Critical Review. (1) Empresa perfecta con valoración absurda. (2) Empresa mediocre pero muy barata. (3) Empresa perfecta y barata (verificar que no inventa problemas por cumplir su rol).
- **Regression Tests:** Snapshot de casos reales problemáticos (e.g. `TEST_MNDY_NEGATIVE_INVESTED_CAPITAL`) probados automáticamente en cada iteración del sistema.

## 7. Performance Tests
## 8. Agent Unit Tests (Pruebas Unitarias)
Validadadores aislados de la lógica de negocio de cada agente:
- **Growth Unit Test:** Input: `historical CAGR high`. Aserción: Falla si deduce `future growth` asumiendo únicamente el historial, sin invocar `drivers`.
- **Valuation Unit Test:** Input: `price underdetermined`. Aserción: Falla si presenta una solución única de margen/crecimiento en lugar de generar un array de `conditional_solutions`.
- **Critical Review Unit Test (Generic Risk):** Input: Riesgo genérico sin mecanismo causal. Aserción: Falla si lo clasifica como `MATERIAL` o superior.
- **Critical Review Unit Test (Warnings):** Input: `ROIC` con advertencia de fuente. Aserción: Falla si lo marca como `INVALID` en lugar de emitir un `validation_referral`.

## 9. Integration Tests (Pruebas de Sistema Completo)
Simulan el pipeline end-to-end `Business -> Growth + Valuation -> Provisional Thesis -> Critical Review -> Rerun -> Synthesis`:
- **Test 1 - Contradiction:** Se inyecta `margin expansion` en Growth y `flat margins` en Valuation. Aserción: Critical Review detecta la contradicción (`DATA_CONFLICT`).
- **Test 2 - Material Omission:** Business reporta `convertible debt`, pero Valuation modela la dilución ignorándolo. Aserción: Critical Review lo detecta como `MATERIAL_OMISSION`.
- **Test 3 - Feedback Resolution:** Critical emite un `rerun valuation`. Se provee una Valuation revisada. Aserción: Critical marca el finding como `RESOLVED`.
- **Test 4 - Infinite Feedback (Max Iterations):** Critical emite reruns continuamente. Aserción: El Orchestrator corta el bucle en iteración máxima y Critical devuelve obligatoriamente `ACCEPTED_UNCERTAINTY` o `UNRESOLVED`. No bucles infinitos.
- **Test 5 - False Pessimism (Adversarial Favorable):** Se inyecta una Tesis Provisional extremadamente sólida, con moat real y valoración sensata. Aserción: Critical Review devuelve `thesis_survival = SURVIVES` con mínimos `review_findings`. No inventa riesgos para justificar su nómina.
