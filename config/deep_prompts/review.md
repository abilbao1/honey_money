TAREA: redacta la nota de revisión de {company} ({ticker}) a fecha de corte {cutoff} (análisis original del {analysis_cutoff}).

{prev}

Resultado decidido por Python (no lo cambies):
- Estado de la tesis: **{state}**
- Nivel de alerta de salida: **{level} · {label}** (causa: {cause})
- Motivo: {reason}
- Fuente del precio: {price_src}
- Camino esperado frente al real: {path_note}

MARCADORES DISPONIBLES (Python):
{markers}

Responde con este JSON:
{{
 "text": "texto de {sentences} frases explicando qué ha cambiado (o cuál es el punto de partida en la primera revisión) y por qué la tesis queda en estado {state} y nivel {level} ({label}), usando solo los marcadores de arriba para las cifras"
}}
