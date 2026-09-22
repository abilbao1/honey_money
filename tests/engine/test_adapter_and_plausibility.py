import os
import math
import copy
import json
import hashlib
import pytest

from src.engine.contracts.enums import (
    ValuationProfileEnum,
    ValuationStatusEnum,
    ConsensusStatusEnum,
    RequestedFcfBasisEnum,
    ReverseDcfStatusEnum,
    IssueSeverityEnum,
    GrowthMethodEnum,
)
from src.engine.contracts.lineage import FilterLineage, EngineLineage
from src.engine.contracts.valuation_inputs import (
    PriceReference,
    WaccParameters,
    MarketConsensusData,
    GrowthHypothesis,
    GeneralOperatingValuationData,
    ValuationInput,
)
from src.engine.bundle.loader import load_strategy_bundle
from src.engine.valuation_engine import ValuationEngine
from src.engine.consistency_engine import ConsistencyEngine
from src.engine.adapters.upstream_adapter import UpstreamValuationAdapter

@pytest.fixture
def sample_bundle():
    bundle_dir = os.path.join(os.path.dirname(__file__), "../../config/strategies/mid_large")
    return load_strategy_bundle(bundle_dir)

# -----------------------------------------------------------------------------
# 1. Consenso Y1 no se extrapola automáticamente durante diez años
# -----------------------------------------------------------------------------
def test_1_consensus_y1_not_extrapolated_for_ten_years(sample_bundle):
    # Simular empresa donde consenso Y1 es 85.8% (como MU) o 167%
    row = {
        "ticker": "MU_TEST",
        "current_price": 958.16,
        "market_cap_internal": 1081762609680.0,
        "yf_shares": 1129393151.0,
        "revenue_ttm": 90274000000.0,
        "fcf_ttm": 26172000000.0,
        "ebitda_ttm": 68182000000.0,
        "net_debt": -19273000000.0,
        "consensus_revenue_growth_next_year": 0.8582,
        "is_valid_for_analysis": True,
    }
    
    # Adapter sin hipótesis de crecimiento explícita y bundle sin regla
    bundle_no_hyp = copy.deepcopy(sample_bundle)
    if "explicit_growth_hypothesis" in bundle_no_hyp.valuation_rules:
        del bundle_no_hyp.valuation_rules["explicit_growth_hypothesis"]
        
    adapter = UpstreamValuationAdapter()
    val_input, issues = adapter.adapt(row, bundle_no_hyp, run_id="run_test_1")
    
    # Debe requerir hipótesis explícita y no usar automáticamente el 85.8%
    assert val_input.profile_data.growth_hypothesis is None
    engine = ValuationEngine(bundle_no_hyp)
    res, audit = engine.run(val_input)
    assert res.status == ValuationStatusEnum.INSUFFICIENT_DATA
    assert res.dcf is None

# -----------------------------------------------------------------------------
# 2. Revenue growth no se usa automáticamente como FCF growth
# -----------------------------------------------------------------------------
def test_2_revenue_growth_not_automatically_used_as_fcf_growth(sample_bundle):
    row = {
        "ticker": "REV_TEST",
        "current_price": 100.0,
        "market_cap_internal": 10000.0,
        "yf_shares": 100.0,
        "revenue_cagr_3y": 0.70, # 70% revenue growth
        "revenue_ttm": 5000.0,
        "fcf_ttm": 500.0,
        "net_debt": 0.0,
        "is_valid_for_analysis": True,
    }
    bundle = copy.deepcopy(sample_bundle)
    if "explicit_growth_hypothesis" in bundle.valuation_rules:
        del bundle.valuation_rules["explicit_growth_hypothesis"]
        
    adapter = UpstreamValuationAdapter()
    val_input, issues = adapter.adapt(row, bundle, run_id="run_test_2")
    
    # El 70% de revenue_cagr_3y no debe convertirse en hipótesis de FCF growth
    assert val_input.profile_data.growth_hypothesis is None

# -----------------------------------------------------------------------------
# 3. Datos de consenso en escalas incompatibles quedan bloqueados
# -----------------------------------------------------------------------------
def test_3_incompatible_consensus_scales_blocked(sample_bundle):
    row = {
        "ticker": "CONS_TEST",
        "current_price": 100.0,
        "market_cap_internal": 10000.0,
        "yf_shares": 100.0,
        "revenue_ttm": 5000.0,
        "fcf_ttm": 500.0,
        "net_debt": 0.0,
        "quantitative_baseline": json.dumps({
            "consensus_estimates": {
                "rev_0y": {"value": 5000.0},
                "rev_1y": {"value": -200.0}, # Negativo o incompatible
            }
        }),
    }
    adapter = UpstreamValuationAdapter()
    val_input, issues = adapter.adapt(row, sample_bundle, run_id="run_test_3")
    
    assert val_input.market_consensus.consensus_status == ConsensusStatusEnum.INVALID_OR_INCOMPARABLE
    issue_ids = [i.issue_id for i in issues]
    assert "ADAPTER_CONSENSUS_INCOMPARABLE" in issue_ids

# -----------------------------------------------------------------------------
# 4. Falta de WACC no introduce 8,5% por defecto
# -----------------------------------------------------------------------------
def test_4_missing_wacc_does_not_default_to_8_5_pct(sample_bundle):
    row = {
        "ticker": "NO_WACC",
        "current_price": 100.0,
        "market_cap_internal": 10000.0,
        "yf_shares": 100.0,
        "revenue_ttm": 5000.0,
        "fcf_ttm": 500.0,
        "net_debt": 0.0,
    }
    adapter = UpstreamValuationAdapter()
    val_input, issues = adapter.adapt(row, sample_bundle, run_id="run_test_4")
    
    assert val_input.wacc_parameters is None
    engine = ValuationEngine(sample_bundle)
    res, audit = engine.run(val_input)
    assert res.status == ValuationStatusEnum.INSUFFICIENT_DATA
    issue_ids = [i.issue_id for i in res.issues]
    assert "ERR_MISSING_WACC_PARAMETERS" in issue_ids

# -----------------------------------------------------------------------------
# 5. Falta de net debt no introduce cero
# -----------------------------------------------------------------------------
def test_5_missing_net_debt_does_not_default_to_zero(sample_bundle):
    row = {
        "ticker": "NO_NET_DEBT",
        "current_price": 100.0,
        "market_cap_internal": 10000.0,
        "yf_shares": 100.0,
        "revenue_ttm": 5000.0,
        "fcf_ttm": 500.0,
        "net_debt": None, # Ausente
    }
    adapter = UpstreamValuationAdapter()
    val_input, issues = adapter.adapt(row, sample_bundle, run_id="run_test_5")
    
    assert val_input.profile_data.net_debt is None
    issue_ids = [i.issue_id for i in issues]
    assert "ADAPTER_NET_DEBT_MISSING" in issue_ids
    
    engine = ValuationEngine(sample_bundle)
    res, audit = engine.run(val_input)
    assert res.status == ValuationStatusEnum.INSUFFICIENT_DATA
    res_issue_ids = [i.issue_id for i in res.issues]
    assert "ERR_MISSING_NET_DEBT" in res_issue_ids

# -----------------------------------------------------------------------------
# 6. Falta de acciones no deriva market cap / price sin autorización
# -----------------------------------------------------------------------------
def test_6_missing_shares_does_not_derive_mcap_divided_by_price(sample_bundle):
    row = {
        "ticker": "NO_SHARES",
        "current_price": 50.0,
        "market_cap_internal": 5000.0,
        "yf_shares": None, # Ausente
        "revenue_ttm": 5000.0,
        "fcf_ttm": 500.0,
        "net_debt": 0.0,
    }
    adapter = UpstreamValuationAdapter()
    val_input, issues = adapter.adapt(row, sample_bundle, run_id="run_test_6")
    
    assert val_input.profile_data.shares_diluted_ttm is None
    issue_ids = [i.issue_id for i in issues]
    assert "ADAPTER_SHARES_MISSING" in issue_ids

# -----------------------------------------------------------------------------
# 7. Market cap inconsistente con price × shares bloquea valoración
# -----------------------------------------------------------------------------
def test_7_market_cap_inconsistent_with_price_times_shares_blocks_valuation(sample_bundle):
    row = {
        "ticker": "MCAP_MISMATCH",
        "current_price": 100.0,
        "yf_shares": 100.0, # price * shares = 10,000
        "market_cap_internal": 20000.0, # 100% de diferencia!
        "revenue_ttm": 5000.0,
        "fcf_ttm": 500.0,
        "net_debt": 0.0,
    }
    wacc_params = WaccParameters(
        wacc=0.085,
        cost_of_equity=0.095,
        risk_free_rate=0.02,
        source="TEST",
        timestamp="2026-09-04",
        methodology="CAPM",
    )
    adapter = UpstreamValuationAdapter()
    test_gh = GrowthHypothesis(
        stage1_rate=0.10,
        stage1_years=3,
        convergence_years=4,
        growth_source="TEST_FIXTURE",
        growth_method="MULTI_STAGE_CONVERGENCE",
    )
    val_input, issues = adapter.adapt(
        row,
        sample_bundle,
        run_id="run_test_7",
        wacc_override=wacc_params,
        growth_hypothesis_override=test_gh,
    )
    
    rec = val_input.profile_data.market_cap_reconciliation
    assert rec is not None
    assert rec.is_reconciled is False
    assert rec.discrepancy_rel == 0.50
    
    engine = ValuationEngine(sample_bundle)
    res, audit = engine.run(val_input)
    assert res.status == ValuationStatusEnum.INVALID
    assert audit.has_blocking is True
    issue_ids = [i.issue_id for i in audit.issues]
    assert "ERR_MARKET_CAP_RECONCILIATION_FAILED" in issue_ids

# -----------------------------------------------------------------------------
# 8. Hipótesis de crecimiento ausente produce INSUFFICIENT_DATA
# -----------------------------------------------------------------------------
def test_8_missing_growth_hypothesis_produces_insufficient_data(sample_bundle):
    bundle = copy.deepcopy(sample_bundle)
    if "explicit_growth_hypothesis" in bundle.valuation_rules:
        del bundle.valuation_rules["explicit_growth_hypothesis"]
        
    row = {
        "ticker": "NO_GROWTH",
        "current_price": 100.0,
        "market_cap_internal": 10000.0,
        "yf_shares": 100.0,
        "revenue_ttm": 5000.0,
        "fcf_ttm": 500.0,
        "net_debt": 0.0,
    }
    wacc_params = WaccParameters(
        wacc=0.085,
        cost_of_equity=0.095,
        risk_free_rate=0.02,
        source="TEST",
        timestamp="2026-09-04",
        methodology="CAPM",
    )
    adapter = UpstreamValuationAdapter()
    val_input, issues = adapter.adapt(row, bundle, run_id="run_test_8", wacc_override=wacc_params)
    
    engine = ValuationEngine(bundle)
    res, audit = engine.run(val_input)
    assert res.status == ValuationStatusEnum.INSUFFICIENT_DATA
    assert res.dcf is None
    issue_ids = [i.issue_id for i in res.issues]
    assert "ERR_MISSING_EXPLICIT_GROWTH_HYPOTHESIS" in issue_ids

# -----------------------------------------------------------------------------
# 9. Trayectoria por etapas converge correctamente a crecimiento terminal
# -----------------------------------------------------------------------------
def test_9_multi_stage_trajectory_converges_to_terminal_growth():
    from src.engine.profiles.general_operating import GeneralOperatingProfileExecutor
    
    hyp = GrowthHypothesis(
        growth_source="TEST_STAGE",
        growth_method="MULTI_STAGE_CONVERGENCE",
        growth_horizon_years=10,
        stage1_rate=0.20,
        stage1_years=3,
        convergence_years=4,
        terminal_growth_rate=0.025,
        annual_projected_rates=[],
        rationale="Test convergence trajectory",
    )
    executor = GeneralOperatingProfileExecutor()
    rates, source, method = executor._resolve_growth_trajectory(hyp, 10, terminal_growth=0.025)
    
    assert len(rates) == 10
    # Años 1..3: Etapa 1 constante a 20%
    assert rates[0] == 0.20
    assert rates[1] == 0.20
    assert rates[2] == 0.20
    # Años 4..7: Convergencia decreciente
    assert rates[3] < rates[2]
    assert rates[4] < rates[3]
    assert rates[5] < rates[4]
    assert rates[6] < rates[5]
    # Años 8..10: Terminal growth a 2.5%
    assert math.isclose(rates[7], 0.025, abs_tol=1e-4)
    assert math.isclose(rates[8], 0.025, abs_tol=1e-4)
    assert math.isclose(rates[9], 0.025, abs_tol=1e-4)

# -----------------------------------------------------------------------------
# 10. DCF inválido y Reverse DCF válido producen resultado global no VALID
# -----------------------------------------------------------------------------
def test_10_invalid_dcf_with_valid_reverse_dcf_yields_not_valid(sample_bundle):
    # Crear input donde DCF viola spread WACC - g (BLOCKING), pero Reverse DCF sí converge
    row = {
        "ticker": "INVALID_DCF",
        "current_price": 100.0,
        "market_cap_internal": 10000.0,
        "yf_shares": 100.0,
        "revenue_ttm": 5000.0,
        "fcf_ttm": 500.0,
        "net_debt": 0.0,
    }
    # WACC = 0.024, Terminal Growth = 0.025 -> Spread negativo (-0.001 < 0.015)
    wacc_params = WaccParameters(
        wacc=0.03,
        cost_of_equity=0.04,
        risk_free_rate=0.025,
        source="TEST",
        timestamp="2026-09-04",
        methodology="CAPM",
    )
    # Spread = 0.03 - 0.025 = 0.005 < 0.015 min_spread
    adapter = UpstreamValuationAdapter()
    test_gh = GrowthHypothesis(
        stage1_rate=0.10,
        stage1_years=3,
        convergence_years=4,
        growth_source="TEST_FIXTURE",
        growth_method="MULTI_STAGE_CONVERGENCE",
    )
    val_input, issues = adapter.adapt(
        row,
        sample_bundle,
        run_id="run_test_10",
        wacc_override=wacc_params,
        growth_hypothesis_override=test_gh,
    )
    
    engine = ValuationEngine(sample_bundle)
    res, audit = engine.run(val_input)
    
    # DCF tiene incidencia BLOCKING de spread
    assert audit.has_blocking is True
    # El estado global DEBE ser INVALID, NUNCA VALID ni PARTIAL
    assert res.status == ValuationStatusEnum.INVALID

# -----------------------------------------------------------------------------
# 11. Target price económicamente extremo genera incidencia
# -----------------------------------------------------------------------------
def test_11_economically_extreme_target_price_generates_plausibility_issue(sample_bundle):
    row = {
        "ticker": "EXTREME_TARGET",
        "current_price": 10.0, # Precio de 10 USD
        "market_cap_internal": 1000.0,
        "yf_shares": 100.0,
        "revenue_ttm": 10000.0,
        "fcf_ttm": 5000.0, # FCF enorme respecto al precio
        "net_debt": 0.0,
    }
    # Con FCF 5000 y 100 acciones, el target price superará los 800 USD (>80x el precio de 10 USD)
    wacc_params = WaccParameters(
        wacc=0.085,
        cost_of_equity=0.095,
        risk_free_rate=0.02,
        source="TEST",
        timestamp="2026-09-04",
        methodology="CAPM",
    )
    adapter = UpstreamValuationAdapter()
    test_gh = GrowthHypothesis(
        stage1_rate=0.10,
        stage1_years=3,
        convergence_years=4,
        growth_source="TEST_FIXTURE",
        growth_method="MULTI_STAGE_CONVERGENCE",
    )
    val_input, issues = adapter.adapt(
        row,
        sample_bundle,
        run_id="run_test_11",
        wacc_override=wacc_params,
        growth_hypothesis_override=test_gh,
    )
    
    engine = ValuationEngine(sample_bundle)
    res, audit = engine.run(val_input)
    
    assert audit.has_blocking is True
    assert res.status == ValuationStatusEnum.INVALID
    issue_ids = [i.issue_id for i in audit.issues]
    assert "PLAUS_01_EXTREME_TARGET_PRICE" in issue_ids

# -----------------------------------------------------------------------------
# 12. La prueba real no utiliza hashes, IDs ni parámetros mock
# -----------------------------------------------------------------------------
def test_12_real_execution_uses_real_hashes_and_no_mocks(sample_bundle):
    parquet_path = r"C:\Users\angel\Desktop\merkel\investment_os\outputs\candidates_enriched_mid-large.parquet"
    if not os.path.exists(parquet_path):
        pytest.skip("Parquet de prueba real no disponible en esta ruta.")
        
    import pandas as pd
    df = pd.read_parquet(parquet_path)
    if "MU" not in df["ticker"].values:
        pytest.skip("MU no forma parte de la selección canónica en candidates_enriched_mid-large.parquet")
    row = df[df["ticker"] == "MU"].iloc[0]
    
    adapter = UpstreamValuationAdapter()
    val_input, issues = adapter.adapt(
        row=row,
        bundle=sample_bundle,
        run_id="audit_real_mu_test",
        filter_parquet_path=parquet_path,
    )
    
    # Verificar que el hash de lineage es el sha256 real del archivo
    with open(parquet_path, "rb") as f:
        real_sha256 = hashlib.sha256(f.read()).hexdigest()
        
    assert val_input.filter_lineage.filter_strategy_hash == real_sha256
    assert "mock" not in val_input.filter_lineage.filter_strategy_hash.lower()
    assert "mock" not in val_input.engine_lineage.strategy_definition_hash.lower()
    assert "mock" not in val_input.engine_lineage.valuation_rules_hash.lower()
    assert "mock" not in val_input.engine_lineage.executable_bundle_hash.lower()
    # Verificar que WACC no se inventó como 8.5%
    assert val_input.wacc_parameters is None
    # Verificar que net debt no se inventó como cero (-19.273B en MU)
    assert val_input.profile_data.net_debt == -19273000000.0
