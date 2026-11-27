TAREA (ESTIMACIÓN CIEGA — VÍA 2 ARRIBA ABAJO + CURVA S): evalúa qué cuota de su sector cotizado en EE. UU. puede tener {company} ({ticker}) dentro de **5 años** (corte {cutoff}). Python calculará después la curva S logística exacta a partir de tus cuotas.

Reglas de ceguera:
- NO tienes acceso a la guía, ni al ritmo trimestral, ni a las tasas base históricas, ni al precio de la acción. No los supongas.
- Básate únicamente en el tamaño y crecimiento del sector cotizado SEC, la cuota actual de la empresa frente al líder del sector, y los hechos sobre ventaja competitiva, competencia, sustitución y riesgos.
- No inventes tamaños de mercado (TAM) de memoria: trabaja estrictamente sobre el sector cotizado SEC que da Python.

ESTRUCTURA DEL SECTOR COTIZADO SEC (Python):
{top_down_numbers}

HECHOS LEÍDOS (competencia, negocio, riesgos, inversión):
{facts}

Responde con este JSON:
{{
 "share_direction": "gana|mantiene|pierde",
 "target_share_5y": {{"bear": 0.04, "base": 0.05, "bull": 0.06}},
 "rationale": "3-4 frases explicando por qué la empresa debería ganar, mantener o perder cuota dentro de su sector en los próximos 5 años y qué techo de saturación tiene",
 "evidence": ["F..."]
}}

Condiciones:
- `target_share_5y` son fracciones de cuota sobre el sector cotizado (por ejemplo 0.05 = 5,0 % del sector), con orden `0 < bear <= base <= bull <= 0.90`.
- Cita únicamente identificadores `F...` que existen arriba y respeta los porcentajes de la evidencia citada.
