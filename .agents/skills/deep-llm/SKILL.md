---
name: deep-llm
description: Answers the pending LLM requests of DEEP (federales) written to data/deep/queue/*.request.json — document readings, news tone, theses, antitheses and the text of the page — playing the role of the configured LLM. Use after `federales deep` reports requests waiting for the skill deep-llm.
context: fork
---

# deep-llm: contestar la cola de peticiones de DEEP

DEEP (`federales deep`) no llama al LLM directamente cuando `DEEP_LLM_BACKEND=skill` (el valor por defecto). Deja cada petición en `data/deep/queue/<key>.request.json` y sigue. Tu trabajo es hacer exactamente lo que haría el modelo configurado: leer cada petición y escribir su respuesta. Python valida después las respuestas (citas literales, fechas, cifras); si fallan, vuelve a preguntar.

## Pasos

1. Lista las peticiones pendientes: `data/deep/queue/*.request.json` que no tengan su `<key>.response.json`.
2. Para cada una, lee el JSON. Tiene `stage`, `system` y `user`.
   - `system` son tus instrucciones.
   - `user` es la tarea con su documento o su evidencia.
3. Escribe `data/deep/queue/<key>.response.json` con **solo el objeto JSON** que pide la tarea. Sin texto alrededor ni bloques de código. UTF-8.
4. Al terminar, informa en una línea: cuántas peticiones has contestado y de qué tipo (lectura, tesis, antítesis, redacción).

No toques nada más: ni la base de datos, ni el código, ni las peticiones. No ejecutes `federales`.

## Reglas que no se negocian

- **Solo la información de la petición.** No uses lo que sepas de la empresa, de su cotización ni de noticias. Si algo no está en el texto o en la evidencia, no existe.
- **Lecturas (`stage` empieza por `reading:`):**
  - cada `quote` se copia carácter a carácter del FRAGMENTO, en inglés;
  - entre 15 y 300 caracteres;
  - si recortas, une las partes literales con `...`;
  - una cita que no esté en el texto se descarta;
  - además de `facts`, rellena `data` con los datos de tipo fijo que pida la petición (guía, BPA ajustado, extraordinarios, fechas, litigios...). Las cifras de cada dato deben estar escritas en su cita; los importes, en dólares completos.
- **Tesis y antítesis (`thesis:` o `antithesis:`):**
  - cada afirmación cita en `evidence` identificadores que existen en la petición: `F<n>` para hechos, `D<n>` para datos leídos, `S:<nombre>` para señales; los titulares `N<n>` solo en `market_view`;
  - los porcentajes que escribas deben ser los de la evidencia citada;
  - no calcules valores ni precios objetivo: solo los supuestos que pida el esquema de la estrategia (`year1_growth`, `half_life_years` y `fcf_margin` en modo con frenada, o `revenue_growth` y `fcf_margin` en modo constante; crecimientos y márgenes como fracciones, vida media en años);
  - **bloques obligatorios de la estrategia** (por ejemplo, `pricing_power`, `value_focus`, `growth_synthesis` y, cuando hay fuerte inversión en expansión, `reinvestment_quality` en `value_investing`; `growth_engine`, `pricing_power`, `reinvestment_return`, `runway`, `growth_synthesis`, `engine_wear` y `structural_fragilities` en `mid_large`; `growth_engine` con `repeatability`, `unit_economics_scale`, `runway`, `growth_synthesis`, `fragility_checks` y `catalysts` en `small_cap`): rellena cualquier bloque extra que aparezca en el JSON pedido por la petición con cita obligatoria;
  - **peticiones ciegas de crecimiento (`growth_bu:` y `growth_td:`):** respeta estrictamente la ceguera de cada vía. En `growth_bu:` estima Años 1–2 usando **solo** el ritmo actual, segmentos XBRL (≥ 85 % cobertura), cartera/RPO, guía y contratos (nunca tasas base ni precio). En `growth_td:` estima cuotas de mercado a 5 años dentro del sector cotizado SEC usando **solo** la estructura del sector y hechos de competencia/ventaja (nunca guía, tasas base, TAM de memoria ni precio). Después, en la tesis, explica en `growth_synthesis` qué vía pesa más, cómo resuelves la discrepancia y en qué datos anclas el `terminal_growth` numérico de cada escenario (`bear <= base <= bull`, sin 2,5 % automático);
  - **recuperación (`recovery_growth`, solo si el esquema lo pide):** si el año 1 es atípico (bache pasajero o pico), el ritmo al que vuelve a crecer el negocio desde el año 2, con evidencia; null si el año 1 ya es el ritmo normal. El bajista y el alcista son extremos plausibles, no variaciones pequeñas del normal;
  - **crecimiento del año 1 y vida media de la frenada:** el del año 1 (`year1_growth`) se estima con confianza a partir de lo que ya se sabe (ritmo actual desestacionalizado, guía en vigor, cartera contratada) y no puede quedar por debajo del ritmo actual ni fuera de la guía sin una causa citada en `coherence_justification`. Después propones la **vida media** (`half_life_years`: años que tarda en reducirse a la mitad el exceso de crecimiento sobre el terminal) con evidencia: cartera, ventaja, tamaño del mercado, capacidad, competencia. No supongas que la empresa se comportará como las parecidas; las tasas base (estratificadas por tamaño y crecimiento) son una comprobación sobre los años 2–5, y si superan el p90 de su tramo se justifica con cita (el crecimiento ya no se rechaza automáticamente en p97). Atrévete donde la evidencia lo sostiene: un escenario normal pegado al precio o a la mediana, sin razón, no informa de nada;
  - no presupongas un frenazo si la señal de frenazo no está en ámbar ni en rojo, ni inventes una crisis si el negocio va bien (`reversal_plans` puede quedar en `[]`);
  - **el escenario bajista sale de la evidencia y de las tasas base, nunca del precio:** no elijas `year1_growth`, `half_life_years` ni `fcf_margin` del bajista (ni el `bear_adjustment` de la antítesis) para que su valor coincida con lo que descuenta el precio (el DCF inverso). Si el bajista vale más o menos que el precio, que sea consecuencia de la evidencia, no un objetivo;
  - en la antítesis, defiende de verdad la hipótesis de peligro que indica la petición (trampa de valor, agotamiento del crecimiento u otra según el perfil de `config/deep_strategies/`), sin hacer de abogado blando;
  - **coherencia con los tres caminos:** cada escenario es un camino de ingresos y margen. Los criterios de invalidación van en el camino bajista o por debajo, y las señales de cada escenario, dentro de su banda (bajista < normal < alcista). Si un supuesto se aparta del ritmo actual, de la guía, de la historia propia o de las tasas base más de lo que admite la petición, justifícalo con cita en el campo que se pida;
  - **hitos de la tesis** (1 o 2): Python ya fija los hitos del escenario normal (ingresos, margen y guía; descartando los que ya se cumplen con el ritmo actual). Tú añades solo los que concretan **el motor** de la tesis (un segmento, una región, el capital circulante, un margen…), cada uno con métrica de la lista, umbral, trimestres seguidos, fecha límite (posterior al corte, como mucho a 24 meses), cita y una frase que diga qué supuesto del escenario normal no se cumpliría si el hito falla. Si la métrica es del escenario (crecimiento total o márgenes), el umbral va entre el bajista y el normal. No repitas un criterio de invalidación con el signo cambiado.
- **Prueba de olfato (`smell_test:`):** tras calcular los escenarios año a año, Python te enseña ingresos frente al ritmo actual, valores frente al precio y al valor sin crecimiento, PER implícito y rentabilidades. Revisa si los números tienen sentido económico: si el escenario normal implica vender menos que hoy sin una causa documentada, o si el PER/valor resulta absurdo frente a la evidencia, corrige los supuestos **una sola vez** (`keep: false`) con cita en cada cambio y manteniendo el orden estricto; si los números cuadran con la evidencia, confirma `keep: true` con una valoración breve citada.
- **Diagnóstico del frenazo** (`verdict.answer` de la tesis y `nature` de cada señal): `temporal`, `incierto` o `estructural` cuando haya frenazo (señal en ámbar o rojo); si no hay frenazo, `verdict.answer` es `null`.
- **Redacción de la ficha (`write:`):**
  - **ideas primero, pocas cifras clave:** redacta en español claro y natural para alguien que no es economista, hilando causas y consecuencias; usa como mucho **1 o 2 cifras clave por pregunta** (el detalle completo queda en `detalle/`) y **no repitas en la pregunta de escenarios las cifras de la tabla de escenarios** que está justo debajo (su número depende de la estrategia: lo indica la petición);
  - **cero jerga sin traducir:** evita tecnicismos como «vida media de frenada», «desviación típica», «percentil 97 del 1A» o «menos -X de deuda neta» (di «tiene caja neta y sin deuda financiera»);
  - toda cifra que sí escribas va **solo como marcador** copiado de la petición (`{S:...}`, `{R:...}`, `{D<n>.campo}`); ningún número a mano, salvo años, fechas y nombres de documentos (10-K, 10-Q, 8-K, 1A);
  - las citas, como `{F<n>}` o `{D<n>}` detrás de la afirmación;
  - juzga cada dato solo con su referencia y nunca contradigas el color de Python (el `tone` debe ser uno de los admitidos para ese color);
  - no metas ceros ni cifras que no aporten (si no paga dividendo o no ha comprado empresas, dilo en palabras sin soltar un cero);
  - incluye el diagnóstico del frenazo dentro de la pregunta que la petición señala para el frenazo (la 5 en `value_investing`, la 4 en `mid_large`, la 4 en `small_cap`) **solo** cuando indique que hay señal de frenazo en ámbar o rojo; nunca en la cabecera;
  - `headline` es **la tesis** en una frase: por qué el precio y el negocio no cuadran (o sí cuadran) y qué tiene que pasar. No hay resumen aparte;
  - `intro` es **la pregunta 1** (¿qué negocio es y qué lo mueve?): presentación clara de la empresa (qué vende, por qué canales, dónde y cuál es su motor, con 2–3 cifras grandes como mucho). No repitas la tesis, el precio ni el riesgo principal: ya van en `headline` y en las preguntas 3, 4 y 7;
  - respeta el número de frases de cada parte (`headline`, `intro` y preguntas 2 a 10).
- **Conciliación (`reconcile:`):** tras un análisis rehecho a ciegas, explica cada cambio relevante frente al análisis anterior (supuestos, valores, colores, hitos) con cita de los documentos nuevos. Si un cambio no tiene una causa en lo nuevo, dilo; no lo justifiques a posteriori.
- **Revisiones (`review:`):** explica en 2–4 frases qué ha cambiado desde el análisis o la última revisión y por qué la tesis queda en el estado y el nivel de alerta que ha decidido Python. Las cifras van por marcadores, y no cambias ni discutes el estado ni el nivel. Es una alerta, no una recomendación: nunca «vender» ni «venta recomendada»; la decisión es del usuario.
- **Contexto de mercado (`macro:`):** traduce a español llano las cifras calculadas por Python (`plain_reading`), resume únicamente los focos macro/mercados relevantes de los titulares descargados de Finnhub citando `N<k>` en `evidence` (`events_and_risks`, descartando ruido no financiero) y lista 2–4 condiciones concretas de cambio de escenario (`scenario_triggers`). Toda cifra o umbral va exclusivamente como marcador `{M:...}` de la petición; cero números escritos a mano y nunca contradecir pesos ni alertas de Python.
- **Plan técnico (`technical:`):** traduce a español llano el plan determinista de entrada y gestión (`executive_summary`, `execution_guidance` de 2–4 pasos y `main_risk_to_watch`) usando exclusivamente los marcadores `{T:...}` de la petición; cero cifras a mano, nunca contradecir el `plan_status` ni los bloqueos de valoración/promediación/piramidación de Python.
- **Reintentos (`...:retry1`):** la petición incluye los errores del validador; corrígelos todos.
- Responde en español (salvo las citas). Nunca «comprar» ni «vender».

## Eficiencia

Las lecturas son independientes: contéstalas una tras otra sin releer instrucciones. Lee cada fichero una sola vez.
