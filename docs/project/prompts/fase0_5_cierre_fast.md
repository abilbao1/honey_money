Vas a llevar a cabo la Fase 0.5 del proyecto federales: el cierre de FAST.

## Contexto

Federales es una herramienta gratuita para investigar y seguir inversiones en empresas estadounidenses, para uso propio y de un grupo de amigos. No es asesoramiento financiero.

FAST es la primera parte del embudo:
- un **filtro** por estrategia, con dos estrategias: mid/large growth y small asymmetry;
- un **motor mecánico de scoring** (Company Score, solo para mid/large), con datos de SEC EDGAR.

Después vendrán DEEP (valoración por escenarios con LLM), el análisis técnico, el portfolio y el seguimiento. Cada etapa solo procesa lo que supera la anterior, para ahorrar cómputo y llamadas.

La Fase 0 acaba de terminar con una limpieza profunda: de 1.139 a 113 ficheros, `src` de 62.700 a 24.700 líneas y un único comando `federales` (`screen`, `score`, `run`, `fetch`). FAST produce exactamente los mismos resultados que la ejecución de referencia a 2026-10-08. Lee:
- `AGENTS.md`, que son las reglas de trabajo y son obligatorias;
- `docs/project/PROJECT_MEMORY.md`;
- `docs/project/ROADMAP.md` (Fase 0.5);
- `docs/audits/fase0.md` y `docs/project/hallazgos_fase0.md`, con el estado real tras la limpieza.

El autor no lee el código: juzga por resultados. Tus informes tienen que ser comprensibles sin mirar el código.

## Objetivo

Que FAST quede **cerrado**: una herramienta que el usuario ejecuta con un comando y en la que puede confiar sin volver a tocarla. Concretamente:

1. **Funciona con datos actuales, en cualquier fecha.** Todos los datos de entrada tienen un productor en el repo. Hoy no lo tienen el security master, el snapshot de distress ni el de emisores extranjeros, así que FAST solo es reproducible a 2026-10-08. Por defecto, `run` descarga lo último de la SEC. El modo offline con fecha de corte se mantiene para reproducir ejecuciones pasadas.
2. **Es rápido.** Una ejecución completa debe tardar pocos minutos, y las ejecuciones siguientes solo recalculan las empresas que han cambiado. El resultado de una ejecución incremental tiene que ser idéntico al de una completa sobre los mismos datos.
3. **Los sectores son correctos.** Hoy solo 1.520 de 5.890 emisores tienen SIC, así que el filtro de REITs y cualquier exclusión sectorial no actúan.
4. **La estrategia vive entera en la configuración.** Ningún parámetro económico (reglas, umbrales, pesos, curvas, gates) se queda escrito en Python. Ya conocidos: los pesos de dimensión B1/B2 del motor y los umbrales de los gates de small. Puede haber más.
5. **El usuario decide qué empresas pasan a DEEP.** La selección es configurable, con score ≥ 80 por defecto, y sustituye a los textos de enrutado antiguos (`NOT_ROUTED_MANDATE_PROHIBITED`…).

## Criterios de éxito (los comprueba la auditoría de cierre)

- **Ejecución offline a 2026-10-08:** resultados idénticos a la referencia (`C:\Users\angel\Desktop\merkel\fase0_referencia\`). Si hay diferencias, que estén explicadas y aprobadas. La corrección del SIC sí puede cambiar resultados; en ese caso, documenta qué empresas cambian y por qué.
- **Ejecución online con la fecha de hoy:** funciona de principio a fin, desde un entorno limpio y siguiendo el README.
- **Ejecución incremental:** da el mismo resultado que la completa, y lo demuestra un test.
- **Tiempos** antes y después, medidos.
- **Ningún parámetro económico** queda en el código.
- **Tests en verde.**

## Información de partida

**Perfilado del 2026-11-20** (ejecución completa offline de mid-large, unos 12 minutos sin perfilador):

| Paso del pipeline | Peso | Causa principal observada |
|---|---|---|
| 5. Evaluación y métricas (~5.500 empresas) | 46 % | `parse_date` (`src/screening/metrics.py`) con `strptime`: 29 millones de llamadas sobre las mismas fechas. `build_discrete_quarters`: 209.000 reconstrucciones. |
| 2. Lectura de `companyfacts.zip` (5.890 empresas) | 34 % | `json.load` por empresa (~120 s). `resolve_issuer_reporting_profile` y la resolución de unidades de `foreign_issuer_support.py`, repetidas por concepto (~150 s). |
| 7. Enriquecimiento del top 50 | 10 % | El zip de 1,4 GB se reabre 162 veces; HistoricalExporter. |
| 5.5 Relectura completa de los supervivientes | 5 % | Segunda pasada por el zip. |
| Scoring y `fast_input` | 5 % | El motor tarda unos 1 s; hashing residual (~50 s en total). |

No se trata de cargar todo `companyfacts` en memoria: descomprimido son 15–20 GB de JSON. La dirección que se ha hablado es convertirlo una sola vez a un formato columnar con los datos necesarios. Tómalo como punto de partida, no como diseño cerrado.

**Los tres snapshots sin productor** (están en `data/`, fuera de git):

- **Security master** (`data/security_master/sec_security_master_snapshot_v1.json`). Relaciona ticker, CIK y nombre legal de unas 10.400 securities. Su origen es el `company_tickers.json` de la SEC. Sirve para la identidad empresa ↔ valor y para las empresas con varias clases de acciones.
- **Distress** (`data/sec_edgar/distress_evidence_snapshot_<fecha>.json`). Señales de dificultad financiera por empresa: 8-K de quiebra, going concern en la opinión del auditor, notas de deuda. Alimenta el gate de distress.
- **Emisores extranjeros** (`data/sec_edgar/foreign_issuer_documentary_snapshot_v1.json`). Para los emisores extranjeros que presentan 20-F, 40-F o 6-K: qué documentos periódicos y 6-K existen. Sirve para tratar bien sus periodos de reporte.

Comprueba qué los consume, si cada uno es realmente necesario y cuál es la forma más simple de generarlo. La lógica de extracción de distress ya existe en `src/fetch/sec_documents.py` y en `src/screening/distress_extractor.py`, pero no se ha validado con casos reales (hallazgo 11).

## Indicaciones específicas

- **Autonomía.** Tienes más detalle que quien escribe esto. Decide el orden y el cómo. Si encuentras problemas, mejores soluciones u optimizaciones no previstas dentro del objetivo, aplícalas y explícalas. Lo de arriba es contexto, no una lista de pasos.
- **Paradas obligatorias:**
  1. Al principio, presenta un plan corto: qué vas a hacer, en qué orden y qué decisiones necesitas del usuario.
  2. Ante cualquier decisión metodológica: cambiar un resultado económico, la fuente del SIC si hay alternativas que den resultados distintos, o qué hacer con una empresa sin sector.
  3. En la auditoría de cierre.
- **Verifica cada cambio contra la referencia a medida que avanzas,** no solo al final. Haz un commit local cada vez que algo verificado funcione.
- **Hashes:** quita los que no tienen función técnica. Mantén o añade los que la tienen, como detectar si una descarga ha cambiado o servir de clave de caché.
- **Red y SEC:** la descarga necesita `SEC_USER_AGENT` en `.env`. Si falta, pídeselo al usuario. Respeta los límites de peticiones de la SEC.
- **Sin legado:** cuando una versión nueva funciona y está verificada, la vieja se borra.
- **Fuera de alcance:** DEEP, análisis técnico, interfaz y nuevas estrategias. Si encuentras algo de eso, anótalo en el informe.

## Git

Trabaja sobre `main`, donde ya están fusionadas la Fase 0 y la documentación del proyecto. Si tu sesión está en otra rama o worktree, fusiónala en `main` al cerrar. Haz commits locales durante la fase. El push solo se hace cuando el usuario apruebe la auditoría de cierre (`docs/audits/fase0_5.md`).

## Tu primera respuesta

Confirma en pocas líneas que has entendido el objetivo. Después revisa el repositorio y los datos (puedes ejecutar FAST offline y perfilar) y presenta tu plan con las decisiones que necesitas. No modifiques código hasta que el plan esté aprobado.
