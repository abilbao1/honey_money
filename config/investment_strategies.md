# Investment OS - Strategy Framework

El sistema Investment OS no decide si una empresa es "genéricamente buena". Decide si una empresa encaja, al precio actual, en la estrategia seleccionada. 

Para evitar hardcodear reglas dentro de los prompts de los agentes, el sistema utiliza configuraciones estructuradas externas. Los agentes (Synthesizer FAST y Synthesizer DEEP) consumen estas reglas para determinar:
- Qué tipo de empresa buscamos.
- Qué variables tienen prioridad (ej. FCF Yield vs Cash Runway).
- Qué defectos son tolerables (ej. FCF negativo en Small Caps).
- Qué asimetría exigimos.

## Estrategias Activas

### 1. Mid/Large Compounders (`mid_large_compounder.json`)
- **Universo:** Market Cap ≥ 4.000M.
- **Objetivo:** Empresas consolidadas capaces de aumentar el valor económico por acción durante muchos años mediante crecimiento sostenible, ventajas competitivas defendibles, reinversión a retornos atractivos y asignación de capital razonable.
- **Foco Analítico:** ROIC, per-share growth, margin stability, moat.
- **Penaliza:** Crecimiento dependiente de adquisiciones, deterioro de FCF, dilución.

### 2. Small Cap Asymmetry (`small_cap_asymmetry.json`)
- **Universo:** 300M ≤ Market Cap < 4.000M.
- **Objetivo:** Empresas pequeñas con una vía creíble hacia una economía empresarial mucho mayor, supervivencia financiera suficiente y asimetría favorable.
- **Foco Analítico:** Product-market fit, cash runway, dilution, operating leverage.
- **Tolerancia:** Se permite FCF negativo y ROIC no significativo siempre que exista runway suficiente y scaling demostrado.

*(Nota: Empresas < 300M quedan reservadas para un framework de SPECIAL_SITUATION futuro).*
