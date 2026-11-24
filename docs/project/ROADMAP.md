# Roadmap

Lista de tareas en orden de prioridad. La mantiene la sesión central.
Las fases se ejecutan en orden; dentro de cada fase, las tareas también, salvo que se indique lo contrario.
Cada fase termina con una **auditoría de cierre** (ver `AGENTS.md`).

Estados: `[ ]` pendiente · `[~]` en curso · `[x]` hecha

---

## Fase 0 — Limpieza y auditoría de lo existente  ✔ CERRADA (2026-11-20)

Hecha en la rama `claude/federales-fase-0-cleanup-5d2021`. Detalle: `docs/audits/fase0.md`, `docs/project/plan_limpieza.md`, `docs/project/hallazgos_fase0.md`.
Resultado: de 1.139 a 113 ficheros versionados; `src` de 62.700 a 24.700 líneas; scripts eliminados; un único comando `federales`; mismos resultados que la ejecución de referencia a 2026-10-08.

## Fase 0.5 — Cierre de FAST: rápido, actualizable y desacoplado  ✔ CERRADA (2026-11-20)

Detalle: `docs/audits/fase0_5.md`. Resultado: `federales run` descarga los datos de hoy y ejecuta el embudo; `--offline --cutoff` reproduce el pasado. Ejecución completa en 1–1,5 min y con caché en 30–40 s (antes, 10–11 min); test "incremental = completa"; SIC en 5.494 de 5.890 emisores; toda la estrategia en `config/`; selección para DEEP con score ≥ 80 y cobertura HIGH (hoy: MSFT, NVDA, ADBE, DXCM, DECK).

## Fase 0.6 — Recalibración del Company Score  ✔ CERRADA (2026-11-21)

Detalle: `docs/audits/fase0_6.md`. Política `fast_scoring` 3.1.0: ponderación por antigüedad (Opción C), curvas continuas de apalancamiento y remuneración en acciones, crecimiento V2, sin la concentración de clientes que nunca se calculaba, empresas sin deuda declarada como caja neta y ROIC validado. Estrategia mid/large 1.5.0: umbral de DEEP en 85 y emisores extranjeros fuera con motivo explícito. Universo con TXSE. Selección para DEEP hoy (12): ADBE, ANET, DECK, DOCS, FTNT, MNST, MSFT, NVDA, PCTY, QLYS, RMBS, VEEV.

## Fase 0.7 — Diagnóstico integral de FAST  ✔ CERRADA (2026-11-21)

Detalle: `docs/audits/fase0_7.md`. 31 hallazgos, cinco críticos: deuda inflada por etiquetas que se solapan, datos sin control de antigüedad, ROIC sin calcular en el filtro mid/large, beneficio bruto dependiente de la etiqueta `GrossProfit` y empresas con varias clases de acciones sin capitalización (META, GOOGL, MA…). Las cifras extraídas del 10-K coinciden al dólar en 18 empresas. Decisiones: se aceptan D1a–D1f (datos que no se declaran) y D5 (distress); las de método (D2, D3, D4, D6) pasan al rediseño del método.

## Fase 0.8 — Datos fiables  ✔ CERRADA (2026-11-22)

Detalle: `docs/audits/fase0_8.md`. Una sola extracción (`src/financials`) y un catálogo de 126 métricas, con fecha y motivo de lo que falta, que usan el filtro, el enriquecimiento y el score; lista de etiquetas propia en `config/financial_data.json` y edgartools fuera. Deuda sin dobles conteos (Apple 80.111 M$), control de antigüedad, rama B evaluada, beneficio bruto y operativo calculados, capitalización de respaldo con control por beneficio por acción, distress en el filtro de las dos estrategias. Contraste con el 10-K como test (14 empresas). Con el mismo método: mid/large 125 candidatas y 17 en DEEP; small 150. Aparecieron seis problemas de datos nuevos (ingresos parciales en 200 empresas, trimestres de líneas distintas, acciones con escala errónea…), corregidos.

## Diseño del método de valoración por estrategia  ✔ DECIDIDO (2026-11-21)

`docs/scoring/metodo_por_estrategia.md`, sección 9: higiene en el filtro; dos scores (calidad con penalizaciones multiplicativas, y valoración); selección combinada; parámetros en el `.json` de cada estrategia. M3 (tipo de negocio) se decide con datos en la 0.9.

## Fase 0.9 — Método nuevo por estrategia  ✔ CERRADA (2026-11-23)

Detalle: `docs/audits/fase0_9.md`. FAST queda terminado: un solo motor y cada estrategia es un `.json` (higiene, mandato, calidad por pilares con penalizaciones multiplicativas, valoración por rentabilidades con FCF − SBC, selección combinada con exponente de calidad y margen de permanencia); una estrategia nueva no toca código. Mid/large: mandato solo de crecimiento con FCF > 0, 215 supervivientes y 15 en DEEP (rentabilidad mediana 7 % frente al 4 % de antes). Small (versión inicial): sin biotech, materias primas ni cíclicas, 105 supervivientes y 15 en DEEP. Contraste con el 10-K que retiene de DEEP si ingresos, beneficio operativo o FCF difieren más del 5 %. Unas 14.000 líneas menos.

## Fase 1 — DEEP: análisis en profundidad y base de datos local  ← PRIORIDAD ACTUAL

Objetivo: análisis completo de cada empresa seleccionada por FAST y visión del futuro respaldada por números (escenarios bajista, normal y alcista con supuestos citados, proyecciones y rango de valor), con el peligro principal en mente: **la trampa de valor** (barata, buenos fundamentales históricos, pero perdiendo fuerza sin capacidad de revertirlo). Bloques: recopilar (Python) → señales numéricas de deterioro (Python) → lectura de documentos con cuestionario fijo y citas (LLM, una sola vez por documento) → tesis → antítesis como pre-mortem (LLM) → proyecciones, DCF y DCF inverso (Python) → ficha y criterios de invalidación medibles. Incluye la base de datos local (SQLite; absorbe la antigua 0.10). Fuentes gratuitas y de formato uniforme; transcripciones, datos de mercado (van a la Fase 3), tasas base y FRED fuera de la v1. Vertical primero (ADBE propuesta). Prompts: `docs/project/prompts/fase1_deep.md` (DEEP) y `docs/project/prompts/fase1_value.md` (estrategia `value_investing`, FAST y DEEP). Desde el 2026-11-24 la fase se cierra con `value_investing`; la estrategia de crecimiento y la small pasan a la Fase 4.

- [x] 1.1 Diseño corto (`docs/deep/diseno.md`) con la viabilidad comprobada de cada fuente, el esquema de la base de datos y el coste del LLM.
- [x] 1.2 Primera vertical de punta a punta: ADBE (2026-11-23). El LLM funciona por API (`src/llm`) o con la skill `deep-llm` del proyecto mediante una cola de peticiones.
- [x] 1.3 Ronda de decisiones metodológicas con ADBE (2026-11-23): tasa 9 % / 11 % con rango ±1 punto, capex solo en negocios no «asset-light», umbral de riesgos reescritos a recalibrar con las 29, probabilidades 25/50/25, bajista el más prudente.
- [x] 1.4 Refinar (primera parte): segmentos, Form 4, 13D, noticias de Finnhub, I+D del software, segunda vertical (DECK), escenario «lo que descuenta el precio», ficha de una página.
- [x] 1.5 Mandato revisado (2026-11-23): el análisis se organiza en diez preguntas antes de invertir; cada variable se asigna a alguna o se borra. Rentabilidad anual implícita, sensibilidad, coherencia del DCF, tasas base, BPA y PER, asignación de capital, guía, balance en el bajista, clientes, litigios, beneficio ajustado, fechas, señales por escenario. ADBE y DECK repetidas y ronda 3 de decisiones hecha.
- [x] 1.5b Ronda 3 (2026-11-23): umbrales y colores aprobados, riesgo de trampa por niveles, texto redactado por el modelo con cifras por marcadores de Python, análisis con la skill por defecto. Probado con DECK y aprobado con retoques.
- [x] 1.5c Ronda 4 (2026-11-24): la cabecera es la tesis en una frase (el diagnóstico del frenazo pasa a la pregunta 5 y solo si hay frenazo), un único párrafo de entrada que junta resumen y pregunta 1, cifras en formato español, vencimientos de deuda del XBRL, comprobar por qué el bajista cae en el precio, y el HTML por empresa y la página índice generados desde la base de datos. Hecha con DECK.
- [x] 1.5d Ronda 5 (2026-11-24): la pregunta 1 vuelve como párrafo de entrada sin resumen, el bajista no se ancla al precio (rehacer tesis y antítesis de DECK), una sola skill en `.agents/skills`; empresa nueva: NVDA. Probar y parar.
- [x] 1.5e Ronda 6 (2026-11-24): seguimiento de la tesis desde DEEP. Todo se mide contra los tres caminos de los escenarios: hitos del escenario normal calculados por Python (ingresos y margen entre el bajista y el normal a 12 y 24 meses, y la guía) más 1–2 hitos de la tesis validados contra los escenarios; cuadro de coherencia entre todas las estimaciones (orden, tasas base, guía, historia, reinversión y seguimiento); registro de revisiones (intacta, reforzada, debilitada o rota) en `deep check`; camino esperado de cada escenario frente al real; niveles de alerta de salida por precio (rentabilidad implícita al precio de hoy) y por la tesis (umbrales en propuesta). Se prueba con DECK y NVDA junto con la ronda 5; última parada antes del resto.
- [~] 1.5f Ronda 7 (2026-11-24, corregida el mismo día). Primero los arreglos de la sección D (8-K y Finnhub, XBRL, relevos, recompras, validadores), que sirven a cualquier estrategia. Después, los escenarios: año 1 a partir del ritmo actual, la guía y la cartera; frenada con vida media; tasas base como comprobación que pide cita; bajista libre. Y las revisiones: análisis fijo, revisión por precio y revisión por resultados (a ciegas y con conciliación); alertas por precio solo en los niveles 3 y 4.
- [ ] 1.5g **Estrategia `value_investing`** (prompt: `docs/project/prompts/fase1_value.md`). Es la estrategia que se pule primero. En FAST, un `.json` nuevo: sin puerta de crecimiento pero sin negocios que menguan, caja consistente, más peso a la estabilidad, a la rentabilidad sostenida y al trato al accionista (dividendos, recompras, participación de los directivos), y valoración por rentabilidades más el valor sin crecimiento. `mid_large.json` se conserva sin cambios. En DEEP, para esta estrategia: poder de fijación de precios, valor sin crecimiento, dividendos y rentabilidad total para el accionista, recompras frente a un valor prudente, margen de seguridad y **prueba de olfato** de los escenarios. Se comprueba con un informe de sesgos de FAST y con **casos de control** (análisis en una fecha pasada frente a lo que pasó después).
- [ ] 1.6 Toda la selección de `value_investing`, con la skill, incremental y reanudable: recuento de uso de cada variable, recalibración de los umbrales marcados como propuesta y elección de la métrica principal (margen de seguridad o rentabilidad implícita).
- [ ] 1.6b Revisiones en marcha con datos reales: precio diario (`fetch` mínimo con Twelve Data y caché), una revisión por precio y una por resultados (un 10-Q nuevo de una empresa analizada) de punta a punta.
- [ ] 1.6c Limpieza de cierre:
  - el mandato de DEEP, hecho de siete rondas de parches, se consolida en `docs/deep/diseno.md` como descripción del estado actual (sin historia; git la guarda);
  - se borran, con el sí del usuario, los análisis que ya no sirven (el análisis 4 de DECK por API y sus lecturas, y los análisis de configuraciones antiguas);
  - repaso de la base de datos: qué guarda, qué no y cómo conserva el histórico.
- [ ] 1.7 **Auditoría de cierre** de la Fase 1, con la suite completa, y fusión y push a `origin`.

**Para cerrar la Fase 1 hace falta**, además de lo anterior:
- que la selección de `value_investing` sea reconocible como «buenos negocios baratos», según el informe de sesgos;
- que los casos de control salgan bien: las trampas detectadas y las buenas no descartadas;
- que una revisión por precio y otra por resultados funcionen sin intervención manual.

## Fase 2 — Herramienta: centralizar los procesos (interfaz, portfolio, watchlist y diario)

La siguiente fase tras DEEP (decisión del 2026-11-24): un sitio desde el que lanzar y consultar FAST, DEEP y las revisiones, y llevar la watchlist, el portfolio y el diario.


- [ ] 2.1 Ampliar la base de datos local (Fase 1) con portfolio, watchlist y diario.
- [ ] 2.2 Interfaz Streamlit como capa fina sobre la librería.
- [ ] 2.2b Formato de los informes de FAST: el HTML de DEEP (ficha por empresa e índice por corte, desde la base de datos) se adelanta a la Fase 1 (1.5c); queda decidir si FAST tiene también su HTML con la misma plantilla. Plantilla de DEEP a revisar: gráficos dentro de la sección que les corresponde, párrafos más cortos y más vida visual; se conservan el detalle en desplegable y el modo oscuro.
- [ ] 2.3 Watchlist (entrada desde FAST/DEEP o manual).
- [ ] 2.4 Portfolio: posiciones, rentabilidad en EUR y USD, comparación con índice, dividendos, exposición por sector y concentración.
- [ ] 2.5 Diario de inversión: tesis, entrada, criterios de debilitamiento, estado de la tesis e histórico de cambios.
- [ ] 2.6 **Auditoría de cierre**.

## Fase 3 — Análisis técnico (corrección e integración de `tecnica`)

- [ ] 3.1 Corregir la beta falsa (el SPY era una copia de la propia acción en `demo.py`).
- [ ] 3.2 Conectar las secciones que hoy salen vacías (`trend`, `momentum`, `volatility`, `volume`, `gap_risk`, `relative_strength`).
- [ ] 3.3 Arreglar `requirements.txt` (codificación mixta, falta `ta`) y sacar `__pycache__` de git.
- [ ] 3.4 Integrar como módulo `src/technical/` de federales, con caché local de Twelve Data.
- [ ] 3.5 Alimentar el plan de entrada con el rango de valor que produce DEEP.
- [ ] 3.6 Datos de mercado para el análisis (momentum relativo, posiciones cortas, volatilidad), fuera de DEEP por decisión del usuario.
- [ ] 3.7 **Auditoría de cierre**.

## Fase 4 — Estrategias

- [ ] 4.0 **Estrategia growth** (cuando `value_investing` esté cerrada).
  - **FAST: cambiar la valoración del precio.** Diagnóstico del 2026-11-24 con la estrategia actual: la valoración solo mide rentabilidades sobre resultados pasados; la parte relativa, que tiene en cuenta el crecimiento, está desactivada (R² 0,21 < 0,30); la correlación entre valoración y crecimiento es de −0,16; NVDA, que crece un 83 %, saca 54. Lo que quiere el usuario: no entrar en empresas muy caras, pero un precio justo con un crecimiento alto previsto es buena señal; el crecimiento se mide con los últimos trimestres; la inversión no puntúa ni a favor ni en contra. Propuesta: una rentabilidad implícita mecánica (año 1 = crecimiento reciente, frenada con vida media por defecto, caja antes de la inversión de crecimiento), con la misma forma que DEEP.
  - **DEEP: repensar las preguntas.** ¿Se puede sostener el crecimiento? ¿Se amortizarán las inversiones (retorno de lo reinvertido)? ¿Puede establecerse como empresa de referencia en su sector?
  - **DEEP: cómo se estima el crecimiento.**
    - Corto plazo (años 1–2), desde dentro de la empresa: ritmo actual, guía, cartera y compromisos con proveedores.
    - Largo plazo: tamaño del mercado por cuota, propuestos con cita y con el crecimiento calculado por Python.
    - Empresas parecidas del pasado, ajustadas por tamaño, crecimiento y rentabilidad, solo como contraste. Si no hay comparables, se dice.
    - Prueba de olfato.
  - **Casos de control propios**, por ejemplo una gran tecnológica barata tras un desplome que luego se recuperó.
- [ ] 4.0a Estrategia small (asimetría), rehecha desde cero después de growth.
- [ ] 4.0b Probabilidades de los escenarios por empresa (resiliencia, historial de sorpresas y decepciones frente a la guía…) en lugar de 25/50/25 fijas.
- [ ] 4.1 La estrategia como objeto único que configura el resto de etapas (DEEP, tamaño de posición, venta, alertas). El filtro y el score por estrategia quedan hechos en la Fase 0.9.
- [ ] 4.2 **Auditoría de cierre**.

## Fase 5 — Noticias, seguimiento y calendario

- [ ] 5.1 Fuentes: 8-K, Form 4 (insiders), 13D/G, resultados trimestrales (EDGAR) + noticias gratuitas.
- [ ] 5.2 Filtro de relevancia frente a la tesis (no feed completo).
- [ ] 5.3 Actualización del estado de la tesis en el diario al publicarse resultados o noticias materiales. Los hitos, el registro de revisiones, el camino esperado frente al real y las alertas de salida se adelantan a la Fase 1 (1.5e); aquí queda conectarlos con las noticias y el diario.
- [ ] 5.4 Resumen semanal.
- [ ] 5.5 Calendario: resultados, dividendos y fechas relevantes.
- [ ] 5.6 **Auditoría de cierre**.

## Fase 6 — Registro del motor

- [ ] 6.1 Seguimiento de las empresas puntuadas por FAST y valoradas por DEEP frente a un índice.
- [ ] 6.2 Comparar supuestos de DEEP con los resultados reales publicados (calibración).

## Backlog (sin fecha)

- Descarga incremental de precios (hoy 6,5 min al día con Yahoo, con reintentos).
- Inspección de los 6-K de emisores extranjeros (solo si se decide ampliar el alcance fuera de EE. UU.).

- DEEP v2: tasas base de crecimiento, series sectoriales de FRED, fuentes específicas de sector (FDA, contratos públicos), remuneración de la dirección.
- Estrategias para financieras y REIT, y para biotech clínica (métricas propias).

- Fiscalidad española básica (FIFO, regla de los dos meses).
- Uso compartido con amigos: instalación sencilla, cada uno con sus propias claves gratuitas.
