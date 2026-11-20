# Auditoría de cierre — Fase 0 (limpieza)

Fecha: 2026-11-20 · Rama: `claude/federales-fase-0-cleanup-5d2021` · Archivo del estado anterior: tag `pre-cleanup` (`f1f6d33`, solo local).
Plan: [plan_limpieza.md](../project/plan_limpieza.md) · Hallazgos: [hallazgos_fase0.md](../project/hallazgos_fase0.md) (34 entradas).

## Resultado

El repo contiene solo el filtro (mid/large y small), el motor de scoring mid/large, su configuración, los tests de comportamiento, el lector de FAST para DEEP, el enrutador LLM y la documentación mínima. Se instala y ejecuta siguiendo el README y produce los mismos resultados que antes.

## Verificación

| Criterio | Resultado |
|---|---|
| Misma salida que antes | **Sí.** Ejecución desde una instalación limpia (clon nuevo, entorno nuevo, `pip install -r requirements.txt`) a 2026-10-08, offline. Mid/large: 77 empresas (74 puntuadas, 3 fuera de alcance) con estados, scores, D1–D4, coberturas y **todos los componentes** idénticos a la referencia H8_002. Small: 119 candidatas idénticas. Los 78 informes conservan las mismas tablas. |
| Único cambio de salida | La etiqueta `strategy_version` pasa de `1.0.0` (valor fijo en el código) a la versión real de la estrategia, `1.2.0` (hallazgo 21). No afecta a ningún cálculo. Además desaparecen de las salidas los hashes, sellos y manifiestos. |
| Comprobación en cada corte | Cada corte con código se verificó con una ejecución completa de mid/large y small comparada columna a columna con la referencia (ignorando hashes y fechas de generación), más los tests. C1, C4 y C5 se verificaron juntos en una ejecución; C8 solo tocó tests. |
| Tests desde un clon limpio, sin datos ni red | **194 pasan, 42 se saltan** (marca `local_data`: necesitan los snapshots SEC locales). Con los datos locales pasan los 236. Ningún test escribe en el repo. |
| Instalación desde cero siguiendo el README | Hecha en una carpeta nueva con Python 3.14: instala, pasa los tests y ejecuta FAST. En ese entorno el lanzador `federales.exe` lo bloqueó Windows al ser un ejecutable nuevo en una carpeta temporal; `python -m src.cli` funciona igual. En la worktree, `federales.exe` funciona. |
| Referencias a cosas borradas | Ninguna en código, tests, config ni README, salvo dos textos que forman parte de la salida (hallazgo 33). |
| Raíz | `AGENTS.md`, `CLAUDE.md`, `README.md`, `pyproject.toml`, `requirements.txt`, `.env.example`, `.gitignore`. |

La ejecución completa desde la instalación limpia se hizo sobre el commit `4176796`. El último cambio de código (`76d72ac`: `CandidateLoader` exige carpeta de salida, para que los tests no creen `outputs/`) se comprobó con los tests y una ejecución corta (`--limit 400`), no con una ejecución completa.

Referencia y salidas comparadas: `C:\Users\angel\Desktop\merkel\fase0_referencia\` (fuera del repo).

## Tamaño antes y después

| | Antes (`pre-cleanup`) | Después |
|---|---|---|
| Ficheros versionados | 1.139 | 113 |
| Raíz | 138 ficheros | 7 |
| `governance/`, `data/` (versionado), `.agents/`, `legacy/` | 222 + 314 + 28 + 1 | 0 |
| `src/` (líneas Python) | 62.739 (187 ficheros) | 24.741 (64) |
| `scripts/` (líneas Python) | 28.110 (57 ficheros) | 0 (se borran; la adquisición vive en `src/fetch`) |
| `tests/` (líneas Python) | 48.286 (151 ficheros) | 6.300 (31) |
| `config/` | 40 ficheros | 3 (`mid_large.json`, `small_cap.json`, `fast_scoring.json`) |

`src` por paquete: `screening` 15.260 líneas · `scoring` 6.213 · `llm` 1.303 · `fetch` 1.147 · `cli.py` + `pipeline.py` 667 · `deep` 151.

## Decisiones aplicadas (D1–D9)

| # | Aplicación |
|---|---|
| D1 | Valoración (DCF, WACC, FCFF, perfiles) borrada; inventario de lo recuperable en el hallazgo 25. |
| D2 | `accounting_and_disclosure_integrity` se mantiene tal cual (lee el snapshot documental de la SEC). |
| D3 | `config/policies/fast_scoring.json` 2.1.1 con el contenido económico de `fast_scoring_v2.json`, sin campos de estado ni autorización. |
| D4 | Las dos estrategias de los comandos, con sus reglas reales en JSON (idénticas, comprobado); variantes borradas. |
| D5 | Versiones exactas en `pyproject.toml` y `requirements.txt`. |
| D6 | `federales fetch market` y `federales fetch documents`. **No verificado online.** |
| D7 | `AGENTS.md`, `CLAUDE.md` y `docs/project` commiteados en la rama de la sesión central (`047c958`); esta rama parte de ahí. |
| D8 | `docs/deep/…BORRADOR.md` se conserva. |
| D9 | `src/screening`, `src/scoring`, `src/deep`, `src/llm`, `src/fetch`. |

## Ajustes respecto al plan

- **C3:** en lugar de parchear el runner, el script de scoring y el reporter, se escribió directamente el flujo limpio (`src/pipeline.py`, `src/cli.py`, reporter simplificado). Así se adelantó la parte de C10 que movía la lógica económica a `src/`.
- **C13:** solo se eliminaron clases y funciones sin ninguna referencia y los imports sin uso. Las ramas no ejecutadas el 2026-10-08 se mantienen: cubren bancos, aseguradoras, biotech, cíclicas y emisores extranjeros.
- **Hallazgos nuevos durante la ejecución:** 21–34. Los más relevantes:
  - las reglas de mid/large vivían en Python, no en el JSON (28);
  - los pesos B1/B2 están escritos en el motor (27);
  - no hay código que genere tres de los snapshots de entrada (24, 30).

## Pendiente (no hecho o no verificado)

- **Online:**
  - `fetch` y `screen --online` no se han probado con red (requieren tu autorización y tu `SEC_USER_AGENT`);
  - FAST solo es reproducible a 2026-10-08 hasta que existan productores para los snapshots de distress, emisores extranjeros y security master (24, 30).
- **Para más adelante** (detalle en el registro):
  - qué librería cambia las métricas de Stage 1 con versiones nuevas (2);
  - validar la extracción de distress con casos reales (11);
  - el filtro de REITs que nunca actúa (18);
  - los textos de enrutado de la gobernanza antigua (22);
  - el respaldo del security master en `tests/fixtures` (26);
  - leer los pesos de dimensión desde la política (27);
  - los umbrales de small en `metrics.py` (29).
- **Git:**
  - la rama no se ha subido ni fusionado;
  - el tag `pre-cleanup` es solo local;
  - el commit de `AGENTS.md` y `docs/project` está en la rama de la sesión central, no en `main`.
