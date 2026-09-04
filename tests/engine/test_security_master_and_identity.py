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
