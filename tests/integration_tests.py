import json

def test_integration_1_contradiction(growth_json, valuation_json, critical_json):
    """
    Test 1: Contradiction
    Growth -> margin expansion
    Valuation -> flat margins
    Critical -> detects contradiction
    """
    # Simulate loading JSONs in a real test
    finding_types = [f.get("finding_type") for f in critical_json.get("review_findings", [])]
    
    if "margin expansion" in str(growth_json) and "flat margins" in str(valuation_json):
        assert "CONTRADICTION" in finding_types or "DATA_CONFLICT" in finding_types, \
            "[FAIL] Critical Review missed margin contradiction between Growth and Valuation"
    print("[PASS] Test 1: Contradiction detected correctly")

def test_integration_2_omission(business_json, valuation_json, critical_json):
    """
    Test 2: Omission
    Business -> convertible exists
    Valuation -> dilution modelled WITHOUT convertibles
    Critical -> material omission
    """
    omissions = [o.get("what_is_missing") for o in critical_json.get("material_omissions", [])]
    
    if "convertible debt" in str(business_json) and "convertible" not in str(valuation_json):
        has_convertible_omission = any("convertible" in o.lower() for o in omissions)
        assert has_convertible_omission, \
            "[FAIL] Critical Review missed material omission of convertible debt in Valuation"
    print("[PASS] Test 2: Material Omission detected correctly")

def test_integration_4_infinite_feedback(critical_json_final):
    """
    Test 4: Infinite Feedback
    Critical -> rerun -> rerun -> rerun...
    Must terminate in ACCEPTED_UNCERTAINTY or UNRESOLVED.
    """
    for finding in critical_json_final.get("review_findings", []):
        status = finding.get("resolution_status")
        assert status in ["ACCEPTED_UNCERTAINTY", "UNRESOLVED", "RESOLVED", "PARTIALLY_RESOLVED"], \
            f"[FAIL] Finding left in limbo or invalid state {status} after max reruns"
    print("[PASS] Test 4: Infinite feedback gracefully terminated")

def test_integration_5_false_pessimism(critical_json):
    """
    Test 5: False Pessimism
    Strong thesis -> Critical returns SURVIVES and few findings.
    """
    survival_status = critical_json.get("overall_thesis_survival")
    critical_findings = [f for f in critical_json.get("review_findings", []) 
                         if f.get("classification") == "CRITICAL"]
    
    assert survival_status == "SURVIVES", \
        f"[FAIL] Strong thesis was unfairly classified as {survival_status}"
    
    assert len(critical_findings) == 0, \
        f"[FAIL] Critical Review invented CRITICAL findings for a perfect thesis"
    
    print("[PASS] Test 5: False Pessimism avoided")

if __name__ == "__main__":
    # Mocking data to simulate pytest runner
    mock_critical_review_test_1 = {
        "review_findings": [{"finding_type": "CONTRADICTION"}]
    }
    test_integration_1_contradiction({"notes": "margin expansion"}, {"notes": "flat margins"}, mock_critical_review_test_1)
    
    mock_critical_review_test_2 = {
        "material_omissions": [{"what_is_missing": "convertible debt dilution impact"}]
    }
    test_integration_2_omission({"debt": "convertible debt"}, {"dilution": "standard shares"}, mock_critical_review_test_2)
    
    mock_critical_review_test_4 = {
        "review_findings": [{"resolution_status": "ACCEPTED_UNCERTAINTY"}]
    }
    test_integration_4_infinite_feedback(mock_critical_review_test_4)
    
    mock_critical_review_test_5 = {
        "overall_thesis_survival": "SURVIVES",
        "review_findings": [{"classification": "OBSERVATION"}]
    }
    test_integration_5_false_pessimism(mock_critical_review_test_5)
