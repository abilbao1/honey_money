# federales

Análisis fundamental de empresas cotizadas en EE. UU. en dos etapas:

- **FAST** (este repo, operativo): un filtro cuantitativo sobre datos de la SEC y de mercado y, para la estrategia mid/large, un Company Score con cuatro dimensiones (crecimiento, economía operativa, salud financiera, gobierno y riesgo).
- **DEEP** (en construcción): análisis en profundidad de las empresas que deja FAST. Lee los resultados de FAST con `src/deep/fast_reader.py`.

Los resultados son analíticos; no son recomendaciones de inversión.

## Instalación

Requiere Python 3.11 o superior (probado con 3.14).

```
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
pip install -e . --no-deps
```

`requirements.txt` fija las versiones exactas de todo el entorno. FAST depende de ellas: con versiones más nuevas de pandas o edgartools cambian algunas métricas del filtro.

Copia `.env.example` como `.env` y rellena `SEC_USER_AGENT` (solo hace falta para descargar datos) y, para DEEP, las claves de LLM.

## Datos

FAST trabaja offline sobre snapshots locales en `data/` (no se versionan, ≈2 GB):

| Carpeta | Contenido |
|---|---|
| `data/sec_edgar/` | `companyfacts.zip` de la SEC, `sic_cache.json`, snapshots de distress y de evidencia documental por fecha, snapshot de emisores extranjeros |
| `data/universe/` | `universe_snapshot_<fecha>.json`: emisores cotizados |
| `data/market_data/` | `preliminary_market_data_snapshot_<fecha>.parquet`: precios, acciones y capitalización a la fecha |
| `data/security_master/` | `sec_security_master_snapshot_v1.json`: identidad CIK ↔ valor |

Hoy hay datos completos para el corte **2026-10-08**. Para otra fecha:

```
federales fetch market    --cutoff AAAA-MM-DD
federales fetch documents --cutoff AAAA-MM-DD --run-dir <ejecución de screen>
```

`screen --online` descarga `companyfacts.zip` y escribe el universo de la fecha. Ninguna de estas descargas se ha verificado todavía tras la limpieza. Los snapshots de distress, emisores extranjeros y security master no tienen todavía un comando que los genere (ver `docs/project/hallazgos_fase0.md`).

## Uso

```
federales run    --strategy mid-large --cutoff 2026-10-08 --run-dir data/runs/2026-10-08_mid-large
federales screen --strategy small     --cutoff 2026-10-08 --run-dir data/runs/2026-10-08_small
```

`run` es `screen` seguido de `score`; también se pueden lanzar por separado (`federales score --run-dir ...`). El Company Score solo está definido para `mid-large`. Una ejecución completa tarda unos 12 minutos.

Cada ejecución deja en su carpeta:

| Fichero | Contenido |
|---|---|
| `candidates_stage1.parquet`, `candidates_<estrategia>.parquet` | empresas que pasan el filtro, con sus métricas |
| `candidates_enriched_<estrategia>.parquet`, `candidate_preliminary_metrics.parquet` | candidatas seleccionadas con los datos ampliados |
| `fast_input.parquet` | entrada autocontenida del scoring |
| `company_scores.parquet`, `company_scores.json` | score, dimensiones D1–D4, componentes, cobertura y estado por empresa |
| `reports/` | un informe Markdown por empresa y `run_summary.md` |

## Configuración

- `config/strategies/mid_large.json`, `small_cap.json`: reglas del filtro de cada estrategia.
- `config/policies/fast_scoring.json`: pesos de componentes y curvas de puntuación del Company Score (política 2.1.1).

Los cambios en reglas, pesos, umbrales o curvas cambian resultados económicos.

## Tests

```
pytest
```

(`pytest` ya viene en `requirements.txt`.)

Los tests de comportamiento no necesitan datos. Los marcados `local_data` usan los snapshots de `data/` y se saltan si no están.

## Estructura

```
src/
  cli.py          comando federales
  pipeline.py     screen y score
  screening/      filtro (Stage 1): proveedores SEC/yfinance, métricas, estrategias
  scoring/        gates, motor de Company Score, contratos e informes
  fetch/          descarga de snapshots para fechas nuevas
  deep/           lector de resultados de FAST para DEEP
  llm/            enrutador Groq / Gemini
config/           estrategias y política de scoring
tests/
docs/project/     memoria, roadmap, plan y hallazgos de la fase 0
```
