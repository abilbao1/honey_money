# Auditoría de cierre — Fase 6.5, Bloque 4 (Rediseño **Honey Money**, correcciones críticas y ciclo de vida)

**Fecha:** 2026-12-07  
**Rama:** `main` (base `bf5771f`, commits locales pendientes de aprobación para `git push`)  
**Alcance:** Bloque 4 de la Fase 6.5 (`docs/project/ROADMAP.md`) + ~55 puntos operativos y visuales recogidos en `agnda.txt` durante el uso real de la aplicación.

---

## 1. Objetivo y decisiones aprobadas por el usuario

1. **Identidad visual «Honey Money»:** nombre visible **Honey Money** con logotipo en `src/ui/static/logo.jpg` (se mantiene el nombre interno del paquete y CLI `federales` hasta renombrar el repositorio en GitHub).
2. **Watchlist en 2 etapas (FAST + DEEP):** se confirma que basta con FAST + DEEP para añadir a Watchlist (sin exigir análisis técnico previo hasta acercarse al techo DEEP). Cartera estudiada mantiene las 3 etapas obligatorias.
3. **Bloqueo sobre precio máximo DEEP:** se oculta `Pasar a Cartera` en Watchlist cuando `precio > precio máximo aceptable` y se añade guarda en servidor (`POST /portfolio/trade`) para nuevas compras estudiadas sobre techo.
4. **Escenario bajista de META (~89 $):** sin cambios (el usuario acepta el riesgo plausible del ciclo inversor en IA).
5. **Empresas externas no estadounidenses / multidivisa:** pospuestas al Backlog; se mantiene el soporte actual para externas de EE. UU. (`EXTERNAL`, p. ej. `AAPL`) con estilo de botón homogéneo (`btn-primary`).
6. **Comisión por defecto:** se mantiene `0,00 $` en `config/portfolio.json`.
7. **Arranque automático, Macro según Ajustes y limpieza de botones redundantes:**
   - Al abrir `federales ui` se lanza automáticamente en segundo plano `macro --include-tracked` (sin `--explain`, desactivable con `--no-auto-update`, y apagado por defecto en `create_app()` para que `pytest` no dispare tareas).
   - En `/macro` queda un único botón `Actualizar Macro` que añade `--explain` automáticamente cuando el modo LLM está activo en Ajustes.
   - Retirados los botones redundantes «Actualizar precios» de `/watchlist` y `/portfolio`.
   - Renombrada la tarea ambigua de Watchlist a `Volatilidad alta (<nivel>) · abrir Watchlist`.
8. **Diario (`/journal`):** se conservan las notas personales y la evaluación post-venta; se elimina la tarjeta «Fotos congeladas al entrar».
9. **Retención de limpieza DEEP:** ampliada de `14` a **`45` días** en `config/monitoring.json` (`triggers.freshness.retention_days`).
10. **Cierre limpio del servidor Python:** doble mecanismo — botón explícito **«Cerrar aplicación»** en el pie del menú lateral (`POST /api/shutdown`) y latido automático (**heartbeat**, `POST /api/heartbeat` cada 15 s) que detiene el servidor tras 65 s sin pestañas abiertas ni tareas activas (`--no-auto-shutdown` para desactivarlo).

---

## 2. Resumen de cambios realizados

### A. Correcciones críticas, velocidad y análisis técnico
- **`HRMY` / respaldo de capex anual (`src/deep/numbers.py`, `src/deep/run.py`):** cuando faltan trimestres recientes de `capex` (p. ej. `HRMY` en 2026) y existe un `10-K` con ≤ 540 días de antigüedad, se prorratea `capex_anual / 4` y se registra en el detalle de la señal oficial `fcf_after_sbc_margin_ttm` (sin alterar empresas con `capex` trimestral completo ni añadir variables fuera de `config/deep.json`). Verificado sobre `HRMY` real (`0001802665`, margen `28,75 %`, `0,31 M$` anual del `10-K`). Además, `run.py` impide marcar `stage='done'` en modo LLM si falta el escenario `base`. *(Nota: la ficha previa `HRMY #29` se dejó intacta sin inventar escenarios; al reejecutar DEEP una vez generará escenarios completos reutilizando las lecturas SEC cacheadas.)*
- **Velocidad de la portada (`src/ui/data.py`, `src/state.py`):** `_discover()` reescrita en una sola consulta SQL `GROUP BY` (**`10,1 ms` frente a `1.971 ms`**, 195× más rápida); `list_states()` cachea configuración/versiones una sola vez en vez de ~1.300 lecturas JSON; `recommended_tasks()` consulta solo pares con DEEP o `fast_candidate` en puerta `auto`. Carga de `/` reducida de **~4,26 s a `414 ms` en frío** (`462 ms` claro / `413 ms` oscuro en navegador).
- **Tramo 1 y posición abierta (`src/technical/planner.py`, `src/ui/data.py`, `src/ui/templates/partials/technical_panel.html`):** el recálculo en vivo pasa el peso real en cartera y el peso objetivo efectivo. Cuando la posición cubre ≥ 80 % del Tramo 1, se marca `FILLED` (`Cubierto`) con `allocation=0 %` y `plan_status='WAIT_FOR_PULLBACK'`; cuando cubre entre `0 %` y `80 %` (caso real de `DECK`: `5 acc.` = `25,8 %` del objetivo de `12 %` sobre `11.960 €` frente al `40 %` del Tramo 1 en régimen normal), se muestra etiqueta `Parcial` con lo ya cubierto y el remanente exacto (`14,2 %`).
- **Alertas sin duplicados (`src/monitoring/triggers.py`):** suprime avisos de nivel técnico inicial cuando ya existe posición abierta del mismo `CIK` (incluso bajo otra estrategia), alertando solo en soportes más profundos.
- **Watchlist y calendario (`src/portfolio/store.py`, `src/portfolio/metrics.py`):** impide duplicar el mismo par `(CIK, estrategia)` ya abierto en Cartera; señala `En Cartera (<estrategia>)` si está abierto en otra estrategia; marca `above_max_price`; y sincroniza el calendario local sin red al añadir, archivar o reactivar.
- **Compatibilidad Watchlist en 2 etapas:** verificada en disparadores SQLite (`trg_watchlist_requires_deep_done_ins`), `state.py`, `store.py`, `metrics.py` y `triggers.py` (todos compatibles de serie). Único ajuste necesario: `recommended_tasks()` deja de insistir en calcular análisis técnico cuando `precio > techo DEEP × 1,05`.

### B. Cola LLM, Codex y ciclo de vida de la app
- **Codex y reintentos (`config/llm_agent.json v1.2.0`, `src/deep/agent.py`):** añadido `-c model_reasoning_effort="medium"` en Codex, `max_rounds` ampliado `6 → 10` y `max_zero_retries: 2` para evitar tener que pulsar dos veces por pasadas transitorias con 0 respuestas.
- **Limpieza automática de cola (`src/deep/llm.py`, `src/ui/jobs.py`):** `prune_orphan_queue_files()` limpia `.response.json` huérfanos, peticiones ya cacheadas en `llm_call` y peticiones nuevas de tareas canceladas. Poda realizada en `data/deep/queue/` (`22` respuestas huérfanas + `2` peticiones obsoletas eliminadas; cola a `0/0`).
- **Arranque/cierre y restauración de copia (`src/ui/app.py`, `src/cli.py`, `src/ui/templates/settings.html`):** añadidos `POST /api/heartbeat`, `POST /api/shutdown`, flags `--no-auto-update` / `--no-auto-shutdown`, y `POST /settings/restore` (valida sin tareas activas, cabecera SQLite, `PRAGMA integrity_check`, tablas obligatorias, guarda copia `.pre_restore_<ts>.bak` vía `sqlite3.backup()`, restaura, migra y resincroniza estados). Descarga renombrada a `honey_money_<fecha>.db`.

### C. Sistema visual **Honey Money** y rediseño de pantallas (16 plantillas)
- **Tema editorial (`src/ui/static/app.css`, `src/ui/templates/base.html`, `src/ui/templates/partials/macros.html`):** paleta verde billete (`#166534` / `#34d399`), miel cálida (`#a66a0f` / `#f5b841`), papel alabastro (`#f5f2eb`) en claro y pino obsidiana (`#101311`) en oscuro, barra lateral compacta en expreso (`#171412`) ajustada para que «Cerrar aplicación» se vea completo a `1280×800`, buscador `Buscar empresa` con botón explícito, retirada de la insignia `IA: X lista(s)`, tooltips accesibles `(i)` (`popover="hint"` + `interestfor` + `popovertarget` aislados en `partials/macros.html`) y aviso legal en una sola línea.
- **Pantallas rediseñadas:**
  - `/` (`dashboard.html`): 2 pestañas (`Resumen` con gráfico circular, `Tu Cartera`, `Escenario Macro`, `Descubrir`, `Requiere tu atención`, `Próximos 15 días` | `Desde tu última revisión`).
  - `/macro` (`macro.html`): botón único según Ajustes, concordancia singular (`Nivel: alto`, `1 fuente`), tooltip `(i)` en Curva `10A−2A`, contador exacto y estrategia en niveles alcanzados.
  - `/fast` (`fast.html`, `src/state.py`): columnas ampliadas (`Ticker`, `Puerta DEEP`, `Combinado`), sin `Page Size`, paginación en español, `10-K` limpio (`Coincide` / `—`), y «Resumen estadístico del corte» en tablas HTML en español.
  - `/deep`, `/deep/{id}`, `/deep/{id}/diff`: columnas amplias, «Análisis en curso» sin filas abandonadas, «Vigilancia preventiva de sesgo optimista» desplegable; `/deep/{id}` abre dentro de la Vista 360° (HTTP 200); `/deep/{id}/diff` muestra «Sin cambios materiales» una sola vez y colores en español.
  - `/company/{ticker}` (`company_360.html`, `partials/deep_panel.html`): orden `1. Resumen · 2. DEEP (10 preg.) · 3. Seguimiento · 4. Técnico · 5. Novedades y SEC · 6. Diario`; botón rojo solo con disparador/revisión real; tarjeta de precio alineada a la derecha y rejilla de 10 preguntas igualada; «Seguimiento» con leyenda de 3 niveles, píldoras sin salto de línea y línea temporal vertical.
  - `/technical` (`technical.html`, `partials/technical_panel.html`): resumen/avisos IA destacados arriba, traducción al español (`|term_es`), estado `Parcial` / `Cubierto` en Tramo 1 y mensaje específico si se consulta un ticker sin plan.
  - `/watchlist`, `/portfolio`, `/allocate`: tablas limpias sin botones redundantes; Cartera en 2 pestañas (`Posiciones` con tabla combinada + gráfico circular + barra de peso | `Rentabilidad y análisis`); `Guardar externa` con `btn-primary`; Dinero nuevo con Macro en 1 línea y gráfico lateral.
  - `/news` y `/journal`: `Noticias` y `Calendario` en pestañas separadas sin `(solo contexto)`; Diario sin «Fotos congeladas al entrar» y sin opción duplicada en el selector de estrategia.
  - `/track-record` (`track_record.html`): 3 pestañas (`Resumen histórico` sin botón de recálculo y con curva única `Bandas Macro` | `Metodología y sesgos` | `Seguimiento real` con calibración DEEP integrada, gráfico vs SPY y filtro temporal `Todo / 1 año / 6 meses / 90 días`; retirados «Cortes FAST guardados en BD» y vigilancia optimista). **Corregido el bug de filtros:** `Política aprobada` (`18,4 %`) cede el control al pulsar `≥ 80 / ≥ 85 / ≥ 90` o `E1 / E2 / E3`, actualizando KPIs, gráficos y tablas (`11,4 %` en `≥ 85`, `6,5 %` en `≥ 90` + `E1`).
  - `/settings`: 2 pestañas (`Tus ajustes` con tooltips `(i)` y restauración de copia | `Calidad de datos SEC`).

### D. Mantenimiento seguro de la base de datos local
- Copia de seguridad consistente (`sqlite3.backup`) creada antes de tocar la BD en el directorio temporal de sesión (`federales_pre_redesign_2026-12-07.db`).
- Re-renderizados los `bias_html` en español en `fast_run` (incluyendo etiquetas de dividendo y retorno al accionista).
- Marcados como `resolved` los eventos duplicados obsoletos `technical_entry_level_hit` de `DECK`.
- Ejecutado `sync_all_states()` (`1.222` estados sincronizados).

---

## 3. Verificación ejecutada

1. **Suite automatizada (`pytest`):**
   - Primera pasada completa (`py -m pytest -q`): `399 passed` (incluidos los 11 tests `local_data` de screening/scoring que no se han modificado) y `10 failed` (importación de macro `info_tip` desde `base.html`, señal `capex_annual_fallback` no catalogada, y aserciones de texto de pestañas movidas/Tramo 1 antiguo).
   - Añadido `tests/ui/test_redesign_contracts.py` (`7` pruebas nuevas en `tmp_path`: configuración `45d`/Codex `medium`, prorrateo de `capex` anual y rechazo `> 540d`, poda de cola huérfana y reintento de agente, `/api/heartbeat` y `/api/shutdown`, validación y restauración de copia en `/settings/restore`, guardas de Watchlist + bloqueo servidor `POST /portfolio/trade` + 2 etapas + `/deep/{id}` + `/technical?ticker=ANF`, y `/deep/{id}/diff`).
   - Pasada `-m "not local_data"`: `403 passed` (el 1 fallo de fixture en el nuevo test se corrigió) + pasada final `tests/ui/test_redesign_contracts.py tests/ui/test_ui.py tests/ui/test_logic_journey.py`: **`18 passed` en `10,23 s`** (incluye `test_real_local_data_screens_render_completely`). **Total verificado: `416` tests en verde (`0` fallos).**
2. **Auditoría en vivo en navegador (`http://127.0.0.1:8013`, servidor detenido al finalizar):**
   - `0` errores de consola JS y `0` peticiones fallidas (`HTTP >= 400`).
   - Comprobadas las 14 secciones en modo claro y modo oscuro (`/` en `462 ms` claro / `413 ms` oscuro), tooltips `(i)` sin recortes, logo cargado, controles interactivos de `/track-record` (`18,4 %` → `11,4 %` → `6,5 %` → `18,4 %`) y contraste en modo oscuro.
   - Nota de revisión en vivo: Mobbin MCP no estuvo disponible por requerir plan de pago; el diseño visual se aplicó con criterio editorial propio y guías web modernas.

---

## 4. Hallazgos fuera de alcance / pendientes para siguientes pasos

- **Reejecutar DEEP de `HRMY`:** opcional bajo demanda cuando el usuario quiera poblar los escenarios DCF de `HRMY` con el nuevo respaldo de capex anual (reutilizará lecturas cacheadas).
- **Rendimiento de FAST:** `src/pipeline.py` ya lee precios desde la caché local incremental `data/market_data/yahoo_daily_cache.parquet` (no hace 5.000 llamadas a Yahoo por corte); la lentitud aparece solo al actualizar el delta diario de mercado o descargar XBRL de supervivientes. No se altera el orden de higiene/scoring para preservar reproducibilidad frente a snapshots golden.
- **Empresas externas no estadounidenses / multidivisa:** registradas en el Backlog de `ROADMAP.md`.
- **Bloques pendientes en Roadmap:** Bloque B (comprobación multi-estrategia sin duplicados), Bloque 3 (auditoría técnica y prueba de estrés en BD de pruebas + modo sin LLM), Grupo 5 (calibración), Fase 7.3–7.4 y Fase 8 (GitHub y renombrado a `honey-money`).
