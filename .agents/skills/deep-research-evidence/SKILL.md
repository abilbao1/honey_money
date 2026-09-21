---
name: deep-research-evidence
description: >-
  Structures deep qualitative company research into a verifiable evidence ledger traced to primary sources across a 6-level hierarchy, strictly enforcing non-actionability.
  Use when tasks involve Deep Research, company research, evidence ledger, source hierarchy, primary source verification, claim verification, bull case, bear case, falsifiable thesis, or mosaic theory.
---

# Deep Research Evidence

## Responsabilidad
Estructurar la investigación cualitativa profunda de empresas elegibles como un **ledger de afirmaciones verificables** con trazabilidad estricta a fuentes primarias, diferenciando inequívocamente entre hechos demostrables, inferencias analíticas y opiniones de terceros.

## Jerarquía Obligatoria de Fuentes
Toda afirmación material incluida en un reporte de Deep Research debe clasificarse y ponderarse según los 6 niveles formales de [source_hierarchy_matrix.json](./resources/source_hierarchy_matrix.json):

1. **Nivel 1 — SEC Statutory Filings**: 10-K, 10-Q, 8-K, Proxy DEF 14A, Form 4. Máxima confianza probatoria ($1.0$).
2. **Nivel 2 — Divulgaciones Oficiales de la Empresa**: Transcripciones oficiales de earnings calls, presentaciones de Investor Day, cartas a accionistas ($0.85$).
3. **Nivel 3 — Agregadores Financieros Estructurados**: Datos estandarizados vía APIs (FMP, SEC-API) ($0.70$).
4. **Nivel 4 — Entes Reguladores y Tribunales**: Dockets judiciales (PACER), decisiones de agencias antimonopolio (FTC, DOJ) ($0.60$).
5. **Nivel 5 — Prensa Financiera Contrastada**: Reuters, Bloomberg, WSJ, FT. Requiere contraste independiente ($0.40$).
6. **Nivel 6 — Análisis Sell-Side y Terceros**: Informes de corretaje, blogs del sector. Mínima confianza probatoria ($0.20$); prohibido como base única para hechos financieros.

## Estructura Requerida del Informe (17 Secciones Canónicas)
Todo reporte final de Deep Research debe contener sin excepción las 17 secciones completas:
1. `Executive Identity & Snapshot`
2. `Business Model & Revenue Architecture`
3. `Unit Economics & Cost Structure`
4. `Competitive Moat & Durability Assessment`
5. `Capital Allocation Track Record`
6. `Management Quality & Incentives`
7. `Growth Engines & Market Opportunity`
8. `Financial Statement Integrity & Accounting Quality`
9. `Downside Risks & Structural Vulnerabilities`
10. `Bear Case (Thesis Adversary)`
11. `Bull Case (Upside Optionality)`
12. `Falsifiable Thesis & Key Variables to Track`
13. `Regulatory, Legal & Environmental Exposure`
14. `Valuation Multiples & Historical Context`
15. `Reverse DCF / Market Expectations Implied`
16. `Synthesis & Conviction Matrix`
17. `Evidence Ledger & Audit Trail`

## Prohibiciones Estrictas
- **No emitir recomendaciones**: Queda terminantemente prohibido calificar como Buy, Sell o Hold.
- **No calcular ni emitir Investment Score**: El motor de Investment Score permanece bloqueado.
- **No rankear ni ordenar entidades para cartera**: No se permite ranking de inversión relativo entre empresas.
- **No ejecutar acciones de cartera**: Cero rebalanceo, asignación de pesos o generación de órdenes.
- **Invariante de Acción**: `research_actionable = false` en todo momento y artefacto.

## Salida Estándar
```json
{
  "entity": {
    "cik": "0000789019",
    "ticker": "MSFT",
    "legal_name": "MICROSOFT CORP"
  },
  "research_cutoff": "2026-09-18T00:00:00Z",
  "evidence_ledger_summary": {
    "total_claims": 42,
    "level_1_claims": 28,
    "level_2_claims": 10,
    "level_3_to_6_claims": 4,
    "unverified_claims": 0
  },
  "sections_completed": 17,
  "falsifiable_thesis": {
    "core_thesis": "Commercial Cloud operating margin durable above 42% driven by enterprise Azure workloads and Copilot cross-sell.",
    "disconfirmation_triggers": [
      "Azure revenue growth decelerating below 18% YoY for 2 consecutive quarters",
      "Cloud gross margin contracting more than 250 bps YoY due to compute capex depreciation"
    ],
    "monitoring_cadence": "QUARTERLY_10Q"
  },
  "research_actionable": false,
  "consumer_authorization": "RESEARCH_ONLY"
}
```

## Recursos
- [source_hierarchy_matrix.json](./resources/source_hierarchy_matrix.json) — Matriz completa de los 6 niveles probatorios.
- [evidence_ledger_schema.json](./resources/evidence_ledger_schema.json) — Esquema JSON formal del ledger de afirmaciones.
