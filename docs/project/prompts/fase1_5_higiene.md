Vas a ejecutar la **Fase 1.5** de federales: recuperar las empresas estadounidenses válidas que FAST pierde por datos, y sacar de la higiene lo que no debería entrar. Sirve para `value_investing` y deja preparada la futura estrategia small (las micro, por debajo de 300 M$, quedan fuera).

## Contexto

Lee `AGENTS.md`, `docs/project/PROJECT_MEMORY.md`, `docs/project/ROADMAP.md` (Fase 1.5) y `docs/strategies/value_investing.md`. El autor no lee el código: explica todo con empresas concretas.

**Diagnóstico** (ejecución `data/runs/2026-11-22_value-investing`, revisado el 2026-11-28; lista completa en `data/higiene/empresas_descartadas_2026-11-22.csv`).

Fuera del universo hay 337 empresas por `DATA_QUALITY`. Se reparten así:
- 77 vehículos o financieras que deberían caer en la higiene;
- 66 micro;
- **194 empresas operativas recuperables:** 103 de ≥ 3.600 M$, 37 de 300 a 3.600 M$ y 54 sin tamaño calculable.

La exclusión por tamaño se ha comprobado frente a ingresos y beneficio, y no esconde empresas grandes mal medidas.

| Causa | Empresas | Ejemplos |
|---|---|---|
| A. Precio no descargado (yfinance falló en bloque) | 30 | ACN, TT, TWLO, BAH, ENPH, APPF, OTTR |
| B. Acciones por clase o salidas a bolsa recientes: companyfacts descarta los datos desglosados por clase, y la portada de los emisores con varias clases no llega | 76 | CVNA, LEN, STZ, TKO, FWONA, COKE, UHAL, IMKTA, TR, GEF, FIG |
| C. Beneficio operativo no publicado, o con líneas de etiqueta propia | 38 | LLY, JNJ, EMR, CAH, FERG, BKR, MTD, PPG, CLX, IP, TXT |
| D. Capex: cambio de etiqueta (se queda con la antigua y la da por caducada) o etiqueta propia | 26 | NEE, FDX, URI, D, XEL, DAL, APP, ABNB |
| E. Historia de ingresos corta (antes extranjeras, escisiones, salidas a bolsa) | 14 | CRH, SHOP, CLS, JHX, ULS, SN, AMTM, VG |
| F. Caja negativa: no es un dato que falta, es el mandato | 4 | OGE, TXNM, BKH, MDU |
| G. Casos sueltos | 6 | ETR, SIRI, CQP, LYB, SKYD |

## Decisiones del usuario (2026-11-28)

1. **A:** reintentar una a una las cotizaciones que falten.
2. **B:** entran las empresas con varias clases. El valor de mercado suma todas las clases, y cada clase que no cotiza se valora al precio de la que cotiza.
3. **C:**
   - al reconstruir el beneficio sumando líneas, se incluyen las etiquetas de **reestructuración** y cargos especiales;
   - si aun así no cuadra, se calcula hacia atrás desde el beneficio antes de impuestos: **antes de impuestos − resultados no operativos + intereses** (cuando los intereses van en línea propia);
   - el valor queda **marcado como calculado**.
4. **D:**
   - en cada periodo se usa la etiqueta que lo informa: dos etiquetas para la misma variable no son un problema, y la más antigua no debe tapar a la más reciente;
   - se incluyen también las **etiquetas propias de capex** de las empresas.
5. **E:** se acepta el crecimiento con **al menos dos años** de historia anual.
6. **F:** se reclasifica como `ECONOMIC`.
7. **Higiene:** salen los vehículos que hoy no se detectan.
8. **Corredores de seguros:** entran.
9. **Gestoras:** entran **si sus datos son comparables con el resto de empresas** (ver la propuesta 4).

## Propuestas para lo que está en duda

Son las recomendaciones de la sesión central. Aplícalas y, donde se pida, presenta datos antes de cerrar.

1. **Clases de acciones (B).**
   - Las acciones de cada clase salen de la portada (`dei:EntityCommonStockSharesOutstanding` por clase) del XBRL del último 10-Q o 10-K, que DEEP ya sabe descargar y leer. Con caché, y una descarga por empresa afectada.
   - Si hay dos clases cotizadas (GOOGL/GOOG, FWONA/FWONK, LEN/LEN.B), cada una se valora a su precio.
   - Las que no cotizan (clase B, participaciones de Up-C canjeables) se valoran al precio de la que cotiza.
   - Si la empresa declara que una clase tiene distintos derechos económicos (una proporción de conversión distinta de 1), se aplica esa proporción. Si no se puede saber, se marca.
2. **Salidas a bolsa y escisiones (E).** El crecimiento anual se calcula con los ingresos anuales, incluidos los años comparativos que trae el 10-K, en lugar de exigir trimestres.
   - Una escisión suele traer 3 años de cifras en su primer 10-K, y una salida a bolsa, 2 o 3. **En la práctica, la mayoría se puede medir desde su primer 10-K.**
   - Antes de ese 10-K (solo hay 10-Q posteriores a la salida) no hay dos años completos, y la empresa sigue fuera.
   - Las que antes presentaban como extranjeras (CRH, SHOP, CLS, JHX) usan también los anuales de su 20-F o 40-F, si están en la misma norma contable.
3. **Etiquetas propias (C y D).** Companyfacts no incluye las etiquetas propias de cada empresa. Se leen del XBRL de los informes: el último 10-K y los 10-Q posteriores dan los 12 meses, y dos 10-K, con sus comparativos, dan 5 años.
   - Se buscan por patrones de nombre en `config/financial_data.json` (por ejemplo, terminaciones como `PurchasesOfPropertyAndEquipment`, `CapitalExpenditures`, `PurchasesOfRentalEquipment` o `RestructuringAndOtherSpecialCharges`), **no con una lista por empresa**.
   - Si una empresa sigue sin capex, la caja de mantenimiento usa la amortización, la opción prudente, y queda marcada.
4. **Gestoras y brokers: qué es «comparable».** Se mide con datos, no por SIC:
   - **Entran** las gestoras de comisiones y los mercados (BX, BLK, ARES, TPG, HLNE, BEN, CME, ICE…), cuyo beneficio operativo es como el de cualquier empresa de servicios.
   - **Fuera** quedan las que consolidan una aseguradora o sus fondos. Por ejemplo, APO con Athene y KKR con Global Atlantic: su balance y su resultado están dominados por ese negocio. Se detectan por etiquetas de seguro (por ejemplo `PremiumsEarnedNet` o `LiabilityForFuturePolicyBenefits`) o porque los activos consolidados de los fondos pesan mucho en el balance.
   - **Brokers con balance bancario** (MS, GS, IBKR, RJF, SF, JEF): al perfil de banco cuando el margen de intereses pesa mucho en los ingresos y el apalancamiento es bancario. Ojo: los mercados (CME, ICE) tienen balances enormes por las garantías de compensación y no deben caer por apalancamiento. **Presenta la lista con los dos indicadores y un umbral propuesto, y el usuario decide.**
5. **Corredores de seguros.** Se sacan del perfil de aseguradora los del SIC 6411 que no suscriben riesgo (AON, MRSH, AJG, BRO, WTW, ERIE, RYAN, CRVL). Con la misma prueba de etiquetas de seguro, los que sí suscriben riesgo (EQH) se quedan como aseguradoras. Las aseguradoras de salud (UNH, ELV, CI, HUM) siguen fuera por ahora: suscriben riesgo.
6. **Vehículos que hoy se escapan de la higiene.** Hoy caen por datos de casualidad. Con los arreglos C y D algunos entrarían, así que hay que excluirlos de verdad:
   - SPAC que no llevan el SIC 6770 (nombre «Acquisition Corp» sin ingresos);
   - fondos cotizados y trusts de materias primas o cripto (GLD, IBIT, FBTC…);
   - BDC y fondos cerrados (ARCC, MAIN, OBDC…; SIC 6726 o declaración de sociedad de inversión);
   - REIT con SIC distinto del 6798 (INVH, TRNO).
7. **Estrategia small.** El perfil cíclico incluye todo el SIC 49, de modo que eléctricas y empresas de residuos (WM, RSG) cuentan como cíclicas. No afecta a `value_investing`. Anótalo para cuando se rehaga la small; no lo cambies ahora.

## ¿Hay que cambiar FAST?

El motor no. Los arreglos están en los datos: el catálogo de `src/financials`, `config/financial_data.json`, la capitalización por clases, la descarga de precios y `config/sectors.json`. FAST trabaja con los valores calculados igual que con los publicados: tienen estado válido y una nota de origen («calculado: antes de impuestos − no operativos + intereses»). Esa nota se ve en el informe de sesgos y en la ficha de DEEP.

Lo que sí cambia en la configuración, con la versión incrementada:
- **el crecimiento con al menos dos años:** una métrica de crecimiento anual de 2 a 3 años sustituye a la de 3 años en `value_investing.json`;
- **los perfiles de `sectors.json`:** corredores de seguros, gestoras y brokers, y vehículos.

## Cómo se comprueba

- Tests de cada arreglo con casos reales pequeños: LLY y JNJ (beneficio operativo), XEL y NEE (capex), CVNA y STZ (clases), CRH (historia anual), una SPAC sin SIC 6770.
- **El beneficio operativo calculado se contrasta con el 10-K en 10 empresas.** Di cuánto se aparta y en qué casos no sirve.
- **Ejecución completa de las dos estrategias** frente a la de referencia del 2026-11-22. Por cada estrategia:
  - cuántas empresas pasan de `DATA_QUALITY` a dentro;
  - cuántas siguen fuera y por qué;
  - qué vehículos salen;
  - cómo cambian el universo y la selección de `value_investing`.

  **Una diferencia en la selección la aprueba el usuario.**
- `mid_large` y las demás estrategias solo cambian por los datos nuevos; ningún cambio de método.

## Paradas

1. **Arreglos baratos** (A, D por periodo con la amortización como respaldo, F, vehículos) y su efecto en números. Para y espera.
2. **C, B y E,** con el contraste del beneficio operativo y la lista de gestoras y brokers con sus indicadores. Para y espera.
3. **Ejecución completa, cambios de selección y auditoría de cierre** en `docs/audits/higiene_datos.md`.
