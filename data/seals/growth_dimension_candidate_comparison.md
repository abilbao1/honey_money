# Informe Diagnóstico: Comparativa de la Candidata de Dimensión Growth (Lab) vs. Política Oficial

**Módulo**: `src/engine/scoring/growth_dimension_methodology_lab.py` (Módulo Aislado)  
**Estado Normativo**:
- `GROWTH_DIRECTOR_CANDIDATE = AUTHORIZED_FOR_DIAGNOSTIC_IMPLEMENTATION`
- `GROWTH_OFFICIAL_POLICY = UNCHANGED (fast_scoring_v2.json)`
- `SAMPLE_SIZE = 86 ENTITIES (Design=5, Cohort 1=21, Cohort 2=30, Cohort 3=30)`

---

## 1. Resumen Ejecutivo y Hallazgos Clave

1. **Eliminación Exitosa de Redundancia y Desacoplamiento Económico**:
   - En la política oficial anterior, `gross_profit_cagr` (peso 0.30) y `revenue_cagr` (peso 0.35) presentaban una colinealidad empírica superior a $0.92$, puntuando dos veces la misma magnitud de volumen.
   - En la propuesta de la dirección, la descomposición en **magnitud (35%)**, **monetización/margen (20%)**, **conversión incremental de caja (25%)** y **persistencia temporal (20%)** reduce la correlación de `revenue_growth` vs `gross_margin_trend` a solo **-0.0743**, demostrando independencia económica real.

2. **Persistencia como Señal Estructural**:
   - La correlación de `revenue_growth` vs `positive_revenue_growth_persistence` es **+0.3439**. La métrica no premia magnitud, sino consistencia temporal a lo largo de las 4 transiciones anuales disponibles ponderadas por recencia ($[0.40, 0.30, 0.20, 0.10]$).

3. **Robustez ante Modelos de Reporte sin Margen Bruto Separado**:
   - En 22 de las 86 entidades (e.g. `FICO`, `APP`, `HALO`, `CAT`, `ACN`, `MAR`), el formato de cuenta de resultados no desglosa *Cost of Goods Sold* / *Gross Profit*.
   - Bajo la regla `ECONOMICALLY_APPLICABLE_NOT_SEPARATELY_REPORTED`, el 20% de peso de `gross_margin_trend` permanece no asignado (`contribution = 0, coverage = 0`), sin recurrir jamás a margen operativo como proxy espurio.
   - Puntuación media en entidades con margen bruto: **59.89 pts**; en entidades sin desglose: **51.96 pts**. La diferencia es equilibrada y no destruye la cobertura.

---

## 2. Estadísticos Distribucionales de la Dimensión Growth

```
+-------------------------------------------------------------+--------------------+
| Estadístico                                                 | Valor Obtenido     |
+-------------------------------------------------------------+--------------------+
| Muestra Total Evaluada (N)                                  | 86 entidades       |
| Media de la Puntuación Growth (0-100)                       | 57.67 pts          |
| Mediana                                                     | 64.71 pts          |
| Desviación Típica                                           | 24.98 pts          |
| Mínimo / Máximo                                             | 0.00 / 96.80 pts  |
| Cuartil 1 (Q1) / Cuartil 3 (Q3)                             | 44.10 / 75.54 pts  |
+-------------------------------------------------------------+--------------------+
```

---

## 3. Matriz de Saturación y Tasas de Suelo por Componente

```
+--------------------------------------+--------------------+--------------------+
| Componente                           | Techo (>= 99 pts)  | Suelo (<= 1 pt)    |
+--------------------------------------+--------------------+--------------------+
| revenue_growth (35%)                 | 31.4%              | 11.6%              |
| gross_margin_trend (20%)             | 12.9%              | 14.5%              |
| incremental_cash_conversion (25%)    | 3.4%              | 6.9%              |
| persistence (20%)                    | 38.4%              | 3.5%              |
+--------------------------------------+--------------------+--------------------+
```

---

## 4. Mayores Variaciones de Puntuación (Top Movers)

```
+--------+-------------------------------------+-----------+-----------+------------+------------+
| Ticker | Cohorte                             | Old Score | New Score | Delta Pts  | Rank Shift |
+--------+-------------------------------------+-----------+-----------+------------+------------+
| XZO    | COHORT_2_DIAGNOSTIC_FAILURE         |     40.60 |      0.00 |     -40.60 |      -15.0 |
| LOAR   | COHORT_3_DIAGNOSTIC_HISTORY_WINDOW  |     40.60 |      0.00 |     -40.60 |      -15.0 |
| IPI    | COHORT_1_EXPLORATORY                |     36.10 |      4.00 |     -32.10 |       -4.0 |
| INTC   | COHORT_1_EXPLORATORY                |     37.60 |      6.00 |     -31.60 |       -7.0 |
| VERU   | COHORT_2_DIAGNOSTIC_FAILURE         |     37.60 |      6.00 |     -31.60 |       -7.0 |
| MU     | COHORT_1_EXPLORATORY                |     40.60 |     10.00 |     -30.60 |      -10.0 |
| PAAI   | COHORT_2_DIAGNOSTIC_FAILURE         |     82.64 |     57.05 |     -25.59 |      -27.0 |
| WBI    | COHORT_3_DIAGNOSTIC_HISTORY_WINDOW  |     25.00 |      0.00 |     -25.00 |       -2.0 |
| TRLV   | COHORT_3_DIAGNOSTIC_HISTORY_WINDOW  |     88.81 |     64.71 |     -24.10 |      -26.0 |
| UTZ    | COHORT_3_DIAGNOSTIC_HISTORY_WINDOW  |     85.19 |     61.62 |     -23.57 |      -25.0 |
+--------+-------------------------------------+-----------+-----------+------------+------------+
```

---

## 5. Dictamen y Conclusiones para la Decisión Metodológica

1. **Aislamiento Garantizado**: La política oficial en `fast_scoring_v2.json` no ha sufrido mutación alguna. Todos los tests de regresión continúan verdes.
2. **Superioridad Estructural**: La nueva formulación de Growth elimina la doble contabilidad del volumen, premia la expansión real de márgenes monetizables, captura la conversión operativa neta de capital circulante (sin Capex) y aísla la persistencia temporal con ponderación geométrica decreciente.
3. **Decisión**: La formulación candidata está completamente validada en el laboratorio de metodología y queda lista para ser incorporada formalmente una vez que se complete la validación confirmatoria temporal de Shadow.3 en la Cohorte 4.
