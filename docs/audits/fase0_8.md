# Auditoría de cierre — Fase 0.8 (datos fiables para FAST)

Fecha: 2026-11-22 · Rama: `main` (sin push) · Fecha de corte de la comparación: **2026-11-21**, la misma que la salida de referencia (86 candidatas mid/large, 81 puntuadas, 12 en DEEP; 131 candidatas small).

## Resultado

FAST trabaja ahora con **una sola extracción de datos y un catálogo de métricas** que usan a la vez el filtro, el enriquecimiento y el score. El método no ha cambiado: mismas reglas y umbrales del filtro, mismos componentes y pesos del score, umbral de DEEP en 85, un dato que falta sigue valiendo 0. Lo que cambia son los datos, que ahora son correctos.

| | Antes (referencia) | Ahora | Qué ha cambiado |
|---|---|---|---|
| Candidatas mid/large | 86 | **125** | Entran 40, sale 1 (FCFS) |
| Puntuadas | 81 | 119 | 6 fuera de alcance (minería, seguros y crédito, como antes) |
| **Seleccionadas para DEEP** | 12 | **17** | Entran EXEL, FICO, HALO, META, MSCI y PAYC; sale PCTY (84,7) |
| Candidatas small | 131 | **150** | Entran 35, salen 16 (2 de ellas por distress) |

**Por qué cambia, en una frase por grupo:**
- **la capitalización de las empresas con varias clases de acciones** (META, DASH, TTD, PINS, HEI-A…);
- **el beneficio bruto que no se declaraba** (LLY, VRTX, SPGI, MCO, UBER…);
- **la rama B del filtro, que nunca se evaluaba** (EXLS, STRL, PODD, EAT, TGTX, PAYC);
- **la deuda sin dobles conteos**: Apple pasa de 157.684 a 80.111 M$;
- **ya no se usan datos de hace años** como si fueran actuales.

Todo está detallado abajo, empresa a empresa.

**Hay tres decisiones tuyas pendientes** (sección «Decisiones»):
1. El umbral de 85 se calibró con los datos erróneos, y hoy hay 25 empresas entre 80 y 85.
2. Entran en small tres emisores extranjeros (H21).
3. Hay que validar dos reglas de datos que he tenido que fijar: la línea de ingresos y el control de la capitalización de respaldo.

## Criterios de éxito

| Criterio | Resultado |
|---|---|
| Filtro y score leen una sola extracción y usan las mismas métricas; no queda código de la extracción antigua | **Sí.** Una extracción (`src/financials/facts.py`) guardada en la caché por empresa; el filtro, el enriquecimiento y el score piden sus datos al catálogo (`src/financials/catalog.py`, `metrics.py`). **Borrados:** `historical_exporter.py` (con `TAG_PRECEDENCE`), `historical_contracts.py`, `edgar_provider.py` (con su lista propia y la función interna de edgartools), `foreign_issuer_support.py`, la lista del adaptador y el recálculo del filtro «con todos los conceptos». **edgartools deja de ser dependencia.** Los dos ROIC quedan como dos métricas con nombre distinto (`roic` del filtro; `operating_invested_capital_annual` y `nopat_annual`, base del ROIC del score). |
| Contraste con el 10-K del Anexo B como test, deuda incluida, y pasa | **Sí.** `tests/financials/test_annex_b_contrast.py`: 14 empresas, con su deuda, arrendamientos financieros, ingresos, beneficio operativo, beneficio neto, flujo operativo, capex, caja y activos del último 10-K. Por ejemplo, Apple 80.111 M$ de deuda (más 1.456 de arrendamientos) y Microsoft 40.294 M$ más 66.594 M$ de arrendamientos financieros. Usa los hechos reales de companyfacts (fixture de 107 KB). Al contrastar con las páginas de la SEC he corregido **tres cifras del Anexo B de la 0.7**: Kennametal debe 717,5 M$ (no 685,3: faltaban las líneas de crédito), Diodes 55,9 M$ (no 1,4) y los ingresos totales de Paylocity son 1.771,3 M$ (la 0.7 comparó la línea parcial «recurring»). |
| Cada métrica del catálogo con su cobertura en el universo, las supervivientes y las puntuadas, con el motivo de lo que falta | **Sí.** Cada ejecución escribe `metric_coverage.json` con las tres poblaciones y el recuento por motivo (no viene, no aplica, dato antiguo, no se puede calcular). Resumen en la sección «Cobertura». |
| El distress bloquea en un caso real y no da los falsos positivos de la 0.7 | **Sí.** `tests/screening/test_distress.py` con datos documentales reales: Cumulus Media (8-K Item 1.03 de 2026) y AgEagle y Arena Group (salvedad del auditor) se bloquean; Bed Bath & Beyond (quiebra de 2023) ya no, por los 18 meses; Motors Liquidation, por liquidación. AMD, FSS, LRCX, ADSK, HQY, TDG, FICO y TENB salen limpias. **En la ejecución real de hoy bloquea a ENTX (Entera Bio) y KYIV (Kyivstar) en small**, ambas con salvedad expresa del auditor, comprobada en su informe. |
| Comparación antes/después con la salida de hoy, cada diferencia explicada | **Sí.** Secciones «Filtro mid/large», «DEEP y score» y «Filtro small». |
| Ejecución completa online y offline; «incremental = completa»; tiempos | **Sí.** La online y la offline de la misma fecha dan exactamente la misma salida en las dos estrategias. Con caché y sin caché, también. El test «incremental = completa» sigue en verde. Los tiempos no empeoran (sección «Tiempos»). Aviso: la última ejecución online empezó pasada la medianoche y su fecha de corte es el 2026-11-22; se comparó con una offline de esa misma fecha. |
| Tests en verde | **Sí: 197 pasan.** Los tests de la extracción antigua se han sustituido por tests de la nueva. |

## Qué se ha hecho

### 1. Una sola extracción (H1, H2, H3, H14, H15, H16, H31)

- **Lista de etiquetas propia** en `config/financial_data.json` (versión 1). Cubre 70 conceptos, cada uno con sus etiquetas US-GAAP e IFRS en orden de precedencia, y los parámetros de la extracción. Sustituye a las tres listas anteriores. Todas las etiquetas se contrastaron con un censo de los 5.195 emisores con informe anual. Se quitaron las que no existen.
- **Una cifra por concepto y periodo, sin sumar sinónimos (H1).** En cada periodo manda el informe más reciente que lo declara, de modo que las reexpresiones ganan. Dentro de él manda la precedencia de etiquetas. Solo se suman las «partes» de un concepto cuando no hay total: amortización material más de intangibles, y coste de bienes más coste de servicios.
- **Antigüedad (D1e, H2).** Un dato solo vale si su fecha está a menos de un trimestre (100 días) del último periodo de la empresa. Si no, figura como «dato antiguo» y no se usa.
- **Siempre todos los conceptos (H3).** La rama B del filtro se evalúa por fin: el ROIC del filtro existe para el 97 % de las supervivientes.
- **Trimestres.** Se aceptan trimestres de 12 a 17 semanas, así que caben los años de 52–53 semanas (H13). El TTM exige cuatro trimestres seguidos. Si falta uno, se calcula como «último ejercicio + acumulado del año − acumulado del año anterior».
- **Deuda** (`src/financials/debt.py`). Se toma la línea combinada si existe. Si no, deuda corriente + no corriente, con convertibles, bonos, líneas de crédito y papel comercial (H6). Si no, deuda a largo + préstamos a corto. Se suman los arrendamientos financieros (D1f), salvo que la línea de deuda ya los incluya. Los arrendamientos operativos quedan fuera.

### 2. El catálogo de métricas

- **Contenido.** 126 métricas, cada una con nombre, definición, ventana (TTM, último balance, último ejercicio, 1, 3 o 5 años, serie anual, mercado) y unidad. Cada valor lleva su fecha y, si falta, el motivo.
- **Lo que pide la sección 6 del método:**
  - valor de empresa;
  - flujos de inversión y de financiación;
  - recompras, dividendos y emisión de acciones;
  - activos medios, capital invertido y circulante operativo;
  - señales tipo F-score: rentabilidad sobre activos y su variación, devengos, y la variación del apalancamiento, del ratio corriente, del margen bruto y de la rotación, más la emisión de acciones;
  - intensidad de I+D y de capex, variación del margen operativo y aceleración del crecimiento;
  - 33 series anuales de 6 ejercicios.
- **Nombres.** Coinciden con los campos que ya usaban las reglas, así que las estrategias no cambian.
- **Métricas desconocidas.** Si una estrategia nombra una métrica que no existe, la ejecución se para con un error que la nombra (hay test).
- **Añadir una métrica** es una función corta en `src/financials/metrics.py`.

### 3. Datos que se calculan cuando no se declaran (D1a–D1d)

- **Beneficio bruto** = ingresos − coste de ventas, de los mismos trimestres o del mismo ejercicio (D1a).
- **Beneficio operativo** (D1b), cuando la línea no existe. Se calcula de tres formas posibles: ingresos − costes y gastos; ingresos − coste de ventas − gastos de explotación; o ingresos − coste de ventas − I+D − comerciales y administración − deterioros. Solo se usa si cuadra con el beneficio antes de impuestos, con un 2 % de los ingresos de margen. KLAC: 5.660,8 M$, que cuadra con su 10-K. Su score pasa de 36,4 a 78,2.
- **Capitalización de respaldo** (D1c): acciones diluidas medias del último trimestre × precio, con tres controles. El trimestre no puede tener más de 9 meses. Las acciones deben estar a menos de un 30 % de las del ejercicio. Y el beneficio neto del trimestre dividido entre esas acciones debe dar el beneficio por acción diluido que declara la empresa. Este tercer control lo he añadido yo: ver «Decisiones».
- **Intereses pagados** como respaldo del gasto por intereses (D1d), en el filtro y en la serie anual del score.

### 4. Etiquetas y mapeos (H6, H9, H10)

- **Añadidas, cada una comprobada con una empresa real:**
  - convertibles: ServiceNow 1.491 M$, Dexcom 1.240,9 M$;
  - líneas de crédito y préstamos bancarios: Kennametal, Diodes;
  - I+D de biotech sin I+D adquirida;
  - capex con otras etiquetas: ROP y TWLO (`PaymentsToAcquireOtherProductiveAssets`) y VEEV (`PaymentsForSoftware`), contrastadas con su estado de flujos;
  - caja con efectivo restringido (cuando no hay otra);
  - inversiones a corto: `DebtSecuritiesAvailableForSale…Current` (DXCM) y `DebtSecuritiesCurrent` (XNCR, 318 M$);
  - otros intangibles;
  - coste de servicios sin amortización (ROL).
- **Quitadas (H10):**
  - intereses netos como gasto (TDG, NVT, ALSN y BILL lo tenían negativo);
  - el precio por acción que se leía como remuneración en acciones;
  - intangibles con goodwill.
- **Amortización (H10)**, como decidiste: primero el total; si no hay total, la suma de las dos partes; si solo hay una, esa, marcada como «parcial».
- **Bancos y aseguradoras: el mapeo de hoy, sin tocar.** Sus reglas no cambian hasta la 0.9 (D4a), y arreglar sus etiquetas las haría pasar el filtro.

### 5. Distress (D5)

- **Dónde se aplica:** en las supervivientes del filtro de las dos estrategias, como decidiste. Va entre el filtro y el enriquecimiento, y las bloqueadas no llegan al score.
- **Qué bloquea**, con un máximo de 18 meses (`config/distress.json`):
  - un 8-K con Item 1.03;
  - la salvedad del auditor sobre continuidad, en el último informe anual;
  - una liquidación declarada o el nombre de una entidad en liquidación.
- **Qué deja de ser distress:** el patrimonio negativo, el Item 2.04 y las etiquetas XBRL de compromiso.
- **Documentos de la SEC.** En una ejecución online se descargan solo los de las supervivientes, entre el filtro y el distress. Sin documentos, el resultado es «sin evidencia» y la empresa no se bloquea. Cada ejecución guarda `distress.json`.
- **Lo que se ha borrado:** el código de distress del score (unas 1.800 líneas y su contrato).
- **Un error encontrado en el detector de documentos.** Marcaba como salvedad del auditor la frase «prepared assuming that the Company will continue as a going concern», que es una fórmula de las notas. Así bloqueaba por error a DSGN (Design Therapeutics), cuyo auditor no expresa ninguna duda. Ahora exige «substantial doubt» (o la «material uncertainty» de las NIIF) en el informe del auditor. Los cinco casos reales siguen marcándose: Cumulus, AgEagle, Arena, Entera Bio y Kyivstar.

### 6. Errores que no cambian el método

- **H8.** Los ingresos normalizados de las cíclicas leen `revenue`. Antes solo funcionaban en las empresas que usaban la etiqueta `Revenues`.
- **H19.** Borrados `sorting_rules`, `missing_data_policy`, `required_preliminary_fields`, `required_enrichment_fields` y `required_concepts` de las estrategias, y `rule_order` de los sectores. Versiones: mid/large 1.5.1, small 1.2.2, sectores 1.0.1. `metric_gates` sigue en mid/large porque calcula los estados que se guardan en la salida; su descripción ya lo dice.
- **H27.**
  - Fuera las etiquetas `SHADOW`, `PROVISIONAL`, `NOT_AUTHORIZED` y `PRIMARY_SHADOW_WEIGHT_SET` de la salida del score.
  - Las plantillas leen los niveles de cobertura de la política, en lugar de tener «85 %» y «70 %» escritos.
  - Fuera las frases sobre «Shadow» y «activación».
  - Los mensajes del registro ya no dicen «TOP 50» ni «Descargando» cuando no se descarga nada.
- **H28.**
  - Borrados los campos siempre vacíos: PER futuro, los dos de consenso, los dos de precio objetivo con sus estados y el runway del enriquecimiento.
  - Borradas también sus reglas del validador y las comprobaciones contra datos de Yahoo que nunca llegaban.
  - Fuera las ramas de sector del arquetipo, que nunca se activaban, y la rama muerta de extranjeros del adaptador.
- **H29.** Preparado, sin borrar nada (ver «Pendiente de tu permiso»).

## Problemas de datos encontrados en esta fase (no estaban en la 0.7)

| Problema | Ejemplo | Corrección |
|---|---|---|
| La etiqueta de «ingresos de contratos con clientes» es solo una parte de los ingresos en 200 empresas. La precedencia heredada la elegía | ADM 24.956 frente a 80.269 M$; MELI 65 % de margen bruto en lugar del 44,5 % de su 10-K; PRG; PCTY | Si un mismo informe da varias etiquetas de ingresos con valores distintos, gana la mayor (la primera línea de la cuenta de resultados). La de «ingresos con impuestos repercutidos» solo cuenta si no hay otra |
| Se deducían trimestres restando acumulados de dos líneas distintas | WRB con ingresos TTM de −2.823 M$ | Solo se resta dentro de una misma etiqueta, o de dos etiquetas que la empresa declara con el mismo valor en algún periodo |
| Acciones declaradas con la escala equivocada | RPAY: 83.500 millones de acciones en lugar de 83,5 millones, lo que daba una capitalización de 319.813 M$ | Control con el beneficio por acción declarado; la capitalización de respaldo se rechaza |
| Restatements con otra etiqueta | AD reexpresó sus ingresos al vender su negocio de telefonía, con otra etiqueta | Manda el informe más reciente que da el periodo |
| Trimestres que faltan en companyfacts | DOCS, CERS (faltan sus 10-Q de 2024) | TTM por «ejercicio + acumulado»; si tampoco es posible, «no se puede calcular». La extracción antigua sumaba trimestres de años distintos: CERS sumaba uno de 2018 |
| Amortización con dos etiquetas, una de ellas parcial | EVTC: 18 frente a 121 M$ | Con varios totales gana el mayor |

## Filtro mid/large: 86 → 125

Cada entrada se explica por la regla que cambió de resultado, comparando las métricas de la extracción antigua con las nuevas, empresa a empresa.

| Causa | Empresas que entran |
|---|---|
| **Capitalización de respaldo (D1c).** Antes no tenían capitalización y fallaban «capitalización ≥ 3.600 M$» | APPF, BSY, DASH, DUOL, HEI-A, META, OKTA, PATH, PINS, TEAM, TTD, WTS |
| **Beneficio bruto calculado (D1a) o ya sin dato antiguo (D1e).** Antes fallaban «el beneficio bruto crece» por no tener el dato, o porque el que tenían era de 2019–2021 | BMRN, CAT, CR, CVSA, ESE, HALO, HWM, KEYS, KTB, LAUR, LLY, MCO, MCY, MSCI, SPGI, SSRM, UBER, VRT, VRTX, WING (DASH, META, PINS y TTD también) |
| **Rama B (H3).** FCF del 8 al 12 % con ROIC − WACC ≥ 3 puntos y ROIC estable; antes la rama no se evaluaba | EAT, EXLS, PAYC, PODD, STRL, TGTX (y DUOL) |
| **FCF calculable.** Antes faltaba un trimestre o el capex no se leía | CCC, CR, GLW |

**Sale FCFS.** En sus 10-Q desglosa el capex en partidas sueltas (mobiliario, terrenos) sin un total, así que no hay FCF trimestral. La extracción antigua usaba un capex de 2019. Es una limitación de la fuente.

**NBIX y SNEX**, que aparecían en pruebas intermedias, no entran con la versión final.

## DEEP y score (mid/large)

**DEEP pasa de 12 a 17.**

Entran:
- **EXEL, FICO y HALO**: su beneficio bruto antes valía 0 por falta de dato;
- **META y MSCI**: eran candidatas nuevas;
- **PAYC**: entra por la rama B.

Sale **PCTY** (86,6 → 84,7). Sus ingresos son ahora los «Total revenues» de su 10-K (1.771,3 M$, con los intereses de los fondos de clientes), y su margen bruto y su ROIC son algo menores. No sale ninguna otra.

**Cambios del score en empresas que ya estaban:**
- **Suben las que no declaraban el beneficio bruto:** FICO +15,5, EXEL +12,6, CORT +12,3, NFLX +11,8, BDX +10,7, ROL +10,6, GMED +8,5, AMGN +8,3.
- **KLAC +41,9**, al tener su beneficio operativo (D1b).
- **Bajan por la deuda correcta:** PCOR y TENB −5,4.
- **MELI −3,1**: su margen bruto real es el 44,5 %, no el 65 %.
- **El resto se mueve menos de un punto.**

Estos resultados coinciden con lo que anticipó la 0.7: EXEL, FICO y KLAC.

**Hay 25 empresas entre 80 y 85:** POWL, EXLS, HWM, PLTR, SPGI, CVSA, MELI, APH, ADSK, SEIC, AWI, GRMN, NFLX, TTD, VRTX, AAPL, PODD, UI, LRCX, ISRG, DXCM, WTS, AVGO, WING, PCTY, CBOE y MCO. El umbral de 85 se fijó en la 0.6 con la deuda inflada y el margen bruto a 0.

## Filtro small: 131 → 150

| Causa | Entran | Salen |
|---|---|---|
| Capitalización de respaldo (D1c) | ABUS, ACMR, AMPL, EE, EVER, FRSH, GCT, JOUT, KNTK, MSGE, OPY, PAY, SHAK, SHLS, WK | — |
| Deuda neta sin dobles conteos (H1): deuda neta / EBITDA por debajo de 3 | GRND, IA, KTB, MTRN, MYE, PENG, REZI, TRNS, UCTT | — |
| Deuda con convertibles y arrendamientos (H6, D1f): deuda neta / EBITDA por encima de 3, o deuda neta positiva con EBITDA negativo | — | TMDX, WT, ZYME, IRTC, ASC |
| Ingresos normalizados de las cíclicas (H8) | AMR, HCC, HP, IPI, MNR, USLM | PARR y HOS (sus ingresos reales son mayores y el margen normalizado no llega) |
| Datos antiguos descartados (D1e) | ORIC (I+D), PLSE (acciones), PRTA (runway) | ABCL y XNCR (runway con caja de fechas antiguas, ya anticipado por la 0.7); BTU, EGY, WTI y NRP (capex o ingresos que no vienen en sus 10-Q); CERS y KRSA (trimestres que faltan) |
| TTM calculable con el ejercicio completo | DLO y TEN (extranjeros), NVEC | ZBIO (crecimiento y dilución recalculados) |
| **Distress** | — | **ENTX** (salvedad del auditor). KYIV también tiene salvedad del auditor; sin ella habría entrado |

## Cobertura del catálogo (porcentaje con dato y motivo principal de lo que falta)

Fecha de corte 2026-11-21. Universo: 5.298 emisores con hechos en companyfacts. El universo incluye extranjeros, fondos y bancos, por eso la cobertura es menor. La tabla completa de las 126 métricas está en `metric_coverage.json` de cada ejecución.

| Métrica | Universo | Supervivientes mid/large (125) | Puntuadas (119) | Supervivientes small (152) |
|---|---|---|---|---|
| Ingresos TTM | 59 (no viene 31, antiguo 7) | 100 | 100 | 89 (no viene 9) |
| Beneficio bruto TTM | 41 (no viene 43, antiguo 11) | 100 | 100 | 65 (no viene 26) |
| Beneficio operativo TTM | 63 (no viene 28) | 98 | 99 | 99 |
| Amortización TTM | 61 (no viene 28) | 90 (no calculable 7) | 90 | 92 |
| FCF TTM | 57 (no viene 25, antiguo 10) | 100 | 100 | 93 |
| Gasto por intereses TTM (con respaldo) | 54 (no viene 31, antiguo 11) | 71 (antiguo 14, no viene 14) | 72 | 70 |
| Deuda financiera | 99 | 99 | 99 | 100 |
| Inversiones a corto plazo | 24 (no viene 60, antiguo 16) | 52 (no viene 26, antiguo 22) | 53 | 40 |
| Capitalización | 88 (no calculable 12) | 100 | 100 | 100 |
| Valor de empresa | 87 | 99 | 99 | 100 |
| ROIC del filtro | 57 (no viene 30) | 97 | 98 | 93 |
| CAGR de ingresos a 3 años | 51 (no viene 31, no calculable 12) | 100 | 100 | 81 |
| Recompras TTM | 30 (no viene 49, antiguo 17) | 84 (antiguo 10) | 85 | 43 |
| Dividendos TTM | 25 (no viene 66) | 42 (no viene 45) | 42 | 20 |
| Rentabilidad sobre activos (F-score) | 90 (no calculable 10) | 100 | 100 | 99 |
| Capital invertido operativo (score) | 92 (no viene 7) | 99 | 99 | 100 |

Cómo leer los motivos:
- **«Dato antiguo» en recompras o dividendos** es casi siempre una empresa que dejó de hacerlos (AMGN no recompra desde 2023).
- **«No viene» en intereses** son las empresas que no publican ese gasto: Apple, Arista o Monster solo dan «otros ingresos, neto» (0.7, H11).
- **El 7 % de amortización «no calculable»** en las supervivientes corresponde a trimestres en los que la empresa cambia de etiqueta entre informes. Su EBITDA es entonces el beneficio operativo, como antes. Es una mejora pendiente para la 0.9.

## Tiempos

| Ejecución | Referencia | Ahora |
|---|---|---|
| mid/large offline con caché | 41 s | 44 s |
| mid/large offline sin caché | 89 s | 77 s |
| small offline con caché | 37 s | 26 s |
| small offline sin caché | — | 58 s |
| mid/large online (incluye los documentos SEC de las supervivientes) | — | 200 s, la primera vez con documentos nuevos |

La extracción completa del universo (5.597 entradas) tarda unos 45 s sin caché y 11 s con caché.

## Tests

- **Situación:** 197 tests en verde. Al empezar la fase eran 248: se han borrado los que probaban la extracción y el distress antiguos, y se han añadido los nuevos.
- **Tests nuevos:**
  - el contraste con el 10-K (28 casos);
  - la extracción y el catálogo (16 tests, algunos con varios casos): precedencia, reexpresiones, antigüedad, trimestres de 16 semanas, trimestre que falta, partes y totales, D1a, D1b, D1c con sus controles, D1d, deuda, ingresos con varias etiquetas, líneas distintas que no se restan, métrica inexistente y cobertura;
  - distress con casos reales (14).
- **Tests adaptados a la extracción nueva**, con datos reales: desdoblamientos (APH, MNST, ALSN), varias clases de acciones (HEICO, Alphabet), incremental = completa y aislamiento offline.
- **El golden del score** ya no compara los campos de distress, que el score no calcula. Puntuaciones y componentes, sin cambios.

## Decisiones

**Para validar (las he fijado para poder avanzar; son reglas de datos, no de método):**
1. **La línea de ingresos.** Si un informe da varias etiquetas de ingresos con valores distintos, gana la mayor; la «con impuestos repercutidos» solo si no hay otra. Corrige 200 empresas (ADM, MELI, PCTY…). Alternativa: precedencia fija, que en unas 26 empresas tomaría una línea secundaria (TEVA 1.500 frente a 17.258 M$).
2. **El control con el beneficio por acción** en la capitalización de respaldo (D1c). Aprobaste «control de plausibilidad»; el del ±30 % solo no detectaba el caso de RPAY.
3. **Los parámetros** de `config/financial_data.json`: un trimestre = 100 días de tolerancia; respaldo de capitalización de 9 meses (275 días) y ±30 %; 2 % de cuadre del beneficio operativo calculado. Y los 18 meses del distress, en días (548).

**Para tu diseño del método (0.9):**
1. **Umbral de DEEP (D3e):** 17 empresas con 85 o más y 25 entre 80 y 85.
2. **Extranjeros en small (H21).** DLO y TEN entran porque ahora su TTM se calcula con el ejercicio completo. La regla de small no los excluye; mid/large sí los excluye de DEEP.
3. **Bancos y aseguradoras (H7, D4a):** siguen sin poder pasar el filtro small, como antes.

## Pendiente de tu permiso: restos locales (H29)

No he borrado nada. Ya está creado el zip de `legacy/`, `scripts/` y `scratch/`, fuera del repositorio: `C:\Users\angel\Desktop\merkel\federales_restos_H29_2026-11-21.zip`, con 48 ficheros y 385 KB, comprobado.

| Carpeta | Contenido | Qué haría |
|---|---|---|
| `outputs/` | 1.197 ficheros, 309 MB: salidas de ejecuciones antiguas (candidatas, auditorías, re-ejecuciones) | Borrar |
| `data/experimental/` | 40 ficheros, 10 MB (`legacy_temp/phase_2a_legacy_real`) | Borrar |
| `data/staging/` | 284 ficheros, 88 MB (`scoring_inputs/run_score_*` de la Fase 0) | Borrar |
| `__pycache__` de paquetes que ya no existen | `src/engine`, `src/stage1`, `src/integrity`, `src/orchestration`, `src/reporting` y `tests/engine`, `governance`, `orchestration`, `reporting`, `stage1` | Borrar |
| `legacy/` | 1 fichero (`legacy/unsupported/__pycache__`) | Borrar (está en el zip) |
| `scripts/` | 28 ficheros: `__pycache__` de scripts borrados en la Fase 0 | Borrar (está en el zip) |
| `scratch/` | 19 scripts de la Fase 0 (`execute_canary_*`, `check_*_allocation`…) | Borrar (está en el zip) |

## Fuera de alcance detectado (para el roadmap)

- **Literales en el código:**
  - la banda del tipo impositivo del score (10 %–40 %), en `annual_series.py` y `fast_metrics.py`;
  - los rangos de revisión del validador del enriquecimiento.

  Son método o control de calidad; propongo llevarlos a la configuración en la 0.9.
- **`fast_metrics.py`** sigue calculando las transformaciones propias del score (curvas, mezclas por antigüedad) sobre la serie del catálogo. Es método y lo sustituye el motor de la 0.9.
- **`requirements.txt`** conserva las dependencias indirectas que traía edgartools (por ejemplo `rank-bm25`, `httpxthrottlecache`). No afectan, pero se pueden limpiar.
- **El README** no lista todavía `config/financial_data.json` ni `config/distress.json`. Tiene además un cambio local tuyo, de formato de tabla, que no he tocado; propongo actualizarlo al cerrar.
- **Límites de la fuente:**
  - el convertible de HubSpot (458,2 M$) no está en companyfacts;
  - FCFS no da su capex total en los 10-Q;
  - algunos 10-Q faltan en companyfacts (CERS 2024).
- **Distress «sin evidencia» en ejecuciones offline** de empresas cuyos documentos no se descargaron: no se bloquean. Una ejecución online los descarga.

## Propuestas para la memoria y el roadmap (sesión central)

- **Estado:** Fase 0.8 cerrada. Extracción única y catálogo de 126 métricas, que usan el filtro, el enriquecimiento y el score. Distress en el filtro de las dos estrategias. DEEP con 17 empresas a 2026-11-21.
- **Decisiones del registro:** los dos ROIC como métricas distintas; amortización por total, partes o parcial; distress en las supervivientes de las dos estrategias; H29 con zip previo.
- **0.9:** recalibrar el umbral con 25 empresas entre 80 y 85; decidir los extranjeros de small (H21); la amortización con cambio de etiqueta; y llevar a la configuración los literales de arriba.
