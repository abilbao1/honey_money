# Dictamen de Correcciones Previas a Fase 1 y Autorización de Fase 2A

**Fecha:** 2026-09-21  
**Referencia Normativa:** DEC-20260921-011  
**Estado:** `CORRECTIONS_VERIFIED_PHASE_2A_AUTHORIZED`

---

## 1. Resumen Ejecutivo

En cumplimiento estricto del mandato de la Dirección, se han corregido y verificado las cinco inconsistencias identificadas en la entrega anterior:

1. **Cash Conversion Contractual:** Se explicitó la definición completa de `working_capital_cash_inflow_t`, `working_capital_adjusted_CFO_t` y la ponderación temporal canónica `[0.35, 0.25, 0.20, 0.12, 0.08]`. Se confirmó que el runtime productivo de FAST 2.0.0 consume adjusted CFO, clasificando el incidente formalmente como `DOCUMENTATION_ERROR_ONLY`.
2. **Baseline de FICO:** Se reconcilió la cobertura de FICO (`0.8375 < 0.85`), asignando `coverage_tier = "LIMITED"`, `result_status = "SHADOW_REVIEW_REQUIRED"`, `production_routing_eligible = false` y `routing_status = "NOT_ROUTED_COVERAGE_LIMITATION"`. Se confirmó `SITUATION_A_CONFIRMED`.
3. **Semántica de VRM:** Se separó nítidamente la entidad canónica de capital común (`VRM`, evaluada independientemente y no enrutada por pérdidas operativas y score 35.98) del warrant excluido (`VRMWW`, rechazado por el selector de seguridad). Se renombró el arquetipo a *"Loss-making issuer with same-CIK excluded warrant"*.
4. **Integridad de Hash de ATRO:** Se verificó la existencia de placeholders en la baseline original (`8063a1b2c3d4e5f6...`). Se sustituyeron por hashes SHA-256 reales de 64 caracteres hexadecimales (`ffa79f02...` y `524f3aea...`), restableciendo `BASELINE_INTEGRITY = VERIFIED_REAL_SHA256`.
5. **Alcance del Benchmark End-to-End:** Se clasificó 4,726.7 evals/s como `SCORING_KERNEL_THROUGHPUT` y 1,013.4 entidades/s como `EXPERIMENTAL_PARQUET_V2_END_TO_END_THROUGHPUT`, catalogando el origen de datos estrictamente como `SYNTHETIC_SCHEMA_BENCHMARK`.

---

## 2. Detalle de Correcciones

### 2.1. Contrato de Cash Conversion
- **Definición Canónica:**
  $$\text{working\_capital\_cash\_inflow}_t = \Delta \text{contract\_liab}_t + \Delta \text{AP}_t + \Delta \text{accrued\_liab}_t - \Delta \text{AR}_t - \Delta \text{inventory}_t - \Delta \text{other\_CA}_t$$
  $$\text{working\_capital\_adjusted\_CFO}_t = \text{reported\_CFO}_t - \text{working\_capital\_cash\_inflow}_t$$
  $$\text{working\_capital\_adjusted\_cash\_conversion} = \frac{\sum_{t} w_t \cdot \text{working\_capital\_adjusted\_CFO}_t}{\sum_{t} w_t \cdot \text{operating\_income}_t}$$
- **Pesos:** `[0.35, 0.25, 0.20, 0.12, 0.08]`
- **Verificación Runtime:** `src/engine/scoring/fast_scoring_engine_v2.py:L250-272` y `src/engine/scoring/growth_dimension_methodology_lab.py:L116` implementan exactamente el ajuste de working capital.
- **Clasificación:** `DOCUMENTATION_ERROR_ONLY`.

### 2.2. Baseline de FICO
- **Conflicto Resuelto:** El score (70.22) cumplía $\ge 70$, pero la cobertura de activación (0.8375) era inferior a 0.85 ($T_{\text{HIGH}}$).
- **Diagnóstico:** `SITUATION_A_CONFIRMED`. La cobertura registrada correspondía a la realidad analítica, pero la baseline erróneamente marcó routing por considerar solo el score.
- **Estado Corregido:**
  - `coverage_tier`: `LIMITED`
  - `result_status`: `SHADOW_REVIEW_REQUIRED`
  - `production_routing_eligible`: `false`
  - `routing_status`: `NOT_ROUTED_COVERAGE_LIMITATION`

### 2.3. Desacoplamiento VRM vs VRMWW
- **CIK:** `0001580864` (Vroom, Inc.)
- **VRMWW (Warrant):** Excluido determinísticamente por `SecuritySelector` (`security_type = EQUITY_WARRANT`, `eligibility = FAILED`).
- **VRM (Common Equity):** Evaluado independientemente (`eligibility = evaluated independently`). Su motivo de no enrutamiento procede exclusivamente de:
  1. Operating Income negativo (-348M USD, penalización por pérdida operativa);
  2. Score 35.98 (< 70.0);
  3. Cobertura 0.72 (< 0.85).
- **Arquetipo:** *"Loss-making issuer with same-CIK excluded warrant"*.

### 2.4. Hashes Criptográficos de ATRO
- **Diagnóstico:** El manifiesto anterior contenía el placeholder sintético `8063a1b2c3d4e5f6...`.
- **Acción:** Sustituido en `federales_parquet_v2_baseline_manifest_corrected.json` por los hashes SHA-256 reales de 64 caracteres:
  - `input_bundle_hash`: `ffa79f0293f67a57ededaa4789be2457c4e5505d06910bcd84f3cb3d1b699b8c`
  - `output_payload_hash`: `524f3aea803249543a5cec8accef15ecbd7f676980c2580ab8bddbb03e12a53f`
- **Estado de Integridad:** `BASELINE_INTEGRITY = VERIFIED_REAL_SHA256`.

### 2.5. Clasificación de Alcance de Benchmark
- **Input Origin:** `SYNTHETIC_SCHEMA_BENCHMARK`
- **Filing Loading Excluded:** SEC zip deserialization no está incluida en los 1,013.4 entidades/s.
- **Validez:** El benchmark valida fielmente el rendimiento de PyArrow, compresión ZSTD level 3 y sorting de row groups, sin sobreestimar la capacidad end-to-end del sistema con I/O crudo.

---

## 3. Conclusión y Desbloqueo de Fase 2A

Superadas las 5 correcciones sin incidencias bloqueantes y restablecida la integridad de la baseline, queda formalmente **AUTORIZADA** la ejecución de la **Fase 2A: Dual Calculation de Layer A (Normalized Facts y Period Reconstruction)** sobre la fixture de 20 CIKs.
