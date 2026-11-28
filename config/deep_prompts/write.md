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
- "headline": una sola frase clara con la tesis principal. No hay resumen aparte. Nunca uses la etiqueta «Diagnóstico del frenazo» aquí.
- "intro": es la **pregunta 1** («1. {intro_title}»), de {intro_sentences} frases y sin color. Explica qué vende y cómo gana dinero con nombres legibles de marcas, productos, canales y regiones, usando como mucho las 2 o 3 cifras grandes que sitúan el tamaño y el peso principal (no recites cada subsegmento ni ceros). Un cliente sin nombre se escribe «un cliente». No repitas aquí la tesis, por qué cumple los criterios, el precio ni el riesgo principal.
- Preguntas 2 a {n_questions}: de {q_sentences} frases cada una. Prioriza **hilar la idea y explicar qué significa** sobre soltar cifras: usa como mucho **1 o 2 marcadores clave por pregunta** y remite mentalmente el detalle fino al documento extenso (`detalle/`). Evita jerga técnica («vida media de frenada», «desviación típica», «percentil 97», «menos -X de deuda neta») y no repitas en la pregunta 8 los números de la tabla de escenarios que aparece justo debajo.
{question_instructions}
- "tone" de cada pregunta (2 a {n_questions}) según el color de Python: {tones}.
- Sin cifras escritas a mano: las pocas cifras que incluyas van siempre como marcadores de la lista de datos.
