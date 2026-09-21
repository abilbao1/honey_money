# Plan de Migración por Capas: Centralización de Cálculos Deterministas en Federales

## 1. Resumen Ejecutivo y Principio Arquitectónico

El presente plan establece la estrategia de ingeniería para consolidar todos los cálculos financieros deterministas en el motor mecánico de **Federales**, materializando sus salidas en un conjunto canónico de tablas **Parquet** de alto rendimiento y eliminando la duplicación en `investment_os` y scripts de testing.

### Principio Rector
> *Todo cálculo que pueda definirse exactamente con datos estructurados, fórmulas congeladas y estados mecánicos debe ejecutarse una sola vez en el motor determinista. Los agentes deben consumir resultados estructurados y evidencia inmutable, sin recalcular aritmética financiera en lenguaje natural ni en capas no reproducibles.*

---

## 2. Arquitectura de Datos: Evaluación y Diseño del Contrato Parquet

### 2.1 Comparativa de Modelos de Esquema

| Criterio | Esquema Ancho Único (*Wide*) | Esquema Largo (*Long / EAV*) | Esquema Híbrido Relacional (Recomendado) |
| :--- | :--- | :--- | :--- |
| **Estructura** | Una tabla única con > 250 columnas (facts, métricas, scores, statuses, lineages). | Tabla normalizada `(cik, period, metric_name, value, status)`. | **4 tablas temáticas**: `facts`, `features`, `scores`, `lineage`. |
| **Column Pruning** | Funcional, pero metadatos excesivos (> 150 KB por row group). | Ineficiente para análisis horizontal de una empresa. | **Óptimo**: El consumidor lee solo las columnas que requiere de la tabla correspondiente. |
| **Granularidad Temporal** | Mezcla forzada de grano anual, trimestral y TTM en la misma fila. | Flexible, pero requiere joins intensivos para construir un vector de scoring. | **Natural**: `facts` a grano de periodo; `features` y `scores` a grano de entidad-corte. |
| **Tipado Estricto** | Riesgo de columnas `null` al inferir lotes con datos faltantes. | Columna de valor única (fuerza cast a float64 o string). | **Tipado nativo PyArrow** explícito por métrica + status categorizado. |
| **Coste de Joins** | Cero joins. | Muy alto (pivot o self-joins costosos). | **Mínimo y determinista**: Join 1:1 por clave canónica `(cik, data_cutoff)`. |
| **Facilidad de Versionado** | Si cambia una fórmula, se reescribe toda la tabla ancha. | Fácil inserción, pero difícil control de inmutabilidad de bundle. | **Aislado**: Se versiona `features` o `scores` sin alterar `facts`. |

### 2.2 Recomendación Definitiva: Esquema Híbrido de 4 Tablas Canónicas

Se adopta formalmente el diseño de 4 tablas desacopladas, gestionadas y escritas por Federales con esquema explícito PyArrow, diccionario de categorías y compresión ZSTD (nivel 3):

1. **`company_facts.parquet`** (Capa A):
   - **Grano**: `(cik, fiscal_year, fiscal_period, accession_number)`.
   - **Contenido**: Hechos contables primarios reportados (`revenue`, `operating_income`, `gross_profit`, `cfo`, `capex`, `debt`, `cash`, `shares`, etc.) con fecha de corte, fecha de archivo (`filed_at`) y validador de periodo.
2. **`company_features.parquet`** (Capa B):
   - **Grano**: `(cik, data_cutoff, feature_version)`.
   - **Contenido**: Features derivadas calculadas una sola vez. Cada feature crítica contiene un par de columnas: valor numérico (`_val`: float64) y estado explicativo (`_status`: dictionary-encoded string, ej. `AVAILABLE`, `UNRELIABLE`, `NOT_SEPARATELY_REPORTED`).
   - **Métricas**: `revenue_cagr_3y`, `roic`, `wacc`, `cash_conversion_median`, `incremental_cash_conversion`, `operating_margin`, `gross_margin`, `fcf_margin`, `max_revenue_drawdown`, `interest_coverage`.
3. **`company_scores.parquet`** (Capa C):
   - **Grano**: `(cik, data_cutoff, policy_version)`.
   - **Contenido**: Scores por componente, scores por dimensión, Company Score final (`primary_weight_set = B1`), ratio de cobertura, `coverage_tier` (`HIGH`, `LIMITED`, `INSUFFICIENT`), flags de penalización y estado de enrutamiento (`RUN_DEEP`, `MONITOR`, `REJECT_FAST`).
4. **`company_lineage.parquet`** (Metadatos y Auditoría):
   - **Grano**: `(cik, data_cutoff, policy_version)`.
   - **Contenido**: Hashes de entrada y salida (`policy_hash`, `input_bundle_hash`, `output_payload_hash`), lista de accession numbers fuente, warnings de integridad y certificación de invariantes.

---

## 3. Secuencia de Migración por Capas (Evitando el "Big Bang")

La migración se dividirá estrictamente en 5 fases controladas por gates numéricos y de gobernanza:

```mermaid
flowchart TD
    F0["Fase 0: Inventario y Línea Base<br/>(Congelación de hashes y fixtures)"] --> F1["Fase 1: Contrato Parquet Canónico<br/>(Schemas explícitos PyArrow sin cambiar consumidores)"]
    F1 --> F2["Fase 2: Dual Calculation en Paralelo<br/>(Legacy vs Federales; Residual <= 0.0001)"]
    F2 --> F3["Fase 3: Autoridad Canónica<br/>(Federales Parquet = Primario; Legacy = Fallback)"]
    F3 --> F4["Fase 4: Depuración y Retiro de Duplicados<br/>(Eliminación de cálculos en investment_os)"]
```

### Fase 0: Inventario y Congelación de Referencias (COMPLETADA)
- Levantamiento exhaustivo de cálculos (`federales_deterministic_calculation_inventory.json`).
- Mapeo de duplicaciones y divergencias semánticas (`federales_calculation_duplication_map.json`).
- Auditoría de arquitectura y medición de rendimiento empírico (`federales_performance_benchmark.json`).
- Congelación de fixtures de regresión con outputs idénticos de FAST 2.0.0 (`fast_shadow_4_canonical_86_results.json`).

### Fase 1: Definición Contractual del Parquet Canónico (Próxima Fase)
- Implementación de `src/engine/contracts/parquet_schemas.py` en Federales definiendo los 4 esquemas exactos en PyArrow (prohibiendo tipos `pa.null()`).
- Creación de `src/engine/storage/parquet_writer.py` con soporte para escrituras atómicas, particionado por corte temporal y compresión ZSTD.
- **Invariante**: Ningún consumidor existente altera su origen de datos; no se modifica `current_state.json`.

### Fase 2: Ejecución Dual y Reconciliación Automatizada
- Ejecución en paralelo del pipeline legacy (`investment_os` + JSONs) y del nuevo motor en Federales.
- Comparación sistemática registro a registro mediante la skill `change-reconciliation`:
  $$\text{Residual} = |\text{Score}_{\text{new}} - \text{Score}_{\text{legacy}}| \le 0.0001$$
  $$\text{Status}_{\text{new}} == \text{Status}_{\text{legacy}} \quad (\text{100\% concordancia categórica})$$
- Si $\text{Residual} > 0.0001$, se clasifica como `BLOCKER` y se detiene la promoción.

### Fase 3: Traspaso de Autoridad Canónica
- Tras validar al 100% las 45 entidades de producción y las 86 del universo shadow sin un solo residual, se declara formalmente:
  `canonical_source = FEDERALES_PARQUET`
- Los consumidores autorizados (`DEEP_RESEARCH_ROUTING`) pasan a leer directamente desde `company_scores.parquet` y `company_features.parquet`.
- Los módulos de `investment_os` quedan configurados como `READ_ONLY_FALLBACK`.

### Fase 4: Retiro Controlado de Duplicados
- Tras 30 días de estabilidad operativa sin incidentes, se retiran las funciones duplicadas en `investment_os/src/fast_metrics.py`.
- Se preservan intactas las fixtures de regresión históricas y el manifest de fórmulas.

---

## 4. Orden Obligatorio de Migración de Métricas

Queda terminantemente prohibido comenzar migrando el score agregado o el enrutamiento. El traspaso debe seguir este orden de dependencias:

1. **Capa A (Facts & Period Alignment)**:
   - Ingestión de hechos contables normalizados desde SEC XBRL.
   - Reconstrucción de discrete quarters y validación de periodos.
2. **Capa B (Métricas Financieras Básicas)**:
   - Márgenes: Gross Margin, Operating Margin, FCF Margin.
   - Liquidez y Estructura de Capital: Net Debt, Cash, Current Ratio.
3. **Capa B (Métricas Temporales y Compuestas)**:
   - CAGRs a días exactos: Revenue CAGR 3Y, Diluted Shares CAGR 3Y.
   - Historical FCFF (mediante `HistoricalFcffBuilder`).
   - Ratios de Eficiencia: ROIC y WACC oficial.
4. **Capa B (Ajustes de Working Capital y Cash Flow)**:
   - Cash Conversion con mediana y guards de Operating Income.
   - Incremental Cash Conversion con límites de distorsión.
5. **Capa B (Guards, Statuses y Drawdowns)**:
   - Maximum Revenue Drawdown.
   - Operating Loss Frequency.
   - Balance Sheet Stress y Concentration Flags.
6. **Capa C (Evaluación de Cobertura y Curvas)**:
   - Evaluación paramétrica de curvas piecewise linear por componente.
   - Cálculo de ratio de cobertura y asignación de `coverage_tier`.
7. **Capa C (Dimensiones y Company Score)**:
   - Ponderación por dimensiones bajo set B1 y sensitivities B2.
   - Detección de single-step y redistribución acotada de pesos.
   - Company Score final v2.
8. **Capa C (Routing)**:
   - Regla determinista de asignación `RUN_DEEP` / `MONITOR` / `REJECT_FAST`.

---

## 5. Fixtures de Regresión y Casos Extremos

Para certificar la migración en la Fase 2, se utilizará un conjunto mínimo de entidades que cubre toda la tipología económica del mercado:

| Ticker | Perfil Económico | Reto Específico de Validación en Parquet |
| :--- | :--- | :--- |
| **MSFT** | *Compounder* de alta rentabilidad | Historial multianual completo, Capex de nube intensivo, leasing operativo vs financiero. |
| **NVDA** | Hipercrecimiento cíclico | Crecimiento explosivo de ingresos (>100%), capital de trabajo variable, inventarios. |
| **FICO** | Reporte *Single-Step* | Ausencia formal de Gross Profit; prueba el guard de redistribución de peso a Operating Margin. |
| **MNST** | Empresa desapalancada (*Zero-Debt*) | Ausencia total de deuda y gastos por intereses; prueba la ruta `NO_DEBT_UNADJUSTED_CFO`. |
| **CROX** | Estructura cíclica / estacional | FCF volátil estacionalmente; prueba drawdown de ingresos y reversión de márgenes. |
| **VRM** | Crisis de solvencia / pérdida operativa | Operating Income negativo constante; prueba guards de división por cero y estado `UNRELIABLE`. |
| **ATRO** | Clases duales de acciones | Emisión de clase A y B; prueba la resolución determinista de la security canónica. |

---

## 6. Clasificación de Impacto Normativo en FAST 2.0.0

- **Cambios realizables SIN alterar FAST 2.0.0**:
  - Centralizar la extracción de facts contables en Federales.
  - Escribir `company_facts.parquet` y `company_features.parquet`.
  - Sustituir la lectura de cientos de JSONs por consultas vectorizadas en Parquet con idénticos inputs.
  - Optimizar compresión y tiempos de carga de datos.
- **Cambios que EXIGEN una nueva versión formal (ej. FAST 2.1.0 o 3.0.0)**:
  - Cualquier alteración en las fórmulas matemáticas de los componentes.
  - Modificación de nodos en las curvas piecewise linear o de pesos en B1.
  - Alteración de los umbrales de routing (`70.0` para Deep Research, `T_HIGH=0.85`).
  - Incorporación de nuevos factores cross-sectional o percentiles de universo.
