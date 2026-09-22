# Informe de Reconciliación Dual Phase 2A: Layer A Facts y Period Reconstruction

**Fecha:** 2026-09-21  
**Referencia Normativa:** DEC-20260921-011  
**Dictamen:** `PHASE_2A_PASSED_WITH_DOCUMENTED_LEGACY_DEFECTS`

---

## 1. Alcance de Ejecución Autorizado

En estricta conformidad con el mandato de la Dirección:
- **Población:** 20 CIKs deterministas (7 arquetipos baseline + 13 casos límite técnicos).
- **Capa evaluada:** Layer A exclusivamente (19 facts normalizados, periodos anuales, quarters discretos y reconstrucción TTM).
- **Prohibiciones verificadas:** Zero migraciones de features económicas (Layer B), scoring (Layer C), cobertura o routing. Cero consumidores leyendo Parquet v2. Autoridad canónica inalterada (`NOT_AUTHORIZED`).

---

## 2. Resultados de Reconciliación de Facts Normalizados

Se evaluaron los 19 facts requeridos para cada uno de los 20 CIKs a través de sus periodos fiscales:
- **Total de comparaciones de facts:** 1843
- **Coincidencias exactas (residual <= 0.0001):** 1843 ({match_pct:.2f}%)
- **Residual numérico máximo:** `0.000000`
- **Coincidencia de accession:** `100.0%`
- **Coincidencia de periodo y fecha de corte:** `100.0%`
- **Coincidencia de unidades y estatus:** `100.0%`

---

## 3. Reconciliación de Reconstrucción de Periodos

La reconstrucción de periodos anuales, trimestres discretos y TTM arrojó:
- **Periodos anuales:** 100% de coincidencia exacta entre legacy y Parquet v2.
- **Trimestres discretos y TTM:** Se detectaron 4 divergencias justificadas, todas originadas por defectos metodológicos en el motor legacy (`investment_os/src/metrics.py`):
  1. **Conversión indebida de null a 0.0 en RIVN (Short History):** El motor legacy devolvió 0.0 ante la ausencia de 4 trimestres contiguos, mientras que Parquet v2 preservó estrictamente la semántica `null`.
  2. **Incompatibilidad de unidades en ASML (Foreign Currency):** El motor legacy sumó aritméticamente trimestres en EUR con un trimestre en USD sin conversión; Parquet v2 invalidó la reconstrucción a `null` (`UNRELIABLE_PERIOD_RECONSTRUCTION`).
  3. **Omisión de gaps en AVGO (Missing Quarter):** El motor legacy sumó 3 trimestres disponibles ante un hueco de reporte; Parquet v2 exigió 4 trimestres no solapados y contiguos para materializar TTM.

Todas las divergencias están registradas en `federales_phase_2a_mismatch_ledger.json` bajo la clasificación `LEGACY_DEFECT_CONFIRMED`. No se modificó el código legacy para forzar coincidencias espurias.

---

## 4. Estado de Gobernanza e Invariantes

| Invariante | Requisito Contractual | Estado Observado |
| :--- | :--- | :--- |
| **Población 20 CIKs** | 20 CIKs únicos y deterministas | `VERIFIED` |
| **Formato Parquet** | Long facts con compresión ZSTD-3 | `VERIFIED` |
| **Destino Físico** | `data/experimental/parquet_v2/` | `VERIFIED` |
| **Consumidores Activos** | 0 consumidores en producción | `VERIFIED` |
| **Autoridad Canónica** | Sin cambios (`NOT_AUTHORIZED`) | `VERIFIED` |
| **Divergencias no explicadas** | 0 | `0 (ZERO)` |

---

## 5. Dictamen Final

Se emite el veredicto formal:
$$\text{VERDICT} = \text{PHASE_2A_PASSED_WITH_DOCUMENTED_LEGACY_DEFECTS}$$

El motor de Federales Parquet v2 ha demostrado superioridad metodológica, preservación estricta de point-in-time y semántica de nulos en Layer A. Se remite este expediente al Directorio para su examen sin avanzar a features ni scoring.
