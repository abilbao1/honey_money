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

## Fase 0.8 — Datos fiables  ← PRIORIDAD ACTUAL

Objetivo: que FAST trabaje con **una sola extracción de datos, correcta y con control de antigüedad**, que usen a la vez el filtro y el score, y con un catálogo de métricas sobre el que se pueda construir cualquier método. No cambia el método: las reglas y el score actuales se mantienen hasta la 0.9. Alcance aprobado: sección 8 de `docs/audits/fase0_7.md` (H1–H16, H31, D1a–D1f, D5, errores que no cambian el método). Prompt: `docs/project/prompts/fase0_8_datos.md`.

## Diseño del método de valoración por estrategia (sesión central, en paralelo con la 0.8)

Sin código. La sesión central y el usuario deciden el método del Company Score por estrategia: arquitectura común (filtro de higiene, calidad por tipo de negocio, penalizaciones que no se compensan, eje de precio, selección para DEEP), parámetros en el `.json` de cada estrategia y cómo encajan mid/large y la estrategia small del usuario. Propuesta: `docs/scoring/metodo_por_estrategia.md`. Incluye las decisiones de método aplazadas de la 0.7 (D2, D3, D4, D6).

## Fase 0.9 — Método nuevo por estrategia

Aplicar el método aprobado como un motor genérico parametrizado por la estrategia, con mid/large y small definidas solo con configuración, sobre el catálogo de métricas de la 0.8. Un solo motor de reglas. Comparación antes/después con datos reales (quién entra en DEEP y por qué), calibración de los umbrales y ejecución completa online y offline. Al cerrarla, FAST queda terminado. Decisiones del usuario: sección 9 de `docs/scoring/metodo_por_estrategia.md` (higiene en el filtro; dos scores, calidad con penalizaciones y valoración; M3 se decide con datos en esta fase). Se lanza al cerrar la 0.8. Prompt: `docs/project/prompts/fase0_9_metodo.md`.

## Fase 0.10 — Base de datos local (propuesta)

Objetivo: un único almacén local (SQLite, librería estándar) donde quede lo que el usuario consulta y lo que se acumula en el tiempo: empresas (por CIK), ejecuciones con su procedencia, resultados de FAST por ejecución y selección para DEEP. DEEP escribirá en ella desde el principio, y las fases 3 y 6 añadirán sus tablas. Las cachés y descargas siguen siendo ficheros. Solo se crean las tablas que algo usa ya. Alcance a confirmar con el usuario antes de encargarla.

## Fase 1 — DEEP (valoración por escenarios)

- [ ] 1.1 Diseño corto de DEEP (1 documento): entradas desde FAST (incluido el eje de precio de FAST, para no duplicar la valoración: FAST ordena con múltiplos simples, DEEP valora por escenarios), supuestos por escenario, perfil de LLM de cada pasada (hallazgo 20), DCF, DCF inverso, métrica de asimetría, salida. Política de tasa de descuento única: unifica también las tres hipótesis de coste de capital de FAST (filtro 4,0 % + 5,0 %; enriquecimiento 4,5 % + 4,42 %; referencia ROIC 8,5 %). Un "sin distress" de FAST no es evidencia documental hasta validar la extracción (hallazgo 11).
- [ ] 1.2 Ingesta documental desde EDGAR (10-K, 10-Q, 8-K, Form 4) con troceo para modelos de contexto limitado.
- [ ] 1.3 Pasada 1 del LLM: supuestos por escenario (bajista / normal / alcista), cada uno justificado con cita a la fuente.
- [ ] 1.4 Motor en Python: DCF por escenario → valor por acción; DCF inverso (crecimiento implícito en el precio actual). Partir del inventario de la valoración borrada (hallazgo 25 de la Fase 0, recuperable del tag `pre-cleanup`).
- [ ] 1.5 Pasada 2 del LLM ("abogado del diablo"): ataca los supuestos del escenario normal; lo que no resiste baja al bajista.
- [ ] 1.6 Salida comparable por empresa: valor por escenario, asimetría, `maximum_acceptable_price`, criterios de invalidación de la tesis.
- [ ] 1.7 Ejecución de extremo a extremo con la estrategia mid/large growth sobre los supervivientes de FAST.
- [ ] 1.8 **Auditoría de cierre**.

## Fase 2 — Análisis técnico (corrección e integración de `tecnica`)

- [ ] 2.1 Corregir la beta falsa (el SPY era una copia de la propia acción en `demo.py`).
- [ ] 2.2 Conectar las secciones que hoy salen vacías (`trend`, `momentum`, `volatility`, `volume`, `gap_risk`, `relative_strength`).
- [ ] 2.3 Arreglar `requirements.txt` (codificación mixta, falta `ta`) y sacar `__pycache__` de git.
- [ ] 2.4 Integrar como módulo `src/technical/` de federales, con caché local de Twelve Data.
- [ ] 2.5 Alimentar el plan de entrada con el `maximum_acceptable_price` que produce DEEP.
- [ ] 2.6 **Auditoría de cierre**.

## Fase 3 — Interfaz, portfolio, watchlist y diario

- [ ] 3.1 Ampliar la base de datos local (Fase 0.10) con portfolio, watchlist y diario.
- [ ] 3.2 Interfaz Streamlit como capa fina sobre la librería.
- [ ] 3.3 Watchlist (entrada desde FAST/DEEP o manual).
- [ ] 3.4 Portfolio: posiciones, rentabilidad en EUR y USD, comparación con índice, dividendos, exposición por sector y concentración.
- [ ] 3.5 Diario de inversión: tesis, entrada, criterios de debilitamiento, estado de la tesis e histórico de cambios.
- [ ] 3.6 **Auditoría de cierre**.

## Fase 4 — Estrategias

- [ ] 4.1 La estrategia como objeto único que configura el resto de etapas (DEEP, tamaño de posición, venta, alertas). El filtro y el score por estrategia quedan hechos en la Fase 0.9.
- [ ] 4.2 Asistente para que el usuario defina o ajuste una estrategia.
- [ ] 4.3 **Auditoría de cierre**.

## Fase 5 — Noticias, seguimiento y calendario

- [ ] 5.1 Fuentes: 8-K, Form 4 (insiders), 13D/G, resultados trimestrales (EDGAR) + noticias gratuitas.
- [ ] 5.2 Filtro de relevancia frente a la tesis (no feed completo).
- [ ] 5.3 Actualización del estado de la tesis en el diario al publicarse resultados o noticias materiales.
- [ ] 5.4 Resumen semanal.
- [ ] 5.5 Calendario: resultados, dividendos y fechas relevantes.
- [ ] 5.6 **Auditoría de cierre**.

## Fase 6 — Registro del motor

- [ ] 6.1 Seguimiento de las empresas puntuadas por FAST y valoradas por DEEP frente a un índice.
- [ ] 6.2 Comparar supuestos de DEEP con los resultados reales publicados (calibración).

## Backlog (sin fecha)

- Descarga incremental de precios (hoy 6,5 min al día con Yahoo, con reintentos).
- Inspección de los 6-K de emisores extranjeros (solo si se decide ampliar el alcance fuera de EE. UU.).

- Fiscalidad española básica (FIFO, regla de los dos meses).
- Uso compartido con amigos: instalación sencilla, cada uno con sus propias claves gratuitas.
