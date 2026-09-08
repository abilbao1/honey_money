"""Fast Valuation Scenarios Adapter v1 (Block 4).

Pure in-memory adapter executing:
- Rule selection for BEAR, BASE, BULL based strictly on valuation_input_role (zero ticker logic).
- Generation of 5-year projected FCFF paths under scenario multipliers and growth rates.
- Computation of scenario WACC, Gordon Growth Terminal Value, explicit PV, and Enterprise Value.
- Preservation of undiscounted scenario projections for entities with missing WACC (MCFT).
- Economic ordering validation: Bear EV < Base EV < Bull EV for fully evaluated entities.
- Non-calculation of Equity Value and strict non-authorization of valuation.
"""

from typing import List, Optional, Dict, Any
from src.engine.contracts.fast_valuation_scenarios import (
    FastValuationScenariosPolicyV1,
    FastScenarioTypeEnum,
    FastScenarioSetStatusEnum,
    FastEnterpriseValueOrderingStatusEnum,
    FastScenarioProjectedYear,
    FastValuationScenario,
    FastValuationScenarioSet,
)
from src.engine.contracts.fast_wacc import FastWaccStatusEnum
from src.engine.loaders.fast_valuation_scenarios_loader import FastValuationScenariosEntityInput


class FastValuationScenariosAdapter:
    def __init__(self, policy: FastValuationScenariosPolicyV1):
        self.policy = policy

    def evaluate(
        self,
        entity_input: FastValuationScenariosEntityInput,
    ) -> FastValuationScenarioSet:
        base = entity_input.fast_valuation_base
        wacc_assessment = entity_input.fast_wacc
        proj_assessment = entity_input.fast_projection

        base_fcff = base.normalized_fcff
        input_role = base.valuation_input_role
        base_wacc = wacc_assessment.wacc
        wacc_status = wacc_assessment.wacc_status

        can_discount = (
            base_wacc is not None
            and wacc_status in [FastWaccStatusEnum.VALID, FastWaccStatusEnum.PROVISIONAL]
        )

        scenarios_dict: Dict[FastScenarioTypeEnum, FastValuationScenario] = {}

        for stype in [FastScenarioTypeEnum.BEAR, FastScenarioTypeEnum.BASE, FastScenarioTypeEnum.BULL]:
            matching = [
                r for r in self.policy.scenario_rules
                if r.valuation_input_role == input_role and r.scenario_type == stype
            ]

            if len(matching) != 1:
                raise ValueError(
                    f"Expected exactly 1 matching rule for role={input_role}, scenario={stype}; "
                    f"found {len(matching)}"
                )

            rule = matching[0]
            scenario_base_fcff = base_fcff * rule.base_fcff_multiplier

            limitations: List[str] = list(base.limitations) + list(rule.limitations)
            blocking_reasons: List[str] = []

            # 1. Projections
            projected_years: List[FastScenarioProjectedYear] = []
            current_opening = scenario_base_fcff
            pv_explicit_period: Optional[float] = 0.0 if can_discount else None

            if can_discount:
                scenario_wacc = base_wacc + rule.wacc_offset
            else:
                scenario_wacc = None

            for yr_idx in range(1, self.policy.projection_horizon_years + 1):
                rate = rule.growth_path[yr_idx - 1]
                projected = current_opening * (1.0 + rate)

                if can_discount and scenario_wacc > 0:
                    df = 1.0 / ((1.0 + scenario_wacc) ** yr_idx)
                    pv = projected * df
                    pv_explicit_period += pv
                else:
                    df = None
                    pv = None

                py = FastScenarioProjectedYear(
                    projection_year=yr_idx,
                    growth_rate=rate,
                    opening_fcff=current_opening,
                    projected_fcff=projected,
                    discount_factor=df,
                    present_value_fcff=pv,
                )
                projected_years.append(py)
                current_opening = projected

            # 2. Terminal Value & EV
            if can_discount:
                spread = scenario_wacc - rule.terminal_growth_rate
                if scenario_wacc <= 0:
                    terminal_value = None
                    pv_terminal = None
                    ev = None
                    projection_status = "PROVISIONAL"
                    discounting_status = "INVALID"
                    terminal_value_status = "INVALID"
                    enterprise_value_status = "INVALID"
                    scenario_status = "INVALID"
                    blocking_reasons.append("INVALID_SCENARIO_WACC_NON_POSITIVE")
                elif rule.terminal_growth_rate >= scenario_wacc:
                    terminal_value = None
                    pv_terminal = None
                    ev = None
                    projection_status = "PROVISIONAL"
                    discounting_status = "PROVISIONAL"
                    terminal_value_status = "INVALID"
                    enterprise_value_status = "INVALID"
                    scenario_status = "INVALID"
                    blocking_reasons.append("INVALID_TERMINAL_GROWTH_GTE_WACC")
                elif spread < self.policy.minimum_wacc_terminal_spread:
                    terminal_value = None
                    pv_terminal = None
                    ev = None
                    projection_status = "PROVISIONAL"
                    discounting_status = "PROVISIONAL"
                    terminal_value_status = "INVALID"
                    enterprise_value_status = "INVALID"
                    scenario_status = "INVALID"
                    blocking_reasons.append("INVALID_SPREAD_LESS_THAN_MINIMUM")
                else:
                    final_fcff = projected_years[-1].projected_fcff
                    term_fcff = final_fcff * (1.0 + rule.terminal_growth_rate)
                    terminal_value = term_fcff / spread
                    pv_terminal = terminal_value / ((1.0 + scenario_wacc) ** self.policy.projection_horizon_years)
                    ev = pv_explicit_period + pv_terminal
                    projection_status = "PROVISIONAL"
                    discounting_status = "PROVISIONAL"
                    terminal_value_status = "PROVISIONAL"
                    enterprise_value_status = "PROVISIONAL"
                    scenario_status = "PROVISIONAL"
            else:
                terminal_value = None
                pv_terminal = None
                pv_explicit_period = None
                ev = None
                projection_status = "PROVISIONAL_UNDISCOUNTED"
                discounting_status = "INSUFFICIENT_DATA"
                terminal_value_status = "INSUFFICIENT_DATA"
                enterprise_value_status = "INSUFFICIENT_DATA"
                scenario_status = "INSUFFICIENT_DATA"
                blocking_reasons.append("BLOCKED_MISSING_WACC_FROM_UPSTREAM")

            evidence_refs = [
                {
                    "entity": entity_input.ticker,
                    "role": "FAST_PROJECTION",
                    "reference": entity_input.fast_projection_reference,
                    "filesystem_sha256": entity_input.fast_projection_filesystem_sha256,
                    "canonical_hash": entity_input.fast_projection_canonical_hash,
                },
                {
                    "entity": entity_input.ticker,
                    "role": "FAST_WACC",
                    "reference": entity_input.fast_wacc_reference,
                    "filesystem_sha256": entity_input.fast_wacc_filesystem_sha256,
                    "canonical_hash": entity_input.fast_wacc_canonical_hash,
                },
            ]

            scen = FastValuationScenario(
                scenario_type=stype,
                source_projection_reference=entity_input.fast_projection_reference,
                source_projection_hash=entity_input.fast_projection_canonical_hash,
                source_wacc_reference=entity_input.fast_wacc_reference,
                source_wacc_hash=entity_input.fast_wacc_canonical_hash,
                valuation_input_role=input_role,
                base_fcff=base_fcff,
                base_fcff_multiplier=rule.base_fcff_multiplier,
                scenario_base_fcff=scenario_base_fcff,
                growth_path=rule.growth_path,
                projected_years=projected_years,
                base_wacc=base_wacc,
                wacc_offset=rule.wacc_offset,
                scenario_wacc=scenario_wacc,
                terminal_growth_rate=rule.terminal_growth_rate,
                terminal_value=terminal_value,
                present_value_terminal=pv_terminal,
                present_value_explicit_period=pv_explicit_period,
                enterprise_value=ev,
                projection_status=projection_status,
                discounting_status=discounting_status,
                terminal_value_status=terminal_value_status,
                enterprise_value_status=enterprise_value_status,
                scenario_status=scenario_status,
                dilution_assumption_status="NOT_MODELED",
                financing_assumption_status="NOT_REQUIRED_FOR_ENTERPRISE_VALUE",
                rule_id=rule.rule_id,
                rule_version=rule.rule_version,
                limitations=limitations,
                blocking_reasons=blocking_reasons,
                evidence_references=evidence_refs,
            )
            scenarios_dict[stype] = scen

        bear_scen = scenarios_dict[FastScenarioTypeEnum.BEAR]
        base_scen = scenarios_dict[FastScenarioTypeEnum.BASE]
        bull_scen = scenarios_dict[FastScenarioTypeEnum.BULL]

        # 3. Scenario set status and Economic Ordering check
        if (
            bear_scen.scenario_status == "PROVISIONAL"
            and base_scen.scenario_status == "PROVISIONAL"
            and bull_scen.scenario_status == "PROVISIONAL"
        ):
            if bear_scen.enterprise_value < base_scen.enterprise_value < bull_scen.enterprise_value:
                ordering_status = FastEnterpriseValueOrderingStatusEnum.VERIFIED
                set_status = FastScenarioSetStatusEnum.PROVISIONAL
            else:
                ordering_status = FastEnterpriseValueOrderingStatusEnum.ORDERING_VIOLATED
                set_status = FastScenarioSetStatusEnum.INVALID
        elif any(s.scenario_status == "INVALID" for s in [bear_scen, base_scen, bull_scen]):
            ordering_status = FastEnterpriseValueOrderingStatusEnum.INVALID
            set_status = FastScenarioSetStatusEnum.INVALID
        else:
            ordering_status = FastEnterpriseValueOrderingStatusEnum.NOT_EVALUATED_MISSING_WACC
            set_status = FastScenarioSetStatusEnum.INSUFFICIENT_DATA

        scenario_set = FastValuationScenarioSet(
            ticker=entity_input.ticker,
            cik=entity_input.cik,
            legal_name=entity_input.legal_name,
            currency=entity_input.currency,
            bear=bear_scen,
            base=base_scen,
            bull=bull_scen,
            scenario_set_status=set_status,
            enterprise_value_ordering_status=ordering_status,
            valuation_authorization_status="NOT_AUTHORIZED",
            dcf_connection_status="PREPARED_NOT_AUTHORIZED",
            equity_value="NOT_CALCULATED",
            equity_value_per_share="NOT_CALCULATED",
            artifact_content_hash=None,
        )

        canonical_hash = scenario_set.compute_canonical_content_hash()
        scenario_set.artifact_content_hash = canonical_hash
        return scenario_set
