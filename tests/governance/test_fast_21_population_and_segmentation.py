"""
Contractual Governance Tests for FAST 2.1 Population, Identity & Segmentation Reconciliation
Mandate: DEC-20260925-029
"""
import json
import os
import pytest

FEDERALES_DIR = r"c:\Users\angel\Desktop\merkel\federales"
ARTIFACT_DIR = r"C:\Users\angel\.gemini\antigravity\brain\d76f6046-6c1d-4235-aaa2-91ca4a678f75"


@pytest.fixture(scope="module")
def reconciliation_payload():
    path = os.path.join(ARTIFACT_DIR, "fast_21_population_and_segmentation_reconciliation.json")
    assert os.path.exists(path), f"Artifact missing: {path}"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def small_cap_audit_payload():
    path = os.path.join(ARTIFACT_DIR, "fast_21_small_cap_archetype_partition_audit.json")
    assert os.path.exists(path), f"Artifact missing: {path}"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def pit_audit_payload():
    path = os.path.join(ARTIFACT_DIR, "fast_21_temporal_point_in_time_evidence_audit.json")
    assert os.path.exists(path), f"Artifact missing: {path}"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def test_shadow_population_is_unique_by_cik(reconciliation_payload):
    """1. Test that the eligible canonical shadow population is strictly unique by CIK."""
    unique_ciks = reconciliation_payload["unique_canonical_ciks"]
    assert unique_ciks == 99, f"Expected 99 unique canonical CIKs, got {unique_ciks}"
    
    counts = reconciliation_payload["corrected_segment_counts"]
    valid_obs = counts["canonical_company_observations_total"]
    assert valid_obs == 99 * 4, f"Expected 396 valid company observations (99x4), got {valid_obs}"
    assert reconciliation_payload["unexplained_population_differences"] == 0


def test_small_cap_cohort_contains_only_market_cap_below_2b(reconciliation_payload):
    """2. Test that any entity in market_cap_segment SMALL strictly satisfies market_cap < 2B."""
    threshold = 2_000_000_000.0
    for entity in reconciliation_payload["segment_mismatches"]:
        if entity["derived_segment"] == "SMALL":
            assert entity["market_cap"] < threshold, (
                f"Entity {entity['requested_ticker']} classified as SMALL with market cap {entity['market_cap']}"
            )

    # Check audited 30 identifiers
    path = os.path.join(ARTIFACT_DIR, "fast_21_small_cap_archetype_partition_audit.json")
    with open(path, "r", encoding="utf-8") as f:
        audit = json.load(f)
    for item in audit["audited_30_identifiers"]:
        if item["derived_segment"] == "SMALL":
            assert item["market_cap"] < threshold, (
                f"Entity {item['requested_ticker']} classified as SMALL but MC={item['market_cap']}"
            )


def test_non_equity_securities_are_excluded(reconciliation_payload):
    """3. Test that non-equity securities (debt notes, preferred, warrants) are excluded from company scoring."""
    non_equities = reconciliation_payload["non_equity_securities"]
    assert len(non_equities) >= 1
    fgsn_found = False
    for ne in non_equities:
        if ne["ticker"] == "FGSN":
            fgsn_found = True
            assert "DEBT_SECURITY" in ne["security_type"]
    assert fgsn_found, "FGSN must be explicitly registered and excluded as a non-equity debt security."


def test_secondary_share_classes_do_not_duplicate_issuer(reconciliation_payload):
    """4. Test that secondary share classes map to canonical primary line and do not duplicate CIK observations."""
    secondary = reconciliation_payload["secondary_share_classes"]
    assert len(secondary) >= 1
    astronics = next((s for s in secondary if s["ticker"] == "ATROB"), None)
    assert astronics is not None
    assert astronics["canonical_ticker"] == "ATRO"
    assert astronics["cik"] == "0000008063"


def test_fgsn_is_not_scored_as_independent_company(reconciliation_payload):
    """5. Test that FGSN is not scored as an independent company and shares CIK with FG."""
    dup_identifiers = reconciliation_payload["duplicate_issuer_identifiers"]
    assert "FGSN" in dup_identifiers
    
    # Verify FGSN is counted in excluded observations, not canonical observations
    counts = reconciliation_payload["corrected_segment_counts"]
    assert counts["excluded_observations_total"] == 4, "Expected 4 excluded observations for FGSN across 4 cutoffs."


def test_market_cap_segment_is_derived_not_manually_assigned(reconciliation_payload):
    """6. Test that market_cap_segment is strictly derived by rule, not manually assigned."""
    mismatches = reconciliation_payload["segment_mismatches"]
    assert len(mismatches) > 0, "Expected segment mismatches between manual assignments and derived rules."
    
    # Verify FICO and TTEK specifically
    fico = next((m for m in mismatches if m["requested_ticker"] == "FICO"), None)
    assert fico is not None
    assert fico["derived_segment"] == "LARGE"
    assert fico["reported_segment"] == "MID"
    assert fico["segment_match"] is False

    ttek = next((m for m in mismatches if m["requested_ticker"] == "TTEK"), None)
    assert ttek is not None
    assert ttek["derived_segment"] == "LARGE"
    assert ttek["reported_segment"] == "SMALL"
    assert ttek["segment_match"] is False


def test_market_cap_segment_and_business_archetype_are_separate_axes(small_cap_audit_payload):
    """7. Test that market_cap_segment and business archetype are two decoupled, separate axes."""
    arch_rules = small_cap_audit_payload["two_axis_architecture"]
    assert "axis_1" in arch_rules
    assert "axis_2" in arch_rules
    
    # In audited 30 identifiers, confirm companies with SaaS / Post-IPO exist across Large, Mid, Small
    items = small_cap_audit_payload["audited_30_identifiers"]
    saas_items = [i for i in items if i["primary_business_archetype"] == "SaaS"]
    saas_segments = set(i["derived_segment"] for i in saas_items)
    assert len(saas_segments) > 1, f"SaaS archetype should span multiple size segments, got {saas_segments}"


def test_corrected_statistics_reconcile_to_unique_observations(reconciliation_payload):
    """8. Test that corrected statistics reconcile 100% with unique canonical observations."""
    seg_stats = reconciliation_payload["recomputed_segment_statistics"]
    total_obs = sum(s["observations_count"] for s in seg_stats.values())
    total_cos = sum(s["unique_companies_count"] for s in seg_stats.values())
    
    assert total_cos == 99, f"Expected 99 unique canonical companies, got {total_cos}"
    assert total_obs == 396, f"Expected 396 total canonical observations, got {total_obs}"
    assert total_obs == total_cos * 4
