TAREA: prueba de olfato sobre los escenarios ya calculados de {company} ({ticker}), fecha de corte {cutoff}.

Python ha calculado año a año los tres escenarios a partir de la tesis y la antítesis. Revisa si los números resultantes tienen sentido económico frente al negocio real:
1. ¿Los ingresos del año 1 del escenario normal quedan por debajo del ritmo actual o fuera de la guía sin una causa documentada? Si el normal implica vender menos que hoy sin motivo probado, hay que corregirlo.
2. ¿El ritmo de frenada (año 1 → año 5), el valor estimado frente al precio y frente al valor sin crecimiento, y el PER implícito (hoy y al valor estimado) son coherentes con la evidencia?
3. Si los supuestos ya pasan la prueba de olfato, confírmalo (`"keep": true`). Si detectas una incoherencia clara, corrige los supuestos **una sola vez** (`"keep": false`) con cita obligatoria.

PUNTO DE PARTIDA (Python):
{base}

REFERENCIAS DE COHERENCIA (Python):
{coherence_context}

ESCENARIOS CALCULADOS POR PYTHON:
{computed_table}

RESUMEN DE VALORACIÓN (Python):
{computed_summary}

SEÑALES (Python):
{signals}

HECHOS LEÍDOS DE LOS DOCUMENTOS:
{facts}

DATOS LEÍDOS:
{data}

Responde con este JSON:
{{
 "keep": true,
 "assessment": "2-4 frases: evaluación crítica de los ingresos año a año, el PER implícito y los valores calculados frente a la realidad del negocio",
 "adjustments": {{}},
 "evidence": ["S:...", "F..."]
}}

Condiciones:
- Si `"keep": true`, deja `"adjustments": {{}}` vacío.
- Si `"keep": false`, incluye en `"adjustments"` solo los escenarios que corriges (`"bear"`, `"base"` y/o `"bull"`), cada uno con `{{"year1_growth": ..., "half_life_years": ..., "fcf_margin": ..., "terminal_regime": null, "why": "...", "evidence": ["..."]}}` (pon `null` en los campos que no cambias; usa `"terminal_regime"` solo si la estrategia define regímenes terminales), manteniendo el orden estricto (bajista < normal < alcista en crecimiento compuesto de 5 años y en margen, `year1_growth` y régimen terminal no decrecientes).
- Cita únicamente identificadores que existen arriba (`S:...`, `F...`, `D...`) y respeta los porcentajes de la evidencia citada.
