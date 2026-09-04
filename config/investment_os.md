# Investment OS Architecture

El sistema Investment OS es una arquitectura multi-agente diseñada para procesar empresas, construir una tesis de inversión falsable y asignar un *Investment Score* mediante un flujo estructurado de revisión y validación.

## Pipeline Conceptual

### FASE 1: MECHANICAL SCREENING (Python)
- **Validator (Python):** Limpia, valida y etiqueta los datos iniciales.
- **Quantitative Engine (Python):** Calcula todas las métricas de rendimiento histórico (Business metrics), métricas de valoración preliminar, banderas rojas, sensibilidades básicas y "Cash Runway" sin intervención de LLM. Genera un baseline numérico impecable y determinista.

### FASE 2: FAST_VALUATION
Objetivo: Cribado preliminar rápido y eficiente. No recálculos, solo interpretación de baseline cuantitativo.
- **Context FAST Agent (LLM):** Añade contexto mínimo para el ranking. Explica los drivers financieros observados a partir de búsquedas limitadas.
- **Synthesizer FAST Agent (LLM):** Juez de paso. Interpreta los números y el contexto FAST para decidir si una empresa merece consumir los recursos de la Fase 3, asignándole una banda de prioridad y un resumen de debilidades/fortalezas.

### FASE 3: DEEP_RESEARCH
Objetivo: Tesis robusta, asimétrica y auditada para empresas priorizadas en FAST.
- **Deep Context & Thesis Agent (LLM):** Absorbe todo el análisis cualitativo y narrativo. Investiga completamente (SEC filings, transcripts, competidores, noticias) el historial de ejecución del management, el moat, los drivers de crecimiento futuro y construye la *Provisional Thesis* (una tesis falsable).
- **Valuation DEEP Agent (LLM):** Determina qué exige matemáticamente el precio en el mercado actual, proyecta múltiplos y modela resultados (Base/Bull/Bear).
- **Critical Review Agent (LLM):** *Thesis Adversary*. Consume la tesis provisional e intenta refutarla creando el "Strongest Defensible Bear Case". Genera *review findings*, detecta omisiones materiales y evalúa la supervivencia de la tesis.
- **Final Synthesizer Agent (LLM):** Aplica las reglas maestras de Scoring, consolida el debate entre el Crítico y el resto de la evidencia, y escupe el *Company Score* e *Investment Score* definitivos.

## Principios Centrales
1. **Separación de poderes:** Ningún agente creador de tesis puede validarla.
2. **Determinismo numérico:** Todo lo que pueda ser una fórmula matemática se hace en Python, no en un LLM.
3. **Restricción Adversarial:** Un agente no es pesimista por intuición. Debe basarse en *claims* con mecanismos causales y *evidence*.
4. **Data Contracts Estrictos:** El uso de Parquet y JSON schemas estandarizados previene alucinaciones y estandariza el traspaso entre agentes.
