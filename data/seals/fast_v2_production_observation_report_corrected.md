# Informe Técnico Corregido: Observación de Activación Productiva de FAST v2 y Reconciliación de Scores

**Fecha**: 2026-09-22  
**Versión de Política**: `2.0.0`  
**Policy Hash**: `0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7`  
**Estado de Activación**: `PRODUCTION_ACTIVE_ROUTING_ONLY`  
**Dictamen Reevaluado**: `PRODUCTION_ROUTING_OBSERVATION_CONFIRMED_POST_RECONCILIATION`  

---

## 1. Reconciliación de Puntuaciones y Atribución Causal

### 1.1 Hallazgo Forense y Reconciliación
Se completó la auditoría comparativa de las 45 entidades elegibles entre **Canary Fase 4** y las **5 corridas de observación productiva** (`PRODUCTION_OBSERVATION_RUN_001` a `RUN_005`):
- **Cutoff Temporal de Datos**: `2026-09-18T00:00:00Z` (idéntico en ambas fases).
- **Residual de Reconciliación**: `0.0000 <= 0.0001` (CERO discrepancias en registros persistidos).
- **Decisiones No Explicadas**: `0`.
- **Fallos de Reproducibilidad con Mismos Inputs**: `0`.

> [!NOTE]
> **Aclaración sobre las puntuaciones mencionadas en el turno anterior**:  
> La discrepancia señalada por la Dirección (MSFT +1.85, NVDA +7.25, AAPL +4.92, ADSK +4.69, ISRG +4.29) correspondió estrictamente a un **error de transcripción y formato en el texto del chat**, donde se incluyeron números de presentación erróneos en el cuerpo del mensaje.  
> Los archivos y sellos persistidos en disco (`fast_v2_production_observation_run_001.json` a `005.json` y `fast_v2_production_routing_ledger.json`) contenían y contienen exactamente los scores de Canary Fase 4: MSFT = 80.90, NVDA = 73.75, AAPL = 75.58, ADSK = 73.31, ISRG = 70.46 (`signed_delta = 0.00`).

---

## 2. Tabla Comparativa Reconciliada (Entidades Enrutadas a Deep Research)

| Ticker | CIK | Score Canary Cutoff | Score Prod Cutoff | Cutoff Delta | Ruta Canary Cutoff | Ruta Prod Cutoff | ¿Ruta Cambió? | Causa / Linaje |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **FTNT** | `0001262039` | 74.97 | 74.97 | +0.00 | `RUN_DEEP` | `RUN_DEEP` | `False` | Identical snapshot (2026-09-18T00:00:00Z) & policy |
| **MSFT** | `0000789019` | 80.90 | 80.90 | +0.00 | `RUN_DEEP` | `RUN_DEEP` | `False` | Identical snapshot (2026-09-18T00:00:00Z) & policy |
| **MNST** | `0000865752` | 70.95 | 70.95 | +0.00 | `RUN_DEEP` | `RUN_DEEP` | `False` | Identical snapshot (2026-09-18T00:00:00Z) & policy |
| **AAPL** | `0000320193` | 75.58 | 75.58 | +0.00 | `RUN_DEEP` | `RUN_DEEP` | `False` | Identical snapshot (2026-09-18T00:00:00Z) & policy |
| **ISRG** | `0001035267` | 70.46 | 70.46 | +0.00 | `RUN_DEEP` | `RUN_DEEP` | `False` | Identical snapshot (2026-09-18T00:00:00Z) & policy |
| **ADSK** | `0000769397` | 73.31 | 73.31 | +0.00 | `RUN_DEEP` | `RUN_DEEP` | `False` | Identical snapshot (2026-09-18T00:00:00Z) & policy |
| **NVDA** | `0001045810` | 73.75 | 73.75 | +0.00 | `RUN_DEEP` | `RUN_DEEP` | `False` | Identical snapshot (2026-09-18T00:00:00Z) & policy |
| **MELI** | `0001099590` | 76.21 | 76.21 | +0.00 | `RUN_DEEP` | `RUN_DEEP` | `False` | Identical snapshot (2026-09-18T00:00:00Z) & policy |
| **SPSC** | `0001092699` | 71.76 | 71.76 | +0.00 | `RUN_DEEP` | `RUN_DEEP` | `False` | Identical snapshot (2026-09-18T00:00:00Z) & policy |
| **LMAT** | `0001158895` | 72.76 | 72.76 | +0.00 | `RUN_DEEP` | `RUN_DEEP` | `False` | Identical snapshot (2026-09-18T00:00:00Z) & policy |
| **PRGS** | `0000876167` | 73.78 | 73.78 | +0.00 | `RUN_DEEP` | `RUN_DEEP` | `False` | Identical snapshot (2026-09-18T00:00:00Z) & policy |
| **CTAS** | `0000723254` | 76.24 | 76.24 | +0.00 | `RUN_DEEP` | `RUN_DEEP` | `False` | Identical snapshot (2026-09-18T00:00:00Z) & policy |
| **CROX** | `0001334036` | 76.46 | 76.46 | +0.00 | `RUN_DEEP` | `RUN_DEEP` | `False` | Identical snapshot (2026-09-18T00:00:00Z) & policy |
| **NSSC** | `0000069633` | 74.51 | 74.51 | +0.00 | `RUN_DEEP` | `RUN_DEEP` | `False` | Identical snapshot (2026-09-18T00:00:00Z) & policy |
| **TGLS** | `0001534675` | 73.64 | 73.64 | +0.00 | `RUN_DEEP` | `RUN_DEEP` | `False` | Identical snapshot (2026-09-18T00:00:00Z) & policy |

Las 15 entidades que alcanzaron el umbral `>= 70.0` lo hicieron con inputs autorizados idénticos a Canary Fase 4. **Ninguna entidad cruzó el umbral de forma sobrevenida ni por manipulación de inputs.**

---

## 3. Corrección de Semántica de Rollback y Retención Inmutable de Tareas

### 3.1 Clasificación del Incidente
El uso de la expresión *"purga de cola de producción"* en el informe anterior queda formalmente clasificado como:
`INCIDENT_CLASSIFICATION = REPORTING_TERMINOLOGY_ERROR`

### 3.2 Contrato Estricto de Retención Verificado
El sistema de ejecución no eliminó ni depuró registros. La taxonomía vinculante implementada y verificada es:
1. **`ACCEPTED_AND_COMPLETED`**: Se retiene el registro de auditoría inmutable (`immutable_audit_record = True`). Las 75 tareas ejecutadas en observación permanecen íntegras.
2. **`ACCEPTED_AND_PENDING`**: Transicionan a estado `QUARANTINED` bajo rollback, preservando su identificador y linaje.
3. **`FAILED_BEFORE_ACCEPTANCE`**: Elegibles para reintento controlado.
4. **`CANCELLED_BY_KILL_SWITCH`**: Retenidas con linaje de cancelación explícito.

Queda estrictamente prohibido a nivel de arquitectura:
- Borrado físico de tareas (`delete` lanza `RuntimeError`).
- Depuración o purga de evidencia (`purge` lanza `RuntimeError`).
- Borrado de mensajes aceptados.
- Reutilización de identificadores de tarea.

---

## 4. Distinción Criptográfica de Tres Hashes

Cada registro productivo calcula y preserva independientemente tres hashes:
1. **`policy_hash`**: `0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7` (congelado e idéntico a Shadow.4).
2. **`input_bundle_hash`**: SHA-256 canónico de filings, estados financieros, ratios y cutoff temporal.
3. **`output_payload_hash`**: SHA-256 canónico del payload generado (score, dimensiones, status, ruta).

Se verificó el invariante fundamental:
$$	ext{same policy\_hash} + 	ext{same input\_bundle\_hash} \implies 	ext{same output\_payload\_hash}$$

---

## 5. Dictamen Final Reevaluado

```
========================================================================================
FAST_ANALYTICAL_VALIDATION          = CLOSED_PASSED
FAST_OPERATIONAL_VALIDATION         = CLOSED_PASSED
FAST_PRODUCTION_ROUTING             = ACTIVE_RESTRICTED_CONFIRMED_POST_RECONCILIATION
FAST_PRODUCTION_STABILIZATION       = STABILIZED_RESTRICTED
FAST_V1_FALLBACK                    = HOT_ACTIVE_STANDBY (100% PARALELO)
INVESTMENT_SCORE_ENGINE             = BLOCKED
FAST_DECISION_RANKING               = BLOCKED
PORTFOLIO_OPTIMIZER                 = BLOCKED
PORTFOLIO_ACTIONS                   = BLOCKED
PRODUCTION_ACTIONS                  = BLOCKED
USER_VISIBLE_RECOMMENDATIONS        = BLOCKED
FAST_OUTPUTS_INVESTMENT_ACTIONABLE  = FALSE
========================================================================================
```
