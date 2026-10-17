from typing import Dict, List, Optional, Tuple, Any
from src.stage1.historical.models import (
    HistoricalObservation, DerivedMetricResult, DerivationStatus, ObservationConfidence
)

def derive_annual_metrics(
    observations_by_year: Dict[int, Dict[str, HistoricalObservation]]
) -> Dict[int, Dict[str, DerivedMetricResult]]:
    """
    Computes all permitted upstream derived metrics for each fiscal year:
    - observed_levered_fcf (operating_cash_flow - abs(capex)) with label LEVERED_CASH_FLOW_PROXY
    - margins (gross_margin, operating_margin, cfo_margin, observed_levered_fcf_margin)
    - intensities (capex_intensity, depreciation_amortization_intensity)
    - balance sheet aggregates (total_debt, net_debt, invested_capital, goodwill_and_intangibles_weight)
      taking into account cash_scope and debt_scope to prevent double counting
    - working capital (operating_working_capital, annual_change_in_operating_working_capital)
    
    Every derived metric preserves full component lineage (observation IDs, formula ID, status).
    """
    derived_by_year: Dict[int, Dict[str, DerivedMetricResult]] = {}
    sorted_years = sorted(observations_by_year.keys())

    for fy in sorted_years:
        obs_map = observations_by_year[fy]
        derived_map: Dict[str, DerivedMetricResult] = {}

        def get_obs(metric_id: str) -> Optional[HistoricalObservation]:
            return obs_map.get(metric_id)

        # 1. Observed Levered FCF = CFO - abs(CapEx)
        # Strictly labeled as observed_levered_fcf with label="LEVERED_CASH_FLOW_PROXY", NEVER FCFF.
        cfo_obs = get_obs("operating_cash_flow")
        capex_obs = get_obs("capex")
        if cfo_obs and capex_obs and cfo_obs.value is not None and capex_obs.value is not None:
            period_matches = (cfo_obs.period_end == capex_obs.period_end)
            val = cfo_obs.value - abs(capex_obs.value)
            status = DerivationStatus.CALCULATED.value if period_matches else DerivationStatus.INVALID_INPUT.value
            notes = "CFO - abs(CapEx)" if period_matches else "Warning: CFO and CapEx period end dates mismatch."
            derived_map["observed_levered_fcf"] = DerivedMetricResult(
                metric_id="observed_levered_fcf",
                fiscal_year=fy,
                value=val if period_matches else None,
                formula_id="FORMULA_OBSERVED_LEVERED_FCF",
                formula_version="1.0.0",
                component_observation_ids=[cfo_obs.observation_id, capex_obs.observation_id],
                status=status,
                confidence=ObservationConfidence.HIGH.value if period_matches else ObservationConfidence.LOW.value,
                notes=notes,
                label="LEVERED_CASH_FLOW_PROXY"
            )
        else:
            missing = []
            if not cfo_obs or cfo_obs.value is None: missing.append("operating_cash_flow")
            if not capex_obs or capex_obs.value is None: missing.append("capex")
            derived_map["observed_levered_fcf"] = DerivedMetricResult(
                metric_id="observed_levered_fcf",
                fiscal_year=fy,
                value=None,
                formula_id="FORMULA_OBSERVED_LEVERED_FCF",
                formula_version="1.0.0",
                component_observation_ids=[o.observation_id for o in [cfo_obs, capex_obs] if o],
                status=DerivationStatus.MISSING_COMPONENTS.value,
                confidence=ObservationConfidence.LOW.value,
                missing_components=missing,
                notes="Missing required cash flow components; not converted to zero.",
                label="LEVERED_CASH_FLOW_PROXY"
            )

        # 2. Margins and Intensities (requires revenue)
        rev_obs = get_obs("revenue")
        has_rev = rev_obs and rev_obs.value is not None and rev_obs.value > 0

        # Operating Margin
        op_inc_obs = get_obs("operating_income")
        if has_rev and op_inc_obs and op_inc_obs.value is not None:
            derived_map["operating_margin"] = DerivedMetricResult(
                metric_id="operating_margin",
                fiscal_year=fy,
                value=op_inc_obs.value / rev_obs.value,
                formula_id="FORMULA_OPERATING_MARGIN",
                formula_version="1.0.0",
                component_observation_ids=[op_inc_obs.observation_id, rev_obs.observation_id],
                status=DerivationStatus.CALCULATED.value,
                confidence=ObservationConfidence.HIGH.value
            )

        # Gross Margin
        gp_obs = get_obs("gross_profit")
        if has_rev and gp_obs and gp_obs.value is not None:
            derived_map["gross_margin"] = DerivedMetricResult(
                metric_id="gross_margin",
                fiscal_year=fy,
                value=gp_obs.value / rev_obs.value,
                formula_id="FORMULA_GROSS_MARGIN",
                formula_version="1.0.0",
                component_observation_ids=[gp_obs.observation_id, rev_obs.observation_id],
                status=DerivationStatus.CALCULATED.value,
                confidence=ObservationConfidence.HIGH.value
            )

        # CFO Margin
        if has_rev and cfo_obs and cfo_obs.value is not None:
            derived_map["cfo_margin"] = DerivedMetricResult(
                metric_id="cfo_margin",
                fiscal_year=fy,
                value=cfo_obs.value / rev_obs.value,
                formula_id="FORMULA_CFO_MARGIN",
                formula_version="1.0.0",
                component_observation_ids=[cfo_obs.observation_id, rev_obs.observation_id],
                status=DerivationStatus.CALCULATED.value,
                confidence=ObservationConfidence.HIGH.value
            )

        # Observed Levered FCF Margin
        lev_fcf = derived_map.get("observed_levered_fcf")
        if has_rev and lev_fcf and lev_fcf.value is not None:
            derived_map["observed_levered_fcf_margin"] = DerivedMetricResult(
                metric_id="observed_levered_fcf_margin",
                fiscal_year=fy,
                value=lev_fcf.value / rev_obs.value,
                formula_id="FORMULA_OBSERVED_LEVERED_FCF_MARGIN",
                formula_version="1.0.0",
                component_observation_ids=lev_fcf.component_observation_ids + [rev_obs.observation_id],
                status=DerivationStatus.CALCULATED.value,
                confidence=ObservationConfidence.HIGH.value
            )

        # CapEx Intensity
        if has_rev and capex_obs and capex_obs.value is not None:
            derived_map["capex_intensity"] = DerivedMetricResult(
                metric_id="capex_intensity",
                fiscal_year=fy,
                value=abs(capex_obs.value) / rev_obs.value,
                formula_id="FORMULA_CAPEX_INTENSITY",
                formula_version="1.0.0",
                component_observation_ids=[capex_obs.observation_id, rev_obs.observation_id],
                status=DerivationStatus.CALCULATED.value,
                confidence=ObservationConfidence.HIGH.value
            )

        # D&A Intensity
        da_obs = get_obs("depreciation_amortization")
        if has_rev and da_obs and da_obs.value is not None:
            derived_map["depreciation_amortization_intensity"] = DerivedMetricResult(
                metric_id="depreciation_amortization_intensity",
                fiscal_year=fy,
                value=da_obs.value / rev_obs.value,
                formula_id="FORMULA_DA_INTENSITY",
                formula_version="1.0.0",
                component_observation_ids=[da_obs.observation_id, rev_obs.observation_id],
                status=DerivationStatus.CALCULATED.value,
                confidence=ObservationConfidence.HIGH.value
            )

        # 3. Debt & Balance Sheet Aggregates
        st_debt_obs = get_obs("short_term_debt")
        lt_debt_obs = get_obs("long_term_debt")
        fl_debt_obs = get_obs("finance_lease_liability_total") or get_obs("finance_lease_liabilities")

        if st_debt_obs or lt_debt_obs:
            lt_scope = lt_debt_obs.debt_scope if lt_debt_obs else None
            
            if lt_scope == "TOTAL_DEBT_INCLUDES_CURRENT":
                # lt_debt already includes short-term debt and total obligations; do not double count!
                t_debt = lt_debt_obs.value if lt_debt_obs and lt_debt_obs.value is not None else 0.0
                comp_ids = [lt_debt_obs.observation_id] if lt_debt_obs else []
            else:
                st_val = st_debt_obs.value if st_debt_obs and st_debt_obs.value is not None else 0.0
                lt_val = lt_debt_obs.value if lt_debt_obs and lt_debt_obs.value is not None else 0.0
                comp_ids = []
                if st_debt_obs and st_debt_obs.value is not None:
                    comp_ids.append(st_debt_obs.observation_id)
                if lt_debt_obs and lt_debt_obs.value is not None:
                    comp_ids.append(lt_debt_obs.observation_id)

                # Check finance lease overlap: does lt_debt include finance leases?
                if lt_scope == "EXCLUDES_CURRENT_INCLUDES_FINANCE_LEASES":
                    fl_val = 0.0  # Already included in lt_debt
                else:
                    fl_val = fl_debt_obs.value if fl_debt_obs and fl_debt_obs.value is not None else 0.0
                    if fl_debt_obs and fl_debt_obs.value is not None and fl_val > 0:
                        comp_ids.append(fl_debt_obs.observation_id)

                t_debt = st_val + lt_val + fl_val

            derived_map["total_debt"] = DerivedMetricResult(
                metric_id="total_debt",
                fiscal_year=fy,
                value=t_debt,
                formula_id="FORMULA_TOTAL_DEBT",
                formula_version="1.0.0",
                component_observation_ids=comp_ids,
                status=DerivationStatus.CALCULATED.value,
                confidence=ObservationConfidence.HIGH.value
            )

            # Net Debt = Total Debt - (Cash + Short Term Investments)
            cash_obs = get_obs("cash_and_equivalents")
            st_inv_obs = get_obs("short_term_investments")
            if cash_obs and cash_obs.value is not None:
                # Check cash_scope: if cash already includes ST investments, do NOT add again!
                if cash_obs.cash_scope == "CASH_AND_SHORT_TERM_INVESTMENTS":
                    cash_total = cash_obs.value
                    n_comp_ids = comp_ids + [cash_obs.observation_id]
                else:
                    st_val = st_inv_obs.value if st_inv_obs and st_inv_obs.value is not None else 0.0
                    cash_total = cash_obs.value + st_val
                    n_comp_ids = comp_ids + [cash_obs.observation_id]
                    if st_inv_obs and st_inv_obs.value is not None:
                        n_comp_ids.append(st_inv_obs.observation_id)

                n_debt = t_debt - cash_total
                derived_map["net_debt"] = DerivedMetricResult(
                    metric_id="net_debt",
                    fiscal_year=fy,
                    value=n_debt,
                    formula_id="FORMULA_NET_DEBT",
                    formula_version="1.0.0",
                    component_observation_ids=n_comp_ids,
                    status=DerivationStatus.CALCULATED.value,
                    confidence=ObservationConfidence.HIGH.value
                )

        # Invested Capital = Total Assets - Liquid Cash & ST Investments - (Current Liabilities - Short Term Debt)
        assets_obs = get_obs("total_assets")
        curr_liab_obs = get_obs("current_liabilities")
        cash_obs = get_obs("cash_and_equivalents")
        st_inv_obs = get_obs("short_term_investments")
        if assets_obs and assets_obs.value is not None and curr_liab_obs and curr_liab_obs.value is not None and cash_obs and cash_obs.value is not None:
            st_debt_val = st_debt_obs.value if st_debt_obs and st_debt_obs.value is not None else 0.0
            
            # Use same liquid cash logic as net_debt
            if cash_obs.cash_scope == "CASH_AND_SHORT_TERM_INVESTMENTS":
                liquid_cash = cash_obs.value
                ic_comps = [assets_obs.observation_id, curr_liab_obs.observation_id, cash_obs.observation_id]
            else:
                st_inv_val = st_inv_obs.value if st_inv_obs and st_inv_obs.value is not None else 0.0
                liquid_cash = cash_obs.value + st_inv_val
                ic_comps = [assets_obs.observation_id, curr_liab_obs.observation_id, cash_obs.observation_id]
                if st_inv_obs and st_inv_obs.value is not None:
                    ic_comps.append(st_inv_obs.observation_id)

            if st_debt_obs and st_debt_obs.value is not None:
                ic_comps.append(st_debt_obs.observation_id)

            ic = assets_obs.value - liquid_cash - (curr_liab_obs.value - st_debt_val)
            derived_map["invested_capital"] = DerivedMetricResult(
                metric_id="invested_capital",
                fiscal_year=fy,
                value=ic,
                formula_id="FORMULA_INVESTED_CAPITAL",
                formula_version="1.0.0",
                component_observation_ids=ic_comps,
                status=DerivationStatus.CALCULATED.value,
                confidence=ObservationConfidence.HIGH.value
            )

        # Goodwill & Intangibles Weight = (Goodwill + Intangibles) / Total Assets
        goodwill_obs = get_obs("goodwill")
        intangibles_obs = get_obs("intangible_assets")
        if assets_obs and assets_obs.value is not None and assets_obs.value > 0 and (goodwill_obs or intangibles_obs):
            gw_val = goodwill_obs.value if goodwill_obs and goodwill_obs.value is not None else 0.0
            int_val = intangibles_obs.value if intangibles_obs and intangibles_obs.value is not None else 0.0
            gw_weight = (gw_val + int_val) / assets_obs.value
            gw_comps = [assets_obs.observation_id]
            if goodwill_obs and goodwill_obs.value is not None: gw_comps.append(goodwill_obs.observation_id)
            if intangibles_obs and intangibles_obs.value is not None: gw_comps.append(intangibles_obs.observation_id)
            derived_map["goodwill_and_intangibles_weight"] = DerivedMetricResult(
                metric_id="goodwill_and_intangibles_weight",
                fiscal_year=fy,
                value=gw_weight,
                formula_id="FORMULA_GOODWILL_INTANGIBLES_WEIGHT",
                formula_version="1.0.0",
                component_observation_ids=gw_comps,
                status=DerivationStatus.CALCULATED.value,
                confidence=ObservationConfidence.HIGH.value
            )

        # 4. Operating Working Capital (Excludes cash, ST investments, and ST debt)
        # OWC = (AR + Inv + ContractAssets + OtherOpCA) - (AP + ContractLiab + DeferredRev + OtherOpCL)
        ar_obs = get_obs("accounts_receivable")
        ap_obs = get_obs("accounts_payable")
        inv_obs = get_obs("inventory")
        ca_obs = get_obs("contract_assets")
        cl_obs = get_obs("contract_liabilities")
        dr_obs = get_obs("deferred_revenue")
        oca_obs = get_obs("other_operating_current_assets")
        ocl_obs = get_obs("other_operating_current_liabilities")

        if ar_obs and ar_obs.value is not None and ap_obs and ap_obs.value is not None:
            op_ca = ar_obs.value + \
                    (inv_obs.value if inv_obs and inv_obs.value is not None else 0.0) + \
                    (ca_obs.value if ca_obs and ca_obs.value is not None else 0.0) + \
                    (oca_obs.value if oca_obs and oca_obs.value is not None else 0.0)

            op_cl = ap_obs.value + \
                    (cl_obs.value if cl_obs and cl_obs.value is not None else 0.0) + \
                    (dr_obs.value if dr_obs and dr_obs.value is not None else 0.0) + \
                    (ocl_obs.value if ocl_obs and ocl_obs.value is not None else 0.0)

            owc = op_ca - op_cl
            owc_comps = [ar_obs.observation_id, ap_obs.observation_id]
            for o in [inv_obs, ca_obs, oca_obs, cl_obs, dr_obs, ocl_obs]:
                if o and o.value is not None:
                    owc_comps.append(o.observation_id)

            derived_map["operating_working_capital"] = DerivedMetricResult(
                metric_id="operating_working_capital",
                fiscal_year=fy,
                value=owc,
                formula_id="FORMULA_OPERATING_WORKING_CAPITAL",
                formula_version="1.0.0",
                component_observation_ids=owc_comps,
                status=DerivationStatus.CALCULATED.value,
                confidence=ObservationConfidence.HIGH.value,
                notes="Operating current assets (ex-cash) minus operating current liabilities (ex-debt)."
            )

        derived_by_year[fy] = derived_map

    # Second pass: Annual changes (e.g. annual_change_in_operating_working_capital)
    for i in range(1, len(sorted_years)):
        prev_fy = sorted_years[i-1]
        curr_fy = sorted_years[i]
        
        if curr_fy - prev_fy == 1:
            prev_owc = derived_by_year[prev_fy].get("operating_working_capital")
            curr_owc = derived_by_year[curr_fy].get("operating_working_capital")
            if prev_owc and prev_owc.value is not None and curr_owc and curr_owc.value is not None:
                delta_owc = curr_owc.value - prev_owc.value
                derived_by_year[curr_fy]["annual_change_in_operating_working_capital"] = DerivedMetricResult(
                    metric_id="annual_change_in_operating_working_capital",
                    fiscal_year=curr_fy,
                    value=delta_owc,
                    formula_id="FORMULA_DELTA_OPERATING_WORKING_CAPITAL",
                    formula_version="1.0.0",
                    component_observation_ids=curr_owc.component_observation_ids + prev_owc.component_observation_ids,
                    status=DerivationStatus.CALCULATED.value,
                    confidence=ObservationConfidence.HIGH.value,
                    notes=f"OWC({curr_fy}) - OWC({prev_fy})"
                )

    return derived_by_year
