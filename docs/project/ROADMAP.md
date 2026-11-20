# Roadmap

Lista de tareas en orden de prioridad. La mantiene la sesión central.
Las fases se ejecutan en orden; dentro de cada fase, las tareas también, salvo que se indique lo contrario.
Cada fase termina con una **auditoría de cierre** (ver `AGENTS.md`).

Estados: `[ ]` pendiente · `[~]` en curso · `[x]` hecha

---

## Fase 0 — Limpieza y auditoría de lo existente  ← PRIORIDAD ACTUAL

Objetivo: dejar FAST (filtro + motor de scoring) como un producto pequeño, legible y reproducible, sin la capa burocrática acumulada.

- [ ] 0.1 **Plan de limpieza detallado** (documento que revisa el usuario antes de tocar nada): inventario de cada carpeta y fichero clasificado como *producto* (se queda), *evidencia histórica* (se archiva) o *muerto* (se borra). Incluye criterio de verificación final.
- [ ] 0.2 Etiquetar en git el estado actual (`pre-cleanup`) para que nada se pierda.
- [~] 0.3 Retirar la gobernanza antigua: ~~`.agents/rules/`~~ (hecho), `.agents/agents/` y skills de sellado, `governance/` (current_state, director_decisions, receipts, audits), `data/seals/`, skills de sellado/reconciliación. Sustituidas por `AGENTS.md`.
- [ ] 0.4 Vaciar la raíz: los ~130 JSON/MD de auditorías, veredictos y manifiestos salen del árbol (quedan en el tag).
- [ ] 0.5 Consolidar código duplicado: `src/orchestration` vs `src/orchestrator`, `src/synthesizer`, `src/engine/audit` vs `src/engine/auditors`, scripts versionados (`run_*_v1`, `_v4_1`, `_v4_2`…), políticas superadas en `config/policies/`.
- [ ] 0.6 Un único punto de entrada (CLI) por etapa: `screen` (filtro) y `score` (motor).
- [ ] 0.7 Recortar tests: conservar los que prueban cálculos y comportamiento; eliminar los que prueban el proceso (hashes, sellos, manifiestos, gobernanza).
- [ ] 0.8 Inventario de la valoración ya existente (`fast_valuation_scenarios`, `fast_wacc`, normalización FCFF): qué sirve para DEEP.
- [ ] 0.9 Revisar el borrador `docs/deep/etapas_dossier_tesis_antitesis_sintesis_seguimiento_BORRADOR.md` frente a las decisiones de DEEP ya tomadas.
- [ ] 0.10 Resolver los hallazgos conocidos (detectados en la conversación previa de DEEP; verificar que siguen vigentes):
  - FAST: el componente `accounting_and_disclosure_integrity` devuelve 90 / UNQUALIFIED_CLEAN a todas las empresas sin leer ningún filing, y tiene un diccionario ticker→auditor codificado a mano. Es un problema metodológico: el usuario decide si se elimina o se implementa de verdad.
  - Distress: la cobertura "COMPLETE" solo significa que existe Company Facts; las señales documentales (8-K 1.03, going concern, auditor) no las produce ningún proceso.
  - El fichero de política `fast_scoring_v2_1_1.json` se declara `rc1` / no autorizado, mientras la gobernanza lo da por ratificado.
  - Referencias residuales a `../investment_os` (p. ej. `fast_wacc_loader.py`) y `sys.path.append` en `src/orchestration` y `src/orchestrator`.
  - Módulos no alcanzables desde los entrypoints: `src/orchestration`, `src/orchestrator`, `src/synthesizer`, `src/business`, `src/growth_moat` (y revisar `src/llm`, que DEEP sí usará).
- [ ] 0.11 **Auditoría de cierre**: FAST reproduce el resultado de la ejecución canónica H8 (2026-10-08) tras la limpieza; tests en verde; README actualizado.

## Fase 1 — DEEP (valoración por escenarios)

- [ ] 1.1 Diseño corto de DEEP (1 documento): entradas desde FAST, supuestos por escenario, DCF, DCF inverso, métrica de asimetría, salida.
- [ ] 1.2 Ingesta documental desde EDGAR (10-K, 10-Q, 8-K, Form 4) con troceo para modelos de contexto limitado.
- [ ] 1.3 Pasada 1 del LLM: supuestos por escenario (bajista / normal / alcista), cada uno justificado con cita a la fuente.
- [ ] 1.4 Motor en Python: DCF por escenario → valor por acción; DCF inverso (crecimiento implícito en el precio actual).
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

- [ ] 3.1 Base de datos local (SQLite) para portfolio, watchlist y diario.
- [ ] 3.2 Interfaz Streamlit como capa fina sobre la librería.
- [ ] 3.3 Watchlist (entrada desde FAST/DEEP o manual).
- [ ] 3.4 Portfolio: posiciones, rentabilidad en EUR y USD, comparación con índice, dividendos, exposición por sector y concentración.
- [ ] 3.5 Diario de inversión: tesis, entrada, criterios de debilitamiento, estado de la tesis e histórico de cambios.
- [ ] 3.6 **Auditoría de cierre**.

## Fase 4 — Estrategias

- [ ] 4.1 La estrategia como objeto único que configura todas las etapas (filtro, scoring, DEEP, tamaño de posición, venta, alertas).
- [ ] 4.2 Motor de scoring para *small asymmetry* (hoy solo tiene filtro).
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

- Fiscalidad española básica (FIFO, regla de los dos meses).
- Uso compartido con amigos: instalación sencilla, cada uno con sus propias claves gratuitas.
