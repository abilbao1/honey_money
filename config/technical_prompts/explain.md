Empresa: {ticker} ({company_name}) · Fecha de corte: {cutoff}

## 1. Resumen del plan determinista (Python)
{summary_block}

## 2. Marcadores disponibles (úsales tal cual, con llaves, para cualquier cifra o nivel)
{markers_block}

## Tarea
Devuelve un único JSON con exactamente esta estructura:
{{
  "executive_summary": "Un párrafo de 3 a 4 frases en español llano explicando la situación técnica actual, el encaje frente al precio máximo aceptable, el impacto del clima macro y por qué el plan propone este estado y tamaño de tramos. Usa solo marcadores {{T:...}} para cifras.",
  "execution_guidance": [
    "2 a 4 pasos concretos y claros sobre cómo seguir los tramos propuestos, qué vigilar antes de promediar o piramidar y dónde está la invalidación técnica."
  ],
  "main_risk_to_watch": "1 o 2 frases resumiendo el principal riesgo técnico, de evento o fundamental que conviene vigilar ahora."
}}
