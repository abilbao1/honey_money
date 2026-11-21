# Auditoría de cierre — Fase 0.6 (recalibración del Company Score)

Fecha: 2026-11-21 · Rama: `main` · auditoría aprobada con tres ajustes (abajo), aplicados antes del push.

## Resultado

El Company Score aplica ya la metodología que aprobaste como versión inicial. Toda está en la configuración y se puede ajustar:

- **Política `fast_scoring` 3.1.0.** Ponderación por antigüedad (Opción C), curvas continuas de apalancamiento y remuneración en acciones, dimensión de crecimiento V2 y pesos de gobierno sin el hueco de la concentración de clientes. La 3.1.0 añade la regla de caja neta para empresas sin deuda declarada.
- **Estrategia mid/large 1.5.0.** Los emisores extranjeros quedan fuera de DEEP con motivo explícito, y el umbral de DEEP es 85.
- **Configuración y motor coinciden.** El motor calcula exactamente lo que dice la configuración: todo componente con peso se calcula, y no queda nada descrito sin aplicar (lo comprueba un test). Ningún componente queda ya como «provisional».
- **Pendientes de la 0.5 hechos:** emisores extranjeros, PER de small, bolsa de Texas y borrado de ficheros antiguos.

**Lo que preguntaste:** con la versión 3.0.0, a 2026-10-08 había **24 empresas con score ≥ 80**, y las 24 pasaban a DEEP (antes eran 5). Hoy (online, 2026-11-21) eran 25. La subida venía sobre todo de dos cosas. Los 6 puntos de la concentración de clientes antes no los podía ganar nadie (+5,7 de media). Y el apalancamiento se medía ya en 66 de 74 empresas; antes, en 42, y las demás perdían 6 puntos.

**Tras los tres ajustes de la revisión** (umbral 85, caja neta sin deuda declarada, ROIC validado):
- **A 2026-10-08 pasan a DEEP 14 empresas:** ADBE, ANET, DECK, DOCS, FTNT, MELI, MNST, MSFT, NVDA, PCTY, QLYS, RMBS, RMD y VEEV. 26 tienen score ≥ 80.
- **Hoy pasan 12**, las mismas salvo MELI (84,4) y RMD (hoy no es candidata). 27 tienen score ≥ 80.

## Criterios de éxito

| Criterio | Resultado |
|---|---|
| Cada cambio con su comparación antes/después y tu aprobación | **Sí.** Aprobaste todo como versión inicial. La comparación de cada pieza está en «Qué cambia con cada pieza». |
| El motor aplica exactamente la configuración, demostrado con tests de casos conocidos | **Sí.** `tests/scoring/test_recency_weighting.py`: pesos renormalizados, persistencia ponderada, mezcla de CAGR, descuento de caídas antiguas, una empresa real (Microsoft) con un año malo antiguo frente a uno reciente, y un test de que cada componente con peso se calcula y no hay otros. Además, un recorrido de la configuración confirmó que cada curva y cada regla de `fast_scoring.json` la lee el código. |
| La configuración es la única fuente de pesos, curvas y ventanas | **Sí.** Pesos por año y por transición, plazos del CAGR, descuento de las caídas, curvas, subpesos y reglas de la conversión incremental viven en `config/policies/fast_scoring.json`. El único 0 que había escrito en el motor (deuda neta sin beneficio operativo) se sustituyó por el peor punto de la curva. |
| Ejecución completa online y offline a 2026-10-08 con diferencias explicadas; incremental = completa | **Offline: sí**, con el `companyfacts.zip` archivado. Las diferencias son las buscadas (abajo). Repetida con caché, la salida es idéntica, y `test_incremental` sigue en verde. **Online (hoy): sí: `federales run --strategy mid-large` descargó el universo con TXSE, el `companyfacts.zip` nuevo de la SEC, los precios y los documentos, y puntuó 81 de 86 candidatas (5 fuera de alcance), sin errores; small también terminó sin errores.** |
| Los tiempos no empeoran | **Sí.** Ver «Tiempos». |
| Tests en verde | **Sí.** 248 pasan con los datos locales. Sin la marca `local_data` (como en un clon limpio), pasan 206. |

## Pendientes de la Fase 0.5

| Pendiente | Qué se ha hecho | Comprobación |
|---|---|---|
| Emisores extranjeros (20-F/40-F) | La selección para DEEP los excluye y el motivo lo dice: «FOREIGN_ISSUER: emisor extranjero (20-F/40-F), fuera de alcance». El dato sale de la ficha de documentos de la SEC. La regla está en `deep_selection.exclude_foreign_issuers`. | A 2026-10-08 solo cambia el motivo de ARM; ninguna otra cifra. |
| PER en vivo de Yahoo en small | Quitado el peso 0,07 y su código, que ya no tenía efecto. | Small a 2026-10-08: las mismas 129 candidatas en el mismo orden, con los mismos valores; solo cambian la versión (1.2.1) y la hora. |
| Bolsa de Texas (TXSE) | Añadida a `config/universe.json` (1.1.0); la SEC lista hoy 14 valores ahí, entre ellos Energy Transfer y Cullen/Frost. Un valor sin precio en el snapshot de mercado se avisa y se trata como sin precio, sin parar el filtro. | Test de aislamiento offline actualizado. Ejecución online de hoy: entran 10 emisores de TXSE en el universo (CECO, CFR, DDS, ET, IBOC, OBK, SUN, SUNC, TXCP, USAC), todos con precio; USAC pasa el filtro de small. |
| Ficheros antiguos de `data/` | Borrados: `sic_cache.json`, los tres `distress_evidence_snapshot*.json`, `foreign_issuer_documentary_snapshot_v1.json` y `sec_security_master_snapshot_v1.json`. | Nadie los leía; los tests y las ejecuciones siguen igual. |

## Inventario: qué había diseñado y qué ha pasado con cada pieza

| Pieza | Estado antes | Ahora |
|---|---|---|
| Opción C (pesos por antigüedad) | Descrita en `data/seals/` (tag `pre-cleanup`), nunca programada | **Aplicada** (política `recency_weighting`) |
| Curvas de la decisión 1 de la auditoría 0.5 (cobertura de intereses, deuda neta, SBC, conversión de caja del crecimiento) | Descritas, no aplicadas | **Aplicadas** las tres primeras. La cuarta desaparece, porque la conversión de caja del crecimiento la sustituye la conversión incremental de V2, con su propia curva. |
| Dimensión de crecimiento V2 (shadow.4) | Solo en un script de laboratorio | **Aplicada.** El bloqueo de MCFT escrito a mano en el laboratorio no se ha trasladado. |
| Concentración de clientes | Peso 0,30 en gobierno, nunca calculada | **Quitada.** Su peso pasa a integridad contable y caída de ingresos (50/50). |
| Frecuencia de pérdidas y tensión de balance | Calculadas solo como diagnóstico, sin peso | **Borradas** (sus curvas y reglas también) |
| Penalización por volatilidad del ROIC (curva C1) | Parámetros en la configuración, solo alimentaba un diagnóstico | **Borrada** |
| Juego de pesos B2 | En la configuración, solo para un diagnóstico | **Borrado** |
| Denominadores de cobertura 0,94 y 0,88 | Compensaban la concentración y el apalancamiento de las empresas sin deuda | **Borrados.** La cobertura se mide sobre el peso total. |
| Otros componentes del manifiesto shadow.4 («expansión del margen FCF», «asignación de capital»…) | Descritos como «sin cambios», pero **nunca existieron** | Descartados sin evaluar, como propuse en el plan |

## Cómo queda cada métrica

La ventana sigue siendo de 6 años de cuentas (5 cambios de año a año). Los pesos se aplican a los 5 años más recientes y a los 4 cambios más recientes. El sexto año (el más antiguo) solo sirve de base para el CAGR a 5 años y para calcular el primer cambio. Si falta un año, se reparten los pesos entre los que hay.

| Métrica | Antes | Ahora |
|---|---|---|
| Crecimiento de ingresos | CAGR entre el primer y el último año | Mezcla de CAGR a 3, 4 y 5 años (50/30/20 %) |
| Márgenes bruto y operativo | Solo el último año | Media ponderada 35/25/20/12/8 % |
| ROIC | Mediana de 5 años | Media ponderada; persistencia ponderada. Un año sin ROIC calculable (normalmente de pérdidas) cuenta como año que no crea valor. |
| Persistencia del crecimiento | Proporción de años con crecimiento, todos iguales | Proporción ponderada 40/30/20/10 % |
| Estabilidad operativa | Variabilidad del beneficio operativo en dólares (castigaba crecer) | Variabilidad ponderada del **margen** operativo, con la misma curva |
| Conversión de caja | Mediana de flujo de caja / beneficio operativo | Cociente agregado ponderado (suma ponderada de caja / suma ponderada de beneficio) |
| Dilución | CAGR de las acciones | Media ponderada del cambio anual de las acciones |
| Caída de ingresos | La peor de la ventana, sin importar cuándo | La penalización de cada caída se descuenta un 10 % por año de antigüedad, hasta un mínimo del 50 % |

## Qué cambia con cada pieza (2026-10-08, offline)

Las cuatro piezas se aplicaron una detrás de otra, cada una con su commit. Cada fila compara con la anterior. Hay 74 empresas puntuadas.

| Pieza | Cambio medio | Correlación del ranking | Empresas ≥ 80 | Entran en DEEP | Salen de DEEP |
|---|---|---|---|---|---|
| Opción C | +1,6 | 0,97 | 5 → 7 | FTNT, RMBS | — |
| Curvas + deuda neta | +1,4 | 0,97 | 7 → 13 | ANET, MELI, PCTY, QLYS, RMD, VEEV | — |
| Crecimiento V2 | −0,9 | 0,98 | 13 → 12 | MNST | DXCM, MELI |
| Pesos (sin concentración) | +5,3 | 0,996 | 12 → 24 | ADSK, APH, AVGO, AWI, DOCS, DXCM, FSLR, LRCX, MELI, PLTR, PTC, UI | — |
| **Total** | **+7,4** | **0,92** | **5 → 24** | 19 | ninguna |

DEEP a 2026-10-08 con la versión nueva: ADBE, ADSK, ANET, APH, AVGO, AWI, DECK, DOCS, DXCM, FSLR, FTNT, LRCX, MELI, MNST, MSFT, NVDA, PCTY, PLTR, PTC, QLYS, RMBS, RMD, UI y VEEV. Las cinco de antes (MSFT, NVDA, ADBE, DXCM, DECK) siguen dentro.

**Ejemplos de cada pieza.**

- **Opción C.**
  - **Micron (MU) baja 10 puntos.** Antes solo contaba el margen del último año, que fue bueno (26 %). Ahora la media ponderada incluye la pérdida de 2023 y queda en el 8,7 %. Su caída de ingresos del 49 % en 2023, con dos años de antigüedad, cuenta un 80 %: pasa de 0 a 20 puntos.
  - **First Solar (FSLR) sube 8.** La mediana de su conversión de caja era 0,30; el cociente agregado ponderado da 0,95. Los años recientes, de mucha caja, pesan más.
- **Curvas + deuda neta.**
  - **La deuda neta nunca llegaba al motor**: se esperaba de un dato de mercado que ya no se pasa. Ahora llega la del último trimestre que mide el filtro.
  - **Palantir (PLTR) sube 6,7**: sin intereses declarados, perdía el componente entero. Ahora su caja neta puntúa 100.
  - **ServiceNow (NOW)** no tenía la deuda en la serie anual. Ahora se le mide la deuda neta del trimestre (2,7 veces su beneficio operativo → 40 puntos).
  - **FICO baja 2,5** por su deuda neta alta.
- **Crecimiento V2.**
  - **Dexcom (DXCM) baja 4,2**: su margen bruto cae 1,9 puntos al año y la tendencia del margen puntúa 17. Vuelve a DEEP con la pieza de pesos.
  - **Fortinet (FTNT) sube 3,3.** La antigua conversión de caja del crecimiento la bloqueaba por sus ingresos diferidos. Ahora su conversión incremental (0,53) y la mejora de su margen bruto (+1,4 puntos al año) puntúan.
  - **Analog Devices (ADI) baja 7**: sus ingresos recientes caen, así que la conversión incremental no se puede calcular y su margen bruto empeora.
- **Pesos.** Casi todas suben 5,7 puntos: integridad contable (90 en casi todas) y caída de ingresos pasan del 35 % al 50 % de la dimensión de gobierno.

Hay cambios de nivel de cobertura en 34 empresas, todos hacia arriba. Dos motivos: el apalancamiento ahora se mide, y los componentes de V2 cuentan como validados. En el diseño de V2 no existe el estado «provisional».

## Estabilidad entre fechas de corte

Para medirla se puntúan las 74 empresas de 2026-10-08 con el motor real en **13 fechas de corte trimestrales**, de 2023-10-08 a 2026-10-08. Los documentos SEC de cada fecha se generaron con `federales fetch documents --cutoff`.

**Comprobación del método:** el panel reproduce exactamente la ejecución real a 2026-10-08.

**Límites del panel:**
- La SEC solo publica la lista de empresas de hoy, así que el panel sigue a las candidatas de hoy.
- Para las fechas anteriores al primer «security master» (2026-09-04) se usa ese.
- En la versión final, la deuda neta del panel sale del balance anual, porque el dato trimestral del filtro solo existe a 2026-10-08.

**1. Un año malo según su antigüedad.** Es la prueba que responde directamente a la Opción C. A cada empresa real se le estropea un año: ingresos −15 %, pérdida operativa del 5 %, beneficio bruto −20 % y caja −50 %. Después se mide cuánto cambia su score según la antigüedad de ese año. Se muestra la mediana de los 74 cambios.

| Antigüedad del año malo | 0 (último) | 1 | 2 | 3 | 4 | 5 (el que sale) |
|---|---|---|---|---|---|---|
| Antes | 18,0 | 3,5 | 3,8 | 2,8 | 2,5 | 0,9 |
| Ahora | 16,9 | 6,4 | 5,3 | 2,5 | 1,5 | 0,1 |

- **Antes**, un año malo pesaba casi igual con 1 o con 4 años de antigüedad (unos 3 puntos), y su efecto desaparecía de golpe.
- **Ahora** se va apagando poco a poco: 6,4 → 5,3 → 2,5 → 1,5 → 0,1. Cuando el año malo sale de la ventana, el score apenas se mueve (0,1 puntos), y el ciclo se sigue notando unos tres años.
- **Ejemplo, Microsoft** (cambio por antigüedad, del último año al quinto). Antes: −25, −3,7, −3,6, −4,8, −2,4, −1,2. Ahora: −24, −7,4, −5,1, −4,1, −1,5, 0.

**2. Cambio real entre cortes consecutivos** (885 pares empresa-corte).

| | Antes | Solo Opción C | Versión final |
|---|---|---|---|
| Cambio medio cuando entra un año nuevo (220 casos) | 4,2 | 4,3 | 4,9 |
| Cambio medio cuando sale un año malo (79 casos) | 4,0 | 4,3 | 4,7 |
| Mayor salto | 39,0 | 32,8 | 26,7 |
| Saltos de más de 5 puntos | 62 | 67 | 78 |
| Correlación media del ranking entre cortes | 0,969 | 0,969 | 0,964 |
| Entradas y salidas de DEEP, comparando las 5 primeras a 2026-10-08 | 7 | 3 | 6 |
| Lo mismo con las 10 primeras | 11 | 9 | 9 |
| Lo mismo con las 24 primeras | 17 | 19 | 26 |

**Lectura honesta:**
- La Opción C hace lo que se buscaba con el año que sale. Los saltos extremos bajan (el mayor, de 39 a 27 puntos). Algunos casos de año malo saliendo se suavizan mucho:
  - AGX (2026-04): de 13,7 a 5,9 puntos;
  - Guidewire (2026-10): de 8,3 a 2,3;
  - Penumbra (2025-04): de 8,1 a 3,7.
- A cambio, el año nuevo pesa un 35 % (antes los márgenes eran solo el último año, pero el CAGR, la dilución y la estabilidad repartían por igual). Por eso **el cambio medio cada vez que llega un 10-K sube algo, de 4,2 a 4,9 puntos.** No es que el score sea más ruidoso: reacciona más a lo nuevo y menos a lo viejo, que era el objetivo.
- Las entradas y salidas de DEEP dependen sobre todo de cuántas empresas haya cerca del umbral. Con el mismo número de seleccionadas, la versión final cambia igual o menos con las 5 o 10 primeras, y algo más con las 24.

## Ajustes tras la revisión de la auditoría

Pediste tres ajustes antes del push. Se aplicaron uno detrás de otro, cada uno con su commit, y se midieron a dos fechas:
- **a 2026-10-08**, con el `companyfacts.zip` archivado;
- **hoy, 2026-11-21**, con los mismos datos de la ejecución online de hoy, puntuados de nuevo con `federales score`.

La ejecución completa offline a 2026-10-08 con el código final da exactamente lo mismo que la nueva puntuación.

| Ajuste | Fecha | Cambia el score | Cambia la cobertura | DEEP |
|---|---|---|---|---|
| 1. Umbral de DEEP a 85 (estrategia 1.5.0) | 10-08 | ninguna | ninguna | 24 → 13. Salen ADSK, APH, AVGO, AWI, DOCS, DXCM, FSLR, LRCX, PLTR, PTC y UI |
| | hoy | ninguna | ninguna | 25 → 11. Salen AAPL, ADSK, APH, AVGO, AWI, CBOE, DOCS, DXCM, LRCX, MELI, PLTR, POWL, SEIC y UI |
| 2. Sin deuda declarada y con caja = caja neta (política 3.1.0) | 10-08 | DOCS 82,1 → 88,1; ISRG 77,8 → 83,8; GRMN 76,3 → 82,3; MPWR 72,6 → 78,6; AGX 69,2 → 75,2; CGNX 55,1 → 61,1 | las mismas 6, +0,06; CGNX pasa de LIMITED a HIGH | entra DOCS (13 → 14) |
| | hoy | las mismas, salvo MPWR (hoy no es candidata) | las mismas 5, +0,06; CGNX pasa de LIMITED a HIGH | entra DOCS (11 → 12) |
| 3. ROIC sin estado «provisional» | 10-08 | ninguna | las 70 empresas con ROIC, +0,075; pasan de LIMITED a HIGH NFLX, AMGN, BDX, ROL, FICO, EXEL, CORT y GMED | sin cambios (14) |
| | hoy | ninguna | las 78 con ROIC, +0,075; las mismas 8 pasan a HIGH | sin cambios (12) |

**Detalle de cada ajuste:**
- **Umbral.** Solo cambia `deep_selection.min_score` en `config/strategies/mid_large.json`. MELI entra a 2026-10-08 (85,2) y no hoy (84,4). RMD no es candidata hoy.
- **Caja neta.**
  - **Cuándo se aplica:** la empresa no declara deuda financiera (total, a largo o a corto plazo) ni gasto por intereses en ningún año de su serie, y tiene caja en el último balance.
  - **Cómo puntúa:** su deuda neta es la caja con signo negativo, y la curva de deuda neta la puntúa con 100 en los seis casos.
  - **Dónde está la regla:** `never_reported_debt_is_net_cash`, en la regla de apalancamiento de la política.
  - **FCFS, AROC y, hoy, KLAC** siguen igual. Declaran deuda, pero no tienen beneficio operativo en la serie.
  - **Test de caso conocido:** `tests/scoring/test_leverage_net_cash.py` toma Microsoft sin deuda y obtiene caja neta. La misma empresa con deuda en un solo año antiguo no obtiene caja neta.
  - **Detalle que añadí:** también exijo que no haya gasto por intereses, porque un gasto por intereses indica deuda aunque no esté etiquetada. No cambia ninguna de las seis.
- **ROIC.** El componente pasa a validado y su cobertura cuenta como la del resto. El score no se mueve, porque el ROIC ya puntuaba; solo sube la cobertura validada. Tras el ajuste, a 2026-10-08 quedan 71 empresas en HIGH, 1 en LIMITED y 2 en INSUFFICIENT; hoy, 78, 1 y 2. Ninguna empresa con score ≥ 85 se queda fuera de DEEP por cobertura. También se ha borrado el aviso «algunas entradas dependen de supuestos provisionales», que ya no es cierto.

**Limpieza:** se ha vaciado `data/runs/`: 67 ejecuciones antiguas, 227 MB, y el `INDEX.md` de la gobernanza vieja. Ningún test las usaba; las referencias de los tests están en `tests/fixtures/`. La carpeta queda vacía, porque es donde `federales run` deja sus resultados.

## Decisiones que tomé dentro del encargo (validadas)

Aprobaste aplicar todo como versión inicial y, en la revisión, aceptaste las nueve decisiones siguientes. Todas están en la configuración:

1. **CAGR:** de las dos fórmulas del diseño, la mezcla de CAGR a 3, 4 y 5 años (50/30/20 %). Encaja con los 6 años de la ventana y es la que usaba el laboratorio de V2.
2. **Estabilidad:** variabilidad del **margen** operativo, no del beneficio. El diseño hablaba de dispersión ponderada sin decir de qué; la del beneficio castigaba a las empresas que crecen.
3. **Conversión de caja:** se mantiene el denominador de beneficio operativo, no EBITDA como decía el diseño, para no cambiar dos cosas a la vez.
4. **Renormalización:** los pesos se reparten exactamente entre los años disponibles. El diseño daba a mano 45/30/25 % para tres transiciones, que no es la renormalización de 40/30/20; me quedé con la renormalización exacta.
5. **ROIC:** un año sin ROIC calculable cuenta como año sin creación de valor, como antes, para que un año de pérdidas no mejore la persistencia.
6. **Apalancamiento y dilución:** el diseño no decía cómo combinar las curvas nuevas con las de antes. Las he combinado al 50/50 (subpesos en la configuración); si una parte no se puede medir, cuenta la otra sola. Sale el bono de +10 por caja neta, porque la curva de deuda neta ya lo recoge.
7. **Deuda neta:** la del último trimestre según el filtro (fechada a la fecha de corte) o, si falta, la del último balance anual.
8. **Conversión incremental de V2:** se usan los filtros del diseño. No se puntúa si:
   - hay menos de 2 transiciones;
   - el crecimiento ponderado es negativo;
   - el crecimiento ponderado es inferior al 5 % anual de los ingresos de partida;
   - las adquisiciones explican más del 50 % del crecimiento.

   Esta es más exigente que la antigua: deja sin puntuar 7 de 74 empresas, como ADI por su caída de ingresos.
9. **Gobierno:** el 30 % de la concentración se reparte a partes iguales entre las dos piezas que quedan. La otra opción del plan era recuperar la frecuencia de pérdidas y la tensión de balance. El diseño más reciente las había dejado sin peso porque se solapan con el ROIC y con la caída de ingresos, así que no las recuperé.

## Tiempos

Equipo de 16 núcleos, mid/large offline a 2026-10-08 con `--facts-zip` archivado:

| Ejecución | Antes | Ahora |
|---|---|---|
| Completa | 1 min 12 s | 1 min 12 s |
| Repetida (caché) | — | 35 s |
| Small completa | — | 1 min 7 s |
| Online mid/large de hoy | — | 8 min 3 s (incluye la descarga del `companyfacts.zip` de 1,4 GB y los precios); small, después, 1 min 9 s |

## Pendiente o sin verificar

- **24 empresas no tienen gasto por intereses en su serie anual** (por ejemplo MELI y NOW): su apalancamiento se mide solo por la deuda neta.
- **2 empresas a 2026-10-08 (FCFS, AROC) y 3 hoy (FCFS, KLAC) pierden el componente de apalancamiento (6 puntos):** declaran deuda pero no tienen beneficio operativo en la serie. Es un problema de extracción de datos, fuera de esta fase.
- **El panel de estabilidad y la prueba del año malo** se midieron con la versión 3.0.0. Los dos ajustes que tocan el motor no cambian nada en el panel. La caja neta solo mueve un escalón fijo en seis empresas. El ROIC validado no cambia el score.
- **El panel de estabilidad** usa las candidatas de hoy y su capitalización de 2026-10-08 para todas las fechas (ver los límites del panel).
- **Código muerto:** el adaptador de scoring aún tiene una rama para emisores extranjeros que nunca se activa (esperaba un dato del sector que no llega). No cambia nada; lo anoto para una limpieza.

## Fuera de alcance (para el roadmap)

- Extracción de gastos por intereses y deuda en la serie anual (ver arriba).
- Los campos de cobertura «provisional» del resultado (`provisional_coverage` y similares) valen siempre 0; podrían quitarse del contrato en una limpieza.
- El estado de las dimensiones sigue siendo «PROVISIONAL» para todas, una etiqueta de la gobernanza antigua sin efecto en el cálculo.
- El coste de capital de referencia del ROIC (8,5 %) se decide con DEEP.
- Algunas plantillas de informes llevan escritos los umbrales de cobertura (por ejemplo «70 % - 85 %»): son solo etiquetas, que podrían leerse de la configuración.
- Textos de salida con etiquetas antiguas («SHADOW», «NOT_AUTHORIZED»…), hallazgo 33 del backlog.

## Propuestas para la sesión central

- **`PROJECT_MEMORY.md`, estado actual:**
  - política de scoring 3.1.0 (Opción C, curvas, crecimiento V2, pesos sin concentración, caja neta sin deuda declarada, ROIC validado);
  - selección para DEEP de hoy: 12 empresas con score ≥ 85 y cobertura HIGH (estrategia mid/large 1.5.0);
  - los emisores extranjeros quedan fuera explícitamente;
  - el universo incluye TXSE;
  - en la tabla de decisiones, que el umbral de DEEP sube de 80 a 85 (2026-11-21).
- **`ROADMAP.md`:**
  - marcar la Fase 0.6 como cerrada;
  - añadir al backlog la extracción de intereses y deuda en la serie anual, y del beneficio operativo de FCFS, AROC y KLAC.

## Git

Commits en `main`, uno por pieza:
- los tres pendientes de la 0.5;
- la Opción C;
- las curvas;
- el crecimiento V2;
- los pesos;
- los tests;
- el cierre;
- los tres ajustes de la revisión: umbral 85, caja neta y ROIC validado;
- esta actualización.

Auditoría aprobada; push a `origin/main` hecho al cerrar.
