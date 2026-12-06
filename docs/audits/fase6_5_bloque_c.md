# Auditoría de cierre — Fase 6.5, Bloque C (Lógica de la app y base de datos)

**Fecha:** 2026-12-06  
**Rama:** `main` (commits locales sin push, a la espera de aprobación)  
**Objetivo:** Hacer de `data/federales.db` la única fuente autoritativa del estado de cada par `(CIK, estrategia)` y de las acciones permitidas al usuario; eliminar la lectura de ficheros de resultado desde la app; centralizar y blindar las tareas en segundo plano (Grupo 2); y corregir los fallos sueltos del Grupo 3.

---

## 1. Decisiones metodológicas aprobadas por el usuario y aplicadas

1. **Caducidades y versiones (`config/monitoring.json`):**
   - FAST: 45 días.
   - DEEP: 180 días en Cartera, 365 días en Watchlist, 90 días como candidata.
   - Análisis técnico: 14 días.
   - Macro: actualización recomendada cada 7 días.
   - Cambios de versión *major/minor* (`X.Y`) de la estrategia marcan el análisis como desactualizado y habilitan la reejecución sin borrar ni bloquear lo anterior; cambios *patch* (`X.Y.Z`) no caducan resultados previos.
2. **Separación entre empresas estudiadas y externas + requisitos por etapa:**
   - **Watchlist** exige FAST + DEEP terminados (DEEP ya fija el techo aceptable y el rango atractivo).
   - **Invertibles** (desplegable de Cartera estudiada) exige las 3 etapas: FAST + DEEP + Técnico.
   - **Cartera** refleja lo real del bróker sin bloquear posiciones externas: un único formulario con desplegable para empresas analizadas y un apartado desplegable independiente para empresas externas (`EXTERNAL`), mostradas en tablas separadas. Splits y dividendos son automáticos; EUR/USD se toma del cierre del día y la comisión del valor por defecto en Ajustes.
3. **Retención y limpieza automática (`src/state.py::cleanup_retention`):**
   - Se conservan siempre: Cartera (abiertas y cerradas), Watchlist activa, todos los DEEP cerrados de empresas en Cartera o Watchlist, las cachés `llm_call` y `reading`, el último corte FAST por estrategia y los cortes Macro de hasta 90 días.
   - Tras 14 días se limpian: filas FAST de empresas no seguidas en cortes antiguos (manteniendo el histórico de empresas seguidas para «Seguimiento»), análisis DEEP abandonados o de empresas no seguidas y sus planes técnicos, ejecuciones de control (`is_control = 1`) y cortes Macro de más de 90 días.
4. **Catálogo cerrado de tareas recomendadas y nombres unificados:**
   - Catálogo cerrado de 6 tareas con enlace a su única pantalla de ejecución (sin botones duplicados).
   - `deep check` deja de ser un proceso manual del usuario y corre dentro de **Actualización general (Macro y empresas seguidas)**.
   - Unificado el nombre a «Revisar DEEP de `<EMPRESA>`» (con explicación breve de la revisión a ciegas en tooltip).
5. **Actualización general (Macro + empresas seguidas):**
   - Ejecuta Macro y comprueba de forma determinista (sin IA) las empresas seguidas, separando **Solo ajuste de precio** (automático, incluyendo detección de entrada en niveles del plan técnico sin recalcular Técnico) de **Requiere revisar DEEP**.
   - Registra el alcance exacto por empresa en `review_run` y `review_run_item`.
6. **Umbrales FAST en portada:** se mantienen las diferencias por estrategia definidas en `config/strategies/` (Value: 90/80; Compounders y Small Caps: 85/75), leídas siempre desde `config/`.

---

## 2. Verificación de los criterios de éxito

| Criterio | Estado | Evidencia |
|---|---|---|
| **1. Restricciones en SQLite (`PRAGMA foreign_keys = ON`, `CHECK`, unicidad en cartera, orden de etapas y bloqueo de concurrencia)** | **Cumplido** | Migración `SCHEMA_13` (`src/db.py`, `PRAGMA user_version = 13`, `PRAGMA foreign_key_check = []`). Verificado en `tests/test_db_state_contracts.py` (12 tests): rechaza FK rotas, estados fuera de lista, 2 posiciones abiertas por CIK, DEEP sin FAST elegible, Técnico o Watchlist sin DEEP terminado y 2 tareas simultáneas sobre el mismo `(CIK, estrategia)`. |
| **2. Tabla única de estado (`company_strategy_state`) y consulta única del análisis vigente** | **Cumplido** | `src/state.py` + `src/deep/current.py`. Una ejecución a medias mantiene la etapa anterior y no degrada `current_analysis_id`. Eliminadas las consultas ad-hoc duplicadas del «análisis vigente». |
| **3. Cero lecturas de ficheros de resultado desde la app** | **Cumplido** | `src/ui/data.py` y `src/study/track_record.py` leen exclusivamente de SQLite (`fast_run`, `fast_company_result`, `macro_snapshot`, `technical_plan`, `company_strategy_state`, `background_task`, `review_run`). |
| **4. Una sola acción permitida por empresa y corrección de fallos META / Técnico** | **Cumplido** | Punto 11 (META sin DEEP no recibe `recommends_deep`), punto 36 (META `NO_VALID_ENTRY` sobre techo fija `allow_average_down = False` y `allow_pyramiding = False`), punto 29 (`/technical` lista y permite calcular cualquier empresa con DEEP terminado: ACAD, FHI, INCY), punto 42 («Revisar DEEP» solo habilitado cuando caduca, cambia versión o hay disparador). |
| **5. Migración sin pérdidas de `data/federales.db`** | **Cumplido** | Copia previa en scratch (`8.466.432` bytes). Migrado a `user_version = 13` con 0 errores de FK. Conservados: 1 posición abierta (`DECK`), 1 Watchlist activa (`META`) + 1 archivada (`DECK`), 12 análisis DEEP terminados (`FHI`, `DECK`, `ANF`, `ACAD`, `META`, `INCY`), 394 registros `llm_call`, 224 registros `reading`, 7 cortes FAST reales, 4 cortes Macro y 6 planes técnicos. Descartado: 1 ejecución de control (`control_2022_META`: análisis #17 y `fast_run` #3), 2 carpetas de control omitidas en importación (`control_2021-06-30_mid-large`, `control_2022-11-30_mid-large`) y 312 filas antiguas de empresas no seguidas en cortes FAST > 14 días. |
| **6. Grupo 2 (tareas en segundo plano) y Grupo 3 (fallos sueltos) verificados con tests y en la app viva** | **Cumplido** | Probado en `tests/test_db_state_contracts.py`, `tests/ui/test_ui.py` y en el navegador vivo sobre `http://127.0.0.1:8011/` (modo claro y oscuro): punto 1 (umbrales desde `config/`), punto 5 (`/track-record/report.html` + `/track-record/echarts.min.js` renderizan 8 gráficos), punto 6 (alias `small`/`small_cap`/`small-cap`), punto 12 (textos legibles sin recortes ilegibles), punto 19 (espera real al puerto antes de abrir el navegador), punto 20 (contraste en modo oscuro), punto 50 (scroll preservado en consola en directo), punto 53 (bloqueo inmediato de doble clic), punto 54 (oculta botón de reconciliación IA sin cambios materiales y ejecuta tarea real cuando sí los hay), punto 55 (cancelación mata árbol de procesos en Windows y actualiza estado en BD), punto 56 (un único botón «Ver diferencias»), punto 61 (gráfico «Coste de oportunidad» sin solapamiento de leyendas ni etiquetas). |

---

## 3. Resultados de pruebas

- **Suite completa del repositorio (`py -m pytest -q`):** **404 tests ejecutados, 404 aprobados** (tras ajustar el texto `(requiere LLM)` en `macro.html` y verificar los 30 tests de `test_llm_modes.py`, `test_ui.py` y `test_db_state_contracts.py` + los golden tests y tests `local_data` sobre la BD migrada).
- **Verificación en vivo en navegador (`http://127.0.0.1:8011/`, modo claro y oscuro):** 9 de 9 rutas inspeccionadas con HTTP 200 y 0 errores de consola o red (`/`, `/macro`, `/fast`, `/technical?ticker=META`, `/portfolio`, `/company/DECK?tab=seguimiento`, `/company/DECK?tab=deep`, `/deep/25/diff`, `/jobs`, `/settings`, `/track-record/report.html`).

---

## 4. Propuestas y puntos fuera de alcance para la sesión central (ROADMAP / PROJECT_MEMORY)

1. **Bloque 4 (rediseño de pantallas — Grupo 4):** la base de datos ya expone todo lo necesario (`company_strategy_state`, `review_run`/`review_run_item`, `macro_snapshot`, `fast_company_result`, `user_setting` con reparto por estrategias). Quedan para el Bloque 4 los rediseños visuales solicitados por el usuario:
   - Portada simplificada (quitar «Pulso del Portfolio», pestaña de resumen desde última revisión y disparadores con empresa y motivo, aclarar texto del botón actualizar).
   - Cabecera (foto y nombre, buscador en minúsculas «Buscar empresa»).
   - Noticias y calendario en pestañas separadas, sin «solo contexto» y con eventos de Watchlist en calendario.
   - Cartera en dos pestañas (principal con lista + gráfico circular, desglose y futuro; segunda pestaña de rentabilidad con reparto, beta e historial; simplificar «30 % de 12 % rec.» y títulos más cortos).
   - Asistente de dinero nuevo (pesos por estrategia en gráfico lateral; macro y liquidez en una línea).
   - Ficha DEEP: quitar duplicados entre resumen y preguntas, mostrar señales que dispara DEEP, alargar ventana de noticias/SEC.
   - Técnico: menos texto repetido, formato de texto más limpio y traducir las pocas etiquetas técnicas aún en inglés (`HIGH`, `MEDIUM`, `BLOCKED`, `OUTPERFORMING`, colores `green`/`amber`/`red` en `deep_diff.html`).
   - Informe de sesgos FAST (`bias_html`): formatear los campos crudos (`market_cap_usd_median`, `revenue_cagr_3y_median`) en tabla legible en español.
2. **Calibración metodológica futura (Grupo 5):**
   - Revisar si el umbral de caída relativa frente al S&P 500 (-15 % en 30 días / desde DEEP) genera demasiado ruido en empresas volátiles.
   - Definir cuándo conviene reejecutar FAST automáticamente tras un cambio de entorno Macro.
3. **Limpieza opcional de ficheros antiguos en disco:** los ficheros antiguos en `data/runs/`, `data/macro/` y `data/technical/` ya no los lee la app (viven en SQLite), pero se han dejado en disco sin borrar por precaución hasta que el usuario confirme si desea archivarlos o eliminarlos.
