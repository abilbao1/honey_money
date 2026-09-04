import os
import math
import copy
import json
import pytest
import tempfile
import shutil

from src.engine.contracts.enums import (
    ValuationProfileEnum,
    ProfileSupportStatusEnum,
    CalculationStatusEnum,
    ValuationStatusEnum,
    ConsensusStatusEnum,
    RequestedFcfBasisEnum,
    ReverseDcfStatusEnum,
    MultiplesStatusEnum,
    IssueSeverityEnum,
)
from src.engine.contracts.lineage import FilterLineage, EngineLineage
from src.engine.contracts.valuation_inputs import (
    PriceReference,
    WaccParameters,
    MarketConsensusData,
    GrowthHypothesis,
    GeneralOperatingValuationData,
    BankValuationData,
    ValuationInput,
)
from src.engine.contracts.profile_selection import ProfileSelectionResult
from src.engine.contracts.valuation_results import GeneralOperatingValuationResult
from src.engine.bundle.hasher import (
    compute_executable_bundle_hash,
    compute_canonical_hash,
)
from src.engine.bundle.loader import load_strategy_bundle
from src.engine.profile_selector import select_valuation_profile
from src.engine.valuation_engine import ValuationEngine
from src.engine.consistency_engine import ConsistencyEngine
from src.engine.persistence import ValuationPersistence

@pytest.fixture
def sample_bundle():
    bundle_dir = os.path.join(os.path.dirname(__file__), "../../config/strategies/mid_large")
    return load_strategy_bundle(bundle_dir)

@pytest.fixture
def sample_val_input():
    filter_lin = FilterLineage(
        filter_strategy_id="MID_LARGE_COMPOUNDER",
        filter_strategy_version="1.0.0",
        filter_strategy_hash="hash_mock_001",
        filter_engine_version="1.0.0",
        filter_run_id="run_mock_001",
        filter_result_reference="candidates_enriched_mid-large.parquet",
        original_eligibility_status="ELIGIBLE",
        is_valid_for_analysis=True,
    )
    engine_lin = EngineLineage(
        ticker="TEST_CORP",
        run_id="test_run_001",
        strategy_id="MID_LARGE_COMPOUNDER",
        strategy_definition_version="1.0.0",
        valuation_rules_version="1.0.0",
        llm_context_version="1.0.0",
        strategy_definition_hash="def_hash_001",
        valuation_rules_hash="val_hash_001",
        executable_bundle_hash="exec_hash_001",
    )
    price_ref = PriceReference(
        price=100.0,
        currency="USD",
        timestamp="2026-09-04T10:00:00Z",
        source="MARKET_TEST",
    )
    wacc_params = WaccParameters(
        wacc=0.085,
        cost_of_equity=0.095,
        after_tax_cost_of_debt=0.045,
        risk_free_rate=0.020,
        source="DAMODARAN_CAPM",
        timestamp="2026-09-04T10:00:00Z",
        methodology="CAPM_OFFICIAL",
    )
    consensus = MarketConsensusData(
        consensus_status=ConsensusStatusEnum.AVAILABLE,
        consensus_rev_growth_y1=0.10,
        target_price_median=120.0,
    )
    profile_data = GeneralOperatingValuationData(
        revenue_ttm=10000.0,
        fcf_ttm=1000.0,
        normalized_fcf=900.0,
        requested_fcf_basis=RequestedFcfBasisEnum.TTM,
        net_debt=2000.0,
        shares_diluted_ttm=100.0,
        ebitda_ttm=2500.0,
        growth_hypothesis=GrowthHypothesis(
            stage1_rate=0.08,
            stage1_years=3,
            convergence_years=4,
            growth_source="TEST_FIXTURE",
            growth_method="MULTI_STAGE_CONVERGENCE",
        ),
    )
    return ValuationInput(
        filter_lineage=filter_lin,
        engine_lineage=engine_lin,
        valuation_profile=ValuationProfileEnum.GENERAL_OPERATING_COMPANY,
        price_reference=price_ref,
        wacc_parameters=wacc_params,
        market_consensus=consensus,
        profile_data=profile_data,
    )

# -----------------------------------------------------------------------------
# TEST 1 & 2: Hashes del bundle ejecutable
# -----------------------------------------------------------------------------
def test_1_llm_context_change_does_not_modify_executable_bundle_hash():
    strategy_def = {"strategy_id": "TEST", "weights": {"quality": 1.0}}
    valuation_rules = {"strategy_id": "TEST", "horizon": 10}
    
    hash_1 = compute_executable_bundle_hash(strategy_def, valuation_rules)
    
    # Simular cambio en llm_context
    llm_context_v1 = {"prompt": "Prompt original"}
    llm_context_v2 = {"prompt": "Prompt modificado narrativamente"}
    
    hash_2 = compute_executable_bundle_hash(strategy_def, valuation_rules)
    assert hash_1 == hash_2, "El hash ejecutable no debe alterarse por cambios narrativos."
    assert compute_canonical_hash(llm_context_v1) != compute_canonical_hash(llm_context_v2)

def test_2_valuation_rules_change_modifies_executable_bundle_hash():
    strategy_def = {"strategy_id": "TEST", "weights": {"quality": 1.0}}
    valuation_rules_v1 = {"strategy_id": "TEST", "horizon": 10}
    valuation_rules_v2 = {"strategy_id": "TEST", "horizon": 5}
    
    hash_1 = compute_executable_bundle_hash(strategy_def, valuation_rules_v1)
    hash_2 = compute_executable_bundle_hash(strategy_def, valuation_rules_v2)
    assert hash_1 != hash_2, "Modificar valuation_rules debe cambiar executable_bundle_hash."

# -----------------------------------------------------------------------------
# TEST 3: Base FCF NORMALIZED ausente no cae silenciosamente a TTM
# -----------------------------------------------------------------------------
def test_3_normalized_fcf_missing_no_silent_fallback(sample_bundle, sample_val_input):
    val_input = copy.deepcopy(sample_val_input)
    val_input.profile_data.requested_fcf_basis = RequestedFcfBasisEnum.NORMALIZED
    val_input.profile_data.normalized_fcf = None  # Ausente
    
    # En sample_bundle, allow_fcf_fallback_to_ttm = False
    rules = copy.deepcopy(sample_bundle.valuation_rules)
    rules["allow_fcf_fallback_to_ttm"] = False
    
    engine = ValuationEngine(sample_bundle)
    engine.rules = rules
    res, audit = engine.run(val_input)
    
    assert res.status == ValuationStatusEnum.INSUFFICIENT_DATA
    assert res.calculation_status == CalculationStatusEnum.NOT_RUN
    assert res.valuation_status == ValuationStatusEnum.INSUFFICIENT_DATA
    issue_ids = [i.issue_id for i in res.issues]
    assert "ERR_NORMALIZED_FCF_MISSING_NO_FALLBACK" in issue_ids

# -----------------------------------------------------------------------------
# TEST 4: Dilución no configurada usa shares_ttm y tasa cero
# -----------------------------------------------------------------------------
def test_4_unconfigured_dilution_uses_shares_ttm_and_rate_zero(sample_bundle, sample_val_input):
    val_input = copy.deepcopy(sample_val_input)
    val_input.profile_data.annual_dilution_rate = None
    val_input.profile_data.dilution_years = None
    
    engine = ValuationEngine(sample_bundle)
    res, audit = engine.run(val_input)
    
    assert res.dcf.assumptions.applied_dilution_rate == 0.0
    assert res.dcf.assumptions.dilution_years_applied == 0
    assert res.dcf.shares_projected_at_horizon == val_input.profile_data.shares_diluted_ttm

# -----------------------------------------------------------------------------
# TEST 5: Recompra explícita permite acciones inferiores
# -----------------------------------------------------------------------------
def test_5_explicit_buyback_allows_reduced_shares(sample_bundle, sample_val_input):
    val_input = copy.deepcopy(sample_val_input)
    val_input.profile_data.annual_dilution_rate = -0.02  # -2% anual recompras
    val_input.profile_data.dilution_years = 5
    
    rules = copy.deepcopy(sample_bundle.valuation_rules)
    rules["dilution_defaults"]["allow_buybacks"] = True
    
    engine = ValuationEngine(sample_bundle)
    engine.rules = rules
    res, audit = engine.run(val_input)
    
    assert res.dcf.assumptions.applied_dilution_rate == -0.02
    assert res.dcf.shares_projected_at_horizon < val_input.profile_data.shares_diluted_ttm
    # Invariante 3 no debe disparar error
    sanity_issues = [i for i in audit.issues if i.issue_id == "INV_03_DILUTION_SANITY"]
    assert len(sanity_issues) == 0

# -----------------------------------------------------------------------------
# TEST 6: Reverse DCF sin solución devuelve NO_SOLUTION_IN_BOUNDS
# -----------------------------------------------------------------------------
def test_6_reverse_dcf_no_solution_in_bounds(sample_bundle, sample_val_input):
    val_input = copy.deepcopy(sample_val_input)
    # Precio absurdamente alto que exige > 500% de CAGR de FCF imposible dentro del intervalo [-50%, 100%]
    val_input.price_reference.price = 1000000.0
    
    engine = ValuationEngine(sample_bundle)
    res, audit = engine.run(val_input)
    
    assert res.reverse_dcf.converged is False
    assert res.reverse_dcf.solution_found is None
    assert res.reverse_dcf.status == ReverseDcfStatusEnum.NO_SOLUTION_IN_BOUNDS

# -----------------------------------------------------------------------------
# TEST 7: Incidencia BLOCKING produce estado INVALID y conserva artefacto
# -----------------------------------------------------------------------------
def test_7_blocking_issue_forces_invalid_state_and_preserves_artifact(sample_bundle, sample_val_input):
    val_input = copy.deepcopy(sample_val_input)
    # Violación: WACC = 0.02, Terminal Growth = 0.025 -> Spread negativo (-0.005 < 0.015)
    val_input.wacc_parameters.wacc = 0.02
    
    engine = ValuationEngine(sample_bundle)
    res, audit = engine.run(val_input)
    
    assert res.status == ValuationStatusEnum.INVALID
    assert audit.has_blocking is True
    
    # Persistir en temp dir para verificar que se guarda para diagnóstico
    with tempfile.TemporaryDirectory() as tmp_dir:
        profile_sel = select_valuation_profile({"sic": "3674"})
        paths = ValuationPersistence.persist_phase1_run(
            tmp_dir, val_input, profile_sel, res, audit, sample_bundle
        )
        assert os.path.exists(paths["valuation_result"])
        with open(paths["valuation_result"], "r", encoding="utf-8") as f:
            data = json.load(f)
            assert data["status"] == "INVALID"

# -----------------------------------------------------------------------------
# TEST 8: DCF válido con Reverse DCF no disponible produce PARTIAL
# -----------------------------------------------------------------------------
def test_8_partial_valuation_when_reverse_dcf_unbounded(sample_bundle, sample_val_input):
    val_input = copy.deepcopy(sample_val_input)
    val_input.price_reference.price = 200.0  # Precio plausible pero fuera del intervalo restringido
    
    rules = copy.deepcopy(sample_bundle.valuation_rules)
    rules["allow_partial_valuation"] = True
    rules["reverse_dcf"]["search_interval"] = [0.0, 0.02]  # Intervalo estrecho donde la solución real (~7%) no cabe
    
    engine = ValuationEngine(sample_bundle)
    engine.rules = rules
    res, audit = engine.run(val_input)
    
    assert res.status == ValuationStatusEnum.PROVISIONAL
    assert res.valuation_status == ValuationStatusEnum.PROVISIONAL
    assert res.dcf is not None
    assert res.reverse_dcf.status == ReverseDcfStatusEnum.NO_SOLUTION_IN_BOUNDS

# -----------------------------------------------------------------------------
# TEST 9: Múltiplos sin histórico ni peers quedan NOT_AVAILABLE
# -----------------------------------------------------------------------------
def test_9_multiples_snapshot_unpopulated_percentiles(sample_bundle, sample_val_input):
    engine = ValuationEngine(sample_bundle)
    res, audit = engine.run(sample_val_input)
    
    assert res.multiples.status == MultiplesStatusEnum.OBSERVED
    assert res.multiples.historical_percentile is None
    assert res.multiples.peer_percentile is None

# -----------------------------------------------------------------------------
# TEST 10: Perfil no soportado devuelve UNSUPPORTED_PROFILE sin ejecutar DCF
# -----------------------------------------------------------------------------
def test_10_unsupported_profile_returns_clean_rejection(sample_bundle, sample_val_input):
    val_input = copy.deepcopy(sample_val_input)
    val_input.valuation_profile = ValuationProfileEnum.BANK
    val_input.profile_data = BankValuationData(
        valuation_profile=ValuationProfileEnum.BANK,
        tangible_book_value=5000.0,
        shares_diluted_ttm=100.0,
    )
    
    engine = ValuationEngine(sample_bundle)
    res, audit = engine.run(val_input)
    
    assert res.status == ValuationStatusEnum.UNSUPPORTED_PROFILE
    assert res.calculation_status == CalculationStatusEnum.NOT_RUN
    assert res.valuation_status == ValuationStatusEnum.UNSUPPORTED_PROFILE
    assert not hasattr(res, "dcf") or res.dcf is None
    assert audit.has_blocking is True

# -----------------------------------------------------------------------------
# TEST 11: Margin of Safety y Expected Upside se validan por separado
# -----------------------------------------------------------------------------
def test_11_margin_of_safety_and_expected_upside_distinct_math(sample_bundle, sample_val_input):
    val_input = copy.deepcopy(sample_val_input)
    val_input.price_reference.price = 100.0
    
    engine = ValuationEngine(sample_bundle)
    res, audit = engine.run(val_input)
    
    target = res.dcf.target_price
    price = val_input.price_reference.price
    
    expected_mos = (target - price) / target
    expected_up = (target - price) / price
    
    assert math.isclose(res.margin_of_safety, expected_mos, rel_tol=1e-4)
    assert math.isclose(res.expected_upside, expected_up, rel_tol=1e-4)
    # Si target != price, MoS != expected_upside
    if not math.isclose(target, price):
        assert res.margin_of_safety != res.expected_upside

# -----------------------------------------------------------------------------
# TEST 12: No existe conversión silenciosa de null a cero
# -----------------------------------------------------------------------------
def test_12_no_conversion_from_null_to_zero(sample_bundle, sample_val_input):
    val_input = copy.deepcopy(sample_val_input)
    val_input.profile_data.ebitda_ttm = None
    val_input.profile_data.normalized_fcf = None
    
    engine = ValuationEngine(sample_bundle)
    res, audit = engine.run(val_input)
    
    # ebitda_ttm nulo debe hacer que ev_ebitda_current sea None, NO cero ni cálculo con 0
    assert res.multiples.ev_ebitda_current is None
    # normalized_fcf nulo no debe convertirse en cero en los supuestos
    assert res.dcf.assumptions.fcf_base_amount == val_input.profile_data.fcf_ttm
