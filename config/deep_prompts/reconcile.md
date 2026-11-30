Concilia el nuevo análisis DEEP hecho a ciegas frente al análisis anterior de **{company} ({ticker})** en la estrategia **{strategy_id}**.

- Análisis anterior: #{prev_id} (fecha de corte {prev_cutoff})
- Análisis nuevo (a ciegas): #{new_id} (fecha de corte {new_cutoff})

## Diferencias calculadas por Python (deterministas)
{diff_summary}

## Documentos y eventos nuevos desde {prev_cutoff}
{new_events}

## Evidencia nueva extraída de documentos posteriores a {prev_cutoff}
{new_evidence}

Devuelve un único objeto JSON con exactamente esta estructura:
{{
  "headline_shift": "Resumen directo en 1–2 frases en español llano de qué ha cambiado (o si el fondo de la tesis sigue intacto).",
  "verdict": "mejora | sin_cambios_materiales | deterioro | cambio_de_criterio",
  "changes": [
    {{
      "area": "valoracion | supuestos | peligros | fortalezas | hitos | preguntas",
      "change": "Qué cambió exactamente según Python.",
      "cause": "Por qué cambió según la evidencia nueva, o aviso honesto de que no hay hecho nuevo que lo explique.",
      "grounded_in_new_evidence": true,
      "evidence": ["F1"]
    }}
  ],
  "unexplained_shifts": [
    "Si algún cambio material no tiene respaldo en los documentos nuevos, indícalo aquí (lista vacía [] si todo está respaldado)."
  ]
}}
