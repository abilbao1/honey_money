# Memoria del proyecto

> **Solo la edita la sesión central.** Las demás sesiones la leen como contexto, pero no la modifican; si una decisión suya cambia el rumbo, la proponen a la sesión central.
> Se actualiza cada vez que se toma una decisión que altera el rumbo del proyecto. Las decisiones nuevas se añaden al registro (sección 7); si una invalida otra anterior, se marca la anterior como sustituida.

Última actualización: 2026-11-21

---

## 1. Objetivo

Una herramienta **gratuita** que reúna todo lo que un inversor particular necesita para seguir sus inversiones en todas las fases: definir una estrategia, investigar empresas, valorarlas, decidir la entrada, mantener portfolio y watchlist, y estar informado de lo relevante (noticias, insiders, resultados), **sin información que no necesite**.

No es asesoramiento financiero. La herramienta aplica los criterios que define el usuario; su lenguaje es "cumple tus criterios" o "rango de valor estimado", nunca "compra X". Toda inversión conlleva riesgo y así se indicará al usarla.

## 2. Usuarios y alcance

- Uso propio y de un grupo de amigos. **No se distribuye públicamente.** Cada usuario usa sus propias claves gratuitas (LLM, Twelve Data).
- **Solo empresas estadounidenses** (datos de SEC EDGAR).
- El autor trabaja con "vibe coding": no revisa el código línea a línea. Por eso el código debe ser pequeño, legible y verificable por resultados.

## 3. Arquitectura funcional

**Embudo de tres etapas.** Cada etapa reduce el número de empresas que pasan a la siguiente, para ahorrar cómputo, llamadas al LLM y llamadas a Twelve Data:

1. **Filtro preliminar**: criterios mínimos definidos por la estrategia. *(Hecho: estrategias small asymmetry y mid/large growth.)*
2. **Motor mecánico de scoring** (Python, determinista). *(Hecho solo para mid/large growth.)* Las etapas 1 y 2 forman la fase **FAST**.
3. **DEEP**: valoración por escenarios con apoyo de LLM. *(Pendiente.)*

Después del embudo:

FAST → DEEP (escenarios y `maximum_acceptable_price`) → Técnico (cuándo y cómo entrar) → Diario y portfolio (seguimiento) → Noticias y resultados (actualizan el estado de la tesis)

**La estrategia gobierna todas las etapas**: criterios de filtro, pesos del scoring, qué busca DEEP, reglas de entrada, venta y alertas.

## 4. Decisiones de diseño vigentes

### DEEP
- Objetivo honesto: **estimaciones a largo plazo**, no predicción del corto plazo.
- Tres escenarios: **bajista, normal y alcista**, cada uno con un valor por acción.
- **El LLM no produce números finales.** Propone *supuestos* por escenario (crecimiento, márgenes, reinversión…), cada uno justificado con cita a la fuente (moat, demanda, innovación, visión de futuro).
- **Python calcula** el DCF de cada escenario, el precio objetivo y el **DCF inverso** (crecimiento implícito en el precio actual).
- **Dos pasadas del LLM**: (1) propone los supuestos; (2) hace de abogado del diablo sobre el escenario normal.
- **Métrica de comparación entre empresas**: diferencia entre la caída del escenario bajista y la media de los escenarios normal y alcista.
- **Probabilidades por escenario: sí se permiten**, sabiendo que son estimaciones. Cada probabilidad debe indicar en qué se basa (evidencia, supuestos y razonamiento).
- **Peligro principal: la trampa de valor** (barata y con buenos fundamentales históricos, pero perdiendo fuerza sin poder revertirlo). Lo medible (frenazos, márgenes, cartera de pedidos, cuota frente a su industria, cambios de redacción del 10-K) lo calcula Python; el LLM explica el porqué y juzga si los planes para revertirlo son creíbles. La antítesis es un pre-mortem que defiende la hipótesis de trampa.
- **Criterios de invalidación medibles** que Python puede recalcular; el seguimiento los vigila para que las salidas las decidan reglas, no sensaciones.
- Fuentes gratuitas y de formato uniforme; datos de mercado en el análisis técnico, no en DEEP.
- Sin transcripciones en la v1 (copyright y falta de una fuente gratuita); la v1 usa filings de la SEC.
- Al LLM siempre se le pasan los documentos; nunca se le pregunta "de memoria".

### Modelos de lenguaje
- Modelos gratuitos (gpt-oss, Qwen, etc.). Proveedor principal actual: Groq (`openai/gpt-oss-120b`), con Gemini de respaldo (ver `.env.example`).
- El proveedor se cambia por configuración, porque los planes gratuitos cambian a menudo.

### Análisis técnico
- El proyecto `tecnica` (separado) se integrará como módulo de federales, tras corregir sus fallos (ver Roadmap, fase 2).
- Python calcula el perfil técnico determinista; un agente diseña el plan de entrada por tramos sin superar nunca el `maximum_acceptable_price` que viene de DEEP.
- Twelve Data con caché local; los indicadores se calculan en local a partir del histórico OHLC.

### Diario de inversión
- Guarda la tesis, la entrada, qué la debilitaría, el estado de la tesis y un histórico de cambios.
- Se actualiza con noticias materiales y con cada publicación de resultados.
- El histórico permite analizar las decisiones después.

### Interfaz
- Empezar con **Streamlit**, como capa fina sobre una librería Python y una base de datos local. Si más adelante hace falta algo más profesional, solo se cambia esa capa.

### Funcionalidades acordadas para más adelante
- Resumen semanal (en vez de notificaciones constantes).
- Calendario de resultados, dividendos y fechas relevantes.
- Registro de resultados del propio motor frente a un índice.

## 5. Principios de desarrollo

Detallados en `AGENTS.md`. En resumen: desarrollo vertical con revisión mínima durante el trabajo; auditoría profunda solo al cerrar cada fase; limpieza y orden; nada de burocracia (sellos, veredictos, manifiestos).

## 6. Estado actual (2026-11-23)

- **Fases 0, 0.5 y 0.6 cerradas.** FAST se ejecuta con `federales run --strategy mid-large|small`: descarga lo último de la SEC y de Yahoo y recalcula solo lo que ha cambiado (1–1,5 min desde cero, 30–40 s con caché; la primera instalación tarda unos 27 min por la ficha de sector). `--offline --cutoff` reproduce fechas pasadas. Toda la estrategia vive en `config/`.
- La reproducción exacta del 2026-10-08 usa una copia archivada de `companyfacts.zip` (la SEC corrige datos antiguos en copias posteriores).
- **Fase 0.7 cerrada** (diagnóstico, `docs/audits/fase0_7.md`): los datos extraídos del 10-K son exactos, pero la deuda está inflada, no hay control de antigüedad, el ROIC no se calcula en el filtro, el beneficio bruto depende de una etiqueta y las empresas con varias clases de acciones se pierden.
- **El método del score se rediseña.** El score actual es solo de calidad histórica: no mira el precio, suma de forma compensatoria (un going concern resta unos 8 puntos) y usa las mismas curvas para todos los tipos de negocio. Se diseña un método parametrizado por estrategia (`docs/scoring/metodo_por_estrategia.md`).
- **Fase 0.8 cerrada** (`docs/audits/fase0_8.md`): una sola extracción (`src/financials`) y un catálogo de 126 métricas, que usan filtro, enriquecimiento y score. Con el método antiguo y los datos correctos: mid/large 125 candidatas y 17 en DEEP; small 150. **Lección:** cada fase de datos ha destapado errores nuevos (en la 0.8, ingresos parciales en 200 empresas o acciones con escala errónea), así que toda empresa que llega a DEEP debe tener sus cifras clave contrastadas con su 10-K.
- **Fase 0.9 cerrada** (`docs/audits/fase0_9.md`): FAST terminado. Un solo motor; cada estrategia es un `.json`. DEEP de hoy: mid/large DECK, ADBE, EXEL, NVDA, EAT, MELI, MLI, PAYC, SFM, POWL, CVSA, NFLX, DOCS, KTB, TTD; small AMN, JOUT, HRMY, EVER, SHOO, KTB, VMD, PRG, ADEA, REZI, SWBI, ELA, QNST, LINC, IBEX. La selección para DEEP depende de la ejecución anterior que haya en la misma carpeta de ejecuciones (margen de permanencia).
- **Prioridad actual: Fase 1, DEEP con la base de datos local** (prompt `docs/project/prompts/fase1_deep.md`). Ver `docs/project/ROADMAP.md`.
- **Lección de las fases 0 y 0.5:** la gobernanza antigua describía cosas que el código no hacía (curvas de la política, Opción C, crecimiento V2 "promovidos" pero nunca programados). La fuente de verdad es lo que se ejecuta y lo que está en `config/`, no los documentos antiguos.
- `tecnica` (unas 2.400 líneas, limpio) tiene cuatro fallos conocidos: beta falsa, secciones vacías, `requirements.txt` con codificación rota y `__pycache__` en git.

## 7. Registro de decisiones

| Fecha | Decisión |
|---|---|
| 2026-11-19 | Esta sesión es la **sesión central**: conoce la visión general, organiza el desarrollo y es la única que edita esta memoria y el roadmap. |
| 2026-11-19 | Herramienta solo para el autor y sus amigos; no se distribuye. Solo empresas de EE. UU. |
| 2026-11-19 | Desarrollo vertical con revisión mínima; auditoría profunda solo al cerrar cada fase. La gobernanza antigua (`.agents/rules`, `governance/`, sellos) queda sustituida por `AGENTS.md` y se retirará en la Fase 0. |
| 2026-11-19 | Orden de fases: limpieza y auditoría → DEEP → técnico → interfaz/portfolio/diario → estrategias → noticias/calendario → registro del motor. |
| 2026-11-19 | DEEP: tres escenarios; el LLM da supuestos con cita, Python calcula DCF, DCF inverso y precio objetivo; dos pasadas del LLM; métrica de asimetría sin probabilidades. |
| 2026-11-19 | LLM gratuitos (gpt-oss, Qwen…), con el proveedor configurable. |
| 2026-11-19 | `tecnica` se integra como módulo de federales tras corregir sus fallos (todavía no). |
| 2026-11-19 | Interfaz inicial en Streamlit como capa fina. |
| 2026-11-19 | Retiradas las reglas `.agents/rules/00_project_governance.md` y `06_reporting_contract.md`; sus partes útiles (datos reales, identidad por CIK, decisiones metodológicas del usuario) pasan a `AGENTS.md`. |
| 2026-11-19 | Regla "sin legado": el código sustituido se borra en cuanto se comprueba que la corrección funciona. |
| 2026-11-19 | DEEP: se permiten probabilidades por escenario, indicando en qué se basan (sustituye a "sin probabilidades"). |
| 2026-11-20 | Fase 0 cerrada. Decisiones aplicadas en ella: se mantiene `accounting_and_disclosure_integrity` (ya lee el snapshot documental de la SEC; el hallazgo de que daba 90 a todas estaba superado); política única `config/policies/fast_scoring.json` 2.1.1; dependencias con versión exacta; la valoración experimental se borra y su inventario queda para DEEP. |
| 2026-11-20 | Nueva Fase 0.5 antes de DEEP: rendimiento (mejoras rápidas, almacén de hechos en Parquet, caché por empresa), productores de todos los datos de entrada y ejecución incremental, con salida idéntica a la ejecución completa. No se carga todo `companyfacts` en memoria: se convierte una sola vez a formato columnar. |
| 2026-11-20 | Nuevas reglas en `AGENTS.md`: la configuración es la única fuente de los parámetros; todo dato de entrada tiene un productor en el repo; producción no lee de `tests/`; los cambios en screening o scoring se comparan con la salida de referencia. |
| 2026-11-20 | FAST se cierra en la Fase 0.5, antes de DEEP. Su alcance se amplía a: sector correcto para todo el universo, estrategia completamente desacoplada del código y selección para DEEP configurable por el usuario (por defecto, score ≥ 80). |
| 2026-11-20 | Al terminar el desarrollo, `run` descargará por defecto lo último de la SEC y actualizará de forma incremental. El modo offline con fecha de corte queda para reproducir ejecuciones pasadas. |
| 2026-11-20 | Hashes: se admiten los que tienen función técnica (detectar cambios en descargas, claves de caché); se quitan los de "gobernanza". |
| 2026-11-20 | Git: una sola línea de trabajo (`main`) y una fase cada vez. Commits locales como puntos de control; fusión y push solo al cerrar una fase. |
| 2026-11-20 | Las fases se encargan con contexto, objetivo y criterios de éxito, sin pasos cerrados. La sesión que ejecuta tiene autonomía para decidir el cómo y para aplicar mejoras dentro del objetivo. |
| 2026-11-20 | Fase 0.5 cerrada y aprobada. Decisiones: se mantienen las reglas de scoring que se aplicaban (las curvas descritas se estudian en la 0.6); el coste de capital se unifica con la política de descuento de DEEP; los emisores extranjeros (20-F/40-F) no pasan a DEEP y la salida lo indica; se quita el PER en vivo de Yahoo y su peso; se incluye la bolsa de Texas (TXSE); se borran los snapshots antiguos de `data/`. |
| 2026-11-20 | La selección para DEEP exige score ≥ 80 **y** cobertura HIGH. |
| 2026-11-20 | No se archiva `companyfacts.zip` por defecto: el pasado se reproduce con los datos corregidos por la SEC. Solo se conserva la copia de referencia del 2026-10-26 para las pruebas. |
| 2026-11-20 | Nueva Fase 0.6 antes de DEEP: recalibración del Company Score, empezando por recuperar la ponderación por antigüedad (Opción C: 35/25/20/12/8 % por año; 40/30/20/10 % por transición), diseñada en septiembre y nunca programada. Cada cambio se decide con comparación antes/después. |
| 2026-11-20 | Se propone una Fase 0.7 de base de datos local (SQLite) antes de DEEP, para que DEEP, el portfolio y el registro del motor escriban en un único almacén. Alcance a confirmar. |
| 2026-11-21 | Fase 0.6 cerrada: política `fast_scoring` 3.1.0 y estrategia mid/large 1.5.0. Se aceptan las nueve decisiones de diseño de la sesión (mezcla de CAGR 3/4/5 años, estabilidad sobre el margen, curvas nuevas y antiguas al 50/50, etc.). |
| 2026-11-21 | Umbral de DEEP: 85 (antes 80). El reparto del peso de la concentración de clientes subió casi todos los scores unos 5,7 puntos, así que 85 equivale aproximadamente al 80 anterior. |
| 2026-11-21 | Empresa que nunca ha declarado deuda ni gasto por intereses y tiene caja: cuenta como caja neta. El ROIC deja de ser "provisional". |
| 2026-11-21 | Antes de seguir corrigiendo FAST, un **diagnóstico integral** (Fase 0.7, sin cambios de código) de todas las etapas, datos y lógica, y después una única fase de correcciones (0.8). Los problemas conocidos (intereses y deuda, integridad contable, distress, etiquetas) se resuelven ahí, no por separado. La base de datos local pasa a 0.9. |
| 2026-11-21 | El usuario diseñará una estrategia small completa (filtro y score). El marco de estrategias debe permitir aplicarla solo con configuración. |
| 2026-11-21 | Fase 0.7 cerrada. Se aceptan D1a–D1f (beneficio bruto y operativo calculados, capitalización de respaldo, intereses pagados como respaldo, antigüedad máxima, arrendamientos en la deuda neta) y D5 (bloquean quiebra, going concern y liquidación recientes). Las decisiones de método (D2, D3, D4, D6) pasan al rediseño. |
| 2026-11-21 | **Rediseño del método de valoración de FAST, diferenciado por estrategia.** Motivo: el score de mid/large no usa el precio, la suma compensa riesgos letales y las curvas no distinguen tipos de negocio. Los parámetros (pesos, curvas, umbrales, perfiles) viven en el `.json` de cada estrategia. Orden: 0.8 datos fiables (sin cambiar el método) → diseño en la sesión central con el usuario → 0.9 método nuevo (absorbe la antigua tarea 4.2, estrategia small solo con configuración) → 0.10 base de datos → DEEP. |
| 2026-11-21 | Método por estrategia: se aceptan M1, M2, M4–M10 de `docs/scoring/metodo_por_estrategia.md`. La higiene (exclusiones, datos insuficientes, distress) va en el filtro previo de cada estrategia. Dos scores: **calidad** (con las penalizaciones multiplicativas dentro) y **valoración**; la selección para DEEP los combina. La calidad de mid/large rescata los componentes actuales en pilares. M3 (tipo de negocio) se decide en el plan de la 0.9 tras medir su estabilidad. |
| 2026-11-22 | Fase 0.8 cerrada. Decisiones de datos: dos ROIC como métricas distintas (del filtro y del score); amortización por total, por suma de partes o parcial con aviso; distress en las supervivientes del filtro de las dos estrategias; con varias etiquetas de ingresos en un informe gana la mayor (comprobado en 252 casos; solo falla con errores de escala ×1.000, como Tigo Energy, que corrige un control de escala en la 0.9); la capitalización de respaldo se controla también con el beneficio por acción declarado; parámetros de `config/financial_data.json` aceptados (100 días, 275 días, ±30 %, 2 %, 548 días). |
| 2026-11-22 | Para la 0.9: el umbral de 85 lo sustituye la selección combinada (M9), que se calibra allí; los emisores extranjeros (DLO, TEN, KYIV) se excluyen en la higiene de las dos estrategias; bancos y aseguradoras se excluyen explícitamente en small salvo que la estrategia del usuario los defina. |
| 2026-11-19 | Existe una conversación previa de DEEP con una arquitectura de 9 etapas selladas, mandatos y ejecución mediante sesiones de Claude Code. Se reencauza tras la Fase 0: dos pasadas de LLM gratuito vía `src/llm`, sin sellos ni mandatos. |
| 2026-11-23 | Fase 0.9 cerrada. Ronda de decisiones: grupo de comparación Fama y French 12, ciclo de vida y modelo económico solo informativos; mandato mid/large con solo las vías de crecimiento y FCF > 0 (la dilución pasa al score); exponente de calidad 0,8; sin penalización por devengos; valoración con FCF − remuneración en acciones; small sin biotech clínica, materias primas ni cíclicas (con cifras medias de 5 años las del pico de 2022 seguían arriba); el contraste con el 10-K retiene de DEEP si ingresos, beneficio operativo o FCF difieren más del 5 %. |
| 2026-11-23 | DEEP: objetivo, análisis completo y visión del futuro respaldada por números, con la trampa de valor como peligro principal. Se aceptan las señales numéricas en Python antes del LLM, solo fuentes gratuitas y de formato uniforme, y la base de datos local dentro de la Fase 1 (desaparece la 0.10). Fuera de la v1: transcripciones, datos de mercado (a la Fase 2), tasas base (esfuerzo frente a recompensa dudoso), FRED y fuentes específicas de sector. Los de dentro (Form 4, 13D) entran solo si la fase comprueba que son gratis y fáciles de manejar. |
| 2026-11-23 | DEEP, ronda 1 (con ADBE): tasa de descuento 9 % en mid/large y 11 % en small, crecimiento terminal 2,5 %, rango ±1 punto; la prueba de capex por debajo de la amortización solo en negocios no «asset-light» (la de I+D, en todos); umbral de riesgos reescritos (40 %) a recalibrar con las 29 empresas; probabilidades fijas 25/50/25; si tesis y antítesis difieren en el bajista, el más prudente. El LLM de DEEP funciona por API o con la skill `deep-llm` del proyecto. |
| 2026-11-23 | DEEP, ronda 2 (con ADBE y DECK): cambio de redacción de 1A por percentil (rojo > p90, ámbar > p75, 10-K de los 12 meses previos al corte; el MD&A solo informativo); relevo directivo por puntos (ordenada 1, brusca 3, auditor 3, CEO y CFO el mismo año +1; los consejeros no cuentan); un análisis terminado nunca se sobrescribe; versión del esquema en la base de datos. Cuadro de escenarios con años reales, crecimiento anual compuesto, ingresos finales en dólares, BPA y PER al precio de hoy (margen neto y acciones derivados en Python, contraste con la guía). Entran: cumplimiento de la guía, señales por escenario, asignación de capital, balance en el bajista, concentración de clientes, apalancamiento operativo, tipo y fuerza de la ventaja y vectores de disrupción; la lista de la trampa añade «no cumple su guía» y «recompra caro o deteriora fondo de comercio». Industria más fina con 8 o más empresas; margen de partida sin extraordinarios citados. |
| 2026-11-23 | DEEP se organiza en diez preguntas antes de invertir (negocio, calidad, precio, por qué está barata, si seguirá siendo buena, dirección, cuánto puedo perder, cuánto puedo ganar, cómo sabré que me equivoco, alternativas); cada variable se asigna a alguna o se borra, con recuento de uso en la auditoría. Entran: rentabilidad anual implícita (métrica principal de comparación; la asimetría se muestra y se decide al final de la fase cuál queda), sensibilidad por pasos, coherencia del DCF, tasas base del propio universo que limitan los supuestos, qué cree el mercado y por qué se equivocaría, crecimiento propio frente al comprado, precio frente a volumen, litigios y contingencias, beneficio ajustado frente al oficial, fechas que pueden mover el precio. Remuneración de la dirección (DEF 14A) a DEEP v2; un modelo de ML, para otro proyecto. |
| 2026-11-23 | DEEP, ronda 3 (con ADBE y DECK): tasas base, justificación > p90 y rechazo > p97; sensibilidad ±2 (crecimiento, margen) y ±1 (tasas), «de qué depende» solo entre crecimiento y margen; rentabilidad ponderada sobre flujos ponderados; guía incumplida por proporción (ámbar ≥25 %, rojo ≥50 %, como mucho ámbar con menos de 4 periodos); deterioro de fondo de comercio ≥10 % en 3 años; recompra frente al valor normal con el precio pagado (como mucho ámbar); coherencia del DCF > 2× la historia y solo con reinversión ≥2 %; ventajas: red, costes de cambio, intangibles, costes, escala eficiente, ninguna; fuentes: FF48 y tabla mensual de recompras; BPA con mediana de 3 años y tope del 3 %; preguntas 8 (normal) y 10 (ponderada y puesto en el corte) en verde > tasa + 2, rojo < tasa; trampa de valor bajo 0–1 rojas, moderado 2–3, alto ≥4, la reescritura de riesgos como mucho ámbar; pregunta 1 sin color y clientes a la 7; «Diagnóstico del frenazo: temporal, incierto o estructural». El modelo redacta el texto de cada pregunta con las cifras por marcadores que pone Python, con la referencia de cada dato (industria, historia, umbral). Los análisis se hacen con la skill; la API queda como opción (con el plan gratuito da peores resultados). |
| 2026-11-24 | DEEP, ronda 4 (con DECK): la ficha de la ronda 3 se aprueba con retoques. La cabecera es la tesis en una frase; el diagnóstico del frenazo solo aparece en la pregunta 5 cuando hay frenazo (las empresas pueden estar infravaloradas desde hace años o a precio justo con mucho crecimiento esperado). El resumen y la pregunta 1 se juntan en un único párrafo de entrada. El HTML por empresa y la página índice se adelantan a la Fase 1, generados desde la base de datos. Solo dos estrategias: no se ofrece crear estrategias nuevas, porque preguntas y enfoque dependen de la estrategia (una nueva exigiría su configuración de FAST y su cuestionario de DEEP); las diez preguntas sirven para las dos. DEEP sigue en Antigravity con el mismo proceso de cola de peticiones. |
| 2026-11-24 | DEEP, rondas 5 y 6. La ficha empieza por la tesis, sin resumen aparte, y el párrafo de entrada vuelve a ser la pregunta 1. El bajista sale de la evidencia y de las tasas base, nunca del precio (anclarlo al percentil 25 de las tasas base queda pendiente). Una sola skill en `.agents/skills/deep-llm`. El seguimiento se cierra en la Fase 1: hitos de confirmación con fecha límite (Python calcula los del escenario normal: ingresos y margen por encima del punto medio entre el bajista y el normal a 12 y 24 meses, y la guía; la tesis añade 1–2 sobre su motor, validados contra los escenarios), un cuadro de coherencia entre todas las estimaciones (umbrales en propuesta), registro de revisiones con estado de la tesis, camino esperado frente al real y niveles de alerta de salida (0 tesis intacta, 1 signos de debilidad, 2 salida posible, 3 alerta de salida, 4 alerta alta) por precio o por pérdida de confianza en la tesis. Los umbrales son una propuesta que se revisa en la auditoría. El usuario tiene siempre la última palabra y el texto nunca dice «vender». |
| 2026-11-24 | DEEP, ronda 7 (con NVDA). Los escenarios tienen crecimiento del año 1 (estimado con confianza a partir del ritmo actual, la guía y la cartera) y del año 5, con descenso entre ambos; las tasas base, por tramos más finos de crecimiento y por tamaño, se aplican a los años 2–5 (reglas de ralentización para empresas grandes y comparación con empresas parecidas cuando las haya). Bajista libre, sin ancla en las tasas base. Un análisis es fijo a su fecha de corte; se actualiza con revisiones por precio (solo las partes de valoración) y por resultados (el análisis se rehace a ciegas y luego se concilia con el anterior, para que no repita lo mismo). La valoración de FAST, que hoy no tiene en cuenta el crecimiento, se cambia con urgencia antes de pasar al resto de empresas. |
| 2026-11-24 | Estrategias: la mid/large actual se queda y pasa a llamarse `value_investing` (con ajustes); la small queda aparcada; una estrategia growth vendrá después con sus propias preguntas (sostener el crecimiento, amortizar las inversiones, ser referencia en su sector). FAST: la valoración sirve para no entrar en empresas muy caras, no para castigar el crecimiento; el crecimiento se mide con los últimos trimestres; la inversión no puntúa ni a favor ni en contra (DEEP la analiza). DEEP: el año 5 no se toma de las tasas base; sale del año 1 y de un ritmo de frenada (vida media) propuesto con evidencia, y las tasas base quedan como comprobación que exige cita, sin rechazo automático. El margen sigue como se decidió en la ronda 2 (últimos 12 meses sin extraordinarios). Probabilidades fijas por ahora; las probabilidades por empresa, más adelante. |
| 2026-11-24 | Producto: para cada empresa que pasa el filtro, decir con honestidad qué hay que creerse para invertir al precio actual, si es creíble y por qué, y avisar cuando cambie; el centro es la brecha de expectativas. Orden: primero `value_investing` (FAST nuevo en `value_investing.json` sin puerta de crecimiento, más peso a estabilidad, rentabilidad sostenida y trato al accionista, valoración por rentabilidades más el valor sin crecimiento; DEEP añade fijación de precios, valor sin crecimiento, dividendos, recompras frente a un valor prudente, margen de seguridad y prueba de olfato), conservando `mid_large.json`. Se verifica con un informe de sesgos de FAST y casos de control con resultado conocido. Growth (valoración del precio con crecimiento y DEEP repensado) y small, en la Fase 4. La siguiente fase tras DEEP es la herramienta que centraliza los procesos (pasa a Fase 2; el análisis técnico, a la 3). |
