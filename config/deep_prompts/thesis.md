TAREA: tesis sobre {company} ({ticker}) con fecha de corte {cutoff}.

FAST la ha seleccionado porque combina buena calidad y buen precio (puede deberse a un frenazo, a llevar tiempo infravalorada o a cotizar a un precio razonable con crecimiento esperado). La pregunta es si el negocio seguirá siendo bueno y si el mercado se equivoca o si es una trampa de valor (barata con buena historia, pero perdiendo fuerza sin capacidad de revertirlo).

{slowdown_note}

PUNTO DE PARTIDA (Python):
{base}

DCF INVERSO (Python): {reverse}

SEÑALES (Python; color de la lista de comprobación de la trampa de valor):
{signals}

TASAS BASE (Python, sobre todas las empresas de la SEC desde {first_year}, también las que dejaron de presentar informes):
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
 "disruption": [{{"vector": "qué podría desplazar a la empresa (tecnología, competidor, regulación, cliente)", "text": "cómo y con qué indicios", "evidence": ["F..."]}}],
 "signal_explanations": [{{"signal": "<nombre de una señal roja o ámbar>", "explanation": "por qué ocurre", "nature": "{verdicts}", "evidence": ["S:...", "F..."]}}],
 "reversal_plans": [{{"plan": "qué hace la empresa para revertirlo", "credible": "si|parcial|no", "why": "...", "evidence": ["F..."]}}],
 "reverse_dcf_reading": {{"text": "qué crecimiento descuenta el precio frente a lo que muestran las señales", "evidence": ["S:reverse_dcf_growth", "..."]}},
 "verdict": {{"answer": "{verdicts}|null", "headline": "la tesis en una frase de 30 palabras como máximo: por qué el precio y el negocio no cuadran (o sí cuadran) y qué tiene que pasar", "why": "razonamiento principal (si hay frenazo, por qué es temporal, incierto o estructural)", "evidence": ["..."]}},
 "scenarios": {{
   "bear": {{"revenue_growth": 0.0, "fcf_margin": 0.0, "narrative": "...", "evidence": ["..."]}},
   "base": {{"revenue_growth": 0.0, "fcf_margin": 0.0, "narrative": "...", "evidence": ["..."]}},
   "bull": {{"revenue_growth": 0.0, "fcf_margin": 0.0, "narrative": "...", "evidence": ["..."]}}
 }},
 "base_rate_justification": {{"<bear|base|bull>": {{"text": "solo para los supuestos que superan el percentil {justify_pct} de las tasas base: por qué esta empresa sí", "evidence": ["F..."]}}}},
 "bear_vs_price": {{"text": "solo si el bajista vale más que el precio: por qué el peor caso razonable es mejor que lo que descuenta el mercado", "evidence": ["S:reverse_dcf_growth", "..."]}},
 "probabilities_proposed": {{"bear": 0.25, "base": 0.5, "bull": 0.25, "basis": "en qué te basas"}},
 "invalidation": [{{"metric": "<una de: {metrics}>", "operator": "<|<=|>|>=", "threshold": 0.0, "periods": 2, "description": "qué significaría"}}],
 "signposts": {{
   "bear": [{{"metric": "...", "operator": "...", "threshold": 0.0, "periods": 2, "description": "qué indicaría que va hacia el bajista"}}],
   "base": [...],
   "bull": [...]
 }}
}}

Condiciones:
- Una explicación por cada señal roja o ámbar. Si no hay frenazo, no presupongas uno.
- "revenue_growth" es el crecimiento anual compuesto de los años 1-5; "fcf_margin", el margen (FCF − remuneración en acciones) del año 5. Son fracciones (0.03 = 3 %).
- Las tasas base limitan los supuestos. Un supuesto de crecimiento o de cambio de margen por encima del percentil {justify_pct} de su tasa base necesita una justificación con evidencia en "base_rate_justification"; por encima del percentil {reject_pct} se rechaza.
- De {min_rules} a {max_rules} criterios de invalidación (la antítesis puede añadir alguno más). Uno por métrica y sin redundancias: {groups}. Sus márgenes y crecimientos son fracciones; dso_days y dio_days son días.
- "signposts": de {signposts_min} a {signposts_max} señales medibles por escenario, con el mismo formato y las mismas métricas que la invalidación, una por métrica dentro de cada escenario. Deben poder distinguir hacia qué escenario va la empresa en los próximos trimestres.
- El DCF inverso es un cuarto escenario, «lo que descuenta el precio». Si tu escenario bajista es más optimista que él (vale más que el precio), explícalo en "bear_vs_price" con evidencia; si no, deja "bear_vs_price" en null.
- bear <= base <= bull, tanto en crecimiento como en margen.
- "moat.type": exactamente uno de la lista; "ninguna" si no la hay.
