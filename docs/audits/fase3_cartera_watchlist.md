# Auditoría de cierre — Fase 3: Puerta FAST→DEEP, Portfolio, Watchlist, Actualización rápida y Portada limpia

Fecha: 2026-11-29  
Ámbito: tareas 3.1 a 3.7 del `ROADMAP.md` (incluyendo 3.6 «Ajustes · Calidad de datos» pendiente de la Fase 1.5).

---

## 1. Objetivo y verificación de cumplimiento

| Bloque | Qué se pedía | Estado y verificación |
|---|---|---|
| **3.1 Puerta FAST → DEEP y clave `(CIK, estrategia)`** | `combined ≥ 90` automático (tope de seguridad 10), `80 ≤ combined < 90` elegible manualmente con contraste 10-K al vuelo, `< 80` bloqueada para DEEP nuevo (nunca bloqueada si está en Portfolio/Watchlist); eliminar `retention_rank`; resolver consultas y `technical_plan` por `(CIK, estrategia)`. | **Cumplido.** Configurado en `config/strategies/{value_investing,mid_large,small_cap}.json`, validado en `src/strategy.py`, aplicado en `src/scoring/selection.py`, `src/pipeline.py`, `src/deep/{fast_reader,run,tracking,invalidation}.py` y `src/technical/{bridge,engine}.py`. En el corte real `2026-11-22_value-investing` pasan automáticamente **2 empresas** (`DECK` 95,8 y `ADBE` 93,3), quedan **43 elegibles manualmente** (`80–90`, como `ANF` 89,7, `META` 88,9, `FHI` 88,8) y **1 retenida por cobertura incompleta** (`BKNG`). |
| **3.2 Esquema SQLite (`SCHEMA_8`)** | Tablas para Watchlist `(CIK, estrategia)`, Portfolio (1 única estrategia por posición), operaciones con formulario mínimo, splits, dividendos (propuestos/confirmados/descartados) e instantáneas diarias desde el día 1, sin borrado físico. | **Cumplido.** Migración `SCHEMA_8` en `src/db.py` aplicada sobre `data/federales.db` (`PRAGMA user_version = 8`) sin pérdida de datos: las 4 filas existentes de `technical_plan` (`ANF`, `DECK`, `FHI`, `NVDA`) rellenaron automáticamente su `strategy_id`, y `llm_call`, `reading`, `analysis`, `review` y `data_quality_run` permanecen intactas. |
| **3.3 Motor determinista y `federales update --fast`** | Descarga en lote de precios, splits, dividendos y EUR/USD sin dependencias nuevas ni LLM; rentabilidad real EUR/USD (empresa + dividendos + divisa), TWR vs S&P 500, MWR/TIR y rentabilidad anual esperada recalculada hoy desde los flujos DEEP. | **Cumplido.** `config/portfolio.json` (`v1.0.0`), `src/portfolio/{config,market,store,metrics,update}.py` y subcomando `federales update --fast`. Reutiliza directamente `src/deep/tracking.py:recalculate_return` (diferencia `0,00 %` frente al análisis guardado, con ajuste defensivo ante splits posteriores a DEEP). Ejecución real sobre los 5 tickers cerrados + `SPY` + `EUR/USD` completada en ~4 s (`EUR/USD 1,0943`). |
| **3.4 Pantallas Portfolio, Watchlist y riesgos** | Watchlist por `(CIK, estrategia)` con alertas de precio; Portfolio con formulario mínimo autorrellenado, dividendos en 1 clic (retención 15 % por defecto editable), posiciones `Sin tesis DEEP`, reparto vs bandas Macro, FF12/FF48, concentración (12 % / 15 % y 35 % sector), beta ponderada, alertas de correlación (0,70 / 0,85) y gráfico ECharts de Coste de Oportunidad. | **Cumplido.** Pantallas `/watchlist`, `/portfolio`, API `/api/portfolio/autofill`, botones de puerta y envío en `/fast` y navegación actualizada en `src/ui/registry.py`. |
| **3.5 Portada minimalista (`/`) y refresco HTMX** | 4 bloques limpios: botón principal «Actualizar» + franja fina de Macro en una línea, bandeja «Requiere tu atención», pulso compacto del Portfolio y bloque «Próximos 15 días», sin bloquear la interfaz. | **Cumplido.** `src/ui/templates/dashboard.html` y `partials/update_banner.html` + `GET /jobs/update-banner/{job_id}` con progreso inline y `HX-Refresh: true` al terminar. |
| **3.6 Ajustes · Calidad de datos (`/settings`)** | Informe de `federales health` por estrategia (categorías, regresiones, estado de revisión) y propuestas del LLM con botones para aceptar, ajustar antes de aceptar o rechazar, avisando de la subida de versión de `config/financial_data.json`. | **Cumplido.** `src/ui/templates/settings.html` + soporte de ajuste inline en `src/financials/health.py:decide(..., override=...)`. |

---

## 2. Verificación con pruebas y datos reales del repositorio

### Suite completa de tests
- Comando: `py -m pytest -q`
- Resultado: **`299 passed, 0 failed`** (4 min 49 s, incluyendo los tests de sensibilidad de cada parámetro de estrategia y los tests `local_data` sobre `data/federales.db`).
- Pruebas nuevas añadidas en esta fase:
  - `tests/portfolio/test_portfolio.py` (6 tests de casos conocidos): rechazo de empresas no estadounidenses (`ITX.MC`), Watchlist multi-estrategia y archivo sin borrado, descomposición exacta EUR/USD (ej. +20 % empresa con subida del EUR/USD de 1,00 a 1,20 → `0,00 €` total = `+166,67 €` empresa `−166,67 €` divisa), TWR inmune a aportaciones externas e incluyendo dividendos, XIRR exacto, split 4:1 + propuesta automática de dividendo con retención 15 % + ajuste post-split del techo DEEP, posición heredada `Sin tesis DEEP` excluida de la rentabilidad esperada media, beta ponderada, correlación roja `≥ 0,85`, alertas de concentración y `run_fast_update` offline con instantáneas día 1.
  - `tests/deep/test_db.py`: migración multi-estrategia de `technical_plan`, consultas por `(CIK, estrategia)` y validación de la puerta FAST→DEEP (contraste 10-K al vuelo en `80–90` y excepción obligatoria para Portfolio/Watchlist).
  - `tests/scoring/test_engine.py`: umbrales `auto_threshold`/`manual_threshold` y tope de seguridad `max_auto_companies` (el excedente queda elegible manualmente).
  - `tests/ui/test_ui.py`: renderizado en vacío y sobre `data/federales.db` real de `/`, `/fast`, `/watchlist`, `/portfolio`, `/settings`, API `/api/portfolio/autofill`, flujos completos de alta/archivo/compra y decisión de propuestas `health`.

### Comprobación real sobre los datos del repositorio (sin contaminar la cartera del usuario)
1. **Actualización rápida real (`py -m src.cli update --fast --no-macro`):** descargó y cacheó en `data/cache/portfolio/` los 5 tickers con DEEP cerrado (`ADBE`, `ANF`, `DECK`, `FHI`, `NVDA`), `SPY` y el histórico `EUR/USD` (Yahoo `EURUSD=X` + respaldo FRED `DEXUSEU`, último cierre `1,0943`).
2. **Simulación completa sobre una copia temporal de `data/federales.db`** (posiciones reales en `DECK`, `FHI`, `ANF` en `VALUE_INVESTING` y `NVDA` en `MID_LARGE_COMPOUNDER`, más `ADBE` y `DECK` en `MID_LARGE_COMPOUNDER` en Watchlist):
   - Descomposición EUR exacta: resultado total `+1.383,12 €` = `+1.095,48 €` efecto empresa + `0,00 €` dividendos pendientes + `+287,64 €` efecto divisa.
   - Rentabilidad esperada ponderada recalculada hoy con DEEP: **`10,93 %`** (`FHI 12,56 %`, `DECK Value 11,54 %`, `ANF 9,74 %`, `NVDA 9,39 %`; Watchlist: `ADBE 13,35 %`, `DECK Mid/Large 12,07 %` sin colisión).
   - Dividendos reales propuestos automáticamente al 15 % de retención: `FHI` (`0,38 $/acc.` el `2026-08-07` y `2026-11-06`, `9,69 $` netos cada uno) y `NVDA` (`0,25 $/acc.` el `2026-09-10`, `1,70 $` netos).
   - Beta ponderada real a 2 años frente a `SPY`: **`1,24`** (`FHI 0,65`, `DECK 1,22`, `ANF 1,33`, `NVDA 2,03`).
3. **Comprobación HTTP en vivo (`federales ui` en Uvicorn):** las 10 rutas (`/`, `/fast`, `/watchlist`, `/portfolio`, `/settings`, `/deep`, `/macro`, `/technical`, `/jobs` y `/api/portfolio/autofill?ticker=DECK`) devolvieron `200 OK` con HTML completo y aviso legal sin lenguaje de asesoramiento financiero.

---

## 3. Pendiente o sin verificar

- **Inspección visual automatizada en Chrome:** no se pudo abrir Chrome automáticamente porque el equipo no tenía habilitada la depuración remota (`chrome://inspect/#remote-debugging`). Todas las páginas se verificaron mediante respuestas HTTP en vivo de Uvicorn y `FastAPI TestClient`, pero conviene que el usuario abra `federales ui` en su navegador local para validar visualmente los gráficos ECharts y la distribución en su pantalla.
- **Re-ejecución de `federales score` sobre los cortes antiguos de `data/runs/`:** los cortes guardados antes de hoy (`2026-11-22_*`) se siguen leyendo sin problemas (la UI y `FastRun` aplican la puerta `90 / 80–90 / tope 10` al vuelo sobre las puntuaciones ya guardadas); la próxima vez que se lance `federales score` o `federales run`, escribirá directamente la nueva columna `gate` y la lista `manual_eligible` con versión `v2.2.0` (`value_investing`) / `v3.2.0` (`mid_large`, `small_cap`).

---

## 4. Decisiones validadas y sin dependencias nuevas

- **Cero dependencias nuevas:** todo funciona sobre las versiones ya fijadas (`yfinance==1.7.0`, `httpx`, `pandas`, `numpy`, `fastapi`, `jinja2`, `sqlite3`, y librerías locales en `src/ui/static/vendor/`).
- **Decisiones metodológicas cerradas por el usuario y aplicadas en configuración:**
  - `config/strategies/*.json`: `auto_threshold = 90`, `manual_threshold = 80`, `max_auto_companies = 10`, `retention_rank` eliminado, contraste 10-K al vuelo al enviar una `80–90` a DEEP.
  - `config/portfolio.json` (`v1.0.0`): retención de dividendos por defecto `15 %`, concentración individual `12 %` (ámbar) / `15 %` (rojo), sector FF12 `35 %`, desvío orientativo Macro `±10 pts`, correlación semanal `0,70` (ámbar) / `0,85` (rojo), eje X del Coste de Oportunidad = Calidad FAST (`0–100`).

---

## 5. Propuestas para la sesión central (`PROJECT_MEMORY.md` y `ROADMAP.md`)

*(No editados en esta sesión, conforme a `AGENTS.md`.)*

1. **En `ROADMAP.md`:** marcar la **Fase 3** (tareas `3.1` a `3.7`) como **CERRADA (2026-11-29)** referenciando `docs/audits/fase3_cartera_watchlist.md` (`299` tests en verde).
2. **En `PROJECT_MEMORY.md`:**
   - Actualizar la sección 6 («Estado actual») indicando el cierre de la Fase 3 (`SCHEMA_8`, `config/portfolio.json v1.0.0`, `value_investing v2.2.0`, `src/portfolio/`, `federales update --fast`, pantallas `/`, `/fast`, `/watchlist`, `/portfolio`, `/settings`).
   - Registrar en la sección 7 («Registro de decisiones») los parámetros cerrados en esta fase: tope de seguridad `max_auto_companies = 10`, eliminación de `retention_rank`, contraste 10-K al vuelo para `80–90`, umbrales de concentración (`12/15 %` empresa, `35 %` sector FF12), correlación (`0,70/0,85`), retención por defecto de dividendos `15 %` (editable), eje X Calidad FAST en Coste de Oportunidad y edición/ajuste previo al aceptar propuestas de `federales health` en `/settings`.
3. **Observaciones fuera de alcance para futuras fases:**
   - En la Fase 4, conectar `federales update` (modo completo) con los disparadores SEC/Insiders y el calendario `FullCalendar` sobre el bloque «Próximos 15 días» ya preparado en `/`.
   - En la Fase 5, ampliar el botón de anulación/cierre de posición en `/portfolio` para conectar directamente con el Diario de inversión (foto congelada al comprar y motivos estructurados al vender).
