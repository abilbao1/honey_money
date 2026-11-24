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
  - no calcules valores ni precios objetivo: solo supuestos (crecimiento y margen como fracciones);
  - no presupongas un frenazo si la señal de frenazo no está en ámbar ni en rojo;
  - en la antítesis, defiende de verdad la hipótesis de trampa de valor, sin hacer de abogado blando.
- **Diagnóstico del frenazo** (`verdict.answer` de la tesis y `nature` de cada señal): `temporal`, `incierto` o `estructural` cuando haya frenazo (señal en ámbar o rojo); si no hay frenazo, `verdict.answer` es `null`.
- **Redacción de la ficha (`write:`):**
  - las cifras se escriben **solo como marcadores** copiados de la petición (`{S:...}`, `{R:...}`, `{D<n>.campo}`); ningún número a mano, salvo años, fechas y nombres de documentos (10-K, 10-Q, 8-K, 1A);
  - las citas, como `{F<n>}` o `{D<n>}` detrás de la afirmación;
  - juzga cada dato solo con su referencia y nunca contradigas el color de Python (el `tone` debe ser uno de los admitidos para ese color);
  - explica qué significa cada dato y por qué importa; no pegues listas ni escribas cifras que no aporten (por ejemplo, si no ha comprado empresas basta con decirlo sin escribir un cero);
  - incluye el diagnóstico del frenazo dentro de la pregunta 5 **solo** cuando la petición indique que hay señal de frenazo en ámbar o rojo; nunca en la cabecera;
  - respeta el número de frases de cada parte (`headline`, `intro` y preguntas 2 a 10).
- **Reintentos (`...:retry1`):** la petición incluye los errores del validador; corrígelos todos.
- Responde en español (salvo las citas). Nunca «comprar» ni «vender».

## Eficiencia

Las lecturas son independientes: contéstalas una tras otra sin releer instrucciones. Lee cada fichero una sola vez.
