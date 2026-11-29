# Auditoría de cierre — Fase 1.5: recuperación de empresas perdidas por datos e higiene

Fecha: 2026-11-29 · Rama: `main` · Corte de datos: `2026-11-22` (offline, frente a la ejecución de referencia del mismo corte).

## 1. Objetivo y cumplimiento

Objetivo (`docs/project/prompts/fase1_5_higiene.md`): recuperar las empresas estadounidenses válidas que FAST perdía por datos y sacar de la higiene lo que no debía entrar, para `value_investing` y para la futura estrategia small.

| Estrategia | Universo | Pasan el filtro | Sin dato (`DATA_QUALITY`) | Selección para DEEP |
|---|---|---|---|---|
| `value_investing` 2.1.0 | 937 → 968 | 546 → 636 | **337 → 34** | sale `V`, entra `EXEL` |
| `small_cap` 3.1.1 | 897 → 906 | 105 → 119 | **297 → 50** | entran `TWFG`, `CSTM`, `GEL`; salen `ADEA`, `REZI`, `QNST` |
| `mid_large` 3.1.1 | 937 → 968 | 216 → 229 | **388 → 161** | igual |

`mid_large` solo cambia por los datos nuevos; ningún cambio de método. La única regla de mandato modificada es la de `value_investing` (crecimiento y caja negativa, decisiones del usuario).

## 2. Qué se arregló, por causa

| Causa del diagnóstico (194 empresas operativas) | Arreglo | Ejemplos | Resultado en `value_investing` |
|---|---|---|---|
| A. Precio no descargado (30) | Reintento una a una de las cotizaciones que Yahoo no devuelve en bloque | ACN, TT | entran 2, fuera por tamaño 23, fuera por mandato 5 |
| B. Clases y salidas a bolsa (76) | Acciones por clase de la portada del último informe; cada clase cotizada a su precio, las demás al de la cotizada (1:1) | CVNA, LEN, FWONA, STZ, TKO | entran 8, mandato 14, tamaño 40, sin dato 14 |
| C. Beneficio operativo (38) | Suma de líneas con reestructuración, cargos especiales e I+D adquirida si cuadra con el beneficio antes de impuestos; si no, antes de impuestos − no operativos + intereses; marcado | LLY, JNJ, EMR, BKR, MTD, PPG, CLX | entran 25, mandato 3, sin dato 9 |
| D. Capex (26) | Etiqueta por periodo; etiquetas propias por patrón (sumadas si la empresa la parte en líneas); 12 meses con el acumulado del año si falta un 10-Q; sin capex, amortización (marcada) | NEE, XEL, D, URI, ABNB, EIX | entran 24, mandato 2 |
| E. Historia corta (14) | Crecimiento a 3 años, o con 2–3 ejercicios cuando no hay más historia | CRH, SN, CLS, JHX | entran 14 |
| F. Caja negativa (4) | Se reclasifica como fallo del mandato (`if_non_positive`) | OGE, TXNM, BKH, MDU | `ECONOMIC` 4 |
| G. Casos sueltos (6) | Participaciones de comanditarias, acciones = neto / BPA | CQP, SIRI, LYB | entran 2, mandato 2, sin dato 2 |

Fuente nueva: `federales fetch xbrl` lee el XBRL de los propios informes (último 10-K, el anterior y los 10-Q posteriores) de las empresas que se quedan sin dato: etiquetas propias, acciones por clase de la portada y los 10-Q que no llegan a companyfacts (EIX, IDACORP, Cardinal Health). La ejecución en línea lo hace sola entre dos pasadas del filtro.

Imputaciones añadidas, todas marcadas en la nota del dato: beneficio antes de impuestos = neto + impuestos (CASY), acciones diluidas = neto / BPA diluido, crecimiento interanual con el periodo comparativo del propio informe (SharkNinja, Medline, FedEx), primer trimestre del ejercicio como acumulado del año (Cardinal Health), ingresos netos de intereses de los brokers, ingresos de las eléctricas (`RegulatedAndUnregulatedOperatingRevenue`).

## 3. Higiene: vehículos y financieras (`config/sectors.json` 3.1.0)

- **Salen** por higiene (en `value_investing`): 16 SPAC sin SIC 6770 (nombre «Acquisition Corp» y sin ingresos), 29 fondos (trusts de oro y cripto con SIC 6221, BDC y fondos cerrados con SIC 6726 o sin SIC), 5 REIT con otro SIC (INVH, TRNO, HPP, OPI, UE: inmuebles del Schedule III ≥ 50 % del activo). Perfil nuevo `FUND`, excluido en las tres estrategias.
- **Brokers con balance bancario → banco** (margen de intereses ≥ 10 % de los ingresos y activo ≥ 7× el patrimonio): MS, GS, IBKR, RJF, VIRT. Los mercados (CME, ICE) no caen. Aprobado por el usuario.
- **Aseguradoras dentro de otro SIC → aseguradora** (primas ≥ 10 % de los ingresos o reservas de pólizas ≥ 2 % del activo): APO, KKR, AMP, EQH, ACT, HGTY, ARX.
- **Corredores de seguros que no suscriben → entran**: AON, MRSH, AJG, WTW, BRO, RYAN, CRVL (7 nuevos en `value_investing`).

## 4. Contraste del beneficio operativo calculado

Se ocultó la línea en empresas que sí la publican y se comparó el cálculo con su 10-K:

| Empresa | Método | Publicado (M$) | Calculado (M$) | Desvío |
|---|---|---:|---:|---:|
| AAPL | líneas | 158.063 | 158.063 | 0 % |
| CAT | líneas | 11.151 | 11.151 | 0 % |
| HD | líneas | 20.890 | 20.890 | 0 % |
| MMM | líneas | 4.629 | 4.629 | 0 % |
| UNP | líneas | 9.846 | 9.846 | 0 % |
| ADBE | líneas | 8.706 | 8.706 | 0 % |
| KO | hacia atrás | 13.762 | 13.762 | 0 % |
| BA | hacia atrás | 4.281 | 4.248 | −0,8 % |
| PG | líneas | 19.748 | 17.648 | −10,6 % |
| DIS | hacia atrás | 19.728 | 14.212 | −28 % |

En 206 supervivientes de `mid_large`: mediana del desvío 0 %; el 72 % a menos del 5 % y el 78 % a menos del 10 % del beneficio operativo publicado; el 10 % peor se aparta un 29 % o más. **No sirve** cuando los resultados no operativos usan etiquetas que el catálogo no reconoce (participadas, pensiones o intereses cobrados con otro nombre: DIS, INTC, GATX). Bajar la tolerancia de reconciliación del 2 % al 0,5 % no mejora el resultado, así que se mantiene la vigente.

## 5. Empresas con varias clases: ¿trabajar solo con una?

120 empresas con varias clases en los universos de `value_investing` y `small`. La clase mayor supone, en la mediana, el **78 %** del valor; en 54 menos del 75 % y en 5 menos de la mitad (GOOGL 48 %, OWL 44 %, LCLN 37 %). Trabajar solo con una clase no es posible sin error: los beneficios, la caja y la deuda son de toda la empresa, así que la capitalización tiene que serlo también. Con una sola clase, Visa valía 189.000 M$ en vez de 722.000 M$ y parecía 3,8 veces más barata; con la mediana, las empresas multiclase parecerían un 28 % más baratas. Lo que sí se hace es usar el precio de la clase cotizada para las que no cotizan, que equivale a «trabajar con una clase» aplicada a todas las acciones. Controles: una fila que es el total de las demás no se suma (BLK) y una portada imposible se descarta (SKYD: 5.013 M de acciones frente a 1.125 M diluidas).

## 6. Mantenimiento: empresas sin dato a lo largo del tiempo

Propuesta del usuario: almacenar las empresas descartadas por `DATA_QUALITY` en cada ejecución y, al pasar un umbral, revisarlas con un LLM que categorice los errores. Implementado (`src/financials/health.py`, `config/data_health.json`, `federales health --run-dir R [--review]`):

1. **Cada filtro completo** guarda sus casos en `data/federales.db` (tablas `data_quality_case` y `data_quality_run`), cada dato que falta con una categoría determinista (precio, clases, historia corta, informe ausente, etiqueta cambiada, beneficio operativo, capex, acciones, inverosímil, otros).
2. **Frente a la ejecución anterior** de la misma estrategia: casos nuevos y **regresiones** (empresas que se medían y ya no), la señal habitual de que una empresa cambió de etiqueta.
3. **Umbral** (`review_when`): 5 regresiones, 25 casos nuevos o una categoría que crece un 25 % (mínimo 8 casos). Entonces se prepara la revisión con LLM (API o skill `deep-llm`): cada caso con su nota y las etiquetas reales de los últimos informes de la empresa que podrían contener el dato. El LLM categoriza, explica y propone (`add_tag`, `custom_pattern`, `imputation`, `leave_out`) citando solo esas etiquetas; se valida y se escribe en `data_quality.md` de la ejecución. **Nada se aplica automáticamente**: cada cambio de `config/financial_data.json` lo aprueba el usuario y sube la versión.

Verificado con la referencia y la ejecución nueva: las categorías bajan de 337 a 34 empresas y la revisión por la skill propuso dejar fuera a FingerMotion por falta de precio, citando una etiqueta real.

## 7. Lo que sigue sin dato en `value_investing` (34) y en qué etapa

Todas quedan en el filtro, como `DATA_QUALITY`:

| Motivo | Empresas | ¿Imputable? |
|---|---|---|
| Salida a bolsa o escisión sin un año completo de informes | HONA, SPCX, CBRS, INIO, LFTO, MAIR, MBGL, MWH, OCTV, ARXS, JMKE, PS | Solo anualizando el acumulado del año; no recomendado. Entran con su primer 10-K |
| No cotiza acción ordinaria | CHSCL (preferentes), CTGG (bonos de Qwest), TVE | No: deberían salir por higiene (propuesta pendiente) |
| Beneficio operativo no calculable | CNK, DPC, PIPR, TXT, VAC, VYLR | Solo con etiquetas propias de resultados no operativos |
| Acciones solo por clase | STZ, CQP, VSNT, FWONA | Con la portada como serie histórica (no disponible) |
| Presentan tarde o no tienen precio | HUBG, TONT, IPWR, FNGR | No |
| Historia para la regla del 80 % | FPS, SKYD | No: dos ejercicios |
| Otros | FERG (cambio de ejercicio), MRP (sin capex), SF (capitalización) | No |

## 8. Verificación

- Tests: suite completa en verde, **280 tests**. Casos reales pequeños: LLY y JNJ (beneficio operativo), NEE y EIX (capex y 12 meses), CVNA, LEN, BLK y SKYD (clases), CRH (historia anual), SharkNinja (interanual), STZ (acciones), una SPAC sin SIC 6770, INVH (REIT), MS y CME (brokers), AON y EQH (corredores), OGE (caja negativa), y los casos de mantenimiento.
- Ejecución completa offline de las tres estrategias al 2026-11-22 y contraste 10-K de los seleccionados (descargado: META, UTHR y V ya contrastadas; INCY y SFM con aviso de deuda, como antes).
- Cambios de selección explicados: `value_investing` (Visa estaba infravalorada en capitalización ×3,8; EXEL sube del 16 al 15) y `small` (tres empresas recuperadas entran en los puestos 1, 5 y 6). **Pendientes de la aprobación del usuario.**

## 9. Pendiente y fuera de alcance

- **Instantánea de precios del 22-11 regenerada** (57 cotizaciones nuevas y los precios de las otras clases cotizadas); Yahoo revisó 5 precios y 86 volúmenes respecto a la original.
- **1.5.3 del roadmap** (descargas documentales de integridad de los 391 supervivientes sin evidencia) no estaba en el mandato de esta fase y sigue pendiente.
- Ratio de conversión de las clases sin cotizar: se asume 1:1 y se marca (Visa B/C convierten a más).
- Fuera de alcance: XChange TEC (XHG) con una capitalización imposible de 86.000 M$; el perfil cíclico incluye todo el SIC 49 (eléctricas y residuos como cíclicas), anotado para rehacer la estrategia small.
- Propuestas a la sesión central: roadmap (1.5.1, 1.5.2 y 1.5.4 hechos; 1.5.3 pendiente; mantenimiento con `federales health`) y memoria (las decisiones B–F y las de brokers y corredores).
