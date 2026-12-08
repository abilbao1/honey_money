# Cómo diseñar una nueva estrategia en Honey Money

Uno de los motivos originales de este proyecto fue ofrecer libertad para investigar y poner a prueba criterios propios de selección de empresas, sin quedar atado a una única fórmula cerrada.

Conforme Honey Money ha crecido (con datos XBRL profundos, análisis DEEP en diez preguntas, seguimiento automático y simulación histórica sin sesgo de supervivencia), **crear una estrategia completa desde cero también se ha vuelto más exigente**. Aun así, la arquitectura sigue separando **qué criterio aplicas** (en configuración) de **cómo se calcula** (en Python).

Esta guía explica qué piezas tendrías que tocar según lo ambiciosa que sea tu nueva estrategia.

---

## El camino rápido vs. el camino completo

Antes de empezar, hazte una pregunta sencilla: **¿las variables que necesita tu estrategia ya existen en Honey Money?**

- **Si ya existen** (ventas, crecimiento, márgenes, ROIC, ROIIC, caja de mantenimiento, deuda, dilución, recompras, valoración frente a caja o valor sin crecimiento, etc.): **en principio basta con crear dos ficheros `.json`** —uno para FAST y otro para DEEP— copiando y adaptando la estrategia que más se parezca a tu idea.
- **Si necesitas métricas nuevas** que hoy no se descargan ni se calculan: entonces sí hace falta ampliar primero la extracción de datos y el motor de cálculo en Python antes de configurar los JSON.

---

## Paso a paso para diseñar tu estrategia

### 1. Define la idea y el punto de partida (antes de tocar ficheros)

Pon por escrito en un párrafo:
- **Qué tipo de empresa buscas** (tamaño, madurez, crecimiento, rentabilidad, sectores incluidos o excluidos).
- **Cuál es el peligro principal** de esa filosofía (por ejemplo: en *Value* es la trampa de valor; en *Compounders*, que se agote la reinversión; en *Small Caps*, el crecimiento frágil o la dilución).
- **Qué tendría que pasar para salir de la posición** (criterios claros de salida).

Reúne también 5–10 ejemplos históricos reales de empresas que *habrían parecido buenas* en su momento (mezclando aciertos claros y fracasos reales) para contrastar después tu criterio sin autoengaño.

---

### 2. Revisa si faltan datos en la descarga y el mapeo de etiquetas

Si tu estrategia necesita un dato contable de la SEC que ninguna de las tres estrategias actuales utiliza:
1. Comprueba primero qué métricas ya ofrece el catálogo del proyecto (`src/financials/metrics.py`).
2. Si el dato no está mapeado, hay que indicar qué etiquetas contables de la SEC lo representan (en `config/financial_data.json`) y, si es un ratio nuevo, calcularlo en Python devolviendo siempre su fecha y motivo cuando falte.
3. Si dependes de una fuente o indicador que hoy no forma parte de FAST (por ejemplo, una señal puramente técnica de precios como una ruptura de máximos), habría que añadir primero ese dato a la descarga de mercado.

> **Consejo práctico:** antes de exigir una métrica nueva, comprueba cuántas empresas la reportan realmente. Una regla demasiado exótica puede descartar media bolsa solo por falta de dato.

---

### 3. Define el filtro inicial (higiene, sector y mandato)

En el primer fichero JSON, el de la búsqueda inicial `FAST` (`config/strategies/mi_estrategia.json`), defines qué empresas pueden pasar el primer filtro:
- **Higiene y universo:** capitalización mínima/máxima, liquidez mínima y qué **sectores o códigos SIC** quieres excluir o incluir explícitamente (por ejemplo, dejar fuera financieras, REIT o biotecnológicas en pérdidas, o justo enfocarte en un sector concreto).
- **Mandato económico:** las condiciones mínimas que reflejan tu filosofía (crecimiento mínimo, caja positiva, límite de deuda o dilución, etc.).

---

### 4. Define el método de puntuación (*score* de FAST)

Una vez que una empresa supera el filtro inicial, FAST le pone una nota combinada de 0 a 100. En nuestras estrategias esa nota combina dos bloques:
- **Calidad:** dividida en pilares con pesos que suman 100 % (rentabilidad del capital, estabilidad, ventaja competitiva, balance, trato al accionista...) más penalizaciones multiplicativas si aparecen problemas graves (apalancamiento extremo, dilución repetida, alertas contables).
- **Precio / Valoración:** cómo mides si la empresa está barata o cara respecto a su caja, su beneficio normalizado o su crecimiento implícito.
- **Combinación y puertas:** cuánto pesa la calidad frente al precio (por ejemplo, `65/35` en Value o `85/15` en Compounders) y a partir de qué nota pasa automáticamente o manualmente a DEEP.

---

### 5. Define el análisis profundo (DEEP): preguntas y cálculos

En el segundo fichero JSON (`config/deep_strategies/mi_estrategia.json`) defines qué se investiga cuando una candidata supera FAST:
- **Las preguntas de DEEP:** qué aspectos cualitativos y cuantitativos debe responder la ficha (por defecto 10 preguntas adaptadas al riesgo propio de tu estrategia).
- **Señales críticas y fortalezas:** qué indicadores deterministas avisan de peligro rojo/ámbar y qué rasgos refuerzan la tesis.
- **Tasa exigida y valoración:** qué rentabilidad anual mínima exiges (`9 %`, `10 %`, `11 %`...) y qué métricas protagonizan la decisión (por ejemplo, margen de seguridad frente al valor sin crecimiento o asimetría alcista/bajista).
- **Motor de cálculo para DEEP:** si las señales o métricas que necesita tu perfil ya existen, solo las referencias en el JSON; si necesitas un cálculo específico nuevo (como un indicador propio de economía unitaria o un tipo distinto de DCF inverso), se programa en Python para mantener el principio de que **los números siempre los calcula Python y el LLM solo interpreta documentos**.

Puedes probar la estrategia primero en **modo mecánico (sin LLM)** sobre una o dos empresas candidatas para validar que todo el flujo numérico encaja antes de pasar a la lectura documental.

---

### 6. Comprueba los resultados con el laboratorio histórico (`src/study`)

Antes de confiar tu dinero a una estrategia nueva, Honey Money incluye un laboratorio de estudios históricos (`src/study/`, accesible con `honey_money study`) diseñado para investigar sin mirar al futuro:
- Permite estudiar qué variables separan de verdad a las buenas empresas de las malas en cohortes pasadas (incluyendo empresas que dejaron de cotizar).
- Permite simular la cartera semana a semana frente a un índice de referencia (como el S&P 500 o Russell 2000) con comisiones realistas, comprobando rentabilidad, caídas máximas, rotación y sensibilidad a cambios en los umbrales.

Este paso es el que evita diseñar estrategias «demasiado bonitas en papel» que luego fallan en la realidad o dejan la cartera vacía casi todo el año.

---

### 7. Define los criterios de salida e incorpórala a la aplicación

Si tras validar en `src/study` decides usar tu estrategia en la app web del día a día, queda un último paso clave:
1. **Definir los criterios de salida** en la configuración de la estrategia:
   - *Por deterioro del negocio* (caída de calidad, pérdida del mandato o invalidación de tesis con doble confirmación).
   - *Por valoración extrema / sobreextensión* (si quieres una salida por nota combinada como en Value, o en dos escalones apoyada en Análisis técnico como en Compounders y Small Caps).
2. **Registrarla en la aplicación** para que aparezca en los selectores de FAST, Macro, Cartera, Watchlist, Seguimiento y en el reparto de capital de *Dinero nuevo* (`src/strategy.py`, `src/labels.py`, `config/portfolio.json` y `config/macro.json`).

---

## Referencias útiles si te animas a dar el paso

- Las tres estrategias ya construidas sirven como plantillas reales completas:
  - [`config/strategies/`](https://github.com/abilbao1/honey_money/tree/main/config/strategies) y [`config/deep_strategies/`](https://github.com/abilbao1/honey_money/tree/main/config/deep_strategies)
  - [Diseño de Value Investing](https://github.com/abilbao1/honey_money/blob/main/docs/strategies/value_investing.md)
  - [Diseño de Compounders](https://github.com/abilbao1/honey_money/blob/main/docs/strategies/mid_large_compounder.md)
  - [Diseño de Small Caps](https://github.com/abilbao1/honey_money/blob/main/docs/strategies/small_cap_asymmetry.md)
