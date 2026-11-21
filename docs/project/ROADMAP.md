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

## Fase 0.7 — Diagnóstico integral de FAST  ← PRIORIDAD ACTUAL

Objetivo: **encontrar de una vez todo lo que falta por cerrar en FAST** antes de corregir nada más. Revisión de cada etapa (universo, datos de mercado, extracción, métricas, filtro, perfiles, score, cobertura, selección para DEEP, salidas): qué datos usa, si se obtienen todos los que existen en la fuente (y, si faltan, demostrar que es porque no vienen), en qué se basa cada decisión, qué reglas no discriminan y qué contradicciones internas hay. Incluye si el marco de estrategias permite definir una estrategia small completa (filtro y score) solo con configuración. Sin cambios de código: un único documento con los hallazgos, sus decisiones y el plan de la fase siguiente. Prompt: `docs/project/prompts/fase0_7_diagnostico_fast.md`.

Problemas ya conocidos que entran en el diagnóstico (no se arreglan por separado):
- Extracción de intereses y deuda en la serie anual (24 empresas sin gasto por intereses); FCFS, AROC y KLAC sin beneficio operativo.
- Integridad contable: da 90 a casi todas y pesa la mitad de la dimensión de gobierno.
- Extracción de distress sin validar con casos reales (hallazgo 11; p. ej., el "Chapter 11" de AMD).
- Etiquetas antiguas en las salidas (hallazgo 33) y umbrales escritos en plantillas de informes.
- Dos motores de reglas del filtro (árbol declarativo en mid/large y `rules_v1` en small).
- Arquetipo económico del enriquecimiento sin sector; rama muerta de emisores extranjeros en el adaptador.
- Librería que altera métricas al cambiar versiones de pandas o edgartools (hallazgo 2).

## Fase 0.8 — Correcciones finales de FAST

Aplicar lo decidido en el diagnóstico de la 0.7, en una sola fase, y dar FAST por terminado. Alcance según el documento de la 0.7.

## Fase 0.9 — Base de datos local (propuesta)

Objetivo: un único almacén local (SQLite, librería estándar) donde quede lo que el usuario consulta y lo que se acumula en el tiempo: empresas (por CIK), ejecuciones con su procedencia, resultados de FAST por ejecución y selección para DEEP. DEEP escribirá en ella desde el principio, y las fases 3 y 6 añadirán sus tablas. Las cachés y descargas siguen siendo ficheros. Solo se crean las tablas que algo usa ya. Alcance a confirmar con el usuario antes de encargarla.

## Fase 1 — DEEP (valoración por escenarios)

- [ ] 1.1 Diseño corto de DEEP (1 documento): entradas desde FAST, supuestos por escenario, perfil de LLM de cada pasada (hallazgo 20), DCF, DCF inverso, métrica de asimetría, salida. Política de tasa de descuento única: unifica también las tres hipótesis de coste de capital de FAST (filtro 4,0 % + 5,0 %; enriquecimiento 4,5 % + 4,42 %; referencia ROIC 8,5 %). Un "sin distress" de FAST no es evidencia documental hasta validar la extracción (hallazgo 11).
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

- [ ] 3.1 Ampliar la base de datos local (Fase 0.9) con portfolio, watchlist y diario.
- [ ] 3.2 Interfaz Streamlit como capa fina sobre la librería.
- [ ] 3.3 Watchlist (entrada desde FAST/DEEP o manual).
- [ ] 3.4 Portfolio: posiciones, rentabilidad en EUR y USD, comparación con índice, dividendos, exposición por sector y concentración.
- [ ] 3.5 Diario de inversión: tesis, entrada, criterios de debilitamiento, estado de la tesis e histórico de cambios.
- [ ] 3.6 **Auditoría de cierre**.

## Fase 4 — Estrategias

- [ ] 4.1 La estrategia como objeto único que configura todas las etapas (filtro, scoring, DEEP, tamaño de posición, venta, alertas). Parte de la estrategia ya desacoplada en la Fase 0.5.
- [ ] 4.2 Estrategia small completa (filtro y score), definida por el usuario y aplicada solo con configuración si el diagnóstico de la 0.7 lo hace posible.
- [ ] 4.3 Asistente para que el usuario defina o ajuste una estrategia.
- [ ] 4.4 **Auditoría de cierre**.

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
