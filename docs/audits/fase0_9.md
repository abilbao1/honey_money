# Auditoría de cierre — Fase 0.9 (método nuevo por estrategia)

Fecha: 2026-11-22 · Rama: `main` (sin push, 11 commits locales) · Corte de referencia: **2026-11-22**; panel de estabilidad de seis cortes, del 2025-10-08 al 2026-11-22.

## Resultado

FAST tiene un **solo motor para todas las estrategias**. Todo lo que distingue a mid/large de small está en el `.json` de cada estrategia:
- higiene;
- reglas del mandato;
- calidad por pilares, con sus curvas o su comparación con empresas parecidas;
- penalizaciones;
- valoración;
- selección para DEEP.

Una estrategia nueva es un fichero; no hace falta tocar el código. Un parámetro que no existe o que no hace nada no puede estar: la carga lo rechaza o un test lo detecta.

| mid/large, 2026-11-22 | Método antiguo | Método nuevo |
|---|---|---|
| Supervivientes del filtro | 124 | **215** (la dilución y el FCF ≥ 12 % pasan al score) |
| Empresas en DEEP | 17 (umbral fijo de 85 puntos) | **15** (calidad y precio combinados) |
| Rentabilidad (FCF − remuneración en acciones) / valor de empresa de las de DEEP, mediana | 4,0 % (≈ 25 veces) | **7,0 %** (≈ 14 veces) |
| En DEEP con margen bruto < 50 % | 0 | 6 (MELI, MLI, SFM, POWL, NFLX, KTB) |
| Correlación de la calidad nueva con el score antiguo | — | 0,89 |

| small, 2026-11-22 | Antes | Ahora |
|---|---|---|
| Supervivientes | 147 | **105** (fuera extranjeros, biotech clínica, materias primas y cíclicas) |
| Empresas en DEEP | no había score | 15 |

**DEEP de hoy** (ejecución `data/runs/2026-11-22_*`):
- **mid/large:** DECK, ADBE, EXEL, NVDA, EAT, MELI, MLI, PAYC, SFM, POWL, CVSA, NFLX, DOCS, KTB y TTD.
- **small:** AMN, JOUT, HRMY, EVER, SHOO, KTB, VMD, PRG, ADEA, REZI, SWBI, ELA, QNST, LINC e IBEX.

Ninguna es una recomendación: son las que mejor cumplen los criterios de cada estrategia.

**No hay backtest.** La calibración se ha hecho por coherencia y estabilidad. Los cortes pasados usan el universo de hoy, así que tienen sesgo de supervivencia.

## Criterios de éxito

| Criterio | Resultado |
|---|---|
| Estrategias solo con configuración; una tercera estrategia funciona sin tocar código | **Sí.** `tests/deep/test_fast_reader.py` crea una estrategia en una carpeta temporal y la ejecuta de punta a punta. `federales run --strategy ruta.json` la acepta. |
| Cada parámetro tiene efecto | **Sí.** `tests/scoring/test_engine.py` cambia uno a uno todos los parámetros de las dos estrategias sobre 4.000 y 600 empresas sintéticas y comprueba que el resultado cambia. Lo único exento es la ventana de los avisos de integridad, que tiene su propio test. El test detectó los parámetros sin efecto de esta fase: las claves de caída de small y la valoración por perfil, que se quitaron. |
| Una métrica desconocida para la ejecución con un error claro | **Sí.** `src/strategy.py` comprueba todas las claves y todas las métricas contra el catálogo. |
| Comportamiento | **Sí, con tests:** una penalización no se compensa con buenas notas; que falte un dato no es lo mismo que un dato malo; una empresa de margen bajo y rotación alta no se castiga; la selección combina calidad y precio; el margen de permanencia funciona; una empresa retenida por el 10-K deja su puesto a la siguiente. |
| Comparación antiguo/nuevo | **Sí.** Secciones «DEEP antes y después» y «Estabilidad». |
| Sin legado | **Sí.** Borrados: <br>• el score antiguo, su política común, el enriquecimiento, el validador con sus rangos, la maestra de valores, `rules_v1` y sus evaluadores; <br>• `config/macro.json` y el coste de capital de la rama B; <br>• las métricas de biotech, las normalizadas de cíclicas y la valoración por perfil. <br>En total, unas 14.000 líneas menos. |
| Online y offline; incremental = completa; tiempos | **Sí.** La ejecución online y la offline del mismo día dan exactamente el mismo filtro, universo y distress. El test «incremental = completa» sigue en verde y los tiempos mejoran (sección «Tiempos»). |
| `requirements.txt` en un entorno limpio, comparado con la salida | **Sí.** Un entorno nuevo, instalado solo con `requirements.txt` (49 paquetes, `pip check` sin problemas) y con su propia caché, da **salidas idénticas** en las dos estrategias: filtro, universo, distress, cobertura y scores. |
| Limitaciones de las fuentes aceptadas | Sección «Limitaciones de las fuentes». |
| Tests | **128 en verde.** |

## Lo que decidiste y cómo ha quedado

| Decisión | Aplicado |
|---|---|
| A. Grupo de comparación | Las 12 industrias de Fama y French. El ciclo de vida (literal y ajustado) y el modelo económico se muestran en la salida, pero no deciden. |
| B. Mandato mid/large | Solo las vías de crecimiento A/B y FCF > 0. Fuera la dilución ≤ 2 %, el FCF ≥ 12 % y la rama B. La dilución puntúa en el pilar de asignación al accionista y en la penalización por dilución extrema. Small mantiene su mandato. |
| C, E, F, G, H | Como se propusieron. Exponente de calidad **0,8** en mid/large y **sin la penalización por devengos**. |
| (1) FCF − remuneración en acciones en la valoración | Hecho en las dos estrategias (sección «Efecto del FCF − SBC»). |
| (2) Cíclicas de small | Probé las cifras normalizadas: EBITDA y FCF medios de 5 años frente al valor de empresa. **REPX (1.ª), SD (2.ª), AMR (5.ª), GNK (7.ª) y HCC (10.ª) seguían arriba**, porque los 5 años incluyen el pico de 2022. Como indicaste, **materias primas y cíclicas quedan fuera de small en la higiene.** El intento queda en el commit `e071845`; el código normalizado se borró al dejar de usarse. |
| (3) Biotech clínica | Fuera de las dos estrategias. |
| I. Contraste con el 10-K | Si los ingresos, el beneficio operativo o el **FCF** (nuevo en el contraste) difieren más de un 5 %, la empresa no pasa a DEEP hasta que se revise y su puesto lo ocupa la siguiente. Una diferencia en otra cifra solo deja un aviso. |

**Dos cambios de definición sectorial que hice para cumplir (2) y que debes validar** (`config/sectors.json`):
- **Regalías de petróleo y minerales (SIC 6792 y 6795) cuentan como materias primas.** SSRM, una minera de oro, tiene el SIC 6795 por un error de la fuente. Efecto en mid/large: salen del universo TPL y RGLD, que hoy no sobrevivían.
- **El transporte marítimo de mercancías (SIC 4412) cuenta como cíclica.** Es el caso de GNK y LPG. En mid/large no tiene efecto, porque allí las cíclicas no se excluyen.

## Lo que pediste comprobar

### Dilución de MLI, SNDK y NXT

- **MLI (Mueller): era un error de datos y está corregido.**
  - Mueller hizo un desdoblamiento 2×1 en octubre de 2023 y otro en 2026. Su 10-K de 2024 vuelve a declarar la proporción 2 con fecha de diciembre de 2024.
  - El ajuste lo tomaba por un desdoblamiento nuevo y **duplicaba las acciones de 2021, 2023 y 2024**: 455 M en lugar de 228 M. De ahí salía una «dilución» del 312 %.
  - Ahora, una proporción que repite la de un desdoblamiento anterior solo cuenta si las cifras de acciones de verdad cambian de base en esa fecha. Hay un test con el caso.
  - MLI recompra acciones: −1,4 % en el último año. Hoy está en DEEP, puesto 7.
  - El arreglo corrige también a **CoStar** (de −35 % a +1,9 %; ahora pasa el filtro) y a **BorgWarner** (de −13 % a −5 %). No hay más cambios en el universo.
- **SNDK (Sandisk): la dilución es real**, del +7 %, aunque la exagera la escisión. Para todos los periodos anteriores a la escisión de Western Digital (febrero de 2025) se fija la misma cifra, 145 M de acciones; después suben por la remuneración en acciones.
- **NXT (Nextpower, antes Nextracker): la dilución es real** y pequeña, en torno al +1,5 % anual por la remuneración en acciones. Las clases A y B ya cuentan en las acciones diluidas.
- **Ni SNDK ni NXT pasan hoy**, porque no tienen 3 años de historia trimestral desde que cotizan por separado.

### Brókers y gestoras (RJF, AMP)

- **Hoy no pasan.**
  - RJF, BX, HOOD, LPLA, KKR y ARES no declaran coste de ventas, así que les falta el crecimiento del beneficio bruto que exige el mandato.
  - AMP, APO y MORN no crecen lo suficiente.
- **Sobreviven en mid/large CBOE, NDAQ, SEIC y SNEX, y en small AAMI. Ninguna va a DEEP.**
- **El problema de fondo es real.** En los brókers con banco, como RJF (activos 5,5 veces sus ingresos), IBKR (86 veces) o HOOD (11 veces), y en las gestoras con aseguradora (AMP 9,5 veces, APO 16, KKR 20), el balance está lleno de dinero de clientes. La deuda neta, el ROIC y el beneficio bruto sobre activos no significan lo mismo que en una empresa industrial.
- **El SIC no basta para separarlos:** BlackRock y Raymond James comparten el código 6211. Tratarlos como bancos por SIC dejaría fuera también a SEIC, una gestora y empresa tecnológica que hoy sobrevive.
- **SNEX** registra como ingresos el valor bruto de las operaciones, así que su beneficio bruto sobre el valor de empresa sale altísimo (valoración 99,8). Su calidad, 34, la deja fuera.
- **Recomendación:** no cambiar nada hoy, porque no afecta a DEEP. Decisión pendiente en la sección «Decisiones».

## DEEP antes y después (mid/large, 2026-11-22)

La referencia nueva es el panel de seis cortes, con el margen de permanencia encadenado.

**Del DEEP antiguo, salen 10:**

| Empresa | Puesto ahora | Calidad | Valoración | Por qué |
|---|---|---|---|---|
| ANET | 50 | 89 | 22 | precio: (FCF − SBC) / valor de empresa del 1,9 % |
| MSFT | 51 | 83 | 28 | precio |
| MNST | 49 | 87 | 26 | precio |
| VEEV | 47 | 82 | 32 | precio |
| MSCI | 53 | 80 | 31 | precio, más apalancamiento (−3,6 puntos) |
| META | 24 | 86 | 40 | precio: su FCF − SBC es casi cero por el capex de 2026 |
| RMBS | 22 | 83 | 49 | precio |
| FTNT | 19 | 93 | 34 | precio; entra en los cortes de octubre de 2025 a abril de 2026 |
| FICO | 34 | 75 | 61 | apalancamiento extremo (−11 puntos) |
| HALO | no elegible | 69,99 | 65 | apalancamiento extremo (−14 puntos) lo deja en el límite del mínimo de 70 |

**Siguen:** DECK, ADBE, EXEL, NVDA (al quitar la penalización por devengos), PAYC, DOCS y QLYS.

**Entran 8:**

| Empresa | Puesto | Calidad | Valoración | Situación antes |
|---|---|---|---|---|
| EAT | 5 | 80 | 89 | 77,3 puntos, por debajo del umbral de 85 |
| MELI | 6 | 84 | 71 | 81,3 |
| MLI | 7 | 80 | 82 | no pasaba el filtro (dilución falsa del 312 %) |
| SFM | 9 | 77 | 95 | no pasaba el filtro (FCF < 12 %): margen bajo, rotación alta |
| POWL | 10 | 84 | 66 | 80,1 |
| CVSA | 11 | 77 | 91 | 81,2 |
| NFLX | 12 | 83 | 61 | 82,9 |
| KTB | 15 | 75 | 88 | 74,5 |

**Cómo leerlo:**
- La calidad nueva es casi la misma que el score antiguo (correlación 0,89).
- Lo que cambia es que ahora **el precio cuenta**: con el exponente 0,8, la calidad pesa un 80 % y el precio un 20 %.
- Además, el filtro ya no expulsa a los compounders de margen bajo como SFM o EME (EME es la 24.ª).

**La ejecución de `data/runs` lleva TTD en lugar de QLYS.** Su margen de permanencia solo ve la ejecución del 2026-10-08 de esa carpeta, no la cadena de seis cortes. Es el comportamiento previsto: la selección depende de la ejecución anterior que haya en la carpeta.

### Efecto del FCF − SBC (mid/large, mismo universo)

| Empresa | (FCF) / VE → (FCF − SBC) / VE | Valoración | Puesto |
|---|---|---|---|
| TTD | 18,6 % → 9,4 % | 96,6 → 94,9 | 15 → 16 |
| DOCS | 6,9 % → 3,6 % | 58,4 → 47,1 | 6 → 13 |
| PAYC | 5,8 % → 5,1 % | 70,2 → 70,0 | 9 → 8 |
| META | 2,0 % → 0,1 % | 42,4 → 39,9 | 23 → 24 |

Sin el margen de permanencia, entra KTB y sale TTD. DOCS sigue dentro, pero baja siete puestos.

## Estabilidad entre cortes

El margen de permanencia es de 5 puestos. La correlación es la del score combinado entre supervivientes comunes.

| mid/large | Conserva | Correlación |
|---|---|---|
| 2025-10 → 2026-01 | 12 de 15 | 0,98 |
| 2026-01 → 2026-04 | 10 de 15 | 0,89 |
| 2026-04 → 2026-07 | 13 de 15 | 0,97 |
| 2026-07 → 2026-10 | 11 de 15 | 0,98 |
| 2026-10 → 2026-11 | 9 de 15 | 0,98 |

| small | Conserva | Correlación |
|---|---|---|
| 2025-10 → 2026-01 | 9 de 15 | 0,97 |
| 2026-01 → 2026-04 | 6 de 15 | 0,85 |
| 2026-04 → 2026-07 | 7 de 15 | 0,91 |
| 2026-07 → 2026-10 | 7 de 15 | 0,83 |
| 2026-10 → 2026-11 | 11 de 15 | 0,94 |

**La rotación casi nunca viene del score; viene del filtro:**
- **mid/large:** de 20 salidas de DEEP, 10 son empresas que dejan de pasar el filtro, sobre todo por bajar del 5 % o el 10 % de crecimiento (BAH, LNTH, EXEL, UTHR, PAYX, RMD) o del tamaño mínimo (CALM, QLYS). Otras 9 bajan de puesto y una no llega a la calidad mínima (HALO).
- **small:** de 35 salidas, **31 son del filtro**. La mayoría son empresas que bajan del 15 % de crecimiento de ingresos (AVO, DV, LQDT, TGLS, PRDO, TASK, NRDS…) o salen del rango de tamaño.
- **El orden entre las que siguen apenas cambia:** la correlación va de 0,83 a 0,98.
- El método antiguo conservaba más del 90 %, pero no miraba el precio.

## Contraste con el 10-K

- En los 12 cortes del panel **no queda ninguna empresa retenida.**
- **COLL quedaba retenida por un error nuestro:** su cuenta de resultados pone los ocho trimestres antes que los años y el lector tomaba el primer trimestre. Ahora se lee la columna anual. Hay un test con el caso.
- **Avisos que no bloquean:**
  - **deuda de SFM, INCY y EVC:** del 6 % al 17 % de diferencia en importes pequeños (de 14 a 167 M$); son arrendamientos financieros sin una línea propia en el balance;
  - **acciones de LINC:** su 10-K las da en miles sin decirlo en la cabecera.

## Penalizaciones hoy

**mid/large:**
- **dilución extrema:** 50 empresas, entre ellas TOST (−20 puntos), CRDO (−19) y DUOL (−18). Son tantas porque ahora sobreviven empresas que diluyen y antes no pasaban el filtro;
- **apalancamiento extremo:** 45, entre ellas TDG (−29) y WING (−28);
- **pérdida operativa:** 26;
- **reexpresión:** 12;
- **debilidad material del control interno:** 6;
- **retraso en presentar:** 4;
- **opinión desfavorable del auditor sobre el control interno:** 4, entre ellas MPWR, que acumula reexpresión, debilidad material y opinión desfavorable.

**small:**
- dilución extrema: 20;
- retraso en presentar: 13;
- debilidad material: 6;
- runway corto: 6;
- reexpresión: 5;
- F-score bajo: 4;
- opinión desfavorable: 4.

## Tiempos

| Ejecución | Fase 0.8 | Ahora |
|---|---|---|
| mid/large offline con caché | 44 s | **13 s** |
| mid/large offline sin caché | 77–89 s | **55 s** |
| small offline con caché | 26 s | **12 s** |
| mid/large online | 200 s (primera vez con documentos nuevos) | **52–87 s** |
| small online | — | 35–39 s |

## Arreglos de datos de esta fase

- Controles de plausibilidad:
  - **escala ×1.000:** Tigo, ingresos de 103.536 M$ en lugar de 103,5 M$;
  - **saltos imposibles;**
  - **signos imposibles**, solo cuando son materiales.
- **Acciones declaradas en miles**, corregidas con el beneficio por acción (Garmin).
- **Ejercicios que acaban a principios de enero o en febrero:** la etiqueta del año sale de la fecha. EXEL perdía un ejercicio; los emisores con un año de menos pasan de 211 a 90.
- **Extranjero = último informe anual 20-F o 40-F.** Atlassian, que presenta 10-K desde 2022, ya no cuenta como extranjera.
- **Desdoblamientos repetidos** (MLI, CoStar, BorgWarner).
- **Lectura de la columna anual** del 10-K (COLL).
- **Extracción reproducible:** los periodos de cada concepto se recorrían en el orden aleatorio de los conjuntos de Python, y una empresa (SILVIA, INC.) salía distinta de una ejecución a otra. No afectaba a ninguna superviviente. Ahora la salida es idéntica con cualquier semilla, comprobado en el universo entero.

## Limitaciones de las fuentes (aceptadas)

- **LLY** no publica su beneficio operativo, y el cálculo alternativo no cuadra por la I+D adquirida (3.400 M$). No puede ir a DEEP.
- **SSRM** tiene el SIC 6795 (comercio de regalías) siendo una minera. Con el cambio sectorial cuenta como materia prima.
- **90 emisores** tienen algún ejercicio que falta, por cambios reales de ejercicio o informes que no están en companyfacts.
- **Varias clases de acciones sin dato suficiente** (SF, IBKR): no se puede calcular su capitalización y no pasan.
- **Brókers y gestoras sin coste de ventas:** no pasan el mandato (ver arriba).
- **Deudas pequeñas fuera de una línea del balance** y **acciones en miles sin indicar** en algunos 10-K: dan avisos de contraste que no bloquean.
- **Escisiones** (SNDK): la cifra de acciones anterior es la que se fija en la escisión, no un dato de mercado.
- **El panel no tiene universo histórico:** los cortes pasados usan el de hoy.
- **El corte 2026-09-08 no sirve:** su instantánea de mercado tiene solo 23 valores.

## Decisiones pendientes

1. **Brókers y gestoras.** Mi recomendación es no cambiar nada ahora, porque no afecta a DEEP. La alternativa es excluir los brókers con banco por una regla de balance (activos / ingresos), que sería un criterio nuevo.
2. **Los dos cambios sectoriales** hechos para cumplir tu decisión (2): regalías como materias primas y transporte marítimo como cíclica.
3. **El mandato de small es la principal fuente de rotación:** 31 de 35 salidas de DEEP. Cuando llegue tu estrategia de small, conviene usar la zona de transición o pasar el crecimiento al score, como en mid/large.
4. **KMT** (Kennametal) recibe la penalización por runway corto (7,4 meses) siendo rentable: su FCF de los últimos 12 meses es negativo. Para un valor ya rentable, decide si la penalización solo debe aplicar con EBITDA negativo.

## Pendiente de tu permiso

- **Push a `origin`** de los 11 commits, al aprobar esta auditoría.
- **Borrar `data/cache/sec_facts/financial_data_v1`** (unos 7,5 GB): es la caché del método antiguo y ya no la usa nada.
- **Borrar las copias de trabajo del método antiguo** en la carpeta temporal de la sesión (`base`, `s1`): no están en el repositorio.

## Fuera de alcance detectado (para el roadmap)

- **DEEP debería ver qué estado del 10-K difiere** antes de analizar una empresa con avisos.
- **El intérprete principal tiene numpy 2.5.4** y el fijado es el 2.5.2. Hoy la salida es idéntica, pero conviene alinearlo.
- **Las métricas de aseguradoras del catálogo** (siniestralidad, primas) ya no las usa ninguna estrategia. Se pueden borrar o reservar para una estrategia financiera.

## Propuestas para la memoria y el roadmap (sesión central)

- Marcar la Fase 0.9 como cerrada. FAST queda terminado con las dos estrategias definidas solo por configuración.
- **Actualizar `docs/scoring/metodo_por_estrategia.md` con lo que decidiste en la ronda:**
  - mandato mid/large solo con crecimiento y FCF > 0;
  - exponente 0,8;
  - sin devengos;
  - FCF − SBC;
  - small sin biotech, materias primas ni cíclicas;
  - el contraste con el 10-K que retiene.
  
  La sección 9 del documento y la configuración deben decir lo mismo.
- **Anotar en la memoria:** la selección de DEEP depende de la ejecución anterior que haya en la misma carpeta de ejecuciones.
