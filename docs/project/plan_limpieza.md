# Plan de limpieza — Fase 0

Estado: **aprobado por el usuario el 2026-11-20** con las recomendaciones de D1–D9. **Ejecutado el 2026-11-20**; resultado en [docs/audits/fase0.md](../audits/fase0.md).

Rama: `claude/federales-fase-0-cleanup-5d2021` · Tag de archivo: `pre-cleanup` (commit `f1f6d33`, solo local).

---

## 1. Línea base (medida el 2026-11-20)

### Entorno

- `.venv` con Python 3.14.7 y `pip install -e .[test]`.
- **Importante:** una instalación nueva según `pyproject.toml` baja versiones más recientes (pandas 3.1.1, edgartools 6.3.0, numpy 2.5.5…) y con ellas **cambian métricas de Stage 1** (ROIC hasta un 37 %, net_debt_to_fcf, EV en 12 empresas). Los scores finales salen iguales, pero no es reproducible. Con las versiones de `requirements.lock` la salida es idéntica a la histórica. Ver decisión D5.

### Tests

| Situación | Pasan | Fallan | Errores | Omitidos |
|---|---|---|---|---|
| Clon limpio (sin artefactos locales) | 1.621 | 258 | 110 | 32 |
| Con los artefactos ignorados del checkout principal (`data/runs`, `outputs/`) | 1.931 | 59 | 0 | 31 |
| Repitiendo esos 59 con `outputs/` bien copiado | +25 | 34 | — | — |

Por qué fallan: casi todos leen ficheros que **no están en git** (ejecuciones históricas en `data/runs/`, `outputs/`) o rutas del repositorio antiguo `../investment_os` (resuelven fuera del repo). Los 34 restantes son de ese tipo o exigen un árbol git "limpio" para verificar sellos. Ninguno es un fallo de cálculo detectado. Además, la suite **escribe dentro del repo** (crea `outputs/`).

### Ejecución FAST de referencia

- Reproducida la ejecución canónica H8 con el runner original (`scripts/run_h8b_canonical_20261008.py`, run_id `…_H8_002`, corte 2026-10-08, offline): **5.890 emisores → 77 seleccionadas → 74 puntuadas + 3 fuera de alcance** (2 perfil no soportado, 1 banco comercial).
- Comparada con la H8_002 histórica: población, estados, scores, D1–D4 y **cada componente** idénticos; parquet idénticos salvo fechas de generación y hashes derivados de ellas.
- Filtro **small** (no tiene scoring), mismo corte, offline: 5.434 superan el prefiltro contable → **119 candidatas**.
- Referencia guardada **fuera del repo**: `C:\Users\angel\Desktop\merkel\fase0_referencia\` (salidas completas, `mid_large_referencia.json`, `small_referencia.json`, trazas, logs de tests, `pip freeze`, y el extractor usado para comparar).

### Cómo se compara cada corte

`extract_reference.py` (en la carpeta de referencia) extrae de una ejecución lo que tiene contenido económico: población de cada parquet, por empresa (CIK) estados, gates, cobertura, scores, D1–D4 y todos los componentes con su valor de entrada. Ignora hashes, fechas y manifiestos. Un corte es válido si esa extracción es idéntica (mid/large) y las 119 filas de small coinciden.

---

## 2. Mapa de lo vivo

Tres fuentes, de más débil a más fuerte:
1. **Imports estáticos** desde los entrypoints (`run_h8b_canonical`, `run_stage1_pipeline`, `run_company_score_from_parquet`, `fast_results_reporter_cli`): 81 de 239 ficheros `.py` de `src`+`scripts`.
2. **Traza de ejecución** (módulos cargados y ficheros abiertos en las dos ejecuciones reales): 79 módulos; coincide con el estático.
3. **Coverage** (líneas y funciones ejecutadas): 76 ficheros ejecutan algo; de ellos, ~25 solo cargan definiciones porque los `__init__.py` importan en cascada, pero **ninguna de sus funciones se llama**.

Resultado: ~**11.000 sentencias se ejecutan** de verdad; 136 ficheros (≈19.500 sentencias) no se ejecutan nunca.

### Ficheros no-código que lee FAST realmente

| Fichero | Para qué |
|---|---|
| `config/strategies/mid_large.json`, `small_cap.json` | estrategia (mid/large: reglas; small: solo id y versión) |
| `config/policies/fast_scoring_v2.json` | **pesos y curvas que se aplican de verdad** |
| `config/policies/fast_scoring_v2_1_1.json` | solo se hashea y se compara la versión; su contenido no entra en el cálculo |
| `data/sec_edgar/companyfacts.zip`, `sic_cache.json` | fundamentales SEC |
| `data/sec_edgar/distress_evidence_snapshot_*`, `sec_documentary_evidence_snapshot_*`, `foreign_issuer_documentary_snapshot_v1.json` | evidencia documental (distress, auditor, emisores extranjeros) |
| `data/universe/universe_snapshot_2026-10-08.json` | universo |
| `data/market_data/preliminary_market_data_snapshot_2026-10-08.parquet` | precios y acciones |
| `data/security_master/sec_security_master_snapshot_v1.json` | identidad CIK ↔ valor |
| `governance/h8a_zero_overrides_and_pre_execution_gate.json` | "permiso" para ejecutar un run CANONICAL |
| `governance/fast_211_production_policy_manifest.json`, `h3a_snapshot_independence_manifest.json`, `data/manifests/security_master_requirement.json`, `requirements.lock` | solo comprobaciones de hash |

Los cuatro últimos son burocracia: se eliminan las comprobaciones, no se mueven.

---

## 3. Clasificación

**P** = producto (se queda) · **R** = por reescribir (se queda simplificado) · **F** = fuera (se borra; el tag lo conserva)

### Raíz

| Qué | Clase | Nota |
|---|---|---|
| 131 JSON/MD/parquet de auditorías, veredictos y manifiestos | F | Ninguno se lee en ejecución (verificado por traza). |
| `README.md` | R | Hoy describe "Investment OS". Se reescribe: instalación y uso. |
| `pyproject.toml`, `requirements.txt` | R | Entry points rotos (`federales-stage1` apunta a una función `main` que no existe). Ver D5. |
| `requirements.lock` | F/R | Según D5: pasa a ser `requirements.txt` fijado o se borra. |
| `pytest.ini` | R | Se fusiona en `pyproject.toml`. |
| `.env.example` | R | Falta `SEC_USER_AGENT`; quitar variables de agentes que desaparecen. |
| `.gitignore` | R | Añadir `*.egg-info/`, `.coverage`, `outputs/`. |
| `legacy/` | F | |
| `AGENTS.md`, `CLAUDE.md`, `docs/project/*` | P | Hoy solo existen sin commitear en la sesión central. Ver D7. |

### Gobernanza y documentación

| Qué | Clase | Nota |
|---|---|---|
| `governance/` (222 ficheros) | F | Las 3 lecturas en ejecución se eliminan del código (corte C3). |
| `data/seals/` (250) | F | |
| `.agents/` (rules, 8 agentes, 7 skills) | F | `src/llm` lee el front-matter de los agentes: se simplifica a configuración por `.env`. |
| `config/agents.yaml`, `config/*.md`, `config/schemas/`, `config/contracts/`, `config/deep/` | F | Documentación y esquemas de la arquitectura de agentes antigua. |
| `docs/deep/…BORRADOR.md` | P (temporal) | Lo revisa la tarea 0.9; no es burocracia. Ver D8. |

### Datos (`data/`)

| Qué | Clase | Nota |
|---|---|---|
| `sec_edgar/`, `universe/`, `market_data/`, `security_master/` | P | Ya ignorados por git. Son la entrada de FAST. |
| `data/manifests/`, `audits/`, `experimental/`, `qualitative/` | F | |
| `data/macro/`, `data/market/`, `data/tax_reference/` | F o P | Solo los usa la valoración antigua (WACC). Ver D1. |
| `data/runs/`, `data/staging/` | — | Ignorados por git; son datos locales del usuario. No se tocan. |
| `tests/fixtures/` (4 ficheros, 4 MB) | R | Se reducen a fixtures pequeñas para los tests de comportamiento. |

### Código vivo (P / R)

| Grupo | Ficheros | Clase | Qué se simplifica |
|---|---|---|---|
| Filtro: `src/stage1/` (providers, metrics, filter_engine, screener, enrichment, models, multiclass, split, foreign_issuer_support, fast_metrics, fast_input_builder, historical_exporter, accounting_integrity_extractor, distress_extractor, candidate_loader, validator, config) | 23 | P/R | Quitar `sys.path`, rutas a `investment_os`, hardlinks y "independencia de snapshots" de `snapshot_manager` (se queda solo el bloqueo de red offline). |
| Estrategias en Python (`src/stage1/config/strategies.py`) | 1 | R | Duplican las JSON. Ver D4. |
| Scoring: `src/engine/scoring/` (engine_v2, adapter, gates de distress, aplicabilidad y precedencia), `contracts/fast_scoring.py`, `contracts/distress_evidence.py`, `contracts/enums.py`, `contracts/historical_consumption.py`, `profiles` mínimos, `strategy_loader`, `identity_gate`, `security_master` | ~15 | P/R | `FastScoringEntityInput` se separa de los contratos de valoración (no usa sus campos). |
| Reporter: `src/reporting/` (renderer, validator, cli) | 3 | P/R | Se integra en el comando `score`. |
| Lógica económica en `scripts/run_company_score_from_parquet.py` (tiers de cobertura, denominadores 0,88/0,94, umbrales de enrutado) | — | R | Se mueve **sin cambiar valores** a `src/`. |
| `scripts/run_stage1_pipeline.py`, `run_company_score_from_parquet.py` | 2 | R | Se convierten en dos CLI: `screen` y `score`. |
| `scripts/run_h8b_canonical_20261008.py` | 1 | F | Específico de una fecha; la ejecución canónica pasa a ser `screen` + `score` con `--cutoff 2026-10-08`. |
| `scripts/acquire_market_data_snapshot_20261008.py`, `acquire_sec_documentary_snapshot.py` | 2 | R | No los alcanza FAST, pero **producen sus datos**. Ver D6. |
| Maquinaria de gobernanza en código vivo: `runtime_manifest_builder.py`, `run_directory_manager.py` (manifiestos, hashes), `bundle/`, gate H8 en el runner, `h8_pre_execution_gate.py`, comprobaciones de hash de política | — | F | Se elimina el comportamiento, no se mueve. |

### Código muerto (F)

| Grupo | Ficheros | Líneas aprox. |
|---|---|---|
| `scripts/` no alcanzados (versionados `_v4_1`, `_v4_2`, benchmarks, certificaciones, cohortes, sellos, mutex…) | 52 | 26.000 |
| `src/orchestration`, `src/orchestrator`, `src/synthesizer`, `src/business`, `src/growth_moat`, `src/integrity` | 16 | 3.300 |
| `src/engine/adapters`, `auditors`, `audit`, `analysis`, `decision`, `storage` | 25 | 8.000 |
| `src/engine/scoring/` no alcanzados (laboratorios, v1, etc.) | 7 | 5.500 |
| `src/stage1/historical/`, `temporal/`, `main.py` y otros 4 no alcanzados | 15 | 5.000 |
| Cadena de valoración importada pero nunca llamada (FCFF, WACC, `fast_valuation_*`, `fast_projection_terminal`, `valuation_fcff_*`, `historical_fcff`, `profiles/general_operating`, `valuation_engine`, `consistency_engine`, `persistence`, `profile_selector`, loaders) y sus políticas en `config/policies/` | ~20 | 6.000 | 
| `config/policies/` superadas (`fast_scoring_v1`, `v2_1`, `fast_decision_ranking_*`…) | 11 | — |

Según D1, la cadena de valoración puede salir entera o quedarse temporalmente para DEEP.

### `src/deep` y `src/llm`

| Qué | Clase | Nota |
|---|---|---|
| `src/deep/` (12 ficheros, 3.200 líneas: intake, envelope, registry, hashing, evidence, examples…) | R | Se sustituye por un lector pequeño de una ejecución FAST: devuelve, por CIK, scores, estados y componentes tal como FAST los escribió. Sin registro de runs, sin sellos ni hashes. |
| `src/llm/` (10 ficheros, 1.400 líneas) | P/R | Se conserva. Se quita la lectura de `config/agents.yaml` y `.agents/`; proveedor y modelo por `.env`. |

### Tests

| Grupo | Ficheros | Clase |
|---|---|---|
| Comportamiento de módulos vivos sin dependencias externas (p. ej. `tests/stage1/*` de métricas, ROIC, gates, filtros; `unit/test_inc04*`, `h2c` split, `h2d` multiclase, `h4b` distress, `h6a` emisores extranjeros) | ~30 | P |
| Comportamiento útil pero dependiente de `data/runs`, `outputs/` o `../investment_os` | ~20 | R (fixture pequeña) o F si no aportan |
| Tests de proceso (hashes, sellos, manifiestos, gobernanza, "must exist", inmutabilidad, cohortes de validación) | ~60 | F |
| Tests de módulos borrados | ~35 | F |
| **Nuevo:** test "golden" de scoring: una fixture pequeña de `fast_input` (10–15 empresas que cubran todos los estados) → scores y componentes esperados de la referencia H8 | 1 | P |
| **Nuevo:** test del filtro mid/large y small sobre una fixture pequeña de métricas | 1 | P |

Hoy el motor de scoring no tiene casi ningún test autocontenido: sus tests leen ejecuciones históricas que no están en git. El test golden es lo que protegerá su comportamiento tras la limpieza.

---

## 4. Orden de ejecución

Cada corte: borrar o simplificar → tests → FAST mid/large + filtro small → comparar con la referencia → commit. Si la salida cambia, se para y se revisa.

| # | Corte | Riesgo |
|---|---|---|
| C0 | Preparación: `.gitignore`, traer `AGENTS.md`/`docs/project` (según D7), registro de hallazgos. | nulo |
| C1 | Vaciar la raíz (131 ficheros) y `legacy/`. | nulo (nada lo lee) |
| C2 | Crear los dos tests nuevos (golden de scoring y filtro) **antes** de tocar código vivo. | nulo |
| C3 | Quitar la maquinaria de gobernanza del camino vivo: runtime manifest, hashes de fuentes, gate H8, manifiesto de política, independencia de snapshots, requisitos de security master. **Debe ir antes de borrar código**: hoy el runtime manifest hashea 72 ficheros que no se importan y fallaría al faltar. | medio |
| | *Ajuste en ejecución:* el runner, el script de scoring y el reporter estaban tan acoplados a esa maquinaria (gate H8, registro de hashes de política, manifiestos que lee el reporter) que C3 se hace escribiendo directamente el flujo limpio: `src/pipeline.py` (`screen`, `score`), CLI `src/cli.py` (`federales screen/score/run`) y el reporter simplificado `src/reporting/markdown_report.py`. Se adelanta así la parte de C10 que mueve la lógica económica a `src/` (sin cambiar valores). Los scripts antiguos quedan sin uso y se borran en C4. | |
| C4 | Borrar scripts muertos (52). | bajo |
| C5 | Borrar módulos muertos de `src` (orchestration, orchestrator, synthesizer, business, growth_moat, integrity, adapters, auditors…). | bajo |
| C6 | Desacoplar `FastScoringEntityInput` y `src/engine/__init__.py`; borrar la cadena de valoración (según D1). | bajo |
| C7 | Borrar `governance/`, `data/seals`, `data/manifests`, datos sin uso, `.agents/`, `config/` muerto. | bajo |
| C8 | Recortar tests: borrar los de proceso y los de código borrado; convertir a fixture los útiles. Los tests no escriben en el repo. | bajo |
| C9 | Política única `config/policies/fast_scoring.json` (contenido de `v2.json`, versión 2.1.1, sin estados contradictorios). Estrategias según D4. | medio |
| C10 | CLI `screen` y `score` (reporte incluido) en `src/`; mover la lógica económica del script a `src/`; borrar `scripts/` restantes; entry points y `requirements` según D5. | medio |
| C11 | Reorganizar nombres (`src/stage1` → `src/screening`, `src/engine` + `src/reporting` → `src/scoring`), quitar `sys.path`, rutas a `investment_os`, `.env` en ruta rara (`src/stage1/config/.env`). | medio |
| C12 | `src/deep` → lector mínimo; `src/llm` sin agentes. | bajo |
| C13 | Simplificar ficheros vivos grandes quitando ramas que coverage marca como nunca ejecutadas y que no protegen casos reales (con cuidado: algunas cubren casos que no aparecen el 2026-10-08). | medio |
| C14 | README, `.env.example`, instalación desde cero en un clon limpio. | bajo |
| C15 | Auditoría de cierre en `docs/audits/fase0.md`. | — |

Estimación final: `src` de 63k a ~15–20k líneas, `scripts` de 28k a 0 (+ adquisición dentro de `src`), tests de 48k a ~8–10k, raíz con 8 ficheros.

---

## 5. Decisiones del usuario

| # | Decisión | Recomendación |
|---|---|---|
| D1 | **Valoración existente** (FCFF, WACC, escenarios; ~6.000 líneas, políticas `fast_valuation_*`, `fast_wacc_v1`, datos `macro`/`market`/`tax_reference`). FAST no la usa. | Borrarla: DEEP 1.4 hará un DCF nuevo y pequeño. Antes, la tarea 0.8 deja en el registro de hallazgos un inventario de qué fórmulas y parámetros merece la pena recuperar del tag. |
| D2 | **`accounting_and_disclosure_integrity`**: el hallazgo conocido **ya no es cierto**. Hoy lee el auditor (XBRL), la opinión, ICFR, going concern y reexpresiones (8-K 4.02) de un snapshot documental de la SEC; de las 74 puntuadas da 90 a 66, 70 a 2, 40 a 4 (RESTATEMENT), 30 a 1 (ADVERSE_ICFR) y 1 queda sin dato; el diccionario ticker→auditor ya no existe. | Mantenerlo tal cual. |
| D3 | **Política**: lo que se aplica de verdad es `fast_scoring_v2.json` (que se declara `2.0.0-shadow.1`, `SHADOW`, `NOT_AUTHORIZED`); `v2_1_1.json` (`rc1`, no autorizada) solo se hashea. | Un único fichero `fast_scoring.json`, versión 2.1.1, con exactamente el contenido económico de `v2.json` y sin campos de estado/autorización. |
| D4 | **Estrategias duplicadas**. Mid/large se filtra con la JSON `mid_large.json`; small se filtra con `small_cap` en Python (v1), aunque se etiqueta `SMALL_CAP_ASYMMETRY 1.2.0` y existe otra variante Python `SMALL_CAP_V2` distinta. También hay `mid-large-v2`, `dividend-kings` y alias. | Conservar exactamente las dos reglas que usan hoy los comandos (`mid-large` JSON y `small` v1), pasarlas ambas a JSON sin cambiar umbrales, y borrar las variantes. Si quieres que "small asymmetry" sea la v2, es un cambio de resultados y lo hacemos aparte. |
| D5 | **Versiones de dependencias**: con versiones nuevas cambian métricas de Stage 1 (no los scores). | Fijar versiones exactas en `requirements.txt` (las de `requirements.lock`) y que el README instale con él. Averiguar qué librería cambia los números queda "para más adelante". |
| D6 | **Datos para una fecha nueva**: FAST solo es reproducible offline; para otra fecha hacen falta 4 adquisiciones (companyfacts, universo, mercado vía yfinance, snapshot documental SEC), repartidas en dos scripts y en modo online del screener. | En Fase 0: conservarlas y unificarlas en un comando `fetch` sin cambiar lo que descargan. La verificación online completa (requiere red y tu `SEC_USER_AGENT`) la hago solo si me lo autorizas; si no, pasa a "más adelante". |
| D7 | **`AGENTS.md`, `CLAUDE.md`, `docs/project/`** solo existían sin commitear en la worktree de la sesión central. | Resuelto: commit `047c958` en la rama de la sesión central; esta rama se ha rebasado sobre él. |
| D8 | **`docs/deep/…BORRADOR.md`** | Conservarlo hasta la tarea 0.9. |
| D9 | **Nombres de módulos** (C11): `stage1` → `screening`, `engine`+`reporting` → `scoring`. | Hacerlo: es solo reorganización, y deja la estructura lista para añadir `deep`. |

---

## 6. Criterio de verificación final

- Tests en verde desde un clon limpio, sin `data/runs` ni `outputs/`, sin red.
- `screen` + `score` a 2026-10-08 offline reproducen la referencia (extracción idéntica); filtro small = 119 filas idénticas.
- Instalación desde cero siguiendo el README en una carpeta nueva.
- Ninguna referencia a ficheros o módulos borrados (búsqueda en código, tests, config y docs).
- Raíz: solo `AGENTS.md`, `CLAUDE.md`, `README.md`, `pyproject.toml`, `requirements.txt`, `.env.example`, `.gitignore`.
- Tamaño antes/después (ficheros y líneas por carpeta) en `docs/audits/fase0.md`.
