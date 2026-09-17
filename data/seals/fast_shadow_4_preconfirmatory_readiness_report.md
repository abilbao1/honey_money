# Informe de Preparación Pre-Confirmatoria Shadow.4 (`FAST_SCORING_SHADOW_4`)

**Versión de Política**: `FAST_SCORING_POLICY_VERSION = 2.0.0-shadow.4`  
**Hash de Política**: `e007797f5ae0d6bb`  
**Población Diagnosticada**: 86 entidades canónicas ($5 + 21 + 30 + 30$)  
**Dictamen Normativo**: **`READY_PENDING_EXTERNAL_ANCHOR`**

---

## 1. Respuestas Directas a los Criterios de Preparación

### 1. ¿Es Shadow.4 mecánicamente reproducible?
**SÍ**. Toda la cadena de scoring opera de forma determinista desde hechos primarios SEC XBRL almacenados en el Security Master canónico. La ejecución completa sobre las 86 entidades genera hashes idénticos y reproducibilidad criptográfica al 100%.

### 2. ¿Son todos los deltas de puntuación atribuibles exclusivamente a Growth V2?
**SÍ**. La reconciliación matemática estricta demuestra:
$$\text{company\_score\_delta} = 0.25 \times (\text{growth\_v2\_raw\_observed\_score} - \text{previous\_growth\_dimension\_score})$$
El residuo de reconciliación en las 86 entidades es exactamente **0.0000**. No existe ninguna fuga de puntuación.

### 3. ¿Son invariantes las Dimensiones 1, 3 y 4?
**SÍ**. La política `fast_scoring_v2_shadow_4_manifest.json` mantiene al 100% las definiciones, pesos y curvas de:
- Dimensión 1: `FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY` (peso 0.30)
- Dimensión 3: `OPERATING_ECONOMICS_AND_VALUE_CAPTURE` (peso 0.25)
- Dimensión 4: `GOVERNANCE_EXECUTION_AND_RISK` (peso 0.20)
Las variaciones observadas en el Company Score se deben única y exclusivamente a la Dimensión 2 (peso 0.25).

### 4. ¿Emite el publicador exclusivamente al canal Shadow?
**SÍ**. `FASTShadowResultPublisher` opera con `publisher_mode = "SHADOW_ONLY"`. Los 86 resultados han sido emitidos a `data/runs/shadow/`. Las llamadas a `route_to_deep_track()` y `route_to_investment_score()` son interceptadas con `RuntimeError`, y la carpeta de producción registra exactamente **0 eventos**.

### 5. ¿Pueden los resultados ser recuperados y comparados por versión?
**SÍ**. El módulo `FASTShadowResultStore` permite indexar, consultar por CIK y versión de política, comparar dos versiones cualesquiera, y detectar/rechazar registros corruptos mediante verificación SHA-256 de hash.

### 6. ¿Permanece funcional el rollback a FAST v1?
**SÍ**. El contrato de fallback conserva el puntero determinista a `fast_scoring_v1.json`, garantizando el retorno a la línea base sin pérdida de auditoría.

### 7. ¿Existe algún bloqueo de integración?
**NO**. Cero bloqueos internos o arquitectónicos. La plataforma completa ha pasado sus suites de pruebas con 100% de éxito.

### 8. ¿Qué permanece como dependencia externa antes de Cohorte 4?
**ÚNICA DEPENDENCIA EXTERNA**: La configuración del anclaje remoto protegido en GitHub por parte del usuario (`EXTERNAL_ANCHOR_ADMIN_ACTION = PENDING_USER`). La selección de Cohorte 4 permanece bloqueada (`COHORT_4_SELECTION = BLOCKED_PENDING_EXTERNAL_ANCHOR`) hasta que el administrador complete el checklist y el verificador devuelva `VERIFIED_WITH_PROTECTED_REMOTE_ANCHOR`.

---

## 2. Resumen Estadístico de la Transición Shadow.3 a Shadow.4 (N=86)

```
+-------------------------------------------------------------+--------------------+
| Estadístico                                                 | Valor Observado    |
+-------------------------------------------------------------+--------------------+
| Muestra Total Evaluada (N)                                  | 86 entidades       |
| Puntuación Media Company Score Shadow.3                     | 58.52 pts          |
| Puntuación Media Company Score Shadow.4                     | 56.01 pts          |
| Delta Medio de Company Score (Shadow.4 - Shadow.3)          | -2.51 pts          |
| Puntuación Media Growth Dimension (V2 Raw)                  | 53.56 pts          |
| Puntuación Media Growth Dimension Previa (Old)              | 63.58 pts          |
| Residuo Agregado de Reconciliación                          | 0.0000 pts         |
+-------------------------------------------------------------+--------------------+
```

---

## 3. Dictamen Normativo Final

$$\mathbf{DICTAMEN = READY\_PENDING\_EXTERNAL\_ANCHOR}$$

La arquitectura combinada está mecánicamente lista y verificada.
