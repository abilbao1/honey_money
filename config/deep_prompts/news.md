TAREA: tono de la prensa sobre {company} ({ticker}) en el año anterior a {cutoff}. Hay {n} titulares, del más reciente al más antiguo.

TITULARES:
{headlines}

Agrupa los titulares en 3 a 6 temas (por ejemplo: resultados, competencia, dirección, producto, regulación, operaciones corporativas) y di el tono de cada tema para el negocio, no para la cotización. Ignora los titulares que solo hablan del movimiento de la acción o que son listas genéricas de valores.

Responde con este JSON:
{{
 "overall": "positivo|negativo|neutro|mixto",
 "summary": "2-3 frases sobre lo que dice la prensa",
 "themes": [{{"theme": "...", "tone": "positivo|negativo|neutro", "text": "una frase", "headlines": ["N1", "N7"]}}]
}}
