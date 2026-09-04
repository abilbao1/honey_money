import math
from typing import Dict, Any, Optional, List, Tuple
from src.engine.contracts.enums import (
    ValuationProfileEnum,
    CalculationStatusEnum,
    ValuationStatusEnum,
    ScoreStatusEnum,
    IssueSeverityEnum,
    FcfBaseTypeEnum,
    RequestedFcfBasisEnum,
    FcfBasisStatusEnum,
    ReverseDcfStatusEnum,
    MultiplesStatusEnum,
    GrowthMethodEnum,
    WaccSourceTypeEnum,
    FcfNormalizationStatusEnum,
    DiscountRateBasisEnum,
)
from src.engine.contracts.consistency import ConsistencyIssue
from src.engine.contracts.valuation_inputs import (
    ValuationInput,
    GeneralOperatingValuationData,
    GrowthHypothesis,
)
from src.engine.contracts.valuation_results import (
    DcfAssumptions,
    DcfExecutionResult,
    ReverseDcfFixedVariables,
    ReverseDcfResult,
    MultiplesSnapshot,
    GeneralOperatingValuationResult,
)
from src.engine.profiles.base import BaseValuationProfile

class GeneralOperatingProfileExecutor(BaseValuationProfile):
    def execute(
        self,
        val_input: ValuationInput,
        rules: Dict[str, Any],
    ) -> GeneralOperatingValuationResult:
        issues: List[ConsistencyIssue] = []

        # 1. Validar tipo de datos de entrada
        profile_data = val_input.profile_data
        if not isinstance(profile_data, GeneralOperatingValuationData):
            issues.append(ConsistencyIssue(
                issue_id="ERR_INVALID_PROFILE_DATA_TYPE",
                severity=IssueSeverityEnum.BLOCKING,
                engine="ValuationEngine",
                field="profile_data",
                message="Expected GeneralOperatingValuationData for GENERAL_OPERATING_COMPANY profile.",
            ))
            return GeneralOperatingValuationResult(
                calculation_status=CalculationStatusEnum.INVALID,
                valuation_status=ValuationStatusEnum.INVALID,
                status=ValuationStatusEnum.INVALID,
                multiples=MultiplesSnapshot(status=MultiplesStatusEnum.NOT_AVAILABLE),
                issues=issues,
            )

        # 2. Validación de reconciliación de Market Cap vs Price * Shares
        if profile_data.market_cap_reconciliation and not profile_data.market_cap_reconciliation.is_reconciled:
            rec = profile_data.market_cap_reconciliation
            issues.append(ConsistencyIssue(
                issue_id="ERR_MARKET_CAP_RECONCILIATION_FAILED",
                severity=IssueSeverityEnum.BLOCKING,
                engine="ValuationEngine",
                field="market_cap_reconciliation",
                message=(
                    f"Market Cap reconciliada (${rec.reconciled_market_cap:,.0f}) difiere de la reportada "
                    f"(${rec.original_market_cap:,.0f}) en {rec.discrepancy_rel*100:.2f}%. Supera tolerancia."
                ),
            ))

        price = val_input.price_reference.price
        if price is None or price <= 0:
            issues.append(ConsistencyIssue(
                issue_id="ERR_INVALID_PRICE",
                severity=IssueSeverityEnum.BLOCKING,
                engine="ValuationEngine",
                field="price_reference.price",
                message="Precio de referencia ausente o no positivo. Valoración inviable.",
            ))
            return GeneralOperatingValuationResult(
                calculation_status=CalculationStatusEnum.NOT_RUN,
                valuation_status=ValuationStatusEnum.INSUFFICIENT_DATA,
                status=ValuationStatusEnum.INSUFFICIENT_DATA,
                multiples=MultiplesSnapshot(status=MultiplesStatusEnum.NOT_AVAILABLE),
                issues=issues,
            )

        if profile_data.shares_diluted_ttm is None or profile_data.shares_diluted_ttm <= 0:
            issues.append(ConsistencyIssue(
                issue_id="ERR_MISSING_SHARES",
                severity=IssueSeverityEnum.BLOCKING,
                engine="ValuationEngine",
                field="profile_data.shares_diluted_ttm",
                message="Número de acciones diluidas ausente upstream. Prohibido derivar silenciosamente market_cap / price.",
            ))
            return GeneralOperatingValuationResult(
                calculation_status=CalculationStatusEnum.NOT_RUN,
                valuation_status=ValuationStatusEnum.INSUFFICIENT_DATA,
                status=ValuationStatusEnum.INSUFFICIENT_DATA,
                multiples=MultiplesSnapshot(status=MultiplesStatusEnum.NOT_AVAILABLE),
                issues=issues,
            )

        if profile_data.net_debt is None:
            issues.append(ConsistencyIssue(
                issue_id="ERR_MISSING_NET_DEBT",
                severity=IssueSeverityEnum.BLOCKING,
                engine="ValuationEngine",
                field="profile_data.net_debt",
                message="Net debt ausente upstream. Prohibido asumir deuda neta cero por defecto.",
            ))
            return GeneralOperatingValuationResult(
                calculation_status=CalculationStatusEnum.NOT_RUN,
                valuation_status=ValuationStatusEnum.INSUFFICIENT_DATA,
                status=ValuationStatusEnum.INSUFFICIENT_DATA,
                multiples=MultiplesSnapshot(status=MultiplesStatusEnum.NOT_AVAILABLE),
                issues=issues,
            )

        if profile_data.revenue_ttm is None or profile_data.revenue_ttm <= 0:
            issues.append(ConsistencyIssue(
                issue_id="ERR_MISSING_REVENUE",
                severity=IssueSeverityEnum.BLOCKING,
                engine="ValuationEngine",
                field="profile_data.revenue_ttm",
                message="Ingresos TTM ausentes o no positivos.",
            ))
            return GeneralOperatingValuationResult(
                calculation_status=CalculationStatusEnum.NOT_RUN,
                valuation_status=ValuationStatusEnum.INSUFFICIENT_DATA,
                status=ValuationStatusEnum.INSUFFICIENT_DATA,
                multiples=MultiplesSnapshot(status=MultiplesStatusEnum.NOT_AVAILABLE),
                issues=issues,
            )

        if profile_data.fcf_ttm is None:
            issues.append(ConsistencyIssue(
                issue_id="ERR_MISSING_FCF",
                severity=IssueSeverityEnum.BLOCKING,
                engine="ValuationEngine",
                field="profile_data.fcf_ttm",
                message="FCF TTM ausente upstream.",
            ))
            return GeneralOperatingValuationResult(
                calculation_status=CalculationStatusEnum.NOT_RUN,
                valuation_status=ValuationStatusEnum.INSUFFICIENT_DATA,
                status=ValuationStatusEnum.INSUFFICIENT_DATA,
                multiples=MultiplesSnapshot(status=MultiplesStatusEnum.NOT_AVAILABLE),
                issues=issues,
            )

        wacc_params = val_input.wacc_parameters
        if wacc_params is None:
            issues.append(ConsistencyIssue(
                issue_id="ERR_MISSING_WACC_PARAMETERS",
                severity=IssueSeverityEnum.BLOCKING,
                engine="ValuationEngine",
                field="wacc_parameters",
                message="WACC parameters are strictly required for GENERAL_OPERATING_COMPANY profile. No silent defaults allowed.",
            ))
            return GeneralOperatingValuationResult(
                calculation_status=CalculationStatusEnum.NOT_RUN,
                valuation_status=ValuationStatusEnum.INSUFFICIENT_DATA,
                status=ValuationStatusEnum.INSUFFICIENT_DATA,
                multiples=MultiplesSnapshot(status=MultiplesStatusEnum.NOT_AVAILABLE),
                issues=issues,
            )

        wacc = wacc_params.wacc
        rf = wacc_params.risk_free_rate

        # 3. Selección de base FCF (TTM vs NORMALIZED vs LEVERED_CASH_FLOW_PROXY)
        requested_basis = profile_data.requested_fcf_basis
        fcf_base = 0.0
        applied_basis = getattr(profile_data, "fcf_base_type", FcfBaseTypeEnum.TTM)
        basis_status = FcfBasisStatusEnum.AS_REQUESTED
        fallback_applied = False
        fallback_reason = None

        if requested_basis == RequestedFcfBasisEnum.NORMALIZED:
            if profile_data.normalized_fcf is not None:
                fcf_base = profile_data.normalized_fcf
                applied_basis = FcfBaseTypeEnum.NORMALIZED_5Y_AVG
                basis_status = FcfBasisStatusEnum.AS_REQUESTED
            else:
                allow_fallback = rules.get("allow_fcf_fallback_to_ttm", False)
                if not allow_fallback:
                    issues.append(ConsistencyIssue(
                        issue_id="ERR_NORMALIZED_FCF_MISSING_NO_FALLBACK",
                        severity=IssueSeverityEnum.BLOCKING,
                        engine="ValuationEngine",
                        field="profile_data.normalized_fcf",
                        message="Base NORMALIZED solicitada pero dato ausente y fallback a TTM no autorizado por valuation_rules.",
                    ))
                    return GeneralOperatingValuationResult(
                        valuation_profile=ValuationProfileEnum.GENERAL_OPERATING_COMPANY,
                        calculation_status=CalculationStatusEnum.NOT_RUN,
                        valuation_status=ValuationStatusEnum.INSUFFICIENT_DATA,
                        status=ValuationStatusEnum.INSUFFICIENT_DATA,
                        multiples=MultiplesSnapshot(status=MultiplesStatusEnum.NOT_AVAILABLE),
                        issues=issues,
                    )
                else:
                    fcf_base = profile_data.fcf_ttm
                    applied_basis = FcfBaseTypeEnum.TTM
                    basis_status = FcfBasisStatusEnum.FALLBACK_APPLIED
                    fallback_applied = True
                    fallback_reason = "Base NORMALIZED ausente; fallback a TTM autorizado expresamente por valuation_rules."
        elif requested_basis == RequestedFcfBasisEnum.LEVERED_CASH_FLOW_PROXY or applied_basis == FcfBaseTypeEnum.LEVERED_CASH_FLOW_PROXY:
            fcf_base = profile_data.fcf_ttm
            applied_basis = FcfBaseTypeEnum.LEVERED_CASH_FLOW_PROXY
            basis_status = FcfBasisStatusEnum.AS_REQUESTED
        else:
            fcf_base = profile_data.fcf_ttm
            applied_basis = FcfBaseTypeEnum.TTM
            basis_status = FcfBasisStatusEnum.AS_REQUESTED

        # 4. Parámetros de horizonte, crecimiento terminal y dilución
        years = rules.get("horizon_years", 10)
        max_tg = rules.get("max_terminal_growth_absolute", 0.025)
        terminal_growth = min(rf, max_tg)
        min_spread = rules.get("min_wacc_terminal_growth_spread", 0.015)
        spread = wacc - terminal_growth

        if spread < min_spread:
            issues.append(ConsistencyIssue(
                issue_id="ERR_WACC_TERMINAL_GROWTH_SPREAD_VIOLATION",
                severity=IssueSeverityEnum.BLOCKING,
                engine="ValuationEngine",
                field="wacc_parameters.wacc",
                message=f"Spread WACC - g_terminal ({spread:.4f}) es menor al mínimo exigido ({min_spread:.4f}). Valoración inviable.",
            ))

        # Dilución
        annual_dilution_rate = 0.0
        dilution_years = 0
        if profile_data.annual_dilution_rate is not None:
            dilution_rate_input = profile_data.annual_dilution_rate
            allow_buybacks = rules.get("dilution_defaults", {}).get("allow_buybacks", True)
            if dilution_rate_input < 0 and not allow_buybacks:
                issues.append(ConsistencyIssue(
                    issue_id="ERR_BUYBACKS_DISALLOWED",
                    severity=IssueSeverityEnum.BLOCKING,
                    engine="ValuationEngine",
                    field="profile_data.annual_dilution_rate",
                    message="Tasa de dilución negativa (recompra) no permitida por valuation_rules.",
                ))
            else:
                annual_dilution_rate = dilution_rate_input
                dilution_years = profile_data.dilution_years or years

        shares_diluted_ttm = profile_data.shares_diluted_ttm
        if profile_data.annual_dilution_path:
            shares_projected = shares_diluted_ttm
            for r in profile_data.annual_dilution_path:
                shares_projected *= (1.0 + r)
            dilution_years = len(profile_data.annual_dilution_path)
            if dilution_years > 0:
                annual_dilution_rate = (shares_projected / shares_diluted_ttm) ** (1.0 / dilution_years) - 1.0
        elif dilution_years > 0 and annual_dilution_rate != 0.0:
            shares_projected = shares_diluted_ttm * ((1.0 + annual_dilution_rate) ** dilution_years)
        else:
            shares_projected = shares_diluted_ttm

        # 5. Resolución de hipótesis de crecimiento por etapas (Obligatorio)
        growth_hyp = profile_data.growth_hypothesis
        if growth_hyp is None:
            rule_growth = rules.get("explicit_growth_hypothesis")
            if rule_growth:
                growth_hyp = GrowthHypothesis(**rule_growth)

        annual_growth_rates: Optional[List[float]] = None
        growth_source = "UNSPECIFIED"
        growth_method = "UNSPECIFIED"

        if growth_hyp is not None:
            annual_growth_rates, growth_source, growth_method = self._resolve_growth_trajectory(
                growth_hyp=growth_hyp,
                horizon_years=years,
                terminal_growth=terminal_growth,
            )
        else:
            issues.append(ConsistencyIssue(
                issue_id="ERR_MISSING_EXPLICIT_GROWTH_HYPOTHESIS",
                severity=IssueSeverityEnum.BLOCKING,
                engine="ValuationEngine",
                field="profile_data.growth_hypothesis",
                message="Falta hipótesis de crecimiento explícita para DCF. Prohibido extrapolar estimaciones de 1 año como CAGR a 10 años.",
            ))

        # 6. Múltiplos Observados
        market_cap_current = price * shares_diluted_ttm
        ev_current = market_cap_current + profile_data.net_debt

        p_fcf = (price / (profile_data.fcf_ttm / shares_diluted_ttm)) if profile_data.fcf_ttm > 0 else None
        ev_ebitda = (ev_current / profile_data.ebitda_ttm) if (profile_data.ebitda_ttm and profile_data.ebitda_ttm > 0) else None
        ev_sales = (ev_current / profile_data.revenue_ttm) if profile_data.revenue_ttm > 0 else None
        fcf_yield = (profile_data.fcf_ttm / market_cap_current) if market_cap_current > 0 else None

        multiples = MultiplesSnapshot(
            status=MultiplesStatusEnum.OBSERVED,
            p_fcf_current=p_fcf,
            ev_ebitda_current=ev_ebitda,
            ev_sales_current=ev_sales,
            fcf_yield_current=fcf_yield,
            historical_percentile=None,  # NOT_AVAILABLE sin series
            peer_percentile=None,        # NOT_AVAILABLE sin series
        )

        # 7. Ejecución del Reverse DCF (independiente de la hipótesis de crecimiento de DCF)
        rev_dcf_rules = rules.get("reverse_dcf", {})
        search_interval = rev_dcf_rules.get("search_interval", [-0.50, 1.00])
        max_iters = rev_dcf_rules.get("max_iterations", 100)
        target_tol = rev_dcf_rules.get("target_tolerance", 0.0001)

        fcf_margin = (profile_data.fcf_ttm / profile_data.revenue_ttm) if (profile_data.revenue_ttm and profile_data.revenue_ttm > 0 and profile_data.fcf_ttm is not None) else None

        rev_dcf = self._calculate_reverse_dcf(
            price=price,
            shares_projected=shares_projected,
            net_debt=profile_data.net_debt,
            fcf_base=fcf_base,
            years=years,
            wacc=wacc,
            terminal_growth=terminal_growth,
            shares_diluted_ttm=shares_diluted_ttm,
            search_interval=search_interval,
            max_iterations=max_iters,
            tolerance=target_tol,
            annual_dilution_rate=annual_dilution_rate,
            fcf_margin=fcf_margin,
        )

        # 8. Si faltó hipótesis de crecimiento, DCF no se calcula
        if annual_growth_rates is None:
            # Faltan datos esenciales de crecimiento -> INSUFFICIENT_DATA
            return GeneralOperatingValuationResult(
                valuation_profile=ValuationProfileEnum.GENERAL_OPERATING_COMPANY,
                calculation_status=CalculationStatusEnum.NOT_RUN,
                valuation_status=ValuationStatusEnum.INSUFFICIENT_DATA,
                status=ValuationStatusEnum.INSUFFICIENT_DATA,
                dcf=None,
                reverse_dcf=rev_dcf,
                multiples=multiples,
                margin_of_safety=None,
                expected_upside=None,
                issues=issues,
            )

        # Si hay incidencias BLOCKING previas (e.g. reconciliación de market cap fallida o WACC inviable)
        has_blocking = any(i.severity == IssueSeverityEnum.BLOCKING for i in issues)
        if has_blocking:
            return GeneralOperatingValuationResult(
                valuation_profile=ValuationProfileEnum.GENERAL_OPERATING_COMPANY,
                calculation_status=CalculationStatusEnum.INVALID,
                valuation_status=ValuationStatusEnum.INVALID,
                status=ValuationStatusEnum.INVALID,
                dcf=None,
                reverse_dcf=rev_dcf,
                multiples=multiples,
                margin_of_safety=None,
                expected_upside=None,
                issues=issues,
            )

        # 9. Semantic protection: LEVERED_CASH_FLOW_PROXY cannot be discounted with WACC to produce Enterprise Value
        discount_rate_basis = getattr(profile_data, "discount_rate_basis", DiscountRateBasisEnum.WACC)
        if (applied_basis == FcfBaseTypeEnum.LEVERED_CASH_FLOW_PROXY) and (str(discount_rate_basis) == "WACC" or discount_rate_basis == DiscountRateBasisEnum.WACC):
            issues.append(ConsistencyIssue(
                issue_id="ERR_LEVERED_FCF_USED_AS_FCFF",
                severity=IssueSeverityEnum.BLOCKING,
                engine="ValuationEngine",
                field="applied_fcf_basis",
                message="observed_levered_fcf is classified strictly as LEVERED_CASH_FLOW_PROXY and cannot be discounted with WACC to produce Enterprise Value.",
            ))
            return GeneralOperatingValuationResult(
                valuation_profile=ValuationProfileEnum.GENERAL_OPERATING_COMPANY,
                calculation_status=CalculationStatusEnum.NOT_RUN,
                valuation_status=ValuationStatusEnum.INSUFFICIENT_DATA,
                status=ValuationStatusEnum.INSUFFICIENT_DATA,
                dcf=None,
                reverse_dcf=rev_dcf,
                multiples=multiples,
                margin_of_safety=None,
                expected_upside=None,
                issues=issues,
            )

        # 10. Ejecución del DCF con trayectoria por etapas
        dcf_exec = self._calculate_dcf(
            fcf_base=fcf_base,
            annual_growth_rates=annual_growth_rates,
            years=years,
            wacc=wacc,
            terminal_growth=terminal_growth,
            net_debt=profile_data.net_debt,
            shares_diluted_ttm=shares_diluted_ttm,
            shares_projected=shares_projected,
            applied_dilution_rate=annual_dilution_rate,
            dilution_years_applied=dilution_years,
            applied_basis=applied_basis,
            basis_status=basis_status,
            fallback_applied=fallback_applied,
            fallback_reason=fallback_reason,
            spread=spread,
            growth_source=growth_source,
            growth_method=growth_method,
        )

        # 10. Margin of Safety y Expected Upside
        target_price = dcf_exec.target_price
        margin_of_safety = (target_price - price) / target_price if target_price > 0 else 0.0
        expected_upside = (target_price - price) / price if price > 0 else 0.0

        # 11. Determinación de Estado Técnico (calculation_status) y Económico (valuation_status)
        is_provisional = False

        # Comprobar condiciones provisionales requeridas:
        # 1. WACC manual o no verificado de serie histórica
        if val_input.wacc_parameters and val_input.wacc_parameters.source_type == WaccSourceTypeEnum.MANUAL_CONTROLLED_ASSUMPTION:
            is_provisional = True
        elif val_input.wacc_parameters and val_input.wacc_parameters.source_type != WaccSourceTypeEnum.EXTERNAL_VERIFIED:
            is_provisional = True

        # 2. Trayectoria de crecimiento basada en hipótesis manual o declarada
        if growth_source in ["MANUAL_HYPOTHESIS", "STRATEGY_DECLARED", "UNSPECIFIED", "MANUAL_CONTROLLED_CALIBRATION"]:
            is_provisional = True

        # 3. Dilución extrapolada históricamente
        if profile_data.dilution_source == "HISTORICAL_EXTRAPOLATION":
            is_provisional = True

        # 4. FCF cíclico no normalizado
        if profile_data.fcf_normalization_status == FcfNormalizationStatusEnum.NORMALIZATION_REQUIRED:
            is_provisional = True

        # 5. Cualquier incidencia provisional (PROV_*)
        if any(i.issue_id.startswith("PROV_") for i in issues):
            is_provisional = True

        if rev_dcf.converged:
            calculation_status = CalculationStatusEnum.VALID
            valuation_status = ValuationStatusEnum.PROVISIONAL if is_provisional else ValuationStatusEnum.VALIDATED
        else:
            allow_partial = rules.get("allow_partial_valuation", True)
            if allow_partial:
                calculation_status = CalculationStatusEnum.VALID
                valuation_status = ValuationStatusEnum.PROVISIONAL
                issues.append(ConsistencyIssue(
                    issue_id="WARN_REVERSE_DCF_NO_CONVERGENCE_PARTIAL",
                    severity=IssueSeverityEnum.WARNING,
                    engine="ValuationEngine",
                    field="reverse_dcf",
                    message="Reverse DCF no convergió en los límites; valoración calificada como PROVISIONAL según valuation_rules.",
                ))
            else:
                calculation_status = CalculationStatusEnum.INVALID
                valuation_status = ValuationStatusEnum.INVALID
                issues.append(ConsistencyIssue(
                    issue_id="ERR_REVERSE_DCF_FAILED_BLOCKING",
                    severity=IssueSeverityEnum.BLOCKING,
                    engine="ValuationEngine",
                    field="reverse_dcf",
                    message="Reverse DCF no convergió y valuation_rules no permite valoraciones parciales.",
                ))

        return GeneralOperatingValuationResult(
            valuation_profile=ValuationProfileEnum.GENERAL_OPERATING_COMPANY,
            calculation_status=calculation_status,
            valuation_status=valuation_status,
            status=valuation_status,
            dcf=dcf_exec,
            reverse_dcf=rev_dcf,
            multiples=multiples,
            margin_of_safety=margin_of_safety,
            expected_upside=expected_upside,
            issues=issues,
        )

    def _resolve_growth_trajectory(
        self,
        growth_hyp: GrowthHypothesis,
        horizon_years: int,
        terminal_growth: float,
    ) -> Tuple[List[float], str, str]:
        """Resolves annual growth rates based on explicit rates or multi-stage convergence."""
        source = growth_hyp.growth_source
        method = growth_hyp.growth_method

        if growth_hyp.annual_projected_rates and len(growth_hyp.annual_projected_rates) == horizon_years:
            return growth_hyp.annual_projected_rates, source, method

        if method == "MULTI_STAGE_CONVERGENCE" or growth_hyp.stage1_rate is not None:
            stage1_rate = growth_hyp.stage1_rate if growth_hyp.stage1_rate is not None else 0.10
            stage1_years = growth_hyp.stage1_years if growth_hyp.stage1_years is not None else 3
            conv_years = growth_hyp.convergence_years if growth_hyp.convergence_years is not None else 4
            
            rates = []
            # Etapa 1: Crecimiento inicial constante
            for _ in range(min(stage1_years, horizon_years)):
                rates.append(stage1_rate)

            # Etapa 2: Convergencia lineal hacia crecimiento terminal
            remaining = horizon_years - len(rates)
            active_conv_years = min(conv_years, remaining)
            for i in range(1, active_conv_years + 1):
                # Interpolación lineal desde stage1_rate hasta terminal_growth
                fraction = i / (conv_years + 1)
                tapered_rate = stage1_rate - fraction * (stage1_rate - terminal_growth)
                rates.append(tapered_rate)

            # Etapa 3: Crecimiento terminal
            while len(rates) < horizon_years:
                rates.append(terminal_growth)

            return rates, source, "MULTI_STAGE_CONVERGENCE"

        # Fallback si no hay especificación
        rates = [terminal_growth] * horizon_years
        return rates, source, "TERMINAL_FALLBACK"

    def _calculate_dcf(
        self,
        fcf_base: float,
        annual_growth_rates: List[float],
        years: int,
        wacc: float,
        terminal_growth: float,
        net_debt: float,
        shares_diluted_ttm: float,
        shares_projected: float,
        applied_dilution_rate: float,
        dilution_years_applied: int,
        applied_basis: FcfBaseTypeEnum,
        basis_status: FcfBasisStatusEnum,
        fallback_applied: bool,
        fallback_reason: Optional[str],
        spread: float,
        growth_source: str,
        growth_method: str,
    ) -> DcfExecutionResult:
        discounted_fcf_sum = 0.0
        current_fcf = fcf_base
        annual_projected_fcf = []

        for t in range(1, years + 1):
            rate_t = annual_growth_rates[t - 1]
            current_fcf *= (1.0 + rate_t)
            annual_projected_fcf.append(current_fcf)
            discounted_fcf_sum += current_fcf / ((1.0 + wacc) ** t)

        terminal_value = (current_fcf * (1.0 + terminal_growth)) / (wacc - terminal_growth)
        pv_terminal_value = terminal_value / ((1.0 + wacc) ** years)

        enterprise_value = discounted_fcf_sum + pv_terminal_value
        equity_value = enterprise_value - net_debt
        target_price = equity_value / shares_projected if shares_projected > 0 else 0.0
        tv_share = pv_terminal_value / enterprise_value if enterprise_value > 0 else 0.0

        assumptions = DcfAssumptions(
            years=years,
            wacc_used=wacc,
            terminal_growth_rate=terminal_growth,
            spread_wacc_terminal_growth=spread,
            growth_source=growth_source,
            growth_method=growth_method,
            growth_horizon=years,
            annual_growth_rates_applied=annual_growth_rates,
            annual_projected_fcf=annual_projected_fcf,
            applied_dilution_rate=applied_dilution_rate,
            dilution_years_applied=dilution_years_applied,
            applied_fcf_basis=applied_basis,
            fcf_base_amount=fcf_base,
            fcf_basis_status=basis_status,
            fcf_fallback_applied=fallback_applied,
            fcf_fallback_reason=fallback_reason,
        )

        return DcfExecutionResult(
            pv_projected_fcf=discounted_fcf_sum,
            terminal_value=terminal_value,
            pv_terminal_value=pv_terminal_value,
            terminal_value_share=tv_share,
            enterprise_value=enterprise_value,
            net_debt=net_debt,
            equity_value=equity_value,
            shares_diluted_ttm=shares_diluted_ttm,
            shares_projected_at_horizon=shares_projected,
            target_price=target_price,
            assumptions=assumptions,
        )

    def _calculate_reverse_dcf(
        self,
        price: float,
        shares_projected: float,
        net_debt: float,
        fcf_base: float,
        years: int,
        wacc: float,
        terminal_growth: float,
        shares_diluted_ttm: float,
        search_interval: List[float],
        max_iterations: int,
        tolerance: float,
        annual_dilution_rate: float = 0.0,
        fcf_margin: Optional[float] = None,
    ) -> ReverseDcfResult:
        target_equity_value = price * shares_projected
        fixed_vars = ReverseDcfFixedVariables(
            wacc=wacc,
            terminal_growth=terminal_growth,
            years=years,
            shares_out=shares_projected,
            net_debt=net_debt,
        )
        held_constants = {
            "wacc": wacc,
            "terminal_growth": terminal_growth,
            "horizon_years": years,
            "shares_projected": shares_projected,
            "shares_diluted_ttm": shares_diluted_ttm,
            "net_debt": net_debt,
            "fcf_base": fcf_base,
            "annual_dilution_rate": annual_dilution_rate,
            "fcf_margin": fcf_margin,
        }

        if wacc <= terminal_growth:
            return ReverseDcfResult(
                solved_variable="implied_growth_cagr",
                metric_description="constant_fcf_growth_equivalent",
                status=ReverseDcfStatusEnum.NO_SOLUTION_IN_BOUNDS,
                fixed_variables=fixed_vars,
                held_constant_variables=held_constants,
                search_interval=search_interval,
                converged=False,
                solution_found=None,
                iterations=0,
                final_residual=float("inf"),
                interpretation_notes=f"WACC ({wacc:.4f}) <= Terminal Growth ({terminal_growth:.4f}). Spread no positivo; Reverse DCF matemáticamente inviable.",
            )

        def equity_at_growth(g: float) -> float:
            cur = fcf_base
            pv = 0.0
            for t in range(1, years + 1):
                cur *= (1.0 + g)
                pv += cur / ((1.0 + wacc) ** t)
            tv = (cur * (1.0 + terminal_growth)) / (wacc - terminal_growth)
            pv_tv = tv / ((1.0 + wacc) ** years)
            ev = pv + pv_tv
            return ev - net_debt

        low, high = search_interval[0], search_interval[1]
        f_low = equity_at_growth(low) - target_equity_value
        f_high = equity_at_growth(high) - target_equity_value

        # Si el target está fuera de los límites de búsqueda
        if f_low * f_high > 0:
            residual = min(abs(f_low), abs(f_high))
            return ReverseDcfResult(
                solved_variable="implied_growth_cagr",
                metric_description="constant_fcf_growth_equivalent",
                status=ReverseDcfStatusEnum.NO_SOLUTION_IN_BOUNDS,
                fixed_variables=fixed_vars,
                held_constant_variables=held_constants,
                search_interval=[low, high],
                converged=False,
                final_residual=residual,
                iterations=0,
                solution_found=None,
                interpretation_notes=f"El precio de mercado ({price:.2f}) exige un valor de capital fuera del rango de búsqueda [{low*100:.0f}%, {high*100:.0f}%]. Sin solución acotada.",
            )

        iterations = 0
        mid = (low + high) / 2.0
        final_residual = 0.0

        for it in range(1, max_iterations + 1):
            iterations = it
            mid = (low + high) / 2.0
            f_mid = equity_at_growth(mid) - target_equity_value
            final_residual = abs(f_mid)

            if final_residual <= tolerance or (high - low) / 2.0 <= tolerance:
                return ReverseDcfResult(
                    solved_variable="implied_growth_cagr",
                    metric_description="constant_fcf_growth_equivalent",
                    status=ReverseDcfStatusEnum.CONVERGED,
                    fixed_variables=fixed_vars,
                    held_constant_variables=held_constants,
                    search_interval=search_interval,
                    converged=True,
                    final_residual=final_residual,
                    iterations=iterations,
                    solution_found=mid,
                    interpretation_notes=f"Bisección convergida con residuo {final_residual:.6f} en {iterations} iteraciones bajo el supuesto de variables mantenidas estrictamente constantes.",
                )

            if f_low * f_mid < 0:
                high = mid
                f_high = f_mid
            else:
                low = mid
                f_low = f_mid

        return ReverseDcfResult(
            solved_variable="implied_growth_cagr",
            metric_description="constant_fcf_growth_equivalent",
            status=ReverseDcfStatusEnum.MAX_ITERATIONS_REACHED,
            fixed_variables=fixed_vars,
            held_constant_variables=held_constants,
            search_interval=search_interval,
            converged=False,
            final_residual=final_residual,
            iterations=iterations,
            solution_found=mid,
            interpretation_notes=f"Alcanzado el número máximo de iteraciones ({max_iterations}) con residuo {final_residual:.6f}.",
        )
