# Auditoría de cierre — Fase 5: Diario automático, Asistente de dinero nuevo y Vista 360° por empresa

Fecha: 2026-11-30  
Ámbito: tareas 5.1 a 5.4 del `ROADMAP.md` (Diario de inversión automático con foto congelada y post-venta vs S&P 500, Asistente de dinero nuevo honesto y determinista, Vista 360° unificada por empresa con parciales reutilizables y correcciones de coherencia entre Portfolio, DEEP y Técnico).

---

## 1. Objetivo y verificación de cumplimiento

| Bloque | Qué se pedía | Estado y verificación |
|---|---|---|
| **5.1 Diario de inversión automático (`SCHEMA_10`, `src/portfolio/journal.py`, `/journal`)** | Foto congelada automática de la tesis DEEP al comprar (análisis, tesis en una frase, valoración, rentabilidad esperada a precio de compra e hitos vigentes), motivo estructurado obligatorio al vender (6 etiquetas en `config/portfolio.json`), notas personales fechadas sin borrado físico, seguimiento de precios tras cerrar y evaluación post-venta a 6–12 meses frente al S&P 500 con lecciones 100 % deterministas por motivo y estrategia. | **Cumplido.** Migración `SCHEMA_10` en `src/db.py` aplicada sobre `data/federales.db` (`PRAGMA user_version = 10`, conservando intactos `17` análisis, `223` llamadas LLM, `115` lecturas y `4` planes técnicos). `record_trade()` congela automáticamente `journal_trade_snapshot` en cada compra (incluyendo empresas `Sin tesis DEEP` con `has_deep=0`), exige una de las 6 etiquetas de `config/portfolio.json` (`v1.1.0`) en cada venta desde la UI y `src/portfolio/update.py` mantiene la actualización de precios de posiciones cerradas durante `400` días para calcular la evolución real a 6 y 12 meses frente a `SPY`. |
| **5.2 Asistente de dinero nuevo (`src/portfolio/allocator.py`, `/allocate`)** | Entrada de importe en EUR o USD, bloque Macro explícito con reparto prudente `25/37,5/37,5 %` cuando `review_watchlist` está activo y aviso permanente de que **no se calcula un «% óptimo de liquidez»**, cruce determinista de Macro + Portfolio + Watchlist + DEEP + Técnico, ordenación estricta por rentabilidad anual esperada ajustada al precio de hoy, avisos de concentración individual/sectorial y correlación, encaje por tramos y manejo honesto de casos borde (cartera vacía, 1 sola estrategia activa, ninguna candidata bajo techo, empresa en varias estrategias). | **Cumplido.** Implementado en `src/portfolio/allocator.py` y pantalla `/allocate`. Reutiliza `recompute_live_technical_plan()` para recalcular al vuelo los tramos técnicos con el precio actual, el clima Macro vigente, el peso real en cartera y el peso objetivo elegido por el usuario. Muestra de forma transparente las empresas descartadas en «Por qué no entran hoy» con su motivo objetivo exacto (techo superado, revisión DEEP pendiente, posición llena, sin tesis DEEP o regla de una estrategia por posición). |
| **5.3 Vista 360° unificada por empresa (`/company/{ticker}`, parciales modulares y coherencia Técnico/DEEP)** | Ficha única por empresa con 5 pestañas internas (*Resumen y mi posición*, *DEEP — 10 preguntas*, *Técnico y plan de entrada*, *Novedades, SEC e Insiders*, *Diario e Hitos*), selector multi-estrategia `(CIK, estrategia)` destacando la estrategia asignada en cartera, convergencia de enlaces desde toda la app, modularización en `templates/partials/` sin duplicar HTML, peso objetivo configurable por empresa (mostrando peso en cartera y % respecto a objetivo) y corrección de fricciones entre `deep check` y `src/technical/`. | **Cumplido.** Parciales reutilizables creados en `src/ui/templates/partials/` (`deep_panel.html`, `deep_charts_js.html`, `technical_panel.html`, `technical_chart_js.html`, `company_news_panel.html`, `company_journal_panel.html`) compartidos por `company_360.html`, `deep_detail.html` y `technical.html` sin código duplicado. Corregidos: bug de `strategy_id` en `list_technical_plans()`, splits post-DEEP y fechas de `calendar_event` en `src/technical/bridge.py`, estado explícito **«A la espera de revisión DEEP»** cuando hay disparador activo en `monitoring_event`, permiso de promediar en alerta nivel 1 bajo modo cautela `25/37,5/37,5 %` (prohibiendo solo a partir de nivel ≥ 2), y separación clara entre peso real en cartera y llenado frente al peso objetivo editable por empresa. Menú lateral actualizado en `src/ui/registry.py` (`Dinero nuevo` y `Diario` activos; `/upcoming/journal → /journal` 303) más buscador rápido de ticker 360° en la barra superior. |

---

## 2. Verificación con pruebas y datos reales del repositorio

### Pruebas focalizadas de los módulos tocados (Fases 2–5)
- Comando: `py -m pytest tests/technical/ tests/portfolio/ tests/monitoring/ tests/ui/ -q`
- Resultado: **`30 passed, 0 failed`** (8,92 s).
- Pruebas nuevas añadidas en Fase 5:
  - `tests/portfolio/test_journal_allocator.py`: congelación inmutable de foto DEEP en compra (permanece intacta tras un nuevo DEEP posterior), soporte de empresas `Sin tesis DEEP`, notas personales y archivo sin borrado, validación obligatoria de los 6 motivos de salida en venta, evaluación post-venta a 6 y 12 meses frente al S&P 500 (caso `DECK` salida acertada y caso `ANF` salida prematura) con agregación determinista por motivo y por estrategia, y casos borde del Asistente de dinero nuevo (cartera vacía + entorno convulso `25/37,5/37,5 %`, empresa multi-estrategia `DECK`, regla de estrategia única al abrir posición, exclusión por disparador «A la espera de revisión DEEP» y peso objetivo personalizado del usuario).
  - `tests/technical/test_technical.py`: alerta nivel 1 en modo cautela permitiendo promediar (`allow_average_down=True`, 25 % inicial), alerta pura de precio (`alert_cause='precio'`) sin bloquear bajo techo, bloqueo explícito por disparador pendiente («A la espera de revisión DEEP»), y escalado de capacidad restante mediante `portfolio_weight / target_position_weight`.
  - `tests/ui/test_ui.py`: registro de 12 módulos (`allocate` y `journal` activos, solo `track-record` pendiente), redirección `/upcoming/journal → /journal`, flujo completo HTTP de compra → foto congelada → Vista 360° multi-estrategia → peso objetivo → nota fechada → rechazo de venta sin motivo → venta con motivo → `/journal` y `/allocate`, más verificación de las 7 nuevas rutas sobre `data/federales.db` real.

### Suite completa del repositorio
- Comando: `py -m pytest --ignore=tests/study/test_study.py -q`
- Resultado: **`310 passed`**, con **0 fallos** en ningún módulo de las Fases 0–5.
- **Hallazgo fuera de alcance detectado en el árbol de trabajo:** existen modificaciones previas sin confirmar ajenas a esta fase (`config/strategies/mid_large.json`, `src/study/variables.py`, `src/scoring/*`, pertenecientes a trabajo en curso de Fase 6) que provocan 3 errores no relacionados con la Fase 5 (`tests/study/test_study.py`, `tests/deep/test_fast_reader.py::test_reads_every_company_unchanged` y `tests/scoring/test_engine.py::test_every_score_parameter_has_an_effect[mid-large]`). Conforme a `AGENTS.md`, no se han tocado esos ficheros y se anotan aquí para la sesión correspondiente.

### Comprobación real extremo a extremo (sobre copia temporal de `data/federales.db`)
Ejecutada con los datos reales del repositorio (análisis DEEP cerrados, planes técnicos, series históricas de mercado y clima Macro `2026-11-28` con `review_watchlist = True`), sin modificar la cartera del usuario:
1. **Migración real de `data/federales.db`:** `PRAGMA user_version = 10`, conservando intactas todas las tablas previas (`17` análisis, `223` llamadas LLM, `115` lecturas, `2` revisiones, `4` planes técnicos).
2. **Foto congelada real en compra (`FHI` a `52,00 $`):** congeló automáticamente `analysis_id = 16`, valor ponderado `93,04 $`, rentabilidad anual esperada a precio de compra **`14,4 %`** y **`6`** hitos/reglas vigentes.
3. **Evaluación post-venta real frente al S&P 500 (`DECK` cerrada el `2026-02-02` a `118,00 $` por `Precio por encima de valor`):**
   - Rentabilidad realizada: **`+12,4 %` EUR**.
   - A +6 meses (`2026-08-03`, `99,50 $`): acción **`-15,7 %`** vs S&P 500 **`+9,5 %`** (exceso **`-25,2 %`**).
   - A hoy (`2026-11-30`, `84,34 $`): acción **`-28,5 %`** vs S&P 500 **`+6,5 %`** (exceso **`-35,0 %`**) → etiqueta determinista **`Salida acertada (6 m)`**.
4. **Simulación real de dinero nuevo (`2.500 €`, clima Macro `2026-11-28` tenso):**
   - Reparto prudente activo **`25 / 37,5 / 37,5 %`** y aviso explícito de que no se calcula un «% óptimo de liquidez».
   - Candidatas elegibles ordenadas estrictamente por rentabilidad anual esperada hoy: `ADBE` (`MID_LARGE_COMPOUNDER`, `13,6 %`), `DECK` (`MID_LARGE_COMPOUNDER`, `12,4 %`) y `DECK` (`VALUE_INVESTING`, `11,9 %`, *Tramo disponible hoy*).
   - Exclusiones transparentes: `FHI` (ya al `248 %` de su peso objetivo del `18,0 %`, con peso real `44,6 %`) y `ANF` (`190,02 $` por encima de su techo `186,99 $`, `+1,6 %`).
5. **Estado «A la espera de revisión DEEP» en `NVDA`:** al registrar un disparador `8-K 5.02`, la Vista 360° mostró inmediatamente el estado técnico **`A la espera de revisión DEEP`** y bloqueó entradas hasta completar «Revisar DEEP».
6. **Navegación HTTP completa (`TestClient`):** las **16 rutas** (`/`, `/portfolio`, `/watchlist`, `/allocate`, `/journal`, `/news`, `/deep`, `/technical`, y las 5 pestañas de `/company/{ticker}` en `DECK` multi-estrategia, `FHI` y `NVDA`) devolvieron **`200 OK`** con el aviso legal sin lenguaje de asesoramiento financiero.

---

## 3. Decisiones cerradas y sin dependencias nuevas

- **Cero dependencias nuevas:** todo el motor y la interfaz se apoyan en el stack ya fijado (`sqlite3`, `pandas`, `fastapi`, `jinja2`, `HTMX`, `Tabler`, `ECharts`, `Lightweight Charts`, `FullCalendar`).
- **Decisiones metodológicas validadas por el usuario y reflejadas en `config/portfolio.json` (`v1.1.0`) y `src/technical/`:**
  - Estado explícito **«A la espera de revisión DEEP»** cuando exista un disparador pendiente en `monitoring_event` (se limpia al cerrar la nueva revisión DEEP).
  - Prohibición de promediar a la baja a partir de alerta de tesis **≥ 2**; en alerta nivel 1 (aviso ámbar con tesis intacta) se permite entrar/promediar en modo cautela `25/37,5/37,5 %` avisando del estado.
  - Peso objetivo máximo por empresa **configurable por el usuario** (el `12 %` queda exclusivamente como recomendación orientativa por defecto), mostrando siempre **ambos datos**: peso real en cartera y porcentaje cubierto respecto al peso objetivo.
  - Seguimiento de mercado, novedades y diario habilitado también para empresas `Sin tesis DEEP`.
  - Asistente de dinero nuevo ordenado estrictamente por **rentabilidad anual esperada ajustada al precio actual**.
  - Evaluación post-venta en el Diario comparada frente al **S&P 500 (`SPY`)** en los mismos plazos (6 meses, 12 meses y hoy).

---

## 4. Pendiente o fuera de alcance

- **Revisión visual en navegador local (`py -m src.cli ui`):** completada en modo claro y modo oscuro sobre todas las pantallas principales (`/`, `/macro`, `/fast`, `/deep`, `/technical`, `/watchlist`, `/portfolio`, `/allocate`, `/journal`, `/news`, `/settings` y las 5 pestañas de `/company/DECK` y `/company/FHI`). Se corrigieron y reverificaron en vivo: espacio de no separación (`\u00a0`) en cifras monetarias y porcentajes, flujo de texto en cajas `.alert`, chevron único y altura uniforme en selectores `<select>`, alineación de la insignia `Fase 7` en la barra lateral, envoltura de pastillas KPI y fila única de pestañas en la Vista 360°, y posición superior de las etiquetas de referencia en los gráficos ECharts de DEEP.
- **Propuestas para la sesión central (`PROJECT_MEMORY.md` y `ROADMAP.md`, no editados en esta sesión):**
  1. Marcar la **Fase 5** (tareas `5.1` a `5.4`) como **CERRADA (2026-11-30)** referenciando `docs/audits/fase5_diario_360.md`.
  2. Registrar en `PROJECT_MEMORY.md` las decisiones cerradas de la Fase 5 (`SCHEMA_10`, `config/portfolio.json v1.1.0`, peso objetivo por empresa elegido por el usuario con `12 %` como referencia orientativa, estado «A la espera de revisión DEEP», ordenación por rentabilidad esperada en Dinero nuevo y post-venta frente al S&P 500).
  3. Tener en cuenta en la **Fase 6** que el árbol de trabajo ya contiene cambios sin confirmar en `config/strategies/mid_large.json`, `src/study/*` y `src/scoring/*` que requieren actualizar sus tests asociados (`tests/study/test_study.py`, `tests/deep/test_fast_reader.py` y sensibilidad de `mid-large`).
