import math
from typing import Dict, Any, List, Optional
from src.engine.contracts.enums import (
    ValuationProfileEnum,
    ValuationStatusEnum,
    IssueSeverityEnum,
    ConsensusStatusEnum,
)
from src.engine.contracts.consistency import ConsistencyIssue, ConsistencyAuditResult
from src.engine.contracts.valuation_inputs import ValuationInput, GeneralOperatingValuationData
from src.engine.contracts.valuation_results import GeneralOperatingValuationResult

class ConsistencyEngine:
    DEFAULT_TOLERANCES = {
        "ratios": {"abs_tol": 0.001, "rel_tol": 0.0001},
        "monetary": {"abs_tol": 100.0, "rel_tol": 0.0001},
        "per_share": {"abs_tol": 0.01, "rel_tol": 0.0001},
        "probabilities": {"abs_tol": 0.0001, "rel_tol": 0.0},
    }

    @staticmethod
    def is_close(val1: float, val2: float, abs_tol: float, rel_tol: float) -> bool:
        """Evaluates: abs(val1 - val2) <= abs_tol OR abs(val1 - val2) <= rel_tol * max(abs(val1), abs(val2))."""
        diff = abs(val1 - val2)
        if diff <= abs_tol:
            return True
        denom = max(abs(val1), abs(val2))
        if denom > 0 and (diff / denom) <= rel_tol:
            return True
        return False

    @classmethod
    def audit(
        cls,
        val_input: ValuationInput,
        val_res: GeneralOperatingValuationResult,
        rules: Dict[str, Any],
    ) -> ConsistencyAuditResult:
        issues: List[ConsistencyIssue] = list(val_res.issues) # Include pre-existing issues
        tolerances = rules.get("tolerances", cls.DEFAULT_TOLERANCES)
        tol_monetary = tolerances.get("monetary", cls.DEFAULT_TOLERANCES["monetary"])
        tol_per_share = tolerances.get("per_share", cls.DEFAULT_TOLERANCES["per_share"])
        tol_ratios = tolerances.get("ratios", cls.DEFAULT_TOLERANCES["ratios"])

        price = val_input.price_reference.price
        dcf = val_res.dcf

        if dcf is not None:
            # 1. Equity Value = Enterprise Value - Net Debt
            expected_eq = dcf.enterprise_value - dcf.net_debt
            if not cls.is_close(dcf.equity_value, expected_eq, tol_monetary["abs_tol"], tol_monetary["rel_tol"]):
                issues.append(ConsistencyIssue(
                    issue_id="INV_01_EQUITY_VALUE_IDENTITY",
                    severity=IssueSeverityEnum.BLOCKING,
                    engine="ConsistencyEngine",
                    field="dcf.equity_value",
                    message=f"Equity Value ({dcf.equity_value:.2f}) != EV ({dcf.enterprise_value:.2f}) - Net Debt ({dcf.net_debt:.2f})",
                ))

            # 2. Target Price = Equity Value / Shares
            if dcf.shares_projected_at_horizon > 0:
                expected_target = dcf.equity_value / dcf.shares_projected_at_horizon
                if not cls.is_close(dcf.target_price, expected_target, tol_per_share["abs_tol"], tol_per_share["rel_tol"]):
                    issues.append(ConsistencyIssue(
                        issue_id="INV_02_TARGET_PRICE_IDENTITY",
                        severity=IssueSeverityEnum.BLOCKING,
                        engine="ConsistencyEngine",
                        field="dcf.target_price",
                        message=f"Target price ({dcf.target_price:.4f}) != Equity Value / Shares ({expected_target:.4f})",
                    ))

            # 3. Dilución estricta
            applied_dilution = dcf.assumptions.applied_dilution_rate
            if applied_dilution >= 0.0:
                if dcf.shares_projected_at_horizon < dcf.shares_diluted_ttm - tol_per_share["abs_tol"]:
                    issues.append(ConsistencyIssue(
                        issue_id="INV_03_DILUTION_SANITY",
                        severity=IssueSeverityEnum.BLOCKING,
                        engine="ConsistencyEngine",
                        field="dcf.shares_projected_at_horizon",
                        message=f"Shares proyectadas ({dcf.shares_projected_at_horizon:.0f}) menores que Shares TTM ({dcf.shares_diluted_ttm:.0f}) bajo dilución no negativa.",
                    ))
            else:
                allow_buybacks = rules.get("dilution_defaults", {}).get("allow_buybacks", True)
                if not allow_buybacks:
                    issues.append(ConsistencyIssue(
                        issue_id="INV_03_BUYBACK_DISALLOWED",
                        severity=IssueSeverityEnum.BLOCKING,
                        engine="ConsistencyEngine",
                        field="dcf.assumptions.applied_dilution_rate",
                        message="Recompra de acciones no autorizada por valuation_rules.",
                    ))

            # 4. WACC > Crecimiento Terminal con margen de seguridad
            spread = dcf.assumptions.spread_wacc_terminal_growth
            min_spread = rules.get("min_wacc_terminal_growth_spread", 0.01)
            if spread < min_spread:
                issues.append(ConsistencyIssue(
                    issue_id="INV_04_WACC_TERMINAL_SPREAD",
                    severity=IssueSeverityEnum.BLOCKING,
                    engine="ConsistencyEngine",
                    field="dcf.assumptions.spread_wacc_terminal_growth",
                    message=f"Spread WACC - g_terminal ({spread:.4f}) menor al mínimo ({min_spread:.4f}).",
                ))

            # 5. Margin of Safety matemático
            if dcf.target_price > 0 and val_res.margin_of_safety is not None:
                expected_mos = (dcf.target_price - price) / dcf.target_price
                if not cls.is_close(val_res.margin_of_safety, expected_mos, tol_ratios["abs_tol"], tol_ratios["rel_tol"]):
                    issues.append(ConsistencyIssue(
                        issue_id="INV_05_MARGIN_OF_SAFETY_MATH",
                        severity=IssueSeverityEnum.BLOCKING,
                        engine="ConsistencyEngine",
                        field="margin_of_safety",
                        message=f"Margin of safety ({val_res.margin_of_safety:.4f}) no coincide con cálculo matemático ({expected_mos:.4f}).",
                    ))

            # 6. Expected Upside matemático
            if price > 0 and val_res.expected_upside is not None:
                expected_up = (dcf.target_price - price) / price
                if not cls.is_close(val_res.expected_upside, expected_up, tol_ratios["abs_tol"], tol_ratios["rel_tol"]):
                    issues.append(ConsistencyIssue(
                        issue_id="INV_06_EXPECTED_UPSIDE_MATH",
                        severity=IssueSeverityEnum.BLOCKING,
                        engine="ConsistencyEngine",
                        field="expected_upside",
                        message=f"Expected upside ({val_res.expected_upside:.4f}) no coincide con cálculo matemático ({expected_up:.4f}).",
                    ))

            # 7. Terminal Value Share Warning
            if dcf.terminal_value_share > 0.85:
                issues.append(ConsistencyIssue(
                    issue_id="WARN_HIGH_TERMINAL_VALUE_DEPENDENCY",
                    severity=IssueSeverityEnum.WARNING,
                    engine="ConsistencyEngine",
                    field="dcf.terminal_value_share",
                    message=f"Alta dependencia de valor terminal ({dcf.terminal_value_share*100:.1f}% del EV).",
                ))

        # 8. Reverse DCF Sanity
        rev_dcf = val_res.reverse_dcf
        if rev_dcf is not None and rev_dcf.converged:
            target_eq = price * val_input.profile_data.shares_diluted_ttm
            rel_res = rev_dcf.final_residual / max(target_eq, 1.0)
            if rel_res > 0.01:
                issues.append(ConsistencyIssue(
                    issue_id="INV_11_REVERSE_DCF_RESIDUAL_EXCEEDED",
                    severity=IssueSeverityEnum.BLOCKING,
                    engine="ConsistencyEngine",
                    field="reverse_dcf.final_residual",
                    message=f"Reverse DCF marcado como converged pero residuo relativo ({rel_res:.6f}) excede 1%.",
                ))

        # 9. Plausibility Invariants (Economic Coherence)
        plaus = rules.get("plausibility_limits", {})
        max_target_mult_warn = plaus.get("max_target_price_multiple_warning", 10.0)
        max_target_mult_block = plaus.get("max_target_price_multiple_blocking", 50.0)
        min_target_mult_block = plaus.get("min_target_price_multiple_blocking", 0.02)
        
        max_ev_sales_warn = plaus.get("max_ev_to_sales_warning", 50.0)
        max_ev_sales_block = plaus.get("max_ev_to_sales_blocking", 100.0)
        
        max_tv_share_warn = plaus.get("max_terminal_value_share_warning", 0.85)
        max_tv_share_block = plaus.get("max_terminal_value_share_blocking", 0.95)
        
        max_fcf_exp_warn = plaus.get("max_fcf_expansion_warning", 10.0)
        max_fcf_exp_block = plaus.get("max_fcf_expansion_blocking", 20.0)

        if dcf is not None:
            # PLAUS_01: Target Price vs Current Price Scale
            if price > 0:
                target_mult = dcf.target_price / price
                if target_mult > max_target_mult_block or target_mult < min_target_mult_block:
                    issues.append(ConsistencyIssue(
                        issue_id="PLAUS_01_EXTREME_TARGET_PRICE",
                        severity=IssueSeverityEnum.BLOCKING,
                        engine="ConsistencyEngine",
                        field="dcf.target_price",
                        message=f"Target price (${dcf.target_price:,.2f}) es {target_mult:.1f}x el precio actual (${price:,.2f}). Fuera de rango económico verosímil.",
                    ))
                elif target_mult > max_target_mult_warn:
                    issues.append(ConsistencyIssue(
                        issue_id="PLAUS_01_HIGH_TARGET_PRICE_WARNING",
                        severity=IssueSeverityEnum.WARNING,
                        engine="ConsistencyEngine",
                        field="dcf.target_price",
                        message=f"Target price (${dcf.target_price:,.2f}) supera {max_target_mult_warn}x el precio actual (${price:,.2f}).",
                    ))

            # PLAUS_02: Enterprise Value vs Revenue TTM Scale
            rev_ttm = val_input.profile_data.revenue_ttm
            if rev_ttm and rev_ttm > 0:
                ev_sales = dcf.enterprise_value / rev_ttm
                if ev_sales > max_ev_sales_block:
                    issues.append(ConsistencyIssue(
                        issue_id="PLAUS_02_EXTREME_EV_SCALE",
                        severity=IssueSeverityEnum.BLOCKING,
                        engine="ConsistencyEngine",
                        field="dcf.enterprise_value",
                        message=f"Enterprise Value proyectado (${dcf.enterprise_value:,.0f}) es {ev_sales:.1f}x las ventas TTM. Incompatible con magnitudes operativas.",
                    ))
                elif ev_sales > max_ev_sales_warn:
                    issues.append(ConsistencyIssue(
                        issue_id="PLAUS_02_HIGH_EV_SCALE_WARNING",
                        severity=IssueSeverityEnum.WARNING,
                        engine="ConsistencyEngine",
                        field="dcf.enterprise_value",
                        message=f"Enterprise Value proyectado es {ev_sales:.1f}x las ventas TTM.",
                    ))

            # PLAUS_03: Terminal Value Share
            if dcf.terminal_value_share > max_tv_share_block:
                issues.append(ConsistencyIssue(
                    issue_id="PLAUS_03_EXTREME_TERMINAL_VALUE_SHARE",
                    severity=IssueSeverityEnum.BLOCKING,
                    engine="ConsistencyEngine",
                    field="dcf.terminal_value_share",
                    message=f"Dependencia extrema del valor terminal ({dcf.terminal_value_share*100:.1f}% del EV > {max_tv_share_block*100:.0f}% límite). Valoración económicamente inválida.",
                ))
            elif dcf.terminal_value_share > max_tv_share_warn:
                issues.append(ConsistencyIssue(
                    issue_id="PLAUS_03_HIGH_TERMINAL_VALUE_WARNING",
                    severity=IssueSeverityEnum.WARNING,
                    engine="ConsistencyEngine",
                    field="dcf.terminal_value_share",
                    message=f"Alta dependencia de valor terminal ({dcf.terminal_value_share*100:.1f}% del EV).",
                ))

            # PLAUS_04: FCF Expansion Multiple
            base_fcf = dcf.assumptions.fcf_base_amount
            if base_fcf > 0 and dcf.assumptions.annual_projected_fcf:
                final_fcf = dcf.assumptions.annual_projected_fcf[-1]
                fcf_exp = final_fcf / base_fcf
                if fcf_exp > max_fcf_exp_block:
                    issues.append(ConsistencyIssue(
                        issue_id="PLAUS_04_EXTREME_FCF_EXPANSION",
                        severity=IssueSeverityEnum.BLOCKING,
                        engine="ConsistencyEngine",
                        field="dcf.assumptions.annual_projected_fcf",
                        message=f"Expansión implícita extrema de FCF ({fcf_exp:.1f}x respecto a base). Supera límite de plausibilidad de {max_fcf_exp_block}x.",
                    ))
                elif fcf_exp > max_fcf_exp_warn:
                    issues.append(ConsistencyIssue(
                        issue_id="PLAUS_04_HIGH_FCF_EXPANSION_WARNING",
                        severity=IssueSeverityEnum.WARNING,
                        engine="ConsistencyEngine",
                        field="dcf.assumptions.annual_projected_fcf",
                        message=f"Expansión elevada de FCF ({fcf_exp:.1f}x respecto a base).",
                    ))

            # PLAUS_05: Unsustainable Annual Growth Rates
            for yr, rate in enumerate(dcf.assumptions.annual_growth_rates_applied, start=1):
                if rate > 1.00:  # > 100% de crecimiento anual
                    issues.append(ConsistencyIssue(
                        issue_id="PLAUS_05_UNSUSTAINABLE_ANNUAL_GROWTH",
                        severity=IssueSeverityEnum.BLOCKING,
                        engine="ConsistencyEngine",
                        field="dcf.assumptions.annual_growth_rates_applied",
                        message=f"Tasa anual de crecimiento en año {yr} ({rate*100:.1f}%) supera el 100% anual sin autorización. Extrapolación insostenible.",
                    ))
                    break

        # PLAUS_06: Consensus Comparability Check
        if val_input.market_consensus.consensus_status == ConsensusStatusEnum.INVALID_OR_INCOMPARABLE:
            issues.append(ConsistencyIssue(
                issue_id="PLAUS_06_CONSENSUS_INCOMPARABLE",
                severity=IssueSeverityEnum.BLOCKING,
                engine="ConsistencyEngine",
                field="market_consensus.consensus_status",
                message="Estimaciones de consenso marcadas como incompatibles de escala o periodo temporal.",
            ))

        has_blocking = any(i.severity == IssueSeverityEnum.BLOCKING for i in issues)
        is_valid = not has_blocking and val_res.valuation_status in (ValuationStatusEnum.VALIDATED, ValuationStatusEnum.PROVISIONAL)

        return ConsistencyAuditResult(
            is_valid=is_valid,
            has_blocking=has_blocking,
            issues=issues,
        )
