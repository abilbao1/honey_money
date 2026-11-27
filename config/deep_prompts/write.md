TAREA: redacta la ficha de {company} ({ticker}), fecha de corte {cutoff}.

La ficha responde a las {n_questions} preguntas de la estrategia, con un peligro principal en mente: {danger_name} ({danger_hypothesis}).

Ya decidido por el análisis (no lo cambies):
- {slowdown_status}
- {danger_title_lower} según Python: **{risk}** ({reds} señales rojas en la lista de peligro).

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
 "headline": "la tesis en una sola frase: por qué el precio y el negocio no cuadran (o sí cuadran) y qué tiene que pasar",
 "intro": "pregunta 1 ({intro_title}), de {intro_sentences} frases: {intro_hint}",
 "questions": {{
   {question_keys_schema}
 }}
}}

Condiciones:
- "headline": una sola frase con la tesis principal. No hay resumen aparte. Nunca uses la etiqueta «Diagnóstico del frenazo» aquí.
- "intro": es la **pregunta 1** («1. {intro_title}»), de {intro_sentences} frases y sin color. Usa nombres legibles de segmentos, productos, canales y regiones (sin prefijos técnicos). Un cliente sin nombre se escribe «un cliente». No repitas aquí la tesis, por qué cumple los criterios, el precio ni el riesgo principal. Omite cifras que no aporten (por ejemplo, si apenas compra empresas no escribas un «0,00»).
- Preguntas 2 a {n_questions}: de {q_sentences} frases cada una. Explican qué significa cada dato importante y por qué importa, comparándolo con su referencia.
{question_instructions}
- "tone" de cada pregunta (2 a {n_questions}) según el color de Python: {tones}.
- Sin cifras escritas a mano: todas como marcadores de la lista de datos.
