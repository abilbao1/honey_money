# federales

Análisis fundamental de empresas cotizadas en EE. UU. en dos etapas:

- **FAST** (este repo, operativo): para cada estrategia, un filtro (higiene y reglas de la estrategia) sobre datos de la SEC y de mercado, dos scores por empresa —**calidad**, por pilares y con penalizaciones que no se compensan, y **valoración**, que ordena por precio— y la selección de las empresas que pasan a DEEP, que combina los dos.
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

`requirements.txt` fija las versiones exactas de todo el entorno: con otras versiones de pandas pueden cambiar algunas métricas.

Copia `.env.example` como `.env` y rellena `SEC_USER_AGENT` con tu nombre y tu email (la SEC lo exige para descargar). Las claves de LLM solo hacen falta para DEEP.

## Uso

```
federales run --strategy mid-large
federales run --strategy small
federales run --strategy ruta/a/mi_estrategia.json
```

Descarga los datos de hoy y ejecuta FAST. El resultado queda en `data/runs/<fecha>_<estrategia>/`. Una estrategia nueva es solo un fichero con el formato de `config/strategies/*.json`: no hace falta tocar el código.

| Paso | Qué hace | Primera vez | Siguientes |
|---|---|---|---|
| Universo | Lista de valores cotizados de la SEC y sector (SIC) de cada empresa | ~20 min (5.900 fichas de la SEC) | nada el mismo día; otro día, segundos |
| companyfacts.zip | Hechos XBRL de todas las empresas (1,4 GB) | ~1 min | nada si la SEC no ha publicado uno nuevo |
| Precios | Histórico de 3 años de Yahoo Finance hasta la fecha | ~6 min | nada si ya se descargó ese día |
| Filtro | Extracción, catálogo de métricas, higiene, reglas y datos del score de todo el universo | ~1,5 min | ~45 s (solo empresas que han cambiado) |
| Documentos SEC | Opinión del auditor, 8-K y avisos de retraso de las supervivientes (distress y penalizaciones) | ~1-2 min | segundos |
| Score | Calidad, valoración, selección para DEEP y contraste de sus cifras con el 10-K | segundos (+ descarga de los estados del 10-K de las seleccionadas) | segundos |

La SEC limita las peticiones; federales hace como mucho 5,5 por segundo.

Para reproducir una ejecución pasada con los ficheros guardados en `data/`, sin red:

```
federales run --strategy mid-large --offline --cutoff 2026-10-08
```

La SEC corrige hechos antiguos en copias posteriores de `companyfacts.zip`, así que para obtener exactamente el mismo resultado hay que usar la copia de entonces (`--facts-zip data/sec_edgar/archive/companyfacts_2026-10-26.zip`).

Otros comandos: `federales screen` y `federales score` (cada etapa por separado, sin red) y `federales fetch universe | facts | market | documents | statements` (cada descarga por separado). `federales --help` los describe.

## Resultados

Cada ejecución deja en su carpeta:

| Fichero | Contenido |
|---|---|
| `run.json` | fecha de corte, estrategia y su versión, versión del código y `companyfacts.zip` usado |
| `filter.json` | todas las empresas del universo: perfil sectorial y por qué pasan o no (higiene, datos, reglas) |
| `universe.json` | el universo de la estrategia (las que pasan la higiene): clasificación y datos del score; es el grupo de comparación |
| `distress.json` | quiebra, salvedad del auditor o liquidación de las supervivientes |
| `metric_coverage.json` | cobertura de cada métrica del catálogo, con el motivo de lo que falta |
| `company_scores.json` | por superviviente: calidad (nota de cada pilar, cada métrica y lo que resta cada penalización), valoración (rentabilidades y precio relativo), puesto, selección para DEEP con su motivo y contraste con el 10-K |
| `company_scores.csv` | lo mismo, una línea por empresa |

La selección para DEEP tiene en cuenta la ejecución anterior de la misma estrategia que esté en la misma carpeta `data/runs/` (margen de permanencia).

Las cifras clave de cada empresa seleccionada se contrastan con los estados de su último 10-K. Si los ingresos, el beneficio operativo o el FCF difieren más de un 5 %, la empresa no pasa a DEEP hasta que se revise y su puesto lo ocupa la siguiente; una diferencia en otra cifra solo deja un aviso.

## Configuración

Todo parámetro económico vive en `config/`; el código no contiene umbrales, pesos ni curvas propios. Un parámetro que no hace nada no puede existir: la carga de la estrategia lo rechaza.

| Fichero | Contenido |
|---|---|
| `config/strategies/mid_large.json`, `small_cap.json` | todo lo que define una estrategia: higiene (perfiles excluidos, extranjeros, tamaño), reglas del mandato, pilares y métricas de la calidad con sus curvas o comparación con empresas parecidas, penalizaciones, valoración y selección para DEEP |
| `config/financial_data.json` | extracción de companyfacts: etiquetas XBRL de cada concepto, antigüedad máxima de un dato, controles de plausibilidad (escala ×1.000, saltos, signos), base del ROIC y tolerancias del contraste con el 10-K |
| `config/distress.json` | antigüedad máxima de la evidencia de distress |
| `config/sectors.json` | perfiles por sector (SIC), la única definición para filtro y score |
| `config/industries.json` | 12 industrias de Fama y French (grupos de comparación) |
| `config/universe.json` | bolsas que forman el universo |

Cambiar estos ficheros cambia resultados económicos; cada cambio debe subir la versión del fichero.

## Datos

`data/` no se versiona:

| Carpeta | Contenido |
|---|---|
| `data/sec_edgar/` | `companyfacts.zip`, `sic_codes.json`, snapshot documental por fecha, `archive/` con copias antiguas del zip |
| `data/universe/` | `universe_snapshot_<fecha>.json` |
| `data/market_data/` | `preliminary_market_data_snapshot_<fecha>.parquet` |
| `data/cache/` | extracción por empresa, documentos y estados del 10-K ya analizados; se puede borrar, se regenera |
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
  strategy.py     carga y comprobación de una estrategia
  fetch/          descargas: universo y SIC, companyfacts.zip, precios, documentos SEC, estados del 10-K
  financials/     extracción única y catálogo de métricas
  screening/      filtro: motor de reglas, sectores, distress, caché por empresa
  scoring/        calidad, penalizaciones, valoración, selección, integridad contable y contraste con el 10-K
  deep/           lector de resultados de FAST para DEEP
  llm/            enrutador Groq / Gemini
config/           estrategias y parámetros
tests/
docs/project/     memoria y roadmap
docs/scoring/     diseño del método
docs/audits/      auditorías de cierre de fase
```
