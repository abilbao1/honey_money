# Diagnóstico integral de FAST — Fase 0.7

Fecha: 2026-11-21 · Rama: `main` (commit `2447740`) · Sin cambios de código ni de configuración.

Fecha de corte principal: **2026-11-21**, en modo offline, con los ficheros descargados hoy:
- el universo y los precios de hoy;
- el `companyfacts.zip` de las 06:08;
- los documentos SEC de hoy.

Para comparar se usa el corte 2026-10-08, con el zip de hoy y con el archivado del 26-10.

Estrategias: mid/large 1.5.0 y small 1.2.1. Política `fast_scoring` 3.1.0.

La ejecución de referencia reproduce la de hoy:
- **mid/large:** 86 candidatas, 81 puntuadas, 5 fuera de alcance y 12 seleccionadas para DEEP;
- **small:** 131 candidatas.

Todas las cifras de este documento salen de esas ejecuciones, de `companyfacts.zip` o de los filings descargados de la SEC. Los scripts de análisis están en el directorio temporal de la sesión y no se suben al repo.

---

## Resumen

### Qué está bien (comprobado)

- **Las cifras que se extraen del 10-K son correctas.** En 18 empresas contrastadas con los estados financieros de su último 10-K coinciden al dólar:
  - ingresos, coste de ventas, beneficio bruto y beneficio operativo;
  - beneficio neto y flujo de caja operativo;
  - inversión (capex), caja, inversiones a corto plazo y activos totales;
  - impuestos y remuneración en acciones.

  También coincide la deuda de la **serie anual** cuando la etiqueta está mapeada: MSFT, NVDA, AMGN, FTNT, KLAC, NPO, PCTY y CRWD. El ajuste por desdoblamientos de acciones funciona (MNST, julio de 2026).
- **La ejecución es reproducible.**
  - Offline da lo mismo que online.
  - Las correcciones que la SEC hace después en `companyfacts.zip` apenas cambian el pasado: a 2026-10-08 hay una empresa más (LFUS) y un score que se mueve 0,1 puntos (EXLS), con la misma selección para DEEP.
- **Las banderas de la portada de los 10-K se leen bien.** Corrección de errores y análisis de recuperación coinciden con el filing en CRWD, HUBS, NPO, MSFT y AAPL.
- **El hallazgo 2 no se reproduce.** Si la lista de etiquetas de edgartools faltara, el filtro de hoy daría las mismas 86 empresas.

### Qué falla

Hay **cinco errores críticos**. Los cinco cambian quién pasa el filtro o el score de muchas empresas, y ninguno se veía en las salidas.

1. **La deuda que usa el score está inflada en casi todas las empresas** (H1).
   - **Causa:** el filtro suma etiquetas que se solapan, porque `LongTermDebt` ya es el total de sus dos partes.
   - **Ejemplos:**

     | Empresa | Deuda según el filtro | Deuda en el 10-K |
     |---|---|---|
     | Apple | 157.684 M$ | 80.111 M$ |
     | Microsoft | 141.935 M$ | 40.294 M$ |
     | NVIDIA | 67.732 M$ | 8.468 M$ |

   - **Efecto:** esa deuda es la que el score usa como deuda neta, restando solo la caja.
2. **El filtro no comprueba que los datos sean recientes** (H2). La última cifra de cada etiqueta se usa aunque tenga años.
   - **11 de las 86 candidatas** pasan la regla «el beneficio bruto crece» con datos de 2019–2021, entre ellas AMGN, NFLX, FICO y KLAC.
   - Se suman deudas e inversiones antiguas: la deuda a corto de ONTO es de 2013.
3. **En el filtro mid/large el ROIC no se calcula para ninguna empresa** (H3). Solo se extraen los 10 conceptos que nombran las reglas, y el ROIC necesita otros.
   - La **rama B** (margen FCF del 8–12 % con ROIC alto) no puede pasar nunca.
4. **«El beneficio bruto crece» excluye a la mayoría de grandes empresas** (H4). 786 de las 1.286 empresas de más de 3.600 M$ no declaran la etiqueta `GrossProfit`, aunque muchas declaran el coste de ventas.
   - **En el filtro:** calculando el beneficio bruto como ingresos menos coste de ventas, las candidatas pasan de 86 a 116. Entran LLY, VRTX, SPGI, MCO, MSCI, UBER, APP, KEYS, TT y VRT.
   - **En el score:** 7 empresas pierden 15 puntos por la misma causa. Corrigiéndolo, FICO y EXEL entran en DEEP.
5. **162 empresas de más de 3.600 M$ no tienen capitalización y quedan fuera del embudo sin aviso** (H5). Entre ellas, META, GOOGL, MA, NKE y REGN.
   - **Causa:** son empresas con varias clases de acciones, y companyfacts no trae el número de acciones por clase. A MA solo le queda un dato de 2010.
   - **Efecto de corregirlo:** con las acciones diluidas medias como respaldo entran 15 candidatas más, META entre ellas.

Además:
- **Bancos y aseguradoras en small:** ninguno de los 217 bancos ni de las 40 aseguradoras puede pasar, por etiquetas sin mapear y un concepto equivocado (H7).
- **Cíclicas en small:** 92 de 146 no tienen ingresos normalizados, por un error de nombre en el código (H8).
- **Deuda convertible:** no se reconoce (H6). NOW, DXCM y HUBS cuentan como si no tuvieran deuda, y DXCM se queda a 0,1 puntos del umbral de DEEP.

**Efecto conjunto, medido.** Aplicando a la vez las correcciones mecánicas (todas salvo las decisiones de método), en una ejecución completa de mid/large:
- las candidatas pasan de 86 a **131** (121 puntuadas);
- la selección para DEEP pasa de 12 a **15** empresas: entran EXEL, FICO y MELI y no sale ninguna.

Las candidatas nuevas se quedan por debajo de 85: META 82,7, ABNB 76,6, MSCI 76,6, MCO 75,3, APP 74,3, VRTX 74,2, TTD 74,0, SPGI 71,3 y LLY 52,5. La deuda convertible (H6) y las decisiones de método no están incluidas. El detalle está en el Anexo C. **El umbral de 85 se fijó en la Fase 0.6 con estos errores dentro**, así que habrá que revisarlo después de corregir.

### Qué hay que decidir

Las decisiones están en la sección 7, agrupadas en seis bloques: datos que se pueden calcular cuando no se declaran, el filtro mid/large, el score, small, distress y el marco de estrategias. Las cinco más importantes:

1. **(D1a) Calcular el beneficio bruto** como ingresos menos coste de ventas cuando no se declara.
2. **(D2a) Qué hacer con la regla del beneficio bruto** cuando la empresa no tiene coste de ventas, como Visa, Mastercard o los bancos.
3. **(D3a) Qué hacer cuando falta un componente del score.** Hoy cuenta como 0 puntos y la empresa sigue con cobertura HIGH.
4. **(D3b) La integridad contable:** da 90 a 71 de 80 empresas y pesa el 10 % del score.
5. **(D3e) Recalibrar el umbral de DEEP** una vez corregidos los datos.

### ¿Se puede definir una estrategia nueva solo con configuración?

**Hoy no.**

- **Lo que sí admite la configuración:** umbrales y combinaciones de reglas, pero solo sobre unas 60 métricas ya calculadas en Python, y con dos motores de reglas distintos.
- **Lo que no admite:**
  - métricas nuevas o con otras ventanas (por ejemplo, un CAGR a 5 años);
  - perfiles de sector propios de la estrategia;
  - un score para una estrategia que no sea mid/large: el score está escrito para mid/large y `run` se detiene después del filtro;
  - decidir qué hacer con los datos que faltan.

Para que tu estrategia small se aplique sin programar hace falta lo siguiente (sección 5):
- un único motor de reglas declarativo;
- un catálogo de métricas con nombre, ventana y cobertura;
- que la estrategia elija su política de score y sus perfiles de sector;
- que el pipeline puntúe cualquier estrategia que tenga política.

### Alcance propuesto para la Fase 0.8

En la sección 8, priorizado.

**Antes de DEEP** (imprescindible):
- una sola extracción de datos, correcta y con control de antigüedad: corrige H1, H2, H3, H6, H9 y H10;
- el beneficio bruto y el beneficio operativo calculados cuando no se declaran, y la capitalización de respaldo con control (H4, H5, H12);
- las decisiones del score (D3);
- recalibrar el umbral de DEEP con datos correctos;
- limpiar las salidas.

**Puede esperar a la Fase 4:** el marco de estrategias completo y las reglas de bancos, aseguradoras y cíclicas de small.

**Se acepta como limitación de la fuente:**
- el gasto por intereses que la empresa no publica;
- las etiquetas propias de cada empresa;
- el universo, que solo existe tal como es hoy.

### Decisiones tomadas (2026-11-21)

- **Aceptadas, entran en la Fase 0.8:**
  - **D1a–D1f**, los datos que no se declaran: beneficio bruto y beneficio operativo calculados, capitalización de respaldo con control, intereses pagados como respaldo, antigüedad máxima de un dato y arrendamientos financieros dentro de la deuda neta;
  - **D5**, distress: la salvedad del auditor sobre continuidad (going concern), la quiebra y la liquidación recientes bloquean, y los avisos falsos se quitan.
- **Pasan a una fase posterior de diseño:** las decisiones de método **D2, D3, D4 y D6**. Hasta entonces se mantienen las reglas actuales:
  - la regla del beneficio bruto sin coste de ventas;
  - los perfiles que llegan al score;
  - un componente sin dato vale 0;
  - la integridad contable, con su peso;
  - el umbral de DEEP en 85;
  - los bancos y las aseguradoras de small;
  - los dos motores de reglas.

---

## 1. Cómo se ha medido

| Parte | Método |
|---|---|
| **Etapas** | Lectura del código que se ejecuta (`pipeline.py`, `metrics.py`, `edgar_provider.py`, `filter_engine.py`, `preliminary_parquet_adapter.py`, `historical_exporter.py`, `fast_metrics.py`, `fast_scoring_engine_v2.py`, extractores), más la traza de empresas concretas con scripts que llaman a la propia librería. |
| **Cobertura en la fuente** | Para cada uno de los 5.749 emisores del universo: localizar su último 10-K en `companyfacts.zip` (filed ≤ corte) y, para 24 familias de variables, ver si el dato del ejercicio está con una etiqueta mapeada, solo con una etiqueta alternativa no mapeada, o no está. |
| **Cobertura extraída** | Métricas del filtro recalculadas para todo el universo (con los conceptos que usa hoy el filtro y con todos), serie anual de las 81 puntuadas y métricas de las small. |
| **Causa de lo que falta** | La clasificación anterior, el filing en una muestra y la traza en el código. |
| **Exactitud** | Estados financieros (páginas R de XBRL) del último 10-K de 22 empresas descargados de la SEC; cada fila lleva la etiqueta XBRL de la empresa y su valor. |
| **Lógica** | Proporción que pasa, falla o no se puede evaluar en cada regla; distribución, peso efectivo y correlaciones de cada componente del score; y el efecto en la selección para DEEP con pruebas de «¿qué pasaría si…?» (la librería real con una pieza cambiada en memoria, sin tocar el repo). |
| **Peticiones a la SEC** | 244, al límite de 5,5 por segundo y con el `SEC_USER_AGENT` del `.env`. |

Límites:
- **El contraste con el 10-K usa la primera columna numérica de cada fila.** Cuando la cifra del año está vacía, puede tomar la del año anterior (le pasó a la deuda de MNST, que se devolvió en 2025), y a veces lee mal la escala de las acciones. Esos casos están revisados a mano y no se cuentan como diferencias.
- **El universo de cada fecha** solo existe para los cortes descargados (desde 2026-09-08).

---

## 2. Las etapas, de punta a punta

### Embudo de hoy (mid/large, 2026-11-21)

| Etapa | Empresas | Qué se pierde |
|---|---|---|
| Universo SEC (Nasdaq, NYSE, CBOE, TXSE) | 5.919 valores | — |
| Fuera los REIT (SIC 6798) | 5.749 emisores | 170 |
| En `companyfacts.zip` | 5.597 | 152 sin ficha |
| Con algún dato antes del corte | 5.300 | 297 |
| Con capitalización calculada | 4.300 | **1.000 sin capitalización** (H5) |
| Capitalización ≥ 3.600 M$ | 1.286 | — |
| Crecimiento (vía A o B) | 170 | A sola 35, B sola 29, las dos 106 |
| Dilución ≤ 2 % | 126 | — |
| Margen FCF ≥ 12 % (la rama B nunca pasa) | **86** | 11 con FCF del 8–12 % que nunca pueden pasar (H3) |
| Puntuadas | 81 | 5 fuera de alcance: SCCO, NEM, MLM, CRVL y ENVA (H17) |
| Cobertura HIGH | 78 | — |
| Score ≥ 85 y HIGH (DEEP) | **12** | ADBE, ANET, DECK, DOCS, FTNT, MNST, MSFT, NVDA, PCTY, QLYS, RMBS, VEEV |

En small: 1.474 empresas entre 300 y 4.400 M$, y 131 candidatas. Por perfil: 93 normales, 14 cíclicas, 24 biotecnológicas, 0 bancos y 0 aseguradoras.

### Qué hace cada etapa

| Etapa | Entra | Decide | En qué se basa | Sale y quién lo usa |
|---|---|---|---|---|
| **1. Universo** (`fetch universe`) | Ficheros de la SEC `company_tickers_exchange` y submissions | Qué valores entran (bolsas de `universe.json`); SIC de cada emisor | Lista de la SEC **de hoy** | `universe_snapshot_<fecha>.json`, `security_master`, `sic_codes.json` → filtro y score |
| **2. Datos de mercado** (`fetch market`) | Universo; Yahoo; acciones de la SEC | Precio de cierre, ADV 20 días, beta frente a SPY, acciones y capitalización | Precio de Yahoo al corte. Las acciones del snapshot no se usan para la capitalización del filtro, que se recalcula | `preliminary_market_data_snapshot_<fecha>.parquet` → filtro (precio, beta, ADV) |
| **3. Extracción para el filtro** (`EdgarProvider.map_company_facts`) | `companyfacts.zip` | Qué etiquetas son cada concepto; hechos anuales (10-K) y trimestrales (todos los formularios) hasta el corte; desdoblamientos | Lista de etiquetas de edgartools (función interna) + lista propia; en anuales gana el último presentado; **sin control de unidad ni de antigüedad** | Caché por empresa → métricas del filtro. **En mid/large solo se extraen los 10 conceptos de las reglas** (H3) |
| **4. Métricas del filtro** (`metrics.calculate_edgar_metrics`) | Hechos trimestrales/anuales, precio | TTM por suma de 4 trimestres reconstruidos; crecimientos, CAGR a 3 años, FCF, deuda neta, runway, ROIC, WACC, métricas sectoriales y normalizadas | Reglas en Python; balance = **suma de todas las etiquetas del concepto en la última fecha de cada una** (H1, H2) | `MetricsTTM` → reglas del filtro; después se **recalculan con todos los conceptos** para las que pasan (H31) |
| **5. Perfiles de sector** (`sectors.json`) | SIC, ingresos TTM | BANK / INSURANCE / BIOTECH / CYCLICAL / normal | Prefijos SIC; biotech con ingresos < 10 M$. El orden está fijo en el código; `rule_order` no se lee | Small: qué juego de reglas aplica. Mid/large: solo «cíclica» (marca) |
| **6. Reglas del filtro** | Métricas | Pasa / falla / sin datos | Mid/large: árbol ALL/ANY en JSON. Small: `rules_v1` con 5 evaluadores en Python | `candidates_stage1`, `candidates_<estr>` → enriquecimiento |
| **7. Ordenación y enriquecimiento** | Supervivientes | Orden (mid/large por capitalización; small por rentabilidades de valoración); campos descriptivos | `screener.py`, `enrichment.py`, `macro.json`, `enrichment.json` | `candidates_enriched_<estr>.parquet` → score. 6 de 24 campos «requeridos» están siempre vacíos (H28) |
| **8. Entrada del score** (`FastInputBuilder` + adaptador) | Candidatas enriquecidas; **vuelve a leer `companyfacts.zip`** | Perfil aplicable (`applicability`); quiebra (distress); identidad; **serie anual propia de 6 años**; paquete de métricas | Segunda extracción, con otra lista de etiquetas (`TAG_PRECEDENCE`) y otra lógica de deuda (H16); integridad contable desde el snapshot documental | `fast_input.parquet` → motor |
| **9. Company Score** (`FastScoringEngineV2`) | Serie anual, paquete de métricas y **la deuda neta del filtro** | 14 componentes en 4 dimensiones, curvas, ponderación por antigüedad | `fast_scoring.json` 3.1.0. Un componente sin dato vale 0 (H22) | `company_scores.*` |
| **10. Cobertura y DEEP** (`pipeline.classify_scored`) | Score y cobertura validada | HIGH ≥ 85 %, LIMITED ≥ 70 %; sin integridad contable no hay HIGH; DEEP = score ≥ 85, HIGH y no extranjera | Política y estrategia | `deep_selected` → `src/deep/fast_reader.py` |
| **11. Informes** | Scores | Markdown por empresa y resumen | Plantillas `.j2` con umbrales y textos escritos a mano (H27) | `reports/` → el usuario |

---

## 3. Los datos

### 3.1 Exactitud: contraste con el 10-K

18 empresas con serie anual; 4 small sin serie, solo la deuda. El detalle está en el Anexo B.

| Variable | Resultado |
|---|---|
| Ingresos, coste de ventas, beneficio bruto, beneficio operativo, flujo de caja operativo, capex, caja, inversiones a corto plazo, activos, impuestos, remuneración en acciones | **Coinciden** en todas las que tienen la etiqueta (≥ 15 empresas por variable) |
| Acciones diluidas | Coinciden; los desdoblamientos se ajustan bien (MNST 2:1 en 2026; CRWD y NOW reexpresadas a la base actual) |
| Deuda de la serie anual | Coincide cuando la etiqueta está mapeada: AAPL (78.114, sin el papel comercial de 1.997), MSFT, NVDA, AMGN, FTNT, KLAC, CRWD, NPO y PCTY. **No ve los convertibles**: NOW 1.491 M$, DXCM 1.240,9 M$ y HUBS 458,2 M$ (H6) |
| Deuda del filtro (la que usa el score) | **Se aparta más de un 10 % del 10-K en 12 de las 14 empresas del Anexo B**: AAPL ×2,0, MSFT ×3,5, NVDA ×8,0, AMGN ×2,0, KMT ×1,6 y DIOD 395 M$ frente a 1,4 M$; FTNT a la mitad (497 frente a 996, le falta la parte corriente). Solo aciertan KLAC y CRWD |
| Gasto por intereses | AAPL, ANET y MNST solo publican «otros ingresos, neto»; CGNX, «ingresos por inversiones»; PCTY, solo intereses pagados. **No viene en la fuente** (H11) |
| Beneficio operativo de KLAC y FCFS | La cuenta de resultados no tiene esa línea (KLAC pasa de los gastos a «otros» y al beneficio antes de impuestos). **No viene**, pero se puede calcular (H12) |
| Amortización de MSFT | Etiqueta propia, `msft:DepreciationAmortizationAndOther` (38.534 M$), que no está en companyfacts; se usa solo `Depreciation` (H10) |

### 3.2 Cobertura

Proporción de empresas cuyo último 10-K trae el dato:
- **con etiqueta mapeada:** se extrae;
- **solo con alternativa:** el dato está, pero con una etiqueta que no se lee;
- **no viene:** no está en companyfacts.

El detalle de todas las variables está en el Anexo A.

| Variable | Universo (3.990 con 10-K) | Supervivientes mid/large (86) | Supervivientes small (131) | Puntuadas (81) |
|---|---|---|---|---|
| Ingresos | 74 / 1 / 26 | 100 / 0 / 0 | 88 / 0 / 12 | 100 / 0 / 0 |
| Beneficio bruto (`GrossProfit`) | 37 / 0 / 64 | 87 / 0 / 13 | 44 / 0 / 56 | 89 / 0 / 11 |
| Coste de ventas | 51 / 2 / 48 | 98 / 0 / 2 | 60 / 2 / 39 | 99 / 0 / 1 |
| Beneficio operativo | 72 / 0 / 28 | 95 / 0 / 5 | 98 / 0 / 2 | 98 / 0 / 2 |
| Gasto por intereses | 64 / 10 / 26 | 67 / 12 / 21 | 64 / 15 / 21 | 69 / 10 / 21 |
| Deuda (cualquier etiqueta) | 56 / 11 / 32 | 67 / 8 / 25 | 57 / 8 / 35 | 66 / 9 / 25 |
| Capex | 71 / 4 / 26 | 95 / 1 / 4 | 93 / 2 / 5 | 95 / 1 / 4 |
| Caja | 81 / 9 / 10 | 99 / 1 / 0 | 95 / 3 / 2 | 99 / 1 / 0 |
| Inversiones a corto plazo | 21 / 3 / 76 | 51 / 5 / 45 | 36 / 2 / 62 | 51 / 5 / 44 |
| I+D | 40 / 2 / 58 | 77 / 6 / 18 | 55 / 4 / 41 | 80 / 6 / 14 |

(% con etiqueta mapeada / solo con alternativa / no viene.)

Sin último 10-K en companyfacts hay 1.759 emisores del universo:

| Motivo | Emisores |
|---|---|
| Extranjeros (20-F / 40-F / 6-K) | 1.059 |
| Solo 10-Q (empresas recién salidas a bolsa) | 249 |
| Sin ningún dato antes del corte | 219 |
| Sin ficha en el zip | 152 |
| Fondos (N-CSR) | 66 |
| Otros | 14 |

### 3.3 Por qué falta cada dato (puntuadas, último ejercicio)

| Variable | Falta en | Causa, con la prueba |
|---|---|---|
| Beneficio bruto | 9 (AMGN, NFLX, BDX, ROL, EXEL, FICO, CORT, GMED, KLAC) | **No viene** como `GrossProfit`. Su última aparición es de 2020–2021 (AMGN 2020-12-31, FICO 2020-09-30). En 8 de las 9 sí viene el coste de ventas (AMGN: ingresos 36.751, coste de ventas 12.037 M$). → **Se puede calcular** (H4) |
| Beneficio operativo | 2 (KLAC, FCFS) | **No viene**: no hay esa línea en el 10-K. KLAC lo dejó de etiquetar en 2015 → se puede calcular (H12) |
| Gasto por intereses | 25 | 17 **no viene** (AAPL, ANET, PLTR, ISRG, NOW, MNST, MELI, GRMN, UI, TWLO, EXEL, PCTY, CGNX, CORT, QLYS, AGX, COCO; comprobado en AAPL, ANET, MNST, PCTY y CGNX). 8 solo traen el neto, `InterestIncomeExpenseNonoperatingNet` (VEEV, HUBB, ZBRA, GMED, ONTO, POWL, DOCS, CSW), que no es gasto → **limitación de la fuente** |
| Deuda | 28 sin deuda en la serie | 20 sin deuda de verdad (ANET, VEEV, CGNX, DECK…). 7 **con etiqueta no mapeada**: NOW, DXCM, CVLT y QTWO (convertibles), GMED (`SeniorNotesCurrent`), y QLYS e ISRG, que son falsos positivos de la búsqueda (H6) |
| Inversiones a corto plazo | 39 | 35 no tienen; 4 **con etiqueta no mapeada** (`DebtSecuritiesAvailableForSaleExcludingAccruedInterestCurrent`: DXCM, QLYS, DOCS; BDX) |
| Capex | 4 | 3 **no viene** (ROP, VEEV, TWLO: otra línea de inversión); RBC usa `PaymentsForCapitalImprovements` (**no mapeada**) |
| Caja | 1 | NVT solo declara `CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents` (**no mapeada**) |
| Remuneración en acciones | 2 | MELI no la publica; CSW usa `EmployeeBenefitsAndShareBasedCompensation` (no mapeada) |
| Activos totales | 1 | SEIC: no hay `Assets` en el último 10-K de companyfacts |
| ARM | todo | Emisor extranjero sin 10-K (6-K); fuera de DEEP por regla |

**Etiquetas alternativas sin mapear más frecuentes en el universo.** Casos en que el concepto no tiene ninguna etiqueta mapeada:

| Concepto | Etiqueta | Empresas |
|---|---|---|
| Caja | `CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents` | 320 |
| Intereses | `InterestIncomeExpenseNonoperatingNet` (neto; no sirve como gasto) | 336 |
| I+D | `ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost` (biotech) | 83 |
| Deuda | `LineOfCredit`, `SubordinatedDebt`, `ConvertibleLongTermNotesPayable`, `OtherBorrowings`, `LongTermLineOfCredit`, `ConvertibleNotesPayableCurrent`, `ConvertibleDebtNoncurrent` | 70, 56, 45, 43, 40, 37, 36 |
| Capex | `PaymentsToAcquireOtherPropertyPlantAndEquipment`, `PaymentsForCapitalImprovements`, `PaymentsToAcquireMachineryAndEquipment` | 45, 33, 22 |
| Inversiones a corto plazo | `DebtSecuritiesAvailableForSaleExcludingAccruedInterestCurrent` | 48 |
| Intangibles | `OtherIntangibleAssetsNet` | 30 |
| Bancos (small, 198 con 10-K) | provisión: `ProvisionForLoanLossesExpensed` 89 y `ProvisionForLoanLeaseAndOtherLosses` 84 (**0 con la etiqueta mapeada**); préstamos: `FinancingReceivableExcludingAccruedInterestAfterAllowanceForCreditLoss` 116 (solo 45 con la mapeada, `NotesReceivableNet`) | — |

### 3.4 Defectos de la extracción

- **H1. El balance del filtro suma etiquetas que se solapan.** `metrics.get_latest_balance_sheet_val` suma todas las etiquetas del concepto en su última fecha si son distintas. Las listas tienen sinónimos y totales:
  - deuda a largo: `LongTermDebt` (total) + `LongTermDebtNoncurrent` + `LongTermDebtAndCapitalLeaseObligations`;
  - deuda a corto: `DebtCurrent` + `LongTermDebtCurrent`;
  - arrendamientos: `FinanceLeaseLiability` + corriente + no corriente;
  - caja: `CashAndCashEquivalentsAtCarryingValue` + `CashCashEquivalentsAndShortTermInvestments` (MSFT: 20.28 + 64.51 = 84.8 mil M$).

  Ejemplos: MSFT, 35.48 + 31.09 de deuda a largo; FIS, 16.86 + 15.13 + 15.13 mil M$. De las 53 puntuadas que tienen deuda en la serie anual, la deuda del filtro difiere más de un 15 % en 38.
- **H2. Nada controla la antigüedad.** Ni el TTM (cuatro trimestres reconstruidos, sean de cuando sean) ni el balance (la última fecha de cada etiqueta, por separado) comprueban que el dato sea reciente. En el universo, con los ingresos al día:

  | Variable | Empresas con la serie de más de 400 días |
  |---|---|
  | Beneficio bruto | 281 |
  | Capex | 266 |
  | I+D | 149 |
  | Beneficio operativo | 94 |
  | Acciones diluidas | 72 |
  | Caja | 160 |
  | Deuda a corto | 802 |
  | Deuda a largo | 537 |
  | Inversiones a corto plazo | 619 |

  Entre las 86 candidatas de mid/large: 11 con beneficio bruto viejo, 5 con capex viejo, 17 con deuda a corto vieja y 21 con inversiones viejas.
- **H3. Extracción recortada en el filtro mid/large.** `get_required_concepts()` solo pide los conceptos que nombran las reglas, y el resto de las métricas se calculan sin datos:
  - el ROIC necesita pasivos corrientes e impuestos → no se calcula para ninguna de las 5.300;
  - la estabilidad del ROIC se calcula sin impuestos y sin restar pasivos corrientes (difiere en 402 empresas);
  - la deuda vale 0 en el filtro.

  Con todos los conceptos entran EXLS y STRL por la rama B.
- **H10. Mapeos que mezclan conceptos distintos:**
  - **Gasto por intereses:** acepta `InterestIncomeExpenseNet`, que es neto y con signo contrario. TDG, NVT, ALSN y BILL lo usan, con −2.008, −75, −92 y −19 M$.
  - **Amortización (D&A):** acepta `Depreciation` o `AmortizationOfIntangibleAssets` solos. 21 de 80 toman solo una parte, entre ellas MSFT, AVGO, AMD, TXN, CRWD y VEEV.
  - **Remuneración en acciones:** incluye una etiqueta que es un precio por acción (`…WeightedAvgGrantDateFairValue`).
  - **Intangibles:** `intangible_assets` incluye `IntangibleAssetsNetIncludingGoodwill`, y el valor tangible del banco resta además el goodwill.
- **H13. Trimestres de 16 semanas o años de 52–53 semanas.** El TTM sale «ambiguo» (AAP, FLO, CNMD, AEHR, ALKT, CHRN y HTZ), y en small eso es un fallo de «historia insuficiente».
- **H14. Tres listas de etiquetas que no coinciden:** edgartools + lista propia (filtro), `TAG_PRECEDENCE` (score) y `BALANCE_SHEET_CONCEPT_PRECEDENCE` (adaptador). 29 conceptos de `TAG_PRECEDENCE` tienen etiquetas que nunca llegan, porque el adaptador solo pasa las que conoce el filtro. Casi todas son IFRS, y además `CostOfServices`.
- **H15. Dependencia de edgartools.**
  - **Cómo se usa:** 114 etiquetas salen de una función interna de edgartools (`_get_builtin_groups_cached`), y si falla se ignora en silencio.
  - **Efecto hoy:** la simulación del fallo da las mismas 86 candidatas, porque la lista propia ya cubre lo esencial.
  - **Riesgo:** que una versión nueva cambie el contenido de los grupos.
  - **Dónde queda el hallazgo 2:** no se ha encontrado otra pieza de lógica que dependa de la versión. pandas solo se usa para leer y escribir ficheros.

---

## 4. La lógica, revisada

### 4.1 Filtro mid/large, regla por regla

Empresas de más de 3.600 M$: 1.286.

| Regla | Sin datos | Pasa | Falla | Evaluación |
|---|---|---|---|---|
| Capitalización ≥ 3.600 M$ | 1.000 (de 5.300) | 1.286 | — | Mide el tamaño, pero falla en las empresas con varias clases de acciones (H5) |
| A: CAGR de ingresos a 3 años ≥ 10 % | 390 | 343 | 553 | Discrimina. El CAGR sale de dos TTM, no de cuentas anuales |
| A: crecimiento TTM ≥ 5 % | 335 | 693 | 258 | Discrimina poco dentro de A (casi lo implica la anterior) |
| B: crecimiento TTM ≥ 15 % y ventana anterior ≥ 10 % | 335 / 299 | 325 / 468 | — | B añade 29 empresas que A no tiene |
| Ingresos por acción CAGR > 0 | 442 | 742 | 102 | Casi no discrimina (102 fallos); sirve de control de dilución |
| **Beneficio bruto CAGR > 0** | **786** | 418 | 82 | **Excluye por falta de dato, no por economía** (H4). Con el dato, falla poco |
| Dilución ≤ 2 % | 262 | 793 | 231 | Discrimina. Se solapa con la dilución del score |
| FCF ≥ 12 % (rama A) | 392 | 431 | 463 | La regla que más decide al final (126 → 86) |
| FCF 8–12 % + ROIC − WACC ≥ 3 pp + estabilidad (rama B) | **1.286** | 0 | 0 | **Nunca se evalúa** (H3) |

**Sentido económico.**
- **Lo que mide bien:** crecimiento, dilución y FCF casan con la descripción de la estrategia («compounder»).
- **Lo que no mide:** retorno sobre el capital, porque la rama B está muerta.
- **Doble filtro de márgenes:** exigir FCF ≥ 12 % deja fuera a empresas de alto ROIC con mucha inversión, que es precisamente lo que la rama B quería admitir.
- **Sectores:** el filtro deja pasar perfiles que el score no puntúa (5 de 86: minería, materiales, seguros y crédito) (H17).

### 4.2 Filtro small, por perfil

Empresas entre 300 y 4.400 M$:

| Perfil | Empresas | Pasan | Qué decide | Evaluación |
|---|---|---|---|---|
| Normal | 970 | 93 | crecimiento TTM ≤ 15 % (493), historia insuficiente (233: 120 extranjeros y 66 sin etiqueta de ingresos, como los fondos de crédito GLAD, PSEC, GAIN o TCPC), deuda neta / EBITDA ≥ 3 (213, con la deuda inflada por H1), dilución > 6 % (174) | La única regla económica es «crecer > 15 %». No mide rentabilidad ni calidad |
| Banco | 217 | **0** | provisión sobre préstamos: **sin datos en las 217** | **No funciona** (H7) |
| Aseguradora | 40 | **0** | ratio combinado: **sin datos en las 40**, porque usa el gasto no financiero de los bancos | **No funciona** (H7) |
| Biotech | 101 | 24 | I+D que baja (49), sin solvencia (44), sin financiación por acción (34), sin crecimiento de I+D (29, por la etiqueta de H9) | Funciona a medias |
| Cíclica | 146 | 14 | sin métricas normalizadas: ingresos normalizados vacíos en 92 por el error de H8 | **No funciona bien**. Además las cíclicas no tienen regla de dilución ni de solvencia (H20) |

**Prueba con el agregador de balance corregido** (una etiqueta por fecha y nada de más de 400 días):
- el estado de solvencia cambia en **369 empresas**;
- pasan 136 en vez de 131;
- entran IA, KTB, MTRN, MYE, PENG, REZI, TRC y UCTT;
- salen ABCL, XNCR y ZYME, que solo cumplían el runway por caja o inversiones de fechas antiguas.

### 4.3 Company Score, componente por componente

81 empresas puntuadas. El «peso» es el peso total en el score. La «moda» es el valor más repetido y el porcentaje de empresas que lo tienen. La «aportación» es la desviación típica del componente multiplicada por su peso: cuánto separa de verdad a unas empresas de otras.

| Componente | Peso | Media | Desv. típ. | Moda | Aportación | Corr. con el score | Evaluación |
|---|---|---|---|---|---|---|---|
| ROIC (curva C) | 7,5 % | 55 | 32 | 100 (8 %) | 2,43 | 0,63 | Discrimina; muy ligado al margen operativo (0,64) |
| Conversión de caja ajustada | 6,0 % | 82 | 20 | 100 (26 %) | 1,21 | **−0,24** | Premia el flujo de caja muy por encima del beneficio operativo (amortizaciones, remuneración en acciones); **va en contra del resto** (H25) |
| Apalancamiento e intereses | 6,0 % | 72 | 34 | 100 (22 %) | 2,01 | 0,43 | **Mal medido** por la deuda del filtro (H1) y los convertibles (H6) |
| Liquidez | 4,5 % | 76 | 22 | 70 (7 %) | 0,98 | 0,05 | No se relaciona con nada; aporta poco |
| Dilución y remuneración en acciones | 6,0 % | 72 | 23 | 84 (2 %) | 1,37 | 0,11 | Discrimina; se solapa con la regla de dilución del filtro |
| Crecimiento de ingresos | 7,5 % | 78 | 24 | 100 (9 %) | 1,80 | 0,42 | Discrimina; muy ligado a la resistencia a caídas (0,82) y a la persistencia (0,76) |
| Tendencia del margen bruto | 6,25 % | 71 | 25 | 100 (12 %) | 1,54 | 0,32 | 0 en 7 empresas por falta de dato (H4) |
| Conversión incremental | 7,5 % | 70 | 25 | 100 (7 %) | 1,84 | 0,46 | 0 en 11 empresas («no fiable»), por diseño |
| Persistencia del crecimiento | 3,75 % | 91 | 14 | 100 (**63 %**) | 0,52 | 0,36 | **Casi constante** (H24) |
| Margen operativo | 10 % | 69 | 28 | 0 (10 %) | 2,82 | 0,52 | El que más separa; ligado a su estabilidad (0,82) |
| Margen bruto | 8,75 % | 78 | 19 | 100 (18 %) | 1,69 | 0,07 | 0 en 7 empresas por falta de dato (H4) |
| Estabilidad del margen operativo | 6,25 % | 68 | 30 | 0 (8 %) | 1,89 | 0,43 | Doble conteo con el margen operativo (0,82) |
| **Integridad contable** | **10 %** | 86 | 13 | 90 (**89 %**) | 1,26 | 0,36 | **Casi constante**: 71 en 90, 4 en 70, 5 en 40 (H23) |
| Resistencia a caídas de ingresos | 10 % | 90 | 21 | 100 (**62 %**) | 2,09 | 0,44 | Casi constante en las que crecen; duplica crecimiento y persistencia (H24) |

**Lectura.**
- **Pesos casi constantes:** el 23,75 % del peso (integridad, caídas y persistencia) es casi igual para todas, así que el score se decide en el 76 % restante.
- **Dobles conteos:** crecimiento, persistencia y caídas son casi la misma medida (correlaciones de 0,69 a 0,82). Margen operativo y estabilidad, también (0,82).
- **Lo que ya exige el filtro:** el filtro ya pide crecimiento y FCF, y el score los vuelve a premiar entre empresas que ya los cumplen.
- **La integridad contable:** con un «limpio» que vale 90 y no 100, resta 1 punto a todas. Que sea un umbral absoluto de 85 compensa en parte este diseño, pero no se ha medido.

**Integridad contable, en detalle.** La detección es fiel: las banderas de la portada coinciden con el filing en las cinco empresas comprobadas. Pero tiene cuatro problemas:
- penaliza un **NT 11-K**, que es el aviso de retraso del informe del plan de pensiones de los empleados y no de las cuentas de la empresa (NPO, 70);
- un retraso de presentación de hace hasta 5 años resta 20 puntos (ADSK 2024, BILL 2023);
- «reexpresión» incluye cualquier 10-K que marque la casilla de análisis de recuperación (CRWD, HUBS, GEN, FIS), sin distinguir si la corrección es importante;
- una empresa extranjera no puede tener este dato, y sin él no llega a cobertura HIGH (ARM).

### 4.4 Cobertura y selección para DEEP

- **H22. Un componente sin dato vale 0 y la cobertura sigue siendo HIGH.**
  - **Qué pasa:** a partir del 85 % de peso validado, una empresa puede perder hasta 15 puntos por no publicar un dato y seguir siendo HIGH.
  - **A quién afecta:** 27 de 81 empresas tienen al menos un componente a 0 por falta de dato. KLAC (36,4) y FCFS (59,8) pierden 7 y 5 componentes por no presentar el beneficio operativo.
  - **Contradicción:** la cobertura dice «hay datos suficientes», pero el score castiga como si la empresa fuera mala.
- **El umbral de 85** se calibró en la 0.6 con la deuda inflada y con el margen bruto a 0. Con las dos correcciones, el número de empresas con 85 o más pasa de 12 a 15 sobre las mismas 86 candidatas.
- **Empresas cerca del umbral (80–85):** AAPL 82,6, ADSK 81,7, APH 82,1, AVGO 82,5, AWI 82,2, CBOE 84,3, DXCM 84,9, GRMN 82,3, ISRG 83,8, LRCX 83,6, MELI 84,4, PLTR 80,3, POWL 80,1, SEIC 81,7 y UI 83,2. Son 15 empresas en 5 puntos, así que pequeños errores de datos deciden la entrada en DEEP.

### 4.5 Distress (hallazgo 11)

No bloquea a ninguna de las 86. Sus avisos son falsos positivos:

| Aviso | Empresas | Por qué es falso |
|---|---|---|
| «Chapter 11» | AMD y FSS | Sale de un dato XBRL de 2021 o 2012 (`LiabilitiesSubjectToCompromise` o similar); ninguna de las dos ha estado en Chapter 11. Se marca «superado» |
| Aceleración de obligaciones (8-K Item 2.04) | LRCX (2016), ADSK (2020) y HQY (2021) | Se marca **ACTIVO** con años de antigüedad, cuando el Item 2.04 se presenta también por amortizaciones anticipadas o conversiones, no solo por impago (no comprobado en estos tres) |
| Patrimonio negativo | TDG, FICO y TENB | Sale de recompras de acciones, no de dificultades: es un aviso de quiebra para empresas sanas |

No se ha comprobado con ninguna empresa en quiebra de verdad, porque el filtro las deja fuera antes. Un «sin distress» de FAST sigue sin ser evidencia.

### 4.6 Contradicciones internas

| # | Contradicción |
|---|---|
| H16 | **Dos extracciones y dos juegos de métricas.** El filtro (trimestral, `metrics.py`) y el score (anual, `historical_exporter.py` + `fast_metrics.py`) leen companyfacts por separado, con distintas listas de etiquetas y distintas definiciones de ROIC, deuda, crecimiento y márgenes. Del filtro, el score solo toma la deuda neta, que es la peor medida |
| H31 | Las métricas que deciden el filtro (con 10 conceptos) no son las que se guardan (recalculadas con todos). La salida enseña un ROIC y un diferencial que no se usaron |
| H17 | El filtro mid/large admite perfiles que el score declara fuera de alcance. Las reglas de aplicabilidad (`applicability` en la política) y los perfiles de sector (`sectors.json`) definen los mismos sectores con rangos SIC distintos (biotech: `2834–2836` y < 10 M$ en los dos, comercial ≥ 100 M$ solo en el score) |
| H18 | Tres costes de capital: filtro 4,0 % + 5,0 % con la beta de Yahoo (hoy sin efecto, por H3), enriquecimiento 4,5 % + 4,42 % y referencia del ROIC en el score 8,5 %. Se decide con DEEP |
| H19 | Configuración que no hace nada: `sorting_rules` (la ordenación está escrita en el código), `missing_data_policy` (solo admite un valor), `required_preliminary_fields` y `required_enrichment_fields` (nadie los lee), `rule_order` de `sectors.json` (el orden está fijo en el código), `metric_gates` en mid/large (informativo) |
| H20 | Small: las cíclicas no tienen reglas de dilución ni de solvencia; la sección `CYCLICAL` pide un concepto que no existe (`revenues`) |

### 4.7 Sesgos

- **Supervivencia.** La SEC solo publica el universo de hoy. Entre el 2026-09-08 y el 2026-11-21 desaparecieron 81 emisores (CIK) y entraron 113. Cualquier análisis anterior a 2026-09-08 (como el panel de estabilidad de la 0.6, desde 2023) mira solo a las que siguen vivas: a ese ritmo, alrededor del 1,4 % por trimestre, faltarían entre el 15 % y el 20 % de las empresas de 2023.
- **Point-in-time.** Las fechas de presentación se respetan; las correcciones posteriores de la SEC apenas cambian el pasado (LFUS, EXLS +0,1). Pero lo que se guarda de un dato es su **última** versión antes del corte, no la primera. Es lo correcto para valorar y no lo es para reproducir lo que se sabía entonces; está bien así, pero conviene saberlo.
- **Tamaño.** Las empresas con varias clases de acciones (las de fundador: META, GOOGL, NKE…) quedan fuera, y eso sesga el universo contra ellas (H5).
- **Declaración en XBRL.** Las empresas que no publican el beneficio bruto ni el beneficio operativo (servicios, farmacéuticas, semiconductores como KLAC) quedan sistemáticamente penalizadas (H4, H12).

### 4.8 Salidas y documentación

- **H27. Etiquetas antiguas en `company_scores.json`:** `SHADOW` (162), `PROVISIONAL` (324), `NOT_AUTHORIZED` (81) y `SHADOW_WEIGHT_SET` (81).
  - **Plantillas:** llevan escritos el «85 %» y el «70 % - 85 %», y frases como «Requiere revisión analítica en Shadow» o «compuerta de activación».
  - **Registro:** dice «Enriqueciendo TOP 50» (enriquece las 86), «Evaluación Final (Market Cap)» y «Descargando datos de mercado» en modo offline.
- **H28. Campos del enriquecimiento siempre vacíos:** `yf_forward_pe`, los dos de consenso, los dos de precio objetivo de analistas y el runway. Están declarados como «requeridos» y nadie los usa. El arquetipo no distingue sectores, y la rama de emisores extranjeros del adaptador nunca se activa (ya conocidos).
- **H29. Restos locales fuera de git**, que no afectan:
  - `__pycache__` de paquetes borrados (`src/engine`, `src/stage1`, `src/integrity`, `src/orchestration`);
  - las carpetas `legacy/`, `scripts/`, `outputs/` (309 MB) y `scratch/` en la raíz;
  - `data/experimental` y `data/staging` (98 MB).
- **Documentación.** El README coincide con lo que se ejecuta. `PROJECT_MEMORY` dice «ROIC validado», cierto en el score, pero el filtro no lo calcula (H3).

---

## 5. Preparado para una estrategia nueva

### 5.1 Qué se puede expresar hoy solo con configuración

| Pieza | Mid/large (árbol declarativo) | Small (`rules_v1`) |
|---|---|---|
| Universo | Bolsas (global, `universe.json`), SIC excluidos, capitalización mínima | Igual, más una capitalización máxima |
| Reglas | ALL / ANY / NOT y operadores `GT, GTE, LT, LTE, EQ, NEQ` sobre **cualquier campo de `MetricsTTM`** (unos 60) | Lista por perfil (normal, banco, aseguradora, biotech, cíclica) sobre los mismos campos, más 5 evaluadores con nombre escritos en Python |
| Umbrales | Sí | Sí (`metric_gates`, `evaluator_params`) |
| Perfiles de sector | Global (`sectors.json`), igual para todas | Igual |
| Score | `fast_scoring.json`: pesos, curvas, ventanas y ponderación por antigüedad | **No existe** |
| Selección para DEEP | Score mínimo, niveles de cobertura y emisores extranjeros | No existe |

### 5.2 Qué está atado al código o a mid/large

- **Las métricas.** Cada métrica es código en `metrics.py` (filtro) o `fast_metrics.py` (score). Están fijas las ventanas (TTM, CAGR a 3 años, ventana del trimestre anterior), las definiciones (ROIC, deuda neta, FCF) y cómo se trata lo que falta. Una métrica nueva, como el margen bruto a 5 años, el FCF por acción a 5 años, el ROIC incremental o el EV/EBIT, exige programar.
- **Los motores de reglas.** Hay dos, con semánticas distintas ante la falta de datos. El árbol distingue «sin datos» de «falla»; `rules_v1` lo trata todo como fallo. Además, el segundo depende de evaluadores en Python.
- **El score.**
  - Solo mid/large: `pipeline.run` se detiene después del filtro si la estrategia no es mid/large.
  - El adaptador marca la estrategia como `MID_LARGE_CAP_V1`.
  - La política es única y la estrategia no la elige.
  - Las reglas de aplicabilidad excluyen bancos, aseguradoras, biotech y materias primas para todas.
  - Los 14 componentes están programados.
- **Los perfiles.** Son globales, en un orden fijo en el código. Una estrategia no puede tener los suyos ni cambiar el orden.
- **Lo que falta y la ordenación.** `missing_data_policy` y `sorting_rules` se validan pero no se aplican.

### 5.3 Qué haría falta para aplicar una estrategia propia sin programar

1. **Un catálogo de métricas** con nombre, fórmula, ventana, unidad y qué hacer si falta. Sale de **una sola extracción** correcta (corregir H1, H2, H3 y H16), y tiene que ser la misma para el filtro y para el score. Las ventanas se eligen en la configuración: 1, 3 o 5 años, o TTM.
2. **Un solo motor de reglas**, el árbol declarativo, con los perfiles de sector como ramas (por ejemplo, «si banco, entonces…»). `rules_v1` y sus evaluadores en Python se borran, y sus reglas se reescriben como árbol.
3. **Que la estrategia elija** su política de score, sus perfiles y lo que se puntúa o no (aplicabilidad).
4. **Que el pipeline puntúe** cualquier estrategia que tenga política. El motor del score toma de la política qué componentes usa y qué métrica alimenta cada uno.
5. **Que la cobertura** de cada métrica se mida y se guarde en cada ejecución, para que la estrategia decida si falta, no aplica o falla.

Los puntos 1 y la parte de corrección son de la 0.8. El resto (2 a 5) puede ir en la 0.8 si quieres aplicar tu estrategia nada más terminar FAST, o en la Fase 4 (decisión D6).

### 5.4 Las preguntas que tu estrategia small debe responder

| # | Pregunta | Variables disponibles y cobertura real en small caps |
|---|---|---|
| 1 | **Universo:** ¿rango de capitalización? ¿bolsas? ¿se admiten extranjeros (20-F), REIT, fondos de crédito, recién salidas a bolsa? | 1.474 empresas entre 300 y 4.400 M$; de ellas, 1.201 con 10-K. Extranjeras y recién salidas no tienen datos trimestrales comparables |
| 2 | **Sectores:** ¿se excluyen bancos, aseguradoras, biotech sin ingresos o cíclicas, o tienen reglas propias? | Hoy los bancos (217) y las aseguradoras (40) no son evaluables (H7). Biotech: 101; cíclicas: 146 |
| 3 | **Crecimiento:** ¿qué medida (TTM, CAGR a 3 años, por acción)? ¿qué umbral? ¿qué hacer con las que no tienen historia? | Crecimiento TTM 78 %, CAGR a 3 años 70 %, ingresos por acción a 3 años 63 % (domésticas del rango) |
| 4 | **Calidad del negocio:** ¿margen bruto, margen operativo, ROIC? ¿niveles o tendencia? | Beneficio bruto TTM **47 %** (sube si se calcula: el coste de ventas viene en el 51 % frente al 38 % de `GrossProfit`), beneficio operativo 75 %, ROIC 66 % |
| 5 | **Caja:** ¿FCF positivo? ¿margen FCF? ¿runway mínimo para las que queman caja? | FCF TTM 90 %, margen FCF 74 %, FCF por acción a 3 años 46 %, runway 23 % (solo se calcula si quema caja) |
| 6 | **Balance:** ¿deuda neta / EBITDA máxima? ¿cómo tratar las que no tienen deuda declarada? | Deuda con etiqueta en el 63 % (más el 12 % con etiqueta no mapeada); deuda neta / EBITDA 50 %. **Hoy está inflada** (H1) |
| 7 | **Dilución:** ¿máximo anual? ¿excepción para biotech que se financia? | Dilución TTM 94 % |
| 8 | **Remuneración en acciones y I+D:** ¿límites? | Remuneración en acciones 91 %, I+D 37 % (en biotech sube con la etiqueta de H9) |
| 9 | **Asimetría / valoración:** ¿qué rentabilidades (FCF, EBITDA, beneficio bruto, ventas ajustadas por crecimiento) y con qué pesos? ¿una puntuación o solo una ordenación? | Hoy ordena con 4 rentabilidades por cohorte (EBITDA positivo o no); usa la deuda neta inflada |
| 10 | **Liquidez:** ¿volumen mínimo diario? | ADV a 20 días en el 100 %; hoy solo se guarda como aviso (< 2 M$) |
| 11 | **Score:** ¿qué componentes, qué pesos, qué curvas? ¿qué hacer si falta un dato (D3a)? | Las del score mid/large, con la cobertura de las preguntas 3 a 8 |
| 12 | **Paso a DEEP:** ¿umbral? ¿cobertura mínima? | — |

El detalle de la cobertura está en el Anexo A.3.

---

## 6. Lista única de hallazgos

Gravedad:
- **Crítica:** cambia quién pasa o el score de muchas empresas.
- **Alta:** afecta a un grupo concreto o a una decisión de DEEP.
- **Media:** afecta a pocas empresas o a la calidad.
- **Baja:** orden y salidas.

Tipo: error · decisión del usuario · falta por implementar · limitación de la fuente.

| # | Gravedad | Tipo | Hallazgo | Evidencia | Propuesta |
|---|---|---|---|---|---|
| H1 | Crítica | Error | El balance del filtro suma etiquetas que se solapan; la deuda neta del score sale de ahí | AAPL 157.684 frente a 80.111 M$; MSFT 141.935 frente a 40.294; NVDA 67.732 frente a 8.468; 38 de 53 puntuadas con deuda difieren más de un 15 %; en small cambia la solvencia de 369 empresas | Una etiqueta por fecha según precedencia, con la lógica de deuda de la serie anual (sin dobles conteos); deuda neta = deuda − caja − inversiones a corto plazo |
| H2 | Crítica | Error | Sin control de antigüedad en el TTM ni en el balance | 11 de 86 candidatas con beneficio bruto de 2019–2021; ONTO deuda de 2013; universo: 281 (beneficio bruto), 266 (capex), 802 (deuda a corto)… | Descartar el dato si su fecha no es la del último trimestre (o año) de la empresa |
| H3 | Crítica | Error | El filtro mid/large solo extrae los conceptos de las reglas: ROIC sin calcular y rama B muerta | ROIC vacío en 5.300 de 5.300; 11 empresas en la franja del 8–12 % de FCF; con todos los conceptos entran EXLS y STRL | Extraer siempre todos los conceptos (la caché lo hace barato) |
| H4 | Crítica | Error + decisión | La regla y los componentes del beneficio bruto dependen de que exista la etiqueta `GrossProfit` | 786 de 1.286 sin dato; con el cálculo, +30 candidatas; en el score, 7 empresas −15 puntos y FICO y EXEL entran en DEEP | Calcularlo como ingresos − coste de ventas (D1a); decidir qué hacer sin coste de ventas (D2a) |
| H5 | Crítica | Limitación + falta implementar | Sin capitalización en multi-clase y con acciones viejas | 1.000 sin capitalización, 162 de más de 3.600 M$ (META, GOOGL, MA, NKE, REGN…); con el respaldo, +15 candidatas; RPAY da 318.000 M$ (inverosímil) | Respaldo con acciones diluidas medias del último trimestre, con control de plausibilidad y aviso (D1c) |
| H6 | Alta | Etiqueta no mapeada | Deuda convertible y bonos no reconocidos | NOW 1.491, DXCM 1.240,9, HUBS 458,2 M$; DXCM 84,9 con apalancamiento 99,9 | Añadir `ConvertibleLongTermNotesPayable`, `ConvertibleNotesPayableCurrent`, `ConvertibleDebtNoncurrent/Current`, `SeniorNotes*`, `LineOfCredit`, `CommercialPaper` |
| H7 | Alta | Error | Small: bancos y aseguradoras nunca evaluables | Bancos 0 de 198 con la provisión mapeada; préstamos con `FinancingReceivable…`; aseguradoras usan el gasto no financiero de los bancos | Mapear las etiquetas y corregir el concepto, o excluir esos perfiles hasta tu estrategia (D4a) |
| H8 | Alta | Error | Small: los ingresos normalizados leen la clave `revenues` (el nombre de una etiqueta) | Vacíos en 92 de 146 cíclicas; solo funcionan las 39 que usan la etiqueta `Revenues` | Leer el concepto `revenue` |
| H9 | Media | Etiqueta no mapeada | I+D (`…ExcludingAcquiredInProcessCost`, 83), capex (`…OtherPropertyPlantAndEquipment` 45, `PaymentsForCapitalImprovements` 33), caja (`…RestrictedCash…` 320), intangibles (`OtherIntangibleAssetsNet` 30), inversiones a corto plazo (`DebtSecuritiesAvailableForSale…Current` 48), remuneración en acciones (CSW) | Anexo A | Revisar y añadir, una por una |
| H10 | Media | Error | Mapeos que mezclan conceptos: intereses netos como gasto; amortización parcial; precio por acción como remuneración en acciones; intangibles con goodwill | TDG, NVT, ALSN y BILL con intereses negativos; 21 de 80 con amortización parcial | Quitar esas etiquetas de sus listas |
| H11 | Media | Limitación | Gasto por intereses no publicado | 17 de 81 puntuadas (comprobado en 5 filings); 8 solo el neto | Aceptar; o usar los intereses pagados como respaldo (61 de 81 los tienen) (D1d) |
| H12 | Media | Limitación, derivable | Beneficio operativo no presentado | KLAC (desde 2015) y FCFS; pierden 7 y 5 componentes | Calcularlo como ingresos − costes y gastos de explotación (D1b) |
| H13 | Media | Lógica de periodos | Trimestres de 16 semanas / años de 52–53 semanas: TTM «ambiguo» | AAP, FLO, CNMD, AEHR, ALKT, CHRN, HTZ | Ampliar la tolerancia del TTM a 52–53 semanas |
| H14 | Baja | Error | Tres listas de etiquetas; entradas de `TAG_PRECEDENCE` que nunca llegan | 29 conceptos afectados | Una sola lista en `config/` |
| H15 | Media | Falta implementar | Dependencia de una función interna de edgartools que falla en silencio (hallazgo 2) | 114 etiquetas; simulación sin efecto hoy | Lista de etiquetas propia, versionada en `config/`; quitar la dependencia |
| H16 | Crítica | Error de diseño | Dos extracciones y dos definiciones de cada métrica (filtro y score) | Filtro y score difieren en deuda, ROIC y crecimiento; el score toma del filtro la deuda neta | Una sola extracción y un solo cálculo por métrica, que usen las dos etapas |
| H17 | Media | Decisión | El filtro admite perfiles que el score no puntúa; dos definiciones de sector | SCCO, NEM, MLM, CRVL y ENVA | Excluirlos en el filtro con la misma definición (D2c) |
| H18 | Media | Decisión (DEEP) | Tres costes de capital | `macro.json` y la política | Unificar con DEEP (fuera de alcance) |
| H19 | Baja | Error | Configuración que no hace nada | `sorting_rules`, `missing_data_policy`, `required_*_fields`, `rule_order` | Aplicarla o borrarla |
| H20 | Media | Decisión | Small: cíclicas sin dilución ni solvencia; normal = solo crecer > 15 % | `small_cap.json` | Lo decide tu estrategia (Fase 4) |
| H21 | Baja | Decisión | Small: los extranjeros fallan como «historia insuficiente» en vez de excluirse | Unos 120 en el rango | Excluir con motivo explícito, como en mid/large |
| H22 | Alta | Decisión | Componente sin dato = 0 puntos, y la cobertura sigue HIGH | 27 de 81 con algún componente a 0; KLAC 36,4 | Ver D3a |
| H23 | Alta | Decisión + error | Integridad contable casi constante (90) con el 10 % de peso; penaliza el NT 11-K | 71 de 80 en 90; NPO 70 por un NT 11-K | Ver D3b; quitar el NT 11-K |
| H24 | Media | Decisión | Componentes casi constantes y dobles conteos | 23,75 % del peso casi constante; correlaciones de 0,69 a 0,82 | Ver D3c |
| H25 | Media | Decisión | La conversión de caja ajustada va contra el resto del score | Correlación −0,24; 26 % en 100 | Ver D3d |
| H26 | Media | Error | Distress: falsos positivos y sin validar | AMD, FSS, LRCX, ADSK, HQY, TDG, FICO y TENB | Ver D5 |
| H27 | Baja | Error | Etiquetas antiguas y umbrales escritos en plantillas y registros | `SHADOW`, `PROVISIONAL`, `NOT_AUTHORIZED`, «TOP 50» | Limpiar; umbrales leídos de la configuración |
| H28 | Baja | Error | Campos de enriquecimiento siempre vacíos y declarados como requeridos; arquetipo sin sector; rama muerta de extranjeros | 6 de 24 campos | Borrar |
| H29 | Baja | Orden | Restos locales fuera de git (`__pycache__` de paquetes borrados, `legacy/`, `outputs/` 309 MB…) | — | Borrar con tu permiso |
| H30 | Media | Limitación | Supervivencia: el universo solo existe tal como es hoy | 81 CIK salen en 2,5 meses | Aceptar; guardar el universo de cada ejecución (ya se hace desde el 2026-09-08) |
| H31 | Baja | Error | Las métricas guardadas del filtro no son las que decidieron | ROIC visible en la salida pero no usado | Se resuelve con H3 y H16 |

---

## 7. Decisiones para ti

Cada decisión lleva mi recomendación primero y después las alternativas.

### D1. Datos que no se declaran

| | Decisión | Recomendación | Alternativas |
|---|---|---|---|
| D1a | Beneficio bruto cuando no hay `GrossProfit` | **Calcularlo como ingresos − coste de ventas**, del mismo periodo y la misma unidad. Es la definición contable y ya lo hacen 808 empresas en la prueba | Dejarlo vacío (hoy excluye a 786 grandes y castiga 15 puntos) |
| D1b | Beneficio operativo cuando no hay línea | **Calcularlo** como ingresos − coste de ventas − gastos de explotación (I+D, comerciales y de administración, u `OperatingCostsAndExpenses`), solo si las partidas cuadran con el beneficio antes de impuestos menos «otros» | Dejarlo vacío (KLAC y FCFS) |
| D1c | Capitalización sin acciones vigentes | **Respaldo con las acciones diluidas medias del último trimestre**, como mucho de hace 9 meses, si el resultado es coherente con la cifra anual (±30 %), y con aviso en la salida | Excluir (hoy); usar las acciones de Yahoo (no son point-in-time) |
| D1d | Gasto por intereses no publicado | **Usar los intereses pagados del flujo de caja como respaldo**, con aviso; si no hay, que se mida solo la deuda neta (como hoy) | Solo deuda neta |
| D1e | Antigüedad máxima de un dato | **Un dato de balance o un TTM solo vale si su fecha es la del último periodo de la empresa** (tolerancia de un trimestre). Si no, se trata como que falta | Un límite fijo en días desde el corte |
| D1f | Arrendamientos financieros en la deuda neta | **Incluirlos.** Es deuda: MSFT declara 70.97 mil M$ (`FinanceLeaseLiability`), que la deuda de la serie anual (40.294 M$) no suma | Excluirlos (como la serie anual hoy) |

### D2. Filtro mid/large

| | Decisión | Recomendación | Alternativas |
|---|---|---|---|
| D2a | «Beneficio bruto crece» cuando no se puede calcular (sin coste de ventas: V, MA, aseguradoras) | **No aplicable**: decide el resto de la vía de crecimiento. En la prueba añade 32 candidatas, pero unas 20 son financieras que el score excluye; ver D2c | Excluir (hoy) |
| D2b | Rama B (FCF del 8–12 % con ROIC) | **Mantenerla y hacerla funcionar** (H3); hoy solo añade EXLS y STRL | Quitarla |
| D2c | Perfiles que el score no puntúa (bancos, aseguradoras, minería, materias primas) | **Excluirlos ya en el filtro**, con la definición de sector única de la política y el motivo en la salida | Dejarlos pasar (hoy: 5 de 86 llegan al score para nada) |

### D3. Company Score

| | Decisión | Recomendación | Alternativas |
|---|---|---|---|
| D3a | Componente sin dato | **Repartir su peso entre los componentes de su dimensión** (como hace ya la sensibilidad, con tope de 1,5×), y que la cobertura HIGH exija un mínimo por dimensión. Sin dato no es lo mismo que malo | Mantener el 0 (castigo); poner un valor neutro (50) |
| D3b | Integridad contable | **Sacarla de los pesos y convertirla en una penalización**: limpio = 0; retraso −5; debilidad material −10; reexpresión −15; salvedad o going concern bloquea DEEP. Quitar el NT 11-K y limitar los retrasos a 3 años | Mantener el 10 % con «limpio = 100»; mantenerla como está |
| D3c | Componentes casi constantes y dobles conteos | **Bajar el peso de la persistencia del crecimiento y de la resistencia a caídas** (o fundirlas en una), y **fundir el margen operativo con su estabilidad** | Mantener los pesos (aceptados en la 0.6) |
| D3d | Conversión de caja ajustada | **Revisarla con la amortización y la remuneración en acciones explícitas** (flujo de caja − remuneración en acciones frente a beneficio operativo + amortización), porque hoy premia lo que el resto castiga | Mantenerla |
| D3e | Umbral de DEEP | **Recalibrarlo después de las correcciones**, con la comparación antes/después, igual que en la 0.6 | Mantener 85 |

### D4. Small

| | Decisión | Recomendación | Alternativas |
|---|---|---|---|
| D4a | Bancos y aseguradoras | **Excluirlos explícitamente** hasta que tu estrategia small diga cómo tratarlos; corregir sus etiquetas solo si los incluye | Arreglar ahora las etiquetas y el ratio combinado |
| D4b | Cíclicas y biotech | **Arreglar solo los errores** (H8, H9) y dejar las reglas a tu estrategia | Rediseñarlas ya |

### D5. Distress

**Recomendación:** quedarse con lo que bloquea de verdad, con fecha reciente (máximo 18 meses):
- 8-K Item 1.03 (quiebra);
- salvedad del auditor sobre continuidad (going concern);
- liquidación.

Tiene que haber un test con un caso real. Los avisos (patrimonio negativo, Item 2.04, etiquetas XBRL de compromiso) se quitan.

**Alternativa:** mantenerlo como está, sabiendo que no es evidencia.

### D6. Marco de estrategias

**Recomendación:** hacer en la 0.8 la base, porque sin ella la 0.8 tendría que corregir las métricas dos veces:
- el catálogo único de métricas;
- una sola extracción;
- el motor declarativo único, con `rules_v1` traducido;
- la estrategia que elige su política.

El score genérico por estrategia puede esperar a la Fase 4, cuando exista tu estrategia.

**Alternativa:** todo el marco en la Fase 4.

---

## 8. Alcance propuesto para la Fase 0.8

### Alcance aprobado (2026-11-21)

Errores de datos y de cálculo, más D1 y D5. Las decisiones de método (D2, D3, D4 y D6) quedan para la fase de diseño.

1. **Una sola extracción y un solo cálculo de cada métrica** (H1, H2, H3, H14, H15, H16, H31), con la deuda de la serie anual más convertibles y arrendamientos (H6, D1f), y el control de antigüedad (D1e).
2. **Etiquetas y mapeos** (H6, H9, H10).
3. **Datos calculados** (D1a–D1d) y la tolerancia de 52–53 semanas (H13).
4. **Distress (D5):** bloquean la quiebra (8-K Item 1.03), la salvedad del auditor sobre continuidad y la liquidación, con un máximo de 18 meses de antigüedad. Se quitan los avisos de patrimonio negativo, del Item 2.04 y de las etiquetas XBRL de compromiso. Tiene que haber un test con un caso real.
5. **Errores que no cambian el método** (H8, H19, H27, H28 y, con tu permiso, H29).
6. **Comparación antes/después** con la salida de hoy y ejecución completa online y offline, como exige `AGENTS.md`.

Tres consecuencias que conviene tener presentes:
- **La rama B vuelve a funcionar.** Al corregir H3 (extraer todos los conceptos), el filtro aplica la rama B tal como está configurada. Hoy entrarían EXLS y STRL. Es un error del código, no un cambio de método.
- **Cambia la selección para DEEP aunque el umbral siga en 85.** La prueba con las correcciones de datos da 15 empresas en lugar de 12 (entran EXEL, FICO y MELI). La recalibración del umbral (D3e) se hará en la fase de diseño.
- **Dos correcciones de error dentro de decisiones aplazadas.** Quitar la penalización por NT 11-K (H23) y excluir a los extranjeros de small con motivo explícito (H21) son errores, pero forman parte de D3b y D4. Las dejo en la fase de diseño, salvo que prefieras corregirlas ya.

### Propuesta original (referencia)

#### Antes de DEEP (imprescindible)

1. **Una sola extracción y un solo cálculo de cada métrica** (H1, H2, H3, H14, H16, H31):
   - una lista de etiquetas propia en `config/`, sin edgartools (H15);
   - una etiqueta por fecha según precedencia;
   - control de antigüedad (D1e);
   - todos los conceptos siempre;
   - la deuda con la lógica de la serie anual, más convertibles y arrendamientos (H6, D1f).

   La usan el filtro y el score.
2. **Etiquetas y mapeos** (H6, H9, H10), con la lista del Anexo A, comprobando cada una con un caso.
3. **Datos que se pueden calcular** (D1a–D1d) y la tolerancia de 52–53 semanas (H13).
4. **Filtro mid/large** (D2a–D2c), con una definición de sector única (H17).
5. **Score** (D3a–D3d) y **distress** (D5).
6. **Errores de small que impiden evaluar** (H8, H21) y la decisión D4a.
7. **Salidas limpias** (H19, H27, H28) y restos locales (H29, con tu permiso).
8. **Recalibración del umbral de DEEP** (D3e), con comparación antes/después y la ejecución completa online y offline, como exige `AGENTS.md`.

Criterio de cierre: el contraste con el 10-K de este diagnóstico (Anexo B) repetido como test, con deuda incluida, y todas las diferencias con la salida de hoy explicadas.

#### Puede esperar (Fase 4, con tu estrategia small)

- Score por estrategia y política elegida por la estrategia (D6, la parte genérica).
- Reglas de bancos, aseguradoras, cíclicas y biotech (H7, H20).
- Costes de capital (H18), con DEEP.

#### Se acepta como limitación de la fuente

- Gasto por intereses no publicado (H11), con el respaldo de D1d.
- Etiquetas propias de la empresa, que no están en companyfacts (por ejemplo, la amortización de MSFT).
- Datos por clase de acción (H5), con el respaldo de D1c.
- Universo solo de hoy (H30).
- Extranjeros sin 10-Q.

---

## Anexo A. Cobertura por variable

### A.1 En la fuente (último 10-K en companyfacts, % de empresas)

Cada celda: % con etiqueta mapeada / solo con alternativa sin mapear / no viene.

| Familia | Universo (3.990) | Mid/large (86) | Small (131) | Puntuadas (81) |
|---|---|---|---|---|
| Ingresos | 73.8 / 0.6 / 25.7 | 100 / 0 / 0 | 87.6 / 0 / 12.4 | 100 / 0 / 0 |
| Coste de ventas | 50.8 / 1.5 / 47.7 | 97.6 / 0 / 2.4 | 59.7 / 1.6 / 38.8 | 98.8 / 0 / 1.2 |
| Beneficio bruto | 36.5 / 0 / 63.5 | 87.1 / 0 / 12.9 | 44.2 / 0 / 55.8 | 88.8 / 0 / 11.2 |
| Beneficio operativo | 72.4 / 0 / 27.6 | 95.3 / 0 / 4.7 | 98.4 / 0 / 1.6 | 97.5 / 0 / 2.5 |
| Beneficio neto | 90.2 / 0.1 / 9.7 | 100 / 0 / 0 | 99.2 / 0 / 0.8 | 100 / 0 / 0 |
| Beneficio antes de impuestos | 78.9 / 0.1 / 21.0 | 98.8 / 0 / 1.2 | 89.9 / 0 / 10.1 | 98.8 / 0 / 1.2 |
| Impuestos | 80.4 / 1.7 / 17.9 | 100 / 0 / 0 | 95.3 / 0 / 4.7 | 100 / 0 / 0 |
| Gasto por intereses | 64.1 / 10.0 / 25.9 | 67.1 / 11.8 / 21.2 | 64.3 / 14.7 / 20.9 | 68.8 / 10.0 / 21.2 |
| Amortización | 80.8 / 3.0 / 16.2 | 98.8 / 1.2 / 0 | 96.9 / 0 / 3.1 | 98.8 / 1.2 / 0 |
| Remuneración en acciones | 80.2 / 2.0 / 17.9 | 96.5 / 1.2 / 2.4 | 97.7 / 0 / 2.3 | 97.5 / 1.2 / 1.2 |
| Flujo de caja operativo | 89.5 / 0 / 10.5 | 100 / 0 / 0 | 97.7 / 0 / 2.3 | 100 / 0 / 0 |
| Capex | 71.1 / 3.5 / 25.5 | 95.3 / 1.2 / 3.5 | 93.0 / 1.6 / 5.4 | 95.0 / 1.2 / 3.8 |
| Caja | 80.8 / 9.2 / 10.0 | 98.8 / 1.2 / 0 | 95.3 / 3.1 / 1.6 | 98.8 / 1.2 / 0 |
| Inversiones a corto plazo | 21.4 / 2.5 / 76.1 | 50.6 / 4.7 / 44.7 | 35.7 / 2.3 / 62.0 | 51.2 / 5.0 / 43.8 |
| Activos totales | 90.2 / 0 / 9.8 | 98.8 / 0 / 1.2 | 98.4 / 0 / 1.6 | 98.8 / 0 / 1.2 |
| Activo corriente | 74.3 / 0 / 25.7 | 98.8 / 0 / 1.2 | 96.1 / 0 / 3.9 | 100 / 0 / 0 |
| Pasivo corriente | 74.1 / 0 / 25.9 | 98.8 / 0 / 1.2 | 96.1 / 0 / 3.9 | 100 / 0 / 0 |
| Deuda | 56.3 / 11.4 / 32.4 | 67.1 / 8.2 / 24.7 | 57.4 / 7.8 / 34.9 | 66.2 / 8.8 / 25.0 |
| Patrimonio neto | 88.6 / 0 / 11.4 | 100 / 0 / 0 | 94.6 / 0 / 5.4 | 100 / 0 / 0 |
| Goodwill | 54.9 / 0 / 45.1 | 94.1 / 0 / 5.9 | 54.3 / 0 / 45.7 | 93.8 / 0 / 6.2 |
| Intangibles | 58.0 / 0.9 / 41.1 | 87.1 / 2.4 / 10.6 | 55.8 / 0.8 / 43.4 | 87.5 / 2.5 / 10.0 |
| Acciones diluidas | 81.1 / 0.4 / 18.5 | 100 / 0 / 0 | 94.6 / 0 / 5.4 | 100 / 0 / 0 |
| I+D | 39.9 / 2.4 / 57.7 | 76.5 / 5.9 / 17.6 | 55.0 / 3.9 / 41.1 | 80.0 / 6.2 / 13.8 |
| Flujo de financiación | 88.7 / 0 / 11.3 | 100 / 0 / 0 | 98.4 / 0 / 1.6 | 100 / 0 / 0 |

La «deuda» con «no viene» incluye las empresas que no tienen deuda.

### A.2 Serie anual de las 81 puntuadas (último ejercicio / los 6 ejercicios)

| Variable | Último ejercicio | Los 6 ejercicios | Variable | Último ejercicio | Los 6 ejercicios |
|---|---|---|---|---|---|
| Ingresos | 81 | 81 | Remuneración en acciones | 79 | 79 |
| Coste de ventas | 80 | 80 | Capex | 77 | 76 |
| Beneficio bruto | 72 | 72 | Caja | 80 | 77 |
| Beneficio operativo | 79 | 79 | Inversiones a corto plazo | 42 | 35 |
| Beneficio neto | 81 | 80 | Activos totales | 80 | 79 |
| Beneficio antes de impuestos | 80 | 80 | Deuda total | 53 | 47 |
| Impuestos | 81 | 81 | Deuda a largo / a corto | 48 / 40 | 44 / 34 |
| Gasto por intereses | 55 | 52 | Arrendamientos financieros | 17 | 10 |
| Intereses pagados | 61 | 59 | Goodwill / intangibles | 76 / 71 | 74 / 64 |
| Amortización | 80 | 80 | Acciones diluidas | 81 | 81 |
| Flujo de caja operativo | 81 | 81 | Ingresos diferidos | 61 | 55 |

Una empresa (de 81) tiene 5 ejercicios en vez de 6.

### A.3 Métricas derivadas en small caps

Empresas domésticas entre 300 y 4.400 M$ (1.201), calculadas con todos los conceptos. % con valor:

| Métrica | % | Métrica | % |
|---|---|---|---|
| Ingresos TTM | 79.9 | FCF TTM | 89.5 |
| Crecimiento TTM | 78.2 | Margen FCF | 74.2 |
| CAGR de ingresos a 3 años | 70.4 | FCF por acción, CAGR a 3 años | 46.4 |
| Ingresos por acción, CAGR a 3 años | 63.0 | Dilución TTM | 94.4 |
| Beneficio bruto TTM | 46.8 | Deuda neta / EBITDA | 50.1 |
| Beneficio bruto, CAGR a 3 años | 39.2 | Runway (solo si quema caja) | 22.9 |
| Beneficio operativo TTM | 75.3 | ROIC / ROIC − WACC | 66.0 |
| EBITDA TTM | 75.3 | Estabilidad del ROIC | 73.4 |
| Remuneración en acciones TTM | 91.3 | I+D TTM | 36.6 |
| Crecimiento del valor tangible por acción | 81.3 | EBITDA / FCF normalizados | 69.8 / 83.6 |
| Ingresos normalizados | 43.5 (H8) | ADV a 20 días | 100 |

La deuda neta sale en el 100 % solo porque, sin etiqueta de deuda, se pone 0. No es una cobertura real.

## Anexo B. Contraste con el 10-K

Fuente: páginas R de XBRL del último 10-K de cada empresa, en `www.sec.gov/Archives/edgar/data/<cik>/<accession>/`.

**Variables comprobadas.** En las 18 empresas con serie anual se comprobaron, con su etiqueta XBRL:
- ingresos, coste de ventas, beneficio bruto y beneficio operativo;
- beneficio neto, flujo de caja operativo y capex;
- caja, inversiones a corto plazo y activos;
- impuestos y remuneración en acciones.

Todas las que la empresa publica en sus estados coinciden al dólar. Las 18 son AAPL, AMGN, ANET, CGNX, CRWD, DECK, DXCM, FCFS, FTNT, HUBS, KLAC, MELI, MNST, MSFT, NOW, NPO, NVDA y PCTY.

**Deuda** (millones de USD):

| Empresa | Último 10-K | Líneas de deuda en el balance | Serie anual | Filtro (la que usa el score) |
|---|---|---|---|---|
| AAPL (0000320193) | 2026-09-26 | 1.997 papel comercial + 9.906 + 68.208 = 80.111 | 78.114 | **157.684** |
| MSFT (0000789019) | 2026-06-30 | 9.227 + 31.067 = 40.294 | 40.294 | **141.935** |
| NVDA (0001045810) | 2026-01-25 | 999 + 7.469 = 8.468 | 8.468 | **67.732** |
| AMGN (0000318154) | 2025-12-31 | 4.599 + 50.005 = 54.604 | 54.604 | **108.014** |
| FTNT (0001262039) | 2025-12-31 | 499,7 + 496,6 = 996,3 | 996,3 | **497,1** |
| KLAC (0000319201) | 2026-06-30 | 5.887,4 | 5.887,4 | 5.723,3 |
| NOW (0001373715) | 2025-12-31 | 1.491 (convertible) | **ninguna** | **7.524** |
| DXCM (0001093557) | 2025-12-31 | 1.240,9 (convertible) | **ninguna** | 63,4 |
| HUBS (0001404655) | 2025-12-31 | 458,2 (convertible) | **ninguna** | 0,03 |
| CRWD (0001535527) | 2026-01-31 | 745,5 | 745,5 | 746,2 |
| NPO (0001164863) | 2025-12-31 | 0,2 + 655,1 = 655,3 | 655,3 | 520,7 |
| PCTY (0001591698) | 2026-06-30 | 81,25 | 81,25 | 131,9 |
| KMT (small) | 2026-06-30 | 685,3 | — | **1.094,1** |
| DIOD (small) | 2025-12-31 | 1,4 | — | **395,2** |

## Anexo C. Pruebas «¿qué pasaría si…?» (mismos datos, una pieza cambiada en memoria)

| Prueba | Candidatas mid/large | DEEP | Quién entra / sale |
|---|---|---|---|
| Referencia de hoy | 86 | 12 | — |
| Filtro con todos los conceptos | 88 | — | +EXLS, +STRL |
| + beneficio bruto calculado | 116 | — | +APP, BMRN, CHE, CVSA, EAT, ESE, EXLS, HWM, JEF, KEYS, KTB, LAUR, LLY, MCO, MCY, MEDP, MPC, MSCI, NBIX, NXST, RDNT, SPGI, STRL, TGTX, TT, TVTX, UBER, VRT, VRTX, WING |
| + capitalización de respaldo | 131 | — | +ABNB, APPF, BSY, DASH, DUOL, HEI-A, META, OKTA, PATH, PINS, RPAY (inverosímil), TEAM, TTD, WK, WTS |
| + regla del beneficio bruto no aplicable sin coste de ventas | 163 | — | +32, de ellas unas 20 financieras (CFR, CINF, PGR, CATY, WSFS, HOOD…), además de MA, CMG, TPL, CP, VST… |
| Score: deuda neta de la serie (− caja − inversiones a corto plazo) | 86 | 13 | 23 empresas cambian; entra MELI (86,7) |
| Score: beneficio bruto calculado | 86 | 14 | FICO 72,2 → 87,2; EXEL 72,9 → 85,3; NFLX 71,1 → 82,9; ROL 68,0 → 78,7… |
| Score: las dos | 86 | 15 | entran EXEL, FICO y MELI |
| **Todo junto, de punta a punta** (filtro: todos los conceptos, beneficio bruto calculado y capitalización de respaldo; score: deuda neta de la serie y beneficio bruto calculado) | **131** (121 puntuadas, 7 fuera de alcance, 3 con entrada fallida, entre ellas RPAY) | **15** | Entran EXEL (85,7), FICO (87,7) y MELI (86,7); no sale ninguna. Entre 80 y 85 quedan 16, entre ellas META (82,7) y NFLX (83,0) |

En small, el agregador de balance corregido cambia la solvencia de 369 empresas: 136 candidatas en vez de 131 (entran 8 y salen 3).

## Anexo D. Peticiones a la SEC y reproducibilidad

- **244 peticiones** (FilingSummary y páginas R de 22 10-K), con el límite de velocidad de `src/fetch/sec_http.py`. El resto del análisis usa los ficheros locales.
- **Scripts** en el directorio temporal de la sesión (no van al repo):

  | Script | Qué hace |
  |---|---|
  | `universe_metrics.py` | Métricas y filtro de todo el universo |
  | `diagnose.py` | Fuente por familia de variables |
  | `staleness.py` | Antigüedad de las series |
  | `whatif_filter.py` | Pruebas del filtro |
  | `whatif_score.py` | Pruebas del score |
  | `whatif_full.py` | Prueba de punta a punta |
  | `whatif_small_bs.py` | Agregador de balance en small |
  | `sim_no_edgartools.py` | Simulación del hallazgo 2 |
  | `fetch_filings.py`, `parse_r.py`, `contrast.py` | Contraste con el 10-K |

  Todos llaman a la librería del repo y no modifican nada.
