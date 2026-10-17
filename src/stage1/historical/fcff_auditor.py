from typing import Dict, Optional, List, Any
from src.stage1.historical.models import (
    HistoricalObservation, CashFlowComponentCoverage, MetricAvailabilityState
)

def audit_cash_flow_components(
    fiscal_year: int,
    obs_map: Dict[str, HistoricalObservation]
) -> CashFlowComponentCoverage:
    """
    Audits the availability, reporting status, and diagnostic properties of key cash flow
    and capital components without calculating a production FCFF value or approving a valuation method.
    
    Retains full neutral diagnostics under cash_flow_component_coverage.
    """
    components_to_check = [
        "operating_cash_flow",
        "capex",
        "interest_expense",
        "interest_paid",
        "capitalized_interest",
        "pretax_income",
        "income_tax_expense",
        "cash_taxes_paid"
    ]

    coverage_components: Dict[str, Dict[str, Any]] = {}
    notes: List[str] = []

    for comp_id in components_to_check:
        obs = obs_map.get(comp_id)
        if obs and obs.value is not None:
            state = MetricAvailabilityState.EXPLICIT_ZERO.value if obs.value == 0.0 else MetricAvailabilityState.REPORTED_VALUE.value
            entry = {
                "status": state,
                "value": obs.value,
                "source_tag": obs.source_tag or obs.source_concept,
                "observation_id": obs.observation_id
            }
            if comp_id == "interest_expense":
                tag = obs.source_tag or obs.source_concept
                if "Nonoperating" in tag:
                    entry["interest_type"] = "NONOPERATING"
                elif "Net" in tag:
                    entry["interest_type"] = "NET"
                    notes.append("Interest expense is reported Net of interest income; ambiguous for gross debt adjustment.")
                else:
                    entry["interest_type"] = "GROSS"
            coverage_components[comp_id] = entry
        else:
            coverage_components[comp_id] = {
                "status": MetricAvailabilityState.NOT_REPORTED.value,
                "value": None,
                "source_tag": None,
                "observation_id": None
            }

    # Tax Rate Diagnostic (No synthetic default assumptions)
    pretax_obs = obs_map.get("pretax_income")
    tax_exp_obs = obs_map.get("income_tax_expense")
    tax_paid_obs = obs_map.get("cash_taxes_paid")

    calc_tax_rate: Optional[float] = None
    tax_rate_status = "NOT_AVAILABLE"

    if pretax_obs and pretax_obs.value is not None and tax_exp_obs and tax_exp_obs.value is not None:
        if pretax_obs.value > 0:
            calc_tax_rate = max(0.0, min(1.0, tax_exp_obs.value / pretax_obs.value))
            tax_rate_status = "CALCULATED"
            notes.append(f"Effective accounting tax rate calculated as {calc_tax_rate:.2%}.")
        else:
            tax_rate_status = "UNRELIABLE_LOSS"
            notes.append(f"Pretax income <= 0 ({pretax_obs.value:,.0f}); effective tax rate not defined without synthetic assumption.")
    elif pretax_obs and pretax_obs.value is not None and tax_paid_obs and tax_paid_obs.value is not None and pretax_obs.value > 0:
        calc_tax_rate = max(0.0, min(1.0, tax_paid_obs.value / pretax_obs.value))
        tax_rate_status = "CASH_TAX_RATE"
        notes.append(f"Cash tax rate calculated as {calc_tax_rate:.2%}.")
    else:
        tax_rate_status = "NOT_AVAILABLE"
        notes.append("No tax components available to calculate tax rate without default assumptions.")

    cap_int_obs = obs_map.get("capitalized_interest")
    has_cap_int = (cap_int_obs is not None and cap_int_obs.value is not None and cap_int_obs.value > 0)
    if has_cap_int:
        notes.append(f"Capitalized interest detected: {cap_int_obs.value:,.0f} USD ({cap_int_obs.source_tag}).")

    return CashFlowComponentCoverage(
        fiscal_year=fiscal_year,
        components=coverage_components,
        effective_tax_rate=calc_tax_rate,
        effective_tax_rate_status=tax_rate_status,
        capitalized_interest_present=has_cap_int,
        notes=notes
    )
