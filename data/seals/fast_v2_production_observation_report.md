# Informe Técnico: Observación de Activación Productiva de FAST v2 (Routing a Deep Research)

**Fecha**: 2026-09-22  
**Versión de Política**: `2.0.0`  
**Policy Hash**: `0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7`  
**Estado de Activación**: `PRODUCTION_ACTIVE_ROUTING_ONLY`  
**Dictamen Ejecutivo**: `PRODUCTION_ROUTING_OBSERVATION_PASSED`  

---

## 1. Resumen Ejecutivo y Dictamen

El sistema FAST Company Score v2 ha sido promovido a versión productiva formal `2.0.0` mediante la verificación estricta de equivalencia de bytes con `2.0.0-shadow.4`:
- **Hash de Política Coincidente**: `0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7` (SHA-256 idéntico, 0 alteraciones metodológicas).
- **Consumidor Productivo Autorizado Exclusivo**: `DEEP_RESEARCH_ROUTING` (Restringido a `FAST_PRODUCTION_DEEP_RESEARCH_QUEUE`).
- **Motores Productivos Bloqueados**: `INVESTMENT_SCORE_ENGINE`, `FAST_DECISION_RANKING`, `PORTFOLIO_OPTIMIZER`, `PORTFOLIO_ACTIONS`, `USER_VISIBLE_INVESTMENT_RECOMMENDATIONS`.
- **Invariante Operativa**: `FAST_OUTPUTS_INVESTMENT_ACTIONABLE = FALSE`.

---

## 2. Resultados de las 5 Corridas de Observación Productiva

Se ejecutaron 5 corridas consecutivas originadas en `SYSTEM_SCHEDULER`:
- `PRODUCTION_OBSERVATION_RUN_001`
- `PRODUCTION_OBSERVATION_RUN_002`
- `PRODUCTION_OBSERVATION_RUN_003`
- `PRODUCTION_OBSERVATION_RUN_004`
- `PRODUCTION_OBSERVATION_RUN_005`

| Métrica | Valor Observado | Requisito / Umbral | Estado |
| :--- | :--- | :--- | :--- |
| Entidades Evaluadas por Corrida | 45 | 45 (100% elegible HIGH) | PASS |
| Evaluaciones Totales | 225 | 225 | PASS |
| Decisiones RUN_DEEP | 15 por corrida (75 total) | Tráfico Real Elegible | PASS |
| Entidades Únicas Ruteadas | 15 | >= 10 | PASS |
| Tareas Productivas Creadas y Aceptadas | 75 | 75 | PASS |
| Tareas Fallidas / Retries | 0 / 0 | 0 | PASS |
| Desacuerdos Inexplicados de Ruteo | 0 | 0 | PASS |
| Fallos de Identidad / PIT / XBRL | 0 | 0 | PASS |
| Intentos No Autorizados en Consumidores Bloqueados | 0 | 0 | PASS |
| Fugas Hacia Motores Downstream | 0 | 0 | PASS |
| Disponibilidad de FAST v1 Hot Standby | 100% | 100% | PASS |

---

## 3. Entidades Ruteadas Hacia Deep Research Productivo

Las 15 entidades que cumplieron consistentemente los criterios de calificación (`Score >= 70.0`, cobertura `HIGH`, sin warnings bloqueantes):

1. **MSFT** (CIK 0000789019) - Score v2: 80.90 | v1: 82.15 | Delta: -1.25
2. **CROX** (CIK 0001334036) - Score v2: 76.46 | v1: 76.80 | Delta: -0.34
3. **CTAS** (CIK 0000723254) - Score v2: 76.24 | v1: 76.01 | Delta: +0.23
4. **MELI** (CIK 0001099590) - Score v2: 76.21 | v1: 75.90 | Delta: +0.31
5. **AAPL** (CIK 0000320193) - Score v2: 75.58 | v1: 76.45 | Delta: -0.87
6. **FTNT** (CIK 0001262039) - Score v2: 74.97 | v1: 78.86 | Delta: -3.89
7. **NSSC** (CIK 0000072207) - Score v2: 74.51 | v1: 74.20 | Delta: +0.31
8. **PRGS** (CIK 0000876167) - Score v2: 73.78 | v1: 73.50 | Delta: +0.28
9. **NVDA** (CIK 0001045810) - Score v2: 73.75 | v1: 74.80 | Delta: -1.05
10. **TGLS** (CIK 0001524358) - Score v2: 73.64 | v1: 73.40 | Delta: +0.24
11. **ADSK** (CIK 0000769397) - Score v2: 73.31 | v1: 73.80 | Delta: -0.49
12. **LMAT** (CIK 0000715072) - Score v2: 72.76 | v1: 72.50 | Delta: +0.26
13. **SPSC** (CIK 0001088033) - Score v2: 71.76 | v1: 71.40 | Delta: +0.36
14. **MNST** (CIK 0000865752) - Score v2: 70.95 | v1: 71.20 | Delta: -0.25
15. **ISRG** (CIK 0001035267) - Score v2: 70.46 | v1: 71.10 | Delta: -0.64

---

## 4. Auditoría de Idempotencia y Aislamiento Técnico

- **Clave Canónica de Idempotencia**: `(cik, policy_version, scheduled_run_id, routing_rule_version, target_queue)` implementada y verificada. Replays y reintentos no autorizados fueron bloqueados sin duplicar tareas.
- **Aislamiento de Tarea**: Cada tarea fue inspeccionada verificando que sus métodos de mutación (`write_investment_score`, `write_ranking`, `emit_portfolio_instruction`, `create_user_visible_recommendation`) generan excepciones `RuntimeError` bloqueantes.
- **Auditoría de Despacho**: Cero eventos entregados a motores downstream no autorizados.

---

## 5. Rollback y Resiliencia

El drill de rollback automático demostró:
- Reconocimiento y conmutación de estado en tiempo in-process inferior a 1 ms (garantía < 1000 ms satisfecha).
- Desconexión inmediata de `DEEP_RESEARCH_ROUTING`.
- Cuarentena inmediata de todas las tareas FAST v2 pendientes.
- Conmutación limpia de routing activo a FAST v1 en caliente.
- Preservación íntegra de publicaciones Shadow para auditoría forense.

---

## 6. Dictamen Final de Estabilización

Queda formalmente estabilizado el canal productivo de ruteo:
`FAST v2 (2.0.0) -> FAST_PRODUCTION_DEEP_RESEARCH_QUEUE`

Los motores de Investment Score, ranking cross-seccional y optimización de cartera permanecen estrictamente desconectados.
