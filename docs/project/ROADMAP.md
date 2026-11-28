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

## Fase 1.5 — Recuperación de empresas perdidas en higiene y calidad de datos  ← PRIORIDAD ACTUAL

Objetivo: auditar por qué el universo pasa de `5.467` emisores con datos SEC a `937` tras la higiene (`4.313` higiene + `337` `DATA_QUALITY`) y recuperar las empresas estadounidenses válidas que hoy se pierden por etiquetas XBRL faltantes, capitalización multiclase o falta de respaldo anual.

- [ ] 1.5.1 Revisión de etiquetas XBRL en `config/financial_data.json` y respaldo anual de `capex_ttm` en `src/financials/metrics.py` (casos detectados: `WTRG`, `ABNB`, `NEE`/eléctricas, `AA`).
- [ ] 1.5.2 Revisión de rechazos `DATA_QUALITY` por `market_cap` (clases múltiples y `NOT_POINT_IN_TIME_VERIFIED`) y verificación de filtros de higiene (`4.313` exclusiones).
- [ ] 1.5.3 Completar descargas documentales de integridad (`391/546` supervivientes sin evidencia en el snapshot offline) y contraste 10-K pendiente (`META`, `UTHR`, `V`, avisos en `INCY`/`SFM`).
- [ ] 1.5.4 Verificar impacto en la selección de `value_investing` y **auditoría de cierre** (`docs/audits/higiene_datos.md`).

---

## Fase 2 — Interfaz, portfolio, watchlist y diario (herramienta centralizada)

- [ ] 2.1 Ampliar la base de datos local (`data/federales.db`) con portfolio, watchlist y diario de inversión.
- [ ] 2.2 Interfaz Streamlit como capa fina sobre la librería (`src/`) para ejecutar FAST/DEEP, consultar fichas y revisar alertas de `deep check`.
- [ ] 2.3 Revisión visual de las plantillas HTML (FAST y DEEP): gráficos integrados en su sección, párrafos concisos, detalle desplegable y modo oscuro.
- [ ] 2.4 Watchlist (entrada desde FAST/DEEP o manual) y alertas de precio objetivo.
- [ ] 2.5 Portfolio: posiciones, rentabilidad en EUR y USD, comparación con índice, dividendos, exposición por sector y concentración.
- [ ] 2.6 Diario de inversión: tesis, entrada, criterios de invalidación, historial de revisiones en dos capas y cambios de estado.
- [ ] 2.7 **Auditoría de cierre**.

---

## Fase 3 — Análisis técnico (corrección e integración de `tecnica`)

- [ ] 3.1 Corregir la beta falsa (el SPY era una copia de la propia acción en `demo.py`).
- [ ] 3.2 Conectar las secciones que hoy salen vacías (`trend`, `momentum`, `volatility`, `volume`, `gap_risk`, `relative_strength`).
- [ ] 3.3 Limpiar `requirements.txt` y sacar `__pycache__` de git.
- [ ] 3.4 Integrar como módulo `src/technical/` de federales, con caché local de Twelve Data.
- [ ] 3.5 Alimentar el plan de entrada por tramos con el rango de valor que produce DEEP.
- [ ] 3.6 Datos de mercado para el análisis (momentum relativo, posiciones cortas, volatilidad).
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
