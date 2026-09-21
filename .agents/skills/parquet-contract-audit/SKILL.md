---
name: parquet-contract-audit
description: >-
  Audits Parquet schemas, table grains, compression, dictionary encoding, null semantics, and query pushdown capabilities without modifying production data.
  Use when tasks involve Parquet contracts, PyArrow schemas, columnar format validation, row groups, dictionary encoding, null vs zero preservation, or storage performance audit.
---

# Parquet Contract Audit

## Responsabilidad
Inspeccionar y auditar contratos y archivos físicos de Parquet sin alterar ningún dato productivo. Garantizar que el almacenamiento columnar cumpla los estándares de reproducibilidad determinista, poda de columnas (column pruning), filtrado por predicados (predicate pushdown), preservación de semántica `NULL` y ausencia de serializaciones JSON textuales complejas.

## Criterios de Auditoría Canónica
1. **Schema Explícito**:
   - Todo dataset debe poseer un esquema PyArrow formal (`pa.schema`) sin tipos inferidos dinámicamente ni columnas no tipadas (`pa.null()`).
2. **Grano y Clave Primaria**:
   - El dataset debe declarar un grano unívoco (`grain`).
   - La clave primaria (`primary_key`) no puede contener duplicados.
3. **Preservación de Semántica NULL**:
   - Queda estrictamente prohibida la conversión implícita de valores faltantes (`NULL`) a valores numéricos cero (`0.0`), cadenas vacías o códigos centinela sin declaración explícita.
   - Si una métrica no está calculada o no es aplicable, debe persistirse como `NULL` con su correspondiente `status` categórico.
4. **Ausencia de JSON Textual Innecesario**:
   - Listas complejas, diccionarios o grafos relacionales no deben serializarse como cadenas de texto JSON crudas (`VARCHAR` con JSON stringificado). Deben utilizar tipos anidados nativos de Arrow (`pa.list_()`, `pa.struct_()`) o normalizarse en tablas auxiliares.
5. **Codificación de Diccionario y Tipos Categóricos**:
   - Columnas categóricas de baja cardinalidad (tales como `feature_status`, `coverage_tier`, `result_status`, `policy_version`, `unit`, `form`) deben emplear Dictionary Encoding (`pa.dictionary(pa.int8(), pa.string())`) para optimizar el tamaño en disco y acelerar escaneos en memoria.
6. **Compresión y Agrupación de Filas (Row Groups)**:
   - Compresión estándar recomendada: `ZSTD` (nivel 3) para alta tasa de compresión y descompresión veloz, o `SNAPPY` para entornos con alta restricción de CPU.
   - `row_group_size` debe calibrarse empíricamente para balancear compresión y granularidad de filtrado (p. ej. entre 50.000 y 100.000 filas para hechos, o particionado por cutoff/versión).
7. **Lineage y Hashes Obligatorios**:
   - Toda tabla de features o scores debe declarar obligatoriamente `policy_version`, `data_cutoff`, `input_bundle_hash` y `output_payload_hash` (o `output_hash`).
   - `input_bundle_hash` y `output_payload_hash` deben ser distintos en cualquier cálculo transformacional.

## Salida Estándar
```json
{
  "dataset": "company_scores",
  "grain": ["cik", "policy_version", "data_cutoff"],
  "primary_key": ["cik", "policy_version", "data_cutoff"],
  "schema_status": "VALID",
  "null_semantics": "PRESERVED_NO_ZERO_SUBSTITUTION",
  "nested_data_findings": [],
  "partition_findings": [
    "No CIK micro-partitioning detected (compliant)",
    "Partitioned by policy_version and data_cutoff_year"
  ],
  "row_group_findings": [
    "Row group size: 50000 rows (optimal for predicate pushdown)"
  ],
  "compression_findings": [
    "Codec: ZSTD (level 3)",
    "Dictionary encoding enabled on 6 categorical columns"
  ],
  "performance_findings": [
    "Column pruning verified: 85% byte savings on 3-column scan",
    "Predicate pushdown verified on primary key filters"
  ],
  "contract_violations": [],
  "recommendation": "APPROVED_FOR_EXPERIMENTAL_PIPELINE"
}
```

## Violaciones de Contrato Bloqueantes (`BLOCKER`)
- Presencia de tipo `pa.null()` en columnas de esquemas.
- Conversión de `NULL` a `0.0` o `""`.
- Duplicados en la clave primaria declarada.
- Ausencia de `policy_version` o `data_cutoff`.
- `input_bundle_hash == output_payload_hash` en etapas de transformación.
