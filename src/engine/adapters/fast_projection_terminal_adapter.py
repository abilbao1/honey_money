"""Fast Projection & Terminal Value Adapter v1 (Block 3).

Pure in-memory adapter executing:
- Selection of declared provisional growth path via typed rules (zero ticker logic).
- Explicit 5-year FCFF projection path with opening_fcff, growth_rate, and projected_fcff.
- Discounting of explicit flows and Gordon Growth Terminal Value when WACC is available.
- Graceful handling of missing WACC (preserves undiscounted 5Y projection, sets EV and TV to None).
- 3x3 sensitivity grid across WACC and Terminal Growth offsets with independent validity checks.
- Component-separated statuses (projection, discounting, terminal value, enterprise value, sensitivity).
- Strict enforcement: equity_value and equity_value_per_share remain NOT_CALCULATED.
- Strict authorization gates: valuation_authorization_status = NOT_AUTHORIZED, dcf_connection_status = PREPARED_NOT_AUTHORIZED.
"""

from typing import List, Optional, Dict, Any
from src.engine.contracts.fast_projection_terminal import (
    FastProjectionPolicyV1,
    FastProjectionStatusEnum,
    FastDiscountingStatusEnum,
    FastTerminalValueStatusEnum,
    FastEnterpriseValueStatusEnum,
    FastSensitivityStatusEnum,
    FastGrowthSourceEnum,
    FastTerminalValueMethodEnum,
    FastProjectedFcffYear,
    FastExplicitProjection,
    FastTerminalValue,
    FastEnterpriseValue,
    FastValuationSensitivityCell,
    FastValuationSensitivityGrid,
    FastProjectionTerminalAssessment,
)
from src.engine.contracts.fast_wacc import FastWaccStatusEnum
from src.engine.loaders.fast_projection_terminal_loader import FastProjectionTerminalEntityInput


class FastProjectionTerminalAdapter:
    def __init__(self, policy: FastProjectionPolicyV1):
        self.policy = policy

    def evaluate(
        self,
        entity_input: FastProjectionTerminalEntityInput,
    ) -> FastProjectionTerminalAssessment:
        base = entity_input.fast_valuation_base
        wacc_assessment = entity_input.fast_wacc

        limitations: List[str] = list(base.limitations)
        blocking_reasons: List[str] = []

        # 1. Match growth path rule from policy by source_valuation_input_role (zero ticker logic)
        input_role = base.valuation_input_role
        matching_rules = [
            r for r in self.policy.growth_path_rules
            if r.source_valuation_input_role == input_role
        ]

        if len(matching_rules) == 0:
            growth_rule = None
            growth_path = [0.0] * self.policy.projection_horizon_years
            growth_source = FastGrowthSourceEnum.INSUFFICIENT_DATA
            growth_rule_id = "NONE"
            rule_limitations = []
            projection_status = FastProjectionStatusEnum.INSUFFICIENT_DATA
            blocking_reasons.append(f"BLOCKED_NO_MATCHING_GROWTH_RULE_FOR_ROLE_{input_role}")
        elif len(matching_rules) > 1:
            growth_rule = None
            growth_path = [0.0] * self.policy.projection_horizon_years
            growth_source = FastGrowthSourceEnum.INSUFFICIENT_DATA
            growth_rule_id = "MULTIPLE"
            rule_limitations = []
            projection_status = FastProjectionStatusEnum.INVALID
            blocking_reasons.append(f"INVALID_MULTIPLE_MATCHING_GROWTH_RULES_FOR_ROLE_{input_role}")
        else:
            growth_rule = matching_rules[0]
            growth_path = growth_rule.growth_path
            growth_source = growth_rule.growth_source
            growth_rule_id = growth_rule.rule_id
            rule_limitations = growth_rule.limitations
            limitations.extend(rule_limitations)

        # 2. Check discounting feasibility
        wacc = wacc_assessment.wacc
        wacc_status = wacc_assessment.wacc_status

        can_discount = (
            wacc is not None
            and wacc_status in [FastWaccStatusEnum.VALID, FastWaccStatusEnum.PROVISIONAL]
        )

        if len(matching_rules) == 1:
            if can_discount:
                projection_status = FastProjectionStatusEnum.PROVISIONAL
                discounting_status = FastDiscountingStatusEnum.PROVISIONAL
            else:
                projection_status = FastProjectionStatusEnum.PROVISIONAL_UNDISCOUNTED
                discounting_status = FastDiscountingStatusEnum.INSUFFICIENT_DATA
                if "BLOCKED_MISSING_WACC_FROM_UPSTREAM" not in blocking_reasons:
                    blocking_reasons.append("BLOCKED_MISSING_WACC_FROM_UPSTREAM")
        else:
            discounting_status = FastDiscountingStatusEnum.INVALID

        # 3. Explicit Annual Projections
        annual_projections: List[FastProjectedFcffYear] = []
        base_fcff = base.normalized_fcff
        current_opening = base_fcff
        pv_explicit_fcff_sum: Optional[float] = 0.0 if can_discount else None

        for year_idx in range(1, self.policy.projection_horizon_years + 1):
            rate = growth_path[year_idx - 1]
            projected = current_opening * (1.0 + rate)

            if can_discount:
                df = 1.0 / ((1.0 + wacc) ** year_idx)
                pv = projected * df
                pv_explicit_fcff_sum += pv
            else:
                df = None
                pv = None

            item = FastProjectedFcffYear(
                projection_year=year_idx,
                growth_rate=rate,
                opening_fcff=current_opening,
                projected_fcff=projected,
                currency=entity_input.currency,
                growth_source=growth_source,
                projection_status=projection_status,
                discount_factor=df,
                present_value_fcff=pv,
            )
            annual_projections.append(item)
            current_opening = projected

        explicit_projection = FastExplicitProjection(
            projection_horizon_years=self.policy.projection_horizon_years,
            base_fcff=base_fcff,
            currency=entity_input.currency,
            growth_source=growth_source,
            growth_rule_id=growth_rule_id,
            annual_projections=annual_projections,
            pv_explicit_fcff_sum=pv_explicit_fcff_sum,
            projection_status=projection_status,
            discounting_status=discounting_status,
        )

        # 4. Terminal Value
        terminal_growth_rate = self.policy.terminal_growth_rate
        terminal_limitations: List[str] = [
            f"Terminal value evaluated using Gordon Growth with constant g={terminal_growth_rate*100:.2f}%."
        ]
        terminal_blocking: List[str] = []

        if not can_discount:
            terminal_fcff = None
            terminal_value = None
            pv_terminal_value = None
            spread = None
            terminal_value_status = FastTerminalValueStatusEnum.INSUFFICIENT_DATA
            terminal_blocking.append("BLOCKED_MISSING_WACC_FROM_UPSTREAM")
        else:
            spread = wacc - terminal_growth_rate
            if terminal_growth_rate >= wacc:
                terminal_fcff = None
                terminal_value = None
                pv_terminal_value = None
                terminal_value_status = FastTerminalValueStatusEnum.INVALID
                terminal_blocking.append("INVALID_TERMINAL_GROWTH_GTE_WACC")
                blocking_reasons.append("INVALID_TERMINAL_GROWTH_GTE_WACC")
            elif spread < self.policy.minimum_wacc_terminal_spread:
                terminal_fcff = None
                terminal_value = None
                pv_terminal_value = None
                terminal_value_status = FastTerminalValueStatusEnum.INVALID
                terminal_blocking.append("INVALID_SPREAD_LESS_THAN_MINIMUM")
                blocking_reasons.append("INVALID_SPREAD_LESS_THAN_MINIMUM")
            else:
                final_projected_fcff = annual_projections[-1].projected_fcff
                terminal_fcff = final_projected_fcff * (1.0 + terminal_growth_rate)
                terminal_value = terminal_fcff / spread
                pv_terminal_value = terminal_value / ((1.0 + wacc) ** self.policy.projection_horizon_years)
                terminal_value_status = FastTerminalValueStatusEnum.PROVISIONAL

        # 5. Enterprise Value
        ev_limitations: List[str] = [
            "Provisional Enterprise Value synthesized from explicit 5Y FCFF path and Gordon Growth Terminal Value. Not authorized for investment execution."
        ]
        ev_blocking: List[str] = []

        if terminal_value_status == FastTerminalValueStatusEnum.PROVISIONAL and pv_explicit_fcff_sum is not None:
            enterprise_value = pv_explicit_fcff_sum + pv_terminal_value
            enterprise_value_status = FastEnterpriseValueStatusEnum.PROVISIONAL
            tv_share = pv_terminal_value / enterprise_value if enterprise_value > 0 else None
        else:
            enterprise_value = None
            enterprise_value_status = FastEnterpriseValueStatusEnum.INSUFFICIENT_DATA if not can_discount else FastEnterpriseValueStatusEnum.INVALID
            tv_share = None
            if not can_discount:
                ev_blocking.append("BLOCKED_MISSING_WACC_FROM_UPSTREAM")

        fast_terminal_value = FastTerminalValue(
            terminal_method=FastTerminalValueMethodEnum.GORDON_GROWTH,
            terminal_growth_rate=terminal_growth_rate,
            terminal_fcff=terminal_fcff,
            wacc_used=wacc if can_discount else None,
            spread_wacc_terminal_growth=spread,
            terminal_value=terminal_value,
            present_value_terminal=pv_terminal_value,
            terminal_value_share_of_ev=tv_share,
            terminal_value_status=terminal_value_status,
            limitations=terminal_limitations,
            blocking_reasons=terminal_blocking,
        )

        fast_enterprise_value = FastEnterpriseValue(
            enterprise_value=enterprise_value,
            pv_explicit_fcff=pv_explicit_fcff_sum,
            pv_terminal_value=pv_terminal_value,
            currency=entity_input.currency,
            enterprise_value_status=enterprise_value_status,
            limitations=ev_limitations,
            blocking_reasons=ev_blocking,
        )

        # 6. Sensitivity Grid (3x3)
        if not can_discount:
            sensitivity_grid = None
            sensitivity_status = FastSensitivityStatusEnum.NOT_CALCULATED_MISSING_WACC
        else:
            sensitivity_cells: List[FastValuationSensitivityCell] = []
            final_fcff = annual_projections[-1].projected_fcff

            for w_off in self.policy.wacc_sensitivity_offsets:
                for g_off in self.policy.terminal_growth_sensitivity_offsets:
                    cell_wacc = wacc + w_off
                    cell_g = terminal_growth_rate + g_off
                    cell_spread = cell_wacc - cell_g

                    if cell_g >= cell_wacc:
                        cell = FastValuationSensitivityCell(
                            wacc=cell_wacc,
                            wacc_offset=w_off,
                            terminal_growth=cell_g,
                            terminal_growth_offset=g_off,
                            spread=cell_spread,
                            status="INVALID",
                            enterprise_value=None,
                            pv_explicit_fcff=None,
                            pv_terminal_value=None,
                            invalidation_reason="TERMINAL_GROWTH_GTE_WACC",
                        )
                    elif cell_spread < self.policy.minimum_wacc_terminal_spread:
                        cell = FastValuationSensitivityCell(
                            wacc=cell_wacc,
                            wacc_offset=w_off,
                            terminal_growth=cell_g,
                            terminal_growth_offset=g_off,
                            spread=cell_spread,
                            status="INVALID",
                            enterprise_value=None,
                            pv_explicit_fcff=None,
                            pv_terminal_value=None,
                            invalidation_reason="SPREAD_LESS_THAN_MINIMUM",
                        )
                    else:
                        cell_pv_explicit = sum(
                            proj.projected_fcff / ((1.0 + cell_wacc) ** proj.projection_year)
                            for proj in annual_projections
                        )
                        cell_term_fcff = final_fcff * (1.0 + cell_g)
                        cell_tv = cell_term_fcff / cell_spread
                        cell_pv_tv = cell_tv / ((1.0 + cell_wacc) ** self.policy.projection_horizon_years)
                        cell_ev = cell_pv_explicit + cell_pv_tv

                        cell = FastValuationSensitivityCell(
                            wacc=cell_wacc,
                            wacc_offset=w_off,
                            terminal_growth=cell_g,
                            terminal_growth_offset=g_off,
                            spread=cell_spread,
                            status="CALCULATED",
                            enterprise_value=cell_ev,
                            pv_explicit_fcff=cell_pv_explicit,
                            pv_terminal_value=cell_pv_tv,
                            invalidation_reason=None,
                        )
                    sensitivity_cells.append(cell)

            sensitivity_grid = FastValuationSensitivityGrid(
                wacc_offsets=self.policy.wacc_sensitivity_offsets,
                terminal_growth_offsets=self.policy.terminal_growth_sensitivity_offsets,
                grid_dimension="3x3",
                cells=sensitivity_cells,
                sensitivity_status=FastSensitivityStatusEnum.CALCULATED,
            )
            sensitivity_status = FastSensitivityStatusEnum.CALCULATED

        # Build evidence references
        evidence_references = [
            {
                "entity": entity_input.ticker,
                "role": "FAST_VALUATION_BASE",
                "reference": entity_input.fast_valuation_base_reference,
                "filesystem_sha256": entity_input.fast_valuation_base_filesystem_sha256,
                "canonical_hash": entity_input.fast_valuation_base_canonical_hash,
            },
            {
                "entity": entity_input.ticker,
                "role": "FAST_WACC",
                "reference": entity_input.fast_wacc_reference,
                "filesystem_sha256": entity_input.fast_wacc_filesystem_sha256,
                "canonical_hash": entity_input.fast_wacc_canonical_hash,
            },
        ]

        assessment = FastProjectionTerminalAssessment(
            ticker=entity_input.ticker,
            cik=entity_input.cik,
            legal_name=entity_input.legal_name,
            currency=entity_input.currency,
            source_fast_valuation_base_reference=entity_input.fast_valuation_base_reference,
            source_fast_valuation_base_hash=entity_input.fast_valuation_base_canonical_hash,
            source_fast_wacc_reference=entity_input.fast_wacc_reference,
            source_fast_wacc_hash=entity_input.fast_wacc_canonical_hash,
            projection_status=projection_status,
            discounting_status=discounting_status,
            terminal_value_status=terminal_value_status,
            enterprise_value_status=enterprise_value_status,
            sensitivity_status=sensitivity_status,
            explicit_projection=explicit_projection,
            terminal_value=fast_terminal_value,
            enterprise_value=fast_enterprise_value,
            sensitivity_grid=sensitivity_grid,
            equity_value="NOT_CALCULATED",
            equity_value_per_share="NOT_CALCULATED",
            valuation_authorization_status="NOT_AUTHORIZED",
            dcf_connection_status="PREPARED_NOT_AUTHORIZED",
            limitations=limitations,
            blocking_reasons=blocking_reasons,
            evidence_references=evidence_references,
            artifact_content_hash=None,
        )

        canonical_hash = assessment.compute_canonical_content_hash()
        assessment.artifact_content_hash = canonical_hash
        return assessment
