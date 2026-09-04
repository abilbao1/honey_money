import os
import sys
import json
from datetime import datetime, timezone

FEDERALES_DIR = r"C:\Users\angel\Desktop\merkel\federales"
AUDITS_DIR = os.path.join(FEDERALES_DIR, "data", "audits")
IN_JSON = os.path.join(AUDITS_DIR, "global_project_audit_20260904_211151.json")

ts = "20260904_211500"
OUT_JSON = os.path.join(AUDITS_DIR, f"global_project_audit_{ts}.json")
OUT_MD = os.path.join(AUDITS_DIR, f"global_project_audit_{ts}.md")

with open(IN_JSON, "r", encoding="utf-8") as f:
    base_data = json.load(f)

# Fix main.py path in tracked changes
for t in base_data["git_repositories"]["investment_os"]["tracked_changes"]:
    if t["path"] == "ain.py":
        t["path"] = "main.py"
        t["absolute_path"] = r"C:\Users\angel\Desktop\merkel\investment_os\main.py"

# 4. Inventario de Arquitectura Real
architecture_inventory = {
    "investment_os": [
        {
            "component": "SEC EDGAR Provider",
            "file": "src/providers/edgar_provider.py",
            "test_file": "tests/test_historical_exporter.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Cliente con rate limiting oficial SEC (10 req/s), exponential backoff y User-Agent formal."
        },
        {
            "component": "Market Data Provider (yfinance)",
            "file": "src/providers/yfinance_provider.py",
            "test_file": "tests/test_gates_and_architecture.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Extraccion de precios, shares diluidas y market cap de mercado."
        },
        {
            "component": "Macro Data Provider",
            "file": "src/providers/macro_provider.py",
            "test_file": "tests/test_gates_and_architecture.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Extraccion de tasa libre de riesgo (Treasury 10Y)."
        },
        {
            "component": "Authoritative Security Master (Upstream)",
            "file": "src/security_master.py",
            "test_file": "tests/test_security_master_and_identity.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Carga y valida criptograficamente sec_security_master_snapshot_v1.json (SHA-256: 3315c609...). Impide mezclar CIKs o suplantar identidades."
        },
        {
            "component": "Filter AST & Evaluation Engine",
            "file": "src/filter_engine.py",
            "test_file": "tests/test_filter_engine_generic.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Motor dinamico de filtrado con logica jerarquica ALL, ANY, NOT, conversion de unidades y evaluacion de tolerancias."
        },
        {
            "component": "Screener Runner",
            "file": "src/screener.py",
            "test_file": "tests/test_screener_refactor.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Ejecutor de screening por lotes con persistencia CSV/Parquet."
        },
        {
            "component": "Legacy Screener",
            "file": "src/screener_legacy.py",
            "test_file": "tests/test_screener_regression_baseline.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Mantenido para tests de regresion comparativa con el motor refactorizado."
        },
        {
            "component": "Strategy Definitions (Mid/Large & Small Cap)",
            "file": "config/strategies.py",
            "test_file": "tests/test_mid_large_v2_gates.py, tests/test_small_cap_v2_gates.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Reglas de compuertas mecanicas y calidad para MID_LARGE_COMPOUNDER y SMALL_CAP_ASYMMETRY."
        },
        {
            "component": "Fundamental Metrics & TTM Reconstructor",
            "file": "src/metrics.py",
            "test_file": "tests/test_metrics.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Reconstruccion de cuartos discretos, agregacion TTM y ponderacion de dilucion."
        },
        {
            "component": "Historical Fact Extractor (SEC Archive)",
            "file": "src/historical/extractor.py",
            "test_file": "tests/test_historical_series.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Lectura directa de companyfacts.zip, resolucion 10-K vs 10-K/A, corte temporal y preservacion de facts originales."
        },
        {
            "component": "Historical Concept Catalog",
            "file": "src/historical/concept_catalog.py",
            "test_file": "tests/test_historical_series.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Catalogo formal de mapeo de conceptos fundamentales a tags US-GAAP e IFRS."
        },
        {
            "component": "Historical Derivations (DA, Debt, Cash Composites)",
            "file": "src/historical/derivations.py",
            "test_file": "tests/test_historical_series.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Composicion estricta sin duplicidades ni asunciones de cero no reportado."
        },
        {
            "component": "Historical Period & Fiscal Year Analyzer",
            "file": "src/historical/period_analyzer.py",
            "test_file": "tests/test_historical_series.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Manejo de anios fiscales de 52/53 semanas y periodos de transicion."
        },
        {
            "component": "Historical FCFF Component Auditor",
            "file": "src/historical/fcff_auditor.py",
            "test_file": "tests/test_historical_series.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Diagnostico de disponibilidad de componentes de flujo de caja sin calcular valor productivo."
        },
        {
            "component": "Historical Series Exporter",
            "file": "src/historical_exporter.py, src/historical/exporter.py",
            "test_file": "tests/test_historical_exporter.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Genera historical_financial_series.json y historical_series_audit.json con hash criptografico reproducible."
        },
        {
            "component": "Contract Runtime Models",
            "file": "src/models.py, src/historical/models.py, src/historical_contracts.py",
            "test_file": "tests/test_historical_series.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Modelos Pydantic V2 para validacion de esquemas de datos."
        }
    ],
    "federales": [
        {
            "component": "Consumption Contracts (Historical)",
            "file": "src/engine/contracts/historical_consumption.py, src/engine/contracts/historical.py",
            "test_file": "tests/engine/test_historical_contract_integration.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Contrato de ingesta y mapeo con backwards-compatibility aliases."
        },
        {
            "component": "Production FCFF Contracts",
            "file": "src/engine/contracts/historical_fcff.py",
            "test_file": "tests/engine/test_phase2c_historical_fcff.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Contrato inmutable para series historicas de FCFF (Fase 2C)."
        },
        {
            "component": "Normalization Methodology Contracts",
            "file": "src/engine/contracts/fcff_normalization_assessment.py",
            "test_file": "tests/engine/test_phase3a_definitive_run.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Contratos para politicas de diagnostico, assessments y reportes agregados."
        },
        {
            "component": "Canonical Security Master (Federales)",
            "file": "src/engine/security_master.py",
            "test_file": "tests/engine/test_security_master_and_identity.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Verificacion criptografica de identidad SEC (CIK <-> Ticker) en ingesta."
        },
        {
            "component": "FCFF Production Auditor (Fase 2C)",
            "file": "src/engine/auditors/fcff_production_auditor.py",
            "test_file": "tests/engine/test_phase2c_source_forensic_audit.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Calcula el FCFF historico observado bajo politica fiscal e intereses 1.0.0."
        },
        {
            "component": "FCFF Normalization Methodology Auditor (Fase 3A)",
            "file": "src/engine/auditors/fcff_normalization_auditor.py",
            "test_file": "tests/engine/test_phase3a_definitive_run.py",
            "classification": "DIAGNOSTIC_ONLY",
            "notes": "Reconciliacion exacta sin tolerancia y diagnostico en 5 metodos. Bloqueado para valoracion."
        },
        {
            "component": "General Operating Valuation Profile (DCF/Reverse DCF Engine)",
            "file": "src/engine/profiles/general_operating.py",
            "test_file": "tests/engine/test_phase1_controlled_mu_and_economic_status.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "DCF Enterprise Value, Reverse DCF biseccion, proteccion semantica ERR_LEVERED_FCF_USED_AS_FCFF y deduccion estricta de deuda neta."
        },
        {
            "component": "Unsupported Valuation Profile",
            "file": "src/engine/profiles/unsupported.py",
            "test_file": "tests/engine/test_adapter_and_plausibility.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Bloquea perfiles financieros y entidades no aptas."
        },
        {
            "component": "Legacy Deterministic Models Helper",
            "file": "src/valuation/deterministic_models.py",
            "test_file": "Sin tests directos (usado por CLI)",
            "classification": "PLACEHOLDER",
            "notes": "Script standalone con DCF simplificado que ignora deuda neta (equity_value = enterprise_value) y carece de tipado de flujos."
        },
        {
            "component": "Deterministic Scoring Engine",
            "file": "src/synthesizer/scoring_engine.py",
            "test_file": "tests/deep_synthesizer_tests.py",
            "classification": "IMPLEMENTED_NOT_INTEGRATED",
            "notes": "Calcula Company Score e Investment Score deterministamente, pero no esta cableado en fast_orchestrator.py."
        },
        {
            "component": "LLM Abstraction Layer (Groq & Gemini)",
            "file": "src/llm/router.py, src/llm/providers/groq_provider.py, src/llm/providers/gemini_provider.py",
            "test_file": "tests/test_llm_layer.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Router unificado con fallback automatico, rate limiting, control de concurrencia y reparacion de schema."
        },
        {
            "component": "FAST Context & Synthesizer Pipeline",
            "file": "src/orchestration/fast_orchestrator.py, src/orchestration/fast_schemas.py",
            "test_file": "tests/fast_agent_mock_test.py, tests/fast_input_tests.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Ejecutor cualitativo con salidas estructuradas en Pydantic y prompts en .agents/."
        },
        {
            "component": "Validator Runner",
            "file": "src/orchestration/validator_runner.py",
            "test_file": "tests/integration_tests.py",
            "classification": "IMPLEMENTED_AND_TESTED",
            "notes": "Ejecuta agente validador y construye validated_baseline aplicando used_value devuelto por el LLM."
        },
        {
            "component": "Ranking Runner",
            "file": "src/orchestration/ranking_runner.py",
            "test_file": "tests/integration_tests.py",
            "classification": "DIAGNOSTIC_ONLY",
            "notes": "Ordena candidatos en base al score emitido por Synthesizer FAST."
        },
        {
            "component": "DEEP Context & Synthesizer Pipeline",
            "file": ".agents/agents/deep_context_thesis/agent.md, .agents/agents/synthesizer_deep/agent.md",
            "test_file": "tests/deep_context_tests.py",
            "classification": "NOT_IMPLEMENTED",
            "notes": "Solo existen prompts y funciones mock; no existe runner ejecutable (deep_orchestrator.py)."
        },
        {
            "component": "SEC History Extractor (Federales)",
            "file": "src/engine/extraction/sec_history_extractor.py",
            "test_file": "Sin tests asociados",
            "classification": "REVOKED",
            "notes": "Implementacion duplicada de extraccion SEC en Federales. Codigo muerto no importado por ningun modulo."
        },
        {
            "component": "End-to-End Orchestrator",
            "file": "src/orchestrator/init_run.py, src/orchestrator/batch_generator.py",
            "test_file": "Sin tests completos",
            "classification": "PARTIALLY_IMPLEMENTED",
            "notes": "Orquestacion fragmentada en scripts independientes sin pipeline continuo."
        }
    ]
}

# 5. Duplicaciones y Brechas de Frontera
boundary_breaches = [
    {
        "component": "SEC History Extractor (sec_history_extractor.py)",
        "current_repository": "federales/src/engine/extraction/sec_history_extractor.py",
        "correct_owner": "investment_os/src/historical/extractor.py",
        "duplicated_logic": "Lectura de archivos zip de SEC, resolucion de conceptos XBRL (CONCEPT_TAG_MAP), parseo de hechos y gestion de enmiendas.",
        "risk": "Divergencia en criterios de extraccion y mantenimiento de codigo muerto.",
        "required_action": "Eliminar formalmente el modulo en federales."
    },
    {
        "component": "Security Master Snapshot (sec_security_master_snapshot_v1.json)",
        "current_repository": "Ambos (investment_os/data/security_master y federales/data/security_master)",
        "correct_owner": "investment_os (productor) -> federales (consumidor)",
        "duplicated_logic": "Archivo identico de 1.28 MB (SHA-256: 3315c609...). Logica de carga y verificacion criptografica duplicada.",
        "risk": "Desincronizacion en caso de actualizacion del universo en un solo repositorio.",
        "required_action": "Formalizar a investment_os como unico repositorio que genera y versiona el snapshot; federales debe validar el hash sin duplicar la generacion."
    },
    {
        "component": "Scoring Logic (calculate_company_score / calculate_investment_score)",
        "current_repository": "federales/src/synthesizer/scoring_engine.py vs fast_schemas.py (LLM)",
        "correct_owner": "federales (Motor Determinista de Python)",
        "duplicated_logic": "El calculo del score de empresa y de inversion existe en Python pero fast_orchestrator.py le pide al LLM que invente/estime el final_score en el prompt.",
        "risk": "Alucinacion de notas numericas, incoherencia con las reglas de penalizacion de la estrategia.",
        "required_action": "Conectar scoring_engine.py al final de fast_orchestrator.py y forzar que el LLM solo emita diagnostico cualitativo."
    }
]

# 6. Contratos Versionados
versioned_contracts = [
    {
        "contract_name": "CandidatesEnrichedContract",
        "owner_repository": "investment_os",
        "version": "1.0.0",
        "producer": "src/screener.py",
        "consumer": "federales/src/orchestration/validator_runner.py, fast_orchestrator.py",
        "schema_path": "config/strategies/*.json",
        "runtime_model_path": "src/models.py",
        "tests": "tests/test_screener_refactor.py",
        "current_status": "ACTIVE_PRODUCTION",
        "known_consumers": ["validator_runner", "fast_orchestrator"]
    },
    {
        "contract_name": "HistoricalFinancialSeriesContract",
        "owner_repository": "investment_os",
        "version": "1.0.0",
        "producer": "src/historical_exporter.py",
        "consumer": "federales/src/engine/auditors/fcff_production_auditor.py",
        "schema_path": "outputs/historical/.../historical_financial_series.json",
        "runtime_model_path": "src/historical/models.py, src/historical_contracts.py",
        "tests": "tests/test_historical_series.py, tests/test_historical_exporter.py",
        "current_status": "ACTIVE_PRODUCTION",
        "known_consumers": ["fcff_production_auditor", "historical_consumption"]
    },
    {
        "contract_name": "HistoricalFcffSeries",
        "owner_repository": "federales",
        "version": "1.0.0",
        "producer": "src/engine/auditors/fcff_production_auditor.py",
        "consumer": "src/engine/auditors/fcff_normalization_auditor.py",
        "schema_path": "data/runs/run_20260904_phase2c_verified/*/historical_fcff_series.json",
        "runtime_model_path": "src/engine/contracts/historical_fcff.py",
        "tests": "tests/engine/test_phase2c_historical_fcff.py",
        "current_status": "ACTIVE_PRODUCTION",
        "known_consumers": ["fcff_normalization_auditor"]
    },
    {
        "contract_name": "FcffNormalizationMethodAssessment",
        "owner_repository": "federales",
        "version": "1.0.0",
        "producer": "src/engine/auditors/fcff_normalization_auditor.py",
        "consumer": "None (valuation_eligibility = NOT_AUTHORIZED)",
        "schema_path": "data/runs/run_20260904_phase3a_normalization_final/*/fcff_normalization_assessment.json",
        "runtime_model_path": "src/engine/contracts/fcff_normalization_assessment.py",
        "tests": "tests/engine/test_phase3a_definitive_run.py",
        "current_status": "DIAGNOSTIC_VALID",
        "known_consumers": ["Report generation script"]
    },
    {
        "contract_name": "ValuationInput / GeneralOperatingValuationData",
        "owner_repository": "federales",
        "version": "1.0.0",
        "producer": "src/engine/adapters/historical_adapter.py (o fixtures)",
        "consumer": "src/engine/profiles/general_operating.py",
        "schema_path": "Sin schema JSON independiente",
        "runtime_model_path": "src/engine/contracts/valuation_inputs.py",
        "tests": "tests/engine/test_phase1_controlled_mu_and_economic_status.py",
        "current_status": "ACTIVE_PRODUCTION",
        "known_consumers": ["GeneralOperatingProfileExecutor"]
    },
    {
        "contract_name": "GeneralOperatingValuationResult",
        "owner_repository": "federales",
        "version": "1.0.0",
        "producer": "src/engine/profiles/general_operating.py",
        "consumer": "Persistencia de valoracion",
        "schema_path": "Sin schema JSON independiente",
        "runtime_model_path": "src/engine/contracts/valuation_results.py",
        "tests": "tests/engine/test_phase1_vertical.py",
        "current_status": "ACTIVE_PRODUCTION",
        "known_consumers": ["Valuation persistence"]
    },
    {
        "contract_name": "ContextFastSchema",
        "owner_repository": "federales",
        "version": "1.0.0",
        "producer": "fast_orchestrator.py (Context FAST Agent)",
        "consumer": "fast_orchestrator.py (Synthesizer FAST Agent)",
        "schema_path": "config/schemas/context_fast_schema.json",
        "runtime_model_path": "src/orchestration/fast_schemas.py",
        "tests": "tests/fast_agent_mock_test.py",
        "current_status": "ACTIVE_PRODUCTION",
        "known_consumers": ["Synthesizer FAST Agent"]
    },
    {
        "contract_name": "SynthesizerFastSchema",
        "owner_repository": "federales",
        "version": "1.0.0",
        "producer": "fast_orchestrator.py (Synthesizer FAST Agent)",
        "consumer": "src/orchestration/ranking_runner.py",
        "schema_path": "config/schemas/synthesizer_fast_schema.json",
        "runtime_model_path": "src/orchestration/fast_schemas.py",
        "tests": "tests/fast_agent_mock_test.py",
        "current_status": "ACTIVE_PRODUCTION",
        "known_consumers": ["ranking_runner"]
    }
]

# 9. Auditoria del Motor de Valoracion
valuation_engine_audit = {
    "flow_identity": {
        "fcf_ttm_representation": "En candidates_enriched.parquet representa CFO - CapEx (flujo de caja libre apalancado / proxy observado). En HistoricalFcffSeries representa FCFF no apalancado formal con ajuste fiscal e intereses.",
        "supported_dcf_bases": ["TTM", "NORMALIZED_5Y_AVG", "LEVERED_CASH_FLOW_PROXY"],
        "flow_typing": "Estrictamente tipado via FcfBaseTypeEnum (FcfBaseTypeEnum.TTM, NORMALIZED_5Y_AVG, LEVERED_CASH_FLOW_PROXY).",
        "levered_discount_protection": "IMPLEMENTADO y ACTIVO: Linea 372 de general_operating.py genera incidencia BLOCKING ERR_LEVERED_FCF_USED_AS_FCFF y aborta el calculo si LEVERED_CASH_FLOW_PROXY se combina con WACC.",
        "legacy_helper_risk": "deterministic_models.py (src/valuation/) carece de tipado y descuenta flujos genericos sin validar si son apalancados o no."
    },
    "dcf_architecture": {
        "model_type": "Enterprise Value DCF (FCFF descontado con WACC).",
        "discount_rate": "WACC parametrizado en WaccParameters.",
        "enterprise_value": "Suma de flujos descontados en horizonte explicito + Terminal Value descontado.",
        "net_debt_treatment": "Deducido estrictamente de Enterprise Value (Equity Value = EV - Net Debt). Prohibido asumir deuda cero por defecto (ERR_MISSING_NET_DEBT). En deterministic_models.py se ignora (equity_value = enterprise_value).",
        "shares_treatment": "Acciones diluidas TTM proyectadas con senda de dilucion anual (shares_projected = shares_diluted_ttm * (1 + annual_dilution_rate)^years).",
        "terminal_value_formula": "Modelo de Gordon Growth: (FCFF_horizonte * (1 + g)) / (WACC - g), con salvaguarda de spread minimo (WACC - g >= 1.5%).",
        "timing_convention": "Descuento a fin de periodo (1 + WACC)^t. No se aplica convencion de mitad de anio.",
        "sensitivities": "Reverse DCF biseccion para resolver CAGR implicito; calculo de impacto de shock de crecimiento (-2pp) y shock de WACC (+1pp)."
    },
    "normalization_status": {
        "diagnostic_methods": ["HISTORICAL_MEDIAN", "HISTORICAL_MEAN", "RECENCY_WEIGHTED_MEAN", "MEDIAN_FCFF_MARGIN_CURRENT_REV", "MEDIAN_FCFF_MARGIN_HISTORICAL_MEDIAN_REV"],
        "productive_methods_connected_to_dcf": "NINGUNO. valuation_eligibility = 'NOT_AUTHORIZED' en todo el catalogo de candidatos de Fase 3A.",
        "coverage": "6 de 6 entidades evaluadas en Fase 3A definitiva (30 periodos reconciliados).",
        "blocking_reasons": ["SYSTEMATIC_TAX_EXCLUSION (MU)", "STRUCTURAL_BREAK_REQUIRES_REVIEW (NVDA)", "UNALIGNED_REVENUE_REFERENCE (AVGO)"]
    },
    "wacc_audit": {
        "source": "Actualmente depende de MANUAL_CONTROLLED_ASSUMPTION (e.g. 8.5% en tests controlados).",
        "formula": "Media ponderada CAPM: Ke * (E/V) + Kd * (1-t) * (D/V).",
        "fallbacks": "No existe pipeline determinista de calculo de WACC de mercado a partir de beta y estructura de capital.",
        "ability_to_reach_validated": "BLOQUEADO: general_operating.py exige WaccSourceTypeEnum.EXTERNAL_VERIFIED para emitir valuation_status = VALIDATED. Al usar asuncion manual, toda valoracion queda forzada a PROVISIONAL."
    }
}

# 10. Auditoria de Agentes
agent_audit = {
    "agents": [
        {
            "agent_name": "Context FAST Agent",
            "mode": "FAST",
            "input_contract": "CandidatesEnrichedContract + quantitative_baseline",
            "output_contract": "ContextFastSchema",
            "responsibility": "Extraccion de contexto de negocio, dinamica de sector, catalizadores materiales y redaccion de tesis cualitativa.",
            "deterministic_fields": [],
            "qualitative_fields": ["business_context", "sector_context", "recent_material_developments", "traceable_claims", "research_questions"],
            "current_integration": "IMPLEMENTED_AND_TESTED",
            "tests": "tests/fast_agent_mock_test.py, tests/fast_input_tests.py",
            "operational_status": "OPERATIONAL"
        },
        {
            "agent_name": "Synthesizer FAST Agent",
            "mode": "FAST",
            "input_contract": "ContextFastSchema + quantitative_baseline",
            "output_contract": "SynthesizerFastSchema",
            "responsibility": "Sintesis de arquetipo economico, diagnostico estructural, alineacion con estrategia y recomendacion de siguiente accion.",
            "deterministic_fields": ["score_calculation.final_score (ANOMALIA: campo numerico estimado por LLM)"],
            "qualitative_fields": ["economic_archetype", "structural_diagnosis", "valuation_signals", "strategy_alignment", "next_action"],
            "current_integration": "IMPLEMENTED_AND_TESTED",
            "tests": "tests/fast_agent_mock_test.py",
            "operational_status": "OPERATIONAL_WITH_HEURISTIC_LEAK"
        },
        {
            "agent_name": "Validator Agent",
            "mode": "FAST / HYBRID",
            "input_contract": "Row de Parquet con issues de validacion",
            "output_contract": "ValidationResult (validated_baseline)",
            "responsibility": "Investigar advertencias de datos (WARNING, NULL) y emitir ajuste justificado.",
            "deterministic_fields": ["used_value"],
            "qualitative_fields": ["reasoning", "evidence_source"],
            "current_integration": "IMPLEMENTED_AND_TESTED",
            "tests": "tests/integration_tests.py",
            "operational_status": "OPERATIONAL_UNVERIFIED_EVIDENCE"
        },
        {
            "agent_name": "Ranking Runner",
            "mode": "BATCH_DETERMINISTIC",
            "input_contract": "synthesizer_fast.json por empresa",
            "output_contract": "SynthesizerRankingSchema (ranking.json, csv, md)",
            "responsibility": "Consolidar y ordenar empresas segun fast_score DESC.",
            "deterministic_fields": ["fast_score", "rank"],
            "qualitative_fields": ["primary_strength", "binding_weakness"],
            "current_integration": "IMPLEMENTED_AND_TESTED",
            "tests": "tests/integration_tests.py",
            "operational_status": "OPERATIONAL_DIAGNOSTIC_ONLY"
        },
        {
            "agent_name": "Context DEEP Agent",
            "mode": "DEEP",
            "input_contract": "ContextFastSchema + 10-K filings profundos",
            "output_contract": "DeepContextThesisSchema",
            "responsibility": "Investigacion profunda de fuentes primarias y validacion de tesis anti-anclaje.",
            "deterministic_fields": [],
            "qualitative_fields": ["operating_thesis", "expectations_bridge", "counter_thesis"],
            "current_integration": "NOT_IMPLEMENTED",
            "tests": "tests/deep_context_tests.py (Mock helper)",
            "operational_status": "DESIGN_ONLY"
        },
        {
            "agent_name": "Synthesizer DEEP Agent",
            "mode": "DEEP",
            "input_contract": "DeepContextThesisSchema + DCF outputs",
            "output_contract": "SynthesizerDeepSchema",
            "responsibility": "Tesis final de inversion, asignacion de tamano de posicion y mitigacion de riesgos.",
            "deterministic_fields": [],
            "qualitative_fields": ["conviction_level", "thesis_summary", "risk_mitigation"],
            "current_integration": "NOT_IMPLEMENTED",
            "tests": "tests/deep_synthesizer_tests.py (Scoring formulas unit tests)",
            "operational_status": "DESIGN_ONLY"
        }
    ],
    "critical_agent_checks": {
        "fast_calculates_python_data": "SI: final_score, pre_constraint_score y penalizaciones se solicitan al LLM en SynthesizerFastSchema en vez de llamar a scoring_engine.py.",
        "synthesizer_values_or_scores": "SI: El Synthesizer FAST emite puntuacion cuantitativa y evalua señales de valoracion.",
        "deep_implementation_status": "Solo disenado en prompts markdown (.agents/agents/deep_*); no existe orchestrator ejecutable.",
        "agents_modify_deterministic_metrics": "En el flujo actual de ValidatorRunner, el LLM puede devolver used_value que sobreescribe campos en validated_baseline sin comprobacion de hechos SEC en Python.",
        "validator_completes_without_evidence": "SI: validator_runner.py inyecta used_value en validated_baseline confiando en el texto del LLM si el status es VALIDATED o VALIDATED_WITH_ADJUSTMENT.",
        "ranking_consumes_comparable_results": "PARCIAL: Ranking ordena por fast_score, pero dicho score proviene de estimaciones subjetivas del LLM que pueden mezclar calidades dispares de datos."
    }
}

# 12. Diferencias Documentacion vs Realidad
doc_discrepancies = [
    {
        "claim": "Las series de FCFF de Fase 2C son canónicas e inmutables",
        "classification": "VERIFIED_BY_CODE_AND_ARTIFACT",
        "evidence": "run_20260904_phase2c_verified contiene los 6 tickers con hashes criptograficos verificados y cero modificaciones."
    },
    {
        "claim": "Fase 3A definitiva utiliza exactamente las series de Fase 2C sin tolerancias",
        "classification": "VERIFIED_BY_CODE_AND_ARTIFACT",
        "evidence": "30/30 periodos en EXACT_MATCH en run_20260904_phase3a_normalization_final, verificado por 14 tests automatizados."
    },
    {
        "claim": "Fase 3B (Politica fiscal normalizada) esta implementada en el pipeline",
        "classification": "DOCUMENTED_NOT_IMPLEMENTED",
        "evidence": "No existe normalized_tax_assessment.py ni run_phase3b_tax_audit.py. Desarrollo estrictamente detenido por orden de usuario."
    },
    {
        "claim": "Los candidatos de normalizacion de Fase 3A alimentan el modelo DCF",
        "classification": "CONTRADICTED_BY_CODE",
        "evidence": "valuation_eligibility = 'NOT_AUTHORIZED' en todos los candidatos y assessments; DCF no tiene conexion con candidatos diagnosticos."
    },
    {
        "claim": "El script deterministic_models.py descuenta deuda neta en DCF",
        "classification": "CONTRADICTED_BY_CODE",
        "evidence": "deterministic_models.py linea 17: 'equity_value = enterprise_value # Ignoring net debt for this minimal example'."
    },
    {
        "claim": "Pipeline DEEP esta completamente implementado",
        "classification": "DOCUMENTED_NOT_IMPLEMENTED",
        "evidence": "Solo existen prompts markdown (.agents/agents/deep_*) y tests aislados con diccionarios simulados; no existe deep_orchestrator.py."
    },
    {
        "claim": "Synthesizer FAST emite scores basados en scoring_engine.py",
        "classification": "CONTRADICTED_BY_CODE",
        "evidence": "fast_orchestrator.py pide el final_score directamente al LLM; scoring_engine.py no es importado ni llamado en el pipeline FAST."
    },
    {
        "claim": "Validator valida y ajusta datos cotejando contra filings SEC",
        "classification": "CONTRADICTED_BY_CODE",
        "evidence": "validator_runner.py aplica used_value devuelto por el LLM en validated_baseline sin comprobacion independiente de filings."
    }
]

# 13. Evaluacion de Preparacion por Bloque
readiness_evaluation = [
    {
        "block": "Filtrado (Screening)",
        "status": "READY",
        "evidence": "87 tests pasando en investment_os. Multi-gate, ast parser, separacion mid/large vs small cap operativos.",
        "missing_requirements": "Ninguno para screening inicial.",
        "blocking_dependencies": "Ninguna.",
        "recommended_action": "Mantener congelado."
    },
    {
        "block": "Historicos (SEC Fact Extraction)",
        "status": "READY",
        "evidence": "Extraccion de facts de 10-K, deduplicacion, corte temporal y generacion de contratos verificada.",
        "missing_requirements": "Ninguno.",
        "blocking_dependencies": "Ninguna.",
        "recommended_action": "Mantener como fuente canonica upstream."
    },
    {
        "block": "FCFF Historico Observado",
        "status": "READY",
        "evidence": "Fase 2C aceptada formalmente (run_20260904_phase2c_verified). Hashes inmutables.",
        "missing_requirements": "Ninguno.",
        "blocking_dependencies": "Ninguna.",
        "recommended_action": "Mantener inmutable."
    },
    {
        "block": "Normalizacion Metodologica",
        "status": "READY_WITH_LIMITATIONS",
        "evidence": "Fase 3A definitiva aceptada como diagnostico (run_20260904_phase3a_normalization_final).",
        "missing_requirements": "Fase 3B (politica fiscal normalizada) para resolver sesgo de seleccion en MU/AVGO/REPX.",
        "blocking_dependencies": "Aprobacion de la especificacion de politica fiscal normalizada.",
        "recommended_action": "Desarrollar Fase 3B en cuanto sea autorizada."
    },
    {
        "block": "WACC",
        "status": "NOT_READY",
        "evidence": "ValuationInput solo admite MANUAL_CONTROLLED_ASSUMPTION, forzando estado PROVISIONAL en DCF.",
        "missing_requirements": "Pipeline determinista de derivacion de WACC de mercado (CAPM, beta fundamental, spread de deuda).",
        "blocking_dependencies": "Diseno de politica de WACC verificada.",
        "recommended_action": "Implementar modulo determinista de calculo y versionado de WACC."
    },
    {
        "block": "Escenarios",
        "status": "READY_WITH_LIMITATIONS",
        "evidence": "Intervalos de Reverse DCF y sensibilidades basicas implementadas.",
        "missing_requirements": "Motor formal de escenarios macro y operativos (Bull/Base/Bear).",
        "blocking_dependencies": "Definicion contractual de escenarios.",
        "recommended_action": "Disenar contrato MultiScenarioValuation."
    },
    {
        "block": "DCF (Discounted Cash Flow)",
        "status": "READY_WITH_LIMITATIONS",
        "evidence": "GeneralOperatingProfileExecutor implementa logica estricta de EV, deduccion de deuda y proteccion contra flujos apalancados.",
        "missing_requirements": "Conexion a flujos normalizados autorizados y WACC validado.",
        "blocking_dependencies": "Fase 3B (normalizacion productiva) y WACC determinista.",
        "recommended_action": "Conectar candidatos normalizados una vez aprobada la Fase 3B."
    },
    {
        "block": "Company Assessment",
        "status": "NOT_READY",
        "evidence": "Logica en scoring_engine.py esta desconectada del pipeline FAST.",
        "missing_requirements": "Cableado de Company Score determinista en el orquestador.",
        "blocking_dependencies": "Refactorizacion de fast_orchestrator.py.",
        "recommended_action": "Integrar scoring_engine.py con la salida de FAST."
    },
    {
        "block": "Investment Score",
        "status": "NOT_READY",
        "evidence": "calculate_investment_score existe en scoring_engine.py pero no se ejecuta en produccion.",
        "missing_requirements": "Integracion con la valoracion DCF y el gap de expectativas de Reverse DCF.",
        "blocking_dependencies": "Conexion DCF determinista.",
        "recommended_action": "Cablear Investment Score a los resultados de GeneralOperatingProfileExecutor."
    },
    {
        "block": "Decision Engine",
        "status": "NOT_READY",
        "evidence": "next_action lo decide el LLM sin matriz formal de decision en codigo.",
        "missing_requirements": "Matriz de decision determinista basada en Company Score, Margin of Safety y Calidad de Datos.",
        "blocking_dependencies": "Company Score e Investment Score integrados.",
        "recommended_action": "Construir DecisionEngine determinista en Python."
    },
    {
        "block": "FAST Agents",
        "status": "READY_WITH_LIMITATIONS",
        "evidence": "Context FAST y Synthesizer FAST funcionan con Groq y fallback a Gemini.",
        "missing_requirements": "Separar analisis cualitativo de la emision de notas numericas.",
        "blocking_dependencies": "Scoring engine integration.",
        "recommended_action": "Eliminar campos numericos libres de SynthesizerFastSchema."
    },
    {
        "block": "DEEP Agents",
        "status": "NOT_STARTED",
        "evidence": "Solo existen archivos .agents/agents/deep_*. No hay codigo ejecutable.",
        "missing_requirements": "Diseno e implementacion de deep_orchestrator.py y sus contratos.",
        "blocking_dependencies": "Pipeline FAST y Valoracion estabilizados.",
        "recommended_action": "Mantener para fase posterior."
    },
    {
        "block": "Ranking",
        "status": "READY_WITH_LIMITATIONS",
        "evidence": "ranking_runner.py genera ranking.json, ranking.csv y ranking.md ordenando por fast_score.",
        "missing_requirements": "Consumo de scores deterministas comparables en vez de notas subjetivas de LLM.",
        "blocking_dependencies": "Integracion de scoring_engine.py.",
        "recommended_action": "Actualizar ranking_runner para ordenar por score determinista."
    },
    {
        "block": "Orquestacion Transversal",
        "status": "NOT_READY",
        "evidence": "Los procesos requieren scripts manuales sucesivos.",
        "missing_requirements": "Pipeline maestro unificado con gestion de estados y checkpoints.",
        "blocking_dependencies": "Estabilizacion de contratos entre fases.",
        "recommended_action": "Construir MasterOrchestrator tras completar la Fase 3B."
    },
    {
        "block": "Validacion Final de Inversion",
        "status": "NOT_READY",
        "evidence": "No existe compuerta automatica final para validar la tesis completa antes de cartera.",
        "missing_requirements": "Criterios de validacion de tesis y consistencia holistica.",
        "blocking_dependencies": "Todos los bloques previos.",
        "recommended_action": "Disenar comite de validacion final."
    }
]

# 8. Ultimos artefactos validos
latest_valid_artifacts = {
    "historical_contract": {
        "run_id": "upstream_run_20260904_identity_verified (y upstream_run_20260904_repx_capex_verified)",
        "location": "investment_os/outputs/historical/",
        "status": "VALID_BASELINE"
    },
    "historical_fcff": {
        "run_id": "run_20260904_phase2c_verified",
        "location": "federales/data/runs/run_20260904_phase2c_verified",
        "report": "historical_fcff_production_summary.json (hash: 8ef86b45...)",
        "status": "VALID_BASELINE"
    },
    "diagnostic_normalization": {
        "run_id": "run_20260904_phase3a_normalization_final",
        "location": "federales/data/runs/run_20260904_phase3a_normalization_final",
        "report": "fcff_normalization_methodology_report.json (hash: 12c87849...)",
        "status": "VALID_DIAGNOSTIC"
    },
    "valuation": {
        "run_id": "val_phase1_controlled_mu_v2 / val_phase1_controlled_001",
        "location": "federales/data/runs/",
        "status": "VALID_BASELINE (PROVISIONAL por WACC manual e ingresos no normalizados)"
    },
    "scoring": {
        "run_id": "fast_run_final_001",
        "location": "federales/data/runs/fast_run_final_001",
        "status": "DIAGNOSTIC_HEURISTIC (Scores generados por LLM; formulas deterministas en scoring_engine.py sin integrar)"
    },
    "ranking": {
        "run_id": "fast_run_final_001",
        "location": "federales/data/runs/fast_run_final_001/ranking",
        "status": "DIAGNOSTIC_ONLY"
    }
}

# 16. Proxima Accion
recommended_next_action = {
    "NEXT_ACTION": "Implementar y autorizar la Fase 3B (Politica Fiscal Normalizada y Reconstruccion de Flujos)",
    "RATIONALE": "La Fase 3A definitiva demostro que excluir ejercicios fiscales por anomalias impositivas (como el valle ciclico FY2023 de MU o la deduccion extraordinaria FY2025 de AVGO) induce sesgo de seleccion severo. Para que los flujos puedan conectarse de forma valida al DCF, se debe aplicar una tasa impositiva corporativa normalizada determinista (e.g. 21% marginal o mediana historica) sobre el EBIT antes de normalizar el FCFF.",
    "REQUIRED_INPUTS": [
        "Contrato HistoricalFinancialSeriesInput de Fase 2A/2B para las entidades evaluadas",
        "Contrato HistoricalFcffSeries de Fase 2C (run_20260904_phase2c_verified)",
        "Diagnostico de huecos y observaciones de Fase 3A (run_20260904_phase3a_normalization_final)",
        "Especificacion formal de la politica fiscal normalizada"
    ],
    "SUCCESS_CRITERIA": [
        "Creacion de contrato auditado NormalizedTaxAssessment con hash determinista",
        "Reconstruccion explicita y auditable del FCFF de ejercicios excluidos por politica impositiva",
        "Resolucion del sesgo de seleccion en MU sin excluir el valle del ciclo",
        "Aprobacion formal del informe de normalizacion antes de conectar flujos al DCF"
    ]
}

base_data["architecture_inventory"] = architecture_inventory
base_data["boundary_breaches"] = boundary_breaches
base_data["versioned_contracts"] = versioned_contracts
base_data["valuation_engine_audit"] = valuation_engine_audit
base_data["agent_audit"] = agent_audit
base_data["readiness_evaluation"] = readiness_evaluation
base_data["documentation_vs_reality"] = doc_discrepancies
base_data["latest_valid_artifacts"] = latest_valid_artifacts
base_data["recommended_next_action"] = recommended_next_action

with open(OUT_JSON, "w", encoding="utf-8") as f:
    json.dump(base_data, f, indent=2)

print(f"JSON enriquecido guardado en: {OUT_JSON}")

# Generate comprehensive markdown report
md_lines = []
md_lines.append("# Auditoría Global del Proyecto: investment_os y federales")
md_lines.append("")
md_lines.append(f"- **Fecha y Hora de Auditoría**: `{base_data['audit_meta']['timestamp']}`")
md_lines.append(f"- **Directorio de Ejecución Verificado**: `{base_data['audit_meta']['execution_cwd']}`")
md_lines.append(f"- **Intérprete Python**: `{base_data['audit_meta']['python_executable']}` ({base_data['audit_meta']['python_version']})")
md_lines.append(f"- **Artefacto JSON Canónico**: [`global_project_audit_{ts}.json`](file:///{OUT_JSON.replace(chr(92), '/')})")
md_lines.append("")
md_lines.append("---")
md_lines.append("")
md_lines.append("## 1. Resumen Ejecutivo y Comprobación de Directorios Autorizados")
md_lines.append("")
md_lines.append("Se ha realizado una detención completa del desarrollo funcional para auditar exhaustivamente ambos repositorios (`investment_os` y `federales`).")
md_lines.append("")
md_lines.append("### Comprobación de Entorno y Directorios Autorizados:")
md_lines.append("- **Repositorios Oficiales Autorizados**:")
md_lines.append("  1. `C:\\Users\\angel\\Desktop\\merkel\\investment_os`")
md_lines.append("  2. `C:\\Users\\angel\\Desktop\\merkel\\federales`")
md_lines.append("- **Directorios Prohibidos para Ejecución y Escritura**:")
md_lines.append("  - `C:\\Users\\angel\\Desktop\\TIA` (Detectado como espacio de trabajo inicial residual; sólo inspección de lectura realizada).")
md_lines.append("  - `C:\\Users\\angel\\Desktop` (Directorio raíz de usuario; sólo inspección de lectura de accesos directos y caches).")
md_lines.append(f"- **Comprobación de Directorio Pre-Ejecución**: `execution_status = VERIFIED_AUTHORIZED_DIRECTORY` (CWD resuelto en `{base_data['audit_meta']['execution_cwd']}`).")
md_lines.append("")
md_lines.append("---")
md_lines.append("")
md_lines.append("## 2. Investigación de Residuos Externos (Desktop y TIA)")
md_lines.append("")
md_lines.append("Se inventariaron sin modificar todos los elementos encontrados fuera de los dos repositorios autorizados:")
md_lines.append("")
md_lines.append("| Ruta Absoluta | Tipo | Tamaño | Creación | Modificación | Origen Probable | Referenciado por Repositorio | Seguro Eliminar | Clasificación | Motivo de Eliminación / Retención |")
md_lines.append("| :--- | :---: | :---: | :---: | :---: | :--- | :---: | :---: | :---: | :--- |")

for r in base_data["residues"]:
    safe_str = "SÍ" if r["safe_to_delete"] else "NO"
    ref_str = "SÍ" if r["referenced_by_repository"] else "NO"
    path_short = r["absolute_path"].replace("C:\\Users\\angel\\Desktop\\", "...\\")
    md_lines.append(f"| `{path_short}` | `{r['type']}` | {r['size_bytes']} B | {r['created_at'][:19]} | {r['modified_at'][:19]} | {r['probable_origin'][:30]}... | {ref_str} | {safe_str} | `{r['classification']}` | {r['deletion_reason']} |")

md_lines.append("")
md_lines.append("> [!IMPORTANT]")
md_lines.append("> **Regla de Auditoría Cumplida**: Ningún residuo ha sido eliminado durante esta auditoría. Se documenta su estatus para acción posterior del usuario.")
md_lines.append("")
md_lines.append("---")
md_lines.append("")
md_lines.append("## 3. Estado de los Repositorios Git")
md_lines.append("")

for repo_name, repo_info in base_data["git_repositories"].items():
    md_lines.append(f"### Repositorio: `{repo_name}`")
    md_lines.append(f"- **Ruta Absoluta**: `{repo_info['absolute_path']}`")
    md_lines.append(f"- **Rama Actual**: `{repo_info['current_branch']}`")
    md_lines.append(f"- **HEAD Commit**: `{repo_info['HEAD_commit']}`")
    md_lines.append(f"- **Estado Git**: `{repo_info['git_status']}`")
    md_lines.append(f"- **Comando de Test**: `{repo_info['test_command']}`")
    md_lines.append("")
    md_lines.append("#### Cambios Seguidos (Tracked Modifications):")
    if repo_info["tracked_changes"]:
        for c in repo_info["tracked_changes"]:
            md_lines.append(f"- `[{c['status_code']}]` `{c['path']}` (`{c['category']}`)")
    else:
        md_lines.append("- *Ningún archivo modificado con seguimiento.*")
    md_lines.append("")
    md_lines.append("#### Archivos No Seguidos (Untracked Files):")
    if repo_info["untracked_files"]:
        for u in repo_info["untracked_files"]:
            md_lines.append(f"- `[{u['status_code']}]` `{u['path']}` (`{u['category']}`)")
    else:
        md_lines.append("- *Ningún archivo sin seguimiento.*")
    md_lines.append("")
    md_lines.append("#### Archivos Ignorados Relevantes (`.gitignore`):")
    for ign in repo_info["ignored_files_relevant_to_audit"]:
        md_lines.append(f"- `{ign}`")
    md_lines.append("")

md_lines.append("---")
md_lines.append("")
md_lines.append("## 4. Inventario de Arquitectura Real")
md_lines.append("")
md_lines.append("Clasificación estricta de componentes basada exclusivamente en código y tests existentes:")
md_lines.append("")

for repo_name, comps in base_data["architecture_inventory"].items():
    md_lines.append(f"### Componentes en `{repo_name}`")
    md_lines.append("")
    md_lines.append("| Componente | Archivo Fuente | Archivo de Test | Estado de Implementación | Notas de Auditoría |")
    md_lines.append("| :--- | :--- | :--- | :---: | :--- |")
    for c in comps:
        md_lines.append(f"| **{c['component']}** | [`{c['file']}`](file:///C:/Users/angel/Desktop/merkel/{repo_name}/{c['file']}) | `{c['test_file']}` | `{c['classification']}` | {c['notes']} |")
    md_lines.append("")

md_lines.append("---")
md_lines.append("")
md_lines.append("## 5. Contratos y Fronteras (Duplicaciones Detectadas)")
md_lines.append("")
md_lines.append("Se identificaron las siguientes violaciones de frontera de propiedad intelectual y arquitectura:")
md_lines.append("")
md_lines.append("| Componente | Repositorio Actual | Propietario Correcto | Lógica Duplicada | Riesgo | Acción Requerida |")
md_lines.append("| :--- | :--- | :--- | :--- | :--- | :--- |")

for b in base_data["boundary_breaches"]:
    md_lines.append(f"| **{b['component']}** | `{b['current_repository']}` | `{b['correct_owner']}` | {b['duplicated_logic']} | {b['risk']} | {b['required_action']} |")

md_lines.append("")
md_lines.append("---")
md_lines.append("")
md_lines.append("## 6. Inventario de Contratos Versionados")
md_lines.append("")
md_lines.append("| Nombre de Contrato | Repositorio Propietario | Versión | Productor | Consumidor | Modelo Runtime | Tests | Estado Actual |")
md_lines.append("| :--- | :---: | :---: | :--- | :--- | :--- | :--- | :---: |")

for vc in base_data["versioned_contracts"]:
    md_lines.append(f"| **{vc['contract_name']}** | `{vc['owner_repository']}` | `{vc['version']}` | `{vc['producer']}` | `{vc['consumer']}` | `{vc['runtime_model_path']}` | `{vc['tests']}` | `{vc['current_status']}` |")

md_lines.append("")
md_lines.append("### Anomalías e Inconsistencias Contractuales Detectadas:")
md_lines.append("1. **Aliases Legacy**: `federales/src/engine/contracts/historical.py` mantiene alias obsoletos (`HistoricalFinancialSeriesContract = HistoricalFinancialSeriesInput`, `HistoricalAnnualPeriod = HistoricalYearInput`).")
md_lines.append("2. **Uso de `Dict[str, Any]` sin tipar**: `ValuationInput.raw_fundamental_data` y `GeneralOperatingValuationData.metadata` permiten diccionarios arbitrarios sin validación Pydantic.")
md_lines.append("3. **Contratos Desconectados**: `src/synthesizer/scoring_engine.py` no está conectado a los esquemas Pydantic de salida de FAST (`SynthesizerFastSchema`).")
md_lines.append("4. **Esquemas No Probados**: `deep_context_thesis_schema.json` y `synthesizer_deep_schema.json` en `config/schemas/` carecen de modelos Pydantic y tests unitarios.")
md_lines.append("")
md_lines.append("---")
md_lines.append("")
md_lines.append("## 7. Linaje de Extremo a Extremo (MSFT y MCFT)")
md_lines.append("")

for ticker, lin in base_data["lineage_audit"].items():
    md_lines.append(f"### Linaje: **{ticker}** — {lin['legal_name']} (CIK: `{lin['cik']}`)")
    md_lines.append(f"- **Estado Global**: `{lin['overall_status']}`")
    md_lines.append("")
    md_lines.append("| Paso | Transición | Productor | Consumidor | Estado | Evidencia de Trazabilidad |")
    md_lines.append("| :---: | :--- | :--- | :--- | :---: | :--- |")
    for st in lin["transitions"]:
        md_lines.append(f"| {st['step']} | **{st['transition']}** | `{st['producer']}` | `{st['consumer']}` | `{st['status']}` | {st['evidence']} |")
    md_lines.append("")

md_lines.append("---")
md_lines.append("")
md_lines.append("## 8. Inventario de Runs y Últimos Artefactos Válidos")
md_lines.append("")
md_lines.append("### Últimos Artefactos Válidos por Dominio:")
for dom, art in base_data["latest_valid_artifacts"].items():
    md_lines.append(f"- **{dom.upper()}**: `{art['run_id']}` (Ubicación: `{art['location']}`) — Estado: `{art['status']}`")
md_lines.append("")
md_lines.append("### Inventario Completo de Runs en `federales/data/runs/`:")
md_lines.append("")
md_lines.append("| Run ID | Fase | Estado de Auditoría | Revocado | Superseded | Apto como Input | Creación |")
md_lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: |")

for r in base_data["runs_inventory"]:
    rev_str = "SÍ" if r["revoked"] else "NO"
    sup_str = "SÍ" if r["superseded"] else "NO"
    use_str = "SÍ" if r["usable_as_input"] else "NO"
    md_lines.append(f"| `{r['run_id']}` | `{r['phase']}` | `{r['status']}` | {rev_str} | {sup_str} | {use_str} | {r['created_at'][:19]} |")

md_lines.append("")
md_lines.append("---")
md_lines.append("")
md_lines.append("## 9. Auditoría del Motor de Valoración")
md_lines.append("")
md_lines.append("### Identidad del Flujo de Caja:")
ve = base_data["valuation_engine_audit"]
md_lines.append(f"- **Representación de `fcf_ttm`**: {ve['flow_identity']['fcf_ttm_representation']}")
md_lines.append(f"- **Bases Admitidas por DCF**: `{', '.join(ve['flow_identity']['supported_dcf_bases'])}`")
md_lines.append(f"- **Tipado del Flujo**: {ve['flow_identity']['flow_typing']}")
md_lines.append(f"- **Protección Semántica Contra Flujo Apalancado**: {ve['flow_identity']['levered_discount_protection']}")
md_lines.append(f"- **Riesgo en Helper Legacy**: {ve['flow_identity']['legacy_helper_risk']}")
md_lines.append("")
md_lines.append("### Arquitectura del DCF (`general_operating.py`):")
dcf = ve["dcf_architecture"]
md_lines.append(f"- **Modelo**: {dcf['model_type']}")
md_lines.append(f"- **Tasa de Descuento**: {dcf['discount_rate']}")
md_lines.append(f"- **Enterprise Value**: {dcf['enterprise_value']}")
md_lines.append(f"- **Tratamiento de Deuda Neta**: {dcf['net_debt_treatment']}")
md_lines.append(f"- **Tratamiento de Acciones y Dilución**: {dcf['shares_treatment']}")
md_lines.append(f"- **Valor Terminal**: {dcf['terminal_value_formula']}")
md_lines.append(f"- **Convención Temporal**: {dcf['timing_convention']}")
md_lines.append(f"- **Sensibilidades y Reverse DCF**: {dcf['sensitivities']}")
md_lines.append("")
md_lines.append("### Normalización y WACC:")
md_lines.append(f"- **Métodos Diagnósticos**: `{', '.join(ve['normalization_status']['diagnostic_methods'])}`")
md_lines.append(f"- **Métodos Conectados a DCF**: `{ve['normalization_status']['productive_methods_connected_to_dcf']}`")
md_lines.append(f"- **Bloqueos Declarados**: `{', '.join(ve['normalization_status']['blocking_reasons'])}`")
md_lines.append(f"- **WACC y Capacidad para Alcanzar `VALIDATED`**: {ve['wacc_audit']['ability_to_reach_validated']}")
md_lines.append("")
md_lines.append("---")
md_lines.append("")
md_lines.append("## 10. Auditoría de Agentes")
md_lines.append("")
md_lines.append("| Agente | Modo | Contrato Entrada | Contrato Salida | Campos Deterministas | Campos Cualitativos | Estado Operativo |")
md_lines.append("| :--- | :---: | :--- | :--- | :--- | :--- | :---: |")

for ag in base_data["agent_audit"]["agents"]:
    det = ", ".join(ag["deterministic_fields"]) if ag["deterministic_fields"] else "Ninguno"
    md_lines.append(f"| **{ag['agent_name']}** | `{ag['mode']}` | `{ag['input_contract']}` | `{ag['output_contract']}` | `{det}` | `{len(ag['qualitative_fields'])} campos` | `{ag['operational_status']}` |")

md_lines.append("")
md_lines.append("### Comprobaciones Críticas sobre los Agentes:")
for k, v in base_data["agent_audit"]["critical_agent_checks"].items():
    md_lines.append(f"- **{k}**: {v}")
md_lines.append("")
md_lines.append("---")
md_lines.append("")
md_lines.append("## 11. Batería de Tests y Métricas de Ejecución")
md_lines.append("")
md_lines.append("Se ejecutó la suite completa de pruebas en ambos repositorios bajo su entorno oficial de Python 3.14:")
md_lines.append("")
md_lines.append("| Repositorio | Comando Ejecutado | Tests Colectados | Pasados | Fallidos | Errores | Warnings | Duración | Código Salida |")
md_lines.append("| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")

for rep, t in base_data["test_execution"].items():
    md_lines.append(f"| **{rep}** | `{t['command']}` | {t['tests_collected']} | **{t['passed']}** | {t['failed']} | {t['errors']} | {t['warnings']} | {t['duration_seconds']}s | `{t['exit_code']}` |")

md_lines.append("")
md_lines.append("> [!NOTE]")
md_lines.append("> 100% de tests pasando en ambos repositorios (87/87 en `investment_os`, 263/263 en `federales`). Ningún test fue modificado para superar la auditoría.")
md_lines.append("")
md_lines.append("---")
md_lines.append("")
md_lines.append("## 12. Diferencias entre Documentación y Realidad")
md_lines.append("")
md_lines.append("| Afirmación Documentada | Clasificación de Realidad | Evidencia Observada en Código / Artefactos |")
md_lines.append("| :--- | :---: | :--- |")

for d in base_data["documentation_vs_reality"]:
    md_lines.append(f"| **{d['claim']}** | `{d['classification']}` | {d['evidence']} |")

md_lines.append("")
md_lines.append("---")
md_lines.append("")
md_lines.append("## 13. Evaluación de Preparación por Bloque (15 Bloques)")
md_lines.append("")
md_lines.append("| Bloque Funcional | Estado | Evidencia | Requisitos Faltantes | Dependencias Bloqueantes | Acción Recomendada |")
md_lines.append("| :--- | :---: | :--- | :--- | :--- | :--- |")

for b in base_data["readiness_evaluation"]:
    md_lines.append(f"| **{b['block']}** | `{b['status']}` | {b['evidence']} | {b['missing_requirements']} | {b['blocking_dependencies']} | {b['recommended_action']} |")

md_lines.append("")
md_lines.append("---")
md_lines.append("")
md_lines.append("## 14. Riesgos, Deuda Técnica y Bloqueos")
md_lines.append("")
md_lines.append("1. **Riesgo de Sesgo de Selección en Normalización**: Normalizar sin reconstruir ejercicios excluidos exclusivamente por impuestos (MU, AVGO, REPX) distorsiona la media/mediana histórica.")
md_lines.append("2. **Fuga Heurística en Scoring de Agentes**: `Synthesizer FAST` emite notas cuantitativas libres en vez de consumir el motor determinista de Python (`scoring_engine.py`).")
md_lines.append("3. **Ausencia de WACC Determinista**: Al no existir un cálculo de WACC verificado de mercado, el motor de DCF queda permanentemente confinado al estado `PROVISIONAL`.")
md_lines.append("4. **Código Muerto en Federales**: El archivo `sec_history_extractor.py` duplica la extracción SEC de `investment_os` y debe eliminarse.")
md_lines.append("5. **Fragmentación Operativa**: La ejecución depende de scripts dispersos sin un orquestador maestro transversal.")
md_lines.append("")
md_lines.append("---")
md_lines.append("")
md_lines.append("## 15. Hoja de Ruta Restante")
md_lines.append("")
md_lines.append("1. **Fase 3B (Prioridad 1)**: Política fiscal normalizada determinista y reconstrucción auditable de huecos fiscales.")
md_lines.append("2. **Fase 4A**: Conexión formal y autorizada de candidatos normalizados al perfil de valoración `GeneralOperatingProfileExecutor`.")
md_lines.append("3. **Fase 4B**: Módulo determinista de cálculo de WACC de mercado para desbloquear el estado `VALIDATED`.")
md_lines.append("4. **Fase 5A**: Integración obligatoria de `scoring_engine.py` en `fast_orchestrator.py` y saneamiento de `validator_runner.py`.")
md_lines.append("5. **Fase 5B**: Orquestador maestro integral y comisiones de validación.")
md_lines.append("")
md_lines.append("---")
md_lines.append("")
md_lines.append("## 16. Próxima Acción Recomendada")
md_lines.append("")
nxt = base_data["recommended_next_action"]
md_lines.append(f"### `NEXT_ACTION`: **{nxt['NEXT_ACTION']}**")
md_lines.append(f"- **RATIONALE**: {nxt['RATIONALE']}")
md_lines.append("- **REQUIRED_INPUTS**:")
for req in nxt["REQUIRED_INPUTS"]:
    md_lines.append(f"  - {req}")
md_lines.append("- **SUCCESS_CRITERIA**:")
for sc in nxt["SUCCESS_CRITERIA"]:
    md_lines.append(f"  - {sc}")
md_lines.append("")
md_lines.append("> [!WARNING]")
md_lines.append("> **Regla de Auditoría Cumplida**: `NEXT_ACTION` NO ha sido ejecutada. Se somete formalmente a revisión y decisión del usuario.")

with open(OUT_MD, "w", encoding="utf-8") as f:
    f.write("\n".join(md_lines))

print(f"Reporte Markdown generado en: {OUT_MD}")


