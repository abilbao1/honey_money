Fecha de corte: {cutoff}

## 1. Situación determinista calculada por Python
{summary_block}

## 2. Marcadores disponibles (úsales tal cual, con llaves, para cualquier cifra o umbral)
{markers_block}

## 3. Titulares recientes descargados de Finnhub (hasta {cutoff})
{headlines_block}

## Tarea
Devuelve un único JSON con exactamente esta estructura:
{{
  "plain_reading": "Un párrafo de 3 a 5 frases en español llano conectando los tipos, el crédito (incluyendo si hay salto rápido), el VIX, la posición del S&P 500 y la orientación de dinero nuevo. Usa solo marcadores {{M:...}} para cualquier cifra.",
  "events_and_risks": [
    {{
      "event": "Título corto del evento o foco de riesgo visto en los titulares (en español, sin inventar cifras fuera de marcadores)",
      "why_it_matters": "1 o 2 frases explicando cómo podría afectar al clima de mercado (tipos, energía, crédito, volatilidad o sectores). Deja claro que es contexto informativo, no una señal definitiva.",
      "evidence": ["N1"]
    }}
  ],
  "scenario_triggers": [
    "2 a 4 condiciones concretas, usando marcadores de umbrales {{M:th_...}}, que indicarían que el escenario actual está cambiando a mejor o a peor."
  ]
}}

Criterios de calidad:
- En `plain_reading`, traduce la jerga financiera al español cotidiano (por ejemplo, explica en pocas palabras por qué un diferencial High Yield subiendo rápido importa incluso antes de entrar en estrés).
- En `events_and_risks`, selecciona como mucho {max_events} focos verdaderamente relevantes para mercados, economía, política monetaria, energía, aranceles, geopolítica o grandes sectores. Agrupa titulares que hablen del mismo tema en un solo bloque con varias citas `["N...", "N..."]`. Descarta ruido no financiero. No metas cifras sacadas de los titulares si no están en un marcador `{{M:...}}` (redacta la idea sin cifras).
- En `scenario_triggers`, incluye tanto qué confirmaría un deterioro mayor (por ejemplo, crédito pasando de `{{M:th_hy_tense}}` o VIX en `{{M:th_vix_panic}}`) como qué aliviaría la tensión (por ejemplo, tipos reales bajando de `{{M:th_real_high}}` o el S&P 500 recuperando la media de 200 sesiones).
