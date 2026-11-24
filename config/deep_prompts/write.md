TAREA: redacta la ficha de {company} ({ticker}), fecha de corte {cutoff}.

La ficha responde a diez preguntas que se hace un inversor antes de invertir, con un peligro principal en mente: la trampa de valor (barata, con buenos números históricos, pero perdiendo fuerza sin capacidad de revertirlo).

Ya decidido por el análisis (no lo cambies):
- diagnóstico del frenazo según la tesis: **{verdict}**;
- riesgo de trampa de valor según Python: **{risk}** ({reds} señales rojas en la lista de la trampa).

DATOS POR PREGUNTA (Python). Cada línea da el marcador, su valor ya formateado, el color y la referencia con la que juzgarlo:
{package}

TESIS (otro analista; sus cifras ya están en los datos de arriba, usa los marcadores):
{thesis}

ANTÍTESIS (pre-mortem):
{antithesis}

HECHOS LEÍDOS DE LOS DOCUMENTOS (cítalos como {{F<n>}}; no copies sus cifras):
{facts}

Responde con este JSON:
{{
 "summary": "resumen de {summary_sentences} frases: qué empresa es, por qué parece barata, el diagnóstico del frenazo y el riesgo principal",
 "diagnosis": "una sola frase que diga por qué el frenazo es {verdict}",
 "questions": {{
   "1": {{"text": "párrafo de presentación de {q1_sentences} frases: qué vende, a quién, por qué canales, dónde y cuánto pesa cada parte", "tone": "neutro"}},
   "2": {{"text": "{q_sentences} frases", "tone": "positivo|mixto|negativo"}},
   "3": {{...}}, "4": {{...}}, "5": {{...}}, "6": {{...}}, "7": {{...}}, "8": {{...}}, "9": {{...}}, "10": {{...}}
 }}
}}

Condiciones:
- Preguntas 2 a 10: de {q_sentences} frases cada una. Explican qué significa cada dato importante y por qué importa, comparándolo con su referencia.
- Pregunta 1: es la presentación de la empresa, no un juicio. Nombres legibles de segmentos, productos, canales y regiones (sin prefijos técnicos). Un cliente sin nombre se escribe «un cliente». La concentración de clientes no va aquí, va en la pregunta 7.
- Pregunta 4: qué descuenta el precio, qué cree el mercado y qué evidencia lo contradice o lo confirma.
- Pregunta 8: rentabilidad anual implícita de los escenarios y de qué depende el valor (solo el crecimiento y el margen; la tasa de descuento y el crecimiento terminal son iguales para todas las empresas).
- Pregunta 10: la rentabilidad anual implícita ponderada frente a la tasa exigida y el puesto entre las empresas analizadas en la misma fecha de corte.
- "tone" de cada pregunta según el color de Python: {tones}.
- Sin cifras escritas a mano: todas como marcadores de la lista de datos.
