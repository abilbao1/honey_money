import json

def calculate_company_score(strategy_json, company_data):
    """
    Calculates the Company Score (0-100) deterministically based on the strategy rules.
    This separates the mathematical calculation from the LLM narrative interpretation.
    """
    score = 100
    penalties = []
    
    # 1. Apply Mechanical Gates
    gates = strategy_json.get("mechanical_gate", {})
    if company_data.get("revenue_cagr_3y", 0) < gates.get("revenue_growth_minimum", {}).get("value", 0):
        if gates["revenue_growth_minimum"]["fail_state"] == "FAIL":
            return 0, ["FAILED_REVENUE_GROWTH_GATE"]
            
    if company_data.get("dilution_yoy", 0) > gates.get("dilution_yoy_maximum", {}).get("value", 1):
        if gates["dilution_yoy_maximum"]["fail_state"] == "FAIL":
            return 0, ["FAILED_DILUTION_GATE"]
        else:
            score -= 15
            penalties.append("HIGH_DILUTION_WARNING")
            
    # 2. Evaluate Fatal Flaws
    flaws = strategy_json.get("company_quality_framework", {}).get("fatal_flaws", [])
    if "persistent_operational_deterioration" in flaws and company_data.get("margin_trend") == "DETERIORATING":
        score -= 40
        penalties.append("FATAL_FLAW_MARGIN_DETERIORATION")
        
    if "aggregate_growth_without_per_share_growth" in flaws and company_data.get("revenue_per_share_cagr_3y", 0) < 0:
        score -= 30
        penalties.append("FATAL_FLAW_NEGATIVE_PER_SHARE_GROWTH")
        
    # Cap score if penalties exist
    if penalties and score > 69:
        score = 69
        
    return max(0, score), penalties

def calculate_investment_score(strategy_json, valuation_data):
    """
    Calculates the Investment Score (0-100) deterministically based on the valuation 
    asymmetry and return quality requirements.
    """
    score = 100
    penalties = []
    
    # Check Fatal Flaws for Valuation
    flaws = strategy_json.get("investment_attractiveness_framework", {}).get("fatal_flaws", [])
    
    if "valuation_requiring_perfect_execution" in flaws and valuation_data.get("implied_expectations_gap") == "UNSUPPORTED":
        score -= 50
        penalties.append("FATAL_FLAW_REQUIRES_PERFECTION")
        
    if "return_driven_mostly_by_multiple_expansion" in flaws and valuation_data.get("primary_return_driver") == "MULTIPLE_EXPANSION":
        score -= 40
        penalties.append("FATAL_FLAW_RERATING_DEPENDENT")
        
    # Reward Asymmetry
    asymmetry = valuation_data.get("asymmetry_assessment", "BALANCED")
    if asymmetry == "STRONGLY_POSITIVE":
        score = min(100, score + 10)
    elif asymmetry == "NEGATIVE":
        score -= 30
        penalties.append("NEGATIVE_ASYMMETRY")
        
    if penalties and score > 59:
        score = 59
        
    return max(0, score), penalties
