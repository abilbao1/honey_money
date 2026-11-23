Vas a continuar la Fase 1 del proyecto federales: **DEEP**, el análisis en profundidad de las empresas que selecciona FAST, junto con la **base de datos local** donde se guarda.

Este mandato es la versión revisada del 2026-11-23. Sustituye al anterior y a las instrucciones sueltas de la ronda 2. La fase no empieza de cero: lo que ya funciona se conserva y se reorganiza.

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

**Ya funciona** (se conserva):
- `federales deep` sobre ADBE y DECK de punta a punta: documentos por fecha, señales, lectura con citas verificadas, tesis, antítesis, DCF y DCF inverso, criterios de invalidación, ficha y base de datos SQLite;
- el escenario «lo que descuenta el precio»;
- segmentos desde el XBRL;
- Form 4 y 13D;
- noticias de Finnhub (devuelve tres meses por petición: pide mes a mes para cubrir el año);
- I+D del software;
- el LLM por API (`src/llm`) o con la skill `deep-llm`.

**A medias** cuando se paró la sesión anterior:
- `config/industries_ff48.json`, sin commit;
- las migraciones numeradas de `src/db.py`.

Revísalos y continúa desde ahí.

**Sin hacer:** el camino por API no se ha probado nunca con DEEP; las 34 llamadas al LLM las contestó la skill.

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
- Una de las dos empresas se ejecuta por API, y comparas calidad y coste con la skill.

## Decisiones que son del usuario (principio 8)

Plantéalas con tu recomendación y con datos de ADBE y DECK; no las decidas tú:
- los percentiles de las tasas base que exigen justificación y los que rechazan;
- los pasos de la sensibilidad;
- la definición de la rentabilidad implícita ponderada (sobre flujos ponderados o como media de rentabilidades);
- los umbrales de «no cumple su guía», «recompra caro o deteriora fondo de comercio» y de la coherencia del DCF;
- la lista cerrada de tipos de ventaja;
- cualquier fuente nueva.

## Paradas

1. **Plan:** antes de programar lo nuevo, añade a `docs/deep/diseno.md` una sección corta (una página como mucho) con:
   - cómo encaja todo en las diez preguntas;
   - qué tablas cambian;
   - qué falta por medir de cada fuente nueva.

   Preséntamela y espera.
2. **Ronda de decisiones,** con ADBE y DECK repetidas (una por API), junto con el **repaso de la base de datos**: qué guarda, qué no, cómo conserva el histórico y cómo cambia el esquema. Para antes de pasar al resto de empresas.
3. **Resto de empresas,** de forma incremental y reanudable, con el recuento de uso de las variables.
4. **Auditoría de cierre** en `docs/audits/fase1.md`, con la propuesta de qué variables se borran y de la métrica principal de comparación.

## Tu primera respuesta

Confirma en pocas líneas que entiendes:
- la estructura de las diez preguntas;
- la regla de que una variable sin pregunta se borra;
- que lo ya hecho se conserva.

Después revisa lo que quedó a medias (`config/industries_ff48.json`, `src/db.py`) y presenta la sección del diseño. No programes lo nuevo hasta que lo apruebe.
