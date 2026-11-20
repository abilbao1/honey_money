# Hallazgos de la Fase 0

Un hallazgo por línea. Clases: **Arreglar ya** (error técnico, se corrige en su corte) · **Decisión del usuario** (afecta a un resultado económico) · **Para más adelante** (pasa al roadmap).

| # | Clase | Hallazgo | Corte / estado |
|---|---|---|---|
| 1 | Decisión del usuario | Con dependencias nuevas (pandas 3.1, edgartools 6.3…) cambian métricas de Stage 1 (ROIC hasta 37 %, net_debt_to_fcf, EV); los scores no. `pyproject.toml` solo fija mínimos. | D5 |
| 2 | Para más adelante | Averiguar qué librería altera esas métricas de Stage 1 y si es un fallo del cálculo. | — |
| 3 | Arreglar ya | El comando `federales-stage1` apunta a `scripts.run_stage1_pipeline:main`, que no existe. | C10 |
| 4 | Arreglar ya | `federales.egg-info/` y `.coverage` no están en `.gitignore`. | C0 — hecho |
| 5 | Arreglar ya | La suite de tests escribe dentro del repo (crea `outputs/`). | C8 — hecho |
| 6 | Arreglar ya | ~500 líneas de error en tests por leer ficheros no versionados (`data/runs/`, `outputs/`) o del repo antiguo `../investment_os`. | C8 — hecho: los tests que necesitan los snapshots locales llevan la marca `local_data` y se saltan si faltan |
| 7 | Arreglar ya | El runtime manifest hashea 72 ficheros de código que no se importan; borrar código muerto rompería la ejecución si no se quita antes. | C3 |
| 8 | Arreglar ya | Un run CANONICAL solo se ejecuta si `governance/h8a_…gate.json` nombra ese run_id y fecha exactos. | C3 |
| 9 | Decisión del usuario | La política aplicada es `fast_scoring_v2.json` (`2.0.0-shadow.1`, `SHADOW`, `NOT_AUTHORIZED`); `fast_scoring_v2_1_1.json` (`rc1`, no autorizada) solo se hashea. Estados contradictorios con la gobernanza, que la da por ratificada. | D3 |
| 10 | Decisión del usuario | `accounting_and_disclosure_integrity`: el hallazgo conocido está superado; ya lee auditor, opinión, ICFR, going concern y 8-K 4.02 de un snapshot documental de la SEC y no hay diccionario ticker→auditor. Confirmar que se mantiene. | D2 |
| 11 | Para más adelante | Cobertura de distress "COMPLETE": el hallazgo conocido está superado; ahora exige 8-K, opinión del auditor y notas de deuda/going concern, que el script de adquisición analiza con expresiones regulares sobre los filings. Queda pendiente validar esa extracción con casos reales. | — |
| 12 | Decisión del usuario | Estrategias duplicadas en Python y JSON; `small` filtra con la v1 Python aunque se etiqueta `SMALL_CAP_ASYMMETRY 1.2.0`; existen variantes sin uso (`mid-large-v2`, `small-v2`, `dividend-kings`). | D4 |
| 13 | Arreglar ya | `FastScoringEntityInput` arrastra toda la cadena de valoración (FCFF, WACC…) aunque el scoring solo usa `financial_series`, `fast_metric_pack` y `accounting_integrity_evidence`. | C6 |
| 14 | Arreglar ya | Lógica económica (tiers de cobertura, denominadores 0,88 / 0,94, umbrales de enrutado) vive en el script `run_company_score_from_parquet.py`, no en `src`. Se mueve sin cambiar valores. | C10 |
| 15 | Arreglar ya | `sys.path.insert` en 6 módulos vivos; comentarios y rutas a `investment_os` en `snapshot_manager`, `fast_metrics`, tests. | C11 |
| 16 | Arreglar ya | `settings.py` carga el `.env` desde `src/stage1/config/.env`, no desde la raíz; `.env.example` no incluye `SEC_USER_AGENT`. | C11 / C14 |
| 17 | Arreglar ya | `README.md` describe "Investment OS" (agentes, `input/candidates.csv`) y no cómo instalar ni ejecutar FAST. | C14 |
| 18 | Para más adelante | El filtro de REITs (SIC 6798) del paso 1.5 nunca actúa: el universo solo trae SIC en 1.520 de 5.890 emisores y ninguno es 6798. No hay REITs en las salidas actuales. | — |
| 19 | Decisión del usuario | Para ejecutar FAST en una fecha nueva hacen falta cuatro adquisiciones repartidas entre el modo online del screener y dos scripts (uno con la fecha 2026-10-08 en el nombre). | D6 |
| 20 | Para más adelante | `src/llm` toma el modelo según el "agente" de `config/agents.yaml`; al desaparecer los agentes, DEEP deberá declarar qué modelo usa cada pasada. | C12 |
| 21 | Arreglar ya | Los registros de `company_scores` llevan `strategy_version` fijo a `"1.0.0"`, aunque `mid_large.json` es la versión 1.2.0. Es una etiqueta, no afecta al cálculo; se corrige al unificar estrategias. | C9 |
| 22 | Para más adelante | Los textos de enrutado (`NOT_ROUTED_MANDATE_PROHIBITED: Production routing disabled by mandate`, `production_route = NOT_ROUTED` para todas) responden a la gobernanza antigua; el enrutado real hacia DEEP lo define la Fase 1. Se conservan tal cual para no cambiar salidas. | — |
| 23 | Arreglar ya | Los informes Markdown incluían 9–11 filas de hashes, "perfil de reporte", avisos de gobernanza y una sección de integridad de artefactos. Se quitan; las tablas de dimensiones, componentes, cobertura y compuertas no cambian. | C3 — hecho |
| 24 | Decisión del usuario | Ningún código del repo genera `distress_evidence_snapshot_<fecha>.json`, `foreign_issuer_documentary_snapshot_v1.json` ni `sec_security_master_snapshot_v1.json`; existen solo como ficheros locales (ignorados por git). Para ejecutar FAST en otra fecha hay que recrearlos. Afecta a D6 (`fetch`). | D6 |
| 25 | Para más adelante | Inventario de la valoración borrada (D1), recuperable del tag `pre-cleanup` para el DCF de DEEP: DCF FCFF de 5 años con crecimiento terminal = min(tipo libre de riesgo, 2,5 %) y diferencial mínimo WACC − g de 1–1,5 % (`src/engine/profiles/general_operating.py`, `config/policies/fast_projection_terminal_v1.json`); WACC por CAPM con antigüedad máxima de datos de 365 días (mercado) y 540 (balance) (`fast_wacc_v1.json`); normalización de FCFF por mediana histórica de ≥5 años contiguos, sin excluir negativos ni extremos (`productive_fcff_normalization_v1.json`); regla de que un FCF apalancado no se descuenta con WACC; parámetros macro rf 4,5 %, prima de riesgo 4,42 %, impuesto federal 21 % (`data/macro`, `data/tax_reference`). Las betas y precios de `data/market/` son manuales para 5 tickers y no son reutilizables. | DEEP 1.4 |
| 26 | Arreglar ya | `src/engine/security_master.py` usa como respaldo un fichero de `tests/fixtures/` (código de producción que depende de los tests). | C13 |
