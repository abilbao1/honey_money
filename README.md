# federales

Análisis fundamental de empresas cotizadas en EE. UU. en dos etapas completamente gobernadas por configuración:

- **FAST** (operativo): filtro por estrategia (higiene y mandato económico) sobre datos de la SEC y de mercado, dos puntuaciones deterministas por empresa —**calidad** por pilares con penalizaciones multiplicativas y **valoración** por rentabilidades— y selección combinada para DEEP con contraste automático frente al 10-K.
- **DEEP** (operativo, cerrado con `value_investing`): recopilación de informes SEC (10-K, 10-Q, 8-K, Form 4, 13D) y noticias, señales deterministas en Python, lectura con citas verificadas, triangulación ciega de crecimiento por 3 vías, tesis y antítesis pre-mortem, escenarios DCF y DCF inverso en Python, ficha narrativa de una página (+ detalle completo y HTML) y seguimiento en dos capas (`federales deep check`) en base de datos SQLite local (`data/federales.db`).

Los resultados son analíticos: indican qué empresas cumplen los criterios de la estrategia y estiman rangos de valor con supuestos explícitos. No son asesoramiento financiero.

## Instalación

Requiere Python 3.11 o superior (probado con 3.14).

```
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
pip install -e . --no-deps
```

`requirements.txt` fija las versiones exactas del entorno para garantizar reproducibilidad.

Copia `.env.example` como `.env` y rellena `SEC_USER_AGENT` con tu nombre y email (requisito de la SEC). No hace falta ninguna clave de LLM: DEEP deja sus peticiones en una cola y la contesta el asistente de tu suscripción (Codex por defecto, o Claude Code), que la app lanza sola con la skill `deep-llm`. También puede funcionar sin LLM (Ajustes).

## Uso

### 1. Etapa FAST

```
federales run --strategy value-investing
federales run --strategy value-investing --offline --cutoff 2026-11-22
federales run --strategy ruta/a/mi_estrategia.json
```

Descarga los datos actualizados y ejecuta el embudo completo. Los resultados se guardan en `data/runs/<fecha>_<estrategia>/`. Una estrategia nueva se define en `config/strategies/*.json` y `config/deep_strategies/*.json` sin tocar código Python.

Otros subcomandos de FAST y descargas: `federales screen`, `federales score` y `federales fetch universe | facts | market | documents | statements`.

### 2. Etapa DEEP y seguimiento

```
federales deep --run-dir data/runs/2026-11-22_value-investing [--only DECK FHI ANF] [--offline]
federales deep check [--cutoff 2027-02-15] [--only DECK]
federales deep baseline --run-dir data/runs/2026-11-22_value-investing [--offline]
federales deep base-rates --cutoff 2026-11-22
```

- `federales deep` es reanudable y almacena cada análisis en `data/federales.db`, generando `data/deep/<run>/<TICKER>.md`, `detalle/<TICKER>.md`, `<TICKER>.html` e `index.html`.
- `federales deep check` actualiza solo precio y rentabilidad implícita si no hay informes nuevos; cuando llegan nuevos trimestres, recalcula tanto la red de seguridad de la estrategia (señales críticas y fortalezas) como los criterios específicos de invalidación, hitos positivos y rumbo por escenario.

## Configuración

Todo parámetro económico, pregunta, umbral y prompt vive en `config/`:

| Ruta | Contenido |
|---|---|
| `config/strategies/*.json` | Estrategias FAST (`value_investing.json` v2.0.0 como referencia; `mid_large.json`, `small_cap.json`) |
| `config/deep_strategies/*.json` | Perfil DEEP por estrategia (preguntas, lista de peligros por gravedad, fortalezas, modo de escenarios y métricas principales) |
| `config/deep.json` | Motor común DEEP (documentos, catálogo de variables, tasas base, coherencia, hitos, alertas y seguimiento) |
| `config/deep_prompts/` | Prompts comunes y específicos por estrategia (`value_investing/`) |
| `config/financial_data.json` | Etiquetas XBRL, controles de antigüedad y plausibilidad, y tolerancias de contraste con el 10-K |
| `config/sectors.json`, `industries.json`, `industries_ff48.json`, `universe.json`, `distress.json` | Clasificaciones sectoriales (SIC, FF12, FF48), bolsas y reglas de distress |

## Tests

```
pytest
```

Los tests de comportamiento corren sin red ni datos locales. Los marcados `local_data` usan los snapshots de `data/` y se saltan automáticamente si faltan.

## Estructura del proyecto

```
src/
  cli.py            comando único `federales`
  pipeline.py       orquestación FAST (`run`, `screen`, `score`)
  strategy.py       carga y validación de estrategias FAST
  db.py             esquema SQLite y migraciones (`data/federales.db`)
  fetch/            descargas SEC EDGAR (universo, companyfacts, documentos, estados 10-K) y Yahoo Finance
  financials/       extracción única, controles de plausibilidad y catálogo común de métricas
  screening/        filtro (higiene, reglas, sectores, distress, caché por empresa)
  scoring/          calidad por pilares, penalizaciones, valoración, selección, sesgos y contraste 10-K
  deep/             motor DEEP completo (documentos, señales, lectura, crecimiento 3 vías, tesis/antítesis, DCF, informes MD/HTML y seguimiento en 2 capas)
config/             estrategias FAST/DEEP, prompts y parámetros económicos
tests/              tests espejo de `src/`
docs/
  project/          `PROJECT_MEMORY.md` y `ROADMAP.md`
  strategies/       guía de diseño e implementación por estrategia (plantilla para nuevas estrategias)
  scoring/          diseño del método FAST por estrategia
  deep/             diseño del motor DEEP
  audits/           un documento de auditoría por fase cerrada
```
