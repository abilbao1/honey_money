"""Fast Valuation Foundation Adapter v1 (Block 1).

Pure in-memory adaptation:
- Authorizes Valuation Candidates into Fast Valuation Bases.
- Inventories Capital Structure without converting missing data to zero.
- Prepares verifiable Enterprise-to-Equity Bridge formulas while maintaining
  enterprise_value, equity_value, and equity_value_per_share as None.
"""

from typing import Tuple, List, Optional
from datetime import datetime, timezone

from src.engine.contracts.fast_valuation_foundation import (
    FastValuationBase,
    CapitalItemDetail,
    CapitalStructureInput,
    EnterpriseToEquityBridge,
    FastValuationFoundationPolicyV1,
    FastValuationBaseAuthorizationStatusEnum,
    ProjectionAnchorTreatmentEnum,
    CapitalItemAvailabilityStatusEnum,
    InvestmentAssetClassificationEnum,
    SharesInputStatusEnum,
    BridgeReadinessStatusEnum,
    BridgeCalculationStatusEnum,
)
from src.engine.contracts.valuation_fcff_input_candidate import (
    ValuationInputRoleEnum,
    ValuationInputCandidateStatusEnum,
)
from src.engine.loaders.fast_valuation_foundation_loader import FastValuationFoundationEntityInput


class FastValuationFoundationAdapter:
    """Adapts validated inputs into Fast Valuation Bases, Capital Structures, and Bridges."""

    def __init__(self, policy: FastValuationFoundationPolicyV1):
        self.policy = policy

    def adapt_entity(
        self,
        entity_input: FastValuationFoundationEntityInput,
    ) -> Tuple[FastValuationBase, CapitalStructureInput, EnterpriseToEquityBridge]:
        """Performs pure in-memory adaptation for a validated entity input."""
        candidate = entity_input.candidate

        # -------------------------------------------------------------
        # 1. Authorize Fast Valuation Base
        # -------------------------------------------------------------
        if self.policy.allow_currency_conversion:
            raise ValueError("Currency conversion is prohibited by policy.")
        if self.policy.allow_manual_override:
            raise ValueError("Manual override is prohibited by policy.")

        # Determine projection anchor treatment strictly from valuation_input_role (no ticker logic)
        if candidate.valuation_input_role == ValuationInputRoleEnum.BASE_YEAR_NORMALIZED_FCFF:
            anchor_treatment = ProjectionAnchorTreatmentEnum.BASE_YEAR_NORMALIZED_FCFF_PROJECTION_BASE
            treatment_limitation = (
                "Normalized FCFF represents a base-year projection anchor; "
                "not an intrinsic valuation forecast."
            )
        elif candidate.valuation_input_role == ValuationInputRoleEnum.MID_CYCLE_REFERENCE_FCFF:
            anchor_treatment = ProjectionAnchorTreatmentEnum.MID_CYCLE_REFERENCE_REQUIRES_SCENARIO_CONTEXT
            treatment_limitation = (
                "Normalized FCFF represents a mid-cycle reference over full cycle; "
                "requires scenario context and cannot be directly applied as t+1 forecast."
            )
        else:
            anchor_treatment = ProjectionAnchorTreatmentEnum.UNSPECIFIED
            treatment_limitation = "Unspecified projection treatment."

        base = FastValuationBase(
            ticker=candidate.ticker,
            cik=candidate.cik,
            legal_name=candidate.legal_name,
            source_candidate_run_id=candidate.source_productive_normalization_run_id,
            source_candidate_reference=f"data/runs/run_20260907_valuation_fcff_input_candidate_v1/{candidate.ticker}/valuation_fcff_input_candidate.json",
            source_candidate_filesystem_sha256=entity_input.candidate_filesystem_sha256,
            source_candidate_canonical_hash=entity_input.candidate_canonical_hash,
            valuation_input_role=candidate.valuation_input_role,
            source_normalization_role=candidate.normalization_role,
            normalized_fcff=candidate.normalized_fcff,
            currency=candidate.currency,
            authorization_status=FastValuationBaseAuthorizationStatusEnum.FAST_VALUATION_BASE_AUTHORIZED,
            projection_anchor_treatment=anchor_treatment,
            limitations=list(candidate.limitations) + [treatment_limitation],
            blocking_reasons=[],
            generated_at=datetime.now(timezone.utc),
        )
        base.artifact_content_hash = base.compute_canonical_content_hash()

        # Invariant assertion: exact numerical equality
        assert base.normalized_fcff == candidate.normalized_fcff, "Numerical divergence in normalized FCFF!"

        # -------------------------------------------------------------
        # 2. Inventory Capital Structure
        # -------------------------------------------------------------
        # Cash and Cash Equivalents
        cash_val = entity_input.cash_metric.get("value")
        cash_conf = entity_input.cash_metric.get("confidence")
        cash_obs = entity_input.cash_metric.get("observation_ref") or {}
        cash_ref = f"Form 10-K Acc:{cash_obs.get('accession_number')}" if cash_obs.get("accession_number") else "historical_financial_series.json"

        if cash_val is not None and isinstance(cash_val, (int, float)) and cash_val >= 0:
            cash_item = CapitalItemDetail(
                item_name="cash_and_cash_equivalents",
                value=float(cash_val),
                availability_status=CapitalItemAvailabilityStatusEnum.AVAILABLE_VERIFIED,
                classification=InvestmentAssetClassificationEnum.CASH_EQUIVALENT,
                source_reference=cash_ref,
                source_hash=cash_obs.get("source_tag"),
                as_of_date=cash_obs.get("filed_date") or entity_input.balance_sheet_date,
                confidence=cash_conf,
                notes="Audited carrying value of cash and cash equivalents.",
            )
        else:
            cash_item = CapitalItemDetail(
                item_name="cash_and_cash_equivalents",
                value=None,
                availability_status=CapitalItemAvailabilityStatusEnum.MISSING,
                classification=InvestmentAssetClassificationEnum.UNRESOLVED,
                notes="Cash and cash equivalents not available in verified series.",
            )

        # Eligible Short-Term Investments (missing in audited annual series)
        st_inv_item = CapitalItemDetail(
            item_name="eligible_short_term_investments",
            value=None,
            availability_status=CapitalItemAvailabilityStatusEnum.MISSING,
            classification=InvestmentAssetClassificationEnum.UNRESOLVED,
            notes="No separate short-term investments metric in ingested series. Conservative option: not deducted from net debt.",
        )

        # Total Debt
        debt_val = entity_input.total_debt_metric.get("value")
        debt_conf = entity_input.total_debt_metric.get("confidence")
        debt_obs = entity_input.total_debt_metric.get("observation_ref") or {}
        debt_reason = entity_input.total_debt_metric.get("selection_reason")
        debt_ref = f"Form 10-K Acc:{debt_obs.get('accession_number')}" if debt_obs.get("accession_number") else "historical_financial_series.json"

        if debt_val is not None and isinstance(debt_val, (int, float)) and debt_val >= 0:
            debt_item = CapitalItemDetail(
                item_name="total_debt",
                value=float(debt_val),
                availability_status=CapitalItemAvailabilityStatusEnum.AVAILABLE_VERIFIED,
                source_reference=debt_ref,
                source_hash=debt_obs.get("source_tag"),
                as_of_date=debt_obs.get("filed_date") or entity_input.balance_sheet_date,
                confidence=debt_conf,
                notes="Audited carrying amount of total debt instruments.",
            )
        else:
            debt_item = CapitalItemDetail(
                item_name="total_debt",
                value=None,
                availability_status=CapitalItemAvailabilityStatusEnum.MISSING,
                notes=f"Total debt not available in audited metrics (upstream reason: {debt_reason}). Does not default to zero.",
            )

        # Minority Interest (missing in audited series)
        minority_item = CapitalItemDetail(
            item_name="minority_interest",
            value=None,
            availability_status=CapitalItemAvailabilityStatusEnum.MISSING,
            notes="Minority interest not reported in audited annual series metrics.",
        )

        # Preferred Equity (missing in audited series)
        preferred_item = CapitalItemDetail(
            item_name="preferred_equity",
            value=None,
            availability_status=CapitalItemAvailabilityStatusEnum.MISSING,
            notes="Preferred equity not reported in audited annual series metrics.",
        )

        # Eligible Non-Operating Assets (missing in audited series)
        non_op_item = CapitalItemDetail(
            item_name="eligible_non_operating_assets",
            value=None,
            availability_status=CapitalItemAvailabilityStatusEnum.MISSING,
            classification=InvestmentAssetClassificationEnum.NON_OPERATING_ASSET,
            notes="Non-operating assets not verified in series. Does not default to zero; omitted from bridge.",
        )

        # Diluted Shares Outstanding
        shares_val = entity_input.diluted_shares_metric.get("value")
        shares_conf = entity_input.diluted_shares_metric.get("confidence")
        shares_obs = entity_input.diluted_shares_metric.get("observation_ref") or {}
        shares_ref = f"Form 10-K Acc:{shares_obs.get('accession_number')}" if shares_obs.get("accession_number") else "historical_financial_series.json"

        if shares_val is not None and isinstance(shares_val, (int, float)) and shares_val > 0:
            shares_item = CapitalItemDetail(
                item_name="diluted_shares_outstanding",
                value=float(shares_val),
                availability_status=CapitalItemAvailabilityStatusEnum.AVAILABLE_VERIFIED,
                source_reference=shares_ref,
                source_hash=shares_obs.get("source_tag"),
                as_of_date=shares_obs.get("filed_date") or entity_input.shares_date,
                confidence=shares_conf,
                notes="Audited weighted average number of diluted shares outstanding.",
            )
            shares_input_status = SharesInputStatusEnum.AVAILABLE_DILUTED_SHARES
        else:
            shares_item = CapitalItemDetail(
                item_name="diluted_shares_outstanding",
                value=None,
                availability_status=CapitalItemAvailabilityStatusEnum.MISSING,
                notes="Diluted shares count missing in series metrics.",
            )
            shares_input_status = SharesInputStatusEnum.BLOCKED_MISSING_SHARE_COUNT

        # Evaluate Capital Structure Status
        cap_blocking_reasons: List[str] = []
        if cash_item.availability_status != CapitalItemAvailabilityStatusEnum.AVAILABLE_VERIFIED:
            cap_blocking_reasons.append("BLOCKED_MISSING_CASH_AND_EQUIVALENTS")
        if debt_item.availability_status != CapitalItemAvailabilityStatusEnum.AVAILABLE_VERIFIED:
            cap_blocking_reasons.append("BLOCKED_MISSING_TOTAL_DEBT")
        if shares_input_status == SharesInputStatusEnum.BLOCKED_MISSING_SHARE_COUNT:
            cap_blocking_reasons.append("BLOCKED_MISSING_SHARE_COUNT")

        if len(cap_blocking_reasons) > 0:
            cap_status = BridgeReadinessStatusEnum.BLOCKED
        else:
            # Cash, debt, and shares exist. Non-operating assets and short-term investments are missing.
            # Conservative option: mark PROVISIONAL.
            cap_status = BridgeReadinessStatusEnum.PROVISIONAL

        cap_struct = CapitalStructureInput(
            ticker=candidate.ticker,
            cik=candidate.cik,
            legal_name=candidate.legal_name,
            cash_and_cash_equivalents=cash_item,
            eligible_short_term_investments=st_inv_item,
            total_debt=debt_item,
            minority_interest=minority_interest_item if 'minority_interest_item' in locals() else minority_item,
            preferred_equity=preferred_item,
            eligible_non_operating_assets=non_op_item,
            diluted_shares_outstanding=shares_item,
            currency=candidate.currency,
            balance_sheet_date=entity_input.balance_sheet_date,
            shares_date=entity_input.shares_date,
            source_references=[entity_input.financial_series_reference],
            input_status=cap_status,
            shares_input_status=shares_input_status,
            blocking_reasons=cap_blocking_reasons,
            generated_at=datetime.now(timezone.utc),
        )
        cap_struct.artifact_content_hash = cap_struct.compute_canonical_content_hash()

        # -------------------------------------------------------------
        # 3. Prepare Enterprise-to-Equity Bridge
        # -------------------------------------------------------------
        # Net debt calculation: only if total_debt and cash are available
        if debt_item.value is not None and cash_item.value is not None:
            # st_inv not subtracted as conservative measure since it's MISSING
            net_debt_val = float(debt_item.value - cash_item.value)
        else:
            net_debt_val = None

        if cap_status == BridgeReadinessStatusEnum.BLOCKED:
            bridge_status = BridgeReadinessStatusEnum.BLOCKED
            calc_status = BridgeCalculationStatusEnum.BLOCKED
            bridge_blocking_reasons = list(cap_blocking_reasons)
        else:
            bridge_status = BridgeReadinessStatusEnum.PROVISIONAL
            calc_status = BridgeCalculationStatusEnum.INPUTS_PREPARED
            bridge_blocking_reasons = []

        bridge = EnterpriseToEquityBridge(
            ticker=candidate.ticker,
            valuation_base_reference=f"FastValuationBase({candidate.ticker})",
            capital_structure_reference=f"CapitalStructureInput({candidate.ticker})",
            net_debt=net_debt_val,
            enterprise_value=None,
            equity_value=None,
            equity_value_per_share=None,
            bridge_readiness_status=bridge_status,
            calculation_status=calc_status,
            blocking_reasons=bridge_blocking_reasons,
            generated_at=datetime.now(timezone.utc),
        )
        bridge.artifact_content_hash = bridge.compute_canonical_content_hash()

        return base, cap_struct, bridge
