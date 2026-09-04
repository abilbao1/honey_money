import os
import json
import hashlib
import tempfile
import pytest
from datetime import datetime, timezone

from src.engine.adapters.historical_series_adapter import HistoricalFinancialSeriesAdapter
from src.engine.contracts.historical_consumption import (
    HistoricalFinancialSeriesInput,
    HistoricalYearInput,
    HistoricalObservationInput,
    HistoricalDerivedMetricInput,
    CashFlowComponentCoverageInput,
    HistoricalContractAuditResult,
    HistoricalArtifactReference,
)
from src.engine.contracts.enums import (
    AvailabilityStatusEnum,
    HistoricalSeriesStatusEnum,
    FcfBaseTypeEnum,
    RequestedFcfBasisEnum,
    DiscountRateBasisEnum,
    CalculationStatusEnum,
    ValuationStatusEnum,
    IssueSeverityEnum,
    ValuationProfileEnum,
    WaccSourceTypeEnum,
    ConsensusStatusEnum,
)
from src.engine.contracts.valuation_inputs import (
    ValuationInput,
    GeneralOperatingValuationData,
    PriceReference,
    WaccParameters,
    MarketConsensusData,
    GrowthHypothesis,
)
from src.engine.contracts.lineage import FilterLineage, EngineLineage
from src.engine.profiles.general_operating import GeneralOperatingProfileExecutor
from src.engine.persistence import ValuationPersistence

UPSTREAM_BASE_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "investment_os")
)
SAMPLE_MSFT_PATH = os.path.join(
    UPSTREAM_BASE_DIR, "outputs", "historical", "upstream_run_20260904_fase2a", "MSFT", "historical_financial_series.json"
)
SAMPLE_MU_PATH = os.path.join(
    UPSTREAM_BASE_DIR, "outputs", "historical", "upstream_run_20260904_fase2a", "MU", "historical_financial_series.json"
)

@pytest.fixture
def adapter():
    return HistoricalFinancialSeriesAdapter()

@pytest.fixture
def basic_val_input():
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
        ticker="MSFT",
        run_id="test_run_001",
        strategy_id="MID_LARGE_COMPOUNDER",
        strategy_definition_version="1.0.0",
        valuation_rules_version="1.0.0",
        llm_context_version="1.0.0",
        strategy_definition_hash="def_hash_001",
        valuation_rules_hash="val_hash_001",
        executable_bundle_hash="exec_hash_001",
    )
    return ValuationInput(
        filter_lineage=filter_lin,
        engine_lineage=engine_lin,
        valuation_profile=ValuationProfileEnum.GENERAL_OPERATING_COMPANY,
        price_reference=PriceReference(
            price=400.0,
            currency="USD",
            timestamp="2026-09-04T10:00:00Z",
            source="TEST",
        ),
        wacc_parameters=WaccParameters(
            wacc=0.085,
            cost_of_equity=0.09,
            after_tax_cost_of_debt=0.04,
            risk_free_rate=0.04,
            source="TEST",
            source_type=WaccSourceTypeEnum.UPSTREAM,
            methodology="CAPM",
        ),
        market_consensus=MarketConsensusData(
            consensus_status=ConsensusStatusEnum.AVAILABLE,
            consensus_rev_growth_y1=0.10,
        ),
        profile_data=GeneralOperatingValuationData(
            revenue_ttm=200000000000.0,
            fcf_ttm=50000000000.0,
            ebitda_ttm=80000000000.0,
            net_debt=20000000000.0,
            shares_diluted_ttm=7500000000.0,
            fcf_base_type=FcfBaseTypeEnum.TTM,
            discount_rate_basis=DiscountRateBasisEnum.WACC,
            growth_hypothesis=GrowthHypothesis(
                growth_source="EXPLICIT",
                growth_method="EXPLICIT_TRAJECTORY",
                annual_projected_rates=[0.10, 0.09, 0.08, 0.07, 0.06, 0.05, 0.04, 0.035, 0.03, 0.025],
                terminal_growth_rate=0.025,
            ),
        ),
        historical_series_status=HistoricalSeriesStatusEnum.NOT_PROVIDED,
    )

# 1. Schema Conformance Test
def test_schema_conformance_with_upstream():
    """
    Validates that the schema accepted by the adapter in federales
    strictly covers all properties and models defined in investment_os's
    HistoricalFinancialSeriesContract JSON Schema.
    """
    import sys
    sys.path.insert(0, UPSTREAM_BASE_DIR)
    from src.historical_contracts import HistoricalFinancialSeriesContract as UpstreamContract

    up_schema = UpstreamContract.model_json_schema()
    in_schema = HistoricalFinancialSeriesInput.model_json_schema()

    # Root properties match exactly
    assert list(up_schema["properties"].keys()) == list(in_schema["properties"].keys())

    # Defs mapping
    defs_map = {
        "FactObservationRef": "FactObservationRef",
        "HistoricalLineage": "HistoricalLineageInput",
        "HistoricalCoverageSummary": "HistoricalCoverageSummaryInput",
        "HistoricalAnnualPeriod": "HistoricalYearInput",
        "MetricObservation": "HistoricalObservationInput",
        "DerivedFinancialMetric": "HistoricalDerivedMetricInput",
    }
    up_defs = up_schema.get("$defs", {})
    in_defs = in_schema.get("$defs", {})

    for up_key, in_key in defs_map.items():
        assert up_key in up_defs, f"Missing {up_key} in upstream schema"
        assert in_key in in_defs, f"Missing {in_key} in internal schema"

        up_props = set(up_defs[up_key]["properties"].keys())
        in_props = set(in_defs[in_key]["properties"].keys())

        # All upstream properties MUST be present in internal consumption model
        missing = up_props - in_props
        assert not missing, f"Internal model {in_key} is missing upstream properties: {missing}"

# 2. Real MSFT Contract Test
def test_load_and_validate_real_msft_contract(adapter):
    if not os.path.exists(SAMPLE_MSFT_PATH):
        pytest.skip(f"MSFT artifact not found: {SAMPLE_MSFT_PATH}")

    contract, audit_res = adapter.load_and_validate(
        series_file_path=SAMPLE_MSFT_PATH,
        expected_ticker="MSFT",
        expected_cik="0000789019",
        valuation_data_cutoff="2026-09-04T00:00:00Z",
    )

    assert contract is not None
    assert audit_res.has_blocking is False
    assert audit_res.hash_verified is True
    assert audit_res.ticker_cik_verified is True
    assert audit_res.cutoff_verified is True
    assert audit_res.is_compatible is True
    assert audit_res.historical_series_status == HistoricalSeriesStatusEnum.AVAILABLE
    assert audit_res.periods_count == 5
    assert len(contract.annual_periods) == 5

# 3. Real MU Contract Test
def test_load_and_validate_real_mu_contract(adapter):
    if not os.path.exists(SAMPLE_MU_PATH):
        pytest.skip(f"MU artifact not found: {SAMPLE_MU_PATH}")

    contract, audit_res = adapter.load_and_validate(
        series_file_path=SAMPLE_MU_PATH,
        expected_ticker="MU",
        expected_cik="0000723125",
        valuation_data_cutoff="2026-09-04T00:00:00Z",
    )

    assert contract is not None
    assert audit_res.has_blocking is False
    assert audit_res.hash_verified is True
    assert audit_res.ticker_cik_verified is True
    assert audit_res.is_compatible is True
    assert audit_res.historical_series_status == HistoricalSeriesStatusEnum.AVAILABLE

# 4. Canonical Hash Invariance to Whitespace and Key Order
def test_hash_reproducibility_whitespace_and_key_order_independence(adapter):
    if not os.path.exists(SAMPLE_MSFT_PATH):
        pytest.skip("MSFT artifact not found")

    with open(SAMPLE_MSFT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    expected_hash = data["artifact_content_hash"]

    # Re-order keys and write with different indentation
    reordered_keys = list(reversed(list(data.keys())))
    reordered_data = {k: data[k] for k in reordered_keys}

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
        json.dump(reordered_data, tmp, indent=4)
        tmp_path = tmp.name

    try:
        contract, audit_res = adapter.load_and_validate(tmp_path)
        assert audit_res.hash_verified is True
        assert audit_res.calculated_content_hash == expected_hash
    finally:
        os.unlink(tmp_path)

# 5. Semantic Tampering Alters Hash
def test_hash_tamper_detection_semantic_change(adapter):
    if not os.path.exists(SAMPLE_MSFT_PATH):
        pytest.skip("MSFT artifact not found")

    with open(SAMPLE_MSFT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Change one dollar in revenue
    data["annual_periods"][0]["metrics"]["revenue"]["value"] += 1.0

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
        json.dump(data, tmp, indent=2)
        tmp_path = tmp.name

    try:
        contract, audit_res = adapter.load_and_validate(tmp_path)
        assert audit_res.hash_verified is False
        assert audit_res.has_blocking is True
        assert any("ERR_ARTIFACT_HASH_MISMATCH" in b for b in audit_res.blocking_issues)
        assert audit_res.historical_series_status == HistoricalSeriesStatusEnum.INVALID_CONTRACT
    finally:
        os.unlink(tmp_path)

# 6. Ticker and CIK Mismatch
def test_ticker_and_cik_mismatch_detection(adapter):
    if not os.path.exists(SAMPLE_MSFT_PATH):
        pytest.skip("MSFT artifact not found")

    # Mismatch ticker
    _, audit_res = adapter.load_and_validate(
        SAMPLE_MSFT_PATH,
        expected_ticker="AAPL",
        expected_cik="0000789019",
    )
    assert audit_res.has_blocking is True
    assert audit_res.ticker_cik_verified is False
    assert any("ERR_TICKER_CIK_MISMATCH" in b for b in audit_res.blocking_issues)

    # Mismatch CIK
    _, audit_res_cik = adapter.load_and_validate(
        SAMPLE_MSFT_PATH,
        expected_ticker="MSFT",
        expected_cik="0001234567",
    )
    assert audit_res_cik.has_blocking is True
    assert audit_res_cik.ticker_cik_verified is False

# 7. Cutoff Violation: Artifact Cutoff Newer Than Valuation Execution
def test_cutoff_violation_artifact_cutoff_newer_than_valuation(adapter):
    if not os.path.exists(SAMPLE_MSFT_PATH):
        pytest.skip("MSFT artifact not found")

    _, audit_res = adapter.load_and_validate(
        SAMPLE_MSFT_PATH,
        valuation_data_cutoff="2025-01-01T00:00:00Z",  # Older than artifact cutoff 2026-09-04
    )
    assert audit_res.has_blocking is True
    assert audit_res.cutoff_verified is False
    assert any("ERR_HISTORICAL_CUTOFF_VIOLATION" in b for b in audit_res.blocking_issues)

# 8. Cutoff Violation: Observation Filed Date After Cutoff
def test_cutoff_violation_observation_filed_date_after_cutoff(adapter):
    if not os.path.exists(SAMPLE_MSFT_PATH):
        pytest.skip("MSFT artifact not found")

    with open(SAMPLE_MSFT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Inject filed_date in observation that is after artifact data_cutoff
    data["annual_periods"][0]["metrics"]["revenue"]["filed_date"] = "2026-10-15"

    # Recompute hash so hash passes, isolating cutoff check
    data["artifact_content_hash"] = None
    data["artifact_content_hash"] = hashlib.sha256(json.dumps(data, sort_keys=True, indent=2).encode("utf-8")).hexdigest()

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
        json.dump(data, tmp, indent=2)
        tmp_path = tmp.name

    try:
        _, audit_res = adapter.load_and_validate(tmp_path)
        assert audit_res.has_blocking is True
        assert audit_res.cutoff_verified is False
        assert any("ERR_HISTORICAL_CUTOFF_VIOLATION" in b for b in audit_res.blocking_issues)
    finally:
        os.unlink(tmp_path)

# 9. Contradictions: REPORTED_VALUE with null value
def test_contradiction_reported_value_and_null_invalidates_contract():
    with pytest.raises(ValueError, match="Contradiction: REPORTED_VALUE requires value is not None"):
        HistoricalObservationInput(
            source_concept="revenue",
            value=None,
            availability_status=AvailabilityStatusEnum.REPORTED_VALUE,
        )

# 10. Contradictions: REPORTED_VALUE with zero value
def test_contradiction_reported_value_and_zero_invalidates_contract():
    with pytest.raises(ValueError, match="Contradiction: REPORTED_VALUE cannot have value == 0.0"):
        HistoricalObservationInput(
            source_concept="revenue",
            value=0.0,
            availability_status=AvailabilityStatusEnum.REPORTED_VALUE,
        )

# 11. Contradictions: EXPLICIT_ZERO with non-zero value
def test_contradiction_explicit_zero_and_nonzero_invalidates_contract():
    with pytest.raises(ValueError, match="Contradiction: EXPLICIT_ZERO requires value == 0.0"):
        HistoricalObservationInput(
            source_concept="interest_expense",
            value=1000.0,
            availability_status=AvailabilityStatusEnum.EXPLICIT_ZERO,
        )

# 12. Contradictions: NOT_REPORTED with value
def test_contradiction_not_reported_and_value_invalidates_contract():
    with pytest.raises(ValueError, match="cannot contain consumable value"):
        HistoricalObservationInput(
            source_concept="capex",
            value=500.0,
            availability_status=AvailabilityStatusEnum.NOT_REPORTED,
        )

# 13. Null Value Immutability
def test_null_value_immutability():
    obs = HistoricalObservationInput(source_concept="capitalized_interest", value=None)
    assert obs.value is None
    assert obs.availability_status == AvailabilityStatusEnum.NOT_REPORTED
    assert obs.value != 0.0  # null is not zero

# 14. Non-Comparable Periods Warning
def test_non_comparable_periods_warning(adapter):
    if not os.path.exists(SAMPLE_MSFT_PATH):
        pytest.skip("MSFT artifact not found")

    with open(SAMPLE_MSFT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    data["annual_periods"][1]["comparability_status"] = "NON_COMPARABLE_SHORT_PERIOD"
    data["artifact_content_hash"] = None
    data["artifact_content_hash"] = hashlib.sha256(json.dumps(data, sort_keys=True, indent=2).encode("utf-8")).hexdigest()

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
        json.dump(data, tmp, indent=2)
        tmp_path = tmp.name

    try:
        _, audit_res = adapter.load_and_validate(tmp_path)
        assert data["annual_periods"][1]["fiscal_year"] in audit_res.years_excluded
        assert any("WARN_NON_COMPARABLE_PERIODS" in w for w in audit_res.warning_issues)
    finally:
        os.unlink(tmp_path)

# 15. Partial Coverage Status
def test_partial_coverage_sets_status_partial(adapter):
    if not os.path.exists(SAMPLE_MSFT_PATH):
        pytest.skip("MSFT artifact not found")

    with open(SAMPLE_MSFT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Keep only 2 periods out of 5
    data["annual_periods"] = data["annual_periods"][:2]
    data["coverage"]["available_years_count"] = 2
    data["coverage"]["coverage_status"] = "PARTIAL"
    data["artifact_content_hash"] = None
    data["artifact_content_hash"] = hashlib.sha256(json.dumps(data, sort_keys=True, indent=2).encode("utf-8")).hexdigest()

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
        json.dump(data, tmp, indent=2)
        tmp_path = tmp.name

    try:
        _, audit_res = adapter.load_and_validate(tmp_path)
        assert audit_res.historical_series_status == HistoricalSeriesStatusEnum.PARTIAL
        assert any("WARN_PARTIAL_HISTORICAL_COVERAGE" in w for w in audit_res.warning_issues)
    finally:
        os.unlink(tmp_path)

# 16. Cash Flow Coverage Diagnostics
def test_cash_flow_coverage_diagnostic(adapter):
    if not os.path.exists(SAMPLE_MSFT_PATH):
        pytest.skip("MSFT artifact not found")

    contract, _ = adapter.load_and_validate(SAMPLE_MSFT_PATH)
    first_year = contract.annual_periods[0]
    diag = first_year.get_cash_flow_coverage()

    assert isinstance(diag, CashFlowComponentCoverageInput)
    assert diag.has_cfo is True
    assert diag.has_capex is True
    assert diag.has_interest_expense is True
    assert diag.has_interest_paid is True
    assert diag.cfo_status == AvailabilityStatusEnum.REPORTED_VALUE

# 17. Semantic Protection: LEVERED_CASH_FLOW_PROXY + WACC blocks DCF
def test_semantic_protection_levered_fcf_with_wacc_blocks_dcf(basic_val_input):
    executor = GeneralOperatingProfileExecutor()
    rules = {
        "horizon_years": 10,
        "max_terminal_growth_absolute": 0.025,
        "min_wacc_terminal_growth_spread": 0.015,
        "explicit_growth_hypothesis": {
            "growth_source": "EXPLICIT",
            "growth_method": "EXPLICIT_TRAJECTORY",
            "annual_projected_rates": [0.10, 0.09, 0.08, 0.07, 0.06, 0.05, 0.04, 0.035, 0.03, 0.025],
            "terminal_growth_rate": 0.025,
        },
    }

    # Set LEVERED_CASH_FLOW_PROXY as applied basis
    basic_val_input.profile_data.fcf_base_type = FcfBaseTypeEnum.LEVERED_CASH_FLOW_PROXY
    basic_val_input.profile_data.requested_fcf_basis = RequestedFcfBasisEnum.LEVERED_CASH_FLOW_PROXY
    basic_val_input.profile_data.discount_rate_basis = DiscountRateBasisEnum.WACC

    res = executor.execute(basic_val_input, rules)

    assert res.calculation_status == CalculationStatusEnum.NOT_RUN
    assert res.valuation_status == ValuationStatusEnum.INSUFFICIENT_DATA
    assert res.dcf is None

    blocking_ids = [i.issue_id for i in res.issues if i.severity == IssueSeverityEnum.BLOCKING]
    assert "ERR_LEVERED_FCF_USED_AS_FCFF" in blocking_ids

# 18. Semantic Protection: Normal TTM with WACC is NOT blocked
def test_semantic_protection_normal_ttm_not_blocked(basic_val_input):
    executor = GeneralOperatingProfileExecutor()
    rules = {
        "horizon_years": 10,
        "max_terminal_growth_absolute": 0.025,
        "min_wacc_terminal_growth_spread": 0.015,
        "explicit_growth_hypothesis": {
            "growth_source": "EXPLICIT",
            "growth_method": "EXPLICIT_TRAJECTORY",
            "annual_projected_rates": [0.10, 0.09, 0.08, 0.07, 0.06, 0.05, 0.04, 0.035, 0.03, 0.025],
            "terminal_growth_rate": 0.025,
        },
    }

    basic_val_input.profile_data.fcf_base_type = FcfBaseTypeEnum.TTM
    basic_val_input.profile_data.requested_fcf_basis = RequestedFcfBasisEnum.TTM
    basic_val_input.profile_data.discount_rate_basis = DiscountRateBasisEnum.WACC

    res = executor.execute(basic_val_input, rules)

    blocking_ids = [i.issue_id for i in res.issues if i.severity == IssueSeverityEnum.BLOCKING]
    assert "ERR_LEVERED_FCF_USED_AS_FCFF" not in blocking_ids
    assert res.calculation_status == CalculationStatusEnum.VALID

# 19. Legacy Execution Compatibility (historical_series_status = NOT_PROVIDED)
def test_legacy_execution_compatibility(basic_val_input):
    executor = GeneralOperatingProfileExecutor()
    rules = {
        "horizon_years": 10,
        "max_terminal_growth_absolute": 0.025,
        "min_wacc_terminal_growth_spread": 0.015,
        "explicit_growth_hypothesis": {
            "growth_source": "EXPLICIT",
            "growth_method": "EXPLICIT_TRAJECTORY",
            "annual_projected_rates": [0.05]*10,
            "terminal_growth_rate": 0.025,
        },
    }
    assert basic_val_input.historical_series_status == HistoricalSeriesStatusEnum.NOT_PROVIDED
    res = executor.execute(basic_val_input, rules)
    assert res.calculation_status == CalculationStatusEnum.VALID

# 20. Adapter Does Not Modify Valuation Engine States Directly
def test_adapter_does_not_modify_valuation_engine_states_directly(adapter):
    if not os.path.exists(SAMPLE_MSFT_PATH):
        pytest.skip("MSFT artifact not found")

    _, audit_res = adapter.load_and_validate(SAMPLE_MSFT_PATH)
    assert not hasattr(audit_res, "calculation_status")
    assert not hasattr(audit_res, "valuation_status")

# 21. Upstream File Immutability
def test_upstream_file_immutability(adapter):
    if not os.path.exists(SAMPLE_MSFT_PATH):
        pytest.skip("MSFT artifact not found")

    stat_before = os.stat(SAMPLE_MSFT_PATH)
    with open(SAMPLE_MSFT_PATH, "rb") as f:
        bytes_before = f.read()
    hash_before = hashlib.sha256(bytes_before).hexdigest()

    # Execute adapter
    _, _ = adapter.load_and_validate(SAMPLE_MSFT_PATH)

    stat_after = os.stat(SAMPLE_MSFT_PATH)
    with open(SAMPLE_MSFT_PATH, "rb") as f:
        bytes_after = f.read()
    hash_after = hashlib.sha256(bytes_after).hexdigest()

    assert stat_before.st_size == stat_after.st_size
    assert stat_before.st_mtime == stat_after.st_mtime
    assert hash_before == hash_after

# 22. Deterministic Reproducibility
def test_deterministic_reproducibility(adapter):
    if not os.path.exists(SAMPLE_MSFT_PATH):
        pytest.skip("MSFT artifact not found")

    contract1, audit1 = adapter.load_and_validate(SAMPLE_MSFT_PATH)
    contract2, audit2 = adapter.load_and_validate(SAMPLE_MSFT_PATH)

    assert contract1.model_dump(mode="json") == contract2.model_dump(mode="json")
    assert audit1.calculated_content_hash == audit2.calculated_content_hash

# 23. Atomic Persistence of Historical Audit
def test_atomic_persistence_of_historical_audit(adapter):
    if not os.path.exists(SAMPLE_MSFT_PATH):
        pytest.skip("MSFT artifact not found")

    _, audit_res = adapter.load_and_validate(SAMPLE_MSFT_PATH)

    with tempfile.TemporaryDirectory() as tmp_dir:
        persisted_path = ValuationPersistence.persist_historical_contract_audit(
            run_id="test_run",
            ticker="MSFT",
            audit_result=audit_res,
            base_dir=tmp_dir,
        )

        assert os.path.exists(persisted_path)
        assert os.path.basename(persisted_path) == "upstream_historical_contract_audit.json"

        with open(persisted_path, "r", encoding="utf-8") as f:
            persisted_data = json.load(f)

        assert persisted_data["ticker"] == "MSFT"
        assert persisted_data["hash_verified"] is True
        assert persisted_data["artifact_content_hash"] == audit_res.artifact_content_hash
        assert "annual_periods" not in persisted_data  # Does NOT contain entire historical series copy
