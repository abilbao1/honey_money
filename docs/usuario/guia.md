# Guía de federales

federales es una aplicación local y gratuita para descubrir empresas estadounidenses, estudiarlas y seguir tu cartera y tu lista de vigilancia. Te ayuda a responder tres preguntas: por qué una empresa cumple los criterios de una estrategia, qué rango de valor estimado se obtiene con sus supuestos y qué hechos justificarían revisar la tesis. Es una herramienta de análisis y seguimiento. **No es asesoramiento financiero.** Tú decides qué hacer y registras las operaciones de tu bróker.

## El recorrido de una empresa

| Etapa | Qué ves | Qué decides |
|---|---|---|
| **Macro** | Situación de los tipos, crédito, volatilidad e índices. Una orientación para repartir el dinero nuevo entre estrategias, con el motivo de los ajustes. | Si es buen momento para buscar empresas en una estrategia determinada y cuánta liquidez quieres reservar. El reparto de Macro es orientativo. |
| **FAST** | Las empresas que cumplen el mandato y el filtro de datos. Cada una tiene una nota de calidad, otra de valoración y una combinada. La puerta indica selección automática, elegibilidad manual o bloqueo. | Qué candidatas merece la pena estudiar. «Automática» se refiere a la selección para DEEP. La elegibilidad manual conserva los requisitos de calidad, cobertura y contraste con el informe anual. |
| **DEEP** | Qué sostiene el negocio, qué puede deteriorarlo, qué descuenta el precio, qué rango resulta bajo distintos supuestos y qué hitos merece la pena vigilar. | Si la tesis y el margen de seguridad tienen sentido. Lee primero resumen, riesgos y escenarios. Usa las preguntas y citas para revisar los supuestos que más pesan. |
| **Análisis técnico** | Relación entre el precio y el techo de DEEP, soportes, tendencia, calendario y plan por tramos. La zona de entrada, la pausa por evento y los permisos de ampliación se explican en la ficha. | Si esperar o definir una entrada por tramos dentro del techo. Para ampliar, revisa junto al precio el estado de la tesis y el peso que queda hasta tu objetivo. |
| **Watchlist o Cartera** | La Watchlist muestra tesis, precio y nivel de vigilancia. Cartera muestra operaciones reales, pesos, rentabilidad y riesgo. Las posiciones externas se registran aparte de las estudiadas. | Añadir a vigilancia después de FAST y DEEP, o registrar en Cartera una operación ya hecha. El selector de entrada estudiada exige también un plan técnico con un tramo disponible. Si el plan bloquea o espera, consulta el motivo en la ficha. |
| **Seguimiento** | En la vista 360 de la empresa hay revisiones, hitos y reglas de la tesis, resultados, evolución de FAST y fechas. La actualización general separa ajustes de precio, niveles técnicos alcanzados y casos que requieren revisar DEEP. | Si basta con actualizar el precio o conviene reabrir el análisis. **Revisar DEEP** rehace el análisis de forma independiente cuando procede y permite comparar después qué cambió en tesis, supuestos, valoración y reglas de seguimiento. |
| **Salida** | Puede aparecer un aviso por pérdida de calidad o deterioro de la tesis, o por valoración exigente junto con una señal técnica. El Diario conserva la foto al entrar y pide el motivo cuando registras una salida. | Si la razón original sigue vigente. Si el problema es de negocio, revisa resultados e hitos. Si es de precio o tendencia, revisa el margen de seguridad y el soporte. Decide y registra el motivo que refleja la operación. |

Una empresa puede encajar en varias estrategias. Cambia de estrategia en su vista 360 para ver la ficha y el plan correspondientes. En Cartera solo hay una posición abierta por empresa, con una estrategia asignada que guía las reglas de salida y el peso. Cada seguimiento conserva su propio historial. En la presentación conjunta de avisos de una empresa seguida bajo varias estrategias aún puede repetirse el nombre **(pendiente, Bloques B y 4)**.

### Cómo leer el plan y sus avisos

- **Precio y valor.** El techo técnico toma el valor más bajo entre el extremo inferior del escenario normal y el valor ponderado, cuando ambos son válidos. El rango atractivo parte del valor central bajista y su extremo superior se limita por el techo y por el 80 % del valor ponderado. Si el precio supera el techo, el plan puede esperar un apoyo futuro por debajo. Un nivel técnico alcanzado indica que el precio entró en una zona. Confirma la vigencia del plan y la tesis antes de actuar. [Reglas del plan técnico](../../config/technical.json)
- **Tesis.** Con alerta fundamental nivel 1 y tesis intacta puede haber un plan de cautela. Con alerta fundamental desde nivel 2, tesis debilitada o rota, o revisión pendiente, el plan recalculado bloquea la entrada y el promedio a la baja. Una alerta causada solo por precio se rige por el techo. Para piramidar, el plan exige tesis reforzada sin alerta, confirmación técnica, precio bajo el techo y espacio hasta el peso objetivo. [Configuración técnica](../../config/technical.json) · [Configuración de Cartera](../../config/portfolio.json)
- **Doble confirmación.** En el seguimiento se vigilan reglas propias de la empresa. Si falla un grupo de reglas, aparece vigilancia. Si fallan a la vez Demanda y Rentabilidad/Caja, la señal de tesis rota es más fuerte. Los hitos incumplidos y una trayectoria bajista sostenida también tienen su propia lectura. [Seguimiento DEEP](../../config/deep.json)
- **Rentabilidad esperada.** Es una estimación anual a partir del precio y los flujos previstos. Las probabilidades parten de 25/50/25 para bajista, normal y alcista y cambian con las señales críticas, el historial de márgenes, el cumplimiento de previsiones y las fortalezas. Léelas como pesos del análisis bajo sus supuestos. [Escenarios DEEP](../../config/deep.json)

## Las tres estrategias

| Estrategia | Qué busca y qué mira | Puerta y tasa DEEP | Cuándo conviene revisar una salida |
|---|---|---|---|
| **Value Investing** | Empresas capaces de generar caja de mantenimiento después de la remuneración en acciones. Busca rentabilidad sostenida, balance, disciplina de capital, crecimiento por acción y un precio razonable para la caja normal del negocio. | 90 automática, desde 80 manual. Tasa de descuento del 9 %. | Cuando la nota combinada cae por debajo de 75. Comprueba qué cambió: los resultados, la calidad o el precio pueden reducir esa misma nota. |
| **Compounders** | Empresas medianas o grandes que pueden sostener el crecimiento por acción. Mira el rendimiento del capital y de la reinversión, la ventaja del negocio, la calidad del crecimiento y el balance. | 85 automática, desde 75 manual. Tasa del 10 %. | Si pierde la calidad mínima o el mandato de crecimiento. Con valoración exigente, `vProf < 35`, vigila un nivel de salida y avisa cuando el análisis técnico confirma la pérdida de tendencia. Una de sus referencias es la media de 50 semanas. |
| **Small Caps** | Empresas pequeñas y micro, incluidas algunas cerca del equilibrio. Mira crecimiento por acción, costes frente a escala, caja disponible y dilución. Si FAST detecta crecimiento comprado, erosión del margen bruto o desaceleración estructural en rojo, explica el veto y descarta la candidata antes de DEEP. | 85 automática, desde 75 manual. Tasa del 11 %. | Si pierde el mandato o la calidad, o si una valoración exigente, `vProf < 50`, coincide con pérdida de tendencia confirmada. Una de sus referencias es la media de 40 semanas. |

El límite de cada banda manual es el inicio de la automática. Hay un tope de 10 selecciones automáticas por estrategia. Las tasas de descuento expresan la exigencia usada al valorar flujos futuros. Las señales de salida orientan una revisión de la posición. En Compounders y Small Caps, cruzar la media semanal por sí solo sirve como aviso de vigilancia. Si falta vProf, la sobreextensión queda sin evaluar.

**Por qué difieren las puertas.** La simulación semanal encontró que exigir 90 dejaba durante más tiempo poco invertidas las carteras de Compounders y Small Caps. El estudio operativo usó 85 en Value Investing y 80 en las otras dos. En la app la selección automática está cinco puntos por encima de esa referencia, para acotar cuántos análisis DEEP entran por defecto, y la banda manual permite estudiar más casos. En el escalón histórico con filtro DEEP de entrada, Compounders promedió 0,56 posiciones a 90 frente a 7,77 a 80. Small Caps pasó de 0,26 a 5,62. Son resultados de la cartera simulada con las versiones y los datos del estudio. Los resultados futuros dependen de la estrategia vigente, los precios y la ejecución. [Comparativa y puertas de producción](../../config/studies/strategy_comparison.json) · [Guías de las estrategias](../strategies/)

Fuentes de los números operativos. [Value Investing](../../config/strategies/value_investing.json) · [Compounders](../../config/strategies/mid_large.json) · [Small Caps](../../config/strategies/small_cap.json) · [Tasas DEEP](../../config/deep_strategies/)

## Con IA de tu suscripción o en modo mecánico

En **Ajustes → Análisis DEEP**, elige el modo por defecto y, si usas IA, el asistente de tu suscripción. Las opciones configuradas son Codex, Claude Code y Antigravity. La aplicación lanza el asistente cuando una tarea lo necesita. En el Centro de tareas puedes ver si está pendiente, en curso o completada. [Asistentes configurados](../../config/llm_agent.json)

- **Con LLM.** El asistente examina informes, comunicados y noticias disponibles, enlaza citas con la tesis, formula objeciones y propone supuestos. Los cálculos de valoración, probabilidades y rentabilidad los hace Python. Este modo aporta contexto sobre dirección, cambios de riesgos, motivos detrás de los resultados y posibles hitos cualitativos.
- **Modo mecánico.** Usa fundamentales y señales calculables. Cuando hay datos suficientes usa la experiencia histórica de empresas comparables, con percentiles 25/50/75 y el margen de caja actual, para construir escenarios. La marca **«Mecánico · fiabilidad baja»** señala que faltan lectura cualitativa y una tesis cotejada con los documentos. A veces los datos solo permiten una ficha de señales y el sistema no tiene una valoración utilizable. En ese caso revisa qué datos faltan antes de pedir un plan técnico. [Configuración de escenarios](../../config/deep.json)
- **Al cambiar de modo.** Una ejecución incompleta que necesita IA queda en pausa al desactivar el LLM. La comprobación de precios y reglas numéricas sigue funcionando. Cuando una revisión necesita leer documentos, queda pendiente de IA. Para pasar de una ficha mecánica a una con LLM, activa el modo y pulsa **«Revisar DEEP con IA»** en la ficha o en la vista 360. El análisis documental empieza desde cero y la ficha vigente sigue visible hasta que termine. En el historial pueden coexistir ambos tipos. Como análisis vigente prevalece el que incorpora resultados financieros más recientes. Cuando usan la misma información financiera, prevalece el que tiene LLM. [Comportamiento de los modos](../audits/fase6_5_bloque_d.md)

La cabecera indica el modo actual de las tareas. La etiqueta de cada ficha indica cómo se elaboró esa ficha. **Actualización general** se ejecuta sin IA. Para pedir una lectura narrativa de Macro, usa la acción de la pantalla Macro con el modo LLM habilitado. **Meter dinero nuevo** usa el Asistente de dinero nuevo, que calcula en Python el encaje con el techo, la tesis, el peso y los tramos.

## Qué datos usa y qué conserva

- **Fundamentales y hechos societarios.** SEC EDGAR aporta informes anuales y trimestrales, comunicaciones relevantes, operaciones declaradas por directivos y participaciones significativas. FAST cruza datos contables con el último informe anual cuando corresponde. Los resultados llegan según la fecha de publicación de los informes y la disponibilidad de los datos.
- **Mercado y contexto.** La aplicación usa precios de mercado y divisa mediante proveedores y cachés locales. Técnico usa históricos diarios de Twelve Data y respaldo de Yahoo Finance. La actualización de Cartera usa Yahoo y respaldo de FRED para EUR/USD. Macro usa, entre otros, datos de FRED y precios de índices. Finnhub aporta titulares y fechas de resultados cuando hay cobertura. Distingue en el calendario entre fecha confirmada y estimación. Las noticias dan contexto.
- **Base local.** SQLite guarda el estado y análisis vigente de cada seguimiento, cortes FAST y Macro, planes técnicos, cartera, operaciones, notas, revisiones y preferencias. Algunos gráficos e informes usan cachés e informes locales. En **Ajustes → Copia de seguridad** puedes guardar la base. Los tiempos de retención se aplican al historial operativo, además de la vigencia de cada análisis.
- **Historial y limpieza.** Se conservan las posiciones abiertas y cerradas, la Watchlist activa, los DEEP terminados de empresas seguidas y el último FAST por estrategia. En cortes FAST antiguos se retiran tras 14 días las filas de empresas sin seguimiento. La limpieza también retira análisis abandonados o de empresas sin seguimiento y sus planes asociados, con el mismo plazo y excepciones para referencias del Diario o avisos resueltos. Los cortes Macro se conservan hasta 90 días y se protege el último disponible. Archivar un seguimiento conserva su historial de acuerdo con estas reglas. [Caducidad y retención](../../config/monitoring.json) · [Detalle de la base local](../audits/fase6_5_bloque_c.md)

| Dato o análisis | Referencia de vigencia |
|---|---:|
| Macro | 7 días |
| FAST | 45 días |
| DEEP de una candidata | 90 días |
| DEEP de una posición en Cartera | 180 días |
| DEEP de una empresa en Watchlist | 365 días |
| Análisis técnico | 14 días |

Puedes necesitar una revisión antes de esos plazos, por ejemplo si llega un informe anual, se acumulan dos trimestrales, se rompe una regla de la tesis o aparece un hecho material. La caída relativa frente al S&P 500 también puede solicitar una revisión, con referencias del 20 % desde el último DEEP y del 15 % en 30 días. Un cambio importante de versión puede marcar el estudio desactualizado. Si el perfil DEEP ha cambiado, comprueba la versión y los supuestos de la ficha aunque aún aparezca como vigente. [Reglas de seguimiento](../../config/monitoring.json)

## Rutinas de uso

**Semana normal**

1. Abre Inicio y pulsa **Actualización general**. Cuando termine, lee «Requiere tu atención» y separa una actualización de precio de una revisión que necesita tu criterio.
2. En **Cartera**, revisa posiciones, concentración y cambios de tesis. En **Watchlist**, mira qué empresas se acercan a su techo y cuáles siguen pendientes de revisión.
3. Abre **Calendario** y comprueba fechas de resultados, hitos o dividendos. Si una fecha es estimada, verifica la convocatoria cuando importe para tu decisión.
4. Si quieres descubrir empresas, usa Macro como contexto y lanza FAST desde su propia pantalla. Cuando cambie el nivel de alerta, Inicio señalará las estrategias que hayan ganado peso orientativo. Tú decides si ejecutas el filtro. Elige DEEP para las candidatas que quieras entender mejor.

**Días convulsos**

1. Actualiza y lee si Macro está en **Vigilancia**, **Tensión** o **Pánico**, y qué lo provoca. En Vigilancia la revisión de Watchlist puede bastar. Desde Tensión, si activaste el ajuste, pasan a aplicarse tus tramos prudentes.
2. En Watchlist, distingue una caída general de un deterioro de resultados o tesis. En la ficha comprueba la última revisión, fechas próximas y techo.
3. Si vas a evaluar dinero nuevo, introduce importe y divisa en el **Asistente**. Compara los casos que pasan y los motivos de exclusión. Las bandas Macro ayudan a repartir el dinero nuevo, y el peso objetivo limita el importe por empresa. Puedes mantener liquidez.
4. Lee el plan actual antes de ampliar. Los repartos por defecto son 40/30/30 % y 25/37,5/37,5 % en modo prudente. Comprueba tus valores en Ajustes. Si la tesis está rota o hay revisión pendiente, evita promediar y revisa el motivo primero. [Valores por defecto de los tramos](../../config/technical.json) · [Avisos Macro](../../config/macro.json)

## Pantallas

| Pantalla | Para qué sirve |
|---|---|
| **Inicio** | Lanzar la actualización general, ver avisos, tareas recomendadas y próximos eventos, y abrir los cortes para descubrir empresas. |
| **Macro** | Entender el entorno, el motivo del aviso y la orientación del dinero nuevo. Consultar cortes históricos o pedir una lectura narrativa. |
| **FAST** | Ejecutar el filtro por estrategia y revisar puntuaciones, puertas, motivos y el corte seleccionado. |
| **DEEP** | Consultar fichas vigentes e históricas, abrir análisis en curso y comparar una revisión con la versión anterior. |
| **Análisis técnico** | Calcular o consultar el plan de una empresa con DEEP, con soportes, tendencia, techo, tramos y avisos. |
| **Watchlist** | Añadir empresas estudiadas para seguirlas, ajustar un techo personal, registrar notas y archivar seguimientos. |
| **Cartera** | Registrar operaciones ejecutadas y ver posiciones estudiadas o externas, evolución, pesos, dividendos y concentración. |
| **Asistente de dinero nuevo** | Evaluar un importe, ver su encaje por tramos y entender por qué una empresa queda excluida. |
| **Noticias y calendario** | Ver próximos resultados, dividendos e hitos, junto con noticias y hechos relevantes por empresa. La separación visual en pestañas está **(pendiente, Bloque 4)**. |
| **Diario** | Revisar qué tesis había al registrar una entrada, añadir notas y consultar motivos de salida y evolución posterior. |
| **Registro del motor** | Consultar la comparación histórica y el seguimiento de proyecciones frente a resultados posteriores cuando haya observaciones. |
| **Ajustes** | Elegir modo y asistente, configurar liquidez, reparto o tramos, guardar una copia y revisar opciones de calidad de datos SEC. |
| **Centro de tareas** | Comprobar el progreso, leer registros y abrir el resultado de una tarea completada. |
| **Vista 360** | Desde el buscador o un enlace de empresa, reúne posición, seguimiento, DEEP, técnico, novedades y diario. Cambia de estrategia si hay varias fichas. |

La simplificación de Inicio, Cartera, la cabecera y el detalle de DEEP y Técnico sigue **(pendiente, Bloque 4)**. La guía describe los accesos disponibles en la versión auditada. [Roadmap](../project/ROADMAP.md)

## Glosario y límites

- **CIK.** Identificador que asigna la SEC a la empresa. El ticker es el símbolo que ves en el mercado y puede cambiar.
- **Score combinado.** Puntuación de FAST que mezcla la calidad y la valoración con pesos propios de cada estrategia.
- **DCF y DCF inverso.** El primero convierte flujos futuros estimados en un valor de hoy. El inverso calcula qué ritmo de crecimiento o margen tendría que reflejar el precio actual bajo los supuestos del análisis.
- **vProf y SMA.** vProf es la puntuación de valoración comparada entre empresas rentables. Una cifra baja indica una valoración exigente dentro de ese grupo. SMA es una media móvil de precios; ayuda a confirmar si se ha debilitado una tendencia.
- **TWR y TIR.** El TWR mide cómo evolucionó la cartera aislando el efecto de aportaciones y retiradas. La TIR refleja tu experiencia, teniendo en cuenta cuándo aportaste y retiraste dinero.

Las fuentes gratuitas pueden tener retrasos, huecos, cambios de cobertura y límites de descarga. En datos de precio, divisa o fundamentales, comprueba fecha y disponibilidad. La comparación histórica incluye años usados para diseñar las estrategias y analiza por separado empresas desaparecidas sin precio histórico suficiente. Usa el Registro del motor para ir comprobando qué funciona con datos posteriores. Los rangos de valor estimado pueden variar mucho con supuestos de crecimiento, margen y tasa. La última palabra sigue siendo tuya.
