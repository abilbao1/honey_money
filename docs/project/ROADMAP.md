# Roadmap

Lista de tareas en orden de prioridad.
Las fases se ejecutan en orden; dentro de cada fase, las tareas también, salvo que se indique lo contrario.
Cada fase termina con una **auditoría de cierre** (ver `AGENTS.md`).

Estados: `[ ]` pendiente · `[~]` en curso · `[x]` hecha

---

## Fase 0 — Limpieza y auditoría de lo existente  ✔ CERRADA (2026-11-20)

Detalle: `docs/audits/fase0.md`. Resultado: de 1.139 a 113 ficheros versionados; `src` de 62.700 a 24.700 líneas; scripts eliminados; un único comando `federales`; mismos resultados que la ejecución de referencia a 2026-10-08.

## Fase 0.5 — Cierre de FAST: rápido, actualizable y desacoplado  ✔ CERRADA (2026-11-20)

Detalle: `docs/audits/fase0_5.md`. Resultado: `federales run` descarga los datos de hoy y ejecuta el embudo; `--offline --cutoff` reproduce el pasado. Ejecución completa en 1–1,5 min y con caché en 30–40 s; test «incremental = completa»; toda la estrategia en `config/`.

## Fase 0.6 — Recalibración del Company Score  ✔ CERRADA (2026-11-21)

Detalle: `docs/audits/fase0_6.md`. Ponderación por antigüedad (Opción C), curvas continuas, empresas sin deuda declarada como caja neta, ROIC validado y emisores extranjeros excluidos con motivo explícito.

## Fase 0.7 — Diagnóstico integral de FAST  ✔ CERRADA (2026-11-21)

Detalle: `docs/audits/fase0_7.md`. 31 hallazgos sobre deuda, antigüedad, ROIC, beneficio bruto y varias clases de acciones. Decisiones D1a–D1f y D5 aprobadas.

## Fase 0.8 — Datos fiables  ✔ CERRADA (2026-11-22)

Detalle: `docs/audits/fase0_8.md`. Una sola extracción (`src/financials`) y catálogo común de métricas con fecha y motivo de ausencia; etiquetas en `config/financial_data.json` sin edgartools; deuda sin dobles conteos; controles de plausibilidad y contraste con el 10-K.

## Fase 0.9 — Método nuevo por estrategia  ✔ CERRADA (2026-11-23)

Detalle: `docs/audits/fase0_9.md` y `docs/scoring/metodo_por_estrategia.md`. Un solo motor FAST gobernado íntegramente por `config/strategies/*.json` (higiene, mandato, calidad por pilares con penalizaciones multiplicativas, valoración y selección combinada con contraste 10-K).

## Fase 1 — DEEP, base de datos local y estrategia `value_investing`  ✔ CERRADA (2026-11-28)

Detalle: `docs/audits/value_investing.md` (auditoría de cierre) y `docs/strategies/value_investing.md` (guía de implementación y plantilla para nuevas estrategias).

- [x] 1.1 Diseño (`docs/deep/diseno.md`), base de datos SQLite local (`src/db.py`, `data/federales.db`) y primera vertical de punta a punta (`ADBE`).
- [x] 1.2–1.5e Evolución del motor DEEP (rondas 1 a 6): diez preguntas antes de invertir, segmentos XBRL, Form 4, 13D, noticias Finnhub, tasas base del universo, BPA/PER, sensibilidad, coherencia del DCF, balance en el bajista, ficha con marcadores verificados, HTML + índice desde SQLite, skill única en `.agents/skills/deep-llm/SKILL.md`.
- [x] 1.5f Ronda 7: escenarios con año 1 y vida media de frenada, prueba de olfato, DCF inverso sostenido en contracciones y arreglos de extracción (EX-99.1, vencimientos XBRL, relevos, recompras, validadores).
- [x] 1.5g **Estrategia `value_investing` en FAST (`v2.0.0`):** mandato por caja de mantenimiento − SBC (TTM > 0 y ≥ 80 % de los últimos 5 años), crecimiento (12 %) con ventas totales + FCF por acción, valoración limpia (+50 % I+D reconocido como inversión, −SBC, beneficio operativo normalizado a 5 años, valor sin crecimiento al 9 %), penalizaciones de reparto con deuda e infrainversión `(Capex + I+D) / D&A`, curvas desaturadas e informe de sesgos.
- [x] 1.6 **Desacoplamiento completo de DEEP (`VALUE_INVESTING 1.3.0`):** perfiles por estrategia en `config/deep_strategies/*.json` y prompts en `config/deep_prompts/`; lista de peligro por niveles de gravedad (6 críticas de caja de mantenimiento/deuda/ROIC/margen bruto + 9 avisos), 5 fortalezas calibradas, 3 focos cualitativos, triangulación ciega de crecimiento por 3 vías (abajo arriba con cobertura ≥ 85 %, curva S del sector cotizado SEC, análogos históricos FF48) con crecimiento terminal graduado, bloque de inversión/ROIIC y doble DCF inverso en picos de capex, ficha narrativa de 1 página (verificada en `DECK`, `ANF`, `FHI` y casos de control `META`, `V`, `VFC`, `INTC`), y seguimiento en dos capas (`federales deep check`).
- [x] 1.7 **Auditoría de cierre, depuración y optimización:** `docs/audits/value_investing.md`, guía `docs/strategies/value_investing.md`, eliminación de métricas/código sustituido y caché en memoria para universo/mercado/panel SEC en DEEP (`246` tests en verde).

---

## Fase 1.5 — Recuperación de empresas perdidas en higiene y calidad de datos  ✔ CERRADA (2026-11-29)

Detalle: `docs/audits/higiene_datos.md`. Resultado (corte 2026-11-22): sin dato (`DATA_QUALITY`) de `337 → 31` en `value_investing`, `297 → 49` en `small` y `388 → 158` en `mid_large`; supervivientes de `value_investing` de `546 → 636`. Selecciones aprobadas por el usuario (`value_investing`: sale `V`, entra `EXEL`; `small`: entran `TWFG`, `GEL`).

- [x] 1.5.1 **Etiquetas XBRL y capex:** etiqueta por periodo, etiquetas propias por patrón (`custom_patterns`, sumadas si la empresa parte el concepto en líneas), doce meses con el acumulado del año si falta un 10-Q, amortización como respaldo prudente del capex (marcada), ingresos de eléctricas y de brokers; `federales fetch xbrl` lee el XBRL de los propios informes (etiquetas propias, portada por clases, 10-Q que no llegan a companyfacts) y la ejecución en línea lo hace sola.
- [x] 1.5.2 **Capitalización multiclase e higiene:** suma de las clases de la portada (las que no cotizan, al precio de la cotizada, 1:1), perfiles nuevos `FUND` (fondos, trusts, BDC), `NO_COMMON` (sin acción ordinaria cotizada) y REIT/SPAC detectados por sus datos, brokers con balance bancario como banco y corredores de seguros que no suscriben dentro (`config/sectors.json 3.2.0`); beneficio operativo calculado (líneas con reestructuración o hacia atrás desde el beneficio antes de impuestos) y crecimiento con 2–3 ejercicios si la historia es corta (`value_investing 2.1.0`).
- [x] 1.5.3 **Documentación de integridad completa** (498 supervivientes que no la tenían; 100 % con evidencia) y contraste 10-K de los seleccionados (`META`, `UTHR`, `V` coinciden). Regla de quiebra corregida: un 8-K indexado con el apartado 1.03 solo bloquea si su texto lo contiene (falso positivo de `GVA`).
- [x] 1.5.4 **Impacto en la selección y auditoría de cierre** (`docs/audits/higiene_datos.md`, `291` tests): datos calculados solo tras buscarlos en los informes, controles de coherencia de cada valor calculado (`calculated_checks`) y tests de precisión de cada método con empresas reales; mantenimiento de la extracción (`federales health`): registro de empresas sin dato por ejecución, regresiones frente a la anterior y revisión con LLM al pasar un umbral, con propuestas pendientes de aceptar o rechazar (sin modelo, la revisión se omite).

---

## Fase 2 — Contexto macro/mercado (`src/macro/`) e integración de análisis técnico (`src/technical/`)  ✔ CERRADA (2026-11-28)

Detalle: `docs/audits/fase2_macro_tecnico.md`.

- [x] 2.0 **Módulo de contexto macro y de mercado (`src/macro/`, `federales macro [--explain]`):** 5 variables diarias sin retardo (bono 10Y y tipo real 10Y, diferenciales *High Yield* y *BBB* con alerta temprana por salto mensual o trimestral ≥ 1,0 pt, curva `10Y − 2Y` informativa, `VIX`/`VIX3M` y tendencia/caída de `SPY`) + comparativa interna entre estrategias propias de FAST/DEEP. Orientación suave para dinero nuevo, aviso táctico de revisión de *watchlist*, contexto ligero para DEEP, contrato limpio para `src/technical/` y capa opcional `--explain` (titulares generales de Finnhub en 1 petición + explicación en español llano y señales de cambio vía skill `deep-llm` con marcadores `{M:...}` verificados).
- [x] 2.1 **Motor técnico corregido y sin dependencias nuevas (`src/technical/`, `config/technical.json`):** beta y correlación semanales reales frente a `SPY`, las 6 secciones antes vacías rellenas (`trend`, `momentum`, `volatility`, `volume`, `gap_risk`, `relative_strength`), bug de ventana de cruces en `regime` corregido, expansión de volatilidad e interacciones de zonas reales, y sustitución de `ta`/`twelvedata`/`pandas-market-calendars` por código propio sobre dependencias ya fijadas.
- [x] 2.2 **Integración con DEEP, macro y SQLite (`federales technical`):** lectura automática de escenarios, reglas, fechas y `deep check` desde `data/federales.db` (Opción A: `maximum_acceptable_price = min(base.value_low, weighted_value)`, `attractive_price_range = [bear.value_mid, weighted_value × 0,80]`), lectura del contrato de `src/macro/`, descarga OHLCV Twelve Data + respaldo Yahoo en `data/cache/technical/` y persistencia en tabla `technical_plan` (`SCHEMA_6`).
- [x] 2.3 **Reglas de posición y capa `--explain`:** techo estricto de valoración, bloqueo de entrada y promediación con alerta fundamental ≥ 2, piramidación solo con las 3 compuertas (tesis `reforzada` + confirmación técnica + bajo techo), reparto `40/30/30 %` bajando a `25/37,5/37,5 %` en entorno convulso (`review_watchlist`/alta volatilidad) y explicación opcional `--explain` por skill `deep-llm` con marcadores `{T:...}`.
- [x] 2.4 **Auditoría de cierre:** `docs/audits/fase2_macro_tecnico.md` (`255` tests en verde; verificado en real sobre `ANF`, `DECK`, `FHI` y `NVDA`).

---

## Fase 3 — Puerta FAST→DEEP, Portfolio, Watchlist, Actualización rápida y Portada limpia  ✔ CERRADA (2026-11-30)

Detalle: `docs/audits/fase3_cartera_watchlist.md` (`SCHEMA_8`, `config/portfolio.json v1.0.0`, `value_investing v2.2.0`, `299` tests en verde).

- [x] 3.1 **Puerta FAST → DEEP (`config/strategies/*.json` + UI FAST):** `combined ≥ 90` automático (tope de seguridad `10`, sin `retention_rank`), `80 ≤ combined < 90` elegible manualmente con contraste 10-K al vuelo y `< 80` bloqueada para DEEP nuevo (nunca bloquea Portfolio/Watchlist); clave `(CIK, estrategia)` consolidada en `technical_plan`, DEEP y UI.
- [x] 3.2 **Esquema SQLite de seguimiento (`SCHEMA_8`, `data/federales.db`):** tablas de Watchlist `(CIK, estrategia)`, Portfolio (1 estrategia por posición, formulario mínimo con autorrelleno de estrategia/`EUR-USD`/comisión), splits, dividendos (propuestos al `15 %` editable / confirmados en 1 clic / manuales), instantáneas diarias desde el día 1 y archivado sin borrado.
- [x] 3.3 **Motor de actualización rápida (`src/portfolio/`, `federales update --fast`, sin LLM):** descarga en lote de precios/splits/dividendos (`yfinance` sin ajustar por dividendos) + `EUR/USD` (Yahoo + respaldo FRED `DEXUSEU`), rentabilidad EUR/USD desglosada (empresa + dividendos + divisa), TWR vs S&P 500, MWR/TIR y rentabilidad anual esperada recalculada hoy con DEEP (con ajuste post-split).
- [x] 3.4 **Pantallas Portfolio (`/portfolio`) y Watchlist (`/watchlist`) + Riesgos:** reparto por estrategia vs bandas Macro (`±10 pts`), sectores FF12 (`≥ 35 %`) y FF48, concentración individual (`12 / 15 %`), beta ponderada vs `SPY`, alertas de alta correlación (`0,70 / 0,85`) y gráfico ECharts de Coste de Oportunidad (Portfolio + Watchlist).
- [x] 3.5 **Rediseño de la Portada (`/`):** 4 bloques limpios (botón principal «Actualizar» con refresco HTMX + franja fina de Macro en 1 línea, bandeja «Requiere tu atención», pulso compacto del Portfolio y próximos 15 días).
- [x] 3.6 **Ajustes · Calidad de datos (`/settings`):** informe de `federales health` por estrategia y propuestas del LLM pendientes con edición inline para aceptar, ajustar antes de aceptar o rechazar (avisando de la subida de versión de `config/financial_data.json`).
- [x] 3.7 **Auditoría de cierre** (`docs/audits/fase3_cartera_watchlist.md`).

---

## Fase 4 — Disparadores SEC/Insiders/Noticias, «Revisar DEEP» diferencial y Calendario  ✔ CERRADA (2026-11-30)

Detalle: `docs/audits/fase4_actualizar_calendario.md` (`SCHEMA_9`, `config/monitoring.json v1.0.0`, `src/monitoring/`, `src/deep/reconcile.py`, `FullCalendar 6.1.15` local, `315` tests en verde).

- [x] 4.1 **Motor de disparadores objetivos (`federales update`, determinista en Python):** detección incremental en SEC EDGAR (con descarga XBRL individual cuando entra un 10-K/10-Q nuevo) de nuevos `10-K` / `2× 10-Q`, desviación en `10-Q` (capa determinista de `deep check`: alerta ≥ 2, invalidación, hito vencido o camino bajista), `8-K` críticos (`4.01`, `2.01`, `2.04`, `2.05`, `2.06`, `4.02` + `5.02` filtrado a relevos de CEO/CFO vía `leadership_auditor`), `13D`, ventas discrecionales relevantes de insiders (`Form 4` fuera de `10b5-1` con umbrales por rol y compras `code P` como contexto positivo), caída relativa fuerte frente a `SPY` (`≥ 20 %` desde último DEEP o `≥ 15 %` en 30 días) y caducidad (`> 6 meses` en Portfolio / `12` en Watchlist). Umbrales en `config/monitoring.json` (`v1.0.0`).
- [x] 4.2 **Flujo «Revisar DEEP» diferencial (`federales deep review` + `/deep/{id}/diff`):** ejecución a ciegas de DEEP con `cutoff` actualizado y datos XBRL frescos + conciliación Python inmediata y etapa `reconcile:` (compatible con `deep-llm` y API) mostrando diferencias en valoración, supuestos, peligros, fortalezas, hitos y 10 preguntas sin sobrescribir análisis previos.
- [x] 4.3 **Noticias como contexto + Bandeja de novedades y Resumen semanal:** descarga incremental y agrupación por empresa de noticias Finnhub para Portfolio/Watchlist como contexto (nunca disparan revisión por sí solas), bandeja «Requiere tu atención» en 3 niveles en la Portada (`/`) con botón «Actualizar» completo y marca de «Resumen desde tu última revisión / Resumen semanal».
- [x] 4.4 **Calendario unificado (`FullCalendar 6.1.15` local en `/news`):** vista mensual + agenda 15/30/60 días con resultados trimestrales (Finnhub global en 1 llamada → Yahoo → cadencia SEC, etiquetados *Confirmada* vs *Estimada*), ex-dividendo y pago estimado solo para pagadoras activas (< 15 meses) e hitos DEEP (`rule.deadline`), conectado al bloque «Próximos 15 días» de la Portada.
- [x] 4.5 **Auditoría de cierre** (`docs/audits/fase4_actualizar_calendario.md`).

---

## Fase 5 — Diario automático, Asistente de dinero nuevo y Vista 360° por empresa  ✔ CERRADA (2026-12-04)

Detalle: `docs/audits/fase5_diario_360.md` (`SCHEMA_10`, `config/portfolio.json v1.1.0`, `src/portfolio/journal.py`, `src/portfolio/allocator.py`, parciales modulares en `src/ui/templates/partials/`, revisión visual en navegador modo claro/oscuro, commit `d8cd472`).

- [x] 5.1 **Diario de inversión automático (`/journal`, `SCHEMA_10`):** congelación automática de la foto DEEP al registrar una compra (análisis, tesis, valoración, rentabilidad esperada a precio de entrada e hitos vigentes; soporte también para empresas `Sin tesis DEEP`), motivo estructurado obligatorio al vender (`tesis debilitada/rota`, `precio por encima de valor`, `mejor alternativa`, `rebalanceo por peso`, `error de análisis`, `liquidez`), notas personales fechadas sin borrado, actualización de precios de cerradas durante `400` días y evaluación post-venta a 6 y 12 meses frente al S&P 500 (`SPY`) con lecciones 100 % deterministas por motivo y estrategia.
- [x] 5.2 **Asistente de dinero nuevo (`/allocate`, `src/portfolio/allocator.py`):** importe en EUR o USD, bloque Macro explícito con reparto prudente `25/37,5/37,5 %` cuando `review_watchlist` está activo y aviso permanente de que **no se calcula un «% óptimo de liquidez»**, cruce determinista de Macro + Portfolio + Watchlist + DEEP + Técnico, ordenación estricta por rentabilidad anual esperada ajustada al precio de hoy, avisos de concentración/sector/correlación, encaje por tramos y bloque transparente «Por qué no entran hoy».
- [x] 5.3 **Vista 360° por empresa (`/company/{ticker}`, parciales reutilizables y coherencia Técnico/DEEP):** ficha consolidada con 5 pestañas internas (*Resumen y mi posición*, *DEEP — 10 preguntas*, *Técnico y plan de entrada*, *Novedades, SEC e Insiders*, *Diario e Hitos*), selector multi-estrategia `(CIK, estrategia)`, buscador rápido en barra superior, peso objetivo editable por empresa mostrando peso real en cartera y % cubierto respecto al objetivo (`12 %` solo orientativo), estado explícito **«A la espera de revisión DEEP»** ante disparadores pendientes, y permiso de entrada/promediación en alerta nivel 1 bajo modo cautela (prohibido desde alerta ≥ 2).
- [x] 5.4 **Auditoría de cierre y revisión visual** (`docs/audits/fase5_diario_360.md`, revisión en navegador `py -m src.cli ui` en modo claro y oscuro, `30` pruebas focalizadas en verde).

---

## Fase 6 — Nuevas estrategias (`mid_large_compounder` / `growth` y `small_cap`) y probabilidades  ✔ CERRADA (2026-12-05)

Detalle: `docs/audits/fase6_estrategias.md`. Usar `docs/strategies/value_investing.md` como plantilla metodológica y técnica. Incluye validación histórica y comparativa frente al S&P 500 durante el diseño de cada estrategia.

- [x] 6.0 **Estrategia `mid_large_compounder` (compounders)** — detalle en `docs/strategies/mid_large_compounder.md`:
  - [x] Estudio histórico reproducible antes del diseño (`federales study growth-persistence`, `config/studies/growth_persistence.json`): panel point-in-time de `companyfacts.zip` con empresas desaparecidas, 15 cohortes 2011–2025, etiquetas validadas con precios (compounders +6,4 % anual frente al SPY a 5 años), variables, carteras simuladas y prueba con el motor real (`--backtest`).
  - [x] FAST `MID_LARGE_COMPOUNDER 4.1.0`: mandato de ventas por acción ≥ 8 % (sin exigir beneficio), 4 pilares al 25 % (rentabilidad del capital, ventaja, calidad del crecimiento, balance) con curvas calibradas por percentiles históricos, valoración 60 % caja del accionista / VE + 40 % rentabilidad implícita mecánica, exponente 0,85, calidad mínima 60 y puerta calibrada `80/75`.
  - [x] DEEP `2.2.0` (tasa 10 %): «el motor que se gasta», 10 preguntas propias, 7 señales críticas (sin `red_requires` en caída de margen bruto), 5 fortalezas recalibradas empíricamente, `structural_fragilities` (concentración de producto/patentes, moda/outlets, educación/regulación, MLM y picos puntuales), escenarios con recuperación y extremos plausibles; validada en 13 casos de control, `META 2022`, `ZM 2021` y corte vivo `DECK #19`. (Ejecución DEEP bajo demanda; no se rehacen en bloque fichas antiguas.)
  - [x] Correcciones comunes: desdoblamientos sin etiqueta en la extracción (`config/financial_data.json` v8), `capital.signals`, importación en `src/deep/run.py`, cabecera de fichas en seguimiento, skill `deep-llm` genérica en la pregunta del frenazo.
- [x] 6.0b **Recuperación de escenarios y fortalezas en `value_investing` (`DEEP 1.5.0`):** activada `scenarios.recovery` (año 1 atípico y vuelta a otro ritmo desde el año 2, con bajista y alcista como extremos conservadores) y recalibración empírica de fortalezas, verificada en corte vivo `FHI #18`.
- [x] 6.0c **Desdoblamientos de acciones: arreglo definitivo** (`docs/financials/desdoblamientos.md`, `e3b2900`): registro único (`federales fetch splits` → `data/corporate_actions/splits.json`, Yahoo + XBRL + reexpresiones SEC), corte de periodos previos a la IPO, retirada de `src/screening/split_normalizer.py` (`config/financial_data.json` v9), ajuste de splits entre cohortes en `src/study/panel.py` y reconstrucción de paneles y backtests (`mid_large 4.0.0` +8,0 % vs `SPY`, `value_investing 2.2.0` +9,5 % vs `SPY`). `src/technical/bridge.py` actualizado a `splits_for_cik` en el cierre de la Fase 5 (`d8cd472`).
- [x] 6.1 **Estrategia `small_cap` (asimetría)** — detalle en `docs/strategies/small_cap_asymmetry.md`:
  - [x] Estudio histórico reproducible (`federales study small-cap-asymmetry`, `config/studies/small_cap_asymmetry.json`): 14 cohortes 2012–2025, `50–4.400 M$` (incluye micro caps), 20.491 obs. con desaparecidas, benchmark secundario `IWM`.
  - [x] FAST `SMALL_CAP_ASYMMETRY 4.2.0`: abierto a prerrentables (`revenue ≥ 5 M$`, crec. `≥ 12 %`, dilución `≤ 6 %`, margen op. `≥ −20 %` o caja mant. `≥ −15 %`), exclusión de REITs (`6500/6510/6512/6513/6519/6552`, `RMR`), `hygiene.exclude_sic_when` (`SIC 2834/2835/2836`), filtro anti-picos `revenue_growth_spike_ratio ≤ 2,5`, 4 pilares (100 % I+D reconocido y −SBC, curvas con techo en inflexión, `asset_turnover`), valoración `Q^0,75 × V^0,25` y puerta calibrada `80/75`.
  - [x] DEEP `2.2.0` (`config/deep_strategies/small_cap.json`): tasa **11 %**, peligro «crecimiento frágil», 10 preguntas propias, métricas protagonistas `weighted_return` + `asymmetry`, lista crítica/avisos, 5 fortalezas recalibradas empíricamente, DCF inverso genérico por margen año 5 implícito (`reverse_dcf_implied_margin`, activo hasta margen inicial `≤ 5 %`); verificado en 8 casos de control históricos y corte vivo `ACAD #20`.
  - [ ] Pendiente (puntual / bajo demanda): ejecutar análisis DEEP completos con LLM (`deep-llm`) sobre 2 casos de control o candidatas adicionales si se desea.
- [x] 6.1b **Actualización de `src/macro/` (`config/macro.json v2.0.0`) para las tres estrategias:** añadidos bono 2 años (`DGS2`), dirección de crédito `HY` + tramo débil `CCC OAS` (`BAMLH0A3HYC`) + `NFCI` semanal, índices `QQQ` e `IWM` (`SMA200`, caída 52s y `IWM/SPY` 3m) y termómetro interno FAST/DEEP integrado en `suggest_allocation()` (con tasas exigidas `9 % / 10 % / 11 %`). Eliminada la penalización por tipos reales altos sobre `MID_LARGE_COMPOUNDER` (sustituida por velocidad de subida de tipos `2A/10A/real`, correcciones de `QQQ ≤ −15 %` y valoración interna); corregidos el truncamiento a 3 años en CSVs FRED (fusión incremental + aviso `3a*`), las etiquetas obsoletas y el desempate por versión semántica en `internal_strategies()`.
- [x] 6.2 **Probabilidades de los escenarios por empresa (Opción A, `config/deep.json v3.4.0`):** cálculo determinista en Python (`src/deep/numbers.py`) desde `25/50/25` con desplazamiento acotado (`bajista 15–45 %`, `alcista 10–35 %`, `normal ≥ 20 %`) según alertas críticas, estabilidad del margen operativo a 5 años, historial frente a guía y fortalezas; persistido en SQLite (`scenario.probability` y `probability_basis`), usado en recálculos de rentabilidad (`tracking.py`, Portfolio/Watchlist/Diario) y visible en fichas (`report.py`).
- [x] 6.3 **Auditoría de cierre** (`docs/audits/fase6_estrategias.md`, suite completa en verde y corrección de hallazgos detectados en las pruebas reales de DEEP).
- [x] 6.4 **Descarga incremental de precios de mercado (`src/fetch/market_data.py`, `--refresh`):** caché local `yahoo_daily_cache.parquet` (`~24 MB`, 4 años) con verificación rápida vía `SPY`, atajo opcional **Massive** (`MASSIVE_API_KEY` en `.env`, cierre agrupado de todo EE. UU. en 1 petición/sesión + splits + guarda de salto ≥ 35 % con verificación Yahoo, `75 s` totales para 4 días y 6.121 símbolos) y respaldo incremental de Yahoo con solape de 5 días y refresco automático ante splits o revisiones (`> 1 %`).

---

## Fase 6.5 — Auditoría Final y cierre de la lógica  *(en curso)*

Objetivo: cerrar toda la lógica de Python y de la base de datos antes del pulido final de la app. Los bloques se hacen en este orden.

- [x] **Bloque 1 — Arreglos de la app (2026-12-05):** Ajustes del usuario fuera de git y copia de seguridad, concentración sobre capital total, aviso de precio al registrar, aviso Macro en 3 niveles, disparadores sin dobles, calendario depurado, portada (primeros pasos, Descubrir, Continuar DEEP), lenguaje en español y sin valores fijos en el código. Modo sin LLM: ficha básica DEEP en Python, revisiones sin LLM y diferencias entre fichas básicas.
- [x] **Bloque 2 — Lógica, coherencia entre estrategias y prompts (2026-12-05):** un único prompt de tesis común (`config/deep_prompts/thesis.md`) con el texto propio de cada estrategia en `framing.thesis_prompt` de su perfil (rendimiento idéntico al anterior); número de la pregunta de escenarios tomado del perfil (8 en `value`, 9 en `mid_large` y `small_cap`); skill `deep-llm` sin numeraciones ni campos de una estrategia concreta; `argue_system.md` al día; palabras prohibidas («comprar», «vender»…) validadas también en tesis, antítesis, prueba de olfato y noticias; puertas documentadas como están en la configuración (`value` `90/80`, `mid_large` y `small_cap` `80/75`); etiquetas de la pantalla FAST leídas de la configuración.
- [x] **Bloque A — Recomendación y gestión de inversiones según el estudio (2026-12-06):**
  - [x] Reglas de salida validadas en el estudio aplicadas al seguimiento real (no mecánicas en Cartera, `src/monitoring/triggers.py` + `exit_monitoring` en `config/strategies/*.json`): `value_investing` `combined < 75`; `mid_large` (`v4.2.0`, puerta `85/75`) deterioro S2 + sobreextensión `vProf < 35` + Opción 2 en Técnico (`SMA 50s` + soporte estructural y señal de fin de tendencia `trend_exit` en 3 pilares); `small_cap` (`v4.3.0`, puerta `85/75`) deterioro S2 + sobreextensión `vProf < 50` + Opción 2 en Técnico (`SMA 40s` + soporte estructural y `trend_exit`). `vProf` (`valuation_profitable`) calculado y guardado en FAST.
  - [x] Reglas específicas por empresa en DEEP (`config/deep.json v3.6.0`, `src/deep/tracking.py`) calibradas con estudio *point-in-time* sobre 20 casos reales (2012–2026): retirados los 5 peligros genéricos de las revisiones de seguimiento (`use_generic_checklist_in_reviews: false`) y aplicada **doble confirmación cruzada** (1 grupo roto = aviso de vigilancia Nivel 1–2; Demanda + Rentabilidad/Caja rotos a la vez = alerta fuerte Nivel 3 `rota`).
  - [x] Veto estricto de entrada en `small_cap` (`0` rojas en crecimiento comprado, caída de margen bruto y desaceleración estructural) activo en `signals.py`, `run.py` (`basic_sheet`) y `deep_basic.html`.
  - [x] Documentada en `config/studies/strategy_comparison.json` (`production_gate_note`) la diferencia entre los umbrales mecánicos del estudio (`85/80/80`) y las puertas automáticas/manuales de producción (`90/80` y `85/75`).
- [x] **Bloque B — Seguimiento por empresa + estrategia (verificado por el usuario, 2026-12-08):**
  - [x] Verificar seguimiento, watchlist, DEEP y técnico por `(CIK, estrategia)` sin duplicados en avisos, calendario y noticias cuando una empresa está en dos estrategias (probar con las empresas que ya lo están). *(La restricción de una sola posición abierta por CIK en Cartera y las claves `(CIK, estrategia)` ya quedaron forzadas en BD en el Bloque C.)*
- [x] **Bloque C — Lógica de la app, estado único en base de datos y tareas en segundo plano (2026-12-06, `docs/audits/fase6_5_bloque_c.md`):**
  - [x] **Esquema `SCHEMA_13` (`src/db.py`):** `PRAGMA foreign_keys = ON`, listas cerradas (`CHECK`), unicidad de posición abierta por CIK en Cartera (`idx_portfolio_one_open_per_cik`), disparadores de orden de etapas (FAST → DEEP → Watchlist / Técnico) y bloqueo de concurrencia por par `(CIK, estrategia)` en `background_task` (`idx_bg_task_active_scope`).
  - [x] **Estado único y caducidades (`src/state.py`, `src/deep/current.py`, `config/monitoring.json`):** tabla `company_strategy_state` con etapa, fechas, versiones, caducidades (FAST 45d, DEEP 180d Cartera / 365d Watchlist / 90d candidata, Técnico 14d, Macro 7d; solo *major/minor* caduca lo anterior) y una única acción permitida por par; una ejecución a medias nunca cambia la etapa.
  - [x] **App 100 % desde SQLite + migración real sin pérdidas:** cortes FAST (`fast_run` + `fast_company_result`), Macro (`macro_snapshot`), Técnico (`technical_plan`), tareas (`background_task`) y alcance de revisiones (`review_run`/`review_run_item`) en SQLite; migrados todos los datos reales (`DECK`, `META`, 12 DEEP, 394 `llm_call`, 224 `reading`) y aplicada retención/limpieza a 14 días (`cleanup_retention`).
  - [x] **Flujo de usuario, Cartera, Seguimiento y Ajustes:** «Actualización general (Macro y empresas seguidas)» con separación automática entre *solo ajuste de precio / nivel técnico alcanzado* y *requiere revisar DEEP* (retirado `deep check` como botón manual); Watchlist exige FAST + DEEP; Cartera separa posiciones estudiadas (desplegable FAST + DEEP + Técnico) de externas (`EXTERNAL`) en un único formulario sin pedir EUR/USD, comisión ni splits/dividendos manuales; apartado «Seguimiento» por empresa (`?tab=seguimiento`); catálogo cerrado de 6 tareas recomendadas; etiquetas en español (`src/labels.py`); reparto entre estrategias (`40 / 40 / 20`) y comisión por defecto en `user_setting`.
  - [x] **Grupo 2 (tareas en segundo plano) y Grupo 3 (fallos sueltos):** un único punto de lanzamiento por proceso (sin lanzadores en `/jobs`), bloqueo de doble clic y tareas simultáneas, cancelación limpia del árbol de procesos en Windows, consola en directo sin salto de scroll, enlace directo «Leer análisis →» al terminar DEEP, reconciliación IA condicionada a cambios materiales y ejecutable de verdad, umbrales FAST desde `config/`, corrección `small`/`small_cap`, gráficos en `/track-record/report.html` (`echarts.min.js`), «Coste de oportunidad» sin solapes, contraste en modo oscuro, palabras legibles, arranque sin error previo y un único botón «Ver diferencias» (`404` tests en verde + verificación en vivo en navegador).
- [x] **Bloque D — DEEP con y sin LLM (2026-12-06, `docs/audits/fase6_5_bloque_d.md`):**
  - [x] Punto único de decisión global (`src/deep/llm.py`: `backend()`, `mode()`, `is_llm_enabled()`, preferencia en Ajustes sobre `config/deep.json`), fuga de caché `llm_call` corregida y avisos explícitos en Macro/Técnico/Health/Reconcile en modo mecánico (`0` ficheros en cola en todas las etapas).
  - [x] Esquema `SCHEMA_12` (`analysis.mode`, `analysis.strategy_id`, `analysis.facts_as_of`, `review.mode`, `review.needs_llm_review`, `technical_plan.analysis_mode`) y resolutor único de análisis vigente (`src/deep/current.py`) con regla de prevalencia aprobada: **nuevos resultados financieros (`facts_as_of`) ganan siempre** (un mecánico más nuevo sustituye a un LLM antiguo conservándolo en historial); **sobre la misma información financiera manda el LLM**.
  - [x] Cambio de configuración a mitad de camino: análisis LLM a medias quedan en pausa («Necesita LLM para continuar») sin convertirse a mecánico; de mecánico a LLM se lanza análisis LLM desde cero; seguimiento numérico (`deep check`) sigue sin LLM y los avisos documentales se muestran como «revisión pendiente: necesita LLM». `_inputs_key` selectivo sin invalidar retroactivamente análisis terminados.
  - [x] Techo y rentabilidad esperada mecánicos por tasas base (`P25/P50/P75`) + probabilidades Opción A (`reliability='low'`), integrados en DEEP, Técnico, Cartera, Asistente y UI con insignias explícitas `Con LLM` / `Mecánico · fiabilidad baja`.
  - [x] Rondas reales verificadas sin ventana contra **Codex** (`gpt-6-luna` / `gpt-6.2-sol`, añadidos `approval_policy="never"`, `--ephemeral` y recorte de contexto en `agent.prompt()`) y soporte añadido y verificado para **Antigravity (`agy.exe`)** (`gemini-4-hydrogen-medium` / `gemini-4-neon-medium`, `config/llm_agent.json v1.1.0`).
- [x] **Bloque E — LLM solo por suscripción del usuario (2026-12-05):**
  - [x] Retirado el modo API: paquete `src/llm`, rama API de `src/deep/llm.py`, revisión de datos de `src/financials/health.py`, opción de Ajustes, dependencias (`groq`, `google-genai` y sus arrastres) y claves de `.env.example`.
  - [x] Lanzador `src/deep/agent.py` (`config/llm_agent.json`): cuando DEEP, Macro, Técnico o la revisión de datos dejan peticiones, lanza sin ventana el asistente elegido (Codex por defecto; Claude Code), sin claves de API en su entorno, y repite la tarea hasta vaciar la cola (máximo 6 vueltas). Registro de cada ejecución en `data/deep/agent_logs/`.
  - [x] Modelo por tipo de tarea: Codex `gpt-6-luna` para lecturas y noticias, `gpt-6.2-sol` para el resto. Asistente elegible en Ajustes.
- [x] **Bloque F — Flecos de FAST y DEEP (2026-12-06):**
  - [x] Contraste 10-K (`src/scoring/contrast.py`): excluido `Finance lease right-of-use assets` de la deuda financiera (`INCY`), uso de acciones originales previas al split (`raw`) en splits posteriores al 10-K (`BKNG`), y verificados como `MATCH` los 6 casos (`BKNG`, `RMBS`, `ACAD`, `CODA`, `FRSH`, `INCY`).
  - [x] Tamaño del prompt `thesis:` (`src/deep/argue.py`): deduplicación entre `10-K`, `10-Q` y `8-K` (filtrando prosa vieja de `8-K GUIDE` sin perder sus `datum`) y compactación de citas literales ya reflejadas en el enunciado manteniendo el `pack` completo del validador (`FHI −34 %`, `DECK −46 %`, `ACAD −46 %`).
- [ ] **Bloque 3 — Auditoría técnica:** contratos entre módulos, limpieza y rendimiento, utilidad de los tests (incluidos los 2 tests de capitalización multiclase que necesitan datos de la SEC sin la marca `local_data` y aislar `tests/ui/test_ui.py` de `data/federales.db`).
- [x] **Bloque 4 — Rediseño visual de pantallas «Honey Money», correcciones críticas y ciclo de vida (2026-12-07, `docs/audits/fase6_5_bloque_4_redesign.md`):**
  - [x] Identidad visual **Honey Money** (`src/ui/static/logo.jpg`, paleta verde billete + miel en modo claro y oscuro, `Buscar empresa` con botón explícito, retirada de insignia `IA: X lista(s)`, tooltips accesibles `(i)`, aviso legal en 1 línea). Se conserva `federales` internamente hasta renombrar el repo en GitHub.
  - [x] Portada (`/`, 10× más rápida: `414 ms` frío / `~413–462 ms` navegador) en 2 pestañas (`Resumen` con `Tu Cartera` y gráfico circular, `Escenario Macro`, `Descubrir`, `Requiere tu atención`, `Próximos 15 días` | `Desde tu última revisión`).
  - [x] Arranque con actualización automática en segundo plano (`macro --include-tracked`, `--no-auto-update`), botón único en `/macro` siguiendo Ajustes LLM, retirada de «Actualizar precios» redundantes, cierre limpio doble (botón «Cerrar aplicación» + heartbeat automático `--no-auto-shutdown`) y restauración de copia SQLite validada (`POST /settings/restore`).
  - [x] Watchlist en 2 etapas (FAST + DEEP, sin insistir en Técnico por encima de techo × 1,05), bloqueo de duplicados `(CIK, estrategia)` ya en Cartera, ocultación y bloqueo en servidor de nuevas compras estudiadas sobre precio máximo DEEP, sincronización local del calendario, Tramo 1 consciente de la posición abierta (`Cubierto` / `Parcial`), respaldo de capex anual `10-K` para `HRMY`, retención DEEP ampliada a **45 días**, Codex con `model_reasoning_effort="medium"`, `max_rounds=10` + reintentos automáticos y poda de cola huérfana.
  - [x] Rediseño de `/fast`, `/deep`, `/deep/{id}` (integrado en Vista 360°), `/deep/{id}/diff`, `/company/{ticker}` (6 pestañas reordenadas y `Seguimiento` limpio), `/technical` (IA arriba y español completo), `/watchlist`, `/portfolio` (2 pestañas y tabla combinada), `/allocate`, `/news` (`Noticias` | `Calendario` separadas), `/journal` (sin «Fotos congeladas al entrar»), `/settings` (2 pestañas) y `/track-record` (3 pestañas con controles interactivos corregidos).
  - [x] **Pulido UX y cierre de ajustes de la app (2026-12-07):** logo PNG nítido (`src/ui/static/logo.png`), tipografía sans-serif unificada (`600`), barra reutilizable `Contexto Macro` en Macro/Watchlist/Dinero nuevo, retirada del «Termómetro interno» en Macro, lectura IA bajo los 6 KPIs y selector `1A/3A/5A/10A` junto a los gráficos, paginación oscura corregida en FAST, alertas «Marcar como revisado»/«Ocultar» y estado leído de DEEP corregidos, filtro determinista de relevancia de noticias (`src/monitoring/news.py`), gestión de liquidez (`cash_eur`) y verificación online de precio al registrar primeras operaciones en Cartera, tabla `/deep` ajustada a 8 columnas sin cortes (5×2 en 10 preguntas), narrativa ejecutiva + gráfico de salidas + *Calibración DEEP* compactada en `/track-record` (con tooltips ECharts nítidos), y Vista 360° centralizada (`3. Seguimiento` en 3 bloques con criterios de salida desde `config/strategies/*.json`, invalidaciones con doble confirmación y semáforo de hitos; `6. Diario` con línea temporal gráfica desde el día 1).
- [x] **Auditoría final de lógica, guía del usuario y cierre de correcciones (2026-12-07):** informe en `docs/audits/fase6_5_auditoria_logica.md`, guía modular del usuario en `docs/usuario/` con `mkdocs.yml`, desactivación del termómetro interno Macro (`macro.json v2.3.0`), sobreextensión en 2 escalones con enlace a Técnico, caducidad DEEP independiente (`SCHEMA_14`), contrato único de permisos de tesis y cierre de hallazgos multi-estrategia/UI del Bloque B.
- [x] **Revisión conjunta de la app web — estética, funcionalidad y organización (2026-12-08, `637c0f0`..`main`):**
  - [x] **Correcciones reales:** rebasing automático de rutas antiguas de cortes FAST (`resolve_path` en `src/db.py`, `FastRun` y lanzadores DEEP/Health), restauración exacta de liquidez `cash_eur` al anular operaciones (`SCHEMA_16`, `portfolio_trade.cash_delta_eur`), desbloqueo de DEEP `growth_top_down`/`growth_bottom_up` cuando el paquete de hechos está vacío (`HRMY`), estado técnico «Tramo adicional disponible» condicionado a tener entrada previa + soporte recomendado, búsqueda tolerante por ticker/nombre sin 404 crudo, preselección correcta de estrategia al pasar de Watchlist a Cartera, exclusión en Watchlist de pares ya abiertos en Cartera, admisión de importes con cualquier céntimo en Dinero nuevo y conservación de filtros al guardar notas en Diario.
  - [x] **Organización y pulido visual:** menú lateral simplificado a 4 bloques (`General`, `Análisis`, `Seguimiento`, `Control`) y 10 entradas integrando *Dinero nuevo* como 3.ª pestaña de *Cartera* y *Diario* como 3.ª pestaña de *Noticias, calendario y diario* (`Noticias` en menú); terminología unificada a **LLM** (retirado «IA»); botón de `/macro` exclusivo para Macro con LLM (separado de «Actualizar todo» en Inicio); Portada reordenada (`Siguientes pasos` ordenados por urgencia + `Próximos 15 días` ajustado como máximo a su altura, `Requiere tu atención` a ancho completo, `Descubrir en FAST` al final y donut instantáneo); tabla `/fast` con cabeceras completas y contraste oscuro corregido; `/technical` con selector desplegable; Vista 360° ligera en 6 pestañas (criterios de salida + reglas de invalidación arriba y semáforo abajo en *Seguimiento*; 5 noticias a todo el ancho + historial resuelto abajo en *Novedades*; línea temporal a la izquierda y *Añadir nota* a la derecha en *Diario*; peso objetivo alineado en *Resumen*); y *Calibración de proyecciones DEEP* única en *Registro del motor*.
  - [x] **Pendientes menores de formato UI (2026-12-08):** unificar coma decimal española en textos de Vía 1 de *Seguimiento* y limpiar citas internas `(S:..., F...)` en descripciones de reglas; mostrar etiqueta de estrategia junto a hitos DEEP cuando coinciden en *Próximas fechas* de Vista 360°.
- [x] **Cierre de pendientes previos a la Fase 7 (2026-12-08):**
  - [x] DEEP no se rompe sin 12 meses de flujo de caja (sigue sin valoración) y el capex anual del 10-K se reparte también en los trimestres del propio ejercicio (`DOCS`).
  - [x] Claves de `config/` sin efecto: `macro.thresholds.credit.bbb_stress` conectada (BBB ≥ 2,25 pone el crédito en estrés, `macro.json 2.4.0`); retiradas `deep.tracking.return_amber_above_rate_plus` y `deep.signals.margin_history_quarters` (`deep.json 3.6.3`).
  - [x] Análisis DEEP a medias: los fallos (validador o error de cálculo) se guardan con su motivo y «Continuar DEEP» los salta; Inicio distingue *en curso* (hay una tarea ejecutándolo), *a medias* y *con error*; botón **Cancelar** en *DEEP → Análisis en curso* que borra el análisis y sus respuestas LLM propias para empezar de cero (se conservan lecturas de documentos y noticias).
  - [x] El Asistente de dinero nuevo avisa de una rentabilidad implícita no calculable (dato anómalo) en vez de decir «sin tesis DEEP».
  - [x] Comando `federales` del entorno reinstalado apuntando a `honey_money`.
- [ ] **Grupo 5 — Calibración metodológica a revisar (tras usar la app con datos reales):**
  - [ ] Revisar si el umbral de caída relativa frente al S&P 500 (`−15 %` en 30 días / `−20 %` desde último DEEP) genera demasiado ruido en empresas volátiles.
  - [ ] Definir el criterio exacto para proponer reejecutar FAST automáticamente tras un cambio relevante del entorno Macro.
  - [ ] Decidir si archivar o borrar los ficheros antiguos en disco de `data/runs/`, `data/macro/` y `data/technical/` ya importados a SQLite.

---

## Fase 7 — Cierre del sistema: Registro del motor, verificación histórica y puesta a punto final

Objetivo: auditar y pulir el sistema completo como producto acabado antes de dejarlo en mantenimiento ordinario.

- [x] 7.1 **Registro del motor y comparativa histórica conjunta (sin sesgo de supervivencia):** `federales study compare` (`v1.2.0`, 2012–2026 semanal, cartera combinada **18,4 %** A1 / **19,6 %** A2 vs **13,9 %** `SPY`, `98,6–100 %` ventanas de 5 años batiendo a `SPY`, reglas de salida con `vProf` + salida técnica en 2 escalones) y pantalla `/track-record` activa en la app (12/12 módulos listos) con el seguimiento hacia adelante de todos los análisis DEEP vivos en SQLite.
- [x] 7.2 **Calibración de proyecciones DEEP:** estructura integrada en `/track-record` sobre SQLite para comparar supuestos proyectados (ingresos, márgenes, escenarios) frente a resultados reales publicados posteriormente (a la espera de `1–2` trimestres nuevos para poblar las primeras desviaciones reales).
- [ ] 7.3 **Verificación completa de extremo a extremo** de la aplicación web local y de la suite de tests, tras los bloques de la Fase 6.5.
- [ ] 7.4 **Auditoría final de cierre** (`docs/audits/fase7_cierre_sistema.md`).

---

## Fase 8 — Preparación para publicación en GitHub

Objetivo: dejar el repositorio limpio, seguro y comprensible para publicarlo en GitHub y compartirlo sin fricción.

- [ ] 8.1 **Auditoría de seguridad y limpieza del historial de Git:** verificar en todo el historial de commits que nunca se haya versionado `.env`, claves API ni datos personales, revisar `.gitignore` y retirar cualquier rastro temporal.
- [ ] 8.2 **Documentación sencilla para el usuario (`README.md`):** instalación, claves gratuitas de datos, cómo conectar el asistente de IA de la suscripción (o usar el modo sin LLM), flujo habitual semanal/diario y preguntas frecuentes.

---

## Backlog (sin fecha)

- Caché de precios única (A5 de la auditoría técnica): hoy hay 7 cachés de Yahoo con contratos distintos (FAST cierre sin ajustar y splits; Cartera dividendos y cierre ajustado; Técnico OHLCV). Unificarlas exige rediseñar el formato de datos de FAST.

- Empresas externas en cartera fuera de EE. UU. / multidivisa (requiere moneda de cotización y tipo de cambio histórico por divisa).
- Prueba de estrés en base de datos aislada de pruebas (flujos con y sin LLM, bordes de interfaz y concurrencia).
- Inspección de los 6-K de emisores extranjeros (solo si se amplía el alcance fuera de EE. UU.).
- DEEP v2: series sectoriales de FRED, fuentes específicas de sector (FDA, contratos públicos), remuneración de la dirección (DEF 14A).
- Estrategias específicas para financieras, REIT y biotech clínica.
- Fiscalidad española básica (lotes FIFO y aviso de regla de los dos meses).
- Importación de operaciones desde CSV de brokers (solo si se resuelve cómo vincular tesis/estrategia).
- Instalación simplificada para uso compartido con amigos (cada uno con sus claves gratuitas).
