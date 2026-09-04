# Investment OS

Investment OS es un pipeline de análisis e inversión fundamental sobre empresas cotizadas, coordinado mediante agentes de IA usando Antigravity.

## Arquitectura del Pipeline

1. **Mechanical Screening** (Externa): Preselección mecánica de ~50 empresas (input en `input/candidates.csv`).
2. **Data Validation** (Fase 1 de Agentes): Validación de warnings e inconsistencias de datos, priorizando fuentes fiables y descartando cuando no hay certidumbre.
3. **Fundamental Valuation** (Fase 2 de Agentes): Evaluación de calidad y valoración en paralelo (Company Score, Investment Score, Fair Value). Coordinado por un Orquestador.
4. **Deep Fundamental Analysis** (Futuro): Análisis cualitativo exhaustivo (noticias, insiders, management, catalizadores).
5. **Investment Committee** (Futuro): Decisión final de portfolio y position sizing.

## Estructura de Directorios

- `input/`: Archivos iniciales, incluyendo los candidatos a analizar (`candidates.csv`).
- `config/`: Documentación de arquitectura, reglas del sistema y contexto base (ver `config/investment_os.md`).
- `src/`: Lógica determinista implementada en Python.
- `agents/`: Entornos de los agentes (Validation, Orchestrator, Valuation).
- `data/`: Información estructurada procesada en distintas etapas (ej: empresas validadas, resultados de valoración).
- `logs/`: Registros detallados para asegurar la reproducibilidad y auditabilidad.

## Principios Básicos

- Preferir lógica Python determinista siempre que sea posible.
- Separar datos estructurados (JSON/CSV) de narrativa de los agentes.
- Mantener trazabilidad total: fuente, dato original, decisión del agente, y justificación.
- Mantener separada la calidad fundamental del negocio del atractivo de la valoración actual.
