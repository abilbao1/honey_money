"""Fast WACC Adapter v1 (Block 2).

Pure in-memory adaptation:
- Cost of Equity calculation via CAPM (Risk-Free Rate + Beta * ERP).
- Cost of Debt calculation (ending debt proxy and reported effective tax rate).
- Capital Weights calculation (Market value of equity and Book debt proxy).
- WACC Assessment with strict status gates: VALID, PROVISIONAL, INSUFFICIENT_DATA, INVALID.
- Enforces strict prohibition of DCF execution and valuation authorization.
"""

from typing import Tuple, List, Optional, Dict, Any
from datetime import datetime, timezone

from src.engine.contracts.fast_wacc import (
    FastWaccAssessment,
    FastCostOfEquity,
    FastCostOfDebt,
    FastCapitalWeights,
    FastWaccStatusEnum,
    CostOfDebtMethodEnum,
    MarginalTaxRateMethodEnum,
    CapitalWeightingBasisEnum,
    FastWaccPolicyV1,
)
from src.engine.contracts.fast_valuation_foundation import CapitalItemAvailabilityStatusEnum
from src.engine.loaders.fast_wacc_loader import FastWaccEntityInput


class FastWaccAdapter:
    """Adapts validated entity inputs into Cost of Equity, Cost of Debt, Weights, and WACC."""

    def __init__(self, policy: FastWaccPolicyV1):
        self.policy = policy

    def adapt_entity(self, entity_input: FastWaccEntityInput) -> FastWaccAssessment:
        """Computes WACC and component details for an entity."""
        ticker = entity_input.ticker
        cik = entity_input.cik
        legal_name = entity_input.legal_name

        ranges = self.policy.plausibility_ranges
        limitations: List[str] = []
        blocking_reasons: List[str] = []
        evidence_refs: List[Dict[str, Any]] = []

        # -------------------------------------------------------------
        # 1. Cost of Equity (CAPM)
        # -------------------------------------------------------------
        rf = entity_input.risk_free_rate
        erp = entity_input.equity_risk_premium
        beta = entity_input.levered_beta

        coe_limitations = []
        coe_blocking = []
        coe_status = FastWaccStatusEnum.VALID
        cost_of_equity = None

        if rf is None:
            coe_blocking.append("MISSING_RISK_FREE_RATE")
        elif not (ranges["risk_free_rate"][0] <= rf <= ranges["risk_free_rate"][1]):
            coe_status = FastWaccStatusEnum.INVALID
            coe_blocking.append(f"RISK_FREE_RATE_OUT_OF_RANGE_{rf}")

        if erp is None:
            coe_blocking.append("MISSING_EQUITY_RISK_PREMIUM")
        elif not (ranges["equity_risk_premium"][0] <= erp <= ranges["equity_risk_premium"][1]):
            coe_status = FastWaccStatusEnum.INVALID
            coe_blocking.append(f"EQUITY_RISK_PREMIUM_OUT_OF_RANGE_{erp}")

        if beta is None:
            coe_blocking.append("MISSING_LEVERED_BETA")
        elif not (ranges["levered_beta"][0] <= beta <= ranges["levered_beta"][1]):
            coe_status = FastWaccStatusEnum.INVALID
            coe_blocking.append(f"LEVERED_BETA_OUT_OF_RANGE_{beta}")

        if coe_blocking and coe_status != FastWaccStatusEnum.INVALID:
            coe_status = FastWaccStatusEnum.INSUFFICIENT_DATA
        elif coe_status != FastWaccStatusEnum.INVALID:
            cost_of_equity = float(rf + beta * erp)
            if not (ranges["cost_of_equity"][0] <= cost_of_equity <= ranges["cost_of_equity"][1]):
                coe_status = FastWaccStatusEnum.INVALID
                coe_blocking.append(f"COST_OF_EQUITY_OUT_OF_RANGE_{cost_of_equity}")
            else:
                coe_status = FastWaccStatusEnum.PROVISIONAL
                coe_limitations.append("Cost of equity derived from provisional macro benchmark and single-factor CAPM beta.")

        coe_details = FastCostOfEquity(
            risk_free_rate=rf,
            equity_risk_premium=erp,
            levered_beta=beta,
            cost_of_equity=cost_of_equity,
            status=coe_status,
            limitations=coe_limitations,
            blocking_reasons=coe_blocking,
        )

        # -------------------------------------------------------------
        # 2. Cost of Debt
        # -------------------------------------------------------------
        cap = entity_input.capital_structure
        total_debt_val = cap.total_debt.value
        total_debt_avail = cap.total_debt.availability_status
        int_exp = entity_input.interest_expense
        pretax_inc = entity_input.pretax_income
        tax_exp = entity_input.income_tax_expense

        cod_limitations = []
        cod_blocking = []
        cod_status = FastWaccStatusEnum.VALID
        pre_tax_cod = None
        tax_rate = None
        after_tax_cod = None
        debt_method = CostOfDebtMethodEnum.MISSING
        tax_method = MarginalTaxRateMethodEnum.MISSING

        # Pre-tax cost of debt
        if total_debt_avail == CapitalItemAvailabilityStatusEnum.MISSING or total_debt_val is None:
            debt_method = CostOfDebtMethodEnum.MISSING
            cod_blocking.append("MISSING_TOTAL_DEBT")
            cod_status = FastWaccStatusEnum.INSUFFICIENT_DATA
        elif total_debt_val == 0.0:
            pre_tax_cod = 0.0
            debt_method = CostOfDebtMethodEnum.EXPLICIT_ZERO
        else:
            if int_exp is not None and int_exp >= 0:
                pre_tax_cod = float(int_exp / total_debt_val)
                debt_method = CostOfDebtMethodEnum.IMPLIED_ENDING_DEBT_RATE_PROVISIONAL
                cod_limitations.append("Pre-tax cost of debt approximated via interest_expense / ending_total_debt.")
                if not (ranges["pre_tax_cost_of_debt"][0] <= pre_tax_cod <= ranges["pre_tax_cost_of_debt"][1]):
                    cod_status = FastWaccStatusEnum.INVALID
                    cod_blocking.append(f"PRE_TAX_COST_OF_DEBT_OUT_OF_RANGE_{pre_tax_cod}")
            else:
                debt_method = CostOfDebtMethodEnum.MISSING
                cod_blocking.append("MISSING_OR_UNRECONCILED_INTEREST_EXPENSE")
                cod_status = FastWaccStatusEnum.INSUFFICIENT_DATA

        # Tax rate
        if total_debt_val == 0.0:
            tax_method = MarginalTaxRateMethodEnum.NOT_APPLICABLE_ZERO_DEBT
            after_tax_cod = 0.0
        elif cod_status != FastWaccStatusEnum.INSUFFICIENT_DATA and cod_status != FastWaccStatusEnum.INVALID:
            if pretax_inc is not None and pretax_inc > 0 and tax_exp is not None and tax_exp >= 0:
                tax_rate = float(tax_exp / pretax_inc)
                tax_method = MarginalTaxRateMethodEnum.REPORTED_EFFECTIVE_PROVISIONAL
                cod_limitations.append("Marginal tax rate approximated from latest reported effective tax rate (10-K).")
                if not (ranges["marginal_tax_rate"][0] <= tax_rate <= ranges["marginal_tax_rate"][1]):
                    cod_status = FastWaccStatusEnum.INVALID
                    cod_blocking.append(f"TAX_RATE_OUT_OF_RANGE_{tax_rate}")
                else:
                    after_tax_cod = float(pre_tax_cod * (1.0 - tax_rate))
                    cod_status = FastWaccStatusEnum.PROVISIONAL
            else:
                tax_method = MarginalTaxRateMethodEnum.MISSING
                cod_blocking.append("MISSING_OR_INVALID_REPORTED_TAX_RATE")
                cod_status = FastWaccStatusEnum.INSUFFICIENT_DATA

        cod_details = FastCostOfDebt(
            interest_expense=int_exp,
            total_debt=total_debt_val,
            pre_tax_cost_of_debt=pre_tax_cod,
            marginal_tax_rate=tax_rate,
            after_tax_cost_of_debt=after_tax_cod,
            debt_method=debt_method,
            tax_method=tax_method,
            status=cod_status,
            limitations=cod_limitations,
            blocking_reasons=cod_blocking,
        )

        # -------------------------------------------------------------
        # 3. Capital Weights
        # -------------------------------------------------------------
        weights_limitations = []
        weights_blocking = []
        weights_status = FastWaccStatusEnum.VALID

        price = entity_input.share_price
        diluted_shares = cap.diluted_shares_outstanding.value
        mkt_cap = entity_input.market_cap

        if price is not None and diluted_shares is not None:
            mve = float(price * diluted_shares)
        elif mkt_cap is not None:
            mve = float(mkt_cap)
        else:
            mve = None

        if mve is None or mve <= 0:
            weights_blocking.append("MISSING_OR_NON_POSITIVE_MARKET_EQUITY")
            weights_status = FastWaccStatusEnum.INSUFFICIENT_DATA

        # Debt weighting
        if total_debt_avail == CapitalItemAvailabilityStatusEnum.MISSING or total_debt_val is None:
            mvd = None
            weighting_basis = CapitalWeightingBasisEnum.INSUFFICIENT_DATA
            weights_blocking.append("MISSING_TOTAL_DEBT_FOR_WEIGHTING")
            weights_status = FastWaccStatusEnum.INSUFFICIENT_DATA
        elif total_debt_val == 0.0:
            mvd = 0.0
            weighting_basis = CapitalWeightingBasisEnum.EQUITY_ONLY_ZERO_DEBT
        else:
            mvd = float(total_debt_val)
            weighting_basis = CapitalWeightingBasisEnum.BOOK_DEBT_PROXY
            weights_limitations.append("Debt weighted at book carrying value proxy in absence of market debt trading values.")
            if weights_status != FastWaccStatusEnum.INSUFFICIENT_DATA:
                weights_status = FastWaccStatusEnum.PROVISIONAL

        eq_w = None
        d_w = None
        tot_cap = None

        if weights_status != FastWaccStatusEnum.INSUFFICIENT_DATA and weights_status != FastWaccStatusEnum.INVALID:
            tot_cap = float(mve + mvd)
            eq_w = float(mve / tot_cap)
            d_w = float(mvd / tot_cap)
            if abs(eq_w + d_w - 1.0) > 1e-12:
                weights_status = FastWaccStatusEnum.INVALID
                weights_blocking.append(f"CAPITAL_WEIGHTS_SUM_MISMATCH_{eq_w + d_w}")

        weights_details = FastCapitalWeights(
            share_price=price,
            diluted_shares=diluted_shares,
            market_value_of_equity=mve,
            market_value_of_debt=mvd,
            total_capital=tot_cap,
            equity_weight=eq_w,
            debt_weight=d_w,
            weighting_basis=weighting_basis,
            status=weights_status,
            limitations=weights_limitations,
            blocking_reasons=weights_blocking,
        )

        # -------------------------------------------------------------
        # 4. Final WACC Synthesis
        # -------------------------------------------------------------
        all_blocking = coe_blocking + cod_blocking + weights_blocking
        all_limitations = coe_limitations + cod_limitations + weights_limitations

        wacc_val = None
        if FastWaccStatusEnum.INVALID in [coe_status, cod_status, weights_status]:
            final_status = FastWaccStatusEnum.INVALID
        elif FastWaccStatusEnum.INSUFFICIENT_DATA in [coe_status, cod_status, weights_status]:
            final_status = FastWaccStatusEnum.INSUFFICIENT_DATA
        else:
            # Both equity and debt components valid/provisional
            wacc_val = float(eq_w * cost_of_equity + d_w * after_tax_cod)
            final_status = FastWaccStatusEnum.PROVISIONAL

        evidence_refs.append({
            "source_type": "FAST_VALUATION_BASE",
            "reference": entity_input.fast_valuation_base_reference,
            "hash": entity_input.fast_valuation_base_canonical_hash,
        })
        evidence_refs.append({
            "source_type": "CAPITAL_STRUCTURE_INPUT",
            "reference": entity_input.capital_structure_reference,
            "hash": entity_input.capital_structure_canonical_hash,
        })

        assessment = FastWaccAssessment(
            ticker=ticker,
            cik=cik,
            legal_name=legal_name,
            source_fast_valuation_base_reference=entity_input.fast_valuation_base_reference,
            source_fast_valuation_base_hash=entity_input.fast_valuation_base_canonical_hash,
            source_capital_structure_reference=entity_input.capital_structure_reference,
            source_capital_structure_hash=entity_input.capital_structure_canonical_hash,
            cost_of_equity_details=coe_details,
            cost_of_debt_details=cod_details,
            capital_weights_details=weights_details,
            risk_free_rate=rf,
            equity_risk_premium=erp,
            levered_beta=beta,
            cost_of_equity=cost_of_equity,
            pre_tax_cost_of_debt=pre_tax_cod,
            marginal_tax_rate=tax_rate,
            after_tax_cost_of_debt=after_tax_cod,
            market_value_of_equity=mve,
            market_value_of_debt=mvd,
            equity_weight=eq_w,
            debt_weight=d_w,
            weighting_basis=weighting_basis,
            wacc=wacc_val,
            wacc_status=final_status,
            limitations=all_limitations,
            blocking_reasons=all_blocking,
            evidence_references=evidence_refs,
            valuation_authorization_status="NOT_AUTHORIZED",
            dcf_connection_status="NOT_IMPLEMENTED",
            generated_at=datetime.now(timezone.utc),
        )
        assessment.artifact_content_hash = assessment.compute_canonical_content_hash()

        return assessment
