Vas a continuar la Fase 1 del proyecto federales: **DEEP**, el análisis en profundidad de las empresas que selecciona FAST, junto con la **base de datos local** donde se guarda.

Este mandato es la versión revisada del 2026-11-23, con las **rondas 3 a 7** (2026-11-23 y 2026-11-24) añadidas al final. Sustituye al anterior y a las instrucciones sueltas de las rondas 2 a 7. Si una ronda posterior contradice a una anterior, manda la posterior. Si trabajas en otra herramienta (Antigravity u otra), empieza por «Cómo se ejecuta DEEP». El trabajo actual sigue en `docs/project/prompts/fase1_value.md`. La fase no empieza de cero: lo que ya funciona se conserva y se reorganiza.

## Contexto

Federales es una herramienta gratuita para investigar y seguir inversiones en empresas estadounidenses, para uso propio y de un grupo de amigos. No es asesoramiento financiero: el lenguaje es «cumple los criterios», «rango de valor estimado», «rentabilidad implícita estimada», nunca «comprar» o «vender».

Lee, por este orden:
- `AGENTS.md`: reglas de trabajo, obligatorias;
- `docs/project/PROJECT_MEMORY.md`: la sección 4 y el registro de decisiones, en especial las rondas 1 y 2 de DEEP del 2026-11-23;
- `docs/project/ROADMAP.md` (Fase 1);
- `docs/deep/diseno.md`: el diseño aprobado y lo que ya está hecho;
- las fichas de ADBE y DECK en `data/deep/2026-11-22_mid-large/` y su detalle.

El autor no lee el código: juzga por resultados. Tus informes tienen que entenderse sin mirar el código y explicarse con empresas concretas.

## Dónde estamos

**Ya funciona** (se conserva), tras los commits `cb65f09` y `f1b161e`:
- `federales deep` sobre ADBE y DECK de punta a punta, organizado en las diez preguntas: documentos por fecha, señales, lectura con citas verificadas, tesis, antítesis, DCF y DCF inverso, escenario «lo que descuenta el precio», rentabilidad implícita, sensibilidad, BPA y PER, coherencia del DCF, tasas base, balance en el bajista, guía, asignación de capital, criterios de invalidación, ficha y detalle;
- base de datos SQLite con migraciones numeradas y análisis que no se sobrescriben;
- segmentos desde el XBRL, Form 4 y 13D, noticias de Finnhub (mes a mes), las 48 industrias de Fama y French;
- el LLM por API (`src/llm`) y con la skill `deep-llm`. La API funciona, pero con el plan gratuito los resultados son peores: **a partir de ahora los análisis se hacen con la skill**.

**Ronda de decisiones hecha:** el usuario revisó la ficha y el detalle de ADBE y DECK y aprobó los ajustes de la sección «Ronda 3».

## Qué queremos

**Objetivo:** que, para cada empresa que selecciona FAST, el análisis responda a las preguntas que se hace un inversor antes de invertir. Debe dar una visión general de la empresa, de sus riesgos y de sus flaquezas, respaldada por números y con un peligro principal en mente: **la trampa de valor**. Es decir: barata, con buenos fundamentales históricos, pero perdiendo fuerza sin capacidad de revertirlo.

**El reparto no cambia:**
- Python calcula todo lo que se puede medir;
- el LLM lee, interpreta y propone supuestos con cita;
- el LLM nunca produce las cifras finales.

### La estructura: diez preguntas

El análisis y la ficha se organizan con estas diez preguntas, en este orden:

| # | Pregunta | Qué contesta |
|---|---|---|
| 1 | ¿Qué negocio es y qué lo mueve? | Segmentos, de dónde viene el crecimiento (propio o comprado; precio o volumen), clientes |
| 2 | ¿Es buena? | Resumen de la calidad de FAST (no se recalcula) |
| 3 | ¿Está barata? | Resumen de la valoración de FAST y del valor de empresa |
| 4 | ¿Por qué está barata y por qué se equivocaría el mercado? | Lo que descuenta el precio, qué cree el mercado y qué evidencia concreta lo contradice |
| 5 | ¿Seguirá siendo buena? | Tendencia, cartera contratada, comparación con su industria, tipo y fuerza de la ventaja, vectores de disrupción, tasas base y la lista de la trampa de valor |
| 6 | ¿Quién decide y con qué incentivos? | Relevos, compras y ventas de directivos, activistas, asignación de capital, si cumple lo que dice |
| 7 | ¿Cuánto puedo perder y qué puede hundirla? | Balance en el escenario bajista, concentración, litigios y contingencias, beneficio ajustado frente al oficial |
| 8 | ¿Cuánto puedo ganar, en cuánto tiempo y de qué depende? | Escenarios, rentabilidad anual implícita, BPA y PER, sensibilidad, coherencia del DCF, fechas que pueden mover el precio |
| 9 | ¿Cómo sabré que me equivoco? | Criterios de invalidación y señales por escenario |
| 10 | ¿Es mejor que las alternativas? | Rentabilidad anual implícita (métrica principal de comparación), asimetría y valor ponderado |

**La ficha** (una página) contiene:
- la respuesta de una o dos líneas a cada pregunta, con su color;
- delante, el veredicto de la tesis y el riesgo de trampa;
- el cuadro de escenarios.

**El detalle** sigue el mismo orden de preguntas, con toda la evidencia. El formato de salida sigue siendo `.md`. El HTML queda para la Fase 3, así que construye la ficha a partir de la base de datos para que el formato pueda cambiar sin tocar el análisis.

### Catálogo de variables por pregunta

Cada variable se asigna a las preguntas donde sirve: puede servir para varias. **Si no sirve para ninguna, se borra.** Las ya existentes:

| Variable | Preguntas | Papel |
|---|---|---|
| `revenue_ttm`, segmentos (todos los ejes) | 1 | Contexto, evidencia de la tesis |
| `revenue_yoy`, `revenue_ttm_yoy`, `revenue_yoy_acceleration`, `gross_profit_yoy` | 5, 9 | Lista de la trampa, invalidación |
| `gross_margin_vs_3y`, `operating_margin_vs_3y` | 5, 9 | Lista de la trampa, invalidación (márgenes) |
| `forward_book_yoy`, `forward_book_vs_revenue` | 5, 9 | Lista de la trampa, invalidación |
| `revenue_growth_vs_industry` (con la industria más fina) | 5 | Lista de la trampa |
| `dso_days`, `dio_days`, `working_capital_vs_sales` | 5, 7, 9 | Lista de la trampa, calidad del crecimiento, invalidación |
| `capex_to_da`, `rnd_to_sales_change`, `underinvestment_count` | 5, 8 | Lista de la trampa, coherencia del DCF |
| `risk_factors_changed_share` | 4, 5 | Lista de la trampa (por percentil), qué teme la empresa |
| `mdna_changed_share` | 5 | Solo informativa: si el recuento de uso dice que nadie la usa, se borra |
| `industry_book_to_revenue_change`, `industry_inventory_to_revenue_change` | 5 | **En duda.** En DECK eran ruido de fabricantes industriales. Se quedan solo si, con la industria más fina, aportan algo en las 29 empresas |
| `leadership_auditor_events` | 6 | Lista de la trampa (por puntos) |
| `insider_net_open_market`, `activist_13d` | 6 | Contexto, evidencia de la tesis |
| `sbc_to_sales` | 6 | Solo como dato de la asignación de capital (recompras que compensan la remuneración en acciones), no como señal suelta |
| `net_debt` | 3, 7 | Valoración, balance en el bajista |
| `price`, `market_cap`, `enterprise_value`, `reverse_dcf_growth` | 3, 4, 8 | Valoración |
| `fcf_after_sbc_margin_ttm` | 8, 9 | Base de la valoración (sin extraordinarios), invalidación |

Las nuevas se asignan igual: cada una dice en `config/deep.json` a qué preguntas sirve y con qué papel.

**Recuento de uso:** al pasar las 29 empresas, Python cuenta cuántas veces se cita cada variable en la tesis y la antítesis, cuántas veces cambia un color de la lista y cuántas entra en un criterio. La auditoría propone, con esos datos, qué se borra.

## Qué hay que construir

Lo que ya está aprobado (rondas 1 y 2) más las ideas nuevas, agrupado por pregunta. Decide tú el orden y el diseño concreto.

**Pregunta 1, el negocio:**
- **Crecimiento propio frente al comprado.** Compras de empresas desde los datos de la SEC (companyfacts) y la aportación de las compradas según el MD&A (lectura).
- **Precio frente a volumen,** cuando la empresa lo explique (lectura).
- **Concentración de clientes** (más del 10 % de ingresos o de cobros) desde el XBRL. La de proveedores, de la lectura.

**Pregunta 4, por qué está barata:**
- En la tesis, **qué cree el mercado** (a partir del DCF inverso, los titulares y lo leído) y **qué evidencia concreta lo contradice o lo confirma**, con cita.

**Pregunta 5, seguirá siendo buena:**
- **Industria más fina:** SIC de 4 dígitos, si no las 48 de Fama y French y, si no, las 12; siempre con al menos 8 empresas.
- **Tipo de ventaja** (de una lista cerrada en la configuración) y su fuerza (fuerte, media o débil), y **vectores de disrupción**, en la tesis y con cita.
- **Tasas base de nuestro propio universo,** calculadas con Python sobre el historial de companyfacts.
  - Ejemplo: de las empresas que frenaron del 15 % al 5 %, cuántas volvieron a crecer más del 10 % en tres años.
  - Las tasas base **limitan** los supuestos de los escenarios. Un supuesto por encima de cierto percentil histórico exige una justificación citada, y por encima de otro se rechaza. Los percentiles son una decisión del usuario: propón valores con datos.
  - Comprueba el sesgo de supervivencia: si el historial incluye las empresas que dejaron de cotizar. Si no se puede corregir, dilo en la ficha.
- **Lista de la trampa:** relevo directivo por puntos y redacción de 1A por percentil (ronda 2), más «no cumple su guía» y «recompra caro o deteriora fondo de comercio». Umbrales propuestos con datos.

**Pregunta 6, la dirección:**
- **Asignación de capital:** deterioros del fondo de comercio, compras de empresas frente al FCF, recompras brutas frente a la reducción real de acciones y precio medio de recompra frente al precio actual y al rango de valor.
- **«Cumplen lo que dicen»:** guía de ingresos y de BPA oficial (GAAP) de las notas de resultados de los últimos dos años, comparada con lo real.

**Pregunta 7, cuánto puedo perder:**
- **Balance en el escenario bajista:** vencimientos de deuda a 1–5 años, caja y FCF del bajista; si aguanta sin ampliar capital ni refinanciar en malas condiciones.
- **Litigios, contingencias y regulación:** apartado 3 del 10-K y nota de contingencias, solo si hay algo material.
- **Beneficio ajustado frente al oficial** en las notas de resultados, y su evolución.

**Pregunta 8, cuánto puedo ganar:**
- **Cuadro de escenarios** (ronda 2):
  - años con fecha real y la proyección año a año en el detalle;
  - crecimiento anual compuesto;
  - ingresos del año final en dólares;
  - en «lo que descuenta el precio», solo el precio, y el crecimiento descontado con la tasa al 8, 9 y 10 %.
- **BPA y PER por escenario,** con Python:
  - margen neto = margen de caja del escenario + diferencia media de tres años entre los dos;
  - acciones según su ritmo histórico, con tope;
  - PER al precio de hoy y PER que justifica el valor;
  - contraste del BPA del primer año con la guía.
- **Rentabilidad anual implícita** de cada escenario: la tasa que iguala los flujos del escenario con el precio de hoy, y la ponderada por probabilidad. Es la métrica principal de comparación entre empresas; la asimetría se sigue mostrando. Al final de la fase decidiremos cuál queda como principal.
- **Sensibilidad:** cuánto cambia el valor del escenario normal al mover cada supuesto un paso fijo, por separado, con los demás quietos:
  - crecimiento de los años 1–5;
  - margen del año 5;
  - tasa de descuento;
  - crecimiento terminal.

  Se ordena de mayor a menor efecto y dice qué variable hay que vigilar. Propón los pasos (por ejemplo, ±2 puntos en crecimiento y margen, ±1 en las tasas); son decisión del usuario.
- **Coherencia del DCF:** el crecimiento exige inversión. Calcula qué rentabilidad sobre lo invertido, o qué ventas por cada dólar invertido, implica cada escenario frente a la histórica de la empresa, y avisa si se sale de lo razonable. Así el escenario alcista no puede crecer «gratis».
- **Margen de partida sin extraordinarios,** cuando la lectura los identifique con cita (los aranceles de DECK).
- **Fechas que pueden mover el precio:** resultados, vencimientos de deuda, fin de contratos, lanzamientos. Una lista en la ficha, sacada de lo leído.

**Pregunta 9, cómo sabré que me equivoco:**
- Los criterios de invalidación, más **2–3 señales medibles por escenario** con el mismo formato. `federales deep check` dice hacia qué escenario va la empresa.

**Base de datos** (ronda 2):
- un análisis terminado nunca se sobrescribe: cualquier cambio de documentos, configuración o fecha de corte crea uno nuevo, y el último es el vigente;
- histórico de cada comprobación de los criterios y de las señales por escenario;
- versión del esquema con migraciones numeradas;
- se guarda la proyección año a año.

**Cuestionario de lectura:** las preguntas nuevas (guía, litigios, precio y volumen, aportación de las compradas, beneficio ajustado, fechas, proveedores) obligan a releer. Cámbialo **una sola vez**, con todo dentro, antes de repetir ADBE y DECK.

## Coste y límites del LLM

Se mantiene lo del diseño:
- lectura incremental y reanudable;
- trozos de unos 5.000 tokens por API;
- una segunda ejecución sin documentos nuevos gasta 0 tokens.

Mide y presenta el coste de la empresa nueva con el cuestionario ampliado, tanto con la skill como por API.

## Criterios de éxito

- La ficha y el detalle de ADBE y DECK siguen las diez preguntas y cada una tiene respuesta, o «sin dato» explicado.
- Todas las variables del catálogo están asignadas a alguna pregunta en la configuración. Un test falla si alguna no lo está.
- Sigue funcionando todo lo anterior:
  - cada afirmación tiene cita verificable;
  - el validador rechaza citas inexistentes, documentos posteriores al corte y cifras que no cuadran;
  - una segunda ejecución sin documentos nuevos gasta 0 tokens;
  - las cifras finales salen de Python y se reproducen.
- La rentabilidad implícita, la sensibilidad, el BPA y PER, la coherencia del DCF y las tasas base tienen tests con casos conocidos.
- FAST no cambia: filtro, universo y puntuaciones idénticos en las dos estrategias. Si algo cambia, se explica.
- La ficha se lee como un texto, no como una lista de datos (ver «Ronda 3»), y ninguna cifra del texto sale de fuera de Python.

## Ronda 3: ajustes aprobados y prueba con DECK

El usuario revisó la ficha y el detalle de ADBE y DECK (corte 2026-11-22) y aprobó todo lo que sigue. Las reglas numéricas van a `config/deep.json` con la versión incrementada; ninguna se escribe en el código.

### A. Reglas y umbrales

1. **Tasas base:** un supuesto por encima del percentil 90 exige justificación citada; por encima del 97 se rechaza. El texto recuerda que las tasas solo miran a las empresas que sobrevivieron (sesgo de supervivencia).
2. **Sensibilidad:** pasos de ±2 puntos en crecimiento y margen y de ±1 en tasa de descuento y crecimiento terminal. Las dos tasas son iguales para todas las empresas, así que **«de qué depende» compara solo crecimiento y margen**; las tasas siguen en la tabla.
3. **Rentabilidad implícita ponderada:** sobre flujos ponderados. Se quita la «media de rentabilidades» de la ficha.
4. **«No cumple su guía»:** cuenta la proporción de periodos fallados. Ámbar desde el 25 %, rojo desde el 50 %. Con menos de 4 periodos con dato, como mucho ámbar.
5. **«Recompra caro o deteriora fondo de comercio»:**
   - deterioro a partir del 10 % del fondo de comercio en 3 años;
   - la recompra se compara con el **valor del escenario normal**, no con el precio de hoy, usando el precio medio realmente pagado (tabla mensual de recompras, punto 8). Como ese valor sale de nuestros supuestos, esta parte de la señal llega **como mucho a ámbar**.
6. **Coherencia del DCF:** aviso si un escenario gana más del doble de ingresos por dólar reinvertido que su historia. Solo se mide si la empresa reinvierte al menos el 2 % de sus ingresos; si no, se escribe «no medible» y no se muestran cifras por escenario (evita cosas como «−1,65 $ por dólar» de DECK).
7. **Tipos de ventaja (lista cerrada):** efectos de red, costes de cambio, intangibles, ventaja de costes, escala eficiente y «ninguna».
8. **Fuentes nuevas aprobadas:** las 48 industrias de Fama y French (ya en uso) y la tabla mensual de recompras de los 10-Q y 10-K (precio medio y acciones compradas por mes).
9. **BPA:** la diferencia entre margen neto y margen de caja usa la **mediana** de 3 años, no la media (la media de ADBE incluye la penalización de Figma). El tope del 3 % anual en el ritmo de las acciones se queda.
10. **Colores de las preguntas 8 y 10:** verde si la rentabilidad implícita supera la tasa exigida en más de 2 puntos, ámbar entre la tasa y tasa + 2, rojo por debajo de la tasa.
    - la **pregunta 8** usa la rentabilidad del escenario **normal**;
    - la **pregunta 10** usa la **ponderada** y además da el **puesto de la empresa entre las analizadas en el mismo corte** (esa es la comparación real con las alternativas).
11. **Riesgo de trampa de valor:** bajo con 0–1 señales rojas, moderado con 2–3 y alto con 4 o más. «Riesgos del 10-K muy reescritos» llega **como mucho a ámbar**: es un aviso para leerlos, no una evidencia.
12. **Pregunta 1 sin color:** es la presentación de la empresa, no un juicio. La concentración de clientes (un cliente con ≥10 % de las ventas o de los cobros) pasa a la **pregunta 7**.
13. **Veredicto de la tesis:** se renombra a **«Diagnóstico del frenazo»** con tres valores: *temporal*, *incierto* o *estructural* (sustituye a «pasajero»), seguido de una frase que diga por qué.

### B. El texto lo redacta el modelo, las cifras las pone Python

Hoy la ficha es una lista de datos pegados. Debe leerse como un texto coherente, pensando ya en el HTML de la Fase 3, donde no todo pueden ser datos.

- **Python** sigue calculando todas las cifras, colores y comparaciones.
- **Para cada pregunta**, la skill recibe un paquete con cada dato **y su referencia**: mediana de su industria (FF48), su propia media o mediana de 3 años, percentil en el universo, umbral de la regla y el color que le ha dado Python, más las citas disponibles. Con esa referencia el modelo sabe si un valor es bueno o malo; sin ella no debe juzgarlo. Si a un dato importante le falta referencia (por ejemplo, márgenes frente a la industria), añádela si sale de los datos que ya tenemos.
- **El modelo escribe 2–4 frases por pregunta** que expliquen qué significa cada dato y por qué importa. La **pregunta 1** es un párrafo de presentación: qué vende, a quién, por qué canales, dónde y cuánto pesa cada parte (sin segmentos de menos del 5 %, con nombres legibles, sin prefijos del XBRL como `StatementBusinessSegments:`). Un cliente sin nombre en el 10-K se escribe «un cliente», no «One Customer».
- **Las cifras solo entran como marcadores** (`{S:revenue_ttm}`, `{F588}`…) que Python rellena con su formato. El validador rechaza cualquier número escrito a mano fuera de un marcador (salvo años y fechas) y un texto que contradiga el color de Python (una pregunta en rojo no puede concluir que todo está bien).
- **Una petición de redacción por empresa, al final**, con todo el análisis delante, para que tesis, preguntas y escenarios no se contradigan. Encima de las diez preguntas va un **resumen de 3–4 frases**.
- **El detalle** empieza cada pregunta con el texto redactado y debajo deja la evidencia (datos y tablas, como ahora).
- Se guarda en la base de datos el texto con marcadores y el texto ya rellenado, separado de los datos, para que el HTML pueda usar los dos.
- Mide el coste de la petición nueva en tokens y dilo en el informe.

### C. Errores de DECK que hay que corregir

- **La tesis se publicó sin pasar el validador** (le faltaban 4 explicaciones de señales). La petición se repite hasta que pase; si a los dos intentos sigue sin pasar, para y explícalo.
- **El texto del bajista dice «por qué el bajista vale más que el precio»**, y vale exactamente el precio (78 $ frente a 77,94 $, +0 %). Comprueba si el ajuste de la antítesis cae en el precio por construcción y que los textos se escriban después de las cifras y concuerden con ellas.
- **Margen de partida sin extraordinarios:** comprueba que el 18 % de DECK no incluye las devoluciones de aranceles (unos 88 M$) y, si las incluye, que se descuentan.

### D. Prueba y parada

1. Aplica A, B y C y ejecuta **solo DECK** con la skill.
2. Presenta la ficha y el detalle nuevos, el coste y lo que cambia frente a la versión anterior. **Para y espera.**
3. Si el usuario lo aprueba: ADBE y las 27 empresas restantes, con la skill, de forma incremental y reanudable, con el recuento de uso de las variables. Después, la auditoría.

## Ronda 4: la ficha de DECK, aprobada con retoques; el HTML

La ficha de DECK de la ronda 3 (`9ecd7df`) le gusta al usuario. Los retoques son estos.

### A. La cabecera no gira en torno al frenazo

Las empresas que llegan a DEEP solo tienen en común que son de buena calidad y están bien de precio. No todas han tenido un frenazo: algunas llevan años infravaloradas y otras están a un precio justo con un crecimiento esperado alto. El «Diagnóstico del frenazo» como primera línea es un resto del enfoque anterior.

- **La primera línea es la tesis en una frase:** por qué el precio y el negocio no cuadran (o sí cuadran) y qué tiene que pasar. Sale de la pregunta 4.
- **El diagnóstico del frenazo** (temporal, incierto o estructural) se queda, pero **dentro de la pregunta 5**, y solo cuando la señal del frenazo esté en ámbar o en rojo. Si no hay frenazo, no se menciona.
- **El riesgo de trampa de valor** sigue en la cabecera: es el peligro principal de cualquier empresa barata con buena historia.
- Revisa los textos de la tesis y de la antítesis para que no presupongan un frenazo cuando no lo hay.

### B. Un solo párrafo de entrada

El resumen y la pregunta 1 se pisan. Se juntan en **un único párrafo de apertura** con lo mejor de los dos:
- qué es la empresa, qué vende, a quién, por qué canales y dónde (lo de la pregunta 1);
- por qué cumple los criterios, qué descuenta el precio y el riesgo principal (lo del resumen).

En la ficha, ese párrafo sustituye al resumen y a la pregunta 1; la lista sigue con las preguntas 2 a 10 con su número. En el detalle, la pregunta 1 conserva su evidencia (segmentos, canales, geografía, compras de empresas).

### C. Formato de las cifras

- Formato español: `5.577 M$`, `6,3 %`, `77,94 $`.
- Las diferencias entre dos porcentajes se escriben en **puntos** («3,3 puntos por encima de su media»), no en «%».
- Una cifra que no aporta en una frase no se escribe (por ejemplo, «0.00 frente al flujo de caja libre»): basta con «apenas ha comprado empresas».

### D. Comprobaciones pendientes

- **El bajista vuelve a caer justo en el precio** (78,26 $ frente a 77,94 $; rentabilidad 9,0 %, igual a la tasa), como en la ronda anterior. Explica con números si es casualidad o si el ajuste de la antítesis lo lleva ahí por construcción. Si es lo segundo, corrígelo.
- **Vencimientos de deuda:** en vez del reparto supuesto, usa el calendario que las empresas publican en el XBRL (`LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths`, `...InYearTwo` … `...InYearFive`, `...AfterYearFive`). El reparto supuesto queda solo si no hay calendario, y se dice.
- **`DEEP_LLM_BACKEND`** no está en `.env.example`; añádela (AGENTS.md).
- **Análisis 4 de DECK (por API), con citas que ya no apuntan a nada:** propón borrarlo junto con las lecturas por API apartadas, y bórralo **solo si el usuario lo confirma**. La copia de la base de datos anterior a la ronda 3 está en un directorio temporal de la sesión anterior: no cuentes con ella.
- La recompra frente al valor normal no puede llegar a la tesis, porque el valor normal sale de los supuestos de la tesis. Es correcto que solo la vea la redacción final; no hace falta cambiarlo.

### E. El HTML, ya en esta fase

El usuario quiere el HTML ya (antes era la tarea 3.2b de la Fase 3).

- **Un fichero HTML autocontenido por empresa**, junto al `.md`: `data/deep/<corte>_<estrategia>/<TICKER>.html`. Se genera **desde la base de datos** (los mismos datos y el mismo texto redactado que usa el `.md`), no convirtiendo el `.md`.
- **Misma plantilla para todas las empresas.** El HTML lleva:
  - la ficha arriba;
  - el detalle de cada pregunta plegable debajo;
  - gráficos sencillos en SVG generado en Python (sin JavaScript externo): escenarios frente al precio, sensibilidad y proyección de ingresos;
  - colores claros y legibles, y modo oscuro;
  - el aviso de que no es asesoramiento financiero.
- **Una página índice por corte** con todas las empresas analizadas: puesto por rentabilidad implícita ponderada, colores de las diez preguntas y riesgo de trampa, con enlace a cada ficha.
- Sin lógica de negocio en la plantilla: solo presenta lo que ya está en la base de datos.
- Sin dependencias nuevas salvo que ahorren código claramente (se dice en el informe).

### F. Estrategias

**Solo habrá dos estrategias** (mid/large y small). La herramienta no ofrece crear estrategias nuevas: las preguntas y el enfoque dependen de la estrategia. Una estrategia nueva exigiría su configuración de FAST y su cuestionario de DEEP, hechos a mano. Las diez preguntas sirven para las dos.

### G. Prueba y parada

1. Aplica A–E, vuelve a generar DECK (sin releer documentos: las lecturas ya están) y genera su HTML.
2. Presenta la ficha, el HTML y las explicaciones de D. **Para y espera.**
3. Si el usuario lo aprueba: ADBE y las 27 restantes, con el recuento de uso de las variables, la página índice y el repaso de la base de datos. Después, la auditoría.

## Ronda 5: numeración, bajista anclado al precio y empresa nueva

La ficha de DECK de la ronda 4 (`e8c30a7`) va bien. Quedan tres cosas.

### A. La tesis arriba y la pregunta 1 de vuelta

- La cabecera es **la tesis** (ya está bien). No hace falta resumen: el párrafo de entrada **deja de repetir** por qué cumple los criterios, el precio y el riesgo principal, que ya están en la tesis y en las preguntas 3, 4 y 7.
- Ese párrafo queda como **la pregunta 1**, con su número y su título («1. ¿Qué negocio es y qué lo mueve?»), sin color. Así la lista vuelve a ir del 1 al 10, en la ficha, el detalle y el HTML.
- Ajusta `config/deep_prompts/write.md` a esto. La skill ya está ajustada (sección C).

### B. El bajista vuelve a coincidir con el precio

Lo he mirado en la base de datos (análisis 6 de DECK):
- La ronda 4 **no rehízo** la tesis ni la antítesis: las tomó de la caché, porque sus entradas no habían cambiado. Eso es correcto.
- La **tesis** puso el bajista en 0 % de crecimiento y 14 % de margen (por encima del precio). La **antítesis** lo bajó a −2 % y 13 %, y con eso vale 78,26 $ frente a 77,94 $.
- En la ronda 2, otro modelo puso −1 % y 12 % y también salió 78 $.

Dos modelos distintos, con supuestos distintos, acaban justo en el precio. No hay nada en Python que lo fuerce (`numbers.scenarios` solo toma el más prudente de los dos). Lo más probable es que **el modelo ancle el bajista a lo que descuenta el precio**: lo tiene delante (el DCF inverso) y la regla de explicar «por qué el bajista vale más que el precio» le empuja a bajarlo hasta ahí.

Qué hacer:
1. Añade a `config/deep_prompts/thesis.md` y `antithesis.md` la regla que ya tiene la skill: el bajista sale de la evidencia y de las tasas base, nunca del precio; no se elige para que su valor coincida con lo que descuenta el precio.
2. Muestra en qué percentil de las tasas base queda el bajista (crecimiento y cambio de margen), como ya se hace con el normal y el alcista.
3. Rehaz **solo la tesis y la antítesis de DECK**: invalida su caché, no las lecturas. Compara el bajista nuevo con el anterior.

**Decisión pendiente del usuario** (no la apliques): anclar el bajista a una referencia fija de las tasas base, por ejemplo el percentil 25 de crecimiento y de cambio de margen de su tramo. En DECK serían +1,2 % de crecimiento y −7,5 puntos de margen. El modelo podría apartarse de esa referencia, pero tendría que justificarlo con cita. Preséntalo con los números de DECK y de la empresa nueva.

### C. Una sola skill

Había dos copias idénticas de la skill: `.claude/skills/deep-llm/SKILL.md` (Claude Code) y `.agents/skills/deep-llm/SKILL.md` (Antigravity). No estaban vinculadas, así que acabarían diferenciándose.

Ahora la única fuente es **`.agents/skills/deep-llm/SKILL.md`**. La de `.claude` solo remite a ella. Cualquier cambio de la skill se hace solo allí.

### D. Empresa nueva y parada

1. Aplica A y B y vuelve a generar DECK.
2. Analiza **NVDA** (puesto 4 de mid/large): calidad 92, valoración 54. Es el caso contrario a DECK: sin frenazo, a un precio razonable y con mucho crecimiento esperado. Sirve para probar la cabecera sin frenazo, la pregunta 5 sin diagnóstico y unos escenarios de crecimiento alto.
3. Esta prueba se hace junto con la ronda 6 (sección F de la ronda 6), con una sola parada.

## Ronda 6: seguimiento de la tesis y alertas de salida

El usuario quiere dejar DEEP cerrado antes de pasar por todas las empresas. Todo lo que hace falta para seguir una tesis se guarda desde el análisis, y `federales deep check` lo actualiza después. Esta ronda se aplica **junto con la ronda 5**, antes de rehacer DECK y analizar NVDA.

### A. Un solo esqueleto: los tres caminos de los escenarios

**Cómo se estiman hoy los escenarios.** Para el bajista, el normal y el alcista, la tesis propone dos supuestos con cita: el crecimiento anual de los años 1–5 y el margen de caja del año 5. Esos supuestos están limitados por las tasas base: por encima del percentil 90 hay que justificarlos y por encima del 97 se rechazan. La antítesis puede rebajar el bajista. Con eso, Python proyecta año a año los ingresos, el margen, el flujo, el BPA y el valor.

Es decir, cada escenario es **un camino trimestre a trimestre** de ingresos de 12 meses y margen (interpolado desde la proyección anual). Todo lo que sirve para seguir la tesis se mide **contra esos tres caminos**, no con umbrales sueltos. Así las estimaciones son coherentes entre sí por construcción:

| Elemento | Dónde se sitúa respecto a los caminos |
|---|---|
| Hito de confirmación | entre el bajista y el normal: «va más cerca del normal que del bajista» |
| Criterio de invalidación | en el bajista o por debajo: «va peor que el peor caso razonable» |
| Señales por escenario | cada una dentro de la banda de su escenario, ordenadas bajista < normal < alcista |
| Seguimiento y alertas (C y D) | a qué camino se parece la realidad |

### A1. Hitos de confirmación

Hay dos tipos.

**Hitos del escenario normal (los calcula Python, sin LLM).** A los 12 y a los 24 meses del corte:
- **Ingresos de 12 meses ≥ el punto medio entre el camino bajista y el normal** en esa fecha.
- **Margen de caja (FCF − SBC) de 12 meses ≥ el punto medio entre el bajista y el normal.**
- **Si hay guía en vigor** (ingresos o BPA del ejercicio siguiente, ya leída en `datum`): **cumplir al menos el extremo bajo de la guía.** Es el objetivo calibrado por la propia dirección.

La fecha límite es la del primer informe (10-Q o 10-K) cuyo periodo termine en el mes 12 o 24 o después, más el plazo legal de presentación. Se compara por fecha de cierre del periodo, no por fecha de presentación.

**Hitos de la tesis (los propone el modelo, 1 o 2).** Concretan **el motor** de la tesis: lo que tiene que pasar para que el escenario normal se cumpla. En DECK sería algo como «crecimiento en EE. UU. ≥ 0 durante 2 trimestres antes de sep-2027» o «días de cobro de vuelta por debajo de 38». Cada uno lleva:
- métrica de la lista, operador, umbral, trimestres seguidos, fecha límite (como mucho a 24 meses) y cita;
- una frase que diga **cómo se conecta con el escenario normal**: qué supuesto del normal no se cumpliría si el hito falla.

**Validación (Python):**
- Si la métrica es una de las del escenario (crecimiento de ingresos total, margen de caja, margen bruto u operativo), el umbral tiene que estar **entre el bajista y el normal**. Un hito más exigente que el normal o más laxo que el bajista se rechaza.
- Si es de un segmento, de una región o de capital circulante, no hay camino con el que compararlo. Basta con que tenga la frase de conexión y la cita.
- Se rechazan métricas que no existan, fechas fuera de rango, hitos sin cita y hitos que sean un criterio de invalidación con el signo cambiado.

**Estados:** pendiente, cumplido o vencido (pasada la fecha sin cumplirse). Se guardan con los criterios (por ejemplo, en la tabla `rule` con tipo `confirm` y una columna de fecha límite, mediante una migración) y con su historial en `rule_check`. En la ficha van en la pregunta 9, junto a los criterios de invalidación.

### A2. Cuadro de coherencia

Python comprueba en cada análisis que todas las estimaciones cuentan la misma historia. El resultado se muestra en el detalle, en la pregunta 8. Cada incoherencia **o se justifica con cita en la tesis o se rechaza**, igual que las tasas base:

1. **Orden:** bajista < normal < alcista en crecimiento, margen y valor.
2. **Tasas base:** percentil de cada supuesto (ya existe; justificación > p90, rechazo > p97).
3. **Guía:** ingresos y BPA del año 1 del escenario normal frente a la guía en vigor. Si el normal queda más de un 10 % por encima o por debajo del centro de la guía, hay que justificarlo.
4. **Historia propia:** crecimiento del normal frente al crecimiento de los últimos 3 años. Si es más del doble, o si pasa de crecer a decrecer, hay que justificarlo.
5. **Reinversión:** la coherencia del DCF que ya existe (más del doble de ingresos por dólar reinvertido que la historia).
6. **Seguimiento:** los hitos, los criterios de invalidación y las señales por escenario cumplen el esqueleto de la sección A. Los que no, se rechazan.
7. **Lo que descuenta el precio:** dónde cae frente a los tres escenarios. Es informativo: es el dato que la tesis tiene que explicar.

Los umbrales de los puntos 3 y 4 (10 %, el doble) son **una propuesta** (`"proposal": true`) que se revisa en la auditoría con las 29 empresas.

### B. Registro de revisiones

Cada ejecución de `federales deep check` deja una **revisión** por empresa analizada, en una tabla nueva (`review`):
- fecha, corte y motivo (resultados nuevos, regla activada, hito cumplido o vencido, cambio de precio o revisión periódica);
- estado de la tesis: **intacta, reforzada, debilitada o rota**, decidido por Python con reglas de `config/deep.json`;
- nivel de alerta (sección D);
- un texto breve que explica qué ha cambiado. Lo redacta el modelo con la skill, con cifras por marcadores, como en la ficha, y **solo cuando cambia el estado o el nivel**, para no gastar tokens en revisiones sin novedades.

### C. Camino esperado frente al real

Con la proyección año a año ya guardada, `deep check` compara cada trimestre los ingresos de 12 meses y el margen reales con el camino de cada escenario (interpolado por trimestre). El resultado es a qué escenario se parece más la empresa y cuánto se aparta, en números. Esto complementa las señales por escenario. Si hace falta guardar algo más que la proyección, se dice en el informe.

### D. Niveles de alerta de salida

En cada revisión, Python calcula un **nivel de alerta de salida**. Tiene dos causas, el precio y la confianza en la tesis, y se muestra la más alta. **No es una recomendación**: la decisión es siempre del usuario. Por el aviso legal del proyecto, el texto no dice «vender» ni «venta recomendada».

| Nivel | Por precio | Por la tesis |
|---|---|---|
| 4 · Alerta de salida alta | el precio alcanza el valor del escenario alcista | tesis rota: un criterio de invalidación activado |
| 3 · Alerta de salida | la rentabilidad implícita al precio de hoy cae por debajo de la tasa exigida (el precio supera el valor ponderado) | 2 o más hitos vencidos, o el camino real por debajo del bajista durante 2 trimestres |
| 2 · Salida posible | la rentabilidad implícita queda por debajo de la tasa + 2 puntos | 1 hito vencido, o el camino real más cerca del bajista que del normal |
| 1 · Signos de debilidad | — | alguna señal en ámbar, o tesis «debilitada» |
| 0 · Tesis intacta | — | nada de lo anterior |

- **La rentabilidad implícita se recalcula al precio más reciente**, con los mismos escenarios guardados y sin rehacer el análisis.
- El precio sale de un productor del repo (`federales fetch` o la instantánea de mercado de FAST). Si no hay ninguno que dé el precio del día, dilo en el informe; el precio diario llegará con la Fase 2.
- **Los umbrales de la tabla son una propuesta** (`"proposal": true` en la configuración, como los colores). Se revisan con los datos de las 29 empresas en la auditoría de cierre. Los niveles técnicos (soportes, tendencia) se añaden en la Fase 2, no aquí.

### E. Qué se ve

- En la ficha y en el HTML de cada empresa: los hitos en la pregunta 9, y un bloque «Seguimiento» con la última revisión, su estado, el nivel de alerta y el camino frente a los escenarios. Hasta la primera revisión dice «sin revisiones todavía».
- En la página índice: el nivel de alerta y el estado de cada empresa.
- `federales deep check` imprime una línea por empresa (estado, nivel y motivo) y escribe la revisión.

### F. Prueba y paso a todas las empresas

1. Aplica las rondas 5 y 6. Rehaz DECK (tesis y antítesis, no las lecturas), analiza NVDA y ejecuta `federales deep check` sobre las dos.
2. Presenta las dos fichas, los hitos (los de Python y los de la tesis), el cuadro de coherencia, la primera revisión de cada una y la decisión pendiente sobre el bajista (ronda 5, B). **Para y espera.** Es la última parada antes de las empresas restantes.
3. Con el visto bueno: ADBE y las 26 restantes, el recuento de uso de las variables, la página índice, un `deep check` final y el repaso de la base de datos. Después, la auditoría.

## Ronda 7: escenarios que se mojan, revisiones y fallos de método

> **Actualización del 2026-11-24.** El trabajo sigue en `docs/project/prompts/fase1_value.md` (estrategia `value_investing`). De esta ronda:
> - haz primero la **sección D**;
> - las secciones A–C se aplican dentro de esa fase;
> - la prueba de la sección F (NVDA, DECK y MLI) se sustituye por las paradas de `fase1_value.md`.
>
> El método de crecimiento a largo plazo (tamaño del mercado por cuota) es para la estrategia growth (roadmap, Fase 4), no para esta.

La revisión de NVDA (rondas 5 y 6) sacó a la luz un fallo de fondo. Los escenarios parten de los ingresos de los últimos 12 meses y aplican un crecimiento constante durante cinco años, limitado por tasas base demasiado gruesas. Con eso, una empresa que crece al 106 % sale con un escenario normal que cae desde su último trimestre.

Datos de NVDA:
- último trimestre: 96.221 M$, unos 385.000 M$ al año a ese ritmo;
- año 1 de cada escenario: bajista 304.484 M$ (−21 %), normal 351.444 M$ (−9 %), alcista 381.741 M$ (−1 %).

**Los tres escenarios suponen que las ventas bajan.** Esta ronda lo corrige y cierra lo pendiente. Lo aprobado por el usuario está marcado; lo que es propuesta tuya o mía, también. Las secciones A y E se **corrigieron el mismo día** (marcadas «corregido»); si ya habías empezado, vuelve a leerlas.

### A. Forma de los escenarios (aprobado)

1. **Crecimiento del año 1 y ritmo de frenada (corregido).** Cada escenario tiene dos parámetros de crecimiento:
   - el **crecimiento del año 1**;
   - una **vida media**: los años que tarda en reducirse a la mitad el exceso de crecimiento sobre el terminal. En los años 1–5, crecimiento del año t = terminal + (año 1 − terminal) · 0,5^((t − 1) / vida media).

   Después, como ahora, convergencia lineal al terminal en los años 6–10. Sustituye al crecimiento constante de los años 1–5. El crecimiento del año 5 **es un resultado**, no un supuesto que se tome de las tasas base.

   La vida media la propone el modelo para cada escenario, con evidencia: cartera contratada, ventaja, tamaño del mercado, capacidad de producción, competencia. La lectura es sencilla: «el exceso de crecimiento se frena a la mitad cada X años». El margen del año 5 no cambia.
2. **El año 1 se estima con confianza** a partir de lo que ya se sabe:
   - el ritmo actual (último trimestre × 4, con cuidado con la estacionalidad: compara con el mismo trimestre del año anterior);
   - la guía en vigor;
   - la cartera contratada (RPO) si la hay.

   El modelo lo propone con cita y Python comprueba la coherencia (punto B1).
3. **Las tasas base pasan a ser una comprobación, no la fuente del año 5 (corregido).** No se da por hecho que la empresa vaya a comportarse como las parecidas. Python muestra en qué percentil de su tramo cae el crecimiento de los años 2–5 que resulta de cada escenario. Por encima del p90 exige una justificación citada, pero **ya no se rechaza automáticamente por encima del p97** (sustituye a la regla de la ronda 3 para el crecimiento).
4. **Referencia para la ralentización de las empresas grandes** (para la comprobación del punto 3): tramos de tasas base **más finos por arriba** (25–50 %, 50–100 % y más de 100 %) y **por tamaño** (ingresos de menos de 1.000 M$, de 1.000 a 10.000 M$, de 10.000 a 100.000 M$ y de más de 100.000 M$). Si un tramo queda con menos de 30 casos, se junta con el contiguo y se dice. En NVDA el tramo de más de 100.000 M$ y más del 50 % de crecimiento tendrá muy pocos casos, o ninguno: dilo en la ficha («sin comparables históricos») y usa el tramo más cercano con muestra suficiente.
5. **El bajista queda libre** (ronda 5 B cerrada: sin ancla en el percentil 25), apoyado en la evidencia y con su percentil a la vista.
6. **El crecimiento que descuenta el precio** (DCF inverso) se recalcula con la misma forma. El año 1 es el del ritmo actual, y el parámetro que se despeja es la vida media: «el precio descuenta que el exceso de crecimiento se frene a la mitad cada X años». Si el precio queda por debajo incluso de una frenada inmediata, se despeja el crecimiento del año 1 con la vida media mínima, y se dice.

### B. Coherencia nueva

1. **Ritmo actual:** si los ingresos del año 1 de un escenario quedan por debajo del ritmo actual, o fuera de la guía en vigor, hay que justificarlo con cita (por ejemplo, una caída de pedidos documentada). Si no, se rechaza. Va al cuadro de coherencia.
2. **Los hitos se recalculan** con los caminos nuevos. Un hito que hoy ya se cumple con el ritmo actual no sirve: Python lo descarta y lo dice.

### C. Análisis fijo y revisiones (aprobado)

- **Un análisis es una foto a su fecha de corte y no se modifica nunca.**
- **Revisión por precio** (sin volver a leer documentos). Con el precio nuevo se recalcula todo lo que depende de él:
  - la valoración FAST de la empresa frente al universo de su corte, marcada como aproximada;
  - el DCF inverso;
  - el valor frente al precio y las rentabilidades implícitas;
  - el puesto en la pregunta 10 y las alertas.

  El modelo reescribe solo la tesis y las preguntas 3, 4, 8 y 10, con marcadores. La ficha muestra «valoración actualizada a <fecha>» y conserva la original en el desplegable. Se guarda como revisión, enlazada al análisis.
- **Precio diario:** adelanta a esta fase una descarga mínima del último cierre (Twelve Data, plan gratuito, caché local, por ejemplo `federales fetch prices`). Solo para las empresas analizadas. Añade `TWELVE_DATA_API_KEY` a `.env.example`; la clave la pone el usuario. Sin clave, `deep check` usa el último precio que haya y lo dice.
- **Revisión por resultados** (10-Q o 10-K nuevo): se rehace el análisis para que no repita lo mismo.
  1. Se leen solo los documentos nuevos; las lecturas anteriores salen de la caché.
  2. La tesis y los escenarios se rehacen **a ciegas**: la petición no incluye el análisis anterior.
  3. Python compara el análisis nuevo con el anterior (supuestos, valores, colores, hitos y criterios) y lo guarda enlazado (`parent_id`).
  4. Una petición de **conciliación** explica cada cambio relevante con cita de lo nuevo. Un cambio grande sin explicación queda marcado.
  5. La ficha nueva empieza con «Qué ha cambiado desde <fecha>».
- **Alertas (corrección de la ronda 6):** el precio solo cuenta para el nivel 3 (rentabilidad implícita por debajo de la tasa exigida) y el nivel 4 (precio en el valor del alcista). El nivel 2 por precio desaparece: contradecía «cumple los criterios» el mismo día del análisis, y el margen estrecho ya se ve en el color de la pregunta 10.

### D. Fallos que detectó la sesión (todos se arreglan antes de seguir)

- **Notas de resultados (8-K, EX-99) y titulares de Finnhub de NVDA:** NVIDIA presenta sus resultados en 8-K cada trimestre, así que su ausencia apunta a un fallo de descarga (filtro por nombre del anexo, ventana de fechas o límite de peticiones). Encuentra la causa y comprueba en DECK, ADBE y NVDA que se descargan. Sin ellas no hay guía, y la coherencia del año 1 no funciona.
- **XBRL, en Python** (no basta con que lo corrija el texto del modelo, porque los colores salen de Python):
  - los miembros jerárquicos de un eje (Data Center = Hyperscale + AI Clouds) se detectan y los pesos se calculan sobre los ingresos totales;
  - la concentración de clientes descarta los miembros que no son clientes (regiones o agregados como «United States And Europe Based End Customers»);
  - el calendario de vencimientos de deuda sale del último 10-K si el 10-Q no lo trae.
- **Relevos:** si la misma persona pasa de CFO a CEO (aunque sea interina), cuenta como un solo relevo, no como «CEO y CFO en el mismo año».
- **`buyback_net_reduction` de 139,3 %:** bajaron más acciones de las que se recompraron (709 M frente a 509 M). Revisa si las dos cifras miden lo mismo (acciones diluidas medias frente a acciones a cierre, split) y corrígelo o quita la métrica.
- **Validadores:** los nombres de producto con números (H200) no son cifras escritas a mano, y el umbral de un hito dentro de su descripción no es una cifra histórica.

### E. Fallos de método que he encontrado (propuestas: preséntalas con datos, no las apliques sin aprobación)

1. ~~**Márgenes de pico en empresas cíclicas.**~~ **Retirado (corregido):** el usuario ya lo decidió en la ronda 2. El margen de partida es el de los últimos 12 meses sin extraordinarios citados, y el margen del año 5 de cada escenario lo propone el modelo con evidencia y con su percentil en las tasas base de cambio de margen. No se cambia. Lo que sigue queda solo como registro: La estrategia mid/large no excluye las cíclicas, y el margen de partida es el de los últimos 12 meses. Una empresa en lo alto del ciclo (cobre, equipos eléctricos, restauración) sale barata en FAST y con un escenario normal sobre márgenes de pico. Es la otra cara del problema de NVDA y un camino típico hacia la trampa de valor.

   **Propuesta:** si el margen de los últimos 12 meses supera en más de X puntos su mediana de 7 años (o la empresa está en una industria cíclica de la FF48), el normal parte del margen de ciclo y no del de los últimos 12 meses, salvo justificación con cita. Además, va al cuadro de coherencia («margen de partida frente a su ciclo»).
2. **Probabilidades (corregido):** se quedan fijas, 25/50/25, por ahora. Las probabilidades por empresa (a partir de la resiliencia, el historial de sorpresas frente a la guía, etc.) se estudian después; están en el roadmap. No hace falta nada en esta ronda.
3. **Inversión (aprobado, corregido):** la inversión no se penaliza. DEEP la analiza a fondo:
   - en la pregunta 8, el margen de caja con solo el capex de mantenimiento (capex hasta la amortización), como dato informativo junto al FCF;
   - en la pregunta 5, si la inversión está dando retornos: los ingresos ganados por dólar reinvertido (ya existe) y lo que dicen los documentos.

   No cambia la valoración de DEEP.
4. **Sesgo de supervivencia de las tasas base:** del 23 % al 30 % de los casos desaparece. Como las tasas base se usan para frenar el optimismo, ese sesgo las hace más permisivas, no más estrictas. Que conste en la ficha (ya consta) y en la auditoría.

### F. Prueba

1. Aplica A–D. Rehaz **NVDA** (tesis, antítesis y redacción; las lecturas, de la caché, más los 8-K que falten) y **DECK** (para comprobar que la forma nueva no cambia lo que estaba bien).
2. Analiza **MLI** (Mueller Industries, puesto 7 de mid/large): una industrial ligada al precio del cobre, un perfil distinto a NVDA y DECK.
3. Ejecuta `deep check` con el precio del día si ya hay clave de Twelve Data.
4. Presenta:
   - NVDA antes y después (año 1, valores y rentabilidades);
   - DECK antes y después;
   - la ficha de MLI;
   - la causa del fallo de los 8-K;
   - los datos de E3 en las tres empresas;
   - una propuesta de vidas medias por defecto, por si el modelo no tiene evidencia, con los datos de las tres.

   **Para y espera.**

**No lances las empresas restantes:** la valoración de FAST se va a cambiar (roadmap) y eso cambiará la selección.

## Cómo se ejecuta DEEP (para cualquier agente)

Esta sección sirve a cualquier herramienta: Claude Code, Antigravity u otra. El proceso no depende de ella.

**Preparación:**
- Lee `AGENTS.md`, `docs/project/PROJECT_MEMORY.md`, `docs/project/ROADMAP.md`, este mandato, `docs/deep/diseno.md` y `.agents/skills/deep-llm/SKILL.md`. Este último tiene las reglas para contestar como LLM y es obligatorio aunque tu herramienta no use «skills» (es la única copia; la de `.claude/skills` solo remite a ella).
- Python con las dependencias: `C:\Users\angel\AppData\Local\Python\pythoncore-3.14-64\python.exe` (el primero del PATH no las tiene). El comando es `<python> -m src.cli …` y los tests, `<python> -m pytest`.
- `.env` tiene las claves: no lo leas ni lo subas. `DEEP_LLM_BACKEND=skill` es el valor por defecto.

**El ciclo, empresa a empresa:**
1. `<python> -m src.cli deep --run-dir data/runs/2026-11-22_mid-large --only DECK` (o `data/runs/2026-11-22_small`). Python descarga, calcula y, cuando necesita al LLM, escribe peticiones en `data/deep/queue/<key>.request.json` y se para.
2. **Tú haces de LLM:** contestas cada petición en `data/deep/queue/<key>.response.json` siguiendo `SKILL.md` al pie de la letra, solo con la información de la petición y nunca con lo que sepas de la empresa. Mientras haces de LLM no tocas código, base de datos ni peticiones.
3. Vuelves a lanzar el mismo comando. Python valida las respuestas (citas literales, fechas, cifras). Si alguna falla, escribe un reintento (`…:retry1`) con los errores; si no, pasa a la etapa siguiente: lecturas → tono de noticias → tesis → antítesis → redacción.
4. Se repite hasta que el comando termina sin peticiones pendientes y escribe la ficha, el detalle y el HTML.

**Reglas:**
- Las cifras las pone siempre Python. Si una respuesta necesita una cifra que no está en la petición, no la inventes: deja el dato fuera y dilo en el informe.
- Contestar peticiones (como LLM) y cambiar código (como programador) van separados. Un fallo del proceso se corrige en el código, nunca a mano en la base de datos ni en las respuestas.
- Todo es incremental: una segunda ejecución sin documentos nuevos no genera peticiones, y si te paras a mitad se retoma lanzando el mismo comando.
- Commits locales en `main` cuando algo verificado funciona; sin push (lo hace la sesión central al cerrar la fase, con permiso del usuario).

## Decisiones que son del usuario (principio 8)

Las de las rondas 3 a 7 ya están tomadas (la ronda 5 B queda cerrada: bajista libre). Siguen pendientes las propuestas de la sección E de la ronda 7 y los umbrales marcados como propuesta, que se revisan en la auditoría. Cualquier umbral, fórmula o fuente nueva que aparezca al aplicarlas se plantea con tu recomendación y con datos; no la decidas tú.

## Paradas

1. ~~Plan en `docs/deep/diseno.md`~~ (hecho).
2. ~~Ronda de decisiones con ADBE y DECK~~ (hecha: ronda 3).
3. ~~Prueba de la ronda 3 con DECK~~ (aprobada con retoques: ronda 4).
4. ~~Ronda 4 con DECK y su HTML~~ (aprobada con retoques: ronda 5).
5. ~~Rondas 5 y 6: DECK rehecho, NVDA y su primera revisión~~ (hecha: ronda 7).
6. **Ronda 7: NVDA y DECK rehechos, MLI** (sección F de la ronda 7). Para y espera.
7. **Cambio de la valoración de FAST** (roadmap, 1.5g), fuera de esta fase de DEEP. Cambiará la selección.
8. **Las empresas de la nueva selección,** con el recuento de uso de las variables, la página índice, un `deep check` final y el repaso de la base de datos (qué guarda, qué no, cómo conserva el histórico).
9. **Auditoría de cierre** en `docs/audits/fase1.md`, con la propuesta de qué variables se borran y de la métrica principal de comparación.

## Tu primera respuesta

Si vienes de otra herramienta o de una fase anterior, resume en pocas líneas cómo funciona hoy DEEP (el ciclo de peticiones, qué valida Python, las tablas principales de la base de datos y en qué parada estamos), para que el usuario sepa que tienes el contexto. Después aplica la ronda 7 (secciones A–D), rehaz NVDA y DECK, analiza MLI y ejecuta `deep check`. No hace falta que esperes la aprobación del plan.
