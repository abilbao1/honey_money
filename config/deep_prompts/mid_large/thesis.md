TAREA: tesis de compounder sobre {company} ({ticker}) con fecha de corte {cutoff}.

{framing_intro}

En esta estrategia buscamos compounders: empresas que pueden seguir creciendo durante años sin que baje la rentabilidad de lo que reinvierten. El valor lo crea un motor de tres piezas: pista para crecer, retorno alto de lo reinvertido (por encima del 10 % que exigimos) y una ventaja que protege ese retorno de la competencia; y dos condiciones: financiarlo sin destruir valor por acción (deuda, dilución, compras caras) y no pagar ya en el precio todo ese futuro. Evalúa explícitamente de dónde sale el crecimiento, si lo que reinvierte rinde, si puede defender precios y márgenes, cuánta pista queda, cuál de las cuatro formas de desgaste (fin de la pista, competencia y precios, reinversión que no rinde, crecimiento comprado o financiado) aparece o amenaza, y las fragilidades estructurales que los números solos no muestran (concentración de producto/patentes y vencimientos, ciclo de moda o mix de outlets/descuentos, dependencia de regulación o financiación pública, modelo comercial MLM/venta directa y picos puntuales de demanda o margen). Si en las referencias de coherencia aparece un aviso de «margen en pico», no ancles los escenarios en el margen máximo sin evidencia estructural. El riesgo típico de un compounder no es la quiebra sino que el crecimiento baje de lo que descuenta el precio: el escenario bajista combina frenazo y desinflado del múltiplo.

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
 "summary": "tesis en 4-6 frases",
 "market_view": {{"belief": "qué cree el mercado, a partir del DCF inverso, los titulares y lo leído", "evidence": ["S:reverse_dcf_growth", "N...", "F..."]}},
 "market_test": [{{"claim": "una idea concreta de lo que cree el mercado", "verdict": "contradice|confirma", "text": "qué evidencia concreta la contradice o la confirma", "evidence": ["F...", "S:..."]}}],
 "moat": {{"type": "<uno de: {moat_types}>", "strength": "<{moat_strengths}>", "why": "en qué se ve y si se está erosionando", "evidence": ["F..."]}},
{extra_fields_json} "disruption": [{{"vector": "qué podría desplazar a la empresa (tecnología, competidor, regulación, cliente)", "text": "cómo y con qué indicios", "evidence": ["F..."]}}],
 "signal_explanations": [{{"signal": "<nombre de una señal roja o ámbar>", "explanation": "por qué ocurre", "nature": "{verdicts}", "evidence": ["S:...", "F..."]}}],
 "reversal_plans": [{{"plan": "qué hace la empresa para revertirlo", "credible": "si|parcial|no", "why": "...", "evidence": ["F..."]}}],
 "reverse_dcf_reading": {{"text": "qué crecimiento descuenta el precio frente a la pista estimada y a lo que lograron empresas comparables (S:expectations_percentile)", "evidence": ["S:reverse_dcf_growth", "..."]}},
 "verdict": {{"answer": "{verdicts}|null", "headline": "la tesis en una frase de 30 palabras como máximo: por qué el precio y el negocio no cuadran (o sí cuadran) y qué tiene que pasar", "why": "razonamiento principal (si hay frenazo, por qué es temporal, incierto o estructural)", "evidence": ["..."]}},
 "scenarios": {{
{scenarios_schema}
 }},
 "base_rate_justification": {{"<bear|base|bull>": {{"text": "solo para los supuestos cuyos años 2-5 o cambio de margen superan el percentil {justify_pct} de las tasas base: por qué esta empresa sí", "evidence": ["F..."]}}}},
 "coherence_justification": {{
   "run_rate": {{"text": "solo si los ingresos del año 1 normal quedan por debajo del ritmo actual: qué causa documentada explica vender menos que hoy", "evidence": ["F...", "S:..."]}},
   "guidance": {{"text": "solo si los ingresos o el BPA del año 1 del escenario normal se apartan más de un {guidance_dev_pct} del centro de la guía en vigor: por qué", "evidence": ["F...", "D..."]}},
   "history": {{"text": "solo si el crecimiento medio de 5 años del escenario normal supera el doble de la historia de 3 años o pasa de crecer a decrecer: por qué", "evidence": ["F...", "S:..."]}}
 }},
 "bear_vs_price": {{"text": "solo si el bajista vale más que el precio: por qué el peor caso razonable es mejor que lo que descuenta el mercado", "evidence": ["S:reverse_dcf_growth", "..."]}},
 "probabilities_proposed": {{"bear": 0.25, "base": 0.5, "bull": 0.25, "basis": "en qué te basas"}},
 "milestones": [{{"metric": "<métrica de la lista o segmento disponible>", "operator": "<|<=|>|>=", "threshold": 0.0, "periods": 2, "deadline": "YYYY-MM-DD", "connection": "qué supuesto del escenario normal no se cumpliría si este hito falla", "description": "descripción clara del hito", "evidence": ["F...", "S:..."]}}],
 "invalidation": [{{"metric": "<una de: {metrics}>", "operator": "<|<=|>|>=", "threshold": 0.0, "periods": 2, "description": "qué significaría"}}],
 "signposts": {{
   "bear": [{{"metric": "...", "operator": "...", "threshold": 0.0, "periods": 2, "description": "qué indicaría que va hacia el bajista"}}],
   "base": [...],
   "bull": [...]
 }}
}}

Condiciones:
- Una explicación por cada señal roja o ámbar. Si no hay frenazo ni deterioro real, no presupongas una crisis (puedes dejar "reversal_plans" en [] y enfocar "market_view" en qué infravalora el precio: duración del crecimiento o normalización de la inversión).
{extra_fields_rules}- {scenarios_rule}
- **El escenario bajista sale de la evidencia y de las tasas base, nunca del precio:** no elijas el bajista para que su valor coincida con lo que descuenta el precio.
- Orden estricto: bajista < normal < alcista en crecimiento compuesto de 5 años y en margen del año 5{year1_order_note}.
- Las tasas base son una comprobación (se comprueban los años 2–5 resultantes y el cambio de margen). Por encima del percentil {justify_pct} requiere justificación con evidencia en "base_rate_justification". El crecimiento no se rechaza automáticamente por encima del {reject_pct} (el cambio de margen sí).
- Coherencia del año 1 normal: si los ingresos del año 1 normal quedan por debajo del ritmo actual, si se apartan más de un {guidance_dev_pct} de la guía en vigor, o si el CAGR de 5 años normal supera el doble de la historia de 3 años (o cambia de crecer a decrecer), justifícalo con cita en "coherence_justification" (si no aplica, deja `{{}}`).
- "milestones": de {milestones_min} a {milestones_max} hitos del motor de la tesis (Python ya fija los hitos de ingresos, margen y guía del escenario normal). Cada uno usa una métrica de {milestone_metrics}, un `deadline` posterior al corte y como mucho a {milestones_max_months} meses (hasta {max_deadline}), `connection` y `evidence`. Si la métrica es de escenario ({scenario_metrics}), el umbral DEBE estar entre el escenario bajista y el normal. No repitas un criterio de invalidación con el signo cambiado.
- De {min_rules} a {max_rules} criterios de invalidación (la antítesis puede añadir alguno más). Uno por métrica y sin redundancias: {groups}. Sus márgenes y crecimientos son fracciones; dso_days y dio_days son días. Para métricas de escenario, el umbral de invalidación va en el camino bajista o por debajo.
- "signposts": de {signposts_min} a {signposts_max} señales medibles por escenario, con el mismo formato y las mismas métricas que la invalidación, una por métrica dentro de cada escenario, ordenadas bajista < normal < alcista (o inverso en días) y situadas en la banda de su escenario.
- Si tu escenario bajista vale más que el precio, explícalo en "bear_vs_price" con evidencia; si no, deja "bear_vs_price" en null.
- "moat.type": exactamente uno de la lista; "ninguna" si no la hay.
