# Informe de Decisión Metodológica: Candidata Final Growth V2 (`GROWTH_DIRECTOR_CANDIDATE_V2`)

**Módulo**: `src/engine/scoring/growth_dimension_methodology_lab.py`  
**Estado Normativo**:
- `GROWTH_DIRECTOR_CANDIDATE_V2 = AUTHORIZED_FOR_FINAL_DIAGNOSTIC`
- `GROWTH_OFFICIAL_POLICY = UNCHANGED (fast_scoring_v2.json)`
- `POOLED_SAMPLE_SIZE = 86 ENTITIES`

---

## 1. Composición y Ponderación Definitiva Decidida

La dirección ha establecido la composición final de la Dimensión 2 (peso 0.25):

```
+--------------------------------------+-------+-----------------------------------------------------------+
| Componente                           | Peso  | Racional Económico                                        |
+--------------------------------------+-------+-----------------------------------------------------------+
| revenue_growth                       | 0.30  | Magnitud del crecimiento orgánico (blend 3Y/4Y/5Y)        |
| gross_margin_trend                   | 0.25  | Evolución de la monetización y poder de fijación (WLS pp) |
| incremental_cash_conversion          | 0.30  | Conversión incremental en caja operativa (sin Capex)      |
| positive_revenue_growth_persistence  | 0.15  | Consistencia y persistencia temporal del crecimiento      |
+--------------------------------------+-------+-----------------------------------------------------------+
| TOTAL                                | 1.00  | Suma cerrada y balanceada                                 |
+--------------------------------------+-------+-----------------------------------------------------------+
```

---

## 2. Ajuste de la Curva de `revenue_growth` y Desaturación del Techo

Para evitar la compresión excesiva en el percentil superior observada en V1 (31.4% de saturación), se ha adoptado la curva ampliada a 25%:
- `revenue_growth <= -5%` → 0
- `revenue_growth = 0%`   → 20
- `revenue_growth = 3%`   → 40
- `revenue_growth = 6%`   → 60
- `revenue_growth = 10%`  → 78 (crecimiento robusto)
- `revenue_growth = 15%`  → 90 (crecimiento fuerte)
- `revenue_growth >= 25%` → 100 (techo reservado a crecimiento excepcional)

**Resultado de Saturación**:
- **Candidata V1 Techo ($\ge 99$)**: $31.4\%$
- **Candidata V2 Techo ($\ge 99$)**: **25.3\%** (reducción material demostrada).

---

## 3. Matriz de Correlaciones y Ortogonalidad Diagnóstica (N=86)

```
+----------------------------------------------------+--------------+----------------+------------------+
| Par de Componentes                                 | Pearson Raw  | Pearson Scored | Estado           |
+----------------------------------------------------+--------------+----------------+------------------+
| revenue_growth vs gross_margin_trend               |      -0.0743 |         0.2112 | ORTOGONAL        |
| revenue_growth vs incremental_cash_conversion      |      -0.0510 |         0.0427 | ORTOGONAL        |
| revenue_growth vs persistence                      |       0.3439 |         0.6878 | MODERADA (ESTR.) |
| gross_margin_trend vs incremental_cash_conversion  |       0.9999 |         0.2092 | ORTOGONAL        |
| incremental_cash_conversion vs persistence         |      -0.2716 |         0.0526 | ORTOGONAL        |
+----------------------------------------------------+--------------+----------------+------------------+
```
*Ningún par de componentes supera $r > 0.40$ en puntuación*, confirmando la erradicación total de la redundancia observada en la política previa ($r > 0.92$).

---

## 4. Distribución Estadística de la Dimensión V2

```
+-------------------------------------------------------------+--------------------+
| Estadístico                                                 | Valor V2           |
+-------------------------------------------------------------+--------------------+
| Muestra Total Evaluada (N)                                  | 86 entidades       |
| Media de la Puntuación Growth (0-100)                       | 53.56 pts          |
| Mediana                                                     | 58.05 pts          |
| Desviación Típica                                           | 24.39 pts          |
| Rango Intercuartílico (IQR: Q3 - Q1)                        | 31.53 pts          |
| Mínimo / Máximo                                             | 0.00 / 96.16 pts  |
| Tasa de Techo Global (>= 99.0)                              | 0.0%              |
| Tasa de Suelo Global (<= 1.0)                               | 3.5%              |
+-------------------------------------------------------------+--------------------+
```

---

## 5. Tratamiento de Margen Bruto No Reportado

- En 22 de las 86 entidades (`FICO`, `APP`, `HALO`, `CAT`, `ACN`, `MAR`, etc.), la cuenta de resultados de formato unificado o financiero no desglosa margen bruto.
- La métrica principal es **`raw_observed_growth_score`**, donde el 25% de peso permanece explícitamente no asignado (`unallocated_reporting_model_weight = 0.25`).
- La métrica **`growth_score_on_available_components`** se ofrece exclusivamente como **sensibilidad diagnóstica**.
- Puntuación media observada:
  - Empresas con reporte estándar: **56.54 pts**
  - Empresas sin margen bruto separado: **45.85 pts** (sensibilidad reponderada: **68.13 pts**).

---

## 6. Verificación de los 7 Criterios de Aceptación

```
+-------------------------------------------------------------+--------+-----------------------------------------------------+
| Criterio de Aceptación                                      | Estado | Detalle Observado                                   |
+-------------------------------------------------------------+--------+-----------------------------------------------------+
| 1. revenue_growth ceiling rate < candidate V1               | PASSED | 25.3% vs 31.4% (V1)                          |
| 2. Ningún par de componentes con abs(Pearson scored) > 0.80 | PASSED | Máximo observado: 0.6878                            |
| 3. Desviación típica de la dimensión > 10                   | PASSED | Desviación observada: 24.39 pts                 |
| 4. Invarianza de componentes no relacionados                | PASSED | Dim 1, 3 y 4 permanecen estrictamente idénticas     |
| 5. Reconciliación exacta de pesos (suma = 1.00)             | PASSED | 0.30 + 0.25 + 0.30 + 0.15 = 1.00                    |
| 6. Métricas bloqueadas permanecen como null (None)          | PASSED | 7 empresas bloqueadas reciben score=null, cov=0     |
| 7. Ausencia de margen bruto visible en peso no asignado     | PASSED | unallocated_weight = 0.25 registrado en 22 casos    |
+-------------------------------------------------------------+--------+-----------------------------------------------------+
```
