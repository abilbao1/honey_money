Retomamos DEEP. Desde nuestra última conversación ha cambiado bastante y te pido que ajustes el enfoque antes de seguir.

## Qué ha cambiado

1. **El repositorio se ha limpiado (Fase 0).** Ya no existe la gobernanza antigua: no hay mandatos de Dirección, `current_state.json`, `director_decisions.jsonl`, sellos ni receipts. Tu diagnóstico anterior se hizo sobre el estado H4. Desde entonces hubo H5–H9, la ejecución canónica H8 de 2026-10-08 y la limpieza. **Vuelve a inspeccionar el repositorio antes de seguir.**
2. **Hay reglas nuevas para todas las sesiones.** Lee `AGENTS.md`, `docs/project/PROJECT_MEMORY.md` y `docs/project/ROADMAP.md` (Fase 1). Prevalecen sobre mi mensaje inicial cuando lo contradigan.
3. **Ya no hace falta ningún mandato.** Tu propuesta D1 (registrar un DEC para desbloquear DEEP) queda obsoleta: DEEP está autorizado y es la fase en curso.

## Ajustes a tu propuesta de arquitectura

- **Sin sellos ni hashes de artefactos.** La tesis no se "sella con hash" antes de la antítesis. Basta con guardarla como fichero y que la antítesis no la edite. Las revisiones futuras crean una versión nueva del fichero, sin más maquinaria.
- **Menos etapas.** Las 9 etapas con artefacto propio son demasiado para la v1. El esquema acordado es:
  1. **Intake:** lee la salida de FAST de la empresa: score, coberturas y avisos, con lo no evidencial marcado.
  2. **Paquete de fuentes:** 10-K, 10-Q, 8-K, DEF 14A y Form 4 desde EDGAR, guardados con su fecha de publicación y troceados.
  3. **Pasada 1 del LLM: investigación, tesis y supuestos.** Explica el negocio, el moat, la demanda, el management y los riesgos, y propone los supuestos de los escenarios bajista, normal y alcista (crecimiento, márgenes, reinversión, dilución…). Cada afirmación y cada supuesto llevan cita a la fuente y su tipo epistémico (hecho, declaración del management, inferencia, supuesto…).
  4. **Pasada 2 del LLM: abogado del diablo.** Construye la mejor antítesis defendible con evidencia. Cada contraargumento material acaba respondido, aceptado como riesgo o trasladado al escenario bajista. El resultado es la síntesis.
  5. **Valoración en Python:** DCF por escenario, DCF inverso, sensibilidad y precio objetivo.
  6. **Salida:** ficha comparable más contrato de seguimiento (supuestos centrales, métricas, invalidadores, catalizadores y fechas) para el futuro diario de inversión.
- **El LLM se ejecuta con modelos gratuitos a través de `src/llm`.** Hoy es Groq con gpt-oss-120b, y Qwen u otros como alternativa. Esto **sustituye a tu propuesta D3** de ejecutar las etapas en sesiones de Claude Code: DEEP tiene que poder ejecutarlo cualquier usuario con su clave gratuita. Diseña para un contexto limitado (troceo, resúmenes por sección) y para los límites de peticiones de los planes gratuitos.
- **El LLM nunca produce cifras finales.** Propone supuestos justificados; Python calcula.
- **Probabilidades por escenario: sí se permiten**, en contra de tu D7. Cada probabilidad debe explicar en qué se basa.
- **Métrica de comparación entre empresas:** la diferencia entre la caída del escenario bajista y la media de los escenarios normal y alcista, junto con el valor ponderado por probabilidades.
- **Validador mecánico del ledger:** sí, pero sencillo. Debe rechazar citas que no existen en el paquete de fuentes, fuentes posteriores al cutoff y cifras que no cuadran con los datos.
- **Uso:** la herramienta es para uso propio y de un grupo de amigos, no para publicación abierta. La separación entre lo público y lo privado sigue igual (tesis y datos privados en `data/`, fuera de git).

## Lo que se mantiene de tu propuesta

- El código hace lo mecánico y verificable, y el modelo hace el juicio.
- La tesis se somete a una antítesis y la síntesis alimenta la valoración.
- El ledger de evidencia lleva tipos epistémicos y respeta el cutoff.
- Primera vertical: **Fortinet (FTNT)**. Verifica primero que sigue siendo adecuada con los datos actuales de FAST, a partir de la ejecución canónica más reciente y no del run fixture 20261008_001.
- D5: el horizonte es explícito y justificado por escenario, sin uno universal.
- D6: DCF inverso, FCFF por escenario y un cruce con FCF yield. La SBC se trata como coste.
- D8: el score de FAST es informativo.
- D9: zonas de valoración y condiciones de revisión, sin órdenes de compra ni de venta.
- Sin transcripciones en la v1.

## Decisiones que necesito que me plantees

Plantéalas con tu recomendación; no las decidas tú:

- la política de tasa de descuento (WACC u otra) y la tasa terminal;
- qué parte de la valoración experimental que ya existe (`fast_valuation_scenarios`, `fast_wacc`, normalización FCFF) se reutiliza, si queda algo tras la limpieza;
- la taxonomía epistémica única: propón una sola y corta.

## Tu primera respuesta

Confirma los ajustes en pocas líneas. Después reinspecciona el repositorio limpio y presenta un diseño corto de DEEP v1 en `docs/deep/diseno_v1.md` (como mucho 2–3 páginas) con las decisiones pendientes. No programes hasta que lo apruebe. Cuando empieces a programar, hazlo en vertical: primero FTNT de extremo a extremo y de forma tosca; después, refinar.
