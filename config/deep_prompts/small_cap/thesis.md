TAREA: tesis de asimetría small/micro cap sobre {company} ({ticker}) con fecha de corte {cutoff}.

{framing_intro}

En esta estrategia asumimos mayor riesgo que en `value_investing` o `mid_large`, y NO exigimos que la empresa sea ya madura ni plenamente rentable hoy: buscamos **asimetría real riesgo/beneficio a 2–4 años**. El valor surge cuando coinciden tres piezas: (1) crecimiento repetible (no un pico puntual ni comprado a golpe de deuda/acciones), (2) economía unitaria que escala al ganar tamaño (mira el margen bruto y el margen operativo **antes de I+D**, `S:pre_rnd_operating_margin_ttm`, para juzgar si las pérdidas actuales son inversión reversible o un negocio malo), y (3) un balance con colchón o pista de caja suficiente sin dilución abusiva ni SBC desproporcionada sobre el beneficio bruto (`S:sbc_to_gross_profit_ttm`).
Presta especial atención a las **fragilidades de empresa pequeña** (clientes ≥ 10 %, dependencia de 1–2 productos o proveedores, covenants, warrants/convertibles/ATM) y a los **catalizadores concretos a 1–3 años**.
**Regla clave de escenarios:** la asimetría solo es útil si el escenario **bajista** es honesto (que la escala no cuaje: frenazo brusco, margen estancado o negativo y compresión de múltiplo; nunca un −10 % tímido) y el **alcista** está anclado en evidencia (economía unitaria, margen pre-I+D y comparables sectoriales, nunca fantasía). Si en las referencias de coherencia aparece un aviso de «margen en pico», no ancles los escenarios normal ni bajista en ese máximo sin evidencia de cambio estructural. Si el margen FCF−SBC de partida es `≤ 0`, usa `S:reverse_dcf_implied_margin` (el margen año 5 que descuenta el precio) para leer qué exige hoy el mercado.

{slowdown_note}

PUNTO DE PARTIDA (Python):
{base}

DCF INVERSO (Python): {reverse}

REFERENCIAS DE COHERENCIA (Python):
{coherence_context}

ESTIMACIÓN DEL CRECIMIENTO POR 3 VÍAS INDEPENDIENTES (CIEGAS):
{growth_triangulation}

SEÑALES (Python; color de la lista de {danger_name}):
{signals}

TASAS BASE (Python, sobre todas las empresas de la SEC desde {first_year}, estratificadas por tamaño y crecimiento, también las que dejaron de presentar informes):
{base_rates}

HECHOS LEÍDOS DE LOS DOCUMENTOS:
{facts}

DATOS LEÍDOS Y COMPROBADOS (guía, extraordinarios, fechas, litigios, proveedores...; se citan como D<n>):
{data}

PRENSA DEL ÚLTIMO AÑO (titulares de Finnhub; contexto, se citan como N<n> solo en "market_view"):
{news}

Responde con este JSON:
{{
 "summary": "tesis en 4-6 frases centrada en la asimetría alcista frente al riesgo bajista y en el catalizador",
 "market_view": {{"belief": "qué cree el mercado, a partir del DCF inverso (o margen implícito si es prerrentable), los titulares y lo leído", "evidence": ["N...", "F..."]}},
 "market_test": [{{"claim": "una idea concreta de lo que cree el mercado", "verdict": "contradice|confirma", "text": "qué evidencia concreta la contradice o la confirma", "evidence": ["F...", "S:..."]}}],
 "moat": {{"type": "<uno de: {moat_types}>", "strength": "<{moat_strengths}>", "why": "en qué se ve (en small caps suele ser incipiente o nicho; sé honesto si es «ninguna»)", "evidence": ["F..."]}},
{extra_fields_json} "disruption": [{{"vector": "qué podría desplazar o ahogar a la empresa (competidor mayor, tecnología, cliente, regulación)", "text": "cómo y con qué indicios", "evidence": ["F..."]}}],
 "signal_explanations": [{{"signal": "<nombre de una señal roja o ámbar>", "explanation": "por qué ocurre", "nature": "{verdicts}", "evidence": ["S:...", "F..."]}}],
 "reversal_plans": [{{"plan": "qué hace la empresa para revertirlo", "credible": "si|parcial|no", "why": "...", "evidence": ["F..."]}}],
 "reverse_dcf_reading": {{"text": "qué exige hoy el precio: crecimiento implícito (S:reverse_dcf_growth y S:expectations_percentile) o, si el margen FCF−SBC actual es ≤ 0, margen año 5 implícito (S:reverse_dcf_implied_margin) frente al margen antes de I+D y la industria", "evidence": ["S:...", "F..."]}},
 "verdict": {{"answer": "{verdicts}|null", "headline": "la tesis en una frase de 30 palabras como máximo: por qué existe asimetría (o por qué no) y qué catalizador decide el desenlace", "why": "razonamiento principal (si hay frenazo, por qué es temporal, incierto o estructural)", "evidence": ["..."]}},
 "scenarios": {{
{scenarios_schema}
 }},
 "base_rate_justification": {{"<bear|base|bull>": {{"text": "solo para los supuestos cuyos años 2-5 o cambio de margen superan el percentil {justify_pct} de las tasas base: por qué esta empresa sí", "evidence": ["F..."]}}}},
 "coherence_justification": {{
   "run_rate": {{"text": "solo si los ingresos del año 1 normal quedan por debajo del ritmo actual: qué causa documentada explica vender menos que hoy", "evidence": ["F...", "S:..."]}},
   "guidance": {{"text": "solo si los ingresos o el BPA del año 1 del escenario normal se apartan más de un {guidance_dev_pct} del centro de la guía en vigor: por qué", "evidence": ["F...", "D..."]}},
   "history": {{"text": "solo si el crecimiento medio de 5 años del escenario normal supera el doble de la historia de 3 años o pasa de crecer a decrecer: por qué", "evidence": ["F...", "S:..."]}}
 }},
 "bear_vs_price": {{"text": "solo si el bajista vale más que el precio: por qué el peor caso razonable es mejor que lo que descuenta el mercado", "evidence": ["S:...", "F..."]}},
 "probabilities_proposed": {{"bear": 0.25, "base": 0.5, "bull": 0.25, "basis": "en qué te basas"}},
 "milestones": [{{"metric": "<métrica de la lista o segmento disponible>", "operator": "<|<=|>|>=", "threshold": 0.0, "periods": 2, "deadline": "YYYY-MM-DD", "connection": "qué supuesto del escenario normal no se cumpliría si este hito falla", "description": "descripción clara del hito de confirmación (12-24 meses)", "evidence": ["F...", "S:..."]}}],
 "invalidation": [{{"metric": "<una de: {metrics}>", "operator": "<|<=|>|>=", "threshold": 0.0, "periods": 2, "description": "qué significaría"}}],
 "signposts": {{
   "bear": [{{"metric": "...", "operator": "...", "threshold": 0.0, "periods": 2, "description": "qué indicaría que va hacia el bajista"}}],
   "base": [...],
   "bull": [...]
 }}
}}

Condiciones:
- Una explicación por cada señal roja o ámbar. Si no hay frenazo ni deterioro real, no presupongas una crisis (puedes dejar "reversal_plans" en [] y enfocar "market_view" en por qué el mercado infravalora la escala o la asimetría).
{extra_fields_rules}- {scenarios_rule}
- **El escenario bajista sale de la evidencia y de las tasas base, nunca del precio:** no suavices el bajista ni lo ajustes para que coincida con el precio.
- Orden estricto: bajista < normal < alcista en crecimiento compuesto de 5 años y en margen del año 5{year1_order_note}.
- Las tasas base son una comprobación (se comprueban los años 2–5 resultantes y el cambio de margen). Por encima del percentil {justify_pct} requiere justificación con evidencia en "base_rate_justification". El crecimiento no se rechaza automáticamente por encima del {reject_pct} (el cambio de margen sí).
- Coherencia del año 1 normal: si los ingresos del año 1 normal quedan por debajo del ritmo actual, si se apartan más de un {guidance_dev_pct} de la guía en vigor, o si el CAGR de 5 años normal supera el doble de la historia de 3 años (o cambia de crecer a decrecer), justifícalo con cita en "coherence_justification" (si no aplica, deja `{{}}`).
- "milestones": de {milestones_min} a {milestones_max} hitos del motor de la tesis (Python ya fija los hitos de ingresos, margen y guía del escenario normal). Cada uno usa una métrica de {milestone_metrics}, un `deadline` posterior al corte y como mucho a {milestones_max_months} meses (hasta {max_deadline}), `connection` y `evidence`. Si la métrica es de escenario ({scenario_metrics}), el umbral DEBE estar entre el escenario bajista y el normal. No repitas un criterio de invalidación con el signo cambiado.
- De {min_rules} a {max_rules} criterios de invalidación (la antítesis puede añadir alguno más). Uno por métrica y sin redundancias: {groups}. Sus márgenes y crecimientos son fracciones; dso_days y dio_days son días. Para métricas de escenario, el umbral de invalidación va en el camino bajista o por debajo.
- "signposts": de {signposts_min} a {signposts_max} señales medibles por escenario, con el mismo formato y las mismas métricas que la invalidación, una por métrica dentro de cada escenario, ordenadas bajista < normal < alcista (o inverso en días) y situadas en la banda de su escenario.
- Si tu escenario bajista vale más que el precio, explícalo en "bear_vs_price" con evidencia; si no, deja "bear_vs_price" en null.
- "moat.type": exactamente uno de la lista; "ninguna" si no la hay.
- Recuerda: jamás uses «comprar» ni «vender»; usa «cumple los criterios de la estrategia» o «rango de valor estimado».
