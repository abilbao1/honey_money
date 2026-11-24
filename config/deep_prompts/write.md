TAREA: redacta la ficha de {company} ({ticker}), fecha de corte {cutoff}.

La ficha responde a las preguntas que se hace un inversor antes de invertir, con un peligro principal en mente: la trampa de valor (barata, con buenos números históricos, pero perdiendo fuerza sin capacidad de revertirlo).

Ya decidido por el análisis (no lo cambies):
- {slowdown_status}
- riesgo de trampa de valor según Python: **{risk}** ({reds} señales rojas en la lista de la trampa).

DATOS POR PREGUNTA (Python). Cada línea da el marcador, su valor ya formateado en español, el color y la referencia con la que juzgarlo:
{package}

TESIS (otro analista; sus cifras ya están en los datos de arriba, usa los marcadores):
{thesis}

ANTÍTESIS (pre-mortem):
{antithesis}

HECHOS LEÍDOS DE LOS DOCUMENTOS (cítalos como {{F<n>}}; no copies sus cifras):
{facts}

Responde con este JSON:
{{
 "headline": "la tesis en una sola frase (sale de la pregunta 4): por qué el precio y el negocio no cuadran (o sí cuadran) y qué tiene que pasar",
 "intro": "párrafo único de apertura de {intro_sentences} frases que junta la presentación del negocio (qué vende, a quién, por qué canales, dónde y cuánto pesa cada parte) y el resumen (por qué cumple los criterios, qué descuenta el precio y el riesgo principal)",
 "questions": {{
   "2": {{"text": "{q_sentences} frases", "tone": "positivo|mixto|negativo"}},
   "3": {{...}}, "4": {{...}}, "5": {{...}}, "6": {{...}}, "7": {{...}}, "8": {{...}}, "9": {{...}}, "10": {{...}}
 }}
}}

Condiciones:
- "headline": una sola frase con la tesis principal (sale de la pregunta 4). Nunca uses la etiqueta «Diagnóstico del frenazo» aquí.
- "intro": de {intro_sentences} frases. Sustituye al resumen y a la pregunta 1 en un único párrafo fluido (sin repetir ideas). Usa nombres legibles de segmentos, productos, canales y regiones (sin prefijos técnicos). Un cliente sin nombre se escribe «un cliente». La concentración de clientes no va aquí, va en la pregunta 7. Omite cifras que no aporten (por ejemplo, si apenas compra empresas no escribas un «0,00»).
- Preguntas 2 a 10: de {q_sentences} frases cada una. Explican qué significa cada dato importante y por qué importa, comparándolo con su referencia.
- Pregunta 4: qué descuenta el precio, qué cree el mercado y qué evidencia lo contradice o lo confirma.
- Pregunta 5: {q5_slowdown_rule}
- Pregunta 8: rentabilidad anual implícita de los escenarios y de qué depende el valor (solo el crecimiento y el margen; la tasa de descuento y el crecimiento terminal son iguales para todas las empresas).
- Pregunta 10: la rentabilidad anual implícita ponderada frente a la tasa exigida y el puesto entre las empresas analizadas en la misma fecha de corte.
- "tone" de cada pregunta (2 a 10) según el color de Python: {tones}.
- Sin cifras escritas a mano: todas como marcadores de la lista de datos.
