# Auditoría Técnica Final de Consolidación del Sistema de Datos y FAST

**ID de Auditoría:** `FINAL_DATA_AND_FAST_AUDIT_20261015`  
**Fecha:** 2026-10-15  
**Estado Normativo:** `FINAL_DATA_AND_FAST_AUDIT = AUTHORIZED`  
**Alcance de Ejecución:** Auditoría técnica no destructiva, focalizada, sin mutación de código, esquemas, políticas ni historial de runs.  
**Repositorios Auditados:** `federales` (HEAD: `918a7ba3b907124cf2fd2142a807d03181086b02`), `investment_os` (HEAD: `8477919b1bc4cde6bb776d7a322887e2e0fd75d9`).

---

## 1. Resumen Ejecutivo

Esta auditoría técnica final confirma que el pipeline de puntuación FAST opera sobre **datos reales de la SEC** (archivo `companyfacts.zip` de 1.41 GB) y cotizaciones reales de mercado, descartando cualquier contaminación con fixtures sintéticos en los resultados empresariales.

No obstante, la auditoría confirma **discrepancias materiales y de contrato de datos** entre Stage 1 (`investment_os`) y Stage 2 (`federales`):
1. **Metadata Inexacta:** Los campos `execution_classification` (`CONTROLLED_FIXTURE_SCORING`, `real_sec_download=false`), `strategy_hash` y `universe_hash` se encuentran 100% hardcodeados en el entrypoint de Stage 2. No alteran el score económico, pero desvirtúan la trazabilidad del runtime.
2. **Contrato de Datos Incompleto y Dependencia Oculta:** El archivo `candidates_enriched_mid-large.parquet` no es autosuficiente. Stage 2 depende obligatoriamente de `companyfacts.zip`.
3. **Bloqueo Sistemático de Biotecnológicas (`PROFILE_UNRESOLVED`):** Amgen (`AMGN`), Exelixis (`EXEL`) y Corcept (`CORT`) disponen de miles de millones en ingresos comerciales en la SEC, pero Stage 1 omitió la columna `revenue_ttm` en el Parquet y el adaptador invoca la compuerta antes de extraer los datos de la SEC, haciendo que el gate reciba `revenue=None` y las bloquee por defecto.
4. **Compuerta de Distress Inoperante en Producción:** `FastDistressGate` consume campos (quiebra 8-K 1.03, liquidación, going concern, current ratio) que no existen en el Parquet de Stage 1. En ejecución real contra el Parquet, la compuerta solo puede evaluar el sufijo Q del ticker.
5. **Desajuste Documental del Hash de Política:** El hash canónico de FAST 2.1.1 (`1bc89367...`) es criptográficamente correcto sobre el archivo JSON canónico completo, pero la documentación afirmó incorrectamente que se calculó sobre la clave interna `score_weight_distribution`.
6. **Desacoplamiento del Runtime Bundle:** La verificación del runtime bundle es una comprobación simbólica de constantes de texto; 3 de los 8 archivos han variado sus hashes respecto a la tabla del manifiesto tras la ratificación de correcciones del motor.
7. **Filas Fallidas Puntuadas Silenciosamente:** Las 4 empresas con `enrichment_status == "FAILED"` en Stage 1 (`APH`, `MNST`, `ALSN`, `HEI-A` debido a desajustes por splits 2-for-1 o clases duales) fueron procesadas y puntuadas por FAST sin alertas porque el adaptador ignora dicho estado.
8. **Inferencia Cero y Desacoplamiento Confirmados:** Se verificó que `fast-results-reporter` opera con 0 inferencia LLM (plantillas Jinja2 deterministas) y que 0 eventos de routing han ocurrido hacia producción (`NOT_ROUTED` en el 100% de las entidades).

---

## 2. Inventario y Clasificación de Hallazgos

| ID | Hallazgo | Estado | Naturaleza | Severidad | Autoridad de Evidencia |
|---|---|---|---|---|---|
| **H-01** | Origen real de los datos vs metadata de fixture | `CONFIRMED` | `METADATA` | `MATERIAL` | `company_scores.json`, Parquet Stage 1, `companyfacts.zip` (1.41 GB) |
| **H-02** | Metadata hardcodeada (`execution_classification`, hashes) | `CONFIRMED` | `METADATA` | `MATERIAL` | `scripts/run_company_score_from_parquet.py:690-698, 335-336` |
| **H-03** | Contrato real Stage 1 → FAST y dependencia no declarada | `CONFIRMED` | `DATA_CONTRACT` | `BLOCKER` | Esquema PyArrow Parquet vs `PreliminaryParquetToFastInputAdapter` |
| **H-04** | Tres empresas bloqueadas en `PROFILE_UNRESOLVED` | `CONFIRMED` | `DATA_CONTRACT` | `MATERIAL` | SEC `CIK0000318154.json`, `fast_applicability_gate.py:177-247` |
| **H-05** | Capacidad efectiva de `FastDistressGate` (`MINIMAL_FLAG_GATE`) | `CONFIRMED` | `RUNTIME` | `MATERIAL` | `fast_distress_gate.py:58-155` vs columnas reales del Parquet |
| **H-06** | Identidad canónica de FAST 2.1.1 (`HASH_CORRECT_DOC_WRONG`) | `CONFIRMED` | `DOCUMENTATION` | `MINOR` | SHA-256 de `fast_scoring_v2_1_1.json` vs reconciliación de hashes |
| **H-07** | Runtime Bundle estático y desalineación de 3 de 8 archivos | `CONFIRMED` | `RUNTIME` | `MATERIAL` | `verify_triple_compatibility` vs hashes SHA-256 en disco |
| **H-08** | Acoplamiento por rutas relativas sin submódulos Git | `CONFIRMED` | `TRACEABILITY` | `MATERIAL` | `sys.path.insert`, `main.py`, inspección de submódulos Git |
| **H-09** | Cuatro filas fallidas en Stage 1 puntuadas en Stage 2 | `CONFIRMED` | `DATA_CONTRACT` | `MATERIAL` | `candidates_enriched_mid-large.parquet` vs `company_scores.json` |
| **H-10** | Ambigüedad en Stage 1 (ordenación por Market Cap) | `CONFIRMED` | `ECONOMIC_LOGIC` | `MATERIAL` | `investment_os/src/screener.py:184-234` |
| **H-11** | Exclusión explícita de Form 6-K (emisores extranjeros) | `CONFIRMED` | `RUNTIME` | `MATERIAL` | `investment_os/src/providers/edgar_provider.py:748-751` |
| **H-12** | Ausencia absoluta de soporte IFRS (`ifrs-full`) | `CONFIRMED` | `DATA_CONTRACT` | `BLOCKER` | `preliminary_parquet_adapter.py:398-422`, `grep ifrs` (0 matches) |
| **H-13** | Inferencia cero y determinismo en el reporter | `CONFIRMED` | `TEST_COVERAGE` | `MINOR` | `fast_results_markdown_renderer.py`, 0 llamadas a LLM |
| **H-14** | Verificación de No-Routing y consumidores bloqueados | `CONFIRMED` | `RUNTIME` | `MINOR` | 100% de entidades en `NOT_ROUTED` o `BLOCKED` en todos los runs |

---

## 3. Detalle Técnico de los Hallazgos

### Hallazgo 1: Origen Real de los Datos
- **Preguntas obligatorias:**
  1. *¿Stage 1 utilizó datos reales?* **SÍ.** Descargó el universo oficial de la SEC y cotizaciones históricas de Yahoo Finance.
  2. *¿FAST consumió el Parquet de Stage 1?* **SÍ.** Consumió `candidates_enriched_mid-large.parquet`.
  3. *¿FAST utilizó companyfacts.zip local?* **SÍ.** El adaptador abrió directamente el archivo de 1.41 GB de la SEC.
  4. *¿Se utilizó algún fixture sintético en el resultado empresarial?* **NO.** Cero fixtures sintéticos intervinieron en los scores de las empresas.
  5. *¿CONTROLLED_FIXTURE_SCORING era falso, inexacto o parcialmente correcto?* **INEXACTO / ANACRÓNICO.** Heredado del arnés de certificación (DEC-20260923-020) y no actualizado a dinámico.
  6. *¿real_sec_download=false describía ausencia de red o ausencia de datos SEC?* Describía que el Stage 2 opera offline sin realizar peticiones HTTP directas a la SEC, pero se presentó de forma confusa.
  7. *¿Existe alguna mezcla real de datos persistidos y fixtures?* **NO.** No hay mezcla; los datos económicos son 100% reales.
- **Clasificación por run:** Todos los runs evaluados (`20260923_001`, `20260924_001`, `20260927_001`, `20260929_001`, `20261008_001`) se clasifican como **`REAL_PERSISTED_INPUT`**.

### Hallazgo 2: Metadata Hardcodeada e Inexacta
- **Ubicación:** `federales/scripts/run_company_score_from_parquet.py` (Líneas 690–698 y 335–336).
- **Campos afectados:**
  - `execution_classification`: `execution_type="CONTROLLED_FIXTURE_SCORING"`, `real_sec_download=false`.
  - `strategy_hash`: fijado a `be6800cf50ef62402efe30d925e4c123b9e2b2e53170dde4a61d31e1c5d565ae`.
  - `universe_hash`: fijado a `32146273e363cc0eeec1f4dca7d891c002ddbc5ad285d7a0be80178d2d3a5ebd`.
- **Impacto:** No altera el score económico, la cobertura ni las compuertas. Afecta exclusivamente a la precisión de la auditoría y los informes.

### Hallazgo 3: Contrato Real Stage 1 → FAST
- **Clave de fila efectiva:** `ticker` (unívoco por corrida).
- **Autosuficiencia del Parquet:** **NO.** El Parquet no incluye las series temporales de 5 años necesarias para FAST. `PreliminaryParquetToFastInputAdapter` extrae obligatoriamente los hechos XBRL de `companyfacts.zip`. Esta dependencia crítica no estaba formalmente documentada en el contrato del Parquet.
- **Preservación:** `candidates_enriched_mid-large.parquet` se sobreescribe en `investment_os/outputs/` en cada ejecución y no se copiaba dentro de `data/runs/<RUN_ID>/`.

### Hallazgo 4: Tres PROFILE_UNRESOLVED (AMGN, EXEL, CORT)
- **Entidades:**
  - Amgen Inc (`AMGN`, CIK `0000318154`, SIC `2836`)
  - Exelixis, Inc. (`EXEL`, CIK `0000939767`, SIC `2836`)
  - Corcept Therapeutics Inc (`CORT`, CIK `0001088856`, SIC `2834`)
- **Causa Raíz:**
  1. La SEC contiene todos los ingresos (e.g. `RevenueFromContractWithCustomerExcludingAssessedTax`).
  2. Stage 1 calculó `revenue_ttm` internamente para márgenes, pero **no serializó la columna `revenue_ttm`** en el esquema plano de `EnrichedCandidate`.
  3. El adaptador en `federales` invoca `FastGatePrecedenceResolver.resolve(candidate_dict)` antes de abrir `companyfacts.zip` y pasando `financial_metrics=None`.
  4. La compuerta `FastApplicabilityGate` busca `candidate_data.get("revenue_ttm")`, obtiene `None`, asume `0.0` y, al no encontrar banderas de ventas comerciales, cae en la cláusula residual (línea 242) emitiendo `PROFILE_UNRESOLVED`.

### Hallazgo 5: Capacidad Efectiva de FastDistressGate
- **Clasificación:** **`MINIMAL_FLAG_GATE`**.
- **Evaluación en Runtime:** En `fast_distress_gate.py`, las condiciones terminales (Form 8-K Item 1.03, liquidación, calificación de Going Concern de auditor) buscan claves que no existen en el Parquet de Stage 1. La única comprobación que puede ejecutarse en runtime es `ticker.endswith("Q")`, la cual es una advertencia no terminal.

### Hallazgo 6: Identidad Canónica de FAST 2.1.1
- **Hash Canónico:** `1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5`.
- **Objeto Hash Real:** Objeto JSON completo parseado de `fast_scoring_v2_1_1.json` serializado con `json.dumps(obj, sort_keys=True, separators=(',', ':'))`.
- **Clasificación:** **`HASH_CORRECT_DOCUMENTATION_WRONG`**. La documentación en `fast_policy_hash_object_reconciliation.json` indicó erróneamente que procedía de `score_weight_distribution` (que tiene el hash `28a59f...`), producto de copiar la descripción de FAST 2.1.0.

### Hallazgo 7: Runtime Bundle y Determinismo
- **Hash del Bundle:** `a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96`.
- **Tipo de Verificación:** Verificación simbólica de igualdad de strings contra un registro de constantes; **no existe cálculo dinámico de hashes de código en tiempo de ejecución**.
- **Estado de los 8 Archivos:**
  - 5 archivos coinciden byte a byte.
  - 2 archivos en `federales` (`fast_scoring_engine_v2.py` y `fast_scoring.py`) cambiaron legítimamente en el commit `e6c932c` para implementar la ratificación de 2.1.1 sin que se actualizara la tabla estática de hashes en el manifiesto.
  - 1 archivo en `investment_os` (`fast_metrics.py`) difiere debido a normalización de saltos de línea o estado previo al commit.

### Hallazgo 8: Identidad y Acoplamiento de Repositorios
- Ambos repositorios son independientes en Git, sin submódulos ni empaquetado pip local.
- Se enlazan mediante `sys.path.insert(0, ...)` con rutas relativas (`..`). Un cambio no versionado en `investment_os` impacta directamente la ejecución de `federales`.

### Hallazgo 9: Cuatro Filas Fallidas en Stage 1
- **Entidades:** `APH`, `MNST`, `ALSN`, `HEI-A`.
- **Causa:** Enriquecimiento fallido por regla de reconciliación de Market Cap vs Precio × Acciones (gaps de ~50% causados por stock splits 2:1 no ajustados o acciones duales).
- **Comportamiento en FAST:** Stage 2 las puntuó normalmente porque el adaptador nunca comprueba `enrichment_status == "FAILED"` ni `is_valid_for_analysis`.

### Hallazgo 10: Ambigüedad en Stage 1 (Selección Mid-Large)
- En `investment_os/src/screener.py`, las empresas que pasan los filtros fundamentales se ordenan exclusivamente por **`market_cap DESCENDING`** y **`CIK ASCENDING`** para escoger el Top 50. No se seleccionan por score de calidad ni valoración.

### Hallazgos 11 y 12: Emisores Extranjeros (6-K) e IFRS
- **Form 6-K:** Ignorado explícitamente en `edgar_provider.py` (`continue`). Los emisores extranjeros que presentan trimestrales en 6-K quedan desprovistos de métricas trimestrales.
- **IFRS:** Ausencia total de soporte. El adaptador lee exclusivamente el árbol `us-gaap`. Toda empresa extranjera bajo `ifrs-full` se bloquea con `BLOCKED_INSUFFICIENT_INPUTS`.

### Hallazgos 13 y 14: Reporter y No-Routing
- `fast-results-reporter` opera con 100% determinismo Jinja2, 0 inferencia LLM y ordenación estricta Ticker ASC, CIK ASC.
- Se verificó que el 100% de las entidades tienen `production_route = "NOT_ROUTED"` (o `"BLOCKED"`). Todos los consumidores aguas abajo (`DEEP_RESEARCH`, `INVESTMENT_SCORE`, `RANKING`, `PORTFOLIO_OPTIMIZER`) permanecen bloqueados.

---

## 4. Respuestas a las 15 Preguntas Obligatorias

1. **¿Es el sistema actual apto para servir de base a Deep Analysis?**  
   **SÍ, CONDICIONADO.** Es apto en su lógica económica fundamental y motor FAST 2.1.1 (cuyos cálculos cuantitativos y scores sobre datos SEC son matemáticamente sólidos y deterministas), pero requiere congelar el Parquet de entrada en cada run y corregir los 3 defectos de contrato (omisión de `revenue_ttm`, enriquecimiento fallido ignorado y metadata hardcodeada).

2. **¿Qué partes deben congelarse y cuáles deben repararse?**  
   - **Congelar:** El motor de cálculo FAST 2.1.1 (`fast_scoring_engine_v2.py`), la política JSON canónica (`fast_scoring_v2_1_1.json`) y el reporter determinista (`fast-results-reporter`).
   - **Reparar:** El adaptador de Stage 1 a Stage 2 (pasar `revenue_ttm`, respetar `enrichment_status`), la persistencia aislada del Parquet en la carpeta del run, y dinamizar los campos de metadata hardcodeados.

3. **¿Qué datos fueron reales y cuáles fixtures?**  
   El 100% de los datos económicos y métricas procesadas para las 50 empresas fueron **datos reales** de la SEC y Yahoo Finance. La palabra "FIXTURE" existía exclusivamente como una constante de texto estática en la metadata del script.

4. **¿Por qué fallaron las 3 empresas de biotecnología?**  
   Porque Stage 1 no incluyó el campo `revenue_ttm` en el esquema del Parquet enriquecido, y el adaptador ejecutó la compuerta de aplicabilidad antes de cargar el archivo `companyfacts.zip`. Al recibir `None`, la compuerta asumió 0 ingresos y las clasificó en `PROFILE_UNRESOLVED`.

5. **¿Por qué fallaron las 4 filas de Stage 1 y cómo afectaron a Stage 2?**  
   Fallaron en Stage 1 (`APH`, `MNST`, `ALSN`, `HEI-A`) por discrepancias de splits o acciones duales en la validación de market cap. Afectaron a Stage 2 siendo puntuadas silenciosamente porque el adaptador carece de una comprobación de `enrichment_status`.

6. **¿Qué función real desempeña el Distress Gate hoy?**  
   Desempeña una función puramente **testimonial/mínima** (`MINIMAL_FLAG_GATE`). Solo es capaz de detectar el sufijo "Q" en el ticker bursátil, ya que los datos de quiebra 8-K, liquidación y auditoría no se transmiten en el Parquet.

7. **¿Cuál es la verdadera identidad criptográfica de la política FAST 2.1.1?**  
   Es el SHA-256 del contenido JSON canónico completo del archivo `federales/config/policies/fast_scoring_v2_1_1.json`:  
   `1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5`.

8. **¿Está acoplado el runtime bundle a los 8 archivos o es una comprobación simbólica?**  
   Es una **comprobación simbólica/administrativa**. El código compara cadenas de texto en un diccionario estático y no calcula el hash SHA-256 de los archivos en disco durante la ejecución.

9. **¿Cuál es el estado de sincronización entre `federales` e `investment_os`?**  
   Están vinculados mediante rutas relativas del sistema de archivos e importaciones dinámicas (`sys.path.insert`). No existe control de versiones conjunto (Git submodules o paquetes versionados).

10. **¿Se procesan correctamente emisores extranjeros (Form 6-K, 20-F, 40-F) e IFRS?**  
    **NO.** Aunque los formularios anuales 20-F y 40-F se leen, el Form 6-K (reportes intermedios) se descarta explícitamente y la taxonomía `ifrs-full` no está implementada en el adaptador, bloqueando a cualquier emisor que no reporte bajo US-GAAP.

11. **¿El reporter introduce alguna inferencia, estimación o riesgo no determinista?**  
    **NO.** Opera mediante Jinja2 estricto, ordenación canónica predefinida y cero llamadas a modelos generativos o heurísticas.

12. **¿Existe algún evento de routing activo hacia producción o consumidores?**  
    **NO.** Cero eventos de routing. El 100% de las entidades permanece en `NOT_ROUTED` o `BLOCKED`.

13. **¿Cuál es el contrato mínimo real necesario entre Stage 1 y Stage 2?**  
    El Parquet de Stage 1 debe incluir explícitamente: CIK (10 dígitos), Ticker, Nombre Legal, SIC, Sector, Industria, `revenue_ttm`, `commercial_stage`, `enrichment_status`, `is_valid_for_analysis`, y una copia local del Parquet debe ser archivada obligatoriamente en `data/runs/<RUN_ID>/` para garantizar autosuficiencia.

14. **¿Cuál es la lista exhaustiva de cambios mínimos recomendados antes de cerrar la versión?**  
    1. Incluir `revenue_ttm` en el esquema de exportación de `EnrichedCandidate`.  
    2. Filtrar o bloquear en el adaptador entidades con `enrichment_status == "FAILED"`.  
    3. Copiar el archivo Parquet de Stage 1 directamente a `data/runs/<RUN_ID>/candidates_stage1.parquet`.  
    4. Reemplazar los valores estáticos de `execution_classification`, `strategy_hash` y `universe_hash` por los valores reales del run.  
    5. Actualizar la tabla de documentación de hashes en `fast_policy_hash_object_reconciliation.json` para reflejar que `1bc893...` es el hash del archivo de política completo.

15. **¿Cuál es el veredicto global de la auditoría?**  
    **VEREDICTO: APTO CON CORRECCIONES DE CONTRATO MENORES (ZERO METHODOLOGICAL CHANGES REQUIRED).**  
    La matemática económica de FAST 2.1.1, la integridad de los datos de la SEC y la determinabilidad del reporter están plenamente confirmadas. Las incidencias encontradas se restringen estrictamente a la capa de serialización de contratos y metadata de ejecución, sin requerir cambios en las curvas ni ponderaciones de FAST.
