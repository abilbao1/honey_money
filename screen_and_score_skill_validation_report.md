# Screen and Score Skill Discovery & Validation Report

**Report Date**: 2026-09-23  
**Governance Authority**: DEC-20260923-019 (`SCREEN_AND_SCORE_SKILL_AUTHORIZATION`)  
**Skill Implementation Status**: `BLOCKED_MISSING_CANONICAL_SCORING_ENTRYPOINT`  
**Dry Run Verdict**: `SIMULATION_VERIFIED_BLOCKED_AT_STAGE_2_CHECKPOINT`  

---

## 1. Resumen Ejecutivo

En cumplimiento del mandato del Directorio para la formalización de la skill de workspace `screen-and-score`, se ha completado el descubrimiento de código, la definición de contratos y la validación por dry-run.

1. **Skill Creada y Descubrible**:
   - Ubicación: `.agents/skills/screen-and-score/SKILL.md`
   - Recursos: `resources/execution_contract.json` y `resources/output_contract.json`
   - Descubrimiento: Frontmatter configurado con triggers semánticos requeridos (`ejecutar filtrado`, `actualizar candidatos`, `obtener candidatas`, `correr el screener`, `filtrar y puntuar empresas`, `screen and score`, `calcular Company Score`).

2. **Etapa 1 (Filtrado y Enriquecimiento) Verificada**:
   - Entrypoint canónico: `investment_os/main.py`
   - Comando verificado: `python main.py --run-screener --strategy mid-large --data-cutoff <YYYY-MM-DD>`
   - Contratos vigentes: Universo deduplicado por CIK, $3.6\text{B}$ USD market cap, orden `market_cap DESC, CIK ASC`, $\le 50$ candidatos, 0 columnas `pa.null()`.

3. **Etapa 2 (Company Score v2) Bloqueada**:
   - **Dictamen**: `SKILL_IMPLEMENTATION_STATUS = BLOCKED_MISSING_CANONICAL_SCORING_ENTRYPOINT`
   - **Causa**: Tras la auditoría exhaustiva del repositorio, se constató que no existe un wrapper CLI canónico de producción que conecte directamente `candidates_enriched_mid-large.parquet` con el motor `FastScoringEngineV2`. Los scripts existentes están hardcodeados a poblaciones específicas (5 empresas shadow o 30 empresas de cohorte 2) o bien ejecutan agentes cualitativos LLM (`fast_orchestrator.py`) en lugar del cálculo cuantitativo formal de FAST 2.0.0.
   - Conforme a la Rule 00 y el mandato recibido, **no se ha inventado ningún entrypoint** ni flujo ficticio. Se documenta la situación y se solicita la decisión metodológica de autoridad.

---

## 2. Auditoría Exhaustiva de Entrypoints

### Etapa 1: Filtrado y Enriquecimiento
- **Script**: `investment_os/main.py`
- **Comando canónico**:
  ```bash
  python main.py --run-screener --strategy mid-large --data-cutoff <YYYY-MM-DD>
  ```
- **Argumentos**: `--run-screener` (requerido), `--strategy mid-large` (requerido), `--data-cutoff` (opcional en CLI, obligatorio por contrato de la skill).
- **Entradas**: SEC EDGAR `companyfacts.zip`, submission details, `federales/config/strategies/mid_large.json`, snapshot de mercado.
- **Salidas**: `candidates_mid-large.parquet`, `candidates_enriched_mid-large.parquet`, `candidate_preliminary_metrics.parquet`.
- **Estado**: **CANONICAL_AND_VERIFIED**.

### Etapa 2: FAST Company Score v2 (Auditoría de Candidatos)

| ID Entrypoint | Archivo | Motor Ejecutado | Entrada Aceptada | Limitación Bloqueante |
| :--- | :--- | :--- | :--- | :--- |
| **Entrypoint A** | `federales/scripts/run_company_score_v2.py` | `FastScoringEngineV2` | JSONs en `data/runs/run_20260913_fast_architecture_v2` | Hardcodeado a 5 empresas (`MSFT`, `FTNT`, `FICO`, `MNST`, `MCFT`). Sin CLI dinámico. |
| **Entrypoint B** | `federales/src/orchestration/fast_orchestrator.py` | LLM Agents (`context_fast`, `synthesizer_fast`) | `--parquet candidates_enriched_*.parquet` | **No ejecuta FAST 2.0.0**. Ejecuta agentes cualitativos LLM para señales y routing, no Company Score cuantitativo. |
| **Entrypoint C** | `federales/scripts/run_cohort_2_blind_validation.py` | `FastScoringEngineV2` | SEC EDGAR zip histórico | Hardcodeado a las 30 entidades selladas de Cohorte 2. Harness de validación ciega, no CLI genérico. |
| **Entrypoint D** | `federales/src/engine/scoring/fast_scoring_engine_v2.py` | `FastScoringEngineV2` | Objeto `FastScoringEntityInput` | Motor in-memory. **Carece de wrapper CLI** de producción. |

**Conclusión de Auditoría**: Ninguno de los scripts actuales es un entrypoint productivo autorizado para evaluar los candidatos del Parquet preliminar bajo FAST 2.0.0.

---

## 3. Simulación por Dry-Run (Sin Efectos Secundarios)

El dry-run simuló la ejecución de la skill sin realizar descargas de red, sin recalcular finanzas y sin modificar el working tree:
1. **Precondiciones**:
   - `governance/current_state.json`: `preliminary_pipeline.status` = `REMEDIATION_PASSED_WITH_CURRENT_ENRICHMENT_LIMITATIONS` $\implies$ **PASS**.
   - `fast_scoring_v2.json`: Hash `9928640f0efd62575d0d611915ffea5dc28698184d5ed400743a8b2127c379ed` $\implies$ **PASS**.
2. **Simulación Etapa 1**:
   - Comando planificado: `python main.py --run-screener --strategy mid-large --data-cutoff 2026-09-08`
   - Entradas verificadas: Universo, estrategia declarativa y snapshot congelado.
   - Estado: **READY_FOR_EXECUTION**.
3. **Punto de Control Etapa 2**:
   - Al evaluar la invocación de FAST Company Score v2, se activa el control arquitectónico:
   - **`BLOCKED_MISSING_CANONICAL_SCORING_ENTRYPOINT`**
   - Ejecución suspendida ordenadamente sin invención de código.
4. **Invariantes Preservadas en Dry-Run**:
   - Descargas SEC realizadas: **0**
   - Candidatos nuevos generados: **0**
   - Scores calculados: **0**
   - Parquets sobrescritos: **0**
   - Operaciones Git ejecutadas: **0**

---

## 4. Estructura y Contratos de la Skill

La skill queda configurada bajo los siguientes archivos canónicos:
```
federales/
├── .agents/skills/screen-and-score/
│   ├── SKILL.md
│   └── resources/
│       ├── execution_contract.json
│       └── output_contract.json
├── screen_and_score_skill_entrypoint_audit.json
├── screen_and_score_skill_dry_run.json
└── screen_and_score_skill_validation_report.md
```

### Contrato de Ejecución (`execution_contract.json`)
```json
{
  "skill": "screen-and-score",
  "stages": [
    "PRELIMINARY_FILTER_AND_ENRICHMENT",
    "FAST_COMPANY_SCORE_V2"
  ],
  "maximum_candidates": 50,
  "strategy": "mid-large",
  "data_cutoff_required": true,
  "automatic_code_changes": false,
  "automatic_git_operations": false,
  "automatic_consumer_activation": false
}
```

### Contrato de Salida y Reconciliación (`output_contract.json`)
Define el esquema estricto (Draft 2020-12) para validar:
- Metadatos de ejecución (`run_status`, `data_cutoff`, `strategy_hash`, `universe_hash`).
- Resumen de filtrado preliminar ($\le 50$ entidades, sin columnas nulas).
- Resultados FAST 2.0.0 (`policy_hash`, `coverage_tier`, `result_status`).
- Invariante de reconciliación obligatoria:
  $$\text{selected\_count} = \text{scored\_count} + \text{blocked\_count}$$
- Rutas de artefactos generados.
- Los 11 estados de ejecución normativos.

---

## 5. Decisiones Requeridas de la Dirección

Para completar la autorización y activación operativa de la segunda etapa de la skill `screen-and-score`, se requiere que la Dirección emita una decisión sobre:

1. **Elección de Wrapper de Scoring Canónico**:
   - **Opción A (Recomendada)**: Autorizar la creación de un nuevo script CLI canónico `federales/scripts/run_company_score_from_parquet.py` que acepte `--parquet <path>` y `--output <dir>`, cargue cada candidato de `candidates_enriched_mid-large.parquet`, construya su `FastScoringEntityInput` e invoque `FastScoringEngineV2`.
   - **Opción B**: Autorizar la parametrización de `federales/scripts/run_company_score_v2.py` para reemplazar la lista hardcodeada por argumentos CLI de ruta Parquet.
2. **Autorización de Corrida Real**:
   - Mantener `SCREEN_AND_SCORE_REAL_EXECUTION = NOT_AUTHORIZED` hasta que la decisión de wrapper esté aprobada y testeada.
