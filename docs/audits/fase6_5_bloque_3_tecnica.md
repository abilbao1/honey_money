# Auditoría técnica — Fase 6.5, Bloque 3

**Fecha:** 2026-12-07
**Código auditado:** `dbbe9ed` (mismo commit que `main`)
**Alcance:** 3A contratos y datos · 3B limpieza, reutilización y rendimiento · 3C utilidad de los tests.
**Fuera de alcance:** seguridad local, caídas de APIs externas, estética (Bloque 4) y metodología de inversión (Bloque 2).

> **Secciones 1–4:** diagnóstico hecho sin cambiar nada; todo se midió sobre copias de la base de datos y del código.
> **Sección 5:** contraste con una auditoría independiente.
> **Sección 6:** correcciones de los pasos 1 y 2 aprobados por el usuario.
>
> `PROJECT_MEMORY.md`, `ROADMAP.md` y tu `data/federales.db` real no se han tocado. La migración `SCHEMA_14` se aplicará a tu base de datos la primera vez que la app use este código.

---

## Resumen

1. **Hay dos errores que hoy muestran o pueden mostrar cifras falsas:**
   - **Rentabilidad de la cartera (TWR):** una compra y venta el mismo día con pérdida hunde la TWR de forma permanente. Tu cartera real enseña **−42 %** cuando la pérdida real ronda el 5–12 %.
   - **Rutas guardadas en la base de datos:** apuntan a la carpeta antigua `merkel\federales\`, que ya no existe. Los 230 textos SEC guardados no se encuentran y relanzar DEEP sobre una ejecución FAST existente la duplica.
2. **Hay dos fallos de datos más pequeños pero reales:**
   - el Diario ignora los splits del registro único (la foto al comprar y la evaluación post-venta salen mal si hay un split por medio);
   - las reglas DEEP rehechas pueden heredar el estado de reglas borradas.
3. **Contratos entre etapas:** la mayoría están bien resueltos (macro → técnico, DEEP → técnico, estado único en SQLite).
4. **Problema de fondo:** la misma regla está programada en varios sitios. La puerta FAST → DEEP aparece 4 veces y hay 7 cachés de precios distintas. Varias claves de `config/` no tienen ningún efecto.
5. **Rendimiento:** FAST tarda 26 s con caché, pero cualquier cambio en cualquier fichero `.py` borra en la práctica la caché de 1,5 GB y lo sube a ~70 s. La app es rápida (páginas por debajo de 0,6 s).
6. **Tests:** los 417 pasan y protegen bien los cálculos con casos conocidos, pero no detectan varios errores críticos introducidos a propósito (ver 3C). Además, 6 tests lentos ocupan el 86 % del tiempo de la suite.

**Cobertura:** el 69 % de las líneas de `src/` se ejecutan en los tests (Cartera 84 %, scoring 93 %, estudio histórico 39 %, descargas 44 %).

**Prueba de sensibilidad:** de 12 errores críticos introducidos a propósito, los tests detectan **8**. No detectan estos 4:
- la TWR mal encadenada (justo el tipo de error de B1);
- la TWR en EUR con la conversión invertida;
- el umbral de salida FAST desplazado 5 puntos;
- una conciliación que nunca marca cambios materiales.

---

## 1. Qué está bien

### 3A — Contratos y datos
- **Base de datos sana.** La copia de `data/federales.db` pasa `integrity_check` y `foreign_key_check` sin errores. Las migraciones crean desde cero, en 0,17 s, un esquema idéntico al real (salvo un comentario). Abrir una conexión cuesta 4 ms.
- **Estado único por `(CIK, estrategia)`.** `company_strategy_state`, las restricciones `CHECK`/FK/unicidad y `src/deep/current.py` resuelven bien qué análisis es el vigente. La regla «resultados financieros más nuevos ganan; con los mismos, gana el LLM» está en un solo sitio.
- **Contrato Macro → Técnico/Cartera limpio.** Todas las claves que leen los consumidores existen en lo que produce `macro_snapshot`; no falta ninguna.
- **El cálculo de valoración es robusto ante casos límite** (`src/deep/valuation.py`): con margen negativo, caja neta, precio cero o escenarios negativos devuelve «sin dato» en vez de inventar.
- **FAST reproducible.** La ejecución offline de `value_investing` a 2026-12-07 da **exactamente** el mismo resultado que la de referencia (646 empresas, 0 diferencias en calidad, valoración y selección), aunque el código es de otro commit.
- **El precio que se muestra en Cartera y Watchlist lleva su fecha**, así que un precio antiguo no pasa desapercibido.

### 3B — Limpieza y rendimiento
- **Acceso a SQLite centralizado** en `src/db.py` (`connect`, `upsert`). Solo hay dos conexiones directas, y las dos están justificadas: la restauración de copias y la lectura de solo lectura de los ajustes.
- **Formateadores de cifras centralizados** en `src/deep/fmt.py`.
- **La app responde rápido.** Importarla cuesta ~1 s y todas las páginas cargan en 30–575 ms en frío y 30–250 ms en caliente, con la base de datos real.
- **Las operaciones del día a día son ligeras:**
  - `federales update` completo: 10 s.
  - Parte determinista de `deep check`: 3,5 s para 6 pares.

### 3C — Tests
- **La suite está en verde:** 417 tests pasan y ninguno se salta con los datos locales presentes. Con los 16 tests lentos apartados, el resto (395) tarda **18 s**.
- **Los tests de mayor valor** comprueban cálculos con casos conocidos:
  - TWR/MWR con depósito externo y dividendos;
  - EUR/USD;
  - valoración y probabilidades DEEP;
  - reglas de seguimiento;
  - doble confirmación;
  - contraste 10-K;
  - FAST «incremental = completo».
  - Además, `test_every_*_parameter_has_an_effect` garantiza que ningún parámetro de estrategia es decorativo.
- **Existe una prueba de la app con la carpeta de datos vacía** (`test_empty_data_dir_renders_all_pages_cleanly`), que cubre el caso «sin datos».

- **8 de 12 errores introducidos a propósito los detectan los tests:**
  - dividendos ignorados en la TWR;
  - splits sin aplicar;
  - TIR sin descontar;
  - doble confirmación con «o» en vez de «y»;
  - reglas de invalidación con un solo periodo;
  - puerta FAST automática con el umbral manual;
  - techo DEEP con máximo en vez de mínimo;
  - EUR/USD del primer día.
- **Cobertura alta en los módulos de cálculo críticos:**

  | Módulo | Cobertura |
  |---|---|
  | `portfolio/metrics.py` | 97 % |
  | `scoring/selection.py` | 96 % |
  | `deep/current.py` | 93 % |
  | `technical/planner.py` | 91 % |
  | `technical/bridge.py` | 89 % |
  | `portfolio/journal.py` | 88 % |
  | `deep/reconcile.py` | 88 % |
  | `portfolio/allocator.py` | 87 % |
  | `monitoring/triggers.py` | 86 % |
- **Ningún test escribe dentro del repositorio** (`git status` limpio después de la suite).

---

## 2. Qué es mejorable

### 3A
- **La puerta FAST → DEEP se decide dos veces con fuentes distintas.** DEEP la lee de `company_scores.json`, con la configuración del día en que se puntuó. La pantalla `/fast` la recalcula con la configuración activa. Si cambias un umbral, las dos pueden discrepar.
- **Varias claves de `config/` no hacen nada:** el código usa un valor fijo.

  | Clave | Valor fijo en el código |
  |---|---|
  | `monitoring.calendar.upcoming_home_days` | 15 días (`src/ui/data.py:2416`) |
  | `monitoring.calendar.agenda_windows_days` | 15/30/60 (`src/ui/data.py:2355`) |
  | `technical.valuation_bridge.max_price_source` y `attractive_low_source` | fórmula fija en `bridge.py` |
  | `macro.thresholds.credit.bbb_stress` | — |
  | `deep.signals.margin_history_quarters` | — |
  | `portfolio.base_currency` | — |
- **Hay 89 lecturas del tipo `config.get("clave", número)`.** El número repite el valor de `config/` (78 coinciden exactamente). Si un día se borra la clave, el programa seguirá funcionando con el valor antiguo sin avisar.
- **El catálogo de las 3 estrategias está escrito a mano en 6 ficheros de Python:** `labels.py`, `macro/explain.py`, `study/track_record.py`, `ui/data.py`, `user_settings.py` (los pesos solo admiten 3 valores) y `ui/app.py`. En dos sitios, una estrategia vacía se convierte en `VALUE_INVESTING` sin avisar.
- **`implied_return` devuelve «sin dato» si la rentabilidad implícita supera el 100 %.** Ocurre, por ejemplo, cuando no se aplica un split y el precio queda 10 veces por debajo. La empresa desaparece del ranking del Asistente en vez de dar un aviso.
- **Quedan 7 análisis DEEP a medias** desde el 22-11 (en etapas como `reading` o `collect`) que nadie cierra ni limpia.

### 3B
- **Siete cachés de precios de Yahoo independientes**, cada una con su propia lógica de descarga y caducidad:
  - `fetch/market_data` (parquet diario de 6.121 símbolos);
  - `cache/portfolio`;
  - `cache/technical`;
  - `cache/macro`;
  - `cache/monitoring/calendar`;
  - `cache/study`;
  - `splits_yahoo.parquet`.
- **La puerta FAST → DEEP está programada 4 veces:**
  - `scoring/selection.py` (la buena);
  - `ui/data.py:376-421`;
  - `deep/fast_reader.py:42`, con valores 70/90/80 de la «compatibilidad anterior a la Fase 3», que es legado;
  - `state.py:1043`, con un diccionario fijo `{60, 85, 75, 10}`.
- **La capa de interfaz no es fina:**
  - `ui/data.py` tiene 2.960 líneas y recalcula reglas de negocio, como la puerta.
  - A la inversa, `state.py` genera HTML (`_render_bias_html`).
- **Lógica repetida:**
  - La expresión `COALESCE(NULLIF(a.strategy_id,''), f.strategy_id,'')` se repite en unos 15 sitios. Ya no hace falta, porque el esquema impide `strategy_id` vacío.
  - El cálculo de «señales de escenario cumplidas X/Y» está 5 veces (`report.py` ×2, `tracking.py` ×2, `invalidation.py`).
- **Las páginas lanzan muchas consultas SQL por visita:**

  | Página | Consultas |
  |---|---|
  | `/fast` | 656 |
  | `/` | 340 |
  | `/company/DECK` | 323 |
  | `/deep/30` | 300 |

  Hoy no se nota, pero crecerá con más empresas seguidas.
- **`/track-record` pesa 2,1 MB de HTML** y `/fast` 776 KB.

### 3C
- **6 tests ocupan 340 de los 394 s de la suite (86 %):**

  | Test | Tiempo |
  |---|---|
  | `test_every_score_parameter_has_an_effect` (×3) | 82 + 61 + 46 s |
  | `test_operating_income_calculated_without_its_line` | 66 s |
  | `test_incremental*` (×2) | 46 + 38 s |

  Marcarlos como lentos permitiría pasar la suite diaria en ~20 s.
- **Algunos tests fijan la versión exacta de la configuración:** `test_strategy_profiles.py:356/447/540` y `test_compare.py:308`. Cada subida de versión obliga a tocarlos aunque el comportamiento no cambie.
- **Aviso de `starlette.testclient`:** la forma en que se usa `httpx` está marcada como obsoleta.

- **Cobertura ≠ protección.** `portfolio/metrics.py` está al 97 % y aun así un error en la TWR en EUR o en el encadenado con flujos pasa los tests. Las líneas se ejecutan, pero ningún `assert` mira su resultado.
- **Zonas con poca cobertura:**

  | Zona | Cobertura | Comentario |
  |---|---|---|
  | `study/` | 39 % | estudios históricos; se usa poco |
  | `fetch/` | 44 % | `fetch/splits.py` 0 %, `fetch/sec_documents.py` 10 % |
  | `deep/run.py` | 26 % | orquestador de DEEP |
  | `deep/collect.py` | 41 % | |
  | `portfolio/market.py` | 56 % | descarga de precios de Cartera |
  | `technical/fetch.py` | 0 % | |
  | `cli.py` | 34 % | |

  Las descargas no se prueban porque necesitan red, pero el cálculo de splits de `fetch/splits.py` sí podría probarse con datos de ejemplo.

---

## 3. Problemas encontrados

### Bloqueante / Error real

| # | Área | Dónde | Qué pasa | Impacto para ti |
|---|---|---|---|---|
| B1 | 3A | `src/portfolio/metrics.py:536-547` (`_compute_twr_series`) | Si un mismo día compras y vendes una posición con pérdida, el cálculo trata el dinero perdido como si hubiera desaparecido del capital de la cartera. Reproducido: DECK sola da −4,6 %; con una ida y vuelta de AAPL 400 → 350 el mismo día sale −42,3 %. | La TWR de tu cartera real hoy marca **−42,3 %** (fila 2026-12-07 de `portfolio_snapshot`). Como la TWR se encadena día a día, el error se arrastra a todas las fechas siguientes, y también a la comparación con el S&P 500. |
| B2 | 3A | Rutas absolutas en SQLite: `fast_run.run_dir` (8), `document.text_path` (230), `data_quality_*`, `deep_manual_request` | Todas apuntan a `C:\…\merkel\federales\…`, carpeta que ya no existe tras el cambio de nombre del proyecto. Probado en una copia: | Ahora mismo: reanudar un DEEP a medias, revisar o conciliar falla por «fichero no encontrado», y relanzar DEEP sobre una ejecución FAST duplica filas. Además, impide copiar la base de datos a otro ordenador (Fase 8). |
| | | | (a) leer el texto de un documento SEC da `FileNotFoundError` (`deep/collect.py:253`, `argue.py:113`, `read.py:61`); | |
| | | | (b) `deep/run.py:_register` busca la ejecución FAST por ruta y crea una **segunda** fila `fast_run` (id 12 junto a la 11), así que los análisis a medias no se reanudan. | |
| B3 | 3A | `src/portfolio/journal.py:187` y `:705` | El Diario lee los splits solo de la tabla `corporate_split`, que está vacía. Esa tabla solo recibe los splits posteriores a la compra y anteriores a la venta, mientras que Cartera y Técnico usan el registro único `splits.json`. | (a) Si hay un split entre la fecha del DEEP y tu compra, la «foto al comprar» calcula la rentabilidad esperada con un precio no ajustado (error ×ratio del split). (b) Si hay un split después de vender, la evaluación a 6 y 12 meses compara precios no comparables: un split 10:1 parecería una caída del 90 % y la venta saldría como «acierto». |
| B4 | 3A | `src/deep/run.py:495` + esquema de `rule` / `rule_check` | Al rehacer las reglas de un análisis se borran las reglas, pero no su historial de comprobaciones. Como `rule.id` no es `AUTOINCREMENT` y no hay clave foránea, las reglas nuevas pueden reutilizar el número de las borradas y **heredar su último estado**. Ya hay 58 comprobaciones huérfanas en tu base de datos (reglas 243–343). | Hoy no ha pasado, porque los ids nuevos son mayores. Si pasa, una regla recién creada aparecería «disparada» (o «OK») por el historial de otra, y eso alteraría el estado de la tesis y la alerta. |

### Mejora de alto retorno

| # | Área | Dónde | Qué pasa | Impacto |
|---|---|---|---|---|
| A1 | 3B | `src/screening/facts_cache.py:36-45` (`code_signature`) | La clave de la caché de datos SEC incluye un resumen de **todos** los `.py` de `src/`. | Cualquier cambio de código, aunque sea de la interfaz, invalida los 1,5 GB de caché: FAST pasa de 26 s a ~70 s y reescribe todo. Bastaría con firmar solo los módulos de extracción. |
| A2 | 3B | `src/screening/providers/yfinance_provider.py:44-92` | Leer el fichero de precios del corte (0,5 MB) cuesta **9,6–10,7 s** porque se filtra ticker a ticker. | Es el 37 % del tiempo de FAST con caché; se puede dejar en menos de 1 s con una sola tabla dinámica. |
| A3 | 3B | `pyproject.toml` / `requirements.txt` | `httpx` se usa en `macro/fetch.py` y `portfolio/market.py` pero **no está declarado** en `pyproject.toml`; solo estaba fijado porque lo arrastraban `groq` y `google-genai`, ya retirados. `requirements.txt` arrastra `tenacity`, `sniffio` y `cryptography`, que nadie usa. | Una instalación limpia con `pip install .` rompe Macro y Cartera al arrancar (relevante para la Fase 8). |
| A4 | 3B | Puerta FAST → DEEP ×4 | Ver «Qué es mejorable». | Riesgo de que pantalla, DEEP y estado discrepen al cambiar umbrales; código legado con umbrales antiguos (70/90/80). |
| A5 | 3B | 7 cachés de precios | Ver «Qué es mejorable». | Más descargas, más código y precios que pueden no coincidir entre pantallas el mismo día. |
| A6 | 3A | `config/` ignorada | 6 claves sin efecto (ver «Qué es mejorable»). | Incumple la regla de configuración única: cambiar el número en `config/` no hace nada. |
| A7 | 3C | `tests/ui/test_ui.py::test_real_local_data_screens_render_completely` | Escribe en el `data/federales.db` real: abrir `/deep/{id}` lo marca como **leído**, porque la página de consulta (GET) modifica datos. | Pasar los tests cambia tu estado real (los DEEP aparecen como leídos). |
| A8 | 3C | `tests/unit/test_multiclass_capitalization.py::test_case_6…`, `test_case_7…` | Usan datos SEC reales sin la marca `local_data`. | En un clon limpio (sin `data/`) la suite falla con 2 errores (`AttributeError`) en vez de saltarlos. |
| A9 | 3C | Huecos críticos sin test | Sin test que detecte: la TWR con operaciones el mismo día o ventas parciales; la TWR en EUR; un split entre el DEEP y la compra o después de la venta (Diario); la reutilización de ids de reglas; mover la carpeta del proyecto; el valor exacto del umbral de salida FAST; el cambio material en la conciliación; `implied_return` por encima del 100 %. | Los errores B1–B4 existen justo en estos huecos; los 4 errores no detectados de la prueba de sensibilidad son de este tipo. |

### Opcional / Backlog

| # | Dónde | Qué |
|---|---|---|
| O1 | `state.import_legacy_files_to_db` | Migración única de `data/runs`, `macro` y `technical` a SQLite; ya no la llama nadie (regla «sin legado»). |
| O2 | Funciones sin uso | `deep/fast_reader.deep_manual_eligible`, `deep/report._reds`, `labels.fast_gate_label`, `macro/engine._semver_key`, `ui/data.py` (`_read_series_csv`, `list_macro_cutoffs`, `_latest_deep_id_by_pair`, `_tracked_sets`). Imports sin uso: `deep/run.py:32` `profile_files` y `state.py:26` `deep_stage_label`. Solo usadas por tests: `deep/config.all_profiles`, `portfolio/metrics.latest_basic_sheet`, `portfolio/store.list_watchlist`. |
| O3 | `portfolio/metrics.py:811` | Se calcula `all_splits` y se devuelve como `splits`, pero la interfaz no lo usa. |
| O4 | `review_run_item.expected_return` | La actualización general siempre lo deja vacío (`triggers.py:1345`); solo lo rellena `deep check`. |
| O5 | `technical/bridge.py:92,127` y otros | `except sqlite3.OperationalError` de cuando las tablas podían no existir; desde `SCHEMA_13` siempre existen. |
| O6 | `technical/bridge.py:141`, `portfolio/journal.py:377` | Cuentan hitos con estados `"CONFIRMED"` y `"OK"`, que nunca se dan en los hitos (los reales son PENDING, MET y MISSED). |
| O7 | `src/db.py` `SCHEMA_9` | Se editó un comentario de una migración ya aplicada (inocuo; la norma dice que no se editan). |
| O8 | `macro_snapshot` | `technical_contract` se guarda dos veces (dentro de `payload_json` y en su propia columna). |
| O9 | `connect()` | Usa `timeout=120`: si otro proceso escribe, la app puede quedarse esperando hasta 2 minutos sin decir nada. |
| O10 | Caché en disco | `data/cache/sec_facts/financial_data_v3…v8` ocupa **7,7 GB** sin uso (la configuración va por la v9), y los `study/*.pkl` antiguos se acumulan (~200 MB cada uno). No hay política de limpieza. |
| O11 | Entorno | El ejecutable `federales.exe` del entorno virtual apunta a `C:\…\merkel\federales\src` (carpeta antigua). Solo funciona porque se lanza desde la raíz del repo. El entorno conserva paquetes retirados (`google-genai`, `groq`…). |
| O12 | `AGENTS.md` | Cita `edgartools`, `tenacity` y `httpx` como dependencias «ya presentes»: está desfasado. |
| O13 | Umbrales metodológicos escritos en el código | Ver la lista de abajo. **Decisión tuya:** pasarlos a `config/` sin cambiar su valor. |

Umbrales metodológicos que hoy están escritos en el código (O13):
- `portfolio/journal.py:679-681`: lecciones post-venta (−5 %, −10 %, +10 %, +5 %, +20 %).
- `technical/planner.py:289/305/308/342/378`: tramo cubierto 80 %, 0,35 × ATR, 90 % y 5 % sin asignar.
- `technical/profile.py:74/108`: ADX 20.
- `technical/indicators.py:259`: ±3 %.
- `monitoring/triggers.py:588`: ±1 % de tolerancia de zona.
- `deep/tracking.py:315` (−0,5) y `:419-420` (grupos de doble confirmación copiados de la configuración).
- `technical/bridge.py:78`: 0,75.

---

## 4. Recomendaciones (orden propuesto, de menos a más riesgo)

Cada paso se cierra con sus tests y, cuando toca `screening`, `scoring` o los datos, con la comparación golden contra la ejecución de referencia. Los pasos 1 y 2 no cambian ninguna cifra salvo las que hoy están mal (B1–B4).

**Paso 1 — Higiene sin riesgo (no cambia resultados).**
1. Aislar `test_real_local_data_screens_render_completely`: que trabaje sobre una copia temporal de la base de datos (A7).
2. Poner la marca `local_data` a los 2 tests multiclase (A8).
3. Marcar los 6 tests lentos como `slow` y sacarlos de la ejecución por defecto. La suite diaria bajaría de 6,5 min a ~20 s; la completa se seguiría usando en la auditoría de cierre.
4. Dependencias (A3): declarar `httpx==0.28.1` en `pyproject.toml` (misma versión que ya está fijada, así que no cambia nada) y quitar `tenacity`, `sniffio` y `cryptography` de `requirements.txt`. Corregir la lista de dependencias de `AGENTS.md` (O12).
5. Borrar el código muerto y el legado (O1, O2, O3, O5, O6) y la rama «compatibilidad anterior a la Fase 3» de `deep/fast_reader.py`.

**Paso 2 — Corregir los errores reales, cada uno con un test que primero falle.**
1. **B2 (rutas):**
   - Guardar en SQLite las rutas **relativas** a `data/` y resolverlas al leer.
   - Una migración `SCHEMA_14` convierte las que ya existen (las 230 de `document`, las 8 de `fast_run`, etc.).
   - `deep/run.py:_register` debe localizar la ejecución por nombre, como ya hace `state.import_fast_run_to_db`.
   - Test: copiar la base de datos a otra carpeta y reanudar un DEEP.
2. **B1 (TWR):**
   - Valorar cada operación al precio de la propia operación, en vez de neteando los flujos del día.
   - Tests: compra y venta el mismo día (con ganancia y con pérdida), venta parcial y TWR en EUR.
   - La TWR se recalcula entera desde las operaciones en cada actualización, así que el histórico queda corregido en la siguiente `federales update`. La fila `portfolio_snapshot` del 2026-12-07 se sobrescribe ese mismo día; si ya ha pasado, conviene recalcularla o marcarla.
3. **B3 (Diario):**
   - Usar `splits_for_cik` (registro único + tabla) en `journal.py:187` y `:705`.
   - Tests: split entre el DEEP y la compra, y split después de la venta.
4. **B4 (reglas):**
   - Borrar las comprobaciones de las reglas que se rehacen.
   - Dar a `rule_check` una clave foránea con borrado en cascada y limpiar las 58 comprobaciones huérfanas (migración).
   - Test: rehacer las reglas no hereda estados.

**Paso 3 — Rendimiento (requiere comparación golden; no debe cambiar ninguna cifra).**
1. **A1:** firmar la caché de datos SEC solo con los módulos que la producen (`src/financials/`, `src/fetch/sec_xbrl.py`, `src/screening/facts_cache.py`…). Así un cambio en la interfaz o en DEEP ya no obliga a re-extraer 5.756 empresas.
2. **A2:** leer el fichero de precios del corte con una sola tabla dinámica, comprobando antes que el diccionario resultante es idéntico al actual.

**Paso 4 — Unificar (más superficie; hacerlo tras los pasos 1–3).**
1. **Puerta FAST → DEEP única (A4):** `ui/data.py` y `state.py` llaman a `scoring/selection.py` en vez de reimplementarla.
2. **Configuración única (A6):**
   - conectar las claves de calendario a `config/`;
   - decidir si las claves `*_source` de `technical.json` se conectan o se eliminan;
   - quitar los valores por defecto numéricos duplicados, para que la falta de una clave dé error en vez de usar un número antiguo.
3. **Catálogo de estrategias:** leerlo de `config/strategies/*.json` (label, slug, orden) en vez de los 6 sitios escritos a mano.
4. **Tests nuevos para los huecos que señala la prueba de sensibilidad (3C).**
5. **Caché única de precios (A5):** que Cartera, Técnico, Calendario y Macro lean del parquet diario de `fetch/market_data`. Es el cambio más grande; se puede dejar para la Fase 7.

**Decisiones que te corresponden a ti (principio 8)**
- **B1:** ¿qué método quieres para la TWR en días con operaciones? Lo estándar es valorar en el momento de cada flujo, y esto no cambia la metodología, solo corrige el cálculo. Aun así, el número que verás cambiará de −42 % a ~−5/−11 %.
- **O13:** ¿pasar a `config/` los umbrales técnicos y de lecciones post-venta que hoy están escritos en el código, con su valor actual?
- **O10:** ¿borrar los 7,7 GB de caché `financial_data_v3…v8`?
- **Comportamiento de `/deep/{id}`:** ¿debe seguir marcando el análisis como «leído» con solo abrirlo, o mediante un botón?

---

## 5. Contraste con la auditoría independiente (ChatGPT) y hallazgos añadidos

Se revisó la auditoría paralela del mismo commit y **cada hallazgo se comprobó en el código antes de aceptarlo**. Todos resultaron reales. Uno lo era más de lo descrito: el lector de precios de `deep check` no funcionaba **nunca**.

| # | Hallazgo | Comprobación | Clase | Dónde va |
|---|---|---|---|---|
| C1 | Un split posterior al DEEP cambia la rentabilidad en `deep check` (precio nuevo con acciones antiguas) | Confirmado en `tracking.py`: ni el recálculo, ni las señales de valor, ni el nivel de alerta deshacían el split | Bloqueante | Paso 2 |
| C2 | `deep check` prefiere una instantánea FAST anterior al precio del análisis | Más grave: `_snapshot_prices` esperaba columnas `symbol`/`price` que las instantáneas reales (formato largo) no tienen, así que **no leía ningún precio** y usaba siempre el precio guardado del análisis | Bloqueante | Paso 2 |
| C3 | Sin serie EUR/USD, Cartera convierte a paridad 1:1 | Confirmado (`metrics.py:790` y el TWR); también en el Asistente de dinero nuevo (`allocator.py:181`) | Bloqueante | Paso 2 |
| C4 | Un corte histórico usa datos del futuro (un DEEP posterior; una posición vendida después aparece como cerrada) | Confirmado: `current_analysis(es)` admitía una fecha, pero `deep check` y Cartera no se la pasaban; `is_open` miraba el estado de hoy | Bloqueante | Paso 2 |
| C5 | El contraste 10-K acepta una pérdida como si fuera un beneficio del mismo tamaño y no ve deuda que solo está en el balance | Confirmado (`_matches` compara valores absolutos; con deuda extraída vacía devolvía NONE_REPORTED sin mirar el balance) | Bloqueante | Paso 2, con comparación golden |
| C6 | Comandos que dicen «éxito» tras un fallo | Confirmado: FAST solo avisaba si no podía guardar en SQLite, y `federales technical` salía con código 0 con empresas en error | Bloqueante | Paso 2 |
| C7 | Técnico usa la media de 40 semanas para cualquier ventana distinta de 50 | Confirmado; hoy latente, porque las estrategias usan 40 y 50 | Bloqueante latente | Paso 2 |
| C8 | Umbrales económicos en Python: deuda 1,5×, 80 % del primer tramo, 5 % sobre el techo en tareas | Confirmado; se suman a la lista O13 | Decisión del usuario | Paso 4 |
| C9 | Un mismo 10-K crea un aviso por estrategia; un 8-K compartido se cierra para las dos al revisar una | Confirmado en `triggers.py` | Alto retorno | **Bloque B** (seguimiento multiestrategia) |
| C10 | `deep check` construye 5 paneles sectoriales que la configuración actual no usa (29 s → 2 s) | Plausible: los paneles solo se usan con `use_generic_checklist_in_reviews`, que está en `false` | Alto retorno | Paso 3 |
| C11 | `update` reconstruye dos veces el estado general y relee las versiones de configuración ~2.400 veces | No medido aquí | Alto retorno | Paso 3 |
| C12 | `httpx`, `tenacity`, `_read_series_csv`, `import_legacy_files_to_db`, consultas de `review` sin índice | Coincide con A3, O1 y O2 | — | Pasos 1 y backlog |

Lo que esta auditoría tenía y la otra no (B1 TWR, B2 rutas, B3 Diario, B4 reglas, A1 firma de caché, A7 test que escribe en tu base de datos) se mantiene.

## 6. Correcciones aplicadas (pasos 1 y 2)

Rama `claude/plan-auditoria-tecnica-438142`, commits locales sin push:

| Commit | Qué corrige |
|---|---|
| `2e8092f` | **Paso 1:** test de pantallas sobre copia de la base de datos (A7); marca `local_data` (A8); marca `slow` + opción `--slow` (suite diaria de 6,5 a ~1,5 min); `httpx` declarado y fuera `tenacity`/`sniffio`/`cryptography` (A3); código muerto retirado (O1–O3, O5, O6; `AGENTS.md` al día, O12). |
| `e0813e0` | **B2:** rutas relativas a `data/` (`stored_path`/`resolve_path`) y migración `SCHEMA_14`; quitado el parche provisional que buscaba ejecuciones por nombre. |
| `607d95a` | **B1 + C3:** TWR con cada operación a su precio dentro del día; sin serie EUR/USD se usa el tipo de tu última operación (avisado en pantalla) y nunca 1:1; el Asistente avisa en vez de repartir a paridad. |
| `469d1de` | **B3, C1, C2, B4:** Diario con el registro único de splits; `deep check` lee las instantáneas reales, no usa una más antigua que el análisis y deshace splits; disparador en SQLite que borra las comprobaciones de una regla borrada y limpieza de las 58 huérfanas. |
| `0525622` | **C4, C6, C7:** cortes históricos sin datos del futuro; `federales technical` sale con código 1 si falla alguna empresa; FAST falla si no puede guardar el corte en SQLite; media semanal con la ventana pedida. |
| `3fe808f` | **C5:** signo en resultado operativo, beneficio neto y caja operativa; deuda del balance que falta en la extracción marcada como discrepancia (aviso). |

**Verificación**
- **Tests nuevos:** 13 tests de regresión, uno por error. Los 13 **fallan con el código original y pasan con el corregido**.
- **Suite completa con `--slow`:** 429 pasan y 1 falla en 342 s. El fallo era un test de Ajustes cuya cartera de prueba no tenía tipo de cambio y dependía de la paridad 1:1 retirada; se le añadió un tipo de cambio.
- **Suite diaria (sin los lentos):** 424 pasan y 6 se saltan, en 95 s (antes 6,5 min).
- **Comparación golden de FAST:**
  - Las tres estrategias, con el código nuevo y con el original (`dbbe9ed`) sobre los mismos datos, dan **exactamente el mismo resultado**: 0 diferencias en calidad, valoración, puerta, selección y contraste 10-K. Ninguna corrección cambia la selección.
  - `value_investing` coincide además con su ejecución de referencia guardada.
  - `mid_large` y `small_cap` difieren de sus ejecuciones guardadas por cambios **anteriores** a esta sesión:
    - `small_cap` pasó de 4.3.0 a **4.4.0** (`bf5771f`), con un veto de entrada que hoy excluye 16 empresas, entre ellas **HRMY**;
    - en `mid_large`, la referencia del 05-12 es anterior al arreglo del contraste de INCY (Bloque F).
- **Con tus datos reales (copia):**
  - **Base de datos:** migra a la versión 14, las 230 rutas de documentos se resuelven y registrar de nuevo una ejecución FAST ya no la duplica.
  - **TWR de la cartera:** pasa de −42,3 % a **−15,2 %**. La ida y vuelta de prueba con AAPL perdió 250 $ sobre ~2.400 $ invertidos en ese tramo; si fue solo una prueba, anularla en Cartera deja la TWR en la de DECK (unos −4,6 %).

**Queda para los pasos 3 y 4 (no ejecutados):**
- **Paso 3:** A1 (firma de la caché), A2 (lector de precios de FAST), C10 (paneles sectoriales de `deep check`) y C11 (doble reconstrucción del estado en `update`).
- **Paso 4:** puerta FAST → DEEP única (A4), claves de `config/` sin efecto (A6), umbrales O13 + C8 (decisión tuya), caché de precios única (A5) y catálogo de estrategias leído de `config/`.
- **Bloque B:** C9 (ciclo de los avisos compartidos entre estrategias).

**Para la sesión central**
- `PROJECT_MEMORY.md` dice `small_cap v4.3.0`, pero la configuración es la 4.4.0.
- El registro de calidad de datos real contiene 287 casos de ejecuciones de prueba de otra sesión, fuera de `data/` (`…\.gemini\antigravity\…\scratch\runs\…`).

## Anexo A — Cómo se ha comprobado

**Entorno aislado**
- `data/federales.db` se copió con el mecanismo de copia de SQLite.
- Las carpetas pequeñas de `data/` se copiaron (~210 MB).
- `sec_edgar/` y `cache/` se enlazaron desde los datos reales (ver Anexo B).

**Suite completa:** `pytest --durations=40` → **417 passed en 394 s**. Durante la ejecución se vigiló qué ficheros cambiaban y qué tablas cambiaban (firma por tabla antes y después).

**Base de datos**
- `PRAGMA integrity_check` y `foreign_key_check`;
- recuento de huérfanos en las tablas sin clave foránea;
- búsqueda de rutas absolutas en todas las columnas;
- migración desde cero y comparación de esquemas.

**Costuras**
- **Lectura de código** de los productores y consumidores: FAST → DEEP (`fast_reader`), DEEP → Técnico (`technical/bridge.py`), DEEP/Técnico → Cartera/Watchlist/Diario (`portfolio/metrics.py`, `journal.py`), Macro → Técnico/Asistente y estado → UI.
- **Contraste con los datos reales de la copia:** DECK y META en dos estrategias, una posición `EXTERNAL` cerrada, análisis a medias.
- **Reproducción en scripts temporales:**
  - B1, con datos sintéticos;
  - B2 (a) y (b), en una copia desechable de la base de datos;
  - `implied_return`, con precios extremos.

**Código muerto:** `vulture` instalado en una carpeta temporal (no se añadió al proyecto) y cada candidato verificado con búsquedas en `src/`, plantillas, `config/`, `.agents/` y `tests/`.

**Configuración**
- Recorrido de todas las claves de `config/*.json` comprobando si el código las lee.
- Comparación de los 114 `get("clave", número)` con su valor en `config/`.

**Rendimiento**
- `federales run --offline --cutoff 2026-12-07 --strategy value-investing`: en frío con perfilador (100 s) y en caliente (26 s).
- `federales deep check --offline`.
- `federales update`.
- 19 páginas de la app con `TestClient`, midiendo frío/caliente y contando las consultas SQL por página.

**Utilidad de los tests**
- Cobertura con `coverage` (instalado en una carpeta temporal).
- Ejecución en una copia limpia **sin `data/`** (como la tendría un amigo al clonar).
- **Prueba de sensibilidad:** 12 errores introducidos a propósito, de uno en uno, en una copia desechable del código.

## Anexo B — Avisos sobre esta auditoría

- **Llamadas al LLM.** `federales deep check --offline` lanzó por su cuenta **Codex** y contestó **4 peticiones** con tu suscripción de ChatGPT, sobre la copia de la base de datos. `--offline` solo afecta a los documentos, no al LLM. No hubo más llamadas.
- **Caché real reescrita.** La medición en frío de FAST reescribió las entradas de `data/cache/sec_facts/financial_data_v9` **reales** (la carpeta `cache/` estaba enlazada, no copiada) con la firma del código actual, que es idéntico al de `main`. Es una caché que se recalcula sola; el contenido es equivalente y la próxima ejecución en tu copia la reutilizará. No se escribió nada en tu `data/federales.db`.
- **Fallo de la suite que no es mío.** Al pasar la suite en esta copia, `test_real_local_data_screens_render_completely` marcó como leídos DEEP en la base de datos *de la copia* (es el fallo A7).

## Anexo C — Propuestas para el roadmap (para la sesión central)

- **Fase 6.5, Bloque 3 — corrección:** Pasos 1–3 de las recomendaciones (B1–B4, A1–A3, A6–A8 y la limpieza).
- **Fase 7.3:** añadir a la verificación de extremo a extremo «copiar la base de datos a otra carpeta y reanudar» (B2) y «suite completa en un clon limpio sin `data/`».
- **Fase 8:** declarar bien las dependencias (A3), arreglar el ejecutable `federales.exe` del entorno (O11) y documentar la limpieza de cachés (O10).
- **Backlog:**
  - caché única de precios (A5);
  - reducir las consultas SQL por página;
  - catálogo de estrategias leído de `config/`;
  - cierre o limpieza automática de análisis DEEP a medias que llevan semanas parados.
- **Bloque B (seguimiento multiestrategia):** no se ha auditado aquí la duplicación de avisos, calendario y noticias con DECK y META en dos estrategias; sigue pendiente en su bloque.

## 7. Pasos 3 y 4 (rendimiento y unificación)

**Hecho, con las decisiones del usuario:** umbrales y lecciones pasan a `config/`, se borra la caché antigua y un DEEP se sigue marcando como leído al abrirlo.

| Commit | Qué |
|---|---|
| `40bf2ac`, `26a2aba` | **A1:** la firma de la caché SEC solo depende de los 17 módulos que importa la extracción. **A2:** leer el fichero de precios del corte pasa de ~11 s a 0,1 s, con resultado idéntico en 5 instantáneas. |
| `972cb69` | **C10:** `deep check` sin los paneles sectoriales que no usa (37 s menos; los 6 resultados son idénticos). **C11:** las versiones de `config/` se leen una vez y la limpieza solo reconstruye el estado si borra algo; `update` pasa de 7 a 4 s con el mismo estado. |
| — | **O10:** borradas `data/cache/sec_facts/financial_data_v3…v8` (7,7 GB). |
| `1ff3b6f` | **A4:** una sola puerta FAST → DEEP (`gate_for`) en lugar de 4 copias. **A6:** el calendario lee sus días de `config/`. 47 valores por defecto duplicados retirados. El Diario usa la tasa de la estrategia. |
| `9cd3c83` | **O13 + C8:** umbrales técnicos, lecciones post-venta, tolerancia de zona, camino bajista y deuda 1,5× pasan a `config/` con el mismo valor (versiones de parche). Un veto de entrada ya no cuenta como fallo de Técnico. |
| `cded655` | Catálogo de estrategias en un solo registro (`labels.STRATEGY_SPECS`). |
| `5395ef1` | Tests del umbral de salida FAST y del cambio material en la conciliación. |

**Verificación final**
- **Suite diaria:** 430 pasan y 6 se saltan.
- **Prueba de sensibilidad:** detecta 12 de 12 errores; una copia limpia sin `data/` pasa entera.
- **FAST golden:** las 3 estrategias dan resultados idénticos al código original `dbbe9ed` (calidad, valoración, puerta, selección y contraste).
- **Técnico:** planes idénticos con el código original.
- **Pantallas:** las 19 responden con 200.
- **Pendiente:** no se repitió la suite completa con `--slow` después de los pasos 3 y 4.

**No hecho, con motivo**
- **A5 (caché de precios única):** los contratos no coinciden. FAST guarda cierre sin ajustar y splits de 6.121 símbolos; Cartera necesita dividendos y el cierre ajustado por dividendos; Técnico necesita apertura, máximo, mínimo, cierre y volumen. Unificarlas exige rediseñar el formato de datos de FAST. Propuesto para la Fase 7.
- **Decisiones metodológicas pendientes:** `macro.thresholds.credit.bbb_stress`, `deep.tracking.return_amber_above_rate_plus` y `deep.signals.margin_history_quarters` están en `config/` pero nunca se conectaron al código. Hay que decidir si se conectan o se retiran.
