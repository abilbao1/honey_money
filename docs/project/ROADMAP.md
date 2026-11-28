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

## Fase 1.5 — Recuperación de empresas perdidas en higiene y calidad de datos  ← PRIORIDAD SIGUIENTE

Prompt: `docs/project/prompts/fase1_5_higiene.md` (diagnóstico del 2026-11-28: 194 empresas operativas recuperables en siete causas, más 77 vehículos que deben caer en la higiene; decisiones del usuario y propuestas). Incluye las small (no las micro) para la futura estrategia small.

Objetivo: auditar por qué el universo pasa de `5.467` emisores con datos SEC a `937` tras la higiene (`4.313` higiene + `337` `DATA_QUALITY`) y recuperar las empresas estadounidenses válidas que hoy se pierden por etiquetas XBRL faltantes, capitalización multiclase o falta de respaldo anual.

- [ ] 1.5.1 Revisión de etiquetas XBRL en `config/financial_data.json` y respaldo anual de `capex_ttm` en `src/financials/metrics.py` (casos detectados: `WTRG`, `ABNB`, `NEE`/eléctricas, `AA`).
- [ ] 1.5.2 Revisión de rechazos `DATA_QUALITY` por `market_cap` (clases múltiples y `NOT_POINT_IN_TIME_VERIFIED`) y verificación de filtros de higiene (`4.313` exclusiones).
- [ ] 1.5.3 Completar descargas documentales de integridad (`391/546` supervivientes sin evidencia en el snapshot offline) y contraste 10-K pendiente (`META`, `UTHR`, `V`, avisos en `INCY`/`SFM`).
- [ ] 1.5.4 Verificar impacto en la selección de `value_investing` y **auditoría de cierre** (`docs/audits/higiene_datos.md`).

---

## Fase 2 — Contexto macro/mercado (`src/macro/`) e integración de análisis técnico (`src/technical/`)  ✔ CERRADA (2026-11-28)

Detalle: `docs/audits/fase2_macro_tecnico.md`.

- [x] 2.0 **Módulo de contexto macro y de mercado (`src/macro/`, `federales macro [--explain]`):** 5 variables diarias sin retardo (bono 10Y y tipo real 10Y, diferenciales *High Yield* y *BBB* con alerta temprana por salto mensual o trimestral ≥ 1,0 pt, curva `10Y − 2Y` informativa, `VIX`/`VIX3M` y tendencia/caída de `SPY`) + comparativa interna entre estrategias propias de FAST/DEEP. Orientación suave para dinero nuevo, aviso táctico de revisión de *watchlist*, contexto ligero para DEEP, contrato limpio para `src/technical/` y capa opcional `--explain` (titulares generales de Finnhub en 1 petición + explicación en español llano y señales de cambio vía skill `deep-llm` con marcadores `{M:...}` verificados).
- [x] 2.1 **Motor técnico corregido y sin dependencias nuevas (`src/technical/`, `config/technical.json`):** beta y correlación semanales reales frente a `SPY`, las 6 secciones antes vacías rellenas (`trend`, `momentum`, `volatility`, `volume`, `gap_risk`, `relative_strength`), bug de ventana de cruces en `regime` corregido, expansión de volatilidad e interacciones de zonas reales, y sustitución de `ta`/`twelvedata`/`pandas-market-calendars` por código propio sobre dependencias ya fijadas.
- [x] 2.2 **Integración con DEEP, macro y SQLite (`federales technical`):** lectura automática de escenarios, reglas, fechas y `deep check` desde `data/federales.db` (Opción A: `maximum_acceptable_price = min(base.value_low, weighted_value)`, `attractive_price_range = [bear.value_mid, weighted_value × 0,80]`), lectura del contrato de `src/macro/`, descarga OHLCV Twelve Data + respaldo Yahoo en `data/cache/technical/` y persistencia en tabla `technical_plan` (`SCHEMA_6`).
- [x] 2.3 **Reglas de posición y capa `--explain`:** techo estricto de valoración, bloqueo de entrada y promediación con alerta fundamental ≥ 2, piramidación solo con las 3 compuertas (tesis `reforzada` + confirmación técnica + bajo techo), reparto `40/30/30 %` bajando a `25/37,5/37,5 %` en entorno convulso (`review_watchlist`/alta volatilidad) y explicación opcional `--explain` por skill `deep-llm` con marcadores `{T:...}`.
- [x] 2.4 **Auditoría de cierre:** `docs/audits/fase2_macro_tecnico.md` (`255` tests en verde; verificado en real sobre `ANF`, `DECK`, `FHI` y `NVDA`).

---

## Fase 3 — Interfaz, portfolio, watchlist y diario (herramienta centralizada)

- [ ] 3.1 Ampliar la base de datos local (`data/federales.db`) con portfolio, watchlist y diario de inversión.
- [ ] 3.2 Interfaz Streamlit como capa fina sobre la librería (`src/`) para ejecutar FAST/DEEP/macro/técnico, consultar fichas y revisar alertas de `deep check`.
- [ ] 3.3 Revisión visual de las plantillas HTML (FAST y DEEP): gráficos integrados en su sección, párrafos concisos, detalle desplegable y modo oscuro.
- [ ] 3.4 Watchlist (entrada desde FAST/DEEP o manual) conectada con alertas de precio objetivo y picos de VIX.
- [ ] 3.5 Portfolio: posiciones, rentabilidad en EUR y USD, comparación con índice, dividendos, exposición por sector y concentración.
- [ ] 3.6 Diario de inversión: tesis, entrada, criterios de invalidación, historial de revisiones en dos capas y cambios de estado.
- [ ] 3.7 **Auditoría de cierre**.

---

## Fase 4 — Nuevas estrategias (`mid_large_compounder` / `growth` y `small_cap`)

Usar `docs/strategies/value_investing.md` como plantilla metodológica y técnica.

- [ ] 4.0 **Estrategia `mid_large_compounder` (growth):**
  - FAST: valoración que incorpore el crecimiento previsto (rentabilidad implícita mecánica con caja de mantenimiento) para no castigar el crecimiento; crecimiento reciente y pista de reinversión.
  - DEEP: perfil propio en `config/deep_strategies/mid_large.json` centrado en durabilidad del crecimiento, retorno del capital reinvertido (ROIIC), economía unitaria y posición de referencia en su sector, con sus propios casos de control.
- [ ] 4.1 **Estrategia `small_cap` (asimetría):** rehecha desde cero (FAST + perfil DEEP) tras cerrar `growth`.
- [ ] 4.2 Probabilidades de los escenarios por empresa (en lugar de 25/50/25 fijas) basadas en resiliencia e historial frente a la guía.
- [ ] 4.3 **Auditoría de cierre**.

---

## Fase 5 — Noticias, seguimiento y calendario

- [ ] 5.1 Monitorización periódica de 8-K, Form 4 (insiders), 13D/G, resultados trimestrales (EDGAR) y noticias gratuitas.
- [ ] 5.2 Filtro de relevancia frente a la tesis activa (no feed completo).
- [ ] 5.3 Conectar noticias materiales y nuevos resultados con el seguimiento en dos capas (`federales deep check`) y el diario.
- [ ] 5.4 Resumen semanal y calendario de resultados, dividendos y fechas clave.
- [ ] 5.5 **Auditoría de cierre**.

---

## Fase 6 — Registro del motor

- [ ] 6.1 Seguimiento real (sin sesgo de supervivencia) de las empresas puntuadas por FAST y valoradas por DEEP frente a un índice.
- [ ] 6.2 Comparar los supuestos proyectados por DEEP con los resultados reales publicados (calibración continua).

---

## Backlog (sin fecha)

- Descarga incremental de precios (hoy ~6 min al día con Yahoo).
- Inspección de los 6-K de emisores extranjeros (solo si se amplía el alcance fuera de EE. UU.).
- DEEP v2: series sectoriales de FRED, fuentes específicas de sector (FDA, contratos públicos), remuneración de la dirección (DEF 14A).
- Estrategias específicas para financieras, REIT y biotech clínica.
- Fiscalidad española básica (FIFO, regla de los dos meses).
- Instalación simplificada para uso compartido con amigos (cada uno con sus claves gratuitas).
