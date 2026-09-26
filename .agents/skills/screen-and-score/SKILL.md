---
name: screen-and-score
description: Ejecuta el pipeline mecánico completo de filtrado preliminar, selección y enriquecimiento de hasta 50 empresas, seguido del cálculo de FAST Company Score v2 sobre las candidatas seleccionadas. Usar cuando se solicite actualizar candidatos, ejecutar el screener, obtener empresas seleccionadas o calcular sus Company Scores.
---

# Screen and Score

## Triggers de Descubrimiento y Activación
Antigravity debe descubrir y activar automáticamente esta skill ante solicitudes tales como:
- ejecutar filtrado
- actualizar candidatos
- obtener candidatas
- correr el screener
- filtrar y puntuar empresas
- screen and score
- calcular Company Score de las seleccionadas

## 1. Principio de Funcionamiento y Responsabilidad
La skill **screen-and-score** orquesta de forma estrictamente mecánica y reproducible la ejecución secuencial de dos fases operativas:
1. **Filtrado Preliminar, Selección y Enriquecimiento**: Invocación del pipeline de investment_os para construir el universo SEC deduplicado, filtrar empresas aptas según la estrategia declarativa (hasta 50 candidatas ordenadas por market_cap DESC, CIK ASC), enriquecerlas y materializar los datasets Parquet.
2. **FAST Company Score (Stage 2)**: Invocación del CLI canónico de scoring bajo la política canónica ratificada FAST 2.1.1 (`policy_hash` canónico `1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5`, `runtime_bundle_hash` canónico `a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96`) sobre exactamente la población seleccionada en la primera etapa. Las políticas previas FAST 2.1.0 (`28a59f77d7d61e9398f8d81b316072e87be610d0000a347ffefd942d107c00e6`) y FAST 2.0.0 (`SCREEN_AND_SCORE_MANUAL_20260923_001`) permanecen intactas y preservadas con fines diagnósticos.

### Prohibiciones Estrictas (Rule 00 & Rule 06)
- **Queda prohibido recalcular métricas financieras dentro de la skill**: La skill actúa como orquestador y verificador de contratos; no implementa matemáticas financieras ni curvas de scoring en su propio código o prompts.
- **Queda prohibido el uso de razonamiento sintético**: No se deben rellenar datos faltantes mediante inferencias narrativas o aproximaciones.
- **Queda prohibido modificar contratos, políticas o estrategias**: No alterar `mid_large.json`, ni `fast_scoring_v2.json`, ni `fast_scoring_v2_1.json`, ni `fast_scoring_v2_1_1.json`, ni umbrales, ni fórmulas, ni ponderaciones.
- **Queda prohibido el código o git automático**: No realizar modificaciones en el código fuente de los pipelines, ni ejecutar comandos `git commit`, `git push` o cambios de branch.
- **Queda prohibida la activación de consumidores downstream**: La existencia o cálculo de Company Score no autoriza su consumo por Investment Score, Ranking, Portfolio Optimizer o Recomendaciones.

---

## 2. Precondiciones y Estado de Gobernanza
Antes de iniciar cualquier ejecución, la skill debe verificar:
1. **Estado en governance/current_state.json**:
   - `preliminary_pipeline.status` debe ser `REMEDIATION_PASSED_WITH_CURRENT_ENRICHMENT_LIMITATIONS` o equivalente cerrado.
   - `preliminary_pipeline.canonical_output_status` debe ser `AUTHORIZED_FOR_NEXT_PHASE_INPUT`.
   - Si las precondiciones no se satisfacen, abortar de inmediato con estado `BLOCKED_PRECONDITION`.
2. **Política Canónica FAST 2.1.1 (DEC-20260925-031 & DEC-20260926-033)**:
   - Política canónica de scoring: `FAST 2.1.1`.
   - `FAST_SCORING_POLICY_VERSION` = 2.1.1.
   - `FAST_SCORING_POLICY_HASH` = `1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5`.
   - `FAST_RUNTIME_BUNDLE_HASH` = `a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96`.
   - Archivo de configuración local: `federales/config/policies/fast_scoring_v2_1_1.json`.
   - La skill debe verificar la triple compatibilidad (versión, hash de política y hash de runtime) antes de puntuar. Si el hash no coincide con la versión sellada, detener de inmediato con `BLOCKED_PRECONDITION`.
   - Política previa FAST 2.1.0 permanece congelada como `FROZEN_PREVIOUS_POLICY` (`28a59f77d7d61e9398f8d81b316072e87be610d0000a347ffefd942d107c00e6`).
   - Política histórica FAST 2.0.0 permanece congelada como `FROZEN_DIAGNOSTIC_ONLY` (`0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7`), con `new_production_execution = prohibited`, `historical_replay = authorized`, `routing = permanently blocked`.

---

## 3. Política de Cutoff
La reproducibilidad point-in-time requiere una fecha de corte explícita:
- **Parámetro Requerido**: `data_cutoff` en formato ISO-8601 (`YYYY-MM-DD`).
- **Resolución si no se proporciona fecha**:
  - Si el usuario no suministra fecha, el pipeline productivo `investment_os/main.py` aplica por defecto `date.today().isoformat()`.
  - La skill debe registrar explícitamente:
    - `cutoff_resolution_rule`: `CLI_DEFAULT_TODAY` o regla canónica autorizada.
    - `resolved_data_cutoff`: la fecha ISO resultante.
  - Si la orden requiere point-in-time estricto o backtest y falta la fecha, la skill debe detenerse con estado `BLOCKED_MISSING_DATA_CUTOFF` y solicitar el cutoff al usuario. Queda terminantemente prohibido utilizar `datetime.now()` de forma arbitraria sin contrato explícito.

---

## 4. Etapa 1: Filtrado Preliminar y Enriquecimiento
La primera etapa ejecuta el pipeline productivo real alojado en `investment_os`.

### Entrypoint Canónico Verificado
- **Script**: `investment_os/main.py`
- **Comando**:
  ```bash
  python main.py --run-screener --strategy mid-large --data-cutoff <YYYY-MM-DD>
  ```
- **Argumentos**:
  - `--run-screener`: Flag mandatorio para activar el screener.
  - `--strategy mid-large`: Estrategia declarativa requerida (`federales/config/strategies/mid_large.json`).
  - `--data-cutoff <YYYY-MM-DD>`: Fecha de corte point-in-time.

### Invariantes del Proceso
1. Descarga la actualización autorizada de SEC EDGAR (`companyfacts.zip`, submission details) si se requiere una nueva corrida, registrando timestamps y hashes.
2. Construye el universo deduplicado a nivel emisor (exactamente una fila por CIK, 10 dígitos).
3. Resuelve identidades canónicas mediante `SecurityMaster` (excluyendo REITs SIC 6798, OTC, ADRs no soportados, warrants y share classes no primarias).
4. Aplica el filtro económico declarativo (`market_cap` >= 3.6B, márgenes, balances).
5. Ordena deterministamente por `market_cap` DESC, CIK ASC.
6. Selecciona hasta un máximo de 50 empresas (`maximum_candidates` = 50).
7. Completa el enriquecimiento de las seleccionadas sin sustitución en caso de fallo de enriquecimiento (`FAILED_ENRICHMENT_DOES_NOT_REPLACE_CANDIDATE` = TRUE).
8. Materializa los datasets Parquet con schema PyArrow explícito y cero columnas `pa.null()`.

### Gestión de Fallos en Etapa 1
- Si la descarga SEC falla: `run_status` = `FAILED_SEC_DOWNLOAD`, Etapa 2 no se ejecuta (`SECOND_STAGE_STATUS` = `NOT_EXECUTED`).
- Si la ejecución del screener falla o retorna código distinto de 0: `run_status` = `FAILED_PRELIMINARY_PIPELINE`.
- Si `passing_count == 0` y `selected_count == 0`: este es un resultado económico válido (ninguna empresa superó el filtro). En tal caso: `run_status` = `COMPLETED_ZERO_CANDIDATES`, Etapa 2 se marca como `COMPLETED_ZERO_INPUTS`.
- Si los Parquet generados no superan las validaciones de contrato (columnas nulas, orden incorrecto, CIKs duplicados): `run_status` = `FAILED_PRELIMINARY_VALIDATION`.

### Artefactos Generados por la Etapa 1
- `investment_os/outputs/candidates_mid-large.parquet`
- `investment_os/outputs/candidates_enriched_mid-large.parquet`
- `investment_os/outputs/candidate_preliminary_metrics.parquet`
- `investment_os/data/universe/universe_snapshot_<cutoff>.json`

---

## 5. Etapa 2: FAST Company Score v2

### Estado de Implementación de Etapa 2
> [!IMPORTANT]
> **SCREEN_AND_SCORE_STAGE_1 = READY**
> **SCREEN_AND_SCORE_STAGE_2 = READY_WITH_FAST_2_1_1**
> **SCREEN_AND_SCORE_REAL_EXECUTION = NOT_AUTHORIZED**
> **FAST_2_1_1_PRODUCTION_SCORING = AUTHORIZED**
> **FAST_2_1_1_PRODUCTION_ROUTING = NOT_AUTHORIZED**
> 
> La Etapa 1 (Filtrado preliminar) y la Etapa 2 (FAST Company Score bajo la política ratificada FAST 2.1.1) están preparadas y verificadas contractualmente bajo triple compatibilidad:
> - `FAST_SCORING_POLICY_VERSION` = 2.1.1
> - `FAST_SCORING_POLICY_HASH` = `1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5`
> - `FAST_RUNTIME_BUNDLE_HASH` = `a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96`
> Sin embargo, la ejecución real productiva de la skill (`SCREEN_AND_SCORE_REAL_EXECUTION = NOT_AUTHORIZED`) y el enrutamiento productivo downstream (`FAST_2_1_1_PRODUCTION_ROUTING = NOT_AUTHORIZED`) permanecen estrictamente prohibidos hasta orden expresa de la Dirección.

### Entrypoint Canónico de Scoring
- **Script**: `federales/scripts/run_company_score_from_parquet.py`
- **Comando**:
  ```bash
  python scripts/run_company_score_from_parquet.py --parquet <path_a_candidatos_parquet> --data-cutoff <YYYY-MM-DD> --output-dir <directorio_salida>
  ```
- **Argumentos Principales**:
  - `--parquet`: Ruta al dataset Parquet de candidatas seleccionadas (default: `../investment_os/outputs/candidates_enriched_mid-large.parquet`).
  - `--data-cutoff`: Fecha de corte point-in-time requerida.
  - `--output-dir`: Directorio destino para los artefactos de salida (e.g. `data/runs/run_<timestamp>`).
  - `--dry-run`: Flag para validación y simulación sin persistencia productiva.
  - `--validate-only`: Valida preconditions y esquemas sin ejecutar scoring.
  - `--policy-manifest`: Manifiesto canónico de política (default: `fast_21_production_policy_contract.json` / `federales/config/policies/fast_scoring_v2_1.json`).

### Invariantes de Población
- **Coincidencia Exacta**:
  - `scoring_input_CIKs` = `selected_candidate_CIKs`
  - Cero CIKs omitidos.
  - Cero CIKs adicionales.
  - Cero sustituciones de entidades.
  - Cero duplicados.
- **Fórmula de Reconciliación**:
  - `selected_count == scored_count + blocked_count + failed_count`
  - Invariante de completitud: `failed_count == 0`
  Si alguna entidad seleccionada no puede ser puntuada (por ejemplo por insuficiencia de datos en estados financieros completos), se registra con `result_status = BLOCKED_*`, puntuación nula (`None`, preservación estricta de nulos sin imputación por cero) y causa documentada.

---

## 6. Secuencia de Ejecución de la Skill (13 Pasos)
La skill screen-and-score sigue estrictamente esta secuencia operativa:
1. **Paso 1**: Leer `governance/current_state.json` y verificar que el estado del pipeline preliminar es válido.
2. **Paso 2**: Verificar que el pipeline preliminar está formalmente `CLOSED`.
3. **Paso 3**: Verificar que la política canónica FAST 2.1.1 permanece vigente (`policy_hash` canónico `1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5`, `runtime_bundle_hash` canónico `a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96`).
4. **Paso 4**: Verificar el entorno Python, paquetes requeridos y rutas de datos locales (sin descargas de red no autorizadas).
5. **Paso 5**: Determinar y registrar el `data_cutoff` (suministrado o resuelto por regla canónica).
6. **Paso 6**: Ejecutar la Etapa 1 invocando `investment_os/main.py --run-screener --strategy mid-large --data-cutoff <cutoff>`.
7. **Paso 7**: Validar los Parquets resultantes, su esquema, ausencia de `pa.null()`, ordenación y población seleccionada (<= 50).
8. **Paso 8**: Comprobar `selected_count`. Si es 0, registrar `COMPLETED_ZERO_CANDIDATES` y finalizar ordenadamente.
9. **Paso 9**: Ejecutar la Etapa 2 invocando `federales/scripts/run_company_score_from_parquet.py` sobre los candidatos seleccionados.
10. **Paso 10**: Reconciliar exhaustivamente la población de entrada y de salida (`selected_count == scored_count + blocked_count`).
11. **Paso 11**: Validar hashes de política, bundle de entrada, payload de salida y distribución de cobertura.
12. **Paso 12**: Promover de forma atómica los artefactos validados desde el directorio `.staging`.
13. **Paso 13**: Devolver el dictamen y métricas estructuradas en el formato canónico.

---

## 7. Estados de Ejecución Permitidos
La skill utiliza exclusivamente los siguientes estados normalizados:
- `READY_FOR_CONTROLLED_EXECUTION`: Skill completamente certificada y lista para ejecuciones controladas autorizadas.
- `COMPLETED`: Ambas etapas completadas con éxito y reconciliación perfecta.
- `COMPLETED_ZERO_CANDIDATES`: Filtrado preliminar completado con 0 candidatas válidas (resultado económico válido, sin error).
- `COMPLETED_WITH_ENRICHMENT_LIMITATIONS`: Completado con limitaciones conocidas en campos no críticos de enriquecimiento.
- `BLOCKED_PRECONDITION`: Precondición de gobernanza, política o repositorios no satisfecha.
- `FAILED_SEC_DOWNLOAD`: Fallo en la descarga o extracción del paquete de datos de SEC EDGAR.
- `FAILED_PRELIMINARY_PIPELINE`: Error durante la ejecución del filtrado preliminar en investment_os.
- `FAILED_PRELIMINARY_VALIDATION`: Los outputs Parquet generados no superan los contratos de esquema o linaje.
- `BLOCKED_MISSING_CANONICAL_SCORING_ENTRYPOINT`: Etapa 2 detenida por falta de wrapper CLI canónico autorizado (superado por DEC-20260923-020).
- `FAILED_SCORING`: Error durante el cálculo de Company Score v2.
- `FAILED_POPULATION_RECONCILIATION`: Discrepancia entre la población seleccionada y la procesada por scoring.
- `FAILED_OUTPUT_VALIDATION`: Los artefactos finales no satisfacen el esquema del contrato de salida.

---

## 8. Formato Estándar de Respuesta de la Skill
Toda ejecución de la skill debe presentar su resumen estructurado conforme a la siguiente plantilla:

```markdown
# Screen and Score Execution Report

### RUN STATUS: <STATUS_ENUM>
- **Data Cutoff**: <YYYY-MM-DD>
- **Strategy**: <strategy_id> (Version: <version>)
- **Strategy Hash**: <sha256>
- **Universe Hash**: <sha256>

### PRELIMINARY PIPELINE
- **Universe Entities Processed**: <count>
- **Passing Entities**: <count>
- **Selected Candidates**: <count> (Max 50)
- **Selected Entities**:
  - CIK | Ticker | Legal Entity Name | Market Cap USD
- **Enrichment Status**: <status>

### COMPANY SCORE (FAST 2.1.1)
- **Policy Version**: 2.1.1
- **Policy Hash**: 1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5
- **Runtime Bundle Hash**: a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96
- **Scored Count**: <count>
- **Blocked Count**: <count>
- **Coverage Tiers**: HIGH: <n> | LIMITED: <n> | INSUFFICIENT: <n> | BLOCKED: <n>

### VALIDATION & RECONCILIATION
- **Identity Reconciliation**: VERIFIED
- **Population Invariant**: selected_count (<n>) == scored_count (<n>) + blocked_count (<n>) -> <PASS/FAIL>
- **Schema & Null Audit**: 0 pa.null() columns verified
- **Output Artifacts**:
  - Preliminary Parquet: <path>
  - Enriched Parquet: <path>
  - Company Scores Parquet: <path>
  - Population Reconciliation: <path>
  - Execution Manifest: <path>
```

---

## 9. Recursos
- [execution_contract.json](./resources/execution_contract.json) — Parámetros de ejecución, invariantes operativas y restricciones de gobernanza.
- [output_contract.json](./resources/output_contract.json) — Esquema formal JSON Schema de salidas, reconciliación y estados permitidos.
