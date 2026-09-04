import os
import json
import hashlib
import tempfile
import pytest
from pydantic import ValidationError

from src.engine.security_master import (
    SecurityMaster,
    IdentityValidationStatusEnum,
    CanonicalSecurityIdentity,
)
from src.engine.adapters.historical_series_adapter import HistoricalFinancialSeriesAdapter
from src.engine.auditors.fcff_methodology_auditor import FcffMethodologyAuditor
from src.engine.contracts.enums import HistoricalSeriesStatusEnum
from src.engine.contracts.fcff_assessment import HistoricalFcffCoverageReport
from src.engine.contracts.valuation_inputs import GeneralOperatingValuationData

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HISTORICAL_BASE_DIR = os.path.join(BASE_DIR, "..", "investment_os", "outputs", "historical")
UPSTREAM_RUN_FASE2A = os.path.join(HISTORICAL_BASE_DIR, "upstream_run_20260904_fase2a")
UPSTREAM_RUN_VERIFIED = os.path.join(HISTORICAL_BASE_DIR, "upstream_run_20260904_identity_verified")

@pytest.fixture
def adapter():
    return HistoricalFinancialSeriesAdapter()

@pytest.fixture
def auditor():
    return FcffMethodologyAuditor()

# -----------------------------------------------------------------------------
# 1. Productive Security Master does not depend on a closed list of 9 tickers
# -----------------------------------------------------------------------------
def test_1_security_master_not_limited_to_sample_universe():
    SecurityMaster.load_and_validate_snapshot(snapshot_path=SecurityMaster._DEFAULT_SNAPSHOT_PATH, require_production=True)
    assert SecurityMaster.entities_count >= 10000
    # Verifies arbitrary tickers from the wider SEC master
    aapl = SecurityMaster.lookup_by_ticker("AAPL")
    assert aapl is not None
    assert aapl.canonical_cik == "0000320193"
    assert "APPLE" in aapl.canonical_entity_name.upper()

    googl = SecurityMaster.lookup_by_ticker("GOOGL")
    assert googl is not None
    assert googl.canonical_cik == "0001652044"

# -----------------------------------------------------------------------------
# 2. Snapshot has version, cutoff, and hash
# -----------------------------------------------------------------------------
def test_2_snapshot_has_version_cutoff_hash():
    SecurityMaster.load_and_validate_snapshot(snapshot_path=SecurityMaster._DEFAULT_SNAPSHOT_PATH, require_production=True)
    assert SecurityMaster.version == "1.0.0"
    assert SecurityMaster.snapshot_id == "sec_security_master_20260904_v1"
    assert SecurityMaster.data_cutoff == "2026-09-04T00:00:00Z"
    assert len(SecurityMaster.snapshot_hash) == 64

# -----------------------------------------------------------------------------
# 3. Manipulated snapshot blocks loading and consumption
# -----------------------------------------------------------------------------
def test_3_tampered_snapshot_blocks_consumption():
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
        tmp_name = tmp.name
        with open(SecurityMaster._DEFAULT_SNAPSHOT_PATH, "r", encoding="utf-8") as src:
            data = json.load(src)
        data["entities"]["TAMPERED"] = {"ticker": "TAMPERED", "cik": "0009999999", "legal_name": "Tampered"}
        # Do not update snapshot_hash to simulate malicious tampering
        json.dump(data, tmp)

    try:
        with pytest.raises(ValueError) as exc:
            SecurityMaster.load_and_validate_snapshot(tmp_name)
        assert "ERR_SECURITY_MASTER_HASH_MISMATCH" in str(exc.value) or "ERR_SECURITY_MASTER_CORRUPTED" in str(exc.value)
    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)
        # Reload valid snapshot
        SecurityMaster.load_and_validate_snapshot(SecurityMaster._DEFAULT_SNAPSHOT_PATH)

# -----------------------------------------------------------------------------
# 4. New contract of PLOW passes triple validation
# -----------------------------------------------------------------------------
def test_4_new_plow_contract_passes_triple_validation(adapter):
    plow_path = os.path.join(UPSTREAM_RUN_VERIFIED, "PLOW", "historical_financial_series.json")
    if not os.path.exists(plow_path):
        pytest.skip("PLOW verified contract not found.")

    contract, audit = adapter.load_and_validate(plow_path, expected_ticker="PLOW")
    assert audit.has_blocking is False
    assert audit.ticker_cik_verified is True
    assert audit.historical_series_status == HistoricalSeriesStatusEnum.AVAILABLE
    assert contract is not None
    assert contract.lineage.ticker == "PLOW"
    assert contract.lineage.cik == "0001287213"

# -----------------------------------------------------------------------------
# 5. New contract of REPX passes triple validation
# -----------------------------------------------------------------------------
def test_5_new_repx_contract_passes_triple_validation(adapter):
    repx_path = os.path.join(UPSTREAM_RUN_VERIFIED, "REPX", "historical_financial_series.json")
    if not os.path.exists(repx_path):
        pytest.skip("REPX verified contract not found.")

    contract, audit = adapter.load_and_validate(repx_path, expected_ticker="REPX")
    assert audit.has_blocking is False
    assert audit.ticker_cik_verified is True
    assert audit.historical_series_status == HistoricalSeriesStatusEnum.AVAILABLE
    assert contract is not None
    assert contract.lineage.ticker == "REPX"
    assert contract.lineage.cik == "0001001614"

# -----------------------------------------------------------------------------
# 6. Previous contaminated contracts remain strictly rejected
# -----------------------------------------------------------------------------
def test_6_contaminated_contracts_remain_rejected(adapter):
    old_plow = os.path.join(UPSTREAM_RUN_FASE2A, "PLOW", "historical_financial_series.json")
    if os.path.exists(old_plow):
        _, audit_p = adapter.load_and_validate(old_plow, expected_ticker="PLOW")
        assert audit_p.has_blocking is True
        assert audit_p.ticker_cik_verified is False
        assert any("ERR_TICKER_CIK_MISMATCH" in b for b in audit_p.blocking_issues)

    old_repx = os.path.join(UPSTREAM_RUN_FASE2A, "REPX", "historical_financial_series.json")
    if os.path.exists(old_repx):
        _, audit_r = adapter.load_and_validate(old_repx, expected_ticker="REPX")
        assert audit_r.has_blocking is True
        assert audit_r.ticker_cik_verified is False
        assert any("ERR_TICKER_CIK_MISMATCH" in b for b in audit_r.blocking_issues)

# -----------------------------------------------------------------------------
# 7. New assessments reference exclusively corrected contracts
# -----------------------------------------------------------------------------
def test_7_new_assessments_reference_corrected_contracts(auditor, adapter):
    plow_path = os.path.join(UPSTREAM_RUN_VERIFIED, "PLOW", "historical_financial_series.json")
    repx_path = os.path.join(UPSTREAM_RUN_VERIFIED, "REPX", "historical_financial_series.json")
    if not os.path.exists(plow_path) or not os.path.exists(repx_path):
        pytest.skip("Verified contracts not found.")

    c_plow, _ = adapter.load_and_validate(plow_path, expected_ticker="PLOW")
    c_repx, _ = adapter.load_and_validate(repx_path, expected_ticker="REPX")

    ass_plow = auditor.audit_contract(c_plow)
    assert ass_plow.ticker == "PLOW"
    assert ass_plow.cik == "0001287213"
    assert ass_plow.upstream_run_id == "upstream_run_20260904_identity_verified"

    ass_repx = auditor.audit_contract(c_repx)
    assert ass_repx.ticker == "REPX"
    assert ass_repx.cik == "0001001614"
    assert ass_repx.upstream_run_id == "upstream_run_20260904_identity_verified"

# -----------------------------------------------------------------------------
# 8. No contaminated assessment enters the report
# -----------------------------------------------------------------------------
def test_8_no_contaminated_assessment_enters_report(auditor):
    # Pass old run where PLOW and REPX are contaminated
    assessments, report = auditor.audit_universe(
        base_dir=HISTORICAL_BASE_DIR,
        upstream_run_id="upstream_run_20260904_fase2a",
        tickers=["PLOW", "REPX"],
    )
    assert len(assessments) == 0
    assert report.evaluable_tickers_count == 0
    assert report.invalid_identity_tickers_count == 2
    for s in report.ticker_summaries:
        assert s.evaluable is False
        assert s.invalid_reason == "ENTITY_IDENTITY_MISMATCH"

# -----------------------------------------------------------------------------
# 9, 10. Multi-run report declares run mixture and identifies run by ticker
# -----------------------------------------------------------------------------
def test_9_10_multi_run_composition_and_linage_declaration(auditor):
    multi_map = {
        "MSFT": "upstream_run_20260904_fase2a",
        "MU": "upstream_run_20260904_fase2a",
        "AVGO": "upstream_run_20260904_fase2a",
        "NVDA": "upstream_run_20260904_fase2a",
        "MCFT": "upstream_run_20260904_fase2a",
        "DUOL": "upstream_run_20260904_fase2a",
        "IPI": "upstream_run_20260904_fase2a",
        "PLOW": "upstream_run_20260904_identity_verified",
        "REPX": "upstream_run_20260904_identity_verified",
    }
    assessments, report = auditor.audit_universe(
        base_dir=HISTORICAL_BASE_DIR,
        upstream_run_id=multi_map,
        tickers=list(multi_map.keys()),
    )

    assert report.aggregate_input_mode == "MULTI_UPSTREAM_RUN"
    assert set(report.upstream_runs_used) == {
        "upstream_run_20260904_fase2a",
        "upstream_run_20260904_identity_verified",
    }
    assert report.total_tickers_requested == 9
    assert report.evaluable_tickers_count == 9
    assert report.non_evaluable_tickers_count == 0
    assert len(assessments) == 9

    summary_map = {s.ticker: s for s in report.ticker_summaries}
    assert summary_map["MSFT"].upstream_run_id == "upstream_run_20260904_fase2a"
    assert summary_map["PLOW"].upstream_run_id == "upstream_run_20260904_identity_verified"
    assert summary_map["PLOW"].cik == "0001287213"
    assert summary_map["PLOW"].evaluable is True
    assert summary_map["PLOW"].assessment_status == "ASSESSED"
    assert summary_map["REPX"].upstream_run_id == "upstream_run_20260904_identity_verified"
    assert summary_map["REPX"].cik == "0001001614"
    assert summary_map["REPX"].evaluable is True

# -----------------------------------------------------------------------------
# 11. DCF models remain isolated from diagnostic candidates
# -----------------------------------------------------------------------------
def test_11_dcf_models_remain_isolated_from_diagnostic():
    with pytest.raises(ValidationError):
        GeneralOperatingValuationData(
            fcf_ttm=1000.0,
            provisional_fcff_candidate=1200.0,
        )
    with pytest.raises(ValidationError):
        GeneralOperatingValuationData(
            fcf_ttm=1000.0,
            diagnostic_fcff_cfo_adjusted=1200.0,
        )

# -----------------------------------------------------------------------------
# 12. Accession prefix differing from CIK can be valid
# -----------------------------------------------------------------------------
def test_12_accession_prefix_differs_from_cik_is_valid():
    from src.engine.security_master import ObservationIdModel
    obs_id = "cfo:0001628280-21-025024"
    parsed = ObservationIdModel.parse(obs_id)
    assert parsed["metric_name"] == "cfo"
    assert parsed["accession_number"] == "0001628280-21-025024"
    assert parsed["accession_prefix"] == "0001628280"
    # Explicit architectural invariant: accession_prefix is NOT issuer_cik
    issuer_cik = "0001001614"
    assert parsed["accession_prefix"] != issuer_cik

# -----------------------------------------------------------------------------
# 13. Riley 0001001614 accepts accession 0001628280-21-025024 via filing metadata
# -----------------------------------------------------------------------------
def test_13_riley_permian_accepts_accession_0001628280_21_025024():
    SecurityMaster.load_and_validate_snapshot()
    is_valid, issue_id, msg = SecurityMaster.validate_filing_observation_lineage(
        contract_ticker="REPX",
        contract_cik="0001001614",
        accession_number="0001628280-21-025024",
        filing_issuer_cik="0001001614",
        issuer_filing_accessions=["0001628280-21-025024", "0001001614-23-000011"],
    )
    assert is_valid is True
    assert issue_id is None
    assert "OBSERVATION_LINEAGE_VERIFIED" in msg
    assert "Riley Exploration" in msg

# -----------------------------------------------------------------------------
# 14. Accession must exist within observations of requested entity
# -----------------------------------------------------------------------------
def test_14_accession_must_exist_within_requested_entity_observations():
    SecurityMaster.load_and_validate_snapshot()
    is_valid, issue_id, msg = SecurityMaster.validate_filing_observation_lineage(
        contract_ticker="REPX",
        contract_cik="0001001614",
        accession_number="0000000000-99-999999",
        filing_issuer_cik="0001001614",
        issuer_filing_accessions=["0001628280-21-025024"],
    )
    assert is_valid is False
    assert issue_id == "ERR_ACCESSION_NOT_IN_ISSUER_SET"
    assert "does not exist in issuer filings set" in msg

# -----------------------------------------------------------------------------
# 15. Accession belonging to another entity blocks contract
# -----------------------------------------------------------------------------
def test_15_accession_belonging_to_another_entity_blocks_contract():
    SecurityMaster.load_and_validate_snapshot()
    is_valid, issue_id, msg = SecurityMaster.validate_filing_observation_lineage(
        contract_ticker="REPX",
        contract_cik="0001001614",
        accession_number="0001824734-21-000001",
        filing_issuer_cik="0001824734",  # Belongs to Berkshire Grey CIK
        issuer_filing_accessions=["0001824734-21-000001"],
    )
    assert is_valid is False
    assert issue_id == "ERR_FILING_ISSUER_MISMATCH"
    assert "does not match contract CIK" in msg

# -----------------------------------------------------------------------------
# 16. Accession prefix is never used as Security Master
# -----------------------------------------------------------------------------
def test_16_accession_prefix_never_used_as_security_master():
    SecurityMaster.load_and_validate_snapshot()
    acc_prefix = "0001628280"
    # Accession prefix must NEVER resolve to REPX
    resolved = SecurityMaster.lookup_by_cik(acc_prefix)
    if resolved:
        assert resolved.canonical_ticker != "REPX"
    # REPX canonical CIK remains strictly 0001001614
    canonical_repx = SecurityMaster.lookup_by_ticker("REPX")
    assert canonical_repx is not None
    assert canonical_repx.canonical_cik == "0001001614"

# -----------------------------------------------------------------------------
# 17. Ticker-CIK validation remains independent of accession prefix
# -----------------------------------------------------------------------------
def test_17_ticker_cik_validation_remains_independent():
    SecurityMaster.load_and_validate_snapshot()
    res = SecurityMaster.validate_triple_identity(
        requested_ticker="REPX",
        contract_ticker="REPX",
        contract_cik="0001001614",
        requested_cik="0001001614",
    )
    assert res.is_valid is True
    assert res.status == IdentityValidationStatusEnum.IDENTITY_VERIFIED

    # Using accession_prefix as contract CIK must fail triple validation
    res_fake = SecurityMaster.validate_triple_identity(
        requested_ticker="REPX",
        contract_ticker="REPX",
        contract_cik="0001628280",
    )
    assert res_fake.is_valid is False

# -----------------------------------------------------------------------------
# 18. Phase 2C historical contract and disk values remain exact and unmodified
# -----------------------------------------------------------------------------
def test_18_phase2c_historical_contract_values_unmodified():
    p2c_path = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified", "REPX", "historical_fcff_series.json")
    with open(p2c_path, "r", encoding="utf-8") as f:
        p2c = json.load(f)

    assert p2c["ticker"] == "REPX"
    assert p2c["cik"] == "0001001614"
    y2021 = next(y for y in p2c["years"] if y["fiscal_year"] == 2021)
    lineage = y2021["component_lineage"]
    assert lineage["operating_cash_flow_observation_id"] == "cfo:0001628280-21-025024"
    assert lineage["capex_observation_id"] == "capex:0001628280-21-025024"
    assert lineage["interest_expense_observation_id"] == "interest_expense:0001628280-21-025024"
    assert lineage["pretax_income_observation_id"] == "pretax_income:0001628280-21-025024"
    assert lineage["income_tax_expense_observation_id"] == "income_tax_expense:0001628280-21-025024"
    assert y2021["production_status"] == "NOT_CALCULATED_UNRELIABLE_TAX_RATE"
    assert y2021["blocking_reasons"] == ["Unusable reported tax rate (NEGATIVE_PRETAX_INCOME)."]

    # Verify upstream contract on disk
    upstream_path = os.path.join(HISTORICAL_BASE_DIR, "upstream_run_20260904_repx_capex_verified", "REPX", "historical_financial_series.json")
    with open(upstream_path, "r", encoding="utf-8") as f:
        up = json.load(f)

    p21 = next(p for p in up["annual_periods"] if p["fiscal_year"] == 2021)
    m = p21["metrics"]
    assert m["cfo"]["value"] == 86073000.0
    assert m["cfo"]["accession_number"] == "0001628280-21-025024"
    assert m["capex"]["value"] == 58329000.0
    assert m["capex"]["accession_number"] == "0001628280-21-025024"
    assert m["interest_expense"]["value"] == 4534000.0
    assert m["interest_expense"]["accession_number"] == "0001628280-21-025024"
    assert m["interest_paid"]["value"] == 3234000.0
    assert m["interest_paid"]["accession_number"] == "0001628280-21-025024"
    assert m["pretax_income"]["value"] == -33853000.0
    assert m["pretax_income"]["accession_number"] == "0001628280-21-025024"
    assert m["income_tax_expense"]["value"] == 13016000.0
    assert m["income_tax_expense"]["accession_number"] == "0001628280-21-025024"

# -----------------------------------------------------------------------------
# 19. Two observations with same metric & accession but different periods produce different IDs
# -----------------------------------------------------------------------------
def test_19_same_metric_accession_different_periods_different_ids():
    from src.engine.security_master import ObservationIdModel
    id_2020 = ObservationIdModel.build_v2(
        metric_name="cfo",
        taxonomy="us-gaap",
        source_tag="NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        unit="USD",
        period_start="2019-10-01",
        period_end="2020-09-30",
        filed_date="2021-12-14",
        accession_number="0001628280-21-025024",
    )
    id_2021 = ObservationIdModel.build_v2(
        metric_name="cfo",
        taxonomy="us-gaap",
        source_tag="NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        unit="USD",
        period_start="2020-10-01",
        period_end="2021-09-30",
        filed_date="2021-12-14",
        accession_number="0001628280-21-025024",
    )
    assert id_2020 != id_2021
    assert len(id_2020) == 64
    assert len(id_2021) == 64

# -----------------------------------------------------------------------------
# 20. Two observations with different source_tag produce different IDs
# -----------------------------------------------------------------------------
def test_20_different_source_tags_produce_different_ids():
    from src.engine.security_master import ObservationIdModel
    id_tag1 = ObservationIdModel.build_v2(
        metric_name="capex",
        taxonomy="us-gaap",
        source_tag="PaymentsToExploreAndDevelopOilAndGasProperties",
        unit="USD",
        period_start="2020-10-01",
        period_end="2021-09-30",
        filed_date="2021-12-14",
        accession_number="0001628280-21-025024",
    )
    id_tag2 = ObservationIdModel.build_v2(
        metric_name="capex",
        taxonomy="us-gaap",
        source_tag="PaymentsToAcquirePropertyPlantAndEquipment",
        unit="USD",
        period_start="2020-10-01",
        period_end="2021-09-30",
        filed_date="2021-12-14",
        accession_number="0001628280-21-025024",
    )
    assert id_tag1 != id_tag2

# -----------------------------------------------------------------------------
# 21. Serialization order does not alter canonical ID
# -----------------------------------------------------------------------------
def test_21_canonical_serialization_order_invariance():
    from src.engine.security_master import CanonicalObservationIdentity
    ident1 = CanonicalObservationIdentity(
        metric_name="interest_expense",
        taxonomy="us-gaap",
        source_tag="InterestExpense",
        unit="USD",
        period_start="2020-10-01",
        period_end="2021-09-30",
        filed_date="2021-12-14",
        accession_number="0001628280-21-025024",
    )
    ident2 = CanonicalObservationIdentity(
        accession_number="0001628280-21-025024",
        filed_date="2021-12-14",
        period_end="2021-09-30",
        period_start="2020-10-01",
        unit="USD",
        source_tag="InterestExpense",
        taxonomy="us-gaap",
        metric_name="interest_expense",
    )
    assert ident1.compute_hash() == ident2.compute_hash()

# -----------------------------------------------------------------------------
# 22. Same canonical identity produces identical ID
# -----------------------------------------------------------------------------
def test_22_identical_canonical_identity_produces_identical_id():
    from src.engine.security_master import ObservationIdModel
    id_a = ObservationIdModel.build_v2(
        metric_name="pretax_income",
        taxonomy="us-gaap",
        source_tag="IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        unit="USD",
        period_start="2020-10-01",
        period_end="2021-09-30",
        filed_date="2021-12-14",
        accession_number="0001628280-21-025024",
    )
    id_b = ObservationIdModel.build_v2(
        metric_name="pretax_income",
        taxonomy="us-gaap",
        source_tag="IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        unit="USD",
        period_start="2020-10-01",
        period_end="2021-09-30",
        filed_date="2021-12-14",
        accession_number="0001628280-21-025024",
    )
    assert id_a == id_b
    assert len(id_a) == 64

# -----------------------------------------------------------------------------
# 23. Accession prefix does not participate in ticker-CIK validation
# -----------------------------------------------------------------------------
def test_23_accession_prefix_does_not_participate_in_ticker_cik_validation():
    SecurityMaster.load_and_validate_snapshot()
    # Canonical validation checks requested vs contract vs security master
    res = SecurityMaster.validate_triple_identity("REPX", "REPX", "0001001614")
    assert res.is_valid is True
    assert res.canonical_cik == "0001001614"

    # Prefix 0001628280 cannot spoof or replace 0001001614
    res_fake = SecurityMaster.validate_triple_identity("REPX", "REPX", "0001628280")
    assert res_fake.is_valid is False

# -----------------------------------------------------------------------------
# 24. Accession present in issuer companyfacts set is accepted
# -----------------------------------------------------------------------------
def test_24_accession_in_issuer_companyfacts_is_accepted():
    SecurityMaster.load_and_validate_snapshot()
    issuer_set = {"0001628280-21-025024", "0001001614-23-000011"}
    res = SecurityMaster.validate_filing_observation_lineage(
        contract_ticker="REPX",
        contract_cik="0001001614",
        accession_number="0001628280-21-025024",
        issuer_companyfacts_accession_set=issuer_set,
    )
    assert res.is_valid is True
    assert res.in_issuer_companyfacts is True
    assert res.filing_identity_validation_method == "COMPANYFACTS_ISSUER_ACCESSION_MEMBERSHIP"

# -----------------------------------------------------------------------------
# 25. Accession alien to issuer companyfacts set is rejected
# -----------------------------------------------------------------------------
def test_25_accession_alien_to_issuer_companyfacts_is_rejected():
    SecurityMaster.load_and_validate_snapshot()
    issuer_set = {"0001628280-21-025024"}
    res = SecurityMaster.validate_filing_observation_lineage(
        contract_ticker="REPX",
        contract_cik="0001001614",
        accession_number="0000999999-21-999999",
        issuer_companyfacts_accession_set=issuer_set,
    )
    assert res.is_valid is False
    assert res.issue_id == "ERR_ACCESSION_NOT_IN_ISSUER_SET"
    assert res.in_issuer_companyfacts is False

# -----------------------------------------------------------------------------
# 26. Legacy contracts preserve observation_id_version = 1.0.0
# -----------------------------------------------------------------------------
def test_26_legacy_contracts_preserve_observation_id_version_1():
    from src.engine.contracts.historical_fcff import FcffComponentLineage
    # Default without explicit declaration preserves v1.0.0
    lineage = FcffComponentLineage(
        operating_cash_flow_observation_id="cfo:0001628280-21-025024",
        capex_observation_id="capex:0001628280-21-025024",
    )
    assert lineage.observation_id_version == "1.0.0"

    p2c_path = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified", "REPX", "historical_fcff_series.json")
    with open(p2c_path, "r", encoding="utf-8") as f:
        p2c = json.load(f)
    for y in p2c["years"]:
        lin = y["component_lineage"]
        assert "cfo:" in (lin.get("operating_cash_flow_observation_id") or "") or lin.get("operating_cash_flow_observation_id") is None

# -----------------------------------------------------------------------------
# 27. New contracts declare observation_id_version = 2.0.0
# -----------------------------------------------------------------------------
def test_27_new_contracts_declare_observation_id_version_2():
    from src.engine.contracts.historical_fcff import FcffComponentLineage
    from src.engine.security_master import ObservationIdModel

    cfo_v2 = ObservationIdModel.build(
        metric_name="cfo",
        accession_number="0001001614-26-000011",
        taxonomy="us-gaap",
        source_tag="NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        unit="USD",
        period_start="2025-01-01",
        period_end="2025-12-31",
        filed_date="2026-03-04",
        version="2.0.0",
    )
    lineage = FcffComponentLineage(
        observation_id_version="2.0.0",
        operating_cash_flow_observation_id=cfo_v2,
    )
    assert lineage.observation_id_version == "2.0.0"
    assert len(lineage.operating_cash_flow_observation_id) == 64

# -----------------------------------------------------------------------------
# 28. All nine Phase 2C series strictly preserve exact SHA-256 hashes
# -----------------------------------------------------------------------------
def test_28_all_nine_phase2c_series_preserve_hashes():
    p2c_dir = os.path.join(BASE_DIR, "data", "runs", "run_20260904_phase2c_verified")
    expected_hashes = {
        "MSFT": "bf0842f0201df9c7e363be02493bf1bc649e475243af2b7b43d08706878d06cd",
        "MU": "78912e0530599d94d82f15774dcaa1fa10a913a805c24a6ad6cf435341bb2545",
        "AVGO": "48873100292d7c6b07789237fd989f8ea0984df59b0fde06b5b5763463904506",
        "NVDA": "d20c213343a94f5d863a3b3524806667737ddd26bfbe698e837c33e08080d842",
        "MCFT": "1a8dbfe7947c437fbf9ec9185de1aedbd16a04991d2ba631d192c261f7589412",
        "DUOL": "7c42151d1c26e18d8f15a206c997a56c12c18cbf34e1f294bd2da18806d0c3c2",
        "IPI": "ea369a8ea17b2074393b98020db7789f03229c63c07e62e9cb18bf2c55931dce",
        "PLOW": "b51ca359cd45126aa12796224b00c562cbc2a742bcc42e5705d13b353526eee1",
        "REPX": "0a941dcae852427b4cf92cfff4a242fd96aba7aedfe27404e40636a453907313",
    }
    for ticker, exp_hash in expected_hashes.items():
        p = os.path.join(p2c_dir, ticker, "historical_fcff_series.json")
        assert os.path.exists(p), f"Missing series file: {p}"
        with open(p, "rb") as f:
            h = hashlib.sha256(f.read()).hexdigest()
        assert h == exp_hash, f"Hash mismatch for {ticker}: {h} != {exp_hash}"

# -----------------------------------------------------------------------------
def test_29_fcff_uses_eligible_interest_expense_and_interest_paid_is_reconciliation_only():
    from src.engine.historical_fcff_builder import HistoricalFcffBuilder
    from tests.engine.test_phase2c_historical_fcff import create_sample_contract, create_sample_assessment
    from src.engine.contracts.fcff_assessment import TaxRateClassificationEnum, InterestExpenseSemanticsEnum

    builder = HistoricalFcffBuilder()
    contract = create_sample_contract("TEST", [2024])
    assessment = create_sample_assessment(contract, interest_semantics=InterestExpenseSemanticsEnum.INTEREST_EXPENSE_RECONCILED)

    # In assessment 2024:
    # interest_expense (eligible) = 100.0, interest_paid = 70.0 (divergence)
    assessment.interest_component_assessment[0].interest_expense = 100.0
    assessment.interest_component_assessment[0].interest_paid = 70.0
    assessment.tax_component_assessment[0].reported_effective_tax_rate = 0.20
    assessment.tax_component_assessment[0].reported_tax_rate_status = TaxRateClassificationEnum.USABLE

    series = builder.build_series(contract, assessment)
    y = series.years[0]

    # Formula: CFO (1000) + Eligible Interest (100) * (1 - 0.20) - CapEx (200)
    # Expected: 1000 + 80 - 200 = 880
    assert y.eligible_interest_expense == 100.0
    assert y.interest_adjustment == 80.0
    assert y.historical_fcff == 880.0
    # Confirm interest_paid (70.0) was NOT used as base: if 70 were used, interest_adj = 70 * 0.8 = 56 != 80

# -----------------------------------------------------------------------------
# 30. Phase 3B remains NOT_STARTED
# -----------------------------------------------------------------------------
def test_30_phase3b_remains_not_started():
    # Verify no Phase 3B modules, fallback statutory rates, or hybrid policies are active in production
    from src.engine.contracts.historical_fcff import HistoricalFcffPolicy
    policy = HistoricalFcffPolicy()
    assert policy.maximum_usable_tax_rate == 0.45
    assert not hasattr(policy, "statutory_tax_fallback_rate")
    assert not hasattr(policy, "hybrid_tax_policy_enabled")
