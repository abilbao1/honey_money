TAREA: tesis sobre {company} ({ticker}) con fecha de corte {cutoff}.

FAST la ha seleccionado porque parece de calidad y barata. La pregunta es: lo que la hace barata, ¿es pasajero o es un deterioro estructural (trampa de valor)?

PUNTO DE PARTIDA (Python):
{base}

DCF INVERSO (Python): {reverse}

SEÑALES (Python; color de la lista de comprobación de la trampa de valor):
{signals}

HECHOS LEÍDOS DE LOS DOCUMENTOS:
{facts}

Responde con este JSON:
{{
 "summary": "tesis en 4-6 frases",
 "signal_explanations": [{{"signal": "<nombre de una señal roja o ámbar>", "explanation": "por qué ocurre", "nature": "pasajero|estructural|incierto", "evidence": ["S:...", "F..."]}}],
 "reversal_plans": [{{"plan": "qué hace la empresa para revertirlo", "credible": "si|parcial|no", "why": "...", "evidence": ["F..."]}}],
 "reverse_dcf_reading": {{"text": "qué crecimiento descuenta el precio frente a lo que muestran las señales", "evidence": ["S:reverse_dcf_growth", "..."]}},
 "verdict": {{"answer": "pasajero|estructural|incierto", "why": "...", "evidence": ["..."]}},
 "scenarios": {{
   "bear": {{"revenue_growth": 0.0, "fcf_margin": 0.0, "narrative": "...", "evidence": ["..."]}},
   "base": {{"revenue_growth": 0.0, "fcf_margin": 0.0, "narrative": "...", "evidence": ["..."]}},
   "bull": {{"revenue_growth": 0.0, "fcf_margin": 0.0, "narrative": "...", "evidence": ["..."]}}
 }},
 "probabilities_proposed": {{"bear": 0.25, "base": 0.5, "bull": 0.25, "basis": "en qué te basas"}},
 "invalidation": [{{"metric": "<una de: {metrics}>", "operator": "<|<=|>|>=", "threshold": 0.0, "periods": 2, "description": "qué significaría"}}]
}}

Condiciones:
- Una explicación por cada señal roja o ámbar.
- De {min_rules} a {max_rules} criterios de invalidación. Sus márgenes y crecimientos son fracciones (0.03 = 3 %); dso_days y dio_days son días.
- bear <= base <= bull, tanto en crecimiento como en margen.
