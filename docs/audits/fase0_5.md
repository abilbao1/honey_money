# Auditoría de cierre — Fase 0.5 (cierre de FAST)

Fecha: 2026-11-20 · Rama: `claude/cierre-fast-c0539f` (parte de `main` en `86ea76f`) · 18 commits locales, sin push.

## Resultado

FAST queda cerrado.

- **Un solo comando con datos de hoy.** `federales run --strategy mid-large` descarga lo último de la SEC y de Yahoo y ejecuta el embudo de punta a punta.
- **Reproducción del pasado.** Con `--offline --cutoff` se repite una ejecución antigua con los ficheros guardados.
- **Rapidez.** Una ejecución completa tarda minutos, y las siguientes solo recalculan lo que ha cambiado.
- **Sector correcto.** Casi todo el universo tiene sector (SIC).
- **Estrategia en la configuración.** Toda la estrategia está en `config/`, incluida la selección para DEEP (score ≥ 80 y cobertura HIGH).

## Criterios de éxito

| Criterio | Resultado |
|---|---|
| Offline a 2026-10-08 idéntico a la referencia | **Sí, para mid/large**, usando el `companyfacts.zip` de entonces (`--facts-zip data/sec_edgar/archive/companyfacts_2026-10-26.zip`). Son las mismas 77 empresas, con puntuaciones, dimensiones, componentes, estados y coberturas idénticos (comparado con `fase0_referencia`). Los únicos cambios de salida, buscados, están en «Cambios en las salidas». **Small cambia por la corrección del SIC** (aprobada); detalle abajo. |
| Online con la fecha de hoy, desde un entorno limpio y siguiendo el README | **Sí.** Ver «Prueba en entorno limpio». |
| Incremental = completa, demostrado por un test | **Sí.** `tests/screening/test_incremental.py` (4 tests). Comprueban la regla de la caché, que una extracción reutilizada de otra fecha es idéntica a una nueva, y que `screen` con caché escribe exactamente lo mismo que desde cero. Además, estropeando a propósito la caché (que ignore la fecha de corte), dos de esos tests fallan. |
| Tiempos antes y después | Ver tabla. |
| Ningún parámetro económico en el código | **Sí**, con el límite descrito en «Qué cuenta como parámetro económico». |
| Tests en verde | **240 pasan** con los datos locales. En un clon limpio sin datos, **196 pasan y 44 se saltan** (marca `local_data`), sin errores. |

## Tiempos

Equipo de 16 núcleos.

| Ejecución | Antes (Fase 0) | Después |
|---|---|---|
| mid/large offline 2026-10-08, desde cero | 10 min 14 s | **1 min 24 s** |
| mid/large offline, segunda vez (caché) | 10 min 14 s | **38 s** |
| small offline 2026-10-08, desde cero | 11 min 16 s | **1 min 7 s** |
| small offline, segunda vez (caché) | 11 min 16 s | **30 s** |
| mid/large online de hoy, con datos ya presentes | no funcionaba | **10 min 8 s** la primera vez del día (6,5 min son la descarga de precios de Yahoo) |
| mid/large online desde un entorno limpio, sin ningún dato | no funcionaba | **26 min 44 s** (18 min son la ficha SIC de cada empresa, solo la primera vez) |
| mid/large online, otra vez el mismo día | no funcionaba | **54 s – 1 min 34 s** |

De dónde sale la mejora:

- Lectura de fechas y trimestres con caché en memoria.
- Perfil del emisor calculado una vez.
- El zip y los snapshots se abren una vez por proceso.
- El hash del zip de 1,4 GB ya no se calcula por cada empresa.
- Trabajo en paralelo.
- Caché por empresa de lo extraído de companyfacts.

## Prueba en entorno limpio

Pasos, como indica el README: clon nuevo, `python -m venv`, `pip install -r requirements.txt`, `.env` con `SEC_USER_AGENT` y una carpeta de datos vacía. Después:

1. `federales run --strategy mid-large` (descarga todo desde cero);
2. `federales run --strategy small`;
3. `federales run --strategy mid-large` otra vez, para medir la ejecución incremental.

| Paso | Resultado |
|---|---|
| Instalación | 73 s, sin errores |
| Tests en el clon, sin datos | 196 pasan y 44 se saltan (`local_data`) |
| `run --strategy mid-large`, sin ningún dato | **26 min 44 s**. Se reparten así: SIC de 5.906 empresas, 18 min; companyfacts.zip, 45 s; precios, 5,5 min; filtro, 1 min; documentos SEC de 87 candidatas, 1,5 min; score, 14 s. Resultado: 87 candidatas, 82 puntuadas y 5 fuera de alcance (SCCO, NEM y MLM, minería y materiales; CRVL, aseguradora; ENVA, financiera de crédito). **Seleccionadas para DEEP: MSFT, NVDA, ADBE, DXCM y DECK.** |
| `run --strategy small`, mismo día | 6 min 35 s, porque volvió a bajar los precios (ver el fallo encontrado) |
| `run --strategy mid-large`, repetición | **1 min 34 s**, sin extraer ninguna empresa (todo de la caché); una vez más, **54 s**. El resultado es **idéntico** a la primera ejecución completa (las 87 empresas, todos los campos salvo marcas de hora). |

**Fallo encontrado y corregido en esta prueba.** La primera versión volvía a descargar el universo en cada ejecución, pero los precios solo una vez al día. En la segunda ejecución del día, el universo traía valores nuevos que no estaban en los precios, y el filtro se paraba por faltar precios (comportamiento correcto ante datos incompletos). Ahora el universo, igual que los precios, se descarga una vez por fecha (`63d37ff`).

## Cambios en las salidas

Todos son buscados:

1. **Selección para DEEP (nueva).**
   - Cada empresa lleva `deep_selected` y `deep_selection_reason`.
   - Sustituyen a `score_route`, `production_route`, `production_routing_eligible`, `routing_eligibility_reason`, `routing_status`, `fast_result_status` ("CANARY_ELIGIBLE"…) e `internal_coverage_band`. Los informes muestran «Seleccionada para DEEP».
   - La estrategia mid/large pasa de la versión 1.2.0 a la **1.3.0**.
   - A 2026-10-08 se seleccionan **5 empresas: NVDA, MSFT, ADBE, DXCM, DECK**.
2. **Hashes de gobernanza eliminados.**
   - Desaparecen las columnas y campos de sellos: `input_bundle_hash`, `fast_input_row_sha256`, `strategy_hash`, `evidence_sha256`, `ledger_sha256`, `artifact_content_hash`, hashes de series y similares.
   - Se mantienen las claves de caché y las huellas que identifican cada documento de la SEC usado como evidencia.
3. **Etiquetas.**
   - La versión de la política dentro del detalle pasa de "2.0.0-shadow.1" a "2.1.1", que es la real.
   - Desaparecen tres alias antiguos de la curva ROIC (`base_score`, `spread_modifier`, `persistence_modifier`).
   - Un aviso pierde el código interno `DEC-…`.
   - `run.json` guarda ahora la procedencia: corte, versión de la estrategia, commit del código y zip usado.
4. **SIC.** La columna de sector de las candidatas de mid/large está ahora rellena (40 de 77 no la tenían). No cambia ninguna candidata de mid/large.

### Qué cambia en small por el SIC (2026-10-08)

Ahora actúan los perfiles por sector: las financieras se evalúan con las reglas de banco y aseguradora, las biotecnológicas sin ingresos con las suyas, y la energía y la minería como cíclicas.

| Salen (8) | Por qué |
|---|---|
| HIPO (aseguradora); NRIM, HAFC, MVBF, BWFG (bancos); TREE, GDOT (financieras) | ahora se evalúan con las reglas de banco o aseguradora y no las cumplen |
| NGS (servicios petroleros) | ahora es cíclica: se evalúa con márgenes normalizados |

| Entran (18) | Por qué |
|---|---|
| OCGN, ARTV, CADL, IMMX, ACRS, DSGN, CATX, MPLT, WVE, CRVS, NGNE, DMAC, CBIO (biotecnológicas) | ahora se evalúan con el perfil de biotecnología (dilución con financiación, runway) |
| EGY, NRP, WTI, HOS, IDR (energía, carbón, servicios offshore, oro) | ahora se evalúan como cíclicas |

En total, 129 candidatas en lugar de 119. El filtro de REITs no excluye ninguna empresa más a esa fecha (ninguna candidata era REIT).

### El companyfacts.zip de hoy cambia el pasado

Con el zip descargado hoy, la ejecución offline a 2026-10-08 de mid/large tiene **una empresa más: Littelfuse (LFUS)**, con 46,67 puntos y cobertura limitada, lejos de DEEP. La SEC ha añadido a su ficha el 10-Q presentado el 29-07, que faltaba en la copia del 26-10. Small no cambia.

Por eso, la reproducción exacta del pasado usa la copia archivada del zip, y `run.json` registra cuál se usó.

## Qué se ha hecho

- **Rendimiento e incremental.**
  - Caché por empresa (`data/cache/sec_facts`). Se reutiliza si no cambia la huella de la empresa en el zip, la última fecha de presentación visible al corte, los conceptos ni el código. Así, un cambio de fecha de corte sin presentaciones nuevas no recalcula nada.
  - La extracción y las métricas corren en paralelo.
  - Los documentos SEC ya analizados también quedan en caché.
  - No se ha convertido companyfacts a Parquet. Lo medí: reconstruir una empresa desde Parquet tardaba 32 ms, frente a 19 ms al leer su JSON del zip. La caché por empresa da la velocidad y el incremental sin un formato nuevo.
- **Productores de todos los datos de entrada.**
  - `federales fetch universe` genera el universo, el security master y el SIC desde la SEC.
  - `fetch facts` baja companyfacts.zip solo si hay uno nuevo.
  - `fetch market` baja los precios; `fetch documents`, las evidencias de las candidatas.
  - `run` encadena todo.
  - El universo, los precios y los documentos se leen solo del fichero de la fecha. Antes, si faltaba, se usaba en silencio el último disponible.
- **Los tres snapshots sin productor.**
  - *Distress*: ya no se usaba. Con el zip presente, el ledger se calculaba en vivo; comprobado regenerando las 202 empresas, idénticas. El código que lo leía y lo generaba se ha borrado.
  - *Emisores extranjeros*: **eran datos hechos a mano** (por ejemplo, ASML con un solo 6-K, cuando tiene 365, y fechado en domingo). Se ha borrado. Quitándolo no cambia ninguna puntuación a 2026-10-08.
  - *Security master*: ahora es un fichero fechado que sale de la misma descarga que el universo; el de 2026-09-04 se ha convertido a ese formato. Se quitan su sello de hash y el respaldo a `tests/fixtures` (hallazgo 26).
- **Sector (SIC).** El problema era que la caché antigua había guardado como "sin sector" 4.460 descargas fallidas, pedidas a más de 10 por segundo.
  - Ahora se piden a 5,5 por segundo, sin fallos, y solo se piden las que faltan.
  - El universo de 2026-10-08 tiene **5.494 de 5.890** emisores con SIC (antes 1.520); el de hoy, 5.513 de 5.906. Los 396 restantes no tienen SIC asignado en la SEC.
  - Según tu decisión, siguen en el universo como "sector desconocido".
- **Estrategia en la configuración.** Archivos nuevos o ampliados:
  - `config/policies/fast_scoring.json`: todo lo que aplica el motor (pesos B1/B2, curvas, reglas por componente, años de historia, niveles de cobertura, puerta de aplicabilidad, entradas del ROIC, aviso de distress);
  - las estrategias: SIC excluidos, gates, zona dual, evaluadores de small, ordenación de valoración de small y selección para DEEP;
  - `config/sectors.json`, `universe.json`, `macro.json` y `enrichment.json`.

  `settings.py` queda solo con rutas, URL y la identificación SEC.
- **Hashes.** Quitados los que no tienen función técnica (ver arriba).
- **Limpieza.**
  - Se borran código muerto y respaldos antiguos: lectura online de Yahoo, `fast_activation_policy.py`, `get_us_universe`, `sic_cache.json` como fuente y los respaldos a `…_v1`.
  - `src` pasa de 24.741 a 23.847 líneas a pesar de lo añadido.

## Qué cuenta como parámetro económico

He tratado como parámetro económico todo lo que cambia cómo se juzga una empresa:

- reglas, umbrales y gates;
- pesos y curvas;
- selección para DEEP;
- rangos de sector;
- hipótesis de coste de capital e impuesto;
- periodos mínimos;
- topes de redistribución.

Quedan en el código, como **comprobaciones técnicas de calidad de datos**:

- duración de un trimestre (80–105 días) o de un año (330–400);
- tolerancias de cuadre de cifras (1 %, 5 %);
- rangos de plausibilidad del validador;
- detección de clases de acciones y discontinuidades de series;
- límites de la búsqueda numérica del DCF inverso;
- dos etiquetas de aviso que no cambian ninguna cifra (impuesto fuera de 10–40 %, tolerancia de cuadre del 5 %).

Si quieres que alguno de estos pase también a la configuración, dímelo.

## Decisiones que debes validar

1. **Curvas que la política describía y el código nunca aplicó.** La política 2.1.1 traía curvas para cuatro componentes: cobertura de intereses, remuneración en acciones, deuda neta y conversión de caja del crecimiento. El motor usaba otras reglas: escalones fijos para la cobertura y descuentos fijos para la remuneración en acciones.
   - He pasado a la configuración **las reglas que se aplicaban de verdad**, para no cambiar resultados, y he quitado las que nunca se aplicaron.
   - ¿Quieres usar las curvas descritas? Cambiaría puntuaciones.
2. **Dos hipótesis distintas de coste de capital.**
   - El filtro usa un tipo libre de riesgo del 4,0 % y una prima del 5,0 %.
   - El enriquecimiento usa el 4,5 % y el 4,42 %.
   - Las he conservado tal cual en `config/macro.json`. ¿Las unificamos? Cambiaría el diferencial ROIC − WACC del filtro.
3. **Emisores extranjeros (20-F / 40-F).** Sin inspección de los 6-K, su integridad contable queda incompleta, así que su cobertura nunca llega a HIGH y **nunca pasan a DEEP** (hoy le pasa a ARM). Ya ocurría antes con ARM; con el fichero hecho a mano, otros 21 lo evitaban artificialmente.
4. **Valoración en vivo de Yahoo en small.**
   - En modo online, la ordenación de small usaba además el PER adelantado de Yahoo; en offline nunca.
   - Lo he quitado para que online y offline den lo mismo (el PER en vivo no se puede reproducir).
   - Su peso (0,07) sigue en la configuración, sin efecto.
5. **Bolsas del universo.** `config/universe.json` incluye Nasdaq, NYSE y CBOE, como antes. La SEC lista ya 15 valores en TXSE (la nueva bolsa de Texas), que no entran.

## Pendiente o sin verificar

- La **extracción de distress con casos reales** (hallazgo 11) sigue sin validar. Un ejemplo: a AMD se le detecta un "Chapter 11" por un dato XBRL (`LiabilitiesSubjectToCompromise`), marcado como superado, así que no bloquea.
- **Precios de Yahoo.**
  - Es el paso más lento (6,5 min al día) y depende de que Yahoo no limite: hoy fallaron 156 valores en la primera pasada y se recuperaron en el reintento.
  - Una descarga incremental de precios (solo los días nuevos) lo acortaría.
- La **prueba online desde cero** se hizo un único día. No se ha probado en un día con un `companyfacts.zip` nuevo a mitad de semana, con fallos de red o con un cambio de bolsa de un valor.
- **Datos antiguos en `data/` que ya no usa nadie**, para borrar si lo apruebas:
  - `sec_edgar/sic_cache.json`;
  - `sec_edgar/distress_evidence_snapshot*.json` (3);
  - `sec_edgar/foreign_issuer_documentary_snapshot_v1.json`;
  - `security_master/sec_security_master_snapshot_v1.json`, ya convertido.

  `sec_edgar/sec_documentary_evidence_snapshot_v1.json` solo lo usan los tests.
- **Git.** La rama `claude/cierre-fast-c0539f` está sin fusionar en `main` y sin push, pendiente de tu aprobación de esta auditoría.

## Fuera de alcance (para el roadmap)

- Inspección real de los 6-K de los emisores extranjeros, para que puedan tener integridad contable completa.
- Descarga incremental de precios.
- Validar la extracción de distress con casos reales (hallazgo 11, sigue abierto).
- El arquetipo económico del enriquecimiento ya no distingue sectores. Dependía del sector de Yahoo, que ya no se pide. Es un campo descriptivo que no se usa; DEEP decidirá si lo necesita.
- La estrategia small sigue sin scoring (Fase 4).
- Unificar los dos motores de reglas del filtro: árbol declarativo en mid/large y `rules_v1` en small.
