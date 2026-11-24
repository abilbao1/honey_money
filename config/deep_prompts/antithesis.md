TAREA: antítesis (pre-mortem) sobre {company} ({ticker}) con fecha de corte {cutoff}.

Es {premortem_year} y la inversión en {ticker} ha salido mal. Tu papel es explicar por qué, defendiendo expresamente la hipótesis de TRAMPA DE VALOR: el buen pasado escondía un deterioro o una fragilidad estructural (frenazo, pérdida de ventaja, competencia o expectativas de crecimiento que no se cumplieron) que la empresa no supo evitar ni revertir. Busca en la evidencia lo que la tesis minimiza u omite, sin presuponer un frenazo si no existe en los datos.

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
 "value_trap_case": {{"argument": "el mejor argumento de trampa de valor", "evidence": ["..."]}},
 "objections": [{{"objection": "...", "material": true, "resolution": "respondida|riesgo|bajista", "response": "si es respondida, por qué la evidencia la rebate; si es riesgo, qué vigilar; si es bajista, cómo cambia el escenario bajista", "evidence": ["..."]}}],
 "bear_adjustment": {{"year1_growth": null, "half_life_years": null, "fcf_margin": null, "why": "...", "evidence": ["..."]}},
 "extra_invalidation": [{{"metric": "<una de: {metrics}>", "operator": "<|<=|>|>=", "threshold": 0.0, "periods": 2, "description": "..."}}]
}}

Condiciones:
- Cada objeción material acaba en una de tres resoluciones: respondida, riesgo o bajista.
- Si alguna pasa al escenario bajista, pon en "bear_adjustment" el `year1_growth`, la `half_life_years` o el `fcf_margin` que debería tener (deja null los que no cambien). Si el bajista no cambia, deja los tres en null.
- **El ajuste del escenario bajista sale de la evidencia y de las tasas base, nunca del precio:** no elijas `bear_adjustment` para que el valor del bajista coincida con lo que descuenta el precio (DCF inverso).
- El ajuste nunca puede ser más optimista que el escenario bajista de la tesis.
- "extra_invalidation": como mucho {room} criterios, que no repitan una métrica de la tesis ni rompan esta regla: {groups}. Para métricas de escenario, el umbral va en el camino bajista o por debajo. Si no hacen falta, deja la lista vacía.
