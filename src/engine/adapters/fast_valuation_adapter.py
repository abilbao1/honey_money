"""Fast Valuation Adapter v1 (Block 5).

Pure in-memory adapter executing:
- Enterprise Value to Equity Value bridge via short-form net debt.
- Equity Value per Share based on audited diluted shares outstanding.
- Construction of Valuation Range (Low, Mid, High).
- Comparison with observed market price to compute implied scenario returns.
- Final valuation classification: PROVISIONAL for MSFT, INSUFFICIENT_DATA for MCFT.
- FAST Consumption Eligibility authorization (FAST_ANALYSIS_PROVISIONAL vs NOT_AUTHORIZED).
- Strict non-authorization of investment decisions.
- Zero ticker-specific logic.
"""

from typing import List, Optional, Dict, Any
from src.engine.contracts.fast_valuation_authorization import (
    FastValuationAuthorizationPolicyV1,
    FastValuationStatusEnum,
    FastConsumptionEligibilityEnum,
    InvestmentDecisionAuthorizationEnum,
    ValuationRangeStatusEnum,
    MarketComparisonStatusEnum,
    ScenarioOrderingStatusEnum,
    FastScenarioEquityValue,
    FastValuationRange,
    FastMarketComparison,
    FastValuationAssessment,
)
from src.engine.loaders.fast_valuation_loader import FastValuationEntityInput


class FastValuationAdapter:
    def __init__(self, policy: FastValuationAuthorizationPolicyV1):
        self.policy = policy

    def evaluate(
        self,
        entity_input: FastValuationEntityInput,
    ) -> FastValuationAssessment:
        base = entity_input.fast_valuation_base
        bridge = entity_input.capital_structure_bridge
        cap = entity_input.capital_structure_input
        scen_set = entity_input.fast_scenarios

        net_debt = bridge.net_debt
        shares_item = cap.diluted_shares_outstanding
        diluted_shares = shares_item.value if shares_item else None
        market_price = entity_input.market_price

        limitations: List[str] = list(base.limitations)
        blocking_reasons: List[str] = []

        # 1. Evaluate each scenario
        scenarios_equity: Dict[str, FastScenarioEquityValue] = {}

        for stype, scen in [("BEAR", scen_set.bear), ("BASE", scen_set.base), ("BULL", scen_set.bull)]:
            ev = scen.enterprise_value

            if ev is not None and net_debt is not None:
                eq_val = ev - net_debt
                bridge_basis = "NET_DEBT_SHORT_FORM"

                if diluted_shares is not None and diluted_shares > 0:
                    eq_per_share = eq_val / diluted_shares
                    if market_price is not None and market_price > 0:
                        implied_ret = eq_per_share / market_price - 1.0
                    else:
                        implied_ret = None
                else:
                    eq_per_share = None
                    implied_ret = None

                scen_eq = FastScenarioEquityValue(
                    scenario_type=stype,
                    enterprise_value=ev,
                    bridge_calculation_basis=bridge_basis,
                    net_debt=net_debt,
                    equity_value=eq_val,
                    diluted_shares_outstanding=diluted_shares,
                    equity_value_per_share=eq_per_share,
                    market_price=market_price,
                    implied_return=implied_ret,
                    currency=entity_input.currency,
                    calculation_status="PROVISIONAL",
                    limitations=[
                        "Short-form net debt bridge utilized; short-term investments and non-operating assets unresolved."
                    ],
                    blocking_reasons=[],
                )
            else:
                scen_blocking: List[str] = []
                if ev is None:
                    scen_blocking.append("MISSING_ENTERPRISE_VALUE")
                if net_debt is None:
                    scen_blocking.append("MISSING_NET_DEBT")
                if diluted_shares is None:
                    scen_blocking.append("MISSING_DILUTED_SHARES")

                scen_eq = FastScenarioEquityValue(
                    scenario_type=stype,
                    enterprise_value=None,
                    bridge_calculation_basis=None,
                    net_debt=None,
                    equity_value=None,
                    diluted_shares_outstanding=diluted_shares,
                    equity_value_per_share=None,
                    market_price=market_price,
                    implied_return=None,
                    currency=entity_input.currency,
                    calculation_status="INSUFFICIENT_DATA",
                    limitations=[],
                    blocking_reasons=scen_blocking,
                )
            scenarios_equity[stype] = scen_eq

        bear_eq = scenarios_equity["BEAR"]
        base_eq = scenarios_equity["BASE"]
        bull_eq = scenarios_equity["BULL"]

        # 2. Valuation Range
        if (
            bear_eq.equity_value_per_share is not None
            and base_eq.equity_value_per_share is not None
            and bull_eq.equity_value_per_share is not None
        ):
            low = bear_eq.equity_value_per_share
            mid = base_eq.equity_value_per_share
            high = bull_eq.equity_value_per_share

            if low < mid < high:
                ordering_status = ScenarioOrderingStatusEnum.VERIFIED
            else:
                ordering_status = ScenarioOrderingStatusEnum.ORDERING_VIOLATED

            val_range = FastValuationRange(
                valuation_range_low=low,
                valuation_range_mid=mid,
                valuation_range_high=high,
                currency=entity_input.currency,
                valuation_range_status=ValuationRangeStatusEnum.CALCULATED,
                ordering_status=ordering_status,
            )
        else:
            val_range = FastValuationRange(
                valuation_range_low=None,
                valuation_range_mid=None,
                valuation_range_high=None,
                currency=entity_input.currency,
                valuation_range_status=ValuationRangeStatusEnum.NOT_CALCULATED,
                ordering_status=ScenarioOrderingStatusEnum.NOT_EVALUATED,
            )

        # 3. Market Comparison
        if (
            val_range.valuation_range_status == ValuationRangeStatusEnum.CALCULATED
            and market_price is not None
            and market_price > 0
        ):
            market_comp = FastMarketComparison(
                market_price=market_price,
                market_data_date=entity_input.market_data_date,
                currency=entity_input.currency,
                bear_implied_return=bear_eq.implied_return,
                base_implied_return=base_eq.implied_return,
                bull_implied_return=bull_eq.implied_return,
                market_comparison_status=MarketComparisonStatusEnum.PROVISIONAL,
                limitations=[
                    "Observed market comparison is provisional due to differing cutoff dates and provisional valuation inputs; does not constitute a trade or investment recommendation."
                ],
            )
        else:
            market_comp = FastMarketComparison(
                market_price=market_price,
                market_data_date=entity_input.market_data_date,
                currency=entity_input.currency,
                bear_implied_return=None,
                base_implied_return=None,
                bull_implied_return=None,
                market_comparison_status=MarketComparisonStatusEnum.NOT_CALCULATED,
                limitations=[],
            )

        # 4. Final Classification & Consumption Eligibility
        has_ev = all(s.enterprise_value is not None for s in [bear_eq, base_eq, bull_eq])
        has_eq = all(s.equity_value is not None for s in [bear_eq, base_eq, bull_eq])
        has_ps = all(s.equity_value_per_share is not None for s in [bear_eq, base_eq, bull_eq])

        if has_ev and has_eq and has_ps and val_range.ordering_status == ScenarioOrderingStatusEnum.VERIFIED:
            valuation_status = FastValuationStatusEnum.PROVISIONAL
            consumption_eligibility = FastConsumptionEligibilityEnum.FAST_ANALYSIS_PROVISIONAL
            limitations.append(
                "Valuation classified as PROVISIONAL due to provisional WACC, declared provisional scenario parameters, and short-form net debt bridge."
            )
        else:
            valuation_status = FastValuationStatusEnum.INSUFFICIENT_DATA
            consumption_eligibility = FastConsumptionEligibilityEnum.NOT_AUTHORIZED
            if entity_input.fast_wacc.wacc is None:
                blocking_reasons.append("MISSING_WACC")
            if not has_ev:
                blocking_reasons.append("MISSING_ENTERPRISE_VALUE")
            if cap.total_debt is None or cap.total_debt.value is None:
                blocking_reasons.append("MISSING_TOTAL_DEBT")
            if net_debt is None:
                blocking_reasons.append("MISSING_NET_DEBT")
            if diluted_shares is None:
                blocking_reasons.append("MISSING_DILUTED_SHARES")

        evidence_refs = [
            {
                "entity": entity_input.ticker,
                "role": "FAST_VALUATION_BASE",
                "reference": entity_input.fast_valuation_base_reference,
                "canonical_hash": entity_input.fast_valuation_base_canonical_hash,
            },
            {
                "entity": entity_input.ticker,
                "role": "CAPITAL_STRUCTURE_BRIDGE",
                "reference": entity_input.capital_structure_bridge_reference,
                "canonical_hash": entity_input.capital_structure_bridge_canonical_hash,
            },
            {
                "entity": entity_input.ticker,
                "role": "FAST_WACC",
                "reference": entity_input.fast_wacc_reference,
                "canonical_hash": entity_input.fast_wacc_canonical_hash,
            },
            {
                "entity": entity_input.ticker,
                "role": "FAST_PROJECTION",
                "reference": entity_input.fast_projection_reference,
                "canonical_hash": entity_input.fast_projection_canonical_hash,
            },
            {
                "entity": entity_input.ticker,
                "role": "FAST_SCENARIOS",
                "reference": entity_input.fast_scenarios_reference,
                "canonical_hash": entity_input.fast_scenarios_canonical_hash,
            },
        ]

        assessment = FastValuationAssessment(
            ticker=entity_input.ticker,
            cik=entity_input.cik,
            legal_name=entity_input.legal_name,
            currency=entity_input.currency,
            source_foundation_reference=entity_input.fast_valuation_base_reference,
            source_foundation_hash=entity_input.fast_valuation_base_canonical_hash,
            source_wacc_reference=entity_input.fast_wacc_reference,
            source_wacc_hash=entity_input.fast_wacc_canonical_hash,
            source_projection_reference=entity_input.fast_projection_reference,
            source_projection_hash=entity_input.fast_projection_canonical_hash,
            source_scenario_reference=entity_input.fast_scenarios_reference,
            source_scenario_hash=entity_input.fast_scenarios_canonical_hash,
            bear=bear_eq,
            base=base_eq,
            bull=bull_eq,
            valuation_range=val_range,
            market_comparison=market_comp,
            valuation_status=valuation_status,
            fast_consumption_eligibility=consumption_eligibility,
            investment_decision_authorization=InvestmentDecisionAuthorizationEnum.NOT_AUTHORIZED,
            limitations=limitations,
            blocking_reasons=blocking_reasons,
            evidence_references=evidence_refs,
            artifact_content_hash=None,
        )

        canonical_hash = assessment.compute_canonical_content_hash()
        assessment.artifact_content_hash = canonical_hash
        return assessment
