# Auditoría de cierre — Fase 6: Estrategias (`mid_large`, `small_cap`), Comparativa histórica y Probabilidades por empresa

Fecha: 2026-12-05  
Ámbito: tareas `6.0` a `6.3` del `ROADMAP.md` (estrategias `mid_large_compounder` y `small_cap_asymmetry`, arreglo definitivo de desdoblamientos, actualización de `src/macro/` v2.0.0, comparativa histórica conjunta `federales study compare v1.2.0`, pantalla `/track-record` en la web, recalibración y correcciones de DEEP v3.4.0, probabilidades por empresa Opción A y correcciones tras las pruebas reales).

---

## 1. Objetivo y verificación de cumplimiento

| Bloque | Qué se pedía | Estado y verificación |
|---|---|---|
| **6.0 Estrategia `mid_large_compounder` (compounders)** | Estudio histórico reproducible sin sesgo de supervivencia, motor FAST calibrado, perfil DEEP propio («el motor que se gasta») y casos de control. | **Cumplido.** `MID_LARGE_COMPOUNDER` en producción (`FAST v4.1.0`, puerta calibrada `80/75`; `DEEP v2.2.0`, tasa 10 %, `structural_fragilities` para concentración de producto/patentes, moda/outlets, educación/regulación, MLM y picos puntuales, fortalezas recalibradas empíricamente y retirada de `red_requires` en caída de margen bruto). Validada en 13 casos de control, `META 2022`, `ZM 2021` y corte vivo `DECK #19` (`deep-llm`). Ejecución DEEP definida como puntual/bajo demanda. |
| **6.0b Recuperación de escenarios en `value_investing`** | Activar `scenarios.recovery` con extremos conservadores y recalibrar fortalezas empíricamente. | **Cumplido.** `VALUE_INVESTING` (`FAST v2.2.0` puerta `90/80`; `DEEP v1.5.0`) con recuperación de escenarios y fortalezas limpias, validada en corte vivo `FHI #18` (`deep-llm`). |
| **6.0c Desdoblamientos de acciones** | Registro único reproducible de splits (`Yahoo + XBRL + reexpresiones SEC`) y retirada de `split_normalizer.py`. | **Cumplido.** `federales fetch splits` → `data/corporate_actions/splits.json`, corte previo a IPO, `config/financial_data.json v9`, retirada de código legado y ajuste entre cohortes en `src/study/panel.py` y `src/technical/bridge.py`. |
| **6.1 Estrategia `small_cap` (asimetría)** | Estrategia para small y micro caps (`50–4.400 M$`) incluidas prerrentables cerca del equilibrio, sobre estudio histórico reproducible (`IWM` / `SPY`), más perfil DEEP propio (tasa 11 %, asimetría y DCF inverso por margen implícito). | **Cumplido.** `SMALL_CAP_ASYMMETRY` en producción (`FAST v4.2.0`, puerta `80/75`, exclusión de REITs `6500/6510/6512/6513/6519/6552` y `RMR`, filtro anti-picos `revenue_growth_spike_ratio ≤ 2,5`, `exclude_sic_when` para biotecnológicas clínicas; `DEEP v2.2.0`, `reverse_dcf_implied_margin` extendido a margen inicial `≤ 5 %`, fortalezas recalibradas). Validada en 8 casos de control históricos y corte vivo `ACAD #20` (`deep-llm`). Queda como puntual/bajo demanda ejecutar 2 casos de control o candidatas adicionales si se desea. |
| **6.1b Actualización de `src/macro/` (`v2.0.0`)** | Adaptar el contexto Macro a las tres estrategias, añadir tipos cortos, crédito débil y termómetro interno FAST/DEEP. | **Cumplido.** `config/macro.json v2.0.0` con `DGS2`, dirección HY + `CCC OAS` + `NFCI`, pulso `SPY`/`QQQ`/`IWM`, fusión incremental de CSVs FRED y termómetro interno activo frente a `9 % / 10 % / 11 %`. |
| **Comparativa histórica conjunta (`v1.2.0`) y `/track-record` (7.1–7.2)** | Comprobar de forma 100 % mecánica y sin sesgo retrospectivo si las tres estrategias y su combinación baten a los índices de referencia, e integrarlo en el apartado 7 de la web. | **Cumplido.** `federales study compare` (`v1.2.0`, barrido semanal 2012–2026 con `yfinance`, fricción `15/40 pb`, `BIL` en liquidez y reglas de salida calibradas con `vProf` + SMA 40/50s). Cartera combinada: **18,4 %** anual (`A1`, pesos fijos) y **19,6 %** (`A2`, ponderación Macro) frente a **13,6 %** del `SPY`, caída máxima `−23,1 %`, Sharpe `0,97` y **99–100 %** de ventanas móviles de 5 años por encima del `SPY`. Pantalla `/track-record` (`src/study/track_record.py`) activa con gráficos interactivos, explicaciones metodológicas, Registro hacia adelante de las 5 fichas activas y base de calibración DEEP (12/12 módulos web listos). |
| **6.2 Probabilidades de escenarios por empresa (Opción A)** | Sustituir las probabilidades fijas `25/50/25` por probabilidades deterministas por empresa basadas en resiliencia e historial frente a la guía. | **Cumplido.** Implementado en `config/deep.json v3.4.0` (`valuation.dynamic_probabilities`) y `src/deep/numbers.py` (`scenario_probabilities`), integrado en `src/deep/run.py`, `src/deep/tracking.py` (`recalculate_return`, que alimenta Portfolio, Watchlist, Dinero nuevo y Diario) y `src/deep/report.py`. Acotadas (`bajista 15–45 %`, `alcista 10–35 %`, `normal ≥ 20 %`), suma exacta `100 %` y motivo trazable guardado en SQLite (`scenario.probability_basis`). |
| **6.3 Corrección de fallos técnicos y hallazgos de pruebas reales** | Resolver todos los fallos detectados al auditar DEEP y al ejecutar las 3 fichas reales en vivo. | **Cumplido.** Corregidos: extracción de `10-Q` MD&A (`documents.py`, `collect.py` con aviso de sección corta e invalidación automática de `reading` cuando cambia `text_sha256`), `reading_version(profile)` para no mezclar cuestionarios entre estrategias, `max_facts_per_chunk.skill = 30`, constantes de `growth.py` a `config/`, `tracking.py` con `business_model` real y recálculo completo de señales, veto estricto de 0 rojas en entrada de capa 1, aviso de margen en pico (con guardia cuando la mediana previa es `≤ 0`), deduplicación de extraordinarios con periodos solapados (`stated.one_offs`), orden de `scenario_range` con FCF negativo (`valuation.py`), `bear_start_cash` sumando inversiones a corto plazo (`capital._current_cash`), `reverse_dcf_implied_margin` en márgenes cercanos a cero (`≤ 5 %` en `small_cap`), `smell_test` sin `None` literal (`argue.py`), `_cache_tag` de `weekly.py` independiente de cambios solo de umbral, y retirada de un fichero sintético antiguo en `data/deep/queue/`. |

---

## 2. Verificación con pruebas y datos reales del repositorio

### Suite completa de pruebas
- Comando: `py -m pytest -q`
- Resultado: **`374 passed, 0 failed`** (`05:53`, incluyendo todas las pruebas unitarias, de integración, interfaz web FastAPI, estudio histórico y pruebas `local_data` sobre el universo y la base de datos reales).
- Nuevas pruebas añadidas al cierre de la fase:
  - `tests/deep/test_strategy_profiles.py::test_dynamic_scenario_probabilities_option_a_and_tracking_recalc`: desplazamiento determinista de probabilidades en empresa resiliente frente a frágil, límites y suma `1,00`, persistencia en SQLite y recálculo con probabilidades guardadas en `tracking.recalculate_return`.
  - `tests/deep/test_value_and_round7.py`: deduplicación de extraordinarios en periodos acumulados solapados (`3m/6m/9m` tipo `FHI`) preservando partidas distintas del mismo trimestre (tipo `DECK`), orden `low ≤ high` en `scenario_range` con FCF negativo, inclusión de `short_term_investments` en `capital._current_cash`, invalidación automática de `reading` en `collect()` al cambiar `text_sha256`, y formato `'sin dato'` en `smell_test`.
  - `tests/deep/test_tracking.py`: guardia del aviso de margen en pico cuando la mediana histórica de 5 años es negativa (transición desde pérdidas).
  - `tests/study/test_compare.py::test_weekly_cache_tag_ignores_threshold_and_version_only_bumps`: estabilidad de la clave de caché semanal ante cambios de umbral o versión informativa.

### Validación real de DEEP (`deep-llm`, corte `2026-11-22`) y Opción A
Se ejecutaron 3 análisis completos extremo a extremo sobre candidatas vivas (`61/61` fragmentos SEC leídos, `1.033` hechos y `218` datos estructurados verificados al 100 %, `0` fugas de marcadores en los 9 ficheros `.md`/`.html` generados):
- **`FHI` (`#18`, `VALUE_INVESTING`, precio `57,86 $`):** extracción del `10-Q` MD&A recuperada de `0 → 58` hechos (`24 → 23.251` tokens); rangos `43,25 / 90,84 / 137,25 $` (ponderado fijo `90,54 $`, rentabilidad implícita `12,9 %`). Con el arreglo de `stated.one_offs`, sus extraordinarios de FCP pasan de `5` partidas solapadas (`28,2 M$`) a **`2` partidas limpias de 9 meses (`10,8 M$` pre-impuestos / `8,0 M$` tras impuestos)**.
- **`DECK` (`#19`, `MID_LARGE_COMPOUNDER`, precio `77,94 $`):** rangos `52,39 / 110,16 / 165,80 $` (ponderado fijo `109,63 $`, `13,4 %`); diagnóstico de frenazo `incierto`, `structural_fragilities` completas (concentración de marca `alta`, moda/98 outlets `medio`, reembolso IEEPA `parcial`), conviviendo sin colisión con `DECK #14` (`VALUE_INVESTING`). Sus dos partidas IEEPA distintas del mismo trimestre (`−46 M$` y `−3 M$`) se preservan intactas (`−49,0 M$`).
- **`ACAD` (`#20`, `SMALL_CAP_ASYMMETRY`, precio `17,11 $`):** rangos `4,11 / 17,09 / 33,12 $` (ponderado fijo `17,85 $`, asimetría `−29 %`). Con los arreglos de cierre, su liquidez inicial en el test bajista pasa de `322,37 M$` a **`976,45 M$`** (coincidiendo exactamente con `net_debt = −976,45 M$`) y el DCF inverso por margen implícito muestra **`9,7 %`** en el año 5 (frente a `36,7 %` de margen operativo antes de I+D y `1,6 %` de margen FCF−SBC actual).

Impacto comprobado de las **probabilidades por empresa (Opción A)** sobre los 5 análisis activos en `data/federales.db`:

| Análisis | Estrategia | Probabilidades Opción A (Baj./Nor./Alc.) | Valor ponderado (25/50/25 → Opción A) | Motivo determinista |
|---|---|---:|---:|---|
| `#14 DECK` | `VALUE_INVESTING` | `21 % / 58 % / 21 %` | `117,25 $ → 117,96 $` | 1 crítica ámbar, margen estable (`3,2 %`), guía `8/8` |
| `#15 ANF` | `VALUE_INVESTING` | `23 % / 54 % / 23 %` | `203,73 $ → 204,47 $` | Guía `5/5`, `1/5` fortalezas |
| `#18 FHI` | `VALUE_INVESTING` | `25 % / 54 % / 21 %` | `90,54 $ → 88,69 $` | Margen estable (`3,0 %`), `1/5` fortalezas |
| `#19 DECK` | `MID_LARGE_COMPOUNDER` | `23 % / 58 % / 19 %` | `109,63 $ → 107,44 $` | 1 crítica roja, margen estable (`3,2 %`), guía `8/8` |
| `#20 ACAD` | `SMALL_CAP_ASYMMETRY` | `35 % / 44 % / 21 %` | `17,85 $ → 15,91 $` | 1 crítica roja, 1 crítica ámbar, margen volátil (`28,1 %`) |

---

## 3. Decisiones cerradas y sin dependencias nuevas

- **Cero dependencias nuevas:** todo el estudio histórico, `/track-record`, DEEP v3.4.0 y las probabilidades dinámicas operan sobre las dependencias ya fijadas en `pyproject.toml`.
- **Decisiones metodológicas aprobadas por el usuario:**
  - Puertas FAST en producción: `value_investing` (`90/80`), `mid_large` (`80/75`), `small_cap` (`80/75`, sin REITs y anti-picos `≤ 2,5×`).
  - Reglas de salida validadas en estudio histórico: `value` (`combined < 75`), `mid_large` (deterioro S2 + sobreextendidas `vProf < 35 + SMA 50s`), `small_cap` (deterioro ágil + sobreextendidas `vProf < 50 + SMA 40s`), y veto estricto de 0 rojas críticas en entrada de capa 1 sin exigir mínimo de fortalezas.
  - Probabilidades por empresa **Opción A** (desplazamiento determinista y acotado en Python desde `25/50/25`, nunca producidas por el LLM).
  - DEEP con LLM se ejecuta de forma puntual/bajo demanda (se cierra 6.0 sin rehacer en bloque las fichas restantes).

---

## 4. Pendiente y hallazgos registrados para las próximas fases

Todos los puntos fuera del alcance de esta fase quedan anotados en `docs/project/PROJECT_MEMORY.md` y ordenados en `docs/project/ROADMAP.md`:
1. **Fase 6.5 — Saneamiento y modo sin LLM (siguiente etapa):**
   - Opción en `/settings` para fijar `--no-llm` por defecto y habilitar **revisiones sin LLM** (única pieza pendiente para operar el flujo completo sin LLM).
   - Revisar los 5 avisos del contraste 10-K del corte `2026-11-22` (`BKNG`, `RMBS`, `ACAD`, `CODA`, `FRSH` sin estados localizados) y `financial_debt` en `INCY`.
   - Compactar/deduplicar hechos repetidos entre `10-K`, `10-Q` y `8-K` en el prompt `thesis:` en modo skill (`~313 KB` en `FHI` con `max_facts=30`).
2. **Fase 6.1 (puntual / bajo demanda):** ejecutar análisis DEEP con LLM sobre 2 casos de control o candidatas adicionales de `small_cap` cuando se desee.
3. **Fase 7.3–7.4:** revisión integral, auditorías finales, limpieza y espera natural de `1–2` trimestres para poblar la calibración real de proyecciones DEEP en `/track-record`.
4. **Fase 8 — Preparación para publicación en GitHub:** auditar todo el historial de git para garantizar ausencia total de `.env` y claves privadas, revisar `.gitignore` y redactar documentación sencilla para el usuario final (`README.md`).

*Nota: esta herramienta no ofrece asesoramiento financiero; los resultados indican si una empresa cumple los criterios de la estrategia y muestran rangos de valor estimado con supuestos explícitos.*
