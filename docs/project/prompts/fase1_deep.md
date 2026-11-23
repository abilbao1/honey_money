Vas a llevar a cabo la Fase 1 del proyecto federales: **DEEP**, el análisis en profundidad de las empresas que selecciona FAST, junto con la **base de datos local** donde se guarda.

## Contexto

Federales es una herramienta gratuita para investigar y seguir inversiones en empresas estadounidenses, para uso propio y de un grupo de amigos. No es asesoramiento financiero: el lenguaje es «cumple los criterios», «rango de valor estimado», nunca «comprar» o «vender».

Lee, por este orden:
- `AGENTS.md`: reglas de trabajo, obligatorias;
- `docs/project/PROJECT_MEMORY.md`: la sección 4 («DEEP» y «Modelos de lenguaje») y el registro de decisiones;
- `docs/project/ROADMAP.md` (Fase 1);
- `docs/audits/fase0_9.md`: qué produce FAST hoy y con qué limitaciones;
- `docs/scoring/metodo_por_estrategia.md`, sección 12: cómo elige FAST.

El autor no lee el código: juzga por resultados. Tus informes tienen que entenderse sin mirar el código y explicarse con empresas concretas.

**Dónde estamos.** FAST está terminado:
- un solo motor; cada estrategia es un `.json`;
- cada ejecución deja unas 15 empresas por estrategia, de calidad y a buen precio relativo, con sus cifras clave contrastadas con el 10-K;
- de un trimestre a otro se conservan de 10 a 14.

Ya existe:
- `src/llm`: Groq con gpt-oss-120b y Gemini de respaldo, con control de límites;
- `src/fetch`: descargas de EDGAR (índice de presentaciones, 10-K, 10-Q y 8-K para el distress, estados del 10-K);
- `src/deep/fast_reader.py`: lee la salida de FAST.

Del DEEP antiguo no queda nada aprovechable: la valoración experimental de FAST se borró en la 0.9.

## Qué queremos

**Objetivo:** un análisis completo de cada empresa que FAST selecciona y una visión del futuro de la empresa respaldada por números.
- Se presenta en tres escenarios (bajista, normal y alcista). Cada uno lleva sus supuestos, citados, sus proyecciones y su rango de valor.

**El peligro principal que debe detectar es la trampa de valor:**
- la empresa parece barata y sus fundamentales históricos son buenos (por eso la eligió FAST);
- pero está perdiendo fuerza y no va a ser capaz de revertirlo.

La pregunta que DEEP debe responder para cada empresa es: **¿lo que la hace barata es pasajero o es un deterioro estructural?**

**Cómo, en grandes bloques.** El diseño concreto es tuyo, pero respeta este reparto:

1. **Recopilar** (Python, sin LLM): documentos y datos con su fecha de publicación (point-in-time) en la base de datos.
2. **Señales numéricas** (Python): todo lo que indique pérdida de fuerza y se pueda medir; la lista provisional está abajo. Lo que se mide con números no se le pregunta al LLM.
3. **Lectura** (LLM): cada documento se lee una sola vez con un cuestionario fijo por tipo de documento.
   - Devuelve hechos estructurados con cita literal y su tipo (hecho, declaración de la dirección, inferencia).
   - Lo leído se guarda y no se vuelve a leer.
4. **Tesis** (LLM): con FAST, las señales y la lectura, propone los supuestos de cada escenario, cada uno citado. Debe explicar el porqué de las señales y si los planes de la empresa para revertirlas son creíbles.
5. **Antítesis** (LLM, pasada separada): un pre-mortem.
   - Parte de «es dentro de tres años y la inversión ha salido mal: ¿por qué?».
   - Debe defender expresamente la hipótesis de trampa de valor.
   - Cada objeción material acaba respondida, aceptada como riesgo o trasladada al escenario bajista.
6. **Números** (Python): proyecciones por escenario, DCF por escenario y **DCF inverso**, que dice qué crecimiento o decrecimiento descuenta ya el precio.
   - El DCF inverso es el puente entre «parece barata» y «está perdiendo fuerza». Compara lo que descuenta el precio con lo que muestran las señales.
   - El LLM nunca produce las cifras finales.
7. **Salida:**
   - una ficha de una página por empresa, con las señales rojas primero;
   - la tesis completa;
   - **criterios de invalidación medibles**, definidos sobre métricas que Python pueda volver a calcular, por ejemplo «el crecimiento orgánico baja del 3 % dos trimestres seguidos». Se guardan en la base de datos para que el seguimiento (fases 3 y 5) los vigile. La idea es que la salida de una posición la decidan reglas, no sensaciones.

## Información: qué entra y qué no (provisional)

Fuentes **gratuitas y de formato uniforme**, que no cambie de una empresa a otra. Comprueba la viabilidad real de cada una. Si una cuesta mucho o su formato no es fiable, se queda fuera y lo explicas.

**Entra:**

| Tipo | Qué | Fuente |
|---|---|---|
| Tendencia | Aceleración o frenazo trimestral de ingresos y beneficio bruto; márgenes por trimestre; obligaciones de desempeño pendientes (RPO), cartera de pedidos e ingresos diferidos; días de cobro e inventario frente a ventas; capex frente a amortización; I+D y remuneración en acciones sobre ventas | companyfacts (ya descargado) |
| Cuota | Crecimiento frente a la mediana de su industria (Fama y French 12, o más fina si hay muestra) dentro de nuestro universo; ingresos por segmento | Nuestro universo. Los segmentos no están en companyfacts: valora los *Financial Statement and Notes Data Sets* de la SEC (tienen dimensiones XBRL). Si no es viable, fuera |
| Sector, mirando adelante | Indicadores adelantados agregados de la industria: RPO, cartera de pedidos, ingresos diferidos e inventarios de las empresas del grupo frente a sus ingresos | companyfacts del universo |
| Lo que dice la empresa | Negocio, competidores, clientes clave, riesgos, explicación de resultados, guía, proyectos e inversiones previstas | 10-K (apartados 1, 1A y 7), 10-Q (MD&A), 8-K 2.02 (nota de resultados, anexo 99.1), 8-K 7.01/8.01 si traen presentación a inversores |
| Cambios de redacción («Lazy Prices», Cohen, Malloy y Nguyen) | Similitud de los riesgos (1A) y del MD&A (7) frente al año anterior: Python mide cuánto cambia y avisa si cambia mucho; al LLM solo le llegan los párrafos nuevos o cambiados | 10-K actual y anterior |
| Hechos relevantes | Salidas de directivos (5.02), cambio de auditor (4.01), contratos (1.01/1.02), compras y ventas de empresas (2.01), reestructuraciones y deterioros (2.05/2.06) | 8-K por apartado: Python los detecta y el LLM los lee |
| Los de dentro | Compras y ventas de directivos en el mercado abierto, separando los planes automáticos 10b5-1; activistas | Form 4 (XML estructurado, o los *Insider Transactions Data Sets* trimestrales de la SEC); 13D en XML (obligatorio desde diciembre de 2024). Estudia la viabilidad y entra solo si es gratis y fácil de manejar |
| Noticias y sentimiento | Titulares y tono de prensa como contexto, nunca como nota: un mal sentimiento no implica que la empresa sea mala; sirve para ver si el mercado ya descuenta el problema | Un solo proveedor gratuito (valora el plan gratuito de Finnhub y el de Alpha Vantage, de unas 25 peticiones al día; comprueba los límites reales). Opcional: si falla, DEEP sigue sin él |

**Fuera de la v1** (al backlog si lo ves útil):
- transcripciones de las conferencias de resultados (sin fuente gratuita fiable);
- datos de mercado (momentum, posiciones cortas, volatilidad): van al análisis técnico (Fase 2);
- tasas base históricas de crecimiento;
- series macro o sectoriales de FRED;
- fuentes específicas de sector (FDA, contratos públicos, patentes);
- 13F;
- remuneración de la dirección (DEF 14A);
- reseñas de empleados.

## Base de datos local

Forma parte de esta fase:
- **SQLite**, con la librería estándar; un solo fichero en `data/`, fuera de git;
- guarda empresas (por CIK), ejecuciones de FAST con su procedencia, la selección para DEEP, documentos (índice con su fecha, no el texto si ya está en caché), lecturas del LLM, señales, tesis, antítesis, escenarios y criterios de invalidación;
- solo se crean las tablas que algo usa ya;
- las cachés y descargas grandes siguen siendo ficheros;
- todo lo que dependa de una fecha guarda esa fecha, para que la Fase 6 pueda comparar más tarde los supuestos con lo que pasó de verdad.

## Coste y límites del LLM

- Hay que diseñar para el plan gratuito. Groq da unos 200.000 tokens al día con gpt-oss-120b según fuentes de terceros; comprueba el límite real en la cuenta.
- Un 10-K completo puede ocupar buena parte de esa cifra, así que:
  - lectura incremental: solo empresas nuevas y documentos nuevos;
  - solo los apartados que interesan y, en los 10-K siguientes, solo lo que cambia;
  - modelos pequeños para la lectura y el grande para la tesis y la antítesis, si la calidad lo permite;
  - DEEP debe poder **reanudarse**: si se agota el cupo del día, sigue al día siguiente donde lo dejó.
- **Mide y presenta el coste:** tokens y tiempo de una empresa nueva y de una actualización trimestral, y cuántos días tarda la primera pasada sobre las 15 de una estrategia.

## Criterios de éxito

- `federales deep` (u otro subcomando con ese papel) analiza las empresas seleccionadas de una ejecución de FAST de punta a punta y deja su salida en la base de datos y en una ficha legible.
- **Vertical primero:**
  - una empresa de extremo a extremo, aunque sea tosca;
  - después, refinar;
  - después, el resto.
  - Propongo **ADBE** como primera: está en DEEP hoy, es barata para su calidad y el debate sobre ella es justamente si la IA la está debilitando de forma estructural. Si los datos no la hacen adecuada, propón otra.
  - Después una segunda, de perfil distinto, para comprobar que el método no depende de la empresa.
- Cada afirmación de la tesis y la antítesis tiene cita verificable. Un validador sencillo rechaza:
  - citas que no están en los documentos;
  - documentos posteriores a la fecha de corte;
  - cifras que no cuadran con los datos.
- Las señales numéricas tienen tests con casos conocidos.
- Una segunda ejecución sin documentos nuevos no gasta tokens.
- Las cifras finales (proyecciones, DCF, DCF inverso) salen de Python y se pueden reproducir.
- Los criterios de invalidación se pueden volver a calcular con Python sobre datos nuevos.

## Decisiones que son del usuario (principio 8)

Plantéalas con tu recomendación y con datos; no las decidas tú:
- **Señales:** cuáles cuentan como señal de deterioro, sus umbrales y cómo se combinan; por ejemplo, si hay una lista de comprobación de la trampa de valor con un resultado.
- **Valoración:** política de tasa de descuento y tasa terminal (unifica las hipótesis de coste de capital que existían en FAST); horizonte por escenario.
- **Escenarios:** cómo se asignan las probabilidades y la métrica de comparación entre empresas (la decidida está en la memoria; propón ajustes si los datos lo piden).
- **Invalidación:** el formato de los criterios.
- **Fuentes:** cualquier fuente que quieras añadir o quitar de la lista provisional.

## Paradas

1. **Plan inicial:** antes de programar, presenta un diseño corto en `docs/deep/diseno.md` (2–3 páginas como mucho). Debe recoger:
   - la viabilidad comprobada de cada fuente;
   - el esquema de la base de datos;
   - el coste estimado;
   - las decisiones pendientes.
2. **Ronda de decisiones metodológicas,** cuando tengas la primera vertical funcionando y puedas enseñar resultados reales.
3. **Auditoría de cierre** en `docs/audits/fase1.md`.

## Tu primera respuesta

Confirma en pocas líneas que entiendes el objetivo, en especial la trampa de valor y el reparto entre Python y el LLM. Después investiga el repositorio y las fuentes (descarga muestras reales: un 10-K de ADBE, un Form 4, un 8-K 2.02, un fichero de los data sets) y presenta el diseño. No programes hasta que lo apruebe.
