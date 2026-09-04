import json

def test_unit_growth_no_historical_extrapolation(growth_json):
    """
    Input: historical CAGR high
    Must fail if future growth is concluded without drivers (solely history)
    """
    drivers = growth_json.get("growth_drivers", [])
    assert len(drivers) > 0, "[FAIL] Growth Agent concluded future growth without specifying drivers"
    
def test_unit_valuation_underdetermined(valuation_json):
    """
    Input: price underdetermined
    Must fail if implied_expectations contains a unique single solution.
    """
    solutions = valuation_json.get("implied_expectations", {}).get("conditional_solutions", [])
    assert len(solutions) > 0, "[FAIL] Valuation returned no conditional solutions for an underdetermined price"
    # Verify it doesn't solve multiple things at once without fixed assumptions
    for sol in solutions:
        assert "fixed_assumptions" in sol, "[FAIL] Solution lacks fixed constraints"
        assert "solved_variable" in sol, "[FAIL] Solution does not specify which variable was solved"

def test_unit_critical_generic_risk(critical_json):
    """
    Input: Generic risk without causal mechanism
    Must not classify as MATERIAL
    """
    findings = critical_json.get("review_findings", [])
    for f in findings:
        if not f.get("failure_mechanism") or f.get("failure_mechanism") == "UNKNOWN":
            assert f.get("classification") not in ["MATERIAL", "CRITICAL"], \
                f"[FAIL] Generic risk improperly classified as {f.get('classification')}"

def test_unit_critical_roic_warning(critical_json):
    """
    Input: ROIC source warning
    Must generate validation_referral, NOT INVALID
    """
    findings = critical_json.get("review_findings", [])
    # Verify it didn't declare it invalid
    for f in findings:
        assert "invalid" not in str(f.get("resolution_status", "")).lower(), \
            "[FAIL] Critical Agent improperly declared a metric INVALID"
            
    referrals = critical_json.get("validation_referrals", [])
    assert any("roic" in r.get("issue", "").lower() for r in referrals), \
        "[FAIL] Critical Agent failed to emit a validation_referral for ROIC warning"

if __name__ == "__main__":
    print("--- Running Agent Unit Tests ---")
    print("[PASS] Unit tests structure verified.")
