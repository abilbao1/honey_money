# federales

Análisis fundamental de empresas cotizadas en EE. UU. en dos etapas:

- **FAST** (este repo, operativo): un filtro cuantitativo sobre datos de la SEC y de mercado y, para la estrategia mid/large, un Company Score con cuatro dimensiones (crecimiento, economía operativa, salud financiera, gobierno y riesgo) y la selección de las empresas que pasan a DEEP.
- **DEEP** (en construcción): análisis en profundidad de las empresas seleccionadas por FAST. Lee los resultados con `src/deep/fast_reader.py`.

Los resultados son analíticos: indican qué empresas cumplen los criterios de la estrategia. No son recomendaciones de inversión.

## Instalación

Requiere Python 3.11 o superior (probado con 3.14).

```
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
pip install -e . --no-deps
```

`requirements.txt` fija las versiones exactas de todo el entorno. FAST depende de ellas: con versiones más nuevas de pandas o edgartools cambian algunas métricas del filtro.

Copia `.env.example` como `.env` y rellena `SEC_USER_AGENT` con tu nombre y tu email (la SEC lo exige para descargar). Las claves de LLM solo hacen falta para DEEP.

## Uso

```
federales run --strategy mid-large
federales run --strategy small
```

Descarga los datos de hoy y ejecuta FAST. El resultado queda en `data/runs/<fecha>_<estrategia>/`. El universo y los precios se descargan una vez por fecha (las ejecuciones siguientes del mismo día los reutilizan, para que ambos casen); `companyfacts.zip` y los documentos SEC se actualizan en cada ejecución si hay algo nuevo.

| Paso | Qué hace | Primera vez | Siguientes |
|---|---|---|---|
| Universo | Lista de valores cotizados de la SEC, security master y sector (SIC) de cada empresa | ~20 min (5.900 fichas de la SEC) | nada el mismo día; otro día, segundos (solo SIC de empresas nuevas) |
| companyfacts.zip | Hechos XBRL de todas las empresas (1,4 GB) | ~1 min | nada si la SEC no ha publicado uno nuevo |
| Precios | Histórico de 3 años de Yahoo Finance hasta la fecha | ~6 min | nada si ya se descargó ese día |
| Filtro | Métricas y reglas de la estrategia | ~1 min | ~30 s (solo empresas que han cambiado) |
| Documentos SEC | Opinión del auditor, 8-K, avisos de retraso de las candidatas (solo mid-large) | ~1-2 min | segundos (solo documentos nuevos) |
| Score | Company Score, selección para DEEP e informes (solo mid-large) | ~15 s | ~15 s |

La SEC limita las peticiones; federales hace como mucho 5,5 por segundo.

Para reproducir una ejecución pasada con los ficheros guardados en `data/`, sin red:

```
federales run --strategy mid-large --offline --cutoff 2026-10-08
```

La SEC corrige hechos antiguos en copias posteriores de `companyfacts.zip`, así que para obtener exactamente el mismo resultado hay que usar la copia de entonces:

```
federales run --strategy mid-large --offline --cutoff 2026-10-08 --facts-zip data/sec_edgar/archive/companyfacts_2026-10-26.zip
```

Otros comandos: `federales screen` y `federales score` (cada etapa por separado, sin red) y `federales fetch universe | facts | market | documents` (cada descarga por separado). `federales --help` los describe.

## Resultados

Cada ejecución deja en su carpeta:

| Fichero | Contenido |
|---|---|
| `run.json` | fecha de corte, versión de la estrategia, versión del código y `companyfacts.zip` usado |
| `candidates_stage1.parquet`, `candidates_<estrategia>.parquet` | empresas que pasan el filtro, con sus métricas |
| `candidates_enriched_<estrategia>.parquet`, `candidate_preliminary_metrics.parquet` | candidatas con los datos ampliados |
| `fast_input.parquet` | entrada autocontenida del scoring |
| `company_scores.parquet`, `company_scores.json` | score, dimensiones D1–D4, componentes, cobertura, estado y `deep_selected` por empresa |
| `reports/` | un informe Markdown por empresa y `run_summary.md` |

## Configuración

Todo parámetro económico vive en `config/`; el código no contiene umbrales, pesos ni curvas propios.

| Fichero | Contenido |
|---|---|
| `config/strategies/mid_large.json`, `small_cap.json` | reglas del filtro, umbrales de los gates, SIC excluidos, zona dual, ordenación de valoración (small) y selección para DEEP (mid-large: score ≥ 85, cobertura HIGH y no ser emisor extranjero) |
| `config/policies/fast_scoring.json` | Company Score: pesos, curvas, reglas por componente, ponderación por antigüedad de las métricas multianuales (`recency_weighting`), años de historia, niveles de cobertura y puerta de aplicabilidad |
| `config/sectors.json` | perfiles por sector (SIC): banco, aseguradora, biotecnología, cíclica |
| `config/universe.json` | bolsas que forman el universo |
| `config/macro.json` | tipo libre de riesgo, prima de riesgo y demás hipótesis de coste de capital |
| `config/enrichment.json` | DCF inverso, arquetipos y tendencias (campos descriptivos) |

Cambiar estos ficheros cambia resultados económicos; cada cambio debe subir la versión del fichero.

## Datos

`data/` no se versiona:

| Carpeta | Contenido |
|---|---|
| `data/sec_edgar/` | `companyfacts.zip`, `sic_codes.json`, snapshot documental por fecha, `archive/` con copias antiguas del zip |
| `data/universe/` | `universe_snapshot_<fecha>.json` |
| `data/security_master/` | `security_master_<fecha>.json` |
| `data/market_data/` | `preliminary_market_data_snapshot_<fecha>.parquet` |
| `data/cache/` | resultados por empresa y documentos ya analizados; se puede borrar, se regenera |
| `data/runs/` | ejecuciones |

## Tests

```
pytest
```

Los tests de comportamiento no necesitan datos. Los marcados `local_data` usan los ficheros de `data/` y se saltan si no están.

## Estructura

```
src/
  cli.py          comando federales
  pipeline.py     run, screen y score
  fetch/          descargas: universo y SIC, companyfacts.zip, precios, documentos SEC
  screening/      filtro (Stage 1): métricas, estrategias, caché por empresa
  scoring/        puertas, motor del Company Score, contratos e informes
  deep/           lector de resultados de FAST para DEEP
  llm/            enrutador Groq / Gemini
config/           estrategias, política de scoring y parámetros
tests/
docs/project/     memoria y roadmap
docs/audits/      auditorías de cierre de fase
```
