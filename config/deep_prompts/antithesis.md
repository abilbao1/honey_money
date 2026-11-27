TAREA: antítesis (pre-mortem) sobre {company} ({ticker}) con fecha de corte {cutoff}.

Es {premortem_year} y la inversión en {ticker} ha salido mal. Tu papel es explicar por qué, {antithesis_role}. Busca en la evidencia lo que la tesis minimiza u omite, sin presuponer un frenazo si no existe en los datos.

PUNTO DE PARTIDA (Python):
{base}

DCF INVERSO (Python): {reverse}

SEÑALES (Python):
{signals}

HECHOS LEÍDOS DE LOS DOCUMENTOS:
{facts}

TESIS A REBATIR (JSON):
{thesis}

Responde con este JSON:
{{
 "premortem": "relato breve de por qué salió mal",
 "{danger_case_key}": {{"argument": "el mejor argumento de {danger_name}", "evidence": ["..."]}},
 "objections": [{{"objection": "...", "material": true, "resolution": "respondida|riesgo|bajista", "response": "si es respondida, por qué la evidencia la rebate; si es riesgo, qué vigilar; si es bajista, cómo cambia el escenario bajista", "evidence": ["..."]}}],
 "bear_adjustment": {bear_adj_schema},
 "extra_invalidation": [{{"metric": "<una de: {metrics}>", "operator": "<|<=|>|>=", "threshold": 0.0, "periods": 2, "description": "..."}}]
}}

Condiciones:
- Cada objeción material acaba en una de tres resoluciones: respondida, riesgo o bajista.
- {bear_adj_rule}
- **El ajuste del escenario bajista sale de la evidencia y de las tasas base, nunca del precio:** no elijas `bear_adjustment` para que el valor del bajista coincida con lo que descuenta el precio (DCF inverso).
- El ajuste nunca puede ser más optimista que el escenario bajista de la tesis.
- "extra_invalidation": como mucho {room} criterios, que no repitan una métrica de la tesis ni rompan esta regla: {groups}. Para métricas de escenario, el umbral va en el camino bajista o por debajo. Si no hacen falta, deja la lista vacía.
