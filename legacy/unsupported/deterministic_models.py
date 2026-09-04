"""
LEGACY UNSUPPORTED VALUATION HELPER

status = UNSUPPORTED_LEGACY
production_eligible = false

CRITICAL AUDIT NOTICE:
This module is isolated and strictly blocked from production usage because:
1. It does not type or validate cash flow identity (admits levered cash flows without distinction).
2. It equates Enterprise Value with Equity Value (ignoring net debt).
3. It uses toy unverified assumptions and lacks test coverage.

The official, canonical valuation engine is located in:
src/engine/profiles/general_operating.py (GeneralOperatingProfileExecutor)
"""

raise RuntimeError(
    "BLOCKED_EXECUTION: deterministic_models.py has status = UNSUPPORTED_LEGACY "
    "and production_eligible = false. It is prohibited from production usage. "
    "Use src/engine/profiles/general_operating.py instead."
)

import argparse
import json
import math

def calculate_dcf(fcf_t0, cagr, years, wacc, terminal_growth, shares_out):
    # Simplified DCF for helper purposes
    discounted_fcf = 0
    current_fcf = fcf_t0
    for t in range(1, years + 1):
        current_fcf *= (1 + cagr)
        discounted_fcf += current_fcf / ((1 + wacc) ** t)
    
    terminal_value = (current_fcf * (1 + terminal_growth)) / (wacc - terminal_growth)
    discounted_tv = terminal_value / ((1 + wacc) ** years)
    
    enterprise_value = discounted_fcf + discounted_tv
    equity_value = enterprise_value # Ignoring net debt for this minimal example
    target_price = equity_value / shares_out
    
    tv_share = discounted_tv / enterprise_value if enterprise_value > 0 else 0
    
    return {
        "enterprise_value": enterprise_value,
        "equity_value": equity_value,
        "target_price": target_price,
        "terminal_value_share": tv_share
    }

def calculate_reverse_dcf(current_price, shares_out, fcf_t0, years, wacc, terminal_growth):
    equity_value_target = current_price * shares_out
    low, high = -0.5, 1.0
    implied_cagr = None
    for _ in range(50):
        mid = (low + high) / 2
        res = calculate_dcf(fcf_t0, mid, years, wacc, terminal_growth, shares_out)
        if res["equity_value"] < equity_value_target:
            low = mid
        else:
            high = mid
    implied_cagr = (low + high) / 2
    return implied_cagr

def run_sensitivities(fcf_t0, base_cagr, years, base_wacc, terminal_growth, shares_out):
    base_res = calculate_dcf(fcf_t0, base_cagr, years, base_wacc, terminal_growth, shares_out)
    base_price = base_res["target_price"]
    shock_cagr = calculate_dcf(fcf_t0, base_cagr - 0.02, years, base_wacc, terminal_growth, shares_out)
    downside_growth = (shock_cagr["target_price"] - base_price) / base_price
    shock_wacc = calculate_dcf(fcf_t0, base_cagr, years, base_wacc + 0.01, terminal_growth, shares_out)
    downside_wacc = (shock_wacc["target_price"] - base_price) / base_price
    return {
        "downside_from_growth_shock": downside_growth,
        "downside_from_wacc_shock": downside_wacc,
        "terminal_value_share": base_res["terminal_value_share"]
    }

def main():
    pass

if __name__ == "__main__":
    main()
