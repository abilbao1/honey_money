Vas a construir la estrategia **`value_investing`** de federales de punta a punta: su filtro y su puntuación en FAST, y lo que DEEP tiene que añadir para ella. Es la estrategia que se pule primero; la de crecimiento y la de small vendrán después.

## Contexto

Federales es una herramienta gratuita para investigar y seguir inversiones en empresas estadounidenses, para uso propio y de un grupo de amigos. No es asesoramiento financiero: el lenguaje es «cumple los criterios», «rango de valor estimado», «rentabilidad implícita estimada», nunca «comprar» o «vender». El autor no lee el código: juzga por resultados. Explica todo con empresas concretas.

Lee antes:
- `AGENTS.md`, obligatorio;
- `docs/project/PROJECT_MEMORY.md`, en especial las decisiones del 2026-11-23 y 2026-11-24;
- `docs/project/ROADMAP.md`, Fase 1;
- `docs/scoring/metodo_por_estrategia.md` y `docs/audits/fase0_9.md`: cómo funciona FAST;
- `docs/deep/diseno.md` y `docs/project/prompts/fase1_deep.md`: cómo funciona DEEP, sobre todo la sección «Cómo se ejecuta DEEP» y la ronda 7;
- `.agents/skills/deep-llm/SKILL.md`.

## El producto

Para cada empresa que pasa el filtro, la herramienta dice con honestidad:
- qué hay que creerse para invertir al precio actual;
- si eso es creíble y por qué;
- y avisa cuando cambia.

El centro es la **brecha de expectativas**: lo que descuenta el precio frente a lo que creemos nosotros, con pruebas. Si una pieza no sirve a esto, sobra.

## Qué empresa busca `value_investing`

Un **buen negocio comprado barato frente a un valor prudente**. Tiene que cumplir esto:
- **genera caja de forma estable** desde hace años y no depende de que todo salga bien;
- **tiene algo que lo protege**: ventaja duradera, poder de fijación de precios y ROIC alto y sostenido;
- **tiene un balance que aguanta un mal año** sin pedir dinero;
- **su dirección trata bien al accionista**: dividendos cubiertos por la caja, recompras solo cuando son baratas, poca dilución y directivos con acciones propias;
- **está barata:** el precio se acerca a lo que vale **aunque no crezca**, de modo que el crecimiento sale gratis o casi.

**El crecimiento no se exige,** pero tampoco se acepta un negocio que mengua de forma sostenida. El peligro principal es **la trampa de valor**: barata con buena historia, pero perdiendo fuerza sin capacidad de revertirlo. DEEP ya está construido alrededor de esa idea.

No es una estrategia de «empresas de calidad a cualquier precio» ni de «colillas» baratas sin negocio. Es calidad a un precio con margen de seguridad.

## FAST: el `.json` nuevo

Crea `config/strategies/value_investing.json`. La estrategia actual, `config/strategies/mid_large.json`, **se conserva sin cambios**: el usuario pidió mantener las dos. La small (`small_cap.json`) queda aparcada: no se ejecuta ni pasa a DEEP.

Una estrategia nueva no toca código (Fase 0.9). Si te falta una métrica, añádela al catálogo de `src/financials` con su test, sin lógica propia de la estrategia en el código.

**Higiene:** la misma que mid/large (sin REIT, SPAC, bancos, seguros, materias primas ni biotech, sin emisores extranjeros, mismo tamaño mínimo), salvo que con datos veas una razón para cambiarla.

**Mandato (filtro):**
- **sin puerta de crecimiento**;
- negocio que **no decrece de forma sostenida**;
- **caja positiva de forma consistente**, no solo en los últimos 12 meses;
- beneficio operativo positivo.

Los umbrales concretos los propones tú con datos: cuántas empresas pasan con cada uno y qué empresas conocidas entran o salen.

**Calidad (pesos de los pilares):**
- **más peso** a la estabilidad: estabilidad del margen operativo, caída máxima de ingresos, consistencia de la caja y balance;
- **más peso** a la rentabilidad sostenida (ROIC);
- **más peso** al trato al accionista: dividendos cubiertos por la caja, rentabilidad total para el accionista (dividendos más recompras netas), dilución y, si se puede medir, participación de los directivos;
- **menos peso** al crecimiento, sin llegar a cero: que el valor por acción crezca sigue importando.

**Valoración:**
- se mantienen las rentabilidades sobre resultados pasados, porque ahora sí queremos empresas baratas aunque crezcan poco;
- se añade el **valor sin crecimiento**: la caja normal de la empresa dividida entre la tasa exigida, frente al valor de empresa. Dice cuánto crecimiento se está pagando;
- la parte relativa, desactivada porque su ajuste no llega al mínimo, se quita de esta estrategia si sigue sin servir (principio de no dejar código muerto).

**La caja para valorar:** usa la caja antes de la inversión de crecimiento (flujo operativo − capex de mantenimiento, aproximado por la amortización, − remuneración en acciones). Así una empresa que invierte no sale penalizada. Si propones otra definición, explícala con ejemplos.

**Selección:** el mismo mecanismo que hoy (calidad mínima, exponente y margen de permanencia), con los valores que propongas.

**Datos nuevos posibles:**
- dividendos (ya existen en el catálogo: `dividends_paid_ttm`);
- historial de recortes del dividendo;
- participación de los directivos: las acciones que declaran tras cada operación en los Form 4 que ya descarga DEEP. Para FAST tendría que poder calcularse en todo el universo. Si no es viable ahí, se queda solo en DEEP; dilo.

## DEEP: qué cambia para `value_investing`

DEEP se conserva tal como está para la estrategia actual. Lo nuevo se activa para `value_investing` mediante configuración por estrategia, sin duplicar lo que es común y sin ficheros con sufijos (`AGENTS.md`). Las diez preguntas sirven: se añaden respuestas, no preguntas nuevas.

- **Pregunta 2 (¿es buena?):** el **poder de fijación de precios** como respuesta explícita. Combina el nivel y la estabilidad del margen bruto, el precio frente al volumen (ya se lee en los documentos) y lo que dice la empresa sobre subidas de precio.
- **Pregunta 3 (¿está barata?):** el **valor sin crecimiento** frente al precio: «al precio de hoy pagas X por un negocio que, sin crecer, vale Y».
- **Pregunta 6 (dirección):**
  - **dividendos**: rentabilidad, cobertura por la caja e historial de subidas o recortes;
  - **rentabilidad total para el accionista**;
  - **recompras comparadas con un valor prudente** (el bajista o el valor sin crecimiento), no con el normal;
  - **participación de los directivos**.
- **Pregunta 7 (cuánto puedo perder):** el **margen de seguridad** frente al valor sin crecimiento y frente al bajista.
- **Pregunta 8 (escenarios):** aplica la ronda 7 de `fase1_deep.md`:
  - año 1 a partir del ritmo actual, la guía y la cartera;
  - frenada con vida media;
  - tasas base como comprobación.

  Añade además la **prueba de olfato**. Después de que Python calcule los escenarios, el modelo ve el resultado año a año (ingresos frente al ritmo actual, valor frente al precio, PER implícito) y puede corregir sus supuestos **una vez**, con cita. Si el normal implica vender menos que hoy sin una causa documentada, tiene que verlo y corregirlo.
- **Pregunta 10 (alternativas):** la ficha muestra las dos métricas candidatas a principal para esta estrategia: el margen de seguridad y la rentabilidad implícita. Se decide en la auditoría con las empresas analizadas.

Todo número nuevo lo calcula Python. El modelo solo interpreta y propone supuestos con cita (principio 6). Cada variable nueva se asigna a su pregunta en la configuración.

## Cómo comprobaremos que va bien

1. **Informe de sesgos de FAST**, en cada ejecución y como parte del resultado: crecimiento, tamaño, sector, rentabilidad por dividendo y valoración de las seleccionadas frente a su universo. Tiene que verse que selecciona lo que dice esta página, no otra cosa.
2. **Lista de selección legible:** las 15 empresas, con una línea cada una sobre por qué entran. El usuario debe reconocer en ella «buenos negocios baratos».
3. **Casos de control** (en la parada 2). Se analizan empresas en una fecha pasada y se compara con lo que pasó después. Propón tú los casos, comprobando que hay datos a esa fecha; por ejemplo, alguna trampa de valor conocida y alguna empresa de calidad que estaba barata y se recuperó. El método tiene que detectar las trampas y no descartar las buenas. Si no lo hace, se corrige antes de seguir.
4. Los tests de siempre: comportamiento, contratos entre etapas, y que `mid_large` produce exactamente lo mismo que antes.

## Qué tiene que estar antes

Los arreglos de la **sección D de la ronda 7** de `fase1_deep.md` (descargas de 8-K y Finnhub, XBRL, relevos, recompras y validadores). Si no están hechos, hazlos primero: afectan a cualquier estrategia.

## Decisiones que son del usuario (principio 8)

Las presentas con tu recomendación y con datos; no las decidas tú:
- los umbrales del mandato;
- los pesos de los pilares y de la valoración;
- la definición de caja normal para el valor sin crecimiento;
- los casos de control;
- cualquier fuente nueva.

## Paradas

1. **Propuesta de FAST con datos.** Incluye:
   - el `.json` propuesto;
   - cuántas empresas sobreviven en cada paso;
   - el informe de sesgos;
   - las 15 seleccionadas con su línea;
   - qué cambia frente a `mid_large`.

   Para y espera.
2. **DEEP para value,** con dos empresas de la nueva selección y los casos de control. Para y espera.
3. **Toda la selección,** con el recuento de uso de las variables y la recalibración de umbrales. Después, la auditoría de cierre de la Fase 1 (`docs/audits/fase1.md`).

## Tu primera respuesta

Resume en pocas líneas qué empresa busca `value_investing` y en qué se diferencia de la estrategia actual, para que el usuario vea que lo has entendido. Después ve directamente a la parada 1.
