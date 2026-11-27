TAREA (ESTIMACIÓN CIEGA — VÍA 1 ABAJO ARRIBA): estima el crecimiento de ingresos de {company} ({ticker}) para los próximos **2 años** (corte {cutoff}) usando **solo** la evidencia abajo arriba de esta petición.

Reglas de ceguera:
- NO tienes acceso a tasas base históricas, ni al sector agregado, ni al precio de la acción. No los supongas.
- Básate únicamente en el ritmo actual desestacionalizado, los segmentos XBRL (si cubren ≥ 85 %), la cartera/RPO, la guía oficial y los hechos sobre pedidos, contratos, volumen y precio.
- Presta especial atención a si los segmentos están en fases distintas (por ejemplo, un negocio nuevo acelerando frente a uno maduro estancado) o si el crecimiento reciente estuvo inflado por compras (M&A).

DATOS ABAJO ARRIBA (Python):
{bottom_up_numbers}

HECHOS LEÍDOS (negocio, resultados, guía, clientes):
{facts}

DATOS LEÍDOS (guía, precio/volumen, aportación de compradas):
{data}

Responde con este JSON:
{{
 "year1_growth": 0.05,
 "year2_growth": 0.04,
 "range_y1_y2": {{"low": 0.01, "high": 0.08}},
 "segments_in_different_phases": false,
 "confidence": "alta|media|baja",
 "rationale": "3-4 frases explicando de dónde salen el año 1 y el año 2 (guía, ritmo actual, cartera, segmentos, orgánico vs M&A)",
 "evidence": ["S:...", "F...", "D..."]
}}

Condiciones:
- Todos los crecimientos son fracciones (0.05 = +5 %).
- Cita únicamente identificadores que existen arriba (`S:...`, `F...`, `D...`) y respeta los porcentajes de la evidencia citada.
