TAREA: redacta la ficha de {company} ({ticker}), fecha de corte {cutoff}.

La ficha responde a las diez preguntas que se hace un inversor antes de invertir, con un peligro principal en mente: la trampa de valor (barata, con buenos números históricos, pero perdiendo fuerza sin capacidad de revertirlo).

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
 "intro": "pregunta 1 (¿qué negocio es y qué lo mueve?), de {intro_sentences} frases: qué vende, a quién, por qué canales, dónde, cuánto pesa cada parte, de dónde viene su crecimiento y de qué depende (sin repetir la tesis, el precio ni el riesgo principal)",
 "questions": {{
   "2": {{"text": "{q_sentences} frases", "tone": "positivo|mixto|negativo"}},
   "3": {{...}}, "4": {{...}}, "5": {{...}}, "6": {{...}}, "7": {{...}}, "8": {{...}}, "9": {{...}}, "10": {{...}}
 }}
}}

Condiciones:
- "headline": una sola frase con la tesis principal (sale de la pregunta 4). No hay resumen aparte. Nunca uses la etiqueta «Diagnóstico del frenazo» aquí.
- "intro": es la **pregunta 1** («1. ¿Qué negocio es y qué lo mueve?»), de {intro_sentences} frases y sin color. Presenta el negocio con nombres legibles de segmentos, productos, canales y regiones (sin prefijos técnicos). Un cliente sin nombre se escribe «un cliente». No repitas aquí la tesis, por qué cumple los criterios, el precio ni el riesgo principal (ya van en la cabecera y en las preguntas 3, 4 y 7). La concentración de clientes va en la pregunta 7. Omite cifras que no aporten (por ejemplo, si apenas compra empresas no escribas un «0,00»).
- Preguntas 2 a 10: de {q_sentences} frases cada una. Explican qué significa cada dato importante y por qué importa, comparándolo con su referencia.
- Pregunta 4: qué descuenta el precio, qué cree el mercado y qué evidencia lo contradice o lo confirma.
- Pregunta 5: {q5_slowdown_rule}
- Pregunta 8: rentabilidad anual implícita de los escenarios (indicando año 1 y ritmo de frenada cuando exista) y de qué depende el valor (solo el crecimiento y el margen; la tasa de descuento y el crecimiento terminal son iguales para todas las empresas). Si hay margen de caja de mantenimiento ({{R:maintenance_fcf_margin}}), menciónalo como dato informativo si aporta.
- Pregunta 9: menciona las reglas de invalidación, los hitos de confirmación (los del escenario normal y los del motor de la tesis) y las señales por escenario.
- Pregunta 10: la rentabilidad anual implícita ponderada frente a la tasa exigida y el puesto entre las empresas analizadas en la misma fecha de corte.{strategy_notes}
- "tone" de cada pregunta (2 a 10) según el color de Python: {tones}.
- Sin cifras escritas a mano: todas como marcadores de la lista de datos.
