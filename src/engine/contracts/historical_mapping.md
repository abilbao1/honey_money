# Mapping Contractual Upstream-Interno: HistoricalFinancialSeriesContract v1.0.0

Este documento especifica la correspondencia contractual exacta e inmutable entre el contrato canónico exportado por `investment_os` (`HistoricalFinancialSeriesContract v1.0.0`) y los modelos de consumo tipados en `federales`.

## 1. Principios Contractuales

1. **Unidireccionalidad Estricta**: `investment_os` es el único productor canónico; `federales` es exclusivamente un consumidor tipado.
2. **Inmutabilidad y Cero Modificación**: `federales` jamás altera ni escribe en los archivos upstream.
3. **No Defaults Ocultos ni Rellenos Silenciosos**: Un campo `null` nunca se convierte silenciosamente a cero (`0.0`).
4. **Verificación Canónica de Hash**: Se valida el hash SHA-256 del artefacto retirando `artifact_content_hash` y serializando con `sort_keys=True, indent=2`.
5. **Protección Semántica del Flujo**: `observed_levered_fcf` se clasifica estrictamente como `LEVERED_CASH_FLOW_PROXY`. Jamás se utiliza como FCFF ni se descuenta con WACC.

---

## 2. Tabla de Correspondencia de Modelos

| Upstream Schema (`investment_os`) | Modelo Interno de Consumo (`federales`) | Regla de Transformación |
| :--- | :--- | :--- |
| `HistoricalFinancialSeriesContract` | `HistoricalFinancialSeriesInput` | Identidad estructural directa. `extra="forbid"`. |
| `HistoricalLineage` | `HistoricalLineageInput` | Identidad directa. `extra="forbid"`. |
| `HistoricalCoverageSummary` | `HistoricalCoverageSummaryInput` | Identidad directa. `extra="forbid"`. |
| `HistoricalAnnualPeriod` | `HistoricalYearInput` | Identidad directa. Añade método diagnóstico `get_cash_flow_coverage()`. |
| `MetricObservation` | `HistoricalObservationInput` | Identidad directa. Deriva y valida `AvailabilityStatusEnum`. |
| `DerivedFinancialMetric` | `HistoricalDerivedMetricInput` | Identidad directa. Deriva y valida `AvailabilityStatusEnum`. |
| `FactObservationRef` | `FactObservationRef` | Identidad directa. |
| *(Diagnóstico derivado por año)* | `CashFlowComponentCoverageInput` | Cobertura explícita de componentes de cash flow. |
| *(Puntero en ValuationInput)* | `HistoricalArtifactReference` | Referencia tipada ligera persistida con la valoración. |
| *(Auditoría persistida)* | `HistoricalContractAuditResult` | Guardado atómicamente en `upstream_historical_contract_audit.json`. |

---

## 3. Detalle de Campos por Modelo

### 3.1 `HistoricalFinancialSeriesInput`
- `contract_version` (str): Debe ser `"1.0.0"`.
- `lineage` (`HistoricalLineageInput`):
  - `ticker` (str)
  - `cik` (str, zero-padded 10 dígitos)
  - `upstream_run_id` (str)
  - `contract_version` (str)
  - `source_dataset_name` (str, e.g. `"companyfacts.zip"`)
  - `source_dataset_hash` (str)
  - `extractor_version` (str)
  - `metrics_engine_version` (str)
  - `data_cutoff` (str, ISO 8601)
  - `generated_at` (str, ISO 8601)
- `coverage` (`HistoricalCoverageSummaryInput`):
  - `requested_years` (int)
  - `available_years_count` (int)
  - `coverage_status` (str, e.g. `"FULL_5Y"`, `"FULL_3Y"`, `"PARTIAL"`, `"INSUFFICIENT"`)
  - `available_fiscal_years` (List[int])
  - `missing_mandatory_fields_by_year` (Dict[str, List[str]])
- `annual_periods` (List[`HistoricalYearInput`])
- `artifact_content_hash` (Optional[str])

### 3.2 `HistoricalYearInput`
- `fiscal_year` (int)
- `fiscal_period` (str, default `"FY"`)
- `period_start_date` (Optional[str])
- `period_end_date` (str)
- `period_length_days` (Optional[int])
- `fiscal_calendar_status` (str, default `"STANDARD_365"`)
- `comparability_status` (str, default `"COMPARABLE"`)
- `structural_break_flags` (List[str])
- `restatement_status` (str, default `"ORIGINAL"`)
- `observation_status` (str, default `"COMPLETE"`)
- `quality_flags` (List[str])
- `metrics` (Dict[str, `HistoricalObservationInput`])
- `derived_metrics` (Dict[str, `HistoricalDerivedMetricInput`])

### 3.3 `HistoricalObservationInput`
- `value` (Optional[float]): Valor numérico real reportado.
- `unit` (str, default `"USD"`)
- `scale` (float, default 1.0)
- `confidence` (str, default `"HIGH"`)
- `source_concept` (str, nombre de la métrica normalizada)
- `source_tag` (Optional[str], tag XBRL seleccionado de SEC EDGAR)
- `form` (Optional[str], e.g. `"10-K"`, `"10-K/A"`)
- `filed_date` (Optional[str], fecha de presentación ante SEC)
- `accession_number` (Optional[str])
- `frame` (Optional[str])
- `candidate_count` (int)
- `selection_reason` (str)
- `restatement_status` (str)
- `observation_ref` (Optional[`FactObservationRef`])
- `availability_status` (`AvailabilityStatusEnum`, derivado y validado contractualmente):
  - `REPORTED_VALUE`: Requiere `value is not None` y `value != 0.0`.
  - `EXPLICIT_ZERO`: Requiere estrictamente `value == 0.0`.
  - `NOT_REPORTED`: Requiere estrictamente `value is None`.
  - `NOT_APPLICABLE`: Requiere estrictamente `value is None`.
  - `UNRESOLVED`: Observación no utilizable para cálculos.

---

## 4. Clasificación de Flujos y Mapeo en Valoración

| Métrica Upstream | Clasificación Obligatoria en `federales` | Autorización de Descuento con WACC | Uso Autorizado en Fase 2A |
| :--- | :--- | :--- | :--- |
| `observed_levered_fcf` | `LEVERED_CASH_FLOW_PROXY` | **PROHIBIDO (BLOQUEANTE)** | Diagnóstico exploratorio y comparativa con CFO. |
| `fcff_candidate` | `PROVISIONAL_NOT_APPROVED` | **PROHIBIDO** | Auditoría diagnóstica únicamente (Fase 2B). |
| `cfo` | `OPERATING_CASH_FLOW` | N/A | Flujo base para análisis de cobertura. |
| `capex` | `TOTAL_CAPITAL_EXPENDITURES` | N/A | Inversión total en capital. |
| `interest_expense` | `ACCRUED_INTEREST_EXPENSE` | N/A | Auditoría de cobertura para FCFF (Fase 2B). |
| `interest_paid` | `CASH_INTEREST_PAID` | N/A | Auditoría de cobertura para FCFF (Fase 2B). |

---

## 5. Incidencias Contractuales Emitidas

- `ERR_INCOMPATIBLE_HISTORICAL_CONTRACT` (BLOCKING): Fallo de schema o versión incompatible.
- `ERR_ARTIFACT_HASH_MISMATCH` (BLOCKING): Alteración de datos o hash no coincidente.
- `ERR_HISTORICAL_CUTOFF_VIOLATION` (BLOCKING): Cutoff posterior al de valoración u observación con `filed_date` posterior al cutoff.
- `ERR_TICKER_CIK_MISMATCH` (BLOCKING): Ticker o CIK no coincide con la entidad evaluada.
- `ERR_LEVERED_FCF_USED_AS_FCFF` (BLOCKING): Intento de descontar `LEVERED_CASH_FLOW_PROXY` con WACC en DCF.
- `WARN_PARTIAL_HISTORICAL_COVERAGE` (WARNING): Serie histórica menor a la solicitada (e.g. < 5 años).
- `WARN_UNRESOLVED_HISTORICAL_OBSERVATIONS` (WARNING): Existen observaciones marcadas como UNRESOLVED.
- `WARN_NON_COMPARABLE_PERIODS` (WARNING): Periodos con rupturas estructurales o longitud anómala.
- `WARN_SPORADIC_METRIC_NOT_REPORTED` (WARNING): Métrica faltante en un ejercicio específico.
