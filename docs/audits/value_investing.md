# Auditoría de cierre — Estrategia `value_investing` (FAST + DEEP)

Fecha: 2026-11-28 · Rama: `main` (sin push) · Corte de referencia: **2026-11-22** · Estrategia FAST: `VALUE_INVESTING 2.0.0` · Perfil DEEP: `VALUE_INVESTING 1.2.0` (`config/deep.json 3.0.0`).

---

## 1. Objetivo y estado de cumplimiento

Construir de punta a punta la estrategia `value_investing` de `federales` —filtro, puntuación y selección en FAST, más análisis documental, valoración prudente, detección de trampas de valor y ficha de una página en DEEP— completamente desacoplada por configuración (`config/strategies/value_investing.json` y `config/deep_strategies/value_investing.json`), sin lógica específica de ninguna estrategia incrustada en Python.

| Criterio de éxito | Estado | Verificación |
|---|---|---|
| Estrategia FAST definida solo en configuración (`v2.0.0`) | **Cumplido** | Ejecución offline completa sobre el corte `2026-11-22` (`5.919` emisores → `937` universo → `546` supervivientes → Top-15). |
| Cada parámetro de FAST tiene efecto real y ninguna métrica desconocida pasa en silencio | **Cumplido** | `tests/scoring/test_engine.py::test_every_score_parameter_has_an_effect[value-investing]` en verde. |
| Motor DEEP desacoplado de las estrategias (`config/deep_strategies/*.json` + prompts) | **Cumplido** | El código Python no contiene nombres de estrategia ni interruptores específicos de `value_investing`; perfil `1.2.0` validado con tests. |
| Ficha DEEP de 1 página comprensible, narrativa y con todas las cifras trazadas a Python | **Cumplido** | Regeneradas de punta a punta `DECK`, `ANF` y `FHI` (`data/deep/2026-11-22_value-investing/{DECK,ANF,FHI}.md`, `detalle/*.md` y HTML). |
| Contraste de crecimiento a ciegas por 3 vías + crecimiento terminal anclado a datos | **Cumplido** | 3 vías ciegas (`abajo arriba`, `curva S sectorial SEC`, `análogos históricos FF48`) y terminales diferenciados (`DECK` 1,0/2,4/3,0 %, `ANF` 0,8/2,2/2,8 %, `FHI` 1,0/2,5/3,2 %). |
| Lenguaje de análisis, nunca asesoramiento financiero | **Cumplido** | Validador automático en DEEP prohíbe «comprar»/«vender» y exige «cumple los criterios» / «rango de valor estimado». |
| Suite de tests | **Cumplido** | **244 passed** (`pytest -q`, 0 fallos) + **111 passed** en `tests/deep` tras el último ajuste puntual en `src/deep/tracking.py`. |

---

## 2. Resumen de cambios aplicados en `value_investing`

### FAST (`VALUE_INVESTING 2.0.0`)

1. **Mandato por caja de mantenimiento** (`config/strategies/value_investing.json`):
   - Beneficio operativo TTM `> 0`.
   - Margen de caja de mantenimiento TTM (`OCF − min(capex, D&A) − SBC`) `> 0 %` y positivo en al menos el `80 %` de los últimos 5 ejercicios (en lugar de FCF bruto, para no castigar a empresas que invierten en expansión).
   - No estar encogiendo a 3 años (`CAGR ingresos 3a ≥ 0 %` o `CAGR FCF/acción 3a ≥ 0 %`) ni desplomándose en los últimos 12 meses (`crecimiento ingresos TTM ≥ −5 %`).
2. **Pilar de crecimiento (12 % de Calidad):**
   - Sustituye ventas por acción por **ventas totales** (`revenue_growth`, 30 %) + **FCF por acción** (`fcf_per_share_growth`, 25 %), junto a crecimiento reciente TTM (25 %) y tendencia del margen bruto (20 %). Así evita confundir recompras agresivas con crecimiento del negocio, sin dejar de premiar la creación de caja por acción.
3. **Valoración limpia (100 % de Valoración):**
   - Reconoce el **50 % de la I+D como inversión** (no como gasto perdido) y descuenta la remuneración en acciones (SBC).
   - 45 % valor sin crecimiento (`normalized_maintenance_fcf_rnd_to_ev` a tasa exigida del 9 %), 35 % beneficio operativo normalizado a 5 años + 50 % I+D / EV (`normalized_operating_income_rnd_to_ev`) y 20 % caja económica `(OCF − D&A − SBC + 0,5·I+D) / EV` (`economic_fcf_after_sbc_rnd_to_ev`), sustituyendo `gross_profit_to_ev`.
4. **Dos nuevas penalizaciones multiplicativas de disciplina de capital:**
   - `debt_funded_payout` (`debt_funded_payout_excess`, rampa `1,25 → 2,0`, factor `0,80`): castiga repartir más caja de la que entra cuando la deuda neta supera `1,5×` el beneficio operativo.
   - `chronic_underinvestment` (`reinvestment_to_da_ttm = (Capex + I+D) / D&A`, rampa `0,70 → 0,35`, factor `0,85`): castiga infrainvertir de forma crónica sin generar falsos positivos en empresas intensivas en I+D como `ADBE`.
5. **Desaturación de curvas detectada en la auditoría final:**
   - `fcf_per_share_growth` (techo ampliado a `+35 %`): el porcentaje de supervivientes con nota `100` baja del `41 %` al `16 %`.
   - `dividend_coverage` (techo ampliado a `7,0×`): el porcentaje con nota `100` baja del `43 %` al `21 %`.

### DEEP (`VALUE_INVESTING 1.2.0` + motor `3.0.0`)

1. **Desacoplamiento por configuración:** las 10 preguntas, la lista de comprobación por niveles de gravedad (6 señales críticas de trampa + 9 avisos), las 5 fortalezas calibradas, los 3 focos cualitativos (`product_concentration`, `volume_vs_price`, `internal_catalyst`) y los guiones de redacción viven en `config/deep_strategies/value_investing.json` y `config/deep_prompts/`.
2. **DCF inverso sensato en contracciones:** cuando el precio descuenta caída de ventas, calcula una tasa anual sostenida a 5 años en lugar de forzar una caída artificial extrema el primer año.
3. **Crecimiento a ciegas por 3 vías y terminal graduado:** cada vía (abajo arriba a 1–2 años, curva S del sector cotizado SEC a 5 años y análogos históricos FF48 + fase a 5 años) se estima por separado; se muestran la discrepancia y posibles síntomas de ruptura; el crecimiento terminal se gradúa suavemente según el sector y los análogos (normal hasta `2,5 %`, alcista hasta `3,2 %`), evitando colisiones artificiales entre empresas distintas.
4. **Ficha narrativa de 1 página:** mantiene la misma extensión y el 100 % del respaldo en Python, pero prioriza explicar la historia del negocio con 1–2 cifras clave por pregunta, sin jerga innecesaria ni repetir la tabla de escenarios; todo el desglose técnico permanece en `detalle/<TICKER>.md` y en los desplegables del HTML.

---

## 3. Verificación empírica

### 3.1. Corte actual (`2026-11-22`, ejecución offline `data/runs/2026-11-22_value-investing`)

- **Embudo:** `5.919` emisores totales → `5.467` con hechos SEC → `937` en el universo tras higiene (`4.313` excluidas por higiene, `337` por falta de datos) → **`546` supervivientes** (`271` excluidas por reglas económicas).
- **Perfil de las 15 seleccionadas para DEEP** frente a las `546` supervivientes:
  - Calidad mediana: **85,5** (vs 65,4 en supervivientes) · Valoración mediana: **95,4** (vs 56,2).
  - Valor sin crecimiento / EV mediano: **1,20** (cotizan de media por debajo de su valor prudente sin crecimiento, frente a `0,42` en supervivientes).
  - Rentabilidad operativa (+50 % I+D) / EV mediana: **12,7 %** (vs 5,2 %) · Caja económica / EV mediana: **11,0 %** (vs 4,1 %).
  - Rentabilidad total al accionista mediana: **8,8 %** (vs 3,4 %) · Crecimiento de ventas 3a mediano: **11,5 %** (vs 6,6 %).
  - Diversificación: 7 sectores (`BusEq 4`, `Shops 3`, `Other 3`, `Manuf 2`, `Money 1`, `Durbl 1`, `Hlth 1`).

| Puesto | Empresa | Calidad | Valoración | Combinada | Pilares (P / R / S / G / C) | Penalizaciones |
|---:|---|---:|---:|---:|---|---|
| 1 | **DECK** | 95,6 | 96,2 | 95,8 | 95 / 97 / 98 / 94 / 91 | ninguna |
| 2 | **V** | 95,1 | 96,7 | 95,7 | 96 / 95 / 94 / 97 / 94 | ninguna |
| 3 | **ADBE** | 91,1 | 97,4 | 93,2 | 92 / 95 / 86 / 85 / 95 | ninguna |
| 4 | **ANF** | 87,5 | 93,8 | 89,6 | 91 / 87 / 98 / 81 / 61 | ninguna |
| 5 | **HRB** | 85,8 | 95,7 | 89,2 | 85 / 93 / 91 / 61 / 87 | ninguna |
| 6 | **META** | 87,9 | 90,3 | 88,7 | 92 / 92 / 71 / 94 / 91 | ninguna |
| 7 | **SFM** | 85,2 | 95,0 | 88,5 | 75 / 90 / 98 / 83 / 82 | ninguna |
| 8 | **FHI** | 85,5 | 94,5 | 88,5 | 77 / 93 / 95 / 79 / 82 | ninguna |
| 9 | **CRUS** | 83,5 | 97,5 | 88,2 | 74 / 92 / 88 / 75 / 95 | ninguna |
| 10 | **GNTX** | 82,5 | 98,4 | 87,8 | 63 / 95 / 95 / 82 / 85 | ninguna |
| 11 | **UTHR** | 87,2 | 86,9 | 87,1 | 85 / 97 / 87 / 68 / 92 | ninguna |
| 12 | **MLI** | 85,4 | 89,7 | 86,9 | 81 / 90 / 89 / 80 / 85 | ninguna |
| 13 | **DBX** | 82,3 | 95,4 | 86,7 | 92 / 77 / 81 / 59 / 100 | ninguna |
| 14 | **MELI** | 82,4 | 92,1 | 85,7 | 82 / 83 / 72 / 89 / 100 | ninguna |
| 15 | **INCY** | 79,8 | 96,4 | 85,3 | 89 / 77 / 70 / 87 / 68 | ninguna |

### 3.2. Comprobación histórica sobre cortes pasados (`2021–2024 → nov-2026`, `v2.0.0` real)

Ejecución de `config/strategies/value_investing.json` (`v2.0.0`) sobre los cuatro cierres anuales de 2021 a 2024 con precios históricos ajustados por dividendos y desdoblamientos (con la limitación conocida de que el universo base es el actual, por lo que existe sesgo de supervivencia; sirve como comprobación relativa entre versiones y frente al índice `SPY`):

| Corte | Supervivientes | Top-15 `v2.0.0` (anualizado a nov-2026) | `SPY` (mismo periodo) | Diferencia | Ejemplos destacados del Top-15 |
|---|---:|---:|---:|---:|---|
| `2021-12-31` | 499 | **+9,6 %** | +9,3 % | +0,2 pts | `WSM` (+23 %), `VRTX` (+19 %), `GRMN` (+17 %), `V` (+14 %), `META` (+11 %) |
| `2022-12-31` | 452 | **+23,4 %** | +17,8 % | +5,6 pts | `META` (+49 %), `LRCX` (+47 %), `EXEL` (+43 %), `WSM` (+42 %), `KLAC` (+38 %), `AMAT` (+35 %) |
| `2023-12-31` | 432 | **+15,4 %** | +15,0 % | +0,3 pts | `TPR` (+53 %), `EXEL` (+41 %), `MO` (+33 %), `CSCO` (+26 %), `AMAT` (+25 %), `CROX` (+19 %) |
| `2024-12-31` | 464 | **+8,4 %** | +10,2 % | −1,8 pts | `EXEL` (+42 %), `AMAT` (+40 %), `CROX` (+20 %), `ULTA` (+20 %), `NTAP` (+20 %); lastres: `DKS` (−23 %), `LOPE` (−20 %) |
| **Resumen** | — | **Media 4 cortes: +14,2 % · Rebalanceo anual: +15,8 %** | **Rebalanceo: +9,3 %** | **+6,5 pts/año** | 15 trampas vs 16 grandes ganadoras; **29** entradas con I+D ≥ 5 % (frente a 12 en `v1.1.0`). |

### 3.3. Fichas DEEP regeneradas (`2026-11-22_value-investing`)

| Empresa | Precio | Valor sin crecer | Riesgo de trampa | Fortalezas | Terminales (B / N / A) | Valor normal | Rent. implícita ponderada |
|---|---:|---:|---|---|---|---:|---:|
| **FHI** | 57,86 $ | 57,02 $ | bajo (0/6 críticas rojas) | 4/5 | 1,0 % / 2,5 % / 3,2 % | 96 $ | **13,2 %** |
| **DECK** | 77,94 $ | 93,12 $ | bajo (0/6 críticas rojas) | 3/5 | 1,0 % / 2,4 % / 3,0 % | 122 $ | **12,7 %** |
| **ANF** | 137,92 $ | 127,91 $ | bajo (0/6 críticas rojas) | 3/5 | 0,8 % / 2,2 % / 2,8 % | 213 $ | **12,5 %** |

---

## 4. Auditoría técnica de calidad de datos, cobertura y fallos silenciosos

### 4.1. Cobertura y distribuciones en FAST (`546` supervivientes)

- **Valoración:** los tres yields cubren `545/546` supervivientes (**99,8 %**).
- **Nuevas penalizaciones:** funcionan en rangos sanos:
  - `debt_funded_payout`: evaluada en `546/546` (`100 %`), se activa en `57` (**10,4 %**, ej. `ORLY`, `MSCI`, `AAON`, `ACI`, `MAS`).
  - `chronic_underinvestment`: evaluada en `544/546` (`99,6 %`), se activa en `105` (**19,2 %**, ej. `IT`, `CTSH`, `AOS`, `AYI`, `KTB`, `EME`), sin falsos positivos en software con I+D como `ADBE`.
- **Saturaciones y anomalías detectadas (pendientes de valoración del usuario):**
  1. **`resi.revenue_drawdown` saturada:** el **51 %** de las supervivientes saca exactamente `100` (y el `64 %` ≥ `95`), y en la auditoría 2021–2024 mostró correlación negativa con la rentabilidad posterior (`ρ = −0,138`), porque no haber caído nunca en 5 años suele coincidir con máximos de ciclo. No se ha modificado en `v2.0.0` al ser una decisión metodológica.
  2. **`Pen.low_f_score` inactiva en la práctica (`0/546`, `0,0 %`):** ninguna empresa que supere el mandato de beneficio operativo y caja de mantenimiento positivos llega a tener `piotroski_f_score ≤ 2`. Es inocua pero redundante en esta estrategia.
  3. **`shar.dividend_cuts` (`91 %` con nota `100` entre pagadoras):** comportamiento intencionado (guardarraíl binario: 0 recortes = 100, 1 = 35, 2+ = 0).
  4. **Cobertura de margen bruto (`431/546`, `78,9 %`):** el 21 % de supervivientes (servicios y gestoras como `FHI`, `V`, `HRB`, `IT`, `ANF` en XBRL) no declaran coste de ventas; `missing: reweight` lo absorbe sin penalizarlas.
  5. **Penalizaciones de integridad documental (`155/546`, `28,4 %` evaluadas):** las `391` supervivientes restantes figuran como `NO_EVIDENCE` porque faltan las descargas documentales de integridad (`restatement`, `material_weakness`, `adverse_icfr`, `late_filing`) en el corte offline; del mismo modo, el contraste con el 10-K se saltó en `META`, `UTHR` y `V` por falta de descarga previa de estados financieros.

### 4.2. Rechazos por `DATA_QUALITY` (`337` empresas) y brechas XBRL concretas

Causas principales en `filter.json`:
- **Capitalización ausente** (`market_cap missing`): múltiples casos con `NOT_POINT_IN_TIME_VERIFIED` (`55`) o `INSUFFICIENT_MULTI_CLASS_DATA` (`14` directas y más combinadas) en emisores con varias clases de acciones sin conteo completo por clase.
- **Beneficio operativo ausente** (`41` empresas, ej. `AA` — Alcoa — no declara `OperatingIncomeLoss` ni cuadra por derivación).
- **Capex / caja de mantenimiento ausente o desactualizada** (`43` sin ≥ 3 años fiscales de caja de mantenimiento y `22` sin `capex` TTM):
  - **`ABNB` (Airbnb):** dejó de usar la etiqueta `PaymentsToAcquirePropertyPlantAndEquipment` después de septiembre de 2023.
  - **`NEE` (NextEra Energy)** y otras eléctricas: declaran la inversión con etiquetas propias de extensión de empresa (`nee:*`), que `companyfacts.zip` de la SEC excluye.
  - **`WTRG`:** declara `capex` en sus 10-K hasta 2025, pero dejó de desglosarlo trimestralmente; `metrics.py` tiene respaldo anual para `D&A`, pero no para `capex`.

### 4.3. Auditoría de DEEP y fallos silenciosos encontrados

- **Cobertura de señales en BD (`73` señales pedidas por el perfil):** tras regenerar `DECK`, `ANF` y `FHI`, las `12` nuevas señales de `value_investing` (`roic_ttm`, `roic_5y_min`, `fcf_margin_vs_3y`, `net_debt_to_fcf`, `debt_funded_payout_ratio`, `goodwill_to_assets`, `sbc_to_fcf_ttm`, `dio_days_change`, `interest_coverage`, `operating_margin_5y_min`, `operating_margin_5y_std`, `revenue_cagr_3y`) quedan todas pobladas en la base de datos. La única señal en `0/5` (`reverse_dcf_half_life`) **no es un fallo**: por diseño solo existe cuando el precio descuenta crecimiento positivo, y las empresas baratas de `value_investing` descuentan contracción.
- **Fallos silenciosos corregidos en esta tarea:**
  1. `src/deep/report.py` (línea 767): las objeciones de la antítesis salían impresas como `None → bajista` en `detalle/FHI.md` cuando el modelo usaba la clave `objection` en lugar de `claim`/`text`. Corregido.
  2. `src/deep/tracking.py` (líneas 384–387): `recalculate_return()` recalculaba la rentabilidad implícita al precio nuevo sin pasar el `terminal_growth` específico de cada escenario a `V.implied_return()`, perdiendo el anclaje graduado al hacer `deep check`. Corregido.
- **Fallo silencioso abierto en el seguimiento (`src/deep/tracking.py`, líneas 620–628):**
  - `federales deep check` ya evalúa sobre informes nuevos las reglas de invalidación de la empresa, los hitos positivos de confirmación (`confirm`), las señales de rumbo por escenario (`bear`/`base`/`bull`) y la desviación trimestral del camino esperado.
  - **Sin embargo**, las señales de la lista de trampa de valor (`has_amber_or_red`) **no se recalculan** con los nuevos trimestres: lee los colores guardados del día del análisis original (`SELECT name, color FROM signal WHERE analysis_id=?`), mezcla señales críticas con avisos menores y las topa en nivel 1. Queda pendiente de la decisión del usuario sobre el rediseño en dos capas (ver sección 6).

---

## 5. Tests ejecutados

- Suite completa: `python -m pytest -q` → **244 passed** en 214 s (0 fallos, 0 saltados).
- Tests de métricas nuevas (`tests/financials/test_extraction_and_catalog.py`): **19 passed**.
- Tests de DEEP (`tests/deep`) tras el arreglo de `tracking.py`: **111 passed** en 1,80 s.

---

## 6. Decisiones pendientes y puntos fuera de alcance (para el roadmap)

### Decisiones para validar antes de cerrar y publicar (`push`)

1. **Seguimiento en dos capas en `federales deep check`:** activar el recálculo de las 6 señales críticas de la estrategia sobre los nuevos informes (capa 1, red de seguridad automática) combinado con las reglas específicas de invalidación, hitos positivos y rumbo por escenario de cada empresa (capa 2), corrigiendo el fallo de `src/deep/tracking.py:620-628`.
2. **Saturación de `resi.revenue_drawdown` (51 % en nota 100) y penalización `low_f_score` (0 % de disparo):** decidir si se mantienen así en `v2.0.0` o se ajustan/eliminan en una revisión menor.
3. **Permiso para `git push` a `origin`** tras revisar esta auditoría y las fichas regeneradas.

### Fuera de alcance detectado (propuestas para la sesión central / `ROADMAP.md`)

- **Respaldo anual de `capex_ttm` en `src/financials/metrics.py`** (como ya existe para `D&A`), para evitar falsos `STALE` en empresas que solo desglosan capex en el 10-K (`WTRG`).
- **Cobertura de integridad documental y contraste 10-K:** ejecutar `federales fetch` de señales de integridad y estados 10-K para las supervivientes sin evidencia (`391/546` en integridad; `META`, `UTHR`, `V` en contraste 10-K) antes de tomar decisiones sobre el Top-15 completo.
- **Ampliación del contraste 10-K:** revisar avisos de deuda financiera en `INCY` y `SFM`.
- **Actualizar `PROJECT_MEMORY.md` y `ROADMAP.md` (sesión central):** marcar `value_investing` (`FAST v2.0.0` + `DEEP 1.2.0`) como cerrada una vez aprobada esta auditoría.
