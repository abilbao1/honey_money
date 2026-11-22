Vas a llevar a cabo la Fase 0.9 del proyecto federales: el método nuevo de FAST, parametrizado por estrategia. Al cerrarla, FAST queda terminado.

## Contexto

Federales es una herramienta gratuita para investigar y seguir inversiones en empresas estadounidenses, para uso propio y de un grupo de amigos. No es asesoramiento financiero.

FAST es la primera parte del embudo:
- un filtro por estrategia;
- un score mecánico.

Las empresas seleccionadas pasan a DEEP, la valoración por escenarios con LLM, que es la siguiente gran fase. Hay dos estrategias:
- **mid/large compounder:** empresas consolidadas que aumentan su valor por acción durante años;
- **small asymmetry:** empresas pequeñas con mucho potencial al alza y supervivencia suficiente.

Lee, por este orden:
- `AGENTS.md`, que son las reglas de trabajo y son obligatorias;
- `docs/project/PROJECT_MEMORY.md`;
- `docs/project/ROADMAP.md` (Fase 0.9);
- **`docs/scoring/metodo_por_estrategia.md`**: es el diseño de esta fase. Las decisiones del usuario están en sus secciones 9 y 11 y prevalecen sobre el resto del documento. Las cifras de las secciones 1 y 10 se midieron con la extracción antigua;
- `docs/audits/fase0_8.md`: la extracción única y el catálogo de 126 métricas sobre los que construyes, con su cobertura y los problemas de datos encontrados;
- `docs/audits/fase0_7.md`: el diagnóstico, para el contexto de los hallazgos de método (H17–H25) y las decisiones D2, D3, D4 y D6, que esta fase resuelve.

El autor no lee el código: juzga por resultados. Tus informes tienen que ser comprensibles sin mirar el código y explicar cada cambio con empresas concretas.

**Dónde estamos.** La Fase 0.8 dejó una sola extracción de datos, correcta y con control de antigüedad, y un catálogo de métricas que usan el filtro y el score. El método todavía es el antiguo. Con los datos correctos, mid/large tiene 125 candidatas y 17 empresas con score ≥ 85, y otras 25 entre 80 y 85; small, 150 candidatas. Cada fase de datos ha destapado errores que nadie había visto. Tenlo presente: comprueba los datos de las empresas que decidan el resultado, no solo el código.

**Por qué esta fase.** El Company Score actual tiene tres problemas:
- **solo mide calidad histórica y no mira el precio.** Entre las seleccionadas para DEEP, el precio sobre el flujo de caja libre va de 8 a 60, y el score no lo distingue;
- **es una media que compensa:** un buen margen tapa un riesgo grave;
- **usa las mismas curvas para todos los negocios:** ninguna empresa con margen bruto inferior al 50 % llega a DEEP.

Además, solo existe para mid/large. Small solo tiene un filtro y una ordenación por precio. El usuario ha decidido un método nuevo, común a las dos estrategias, en el que **todo lo que diferencia a una estrategia vive en su `.json`**.

## Objetivo

1. **Un único motor para todas las estrategias,** que lee de la estrategia todo lo que aplica. La configuración será grande y eso está aceptado. La política del score pasa al `.json` de cada estrategia, con su versión (M10). Cada parámetro tiene efecto o no existe. Si la estrategia nombra una métrica que no está en el catálogo, la ejecución se para con un error claro.
2. **El filtro es la higiene y el mandato** (M2).
   - **Qué contiene:**
     - las exclusiones de universo y de sector, con una sola definición de sector para filtro y score (0.7, H17);
     - los emisores extranjeros, también en small: hoy entran DLO y TEN (0.7, H21; 0.8);
     - los bancos y las aseguradoras en small, salvo que la estrategia del usuario los defina;
     - la política de datos insuficientes;
     - el distress, en las supervivientes de las dos estrategias;
     - las reglas de mandato que decida el usuario, con zona de transición opcional.
   - **Qué sale de él:** las reglas económicas continuas de hoy pasan al score. Son el crecimiento, la dilución del 2 %, el FCF del 12 % y la rama B.
   - **Un solo motor de reglas declarativo.** `rules_v1` y sus evaluadores en Python se borran, y lo que haya que conservar de small se reescribe como reglas declarativas (0.7, D6).
3. **Dos scores por empresa:**
   - **Calidad,** por pilares:
     - las métricas se puntúan con curva fija, frente a empresas parecidas o con una mezcla (M4);
     - la rentabilidad se mide sobre activos y capital (M5);
     - el peso de un dato que falta se reparte dentro del pilar, con tope, y la cobertura mínima se exige por pilar (M7);
     - la ponderación por antigüedad se mantiene.

     A esa calidad se le aplican las **penalizaciones multiplicativas** (M6), con la integridad contable como penalización y no como componente.
   - **Valoración:** rentabilidades sobre el valor de empresa frente al universo, más el precio relativo a la calidad por regresión transversal, que solo se usa si su ajuste es aceptable (M8).

   La salida enseña los dos scores. En la calidad, enseña la nota de cada pilar y cuánto ha restado cada penalización.
4. **Selección para DEEP** (M9). Sustituye al umbral de 85, que no se recalibra. Tiene un mínimo de calidad, combinación geométrica de calidad y valoración con el peso del precio propio de cada estrategia, número máximo de empresas y margen de permanencia frente a la ejecución anterior. El pipeline puntúa y selecciona **cualquier** estrategia, no solo mid/large.
5. **Las dos estrategias configuradas:**
   - **Calidad de mid/large:** se construye **rescatando los componentes actuales**, reorganizados en pilares según la tabla de la sección 9 del diseño. Se quitan los dobles conteos, el diferencial del ROIC y la liquidez que castiga el circulante negativo, salvo que demuestres que aportan.
   - **Calidad de small, penalizaciones y valoración de las dos:** hay que diseñarlas. El usuario está pensando su estrategia small. Si te la entrega, se aplica tal cual. Si no, propones tú una configuración razonada con datos reales y con la evidencia del diseño (G-score, supervivencia, apalancamiento operativo, dilución), y el usuario decide.
6. **Tipo de negocio (M3), decidido con datos.** La sección 10 del diseño mide la viabilidad. El sector es viable ya. El ciclo de vida de Dickinson, en su versión literal, tiene ruido en empresas con mucha caja. Mide:
   - la versión ajustada (inversión sin activos financieros, suma de 3 años);
   - su estabilidad entre cortes;
   - los grupos de comparación posibles (industrias de Fama y French frente al modelo económico).

   Con eso, propón qué papel tiene cada clasificación. Lo que no sea estable se muestra en la salida y no decide.
7. **Datos que deciden, comprobados.**
   - **Controles de plausibilidad** en el catálogo, que marquen el dato y lo dejen fuera con motivo:
     - errores de escala ×1.000. Por ejemplo, Tigo Energy declara 103.536 M$ de ingresos con una etiqueta y 103,5 M$ con otra, y la regla de «gana la mayor» tomaría la errónea;
     - saltos interanuales inverosímiles;
     - signos imposibles.
   - **Contraste con el 10-K** de las cifras clave (ingresos, beneficio operativo, FCF, deuda, caja, acciones) de **cada empresa que pase a DEEP** con el método nuevo, como test o como comprobación que se repite en cada ejecución. Es tu decisión.
8. **Pendientes de datos de la 0.8,** que se hacen aquí:
   - la amortización cuando la empresa cambia de etiqueta entre informes (hoy el 7 % de las supervivientes de mid/large tiene el EBITDA igual al beneficio operativo);
   - llevar a la configuración los literales que quedan: la banda del tipo impositivo (10 %–40 %) y los rangos del validador;
   - quitar de `requirements.txt` las dependencias que solo traía edgartools, con la comparación con la salida de referencia que exige `AGENTS.md`;
   - poner al día el README (`config/financial_data.json`, `config/distress.json` y el método nuevo).

## Criterios de éxito (los comprueba la auditoría de cierre)

- **Configuración:**
  - mid/large y small se definen solo con su `.json`, y una tercera estrategia de prueba en un directorio temporal funciona sin tocar el código;
  - los tests demuestran que cada parámetro de la estrategia tiene efecto.
- **Comportamiento demostrado con tests de casos conocidos:**
  - una penalización no se compensa con buenas notas;
  - un dato que falta no cuenta como malo;
  - una empresa de margen bajo y rotación alta no queda castigada por su margen;
  - la selección combina calidad y precio como dice la estrategia;
  - el margen de permanencia funciona.
- **Comparación del método nuevo con el actual sobre los datos de la 0.8,** a la fecha de hoy y en los cortes disponibles:
  - quién entra y sale de DEEP en cada estrategia, y por qué;
  - cómo cambian los rankings;
  - la estabilidad entre cortes;
  - casos que el método nuevo debe tratar bien (por ejemplo, empresas de calidad similar con precios muy distintos, o compounders de margen bajo).
- **Sin legado:** desaparecen el score antiguo, `fast_scoring.json` como política común si se integra en las estrategias, `rules_v1`, los evaluadores en Python y la configuración que no hace nada.
- **Ejecución completa:** online y offline de las dos estrategias. El test «incremental = completa» sigue en verde y los tiempos no empeoran de forma apreciable.
- **Tests en verde.**
- **FAST terminado:** la auditoría lista lo que queda aceptado como limitación de la fuente y confirma que no queda nada del método descrito sin aplicar.

## Indicaciones específicas

- **Autonomía.** Tienes más detalle que quien escribe esto. El diseño fija la arquitectura y las decisiones. El cómo, el orden y las fórmulas concretas dentro de ese marco son tuyos. Si encuentras una forma mejor de cumplir una decisión, o un problema que el diseño no prevé, explícalo.
- **Decisiones metodológicas.** Los pesos, curvas, umbrales, penalizaciones, el peso del precio y el papel del tipo de negocio son del usuario. Proponlos con tu recomendación razonada y con su efecto medido sobre datos reales: qué empresas suben o bajan y quién entra en DEEP. Agrúpalos en **una ronda de decisiones**, como mucho dos. No inventes valores definitivos sin aprobación.
- **Antes de proponer pesos,** repite con los datos de la 0.8 las mediciones del diseño: la correlación entre el score y el precio, el sesgo por margen bruto y la cobertura del tipo de negocio. Se hicieron con la extracción antigua.
- **Dato que falta y que puede ser cero.** En las recompras, los dividendos o la deuda, que falte el dato puede significar «no hace» y no «no se sabe». Decide, métrica a métrica, cuándo un dato que falta cuenta como cero, y justifícalo con casos.
- **Sin backtest de rentabilidad.** El universo histórico solo existe desde 2026-09-08 y hay sesgo de supervivencia. Calibra por coherencia y estabilidad, y dilo así en el informe. Puedes usar cortes anteriores para medir estabilidad, avisando del sesgo.
- **El precio en FAST ordena, no valora.** Nada de DCF ni de coste de capital en esta fase: son de DEEP. Si alguna métrica necesita una tasa de descuento, anótalo.
- **Datos reales.** Toda cifra de los informes sale de una ejecución. Los scripts de análisis van al directorio temporal de la sesión, no al repo.
- **Paradas obligatorias:**
  1. el plan inicial;
  2. la ronda de decisiones;
  3. la auditoría de cierre (`docs/audits/fase0_9.md`).
- **Fuera de alcance:**
  - DEEP;
  - el coste de capital;
  - la base de datos local (Fase 0.10);
  - el análisis técnico;
  - cambios en la extracción, salvo errores, que se anotan y se corrigen con el mínimo cambio.

## Git

Trabaja sobre `main`. Si tu sesión está en otra rama o worktree, fusiónala en `main` al cerrar y bórrala. Haz commits locales durante la fase. El push solo se hace cuando el usuario apruebe la auditoría de cierre.

## Tu primera respuesta

Confirma en pocas líneas que has entendido el objetivo. Después investiga: el diseño, el catálogo de la 0.8, el motor y las estrategias actuales, y los métodos citados en el diseño si te hace falta. Lo de arriba es **lo que queremos conseguir**; cómo hacerlo es tu análisis. Presenta tu plan:
- cómo vas a construir el motor genérico y en qué orden vas a sustituir lo antiguo sin romper la ejecución;
- qué rescatas del score actual y qué no, con el motivo;
- cómo vas a medir cada decisión, M3 incluida, y la estabilidad;
- qué decisiones llevarás a la ronda y con qué datos.

No modifiques código hasta que el plan esté aprobado.
