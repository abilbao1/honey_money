Vas a llevar a cabo la Fase 0.7 del proyecto federales: el diagnóstico integral de FAST.

## Contexto

Federales es una herramienta gratuita para investigar y seguir inversiones en empresas estadounidenses, para uso propio y de un grupo de amigos. No es asesoramiento financiero.

FAST es la primera parte del embudo:
- un **filtro** por estrategia (mid/large growth y small asymmetry);
- un **Company Score** mecánico (solo mid/large), con datos de SEC EDGAR y precios de Yahoo.

Las empresas con score ≥ 85 y cobertura HIGH pasan a DEEP, la valoración por escenarios con LLM, que es la siguiente gran fase.

Lee:
- `AGENTS.md`, que son las reglas de trabajo y son obligatorias;
- `docs/project/PROJECT_MEMORY.md`;
- `docs/project/ROADMAP.md` (Fase 0.7);
- `docs/audits/fase0.md`, `fase0_5.md` y `fase0_6.md`, con su sección de pendientes.

El autor no lee el código: juzga por resultados. Tus informes tienen que ser comprensibles sin mirar el código.

**Por qué esta fase.** Es la tercera fase que "cierra" FAST. En cada una ha aparecido algo que nadie había visto:
- datos que nunca llegaban al motor, como la deuda neta;
- componentes con peso que nunca se calculaban, como la concentración de clientes;
- metodología descrita pero no programada;
- un componente que da 90 a casi todas las empresas.

El usuario no quiere seguir corrigiendo a trozos. Antes de tocar nada más, quiere el **inventario completo** de lo que falla, falta o se contradice, decidir sobre todo a la vez y cerrar FAST en una única fase de correcciones (0.8).

## Objetivo

Un diagnóstico que permita decir, con datos, que **no queda nada importante sin ver en FAST**. Concretamente:

1. **Cada etapa, de punta a punta.** Universo, datos de mercado, extracción de companyfacts y documentos SEC, métricas, perfiles por sector, reglas del filtro, componentes del score, cobertura, selección para DEEP y salidas. Para cada una:
   - qué entra;
   - qué decide;
   - en qué se basa;
   - qué sale y quién lo usa.

   No te fíes de los nombres, los comentarios ni la documentación: lo que cuenta es lo que se ejecuta.
2. **Todos los datos que existen, obtenidos.** Para cada variable que usa FAST:
   - de dónde sale (concepto XBRL y etiquetas alternativas, campo de mercado);
   - con qué cobertura (en el universo, en los supervivientes del filtro y en las puntuadas).

   Cuando un dato falte, **demuestra por qué**: mira la ficha cruda de companyfacts de esa empresa y, en una muestra, el propio filing. Clasifica la causa:
   - no viene en la fuente;
   - etiqueta no mapeada;
   - lógica de periodos;
   - unidad;
   - error del código.

   Que falte solo es aceptable si de verdad no viene. Contrasta además las cifras de unas cuantas empresas con sus 10-K (ingresos, márgenes, deuda, caja, acciones) para confirmar que lo extraído es correcto, no solo que existe.
3. **La lógica, revisada como lo haría un analista.** Para cada regla, gate, perfil, curva y peso:
   - qué pretende medir y si lo mide;
   - si discrimina de verdad: qué parte de las empresas pasa o falla, y si la puntuación es casi constante, como la integridad contable;
   - si tiene sentido económico.

   Busca también:
   - **contradicciones internas:** el mismo concepto definido de forma distinta en el filtro y en el score, dobles conteos, reglas que se anulan o que nunca se activan;
   - **incoherencias** entre código, configuración, salidas y documentación;
   - **sesgos:** por ejemplo, de supervivencia en las ejecuciones pasadas, porque la SEC solo publica el universo de hoy.
4. **Preparado para una estrategia nueva.** El usuario va a diseñar una estrategia small completa, con filtro y score, y quiere poder aplicarla sin problemas. Determina:
   - qué puede expresar hoy una estrategia solo con configuración;
   - qué está atado al código o a mid/large;
   - qué haría falta para que una estrategia definida por el usuario se aplique sin programar.

   Entrega también la lista de lo que el usuario tendrá que definir para su estrategia (las "preguntas" que su diseño debe responder), con las variables disponibles y su cobertura real en small caps.
5. **Un plan para cerrar.** Termina con el alcance propuesto para la Fase 0.8, priorizado:
   - lo que debe corregirse antes de DEEP;
   - lo que puede esperar;
   - lo que se acepta como limitación de la fuente.

   El usuario quiere terminar FAST, así que propón el alcance mínimo que lo deje terminado de verdad.

Los problemas ya conocidos (lista en el roadmap, Fase 0.7) entran en el inventario. Diagnostícalos con el mismo rigor: confirma la causa, mide el alcance y propón la solución.

## Criterios de éxito (los comprueba el usuario al revisar el documento)

- Están cubiertas todas las etapas y todas las variables que usa FAST, con su cobertura medida.
- Cada dato que falta tiene su causa demostrada con la fuente.
- Cada regla y cada componente del score tienen su evaluación: qué mide, si discrimina y si es coherente.
- Hay una lista única de hallazgos. Cada uno con:
  - su gravedad;
  - su clasificación: error, decisión del usuario, falta por implementar o limitación de la fuente;
  - para las decisiones, tu recomendación y las alternativas.
- Hay respuesta clara sobre si se puede definir una estrategia nueva solo con configuración, y qué falta para ello.
- Hay un alcance propuesto y priorizado para la Fase 0.8.

## Indicaciones específicas

- **Autonomía.** Tienes más detalle que quien escribe esto. Decide el orden, la profundidad de cada parte y cómo medir. Lo de arriba es contexto, no una lista de pasos. Si encuentras una categoría de problema que no está prevista, inclúyela.
- **Es una fase de diagnóstico: no se cambia el código ni la configuración.** Puedes ejecutar FAST (online y offline), consultar la SEC respetando sus límites y escribir scripts de análisis. Esos scripts van al directorio temporal de la sesión, no al repo. Si ves un error trivial, anótalo; se corrige en la 0.8 junto con el resto.
- **Datos reales.** Toda cifra del documento sale de una ejecución o de un fichero de datos. Cita la empresa (CIK y ticker), la fecha de corte y el dato concreto.
- **Las decisiones metodológicas son del usuario.** Plantéalas con tu recomendación razonada. Agrúpalas para que pueda decidirlas de una vez.
- **Paradas obligatorias:**
  1. el plan inicial;
  2. la entrega del documento.
- **Un único documento,** `docs/audits/fase0_7.md`. Que sea legible: un resumen al principio (qué está bien, qué falla y qué hay que decidir) y el detalle después. Si las tablas por variable son muy largas, pueden ir en un anexo dentro del mismo documento.
- **Fuera de alcance:**
  - DEEP;
  - el coste de capital y la tasa de descuento, que se deciden con DEEP, aunque puedes anotar dónde intervienen;
  - el diseño de la estrategia small en sí, que es del usuario;
  - la base de datos local (Fase 0.9).

## Git

Trabaja sobre `main`. Si tu sesión está en otra rama o worktree, fusiónala en `main` al cerrar y bórrala. El único fichero que añades al repo es el documento del diagnóstico. El push solo se hace cuando el usuario lo apruebe.

## Tu primera respuesta

Confirma en pocas líneas que has entendido el objetivo. Después:
- recorre el repositorio y la configuración;
- presenta tu plan: cómo vas a dividir el diagnóstico, cómo vas a medir la cobertura y la causa de los datos que faltan, qué muestra de empresas usarás para contrastar con los 10-K, y cuánto tiempo y cuántas peticiones a la SEC calculas.

No empieces el análisis completo hasta que el plan esté aprobado.
