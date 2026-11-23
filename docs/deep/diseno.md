# DEEP — diseño (Fase 1)

Estado: **propuesta, pendiente de aprobación**. Fecha: 2026-11-23. Todas las cifras salen de muestras descargadas hoy (ADBE y DECK) o de pruebas reales contra Groq y Gemini.

## 1. Qué hace DEEP y quién hace qué

La pregunta por empresa: **lo que la hace barata, ¿es pasajero o es un deterioro estructural?**

| Paso | Quién | Resultado |
|---|---|---|
| 1. Recopilar | Python | Documentos con su fecha de publicación; solo los anteriores a la fecha de corte |
| 2. Señales | Python | Tabla de señales de pérdida de fuerza, con su valor, su umbral y su color |
| 3. Lectura | LLM pequeño | Por cada documento nuevo, un cuestionario fijo → hechos con cita literal y tipo (hecho / declaración de la dirección / inferencia). Se lee una sola vez |
| 4. Tesis | LLM | Explica cada señal roja y si el plan de la empresa es creíble; propone los supuestos de los tres escenarios, cada uno con cita |
| 5. Antítesis | LLM, otra pasada | Pre-mortem: «es 2029 y ha salido mal: ¿por qué?». Defiende la trampa de valor. Cada objeción material queda respondida, aceptada como riesgo o pasada al escenario bajista |
| 6. Números | Python | Proyecciones y DCF por escenario, DCF inverso, rango de valor, métrica de comparación |
| 7. Salida | Python | Ficha de una página (señales rojas primero), tesis completa y criterios de invalidación en la base de datos |

Un **validador** (Python) rechaza la tesis o la antítesis si una cita no aparece literalmente en el documento, si cita un documento posterior al corte o si una cifra histórica no cuadra con los datos (±1 punto o ±2 %).

## 2. Fuentes: viabilidad comprobada

| Fuente | Prueba | Veredicto |
|---|---|---|
| **companyfacts** (ya descargado) | En las 314 supervivientes de FAST hay ingresos trimestrales en el 94 %, remuneración en acciones 98 %, capex 88 %, amortización 85 %, cobros 85 %, ingresos diferidos 82 %, I+D 69 %, inventario 66 %, **RPO 37 %**. No hay etiqueta estándar de cartera de pedidos | **Entra.** El cuarto trimestre se deduce del anual menos nueve meses. RPO e inventario solo donde existan (falta ≠ malo) |
| **10-K** apartados 1, 1A y 7 | ADBE: 86.000 tokens el 10-K entero; los tres apartados, **44.800** (15.700 + 17.400 + 11.700). El corte por apartados con expresiones regulares funciona en ADBE | **Entra.** Hay que probar el corte en más empresas |
| **Cambios de redacción** (Lazy Prices) | ADBE, 10-K 2025 frente a 2024: del apartado 1A siguen iguales 36 de 111 párrafos; 30 con retoques menores, 45 cambiados o nuevos. A leer: **25.800 tokens** (58 %). La similitud por palabras (coseno 0,995) no detecta nada: **hay que medir por párrafos** | **Entra**, medido por párrafos |
| **10-Q** (MD&A) | ADBE: 11.400 tokens | **Entra** |
| **8-K 2.02** (anexo 99.1) | ADBE, septiembre de 2026: 4.900 tokens | **Entra** |
| **8-K por apartado** | El índice de presentaciones da los apartados. ADBE desde nov-2024: 8 × 2.02, 8 × 5.02, 1 × 1.01, 2 × 7.01, 1 × 8.01 | **Entra.** Python detecta; el LLM lee 5.02, 4.01, 1.01/1.02, 2.01, 2.05/2.06 |
| **Segmentos** | El XBRL del último 10-Q o 10-K (fichero `_htm.xml` de la presentación, 1-2 MB) trae los ingresos por segmento, producto, canal y geografía, con el mismo periodo del año anterior. Son los mismos datos que los *Financial Statement Data Sets*, pero disponibles el día de la presentación, sin el retraso de un trimestre ni la descarga de 65 MB | **Entra** (implementado así) |
| **Form 4** | El XML de cada Form 4 del último año, desde el índice de presentaciones de la empresa (ADBE: 65 en 12 meses, 12 s la primera vez). Trae el código de operación, la casilla 10b5-1 y las notas. Sustituye a los *Insider Transactions Data Sets*, que llegan con un trimestre de retraso | **Entra.** Señal informativa: compras en mercado abierto (P) menos ventas discrecionales (S sin plan 10b5-1) |
| **13D** | La lista de presentaciones de la empresa incluye los 13D y 13G que presentan otros. ADBE solo tiene 13G (pasivos) | **Entra como señal** («hay un activista»). El LLM solo lee el apartado 4 del 13D si existe. Aún no he probado el XML: no había ningún caso |
| **Noticias: Finnhub** | Plan gratuito: 60 peticiones por minuto, solo para uso personal. `company-news` da titular, resumen, fuente y fecha, con **un año de histórico**. El sentimiento y las transcripciones son de pago | **Entra, opcional.** El tono de los titulares lo clasifica el LLM en una sola llamada. Solo es contexto, nunca nota. Necesita la clave `FINNHUB_API_KEY` |
| **Noticias: Alpha Vantage** | Gratis: 25 peticiones al día. `NEWS_SENTIMENT` es de pago | **Fuera** |

## 3. Señales (Python)

Por trimestre, con la fecha del informe:
- **Tendencia.** Crecimiento interanual de ingresos y de beneficio bruto, y su aceleración (los dos últimos trimestres frente a los cuatro anteriores). También:
  - margen bruto y operativo frente a su media de tres años;
  - RPO e ingresos diferidos frente a los ingresos;
  - días de cobro e inventario frente al crecimiento de las ventas;
  - capex frente a amortización;
  - I+D y remuneración en acciones sobre ventas.
- **Cuota.** Crecimiento frente a la mediana de su industria (las 12 de Fama y French) en todo el universo, y crecimiento por segmento.
- **Sector, mirando adelante.** Suma de RPO, ingresos diferidos e inventarios de las empresas de su industria frente a sus ingresos, y su variación en un año.
- **Redacción.** Qué parte de los apartados 1A y 7 es nueva o ha cambiado.
- **Hechos relevantes.** Número y tipo de 8-K en 12 meses.
- **Insiders y activistas.** Compras netas en mercado abierto y presencia de un 13D.

**Ejemplo real de por qué funciona:**
- **ADBE.** Los ingresos se aceleran: del +10 % al +12,9 % interanual. Pero la RPO está plana tres trimestres: 22,22 → 22,27 → 22,16 mil M$. En un año sube un +8,4 %, por debajo de las ventas. Es una señal adelantada de frenazo.
- **DECK.** Frenazo claro: +21 % → +17 % → +9 % → +7 % → +5,7 % → +3,5 %. El margen bruto se mantiene.

Exactamente el debate «¿pasajero o estructural?».

## 4. Lectura con el LLM

**El límite que lo condiciona todo:** en el plan gratuito de Groq **ninguna petición puede superar 8.000 tokens** entre entrada y salida. Lo he comprobado: una petición de 8.506 tokens se rechaza (error 413).

Por eso:
- **Trozos de unos 5.000 tokens.** Se corta por párrafos, se añade el cuestionario (unos 700 tokens) y se deja sitio para la respuesta y el razonamiento oculto.
- **Un cuestionario por tipo de documento,** versionado en `config/deep.json`:
  - **10-K:** negocio, competidores, clientes clave, riesgos nuevos, explicación de resultados, inversiones previstas;
  - **10-Q:** explicación del trimestre y guía;
  - **8-K 2.02:** cifras destacadas por la dirección y guía;
  - **8-K de hechos:** qué pasó, a quién afecta y con qué importe.
- **Cada hecho lleva su cita literal.** Python comprueba que la cita existe en el texto antes de guardarla.
- **En los 10-K siguientes solo se leen los párrafos nuevos o cambiados.**
- **Modelos:**
  - **lectura** con `gpt-oss-20b` o `qwen3.8-27b`, que tienen cupo propio;
  - **tesis y antítesis** con **Gemini Flash**, que acepta peticiones grandes: he probado una de 22.500 tokens, 27 s. Así recibe todos los hechos de una vez;
  - **`gpt-oss-120b` de respaldo,** con la tesis partida en tres llamadas.

  Lo compararé en la primera vertical.
- **Reanudable.** Cada lectura se guarda al terminar. Si se agota el cupo del día, DEEP para con un mensaje claro y al día siguiente continúa donde lo dejó. Un documento ya leído (mismo texto y misma versión del cuestionario) no se vuelve a leer, así que **una segunda ejecución sin documentos nuevos gasta 0 tokens**.

## 5. Números (Python)

- **Base de partida:** los ingresos de los últimos 12 meses y el margen de (FCF − remuneración en acciones), el mismo criterio que FAST.
- **Supuestos que propone el LLM por escenario:** crecimiento de los años 1 a 5, margen al final del periodo e intensidad de reinversión. Python los acota y los registra con su cita.
- **DCF por escenario:** 5 años explícitos, 5 de convergencia y valor terminal. Precio y capitalización de la instantánea de mercado de FAST en la fecha de corte.
- **DCF inverso:** el crecimiento anual constante que justifica el valor de empresa actual con el margen actual.

  ADBE cotiza con una rentabilidad de (FCF − SBC) / valor de empresa del 10 %, así que es probable que el precio descuente un decrecimiento. Ese número se compara con las señales.
- **Métrica entre empresas:** la decidida en la memoria (caída del bajista frente a la media del normal y el alcista), más el valor ponderado por probabilidad.

## 6. Base de datos (`data/federales.db`, SQLite, fuera de git)

| Tabla | Qué guarda |
|---|---|
| `company` | CIK (clave), ticker, nombre, SIC, industria FF12 |
| `fast_run` | Carpeta, estrategia y versión, fecha de corte, commit, fecha del companyfacts |
| `deep_selection` | Ejecución de FAST × CIK: puesto, calidad, valoración, motivo |
| `document` | CIK, formulario, número de registro, apartado, **fecha de publicación**, periodo, URL, ruta en caché, huella del texto (detecta cambios), tokens, similitud con el del año anterior |
| `reading` | Documento × versión del cuestionario: modelo, tokens, estado |
| `fact` | Lectura → afirmación, cita literal, tipo, tema, cita verificada |
| `analysis` | CIK × fecha de corte × ejecución de FAST: etapa alcanzada (para reanudar), versiones de configuración y código |
| `signal` | Análisis → nombre, valor, umbral, color, fecha del dato |
| `argument` | Análisis → tesis o antítesis completa (JSON), modelo, errores del validador; objeciones con su resolución |
| `scenario` | Análisis → escenario, probabilidad con su base, valor por acción (bajo, medio, alto) |
| `assumption` | Escenario → variable, años, valor, justificación, hechos citados. Es lo que la Fase 6 comparará con la realidad |
| `invalidation` | Análisis → métrica, operador, umbral, periodos seguidos, descripción, estado, último valor comprobado |
| `llm_call` | Etapa, proveedor, modelo, tokens de entrada y salida, segundos, fecha. Sirve para medir el coste y llevar el cupo diario |
| `text_change` | Número de registro del 10-K × apartado (1A, 7): parte del texto nueva o cambiada frente al 10-K del año anterior, para todo el universo (`federales deep baseline`). Es la distribución de referencia de la señal de redacción |

Los textos descargados y las cachés grandes siguen siendo ficheros en `data/cache/`.

## 7. Coste estimado (empresa del tamaño de ADBE)

| | Tokens |
|---|---|
| **Empresa nueva:** lectura del 10-K (44.800), 10-Q (11.400), dos 8-K de resultados (9.800), otros 8-K (~6.000) y titulares (~3.000), más cuestionarios y respuestas | ~105.000 |
| **Empresa nueva:** tesis, antítesis y conciliación | ~45.000 |
| **Total empresa nueva** | **~150.000; 15–20 min** (cada modelo admite una petición grande por minuto) |
| **Actualización trimestral:** 10-Q (solo lo que cambia), 8-K de resultados, 8-K nuevos y revisión de la tesis | ~50.000 |
| **Actualización anual:** el 10-K solo con los párrafos cambiados (ADBE: 25.800) | ~40.000 de lectura |

**Primera pasada.** Supongo 200.000 tokens al día **por modelo**: es la cifra de la documentación de Groq; las cabeceras de la cuenta solo muestran el límite por minuto y 1.000 peticiones al día.
- Las 15 de una estrategia, **unos 4 días**.
- Las 29 distintas de las dos estrategias, **unos 8**.
- Con Gemini como lector adicional, unos 3 y 6.

Lo mediré de verdad en la vertical.

## 8. Plan de trabajo

1. **ADBE de punta a punta,** aunque sea tosca. Es adecuada:
   - está en DEEP en el puesto 2 de mid/large;
   - tiene RPO;
   - su 10-K cambió mucho (el 58 % de lo que importa);
   - el precio parece descontar decrecimiento.
2. **Ronda de decisiones** con los resultados de ADBE.
3. **DECK como segunda,** de perfil distinto: consumo, con inventario y sin RPO. El frenazo es visible.
4. **El resto,** de forma incremental y reanudable.

**Código:** `src/deep/` (`collect`, `signals`, `read`, `argue`, `valuation`, `validate`, `report`) y `src/db.py`. Un subcomando, `federales deep --run <carpeta> [--only ADBE]`, más `federales deep check`, que recalcula los criterios de invalidación con datos nuevos.

**Limpieza:** se borra `docs/deep/etapas_dossier_…_BORRADOR.md`, que es la gobernanza antigua de sellos.

## 9. Decisiones que te tocan (con mi recomendación)

1. **Señales: lista de comprobación de la trampa de valor.** Propongo 8 pruebas, con rojo, ámbar o verde:
   - frenazo de ingresos;
   - RPO, ingresos diferidos o cartera por debajo de las ventas;
   - margen bruto cayendo;
   - crecimiento por debajo de su industria;
   - cobros o inventario creciendo más que las ventas;
   - capex por debajo de la amortización con I+D en caída;
   - más del 40 % de los riesgos (1A) nuevo o cambiado;
   - salida de CEO o CFO, o cambio de auditor.

   **Resultado:** el número de rojas; 3 o más = «riesgo alto de trampa». Es informativo, no excluye. Los umbrales exactos los propondré con los datos de ADBE y DECK.
2. **Tasa de descuento y terminal.** Una tasa fija por estrategia, la misma para todas sus empresas: **9 % en mid/large y 11 % en small**, con un crecimiento terminal del **2,5 %**, siempre por debajo de la tasa. Horizonte de 10 años en los tres escenarios.

   La alternativa es un WACC por empresa: más trabajo, y añade un supuesto más por cada una. Las hipótesis de coste de capital de FAST se borraron en la 0.9, así que esta sería la única política.
3. **Probabilidades.** Para la v1, **fijas, 25 / 50 / 25**, para que la comparación entre empresas sea homogénea. El LLM puede proponer otras con su justificación, pero solo se muestran.
4. **Formato de la invalidación.** Una regla con la forma «métrica · operador · umbral · periodos seguidos». Por ejemplo, «crecimiento interanual de ingresos < 3 % durante 2 trimestres».

   La métrica solo puede ser una de las señales del catálogo de DEEP. El LLM elige y justifica los umbrales; Python comprueba que la regla se puede calcular.
5. **Fuentes.**
   - Añadir: Finnhub (noticias, opcional), los data sets de insiders y los de estados financieros (segmentos).
   - Quitar: Alpha Vantage (el sentimiento es de pago).
   - Ya fuera: las transcripciones (también son de pago en Finnhub).
