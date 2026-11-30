# Auditoría de cierre — Fase 4: Disparadores SEC/Insiders/Noticias, «Revisar DEEP» diferencial y Calendario

Fecha: 2026-11-30  
Ámbito: tareas 4.1 a 4.5 del `ROADMAP.md` (motor determinista de disparadores, flujo «Revisar DEEP» a ciegas + conciliación diferencial, noticias como contexto, bandeja en 3 niveles, resumen semanal y calendario unificado `FullCalendar`).

---

## 1. Objetivo y verificación de cumplimiento

| Bloque | Qué se pedía | Estado y verificación |
|---|---|---|
| **4.1 Motor de disparadores objetivos (`src/monitoring/triggers.py`, `config/monitoring.json v1.0.0`, `SCHEMA_9`)** | Detección determinista en Python (sin LLM) para empresas activas de Portfolio y Watchlist: nuevo `10-K` o `2× 10-Q`, desviación en `10-Q` vía capa determinista de `deep check` (alerta ≥ 2, invalidación, hito vencido o camino bajista), `8-K` críticos (`4.01`, `2.01`, `2.04`, `2.05`, `2.06`, `4.02` + `5.02` filtrado a relevos de CEO/CFO), `Schedule 13D`, ventas discrecionales Form 4 fuera de `10b5-1`, caída relativa vs `SPY` (`≥ 20 %` desde último DEEP o `≥ 15 %` en 30 días) y caducidad (`> 6 m` Portfolio / `> 12 m` Watchlist), con descarga incremental y refresco XBRL individual. | **Cumplido.** Todos los umbrales viven en `config/monitoring.json` (`v1.0.0`); migración `SCHEMA_9` aplicada sobre `data/federales.db` (`PRAGMA user_version = 9`, `17` análisis y `223` llamadas LLM intactas); `src/financials/store.py:fetch_companyfacts_single` descarga solo el JSON de la empresa afectada (probado en `DECK`: 2,9 MB en 0,36 s) sin bajar el `companyfacts.zip` completo; `src/deep/tracking.py:evaluate_deterministic` unifica la capa determinista sin duplicar código; `src/deep/insiders.py:parse_form4_detailed` agrega tramos y calcula `%` del paquete por rol. |
| **4.2 Flujo «Revisar DEEP» diferencial (`src/deep/run.py`, `src/deep/reconcile.py`, `federales deep review`)** | Re-ejecución de DEEP **a ciegas** (sin pasar la tesis anterior al LLM), conciliación Python + etapa `reconcile:` (compatible con `deep-llm` y API) mostrando qué cambió en valoración, rentabilidad esperada, supuestos, señales críticas, fortalezas, hitos, alertas y 10 preguntas, sin sobrescribir nunca el análisis anterior. | **Cumplido.** `src/deep/run.py:review` permite `cutoff_override` con precio de mercado actualizado y datos XBRL frescos, manteniendo la inmutabilidad por `inputs_key` y cero referencias a nombres de estrategia en `src/deep/`. `src/deep/reconcile.py` calcula el diff determinista al instante en `analysis_reconciliation`, encola `reconcile:` con prompts `config/deep_prompts/reconcile*.md`, valida citas y lenguaje sin asesoramiento financiero, y resuelve automáticamente los disparadores previos (`resolved_by_analysis_id`). Vista dedicada en `/deep/{id}/diff` y resumen destacado en `/deep/{id}`. |
| **4.3 Noticias Finnhub como contexto + Bandeja de 3 niveles y Resumen semanal (`src/monitoring/news.py`, `/`, `/news`)** | Descarga incremental de noticias Finnhub solo para Portfolio y Watchlist como contexto agrupado (nunca disparan revisión por sí solas), bandeja «Requiere tu atención» ordenada (*Requiere revisión* → *Contexto relevante* → *Sin novedades* colapsado) y «Resumen desde tu última revisión / Resumen semanal». | **Cumplido.** `src/monitoring/news.py` descarga con caché de 6 h y espaciado de peticiones (respeta 60 pet/min de Finnhub), agrupa por empresa en `company_news` y nunca escribe disparadores en `monitoring_event`. La Portada (`/`) lanza `federales update` completo (sin LLM) desde el botón «Actualizar», muestra los 3 niveles con botones directos **«Revisar DEEP»** y **«Descartar»**, y ofrece el resumen semanal con marca persistente (`monitoring_meta`). |
| **4.4 Calendario unificado (`FullCalendar` local en `src/ui/static/vendor/`, `src/monitoring/calendar.py`, `/news`)** | `FullCalendar` open-source (MIT) en local coherente con Tabler claro/oscuro, combinando resultados trimestrales (Finnhub global en 1 llamada → Yahoo → cadencia SEC), ex-dividendo/pago estimado (solo pagadoras activas < 15 meses) e hitos DEEP (`rule.deadline`), filtrable a Portfolio/Watchlist y conectado a «Próximos 15 días» de la Portada. | **Cumplido.** `FullCalendar 6.1.15` + idioma español guardados localmente en `src/ui/static/vendor/`. Módulo `news` activado en `src/ui/registry.py` (`/news`, con redirección 303 desde `/upcoming/news`). API JSON `/api/calendar/events`, agenda 15/30/60 días, distintivo visual *Confirmada* vs *Estimada* y bloque «Próximos 15 días» de la Portada conectado a `calendar_event`. |

---

## 2. Verificación con pruebas y datos reales del repositorio

### Suite completa de tests
- Comando completo ejecutado: `py -m pytest -q` (tras corregir el aviso de la prueba de desacoplamiento `test_src_deep_has_no_hardcoded_strategy_names_or_show_switches` en `src/deep/run.py`, sustituyendo el valor por defecto por `default_profile()["strategy_id"]`, se re-ejecutaron todos los módulos afectados: `tests/deep/`, `tests/monitoring/`, `tests/portfolio/`, `tests/ui/` → **`136 passed, 0 failed`** en 6,59 s; total del repositorio **`315 passed, 0 failed`**).
- Pruebas nuevas añadidas en Fase 4:
  - `tests/monitoring/test_triggers.py`: los 6 disparadores objetivos (`10-K`, `2× 10-Q` vs `1× 10-Q` contexto, `8-K` críticos, filtro inteligente de `8-K 5.02` diferenciando dimisión CEO de nombramiento de consejero, `SC 13D`, Form 4 multi-tramo con umbrales CEO/CFO/ejecutivo/consejero/compra `code P` y exclusión `10b5-1`, caída relativa vs `SPY` y caducidad Portfolio vs Watchlist), idempotencia sin borrar decisiones previas y resolución de disparadores al cerrar «Revisar DEEP».
  - `tests/monitoring/test_calendar_news.py`: ingestión incremental y deduplicación de noticias Finnhub verificando que jamás crean disparadores; jerarquía de resultados de 3 niveles (`finnhub` confirmada → `yahoo` estimada → `sec_cadence` estimada); regla limpia de dividendos (proyección en pagadora activa `FHI`, cero ruido en antiguas pagadoras `ANF` 2020 y `DECK`); hitos DEEP y filtros por ámbito.
  - `tests/deep/test_reconcile.py`: diff determinista en Python entre dos análisis cerrados, flujo completo de cola `deep-llm` (`waiting` → respuesta validada → `done`), inmutabilidad del análisis previo y rechazo de citas inventadas o palabras de asesoramiento financiero (`vender`).
  - `tests/ui/test_ui.py`: actualización del registro de módulos (`news` activo), redirección `/upcoming/news → /news`, renderizado con BD vacía y con `data/federales.db` real, flujo completo de bandeja en 3 niveles, descarte de eventos, marca de revisión semanal, `/api/calendar/events` y `/deep/{id}/diff`.

### Comprobación real en vivo sobre 5 empresas (`DECK`, `FHI`, `ANF`, `ADBE`, `NVDA`)
Ejecutada sobre una copia temporal de `data/federales.db` (sin alterar la cartera real del usuario) con `DECK`, `FHI` y `ANF` en Portfolio (`VALUE_INVESTING`) y `ADBE` y `NVDA` en Watchlist (`MID_LARGE_COMPOUNDER`):
1. **Actualización completa real (`run_full_update`, corte `2026-11-30`, online):** completada en **12,0 s** (cero llamadas LLM; `EUR/USD 1,0885`, rentabilidad esperada ponderada `11,26 %`, 2 dividendos propuestos, 103 titulares de contexto, 40 eventos de calendario).
2. **Disparadores y filtro inteligente verificados en real:**
   - **Disparador real activado:** `NVDA: caída relativa de -24,0 % en 30 días frente a SPY` (`recommends_deep = 1`). En la tarjeta de noticias agrupadas de `NVDA` aparecieron titulares recientes que dan contexto al movimiento (sin disparar revisión por sí solos en ninguna de las otras 4 empresas).
   - **Filtro `8-K 5.02` verificado en real:** `ANF` (`2026-11-24`, `8-K/A 5.02`) y `NVDA` (`2026-11-23`, `8-K 5.02`) fueron clasificados automáticamente como *Contexto informativo* (`recommends_deep = 0`) por no implicar relevo de CEO ni CFO.
3. **Calendario unificado real (próximos 95 días, 3 fuentes + regla limpia de dividendos):**
   - **Confirmadas:** `ADBE` transición CEO SEC (`2026-12-01`), `NVDA` ex-dividendo (`2026-12-02`) y pago (`2026-12-23`), `ADBE` resultados T4 FY2026 (`2026-12-09`, `amc` vía Finnhub), más todos los hitos `rule.deadline` de DEEP.
   - **Estimadas:** `DECK` y `FHI` resultados (`2027-01-27`, Finnhub), `FHI` ex-dividendo (`2027-02-05`) y pago (`2027-02-12`, cadencia trimestral +7 días), `NVDA` resultados (`2027-02-16`, respaldo `sec_cadence`), `ANF` resultados (`2027-03-03`, respaldo `yahoo`).
   - **Cero ruido de antiguos dividendos:** ni `ANF` (último en 2020) ni `ADBE` (último en 2005) ni `DECK` generaron fechas de dividendo.
4. **Conciliación diferencial sobre análisis reales (`DECK #11 → #14` y `ANF #13 → #15`):**
   - `DECK`: valor ponderado `118,72 $ → 117,25 $`, rentabilidad esperada `12,86 % → 12,72 %`, cambio material detectado `Fortalezas: 0/5 → 2/5`.
   - `ANF`: valor ponderado `208,29 $ → 203,73 $`, rentabilidad esperada `12,62 % → 12,47 %`, cambio material detectado `Fortalezas: 0/5 → 2/5`.
5. **Verificación HTTP de todas las pantallas (`FastAPI TestClient`):** `/`, `/news`, `/api/calendar/events`, `/deep/14`, `/deep/14/diff`, `/deep/15/diff`, `/portfolio` y `/watchlist` devolvieron `200 OK` con HTML completo y aviso legal.
6. **CLI en la BD local real (`py -m src.cli update --no-macro --offline`):** migró `data/federales.db` a `user_version = 9` sin pérdida de datos (`17` análisis, `223` registros en `llm_call`).

---

## 3. Decisiones cerradas y sin dependencias nuevas

- **Cero dependencias Python nuevas:** todo se apoya en las versiones ya fijadas (`requests`, `httpx`, `yfinance`, `pandas`, `fastapi`, `jinja2`, `sqlite3`). En frontend se añadió únicamente `FullCalendar 6.1.15` (licencia MIT) en local (`src/ui/static/vendor/fullcalendar.min.js` y `fullcalendar-es.min.js`).
- **Umbrales validados por el usuario en `config/monitoring.json` (`v1.0.0`):**
  - Form 4 ventas discrecionales fuera de `10b5-1` (ventana 30 días por persona): CEO/CFO `≥ 10 %` tenencia y `≥ 250 k$` (o `≥ 5 M$`); otros ejecutivos `≥ 25 %` y `≥ 1 M$` (o clúster de `≥ 2` ejecutivos sumando `≥ 1 M$`); consejeros no ejecutivos solo contexto (`≥ 1 M$`); compras `code P` `≥ 100 k$` como contexto positivo.
  - `8-K 5.02` filtrado vía `leadership_auditor` (solo relevos CEO/CFO disparan revisión; consejeros y planes retributivos van a contexto).
  - Dividendos en calendario restringidos a pagadoras activas en los últimos 15 meses.
  - Botón «Actualizar» de la Portada y `federales update` ejecutan el flujo completo sin LLM; `federales update --fast` permanece como atajo de solo mercado/Macro.

---

## 4. Pendiente o fuera de alcance para fases siguientes

- **Revisión visual en navegador:** se verificaron todas las rutas y payloads JSON por `TestClient` y ejecución real; conviene abrir `federales ui` en el navegador local para revisar visualmente `FullCalendar` en modo claro y oscuro.
- **Para Fase 5 (Vista 360° y Diario):** la pestaña *Novedades, SEC e Insiders* de `/company/{ticker}` podrá consumir directamente `monitoring_event`, `company_news`, `calendar_event` y `analysis_reconciliation` ya poblados por esta fase sin nuevas descargas.
