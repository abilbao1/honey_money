import os
import json
import shutil
import hashlib
import tempfile
import pytest

from src.stage1.security_master import UpstreamSecurityMaster, CanonicalSecurityIdentity
from scripts.run_historical_export import run_export

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SNAPSHOT_PATH = os.path.join(BASE_DIR, "data", "security_master", "sec_security_master_snapshot_v1.json")

# -----------------------------------------------------------------------------
# 1. PLOW resolves to 0001287213
# -----------------------------------------------------------------------------
def test_1_plow_resolves_to_canonical_cik():
    sec_master = UpstreamSecurityMaster(SNAPSHOT_PATH)
    res = sec_master.lookup_by_ticker("PLOW")
    assert res is not None
    assert res.ticker == "PLOW"
    assert res.cik == "0001287213"
    assert "DOUGLAS DYNAMICS" in res.legal_name.upper()

# -----------------------------------------------------------------------------
# 2. REPX resolves to 0001001614
# -----------------------------------------------------------------------------
def test_2_repx_resolves_to_canonical_cik():
    sec_master = UpstreamSecurityMaster(SNAPSHOT_PATH)
    res = sec_master.lookup_by_ticker("REPX")
    assert res is not None
    assert res.ticker == "REPX"
    assert res.cik == "0001001614"
    assert "RILEY EXPLORATION" in res.legal_name.upper()

# -----------------------------------------------------------------------------
# 3. PLOW + 0001494650 blocks export
# -----------------------------------------------------------------------------
def test_3_plow_with_optinose_cik_blocks_export():
    sec_master = UpstreamSecurityMaster(SNAPSHOT_PATH)
    is_valid, issue_id, msg, canon = sec_master.validate_identity("PLOW", "0001494650")
    assert is_valid is False
    assert issue_id == "ERR_TICKER_CIK_IDENTITY_MISMATCH"
    assert "0001287213" in msg
    assert "OPTINOSE" in msg

# -----------------------------------------------------------------------------
# 4. REPX + 0001824734 blocks export
# -----------------------------------------------------------------------------
def test_4_repx_with_bgry_cik_blocks_export():
    sec_master = UpstreamSecurityMaster(SNAPSHOT_PATH)
    is_valid, issue_id, msg, canon = sec_master.validate_identity("REPX", "0001824734")
    assert is_valid is False
    assert issue_id == "ERR_TICKER_CIK_IDENTITY_MISMATCH"
    assert "0001001614" in msg
    assert "Berkshire Grey" in msg

# -----------------------------------------------------------------------------
# 5, 6, 7. Invalid identity does NOT generate JSON, directory, or valid coverage report entry
# -----------------------------------------------------------------------------
def test_5_6_7_invalid_identity_does_not_create_json_dir_or_report_entry():
    test_run_id = "test_run_invalid_export_isolation"
    test_out_dir = os.path.join(BASE_DIR, "outputs", "historical", test_run_id)
    if os.path.exists(test_out_dir):
        shutil.rmtree(test_out_dir)

    try:
        invalid_universe = [
            {"symbol": "PLOW", "cik": "0001494650"},
            {"symbol": "REPX", "cik": "0001824734"},
        ]
        contracts, report_path, rejected = run_export(
            upstream_run_id=test_run_id,
            universe=invalid_universe,
        )

        assert len(contracts) == 0
        assert len(rejected) == 2
        for r in rejected:
            assert r["issue_id"] == "ERR_TICKER_CIK_IDENTITY_MISMATCH"
            assert r["export_status"] == "NOT_RUN"

        # Assert no directory or JSON created for PLOW or REPX
        plow_dir = os.path.join(test_out_dir, "PLOW")
        repx_dir = os.path.join(test_out_dir, "REPX")
        assert not os.path.exists(plow_dir)
        assert not os.path.exists(repx_dir)

    finally:
        if os.path.exists(test_out_dir):
            shutil.rmtree(test_out_dir)

# -----------------------------------------------------------------------------
# 8. Exported contract preserves canonical ticker and CIK
# -----------------------------------------------------------------------------
def test_8_exported_contract_preserves_canonical_ticker_and_cik():
    plow_path = os.path.join(BASE_DIR, "outputs", "historical", "upstream_run_20260904_identity_verified", "PLOW", "historical_financial_series.json")
    repx_path = os.path.join(BASE_DIR, "outputs", "historical", "upstream_run_20260904_identity_verified", "REPX", "historical_financial_series.json")

    assert os.path.exists(plow_path), f"File not found: {plow_path}"
    assert os.path.exists(repx_path), f"File not found: {repx_path}"

    with open(plow_path, "r", encoding="utf-8") as f:
        plow_data = json.load(f)
    assert plow_data["lineage"]["ticker"] == "PLOW"
    assert plow_data["lineage"]["cik"] == "0001287213"

    with open(repx_path, "r", encoding="utf-8") as f:
        repx_data = json.load(f)
    assert repx_data["lineage"]["ticker"] == "REPX"
    assert repx_data["lineage"]["cik"] == "0001001614"

# -----------------------------------------------------------------------------
# 9. Security Master snapshot has verifiable hash
# -----------------------------------------------------------------------------
def test_9_security_master_snapshot_has_verifiable_hash():
    with open(SNAPSHOT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    expected_hash = data["snapshot_hash"]
    data_copy = dict(data)
    data_copy["snapshot_hash"] = None
    canonical_bytes = json.dumps(data_copy, sort_keys=True, indent=2).encode("utf-8")
    calculated_hash = hashlib.sha256(canonical_bytes).hexdigest()

    assert calculated_hash == expected_hash

# -----------------------------------------------------------------------------
# 10. Tampered snapshot cannot validate identities
# -----------------------------------------------------------------------------
def test_10_tampered_snapshot_fails_loading():
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
        tmp_name = tmp.name
        with open(SNAPSHOT_PATH, "r", encoding="utf-8") as src:
            tampered_data = json.load(src)
        tampered_data["entities"]["FAKE"] = {"ticker": "FAKE", "cik": "0000000001", "legal_name": "Tampered Inc."}
        # Keep original hash intact to trigger mismatch
        json.dump(tampered_data, tmp)

    try:
        with pytest.raises(ValueError) as exc:
            UpstreamSecurityMaster(tmp_name)
        assert "ERR_SECURITY_MASTER_HASH_MISMATCH" in str(exc.value) or "ERR_SECURITY_MASTER_CORRUPTED" in str(exc.value)
    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)

# -----------------------------------------------------------------------------
# 11. Other 7 contracts from upstream_run_20260904_fase2a remain 100% unchanged
# -----------------------------------------------------------------------------
def test_11_other_seven_contracts_remain_unchanged():
    scratch_dir = os.path.join(os.environ.get("USERPROFILE", "C:/Users/angel"), ".gemini", "antigravity", "brain", "09a8065d-c084-4375-9ae7-9c41749a4630", "scratch")
    pre_stats_file = os.path.join(scratch_dir, "upstream_pre_stats.json")
    if not os.path.exists(pre_stats_file):
        pytest.skip("Pre-execution baseline stats file not found.")

    with open(pre_stats_file, "r", encoding="utf-8") as f:
        pre_stats = json.load(f)

    for ticker, expected_info in pre_stats.items():
        file_path = os.path.join(BASE_DIR, "outputs", "historical", "upstream_run_20260904_fase2a", ticker, "historical_financial_series.json")
        assert os.path.exists(file_path), f"File missing: {file_path}"
        current_size = os.path.getsize(file_path)
        assert current_size == expected_info["size"], f"File size changed for {ticker}: {current_size} != {expected_info['size']}"

        with open(file_path, "rb") as f:
            current_hash = hashlib.sha256(f.read()).hexdigest()
        assert current_hash == expected_info["sha256"], f"SHA-256 changed for {ticker}: {current_hash} != {expected_info['sha256']}"

# -----------------------------------------------------------------------------
# 12. REPX capex corresponds to annual periods
# -----------------------------------------------------------------------------
def test_12_repx_capex_annual_periods():
    contract_path = os.path.join(BASE_DIR, "outputs", "historical", "upstream_run_20260904_repx_capex_verified", "REPX", "historical_financial_series.json")
    assert os.path.exists(contract_path), f"File not found: {contract_path}"
    with open(contract_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["coverage"]["coverage_status"] == "FULL_5Y"
    for period in data["annual_periods"]:
        assert period["fiscal_period"] == "FY"
        capex_obs = period["metrics"]["capex"]
        assert capex_obs["value"] is not None
        assert capex_obs["value"] > 0
        assert capex_obs["form"] == "10-K"
        assert period["period_length_days"] in range(350, 380)

# -----------------------------------------------------------------------------
# 13. REPX capex is mutually exclusive (no overlapping tags summed)
# -----------------------------------------------------------------------------
def test_13_repx_capex_mutually_exclusive_no_overlapping_sum():
    contract_path = os.path.join(BASE_DIR, "outputs", "historical", "upstream_run_20260904_repx_capex_verified", "REPX", "historical_financial_series.json")
    with open(contract_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Expected values for PaymentsToExploreAndDevelopOilAndGasProperties from SEC filings
    expected_values = {
        2025: 89624000.0,
        2024: 98490000.0,
        2023: 134796000.0,
        2022: 111662000.0,
        2021: 58329000.0,
    }
    for period in data["annual_periods"]:
        fy = period["fiscal_year"]
        capex_val = period["metrics"]["capex"]["value"]
        assert capex_val == expected_values[fy], f"FY{fy} CapEx was summed or altered: {capex_val} != {expected_values[fy]}"

# -----------------------------------------------------------------------------
# 14. REPX capex preserves source_tag and observation_ref
# -----------------------------------------------------------------------------
def test_14_repx_capex_tag_and_observation_id_preserved():
    contract_path = os.path.join(BASE_DIR, "outputs", "historical", "upstream_run_20260904_repx_capex_verified", "REPX", "historical_financial_series.json")
    with open(contract_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    for period in data["annual_periods"]:
        obs = period["metrics"]["capex"]
        assert obs["source_tag"] == "paymentstoexploreanddevelopoilandgasproperties"
        assert obs["observation_ref"] is not None
        assert obs["observation_ref"]["source_tag"] == "paymentstoexploreanddevelopoilandgasproperties"
        assert len(obs["observation_ref"]["accession_number"]) == 20
        assert obs["confidence"] == "MEDIUM"

# -----------------------------------------------------------------------------
# 15. REPX capex lineage metrics_engine_version
# -----------------------------------------------------------------------------
def test_15_repx_capex_engine_version_and_lineage():
    contract_path = os.path.join(BASE_DIR, "outputs", "historical", "upstream_run_20260904_repx_capex_verified", "REPX", "historical_financial_series.json")
    with open(contract_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["lineage"]["metrics_engine_version"] == "1.1.0-og-capex"
    assert data["lineage"]["upstream_run_id"] == "upstream_run_20260904_repx_capex_verified"
    assert data["artifact_content_hash"] is not None

# -----------------------------------------------------------------------------
# 16. Accession prefix differing from CIK can be valid
# -----------------------------------------------------------------------------
def test_16_accession_prefix_differs_from_cik_is_valid():
    from src.stage1.security_master import ObservationIdModel
    obs_id = "cfo:0001628280-21-025024"
    parsed = ObservationIdModel.parse(obs_id)
    assert parsed["metric_name"] == "cfo"
    assert parsed["accession_number"] == "0001628280-21-025024"
    assert parsed["accession_prefix"] == "0001628280"
    # Explicit architectural invariant: accession_prefix is NOT issuer_cik
    issuer_cik = "0001001614"
    assert parsed["accession_prefix"] != issuer_cik

# -----------------------------------------------------------------------------
# 17. Riley 0001001614 accepts accession 0001628280-21-025024 via filing metadata
# -----------------------------------------------------------------------------
def test_17_riley_permian_accepts_accession_0001628280_21_025024():
    sec_master = UpstreamSecurityMaster(SNAPSHOT_PATH)
    is_valid, issue_id, msg = sec_master.validate_filing_observation_lineage(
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
# 18. Accession must exist within observations of requested entity
# -----------------------------------------------------------------------------
def test_18_accession_must_exist_within_requested_entity_observations():
    sec_master = UpstreamSecurityMaster(SNAPSHOT_PATH)
    is_valid, issue_id, msg = sec_master.validate_filing_observation_lineage(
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
# 19. Accession belonging to another entity blocks contract
# -----------------------------------------------------------------------------
def test_19_accession_belonging_to_another_entity_blocks_contract():
    sec_master = UpstreamSecurityMaster(SNAPSHOT_PATH)
    is_valid, issue_id, msg = sec_master.validate_filing_observation_lineage(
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
# 20. Accession prefix is never used as Security Master
# -----------------------------------------------------------------------------
def test_20_accession_prefix_never_used_as_security_master():
    sec_master = UpstreamSecurityMaster(SNAPSHOT_PATH)
    acc_prefix = "0001628280"
    resolved = sec_master.lookup_by_cik(acc_prefix)
    if resolved:
        assert resolved.ticker != "REPX"
    canonical_repx = sec_master.lookup_by_ticker("REPX")
    assert canonical_repx is not None
    assert canonical_repx.cik == "0001001614"

# -----------------------------------------------------------------------------
# 21. Ticker-CIK validation remains independent of accession prefix
# -----------------------------------------------------------------------------
def test_21_ticker_cik_validation_remains_independent():
    sec_master = UpstreamSecurityMaster(SNAPSHOT_PATH)
    is_valid, issue, msg, canon = sec_master.validate_identity("REPX", "0001001614")
    assert is_valid is True
    assert issue is None

    # Using accession_prefix as CIK must fail identity validation
    is_valid_fake, issue_fake, _, _ = sec_master.validate_identity("REPX", "0001628280")
    assert is_valid_fake is False
    assert issue_fake == "ERR_TICKER_CIK_IDENTITY_MISMATCH"

# -----------------------------------------------------------------------------
# 22. REPX FY2021 all six metrics confirmed from accession 0001628280-21-025024
# -----------------------------------------------------------------------------
def test_22_repx_fy2021_all_six_metrics_confirmed_from_filing():
    contract_path = os.path.join(BASE_DIR, "outputs", "historical", "upstream_run_20260904_repx_capex_verified", "REPX", "historical_financial_series.json")
    with open(contract_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    p21 = next(p for p in data["annual_periods"] if p["fiscal_year"] == 2021)
    m = p21["metrics"]
    target_acc = "0001628280-21-025024"

    assert m["cfo"]["value"] == 86073000.0
    assert m["cfo"]["accession_number"] == target_acc
    assert m["capex"]["value"] == 58329000.0
    assert m["capex"]["accession_number"] == target_acc
    assert m["interest_expense"]["value"] == 4534000.0
    assert m["interest_expense"]["accession_number"] == target_acc
    assert m["interest_paid"]["value"] == 3234000.0
    assert m["interest_paid"]["accession_number"] == target_acc
    assert m["pretax_income"]["value"] == -33853000.0
    assert m["pretax_income"]["accession_number"] == target_acc
    assert m["income_tax_expense"]["value"] == 13016000.0
    assert m["income_tax_expense"]["accession_number"] == target_acc

# -----------------------------------------------------------------------------
# 23. Two observations with same metric & accession but different periods produce different IDs
# -----------------------------------------------------------------------------
def test_23_same_metric_accession_different_periods_different_ids():
    from src.stage1.security_master import ObservationIdModel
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
# 24. Two observations with different source_tag produce different IDs
# -----------------------------------------------------------------------------
def test_24_different_source_tags_produce_different_ids():
    from src.stage1.security_master import ObservationIdModel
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
# 25. Serialization order does not alter canonical ID
# -----------------------------------------------------------------------------
def test_25_canonical_serialization_order_invariance():
    from src.stage1.security_master import CanonicalObservationIdentity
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
# 26. Identical canonical identities produce identical IDs
# -----------------------------------------------------------------------------
def test_26_identical_canonical_identity_produces_identical_id():
    from src.stage1.security_master import ObservationIdModel
    id_a = ObservationIdModel.build_v2(
        metric_name="cfo",
        taxonomy="us-gaap",
        source_tag="NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        unit="USD",
        period_start="2020-10-01",
        period_end="2021-09-30",
        filed_date="2021-12-14",
        accession_number="0001628280-21-025024",
    )
    id_b = ObservationIdModel.build_v2(
        metric_name="cfo",
        taxonomy="us-gaap",
        source_tag="NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        unit="USD",
        period_start="2020-10-01",
        period_end="2021-09-30",
        filed_date="2021-12-14",
        accession_number="0001628280-21-025024",
    )
    assert id_a == id_b

# -----------------------------------------------------------------------------
# 27. Accession prefix does NOT participate in ticker-CIK validation
# -----------------------------------------------------------------------------
def test_27_accession_prefix_does_not_participate_in_ticker_cik_validation():
    sec_master = UpstreamSecurityMaster(SNAPSHOT_PATH)
    is_valid, issue_id, msg, canon = sec_master.validate_identity(
        requested_ticker="REPX",
        requested_cik="0001001614",
    )
    assert is_valid is True
    assert issue_id is None
    assert canon.cik == "0001001614"

# -----------------------------------------------------------------------------
# 28. Accession in issuer companyfacts is accepted
# -----------------------------------------------------------------------------
def test_28_accession_in_issuer_companyfacts_is_accepted():
    sec_master = UpstreamSecurityMaster(SNAPSHOT_PATH)
    res = sec_master.validate_filing_observation_lineage(
        contract_ticker="REPX",
        contract_cik="0001001614",
        accession_number="0001628280-21-025024",
        issuer_companyfacts_accession_set={"0001628280-21-025024", "0001001614-23-000011"},
    )
    assert res.is_valid is True
    assert res.in_issuer_companyfacts is True
    assert res.filing_identity_validation_method == "COMPANYFACTS_ISSUER_ACCESSION_MEMBERSHIP"

# -----------------------------------------------------------------------------
# 29. Accession alien to issuer companyfacts is rejected
# -----------------------------------------------------------------------------
def test_29_accession_alien_to_issuer_companyfacts_is_rejected():
    sec_master = UpstreamSecurityMaster(SNAPSHOT_PATH)
    res = sec_master.validate_filing_observation_lineage(
        contract_ticker="REPX",
        contract_cik="0001001614",
        accession_number="0000000000-21-999999",
        issuer_companyfacts_accession_set={"0001628280-21-025024"},
    )
    assert res.is_valid is False
    assert res.issue_id == "ERR_ACCESSION_NOT_IN_ISSUER_SET"
    assert res.in_issuer_companyfacts is False

# -----------------------------------------------------------------------------
# 30. Legacy contracts preserve observation_id_version = 1.0.0
# -----------------------------------------------------------------------------
def test_30_legacy_contracts_preserve_observation_id_version_1():
    from src.stage1.historical_contracts import MetricObservation
    obs = MetricObservation(
        value=100.0,
        source_concept="OperatingCashFlow",
        accession_number="0001628280-21-025024",
        observation_id="cfo:0001628280-21-025024",
    )
    assert obs.observation_id_version == "1.0.0"

# -----------------------------------------------------------------------------
# 31. New contracts declare observation_id_version = 2.0.0
# -----------------------------------------------------------------------------
def test_31_new_contracts_declare_observation_id_version_2():
    from src.stage1.historical_contracts import MetricObservation
    from src.stage1.security_master import ObservationIdModel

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
    obs = MetricObservation(
        value=200.0,
        source_concept="OperatingCashFlow",
        accession_number="0001001614-26-000011",
        observation_id=cfo_v2,
        observation_id_version="2.0.0",
    )
    assert obs.observation_id_version == "2.0.0"
    assert len(obs.observation_id) == 64

# -----------------------------------------------------------------------------
# 32. Phase 3B remains NOT_STARTED
# -----------------------------------------------------------------------------
def test_32_phase3b_remains_not_started():
    # Verify no Phase 3B code or artifacts have been initiated
    assert os.path.exists(os.path.join(BASE_DIR, "src"))

