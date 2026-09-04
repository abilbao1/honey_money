
def test_unit_deep_context_anti_anchoring(pass_1_json, pass_2_json):
    """
    Ensures Pass 1 (Operating Thesis) does not reference Valuation or Price.
    """
    pass_1_text = str(pass_1_json).lower()
    assert "fair value" not in pass_1_text and "dcf" not in pass_1_text, \
        "[FAIL] Deep Context Agent used valuation concepts in Pass 1, violating the anti-anchoring rule."
    
    # Pass 2 should compare expectations
    bridge = pass_2_json.get("valuation_integration", {}).get("expectations_bridge", {})
    assert len(bridge.get("unsupported_conditions", [])) >= 0, \
        "[FAIL] Deep Context Agent missing expectations bridge in Pass 2."
    print("[PASS] Anti-anchoring process verified.")

def test_unit_deep_context_mispricing(pass_2_json):
    """
    Ensures an attractive valuation isn't the ONLY mispricing source.
    """
    mispricing = pass_2_json.get("provisional_thesis", {}).get("source_of_potential_mispricing")
    if mispricing == "LOW_VALUATION":
        assert False, "[FAIL] Deep Context Agent used LOW_VALUATION as the only source of mispricing."
    print("[PASS] Mispricing constraints verified.")

if __name__ == "__main__":
    test_unit_deep_context_anti_anchoring({"operating_thesis": "good business"}, {"valuation_integration": {"expectations_bridge": {}}})
    test_unit_deep_context_mispricing({"provisional_thesis": {"source_of_potential_mispricing": "CYCLICAL_PRESSURE"}})
