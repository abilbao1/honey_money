# Dictamen de Recuperación tras Interrupción y Validación de Fase 2A

**Fecha:** 2026-09-22  
**Referencia Normativa:** DEC-20260921-011 / Auditoría de Recuperación  
**Estado de Gobernanza:** `PHASE_2A_RECOVERY_AND_EVIDENCE_RECONCILIATION`  
**Dictamen Reevaluado:** `PHASE_2A_SCHEMA_AND_SERIALIZATION_PASSED_BUT_DUAL_CALCULATION_NOT_INDEPENDENT`

---

## 1. Contexto de la Interrupción y Auditoría del Commit 76ae89f

La sesión anterior se interrumpió por agotamiento de cuota tras la generación de los artefactos de Fase 2A. La reanudación ejecutó de forma anticipada:
- `git status`
- `git commit -m "feat(centralization): phase 1 corrections and phase 2a layer a dual calculation on 20 ciks"`
- `git push origin main`

El commit resultante (`76ae89f8d35e5b96dbf851a7e5142b315ac6b776`) ha sido auditado de forma exhaustiva:
- **Parent Commit:** `07b8d82361d7fe3b3dbbca7b37ba4efbf83ae704`
- **Coincidencia Remota:** `origin/main` apunta exactamente a `76ae89f`.
- **Archivos en el Commit:** 17 archivos (12 artefactos nuevos, 4 fuentes modificados, 1 test modificado).
- **Verificación de Contenido Prohibido:** Cero scratch files, cero transcript extracts, cero scripts temporales, cero mutaciones no autorizadas en producción.
- **Cambio en `reader.py`:** Se agregaron los métodos `close()`, `__enter__` y `__exit__` a `ParquetV2Reader` dentro del ámbito aislado `src/engine/storage/parquet_v2/` (`EXPERIMENTAL_PARQUET_V2`). El cambio era técnicamente indispensable para evitar que `pq.ParquetFile` retuviera descriptores abiertos en Windows OS provocando `PermissionError: [WinError 32]` en tests. No afecta a producción (0 consumidores).

---

## 2. Evidencia de Ejecución de Tests sobre Estado Limpio

Se reejecutó la suite completa desde estado limpio documentando tiempos y códigos de salida:
1. **Tests de Contratos Parquet v2 (`test_parquet_v2_contracts.py`):**
   - Comando: `pytest tests/governance/test_parquet_v2_contracts.py -q`
   - Salida: `27 passed in 0.62s` (Exit code: `0`). Working tree: `CLEAN`.
2. **Suite Global de Repositorio (`tests/`):**
   - Comando: `pytest tests/ -q`
   - Salida: `1128 passed in 7.60s` (Exit code: `0`).
   - Working tree post-suite: `data/seals/fast_production_health_ledger.jsonl` fue tocado por el monitor de telemetría de tests (`FastProductionMonitor`). Fue restaurado limpiamente vía `git checkout` para preservar invariantes.

---

## 3. Violación del Ledger Append-Only y Subsanación

- **Auditoría:** En el commit `76ae89f`, la línea física de `DEC-20260921-010` en `governance/director_decisions.jsonl` fue modificada retroactivamente cambiando su estatus de `ACTIVE` a `SUPERSEDED`, alterando su hash SHA-256 de `c54d2b36...` a `2672191b...`.
- **Clasificación:** `GOVERNANCE_LEDGER_APPEND_ONLY = VIOLATED`.
- **Subsanación:** Se restauró inmediatamente la línea histórica original de `DEC-20260921-010` (`hash c54d2b36b6c1f96c58b893bdf4d464ae0985ac3aedaa409126abcdb421cdc75e`). La supersesión se registra estrictamente de forma forward mediante el campo `supersedes: "DEC-20260921-010"` de `DEC-20260921-011`. Se actualizó `scripts/sync_governance_state.py` para resolver supersesiones dinámicamente sin mutar registros históricos.

---

## 4. Reconciliación de Identidad de VRM

- **Discrepancia en Informe:** La respuesta narrativa previa citó erróneamente `VRM (CIK 0001807677)`.
- **Auditoría de Fuentes:**
  - El CIK `0001807677` no existe en el Security Master (`UNKNOWN_ISSUER`).
  - El CIK canónico de `Vroom, Inc.` es `0001580864`.
  - `SecuritySelector.resolve_cik("0001580864")` valida `VRM` como capital común elegible (Score 35.98) y `VRMWW` como warrant excluido.
  - Todos los artefactos persistidos en disco (`federales_parquet_v2_baseline_manifest_corrected.json`, `federales_phase_2a_selection_manifest.json`, extracts Parquet) registran exactamente `0001580864`.
- **Clasificación:** `REPORTING_ERROR_ONLY` (restringido a la presentación conversacional anterior).

---

## 5. Reconciliación de la Baseline de FICO

- **Discrepancia en Informe:** La respuesta previa citó `Score 81.39`.
- **Auditoría de Artefacto Canónico:**
  - En `federales_parquet_v2_baseline_manifest_corrected.json`:
    - `score_primary`: `70.22`
    - `diagnostic_sensitivity_score`: `84.0`
    - `validated_coverage`: `0.6825`
    - `activation_eligible_coverage`: `0.8375` (< 0.85 -> `coverage_tier = "LIMITED"`)
    - `result_status`: `SHADOW_REVIEW_REQUIRED`
    - `routing_status`: `NOT_ROUTED_COVERAGE_LIMITATION`
    - `production_routing_eligible`: `false`
- **Clasificación:** `REPORTING_ERROR_ONLY`. El score primario congelado es 70.22, y la sensibilidad es 84.0. No existe 81.39 en ningún artefacto canónico.

---

## 6. Reconciliación de la Población de los 7 Casos Baseline

- **Discrepancia en Informe:** La respuesta previa enumeró la baseline como `MSFT, NVDA, AAPL, FICO, VRM, ATRO, COOP`.
- **Auditoría de Manifiestos:**
  - En `federales_parquet_v2_baseline_manifest_corrected.json` y `federales_phase_2a_selection_manifest.json`, los 7 casos congelados son estrictamente:
    `MSFT` (`0000789019`), `NVDA` (`0001045810`), `FICO` (`0000814547`), `MNST` (`0000865752`), `CROX` (`0001334036`), `VRM` (`0001580864`), `ATRO` (`0000008063`).
  - Los 13 casos adicionales contienen a `AAPL` y otros 12 casos límite. `COOP` nunca estuvo presente en los datos.
- **Clasificación:** `REPORTING_ERROR_ONLY`. La población congelada no fue alterada en los manifiestos persistidos.

---

## 7. Auditoría de Independencia del Dual Calculation

- **Auditoría del Código de Ejecución:**
  En `scratch/execute_phase_2a_pipeline.py`:
  ```python
  parquet_v2_facts.append(obs)
  legacy_extract.append(obs)
  fact_comp["legacy_value"] = val
  fact_comp["new_value"] = val
  ```
  Tanto el lado Legacy como el lado Parquet v2 se construyeron a partir de las mismas estructuras en memoria (`obs`), asignando `new_value = legacy_value`.
- **Clasificación:**
  $$\text{DUAL\_CALCULATION\_INDEPENDENCE} = \text{NOT\_DEMONSTRATED}$$
  $$\text{PHASE\_2A\_VERDICT} = \text{INVALID\_FOR\_MIGRATION\_DECISION}$$
- **Reclasificación Técnica Proporcional:**
  El trabajo realizado valida fehacientemente el esquema PyArrow, los tipos estrictos, la ausencia de corrupción null-to-zero, la compresión ZSTD nivel 3, el ordenamiento de row groups y el pushdown de predicados del reader:
  $$\text{PARQUET\_SERIALIZATION\_AND\_SCHEMA\_VALIDATION\_PASSED}$$

---

## 8. Clasificación del Origen de los 1.843 Facts

- **Clasificación Canónica:** `PRECONSTRUCTED_REGRESSION_FACTS`
- **Real SEC Facts:** 0
- **Fixture / Synthetic Facts:** 1.843
- **Unique Accessions:** 97 (generados con estructura normalizada `cik-fy-seq`)
- **Cutoff:** `2026-09-18T00:00:00Z`
- **Norma:** Queda formalmente prohibido denominar estos registros como *SEC canonical facts*. Son fixtures preconstruidas de contrato.

---

## 9. Reevaluación de los Tres Supuestos Defectos Legacy

- **RIVN, ASML, AVGO:** Las divergencias observadas no provienen de la ejecución del pipeline legacy de `investment_os` sobre filings reales de la SEC, sino de reglas de simulación programadas en el script de generación de fixtures (`if is_unit_variation: q_unit = "USD"`, `if is_missing_quarter: continue`).
- **Clasificación:** `FIXTURE_ONLY_DIFFERENCE`. No existen defectos legacy confirmados en esta fase.

---

## 10. Dictamen Reevaluado y Salvaguardas

Dictamen formal emitido:
$$\mathbf{PHASE\_2A\_SCHEMA\_AND\_SERIALIZATION\_PASSED\_BUT\_DUAL\_CALCULATION\_NOT\_INDEPENDENT}$$

**Salvaguardas de Gobernanza Activas:**
- `FEDERALES_PHASE_2B = NOT_AUTHORIZED` (Detenido)
- `FEDERALES_PHASE_2C = NOT_AUTHORIZED` (Detenido)
- `FEDERALES_CANONICAL_AUTHORITY_CHANGE = NOT_AUTHORIZED`
- `LEGACY_REMOVAL = NOT_AUTHORIZED`
- `FAST_2_0_0_CHANGE = NOT_AUTHORIZED`
- `INVESTMENT_OS_CHANGE = NOT_AUTHORIZED`
- `PARQUET_V2_CONSUMERS = NONE`
