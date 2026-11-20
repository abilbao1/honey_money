import os
import json
import hashlib
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional, Tuple

from src.screening.historical_contracts import (
    FactObservationRef,
    CandidateObservation,
    MetricObservation,
    DerivedFinancialMetric,
    HistoricalAnnualPeriod,
    HistoricalLineage,
    HistoricalCoverageSummary,
    HistoricalFinancialSeriesContract,
    HistoricalSeriesAuditReport,
    HistoricalCoverageItem,
    HistoricalCoverageReport,
)
from src.screening.foreign_issuer_support import (
    resolve_homogeneous_standard_and_currency,
    is_monetary_currency_unit,
)

# Canonical Historical Exporter Authority
IS_CANONICAL_EXPORTER = True
CANONICAL_CONTRACT_VERSION = "1.5.0"

# Explicit tax policy constants (Tax Rate Anomaly Policy v1.0.0)
TAX_RATE_ANOMALY_POLICY_VERSION = "1.0.0"
LOW_RATE_REVIEW_THRESHOLD = 0.10
HIGH_RATE_REVIEW_THRESHOLD = 0.40
TAX_RATE_ANOMALY_POLICY_STATUS = "PROVISIONAL"

# Explicit tag precedence rules
TAG_PRECEDENCE = {
    'revenue': [
        'revenuefromcontractwithcustomerexcludingassessedtax',
        'salesrevenuenet',
        'revenuefromcontractwithcustomerincludingassessedtax',
        'revenues',
        'revenuewithcontractwithcustomerexcludingassessedtax',
        'revenuemineralsales',
        'oilandgasrevenue',
        'revenuefromcontractswithcustomers',
        'revenue',
        'grossrevenue',
    ],
    'cost_of_revenue': [
        'costofsales',
        'costofgoodsandservicessold',
        'costofgoodssold',
        'costofservices',
        'costofrevenue',
    ],
    'operating_income': [
        'operatingincomeloss',
        'profitlossfromoperatingactivities',
        'operatingprofit',
    ],
    'gross_profit': [
        'grossprofit',
    ],
    'net_income': [
        'netincomeloss',
        'profitloss',
    ],
    'cfo': [
        'netcashprovidedbyusedinoperatingactivities',
        'netcashprovidedbyusedinoperatingactivitiescontinuingoperations',
        'cashflowsfromusedinoperatingactivities',
    ],
    'capex': [
        'paymentstoacquirepropertyplantandequipment',
        'paymentstoacquireproductiveassets',
        'capitalexpenditures',
        'purchaseofpropertyplantandequipment',
        'paymentstoexploreanddevelopoilandgasproperties',
        'additionstooilandgasproperties',
        'purchaseofpropertyplantandequipmentclassifiedasinvestingactivities',
        'purchaseofpropertyplantandequipmentandintangibleassets',
        'paymentsforpropertyplantandequipmentclassifiedasinvestingactivities',
    ],
    'depreciation_amortization': [
        'depreciationdepletionandamortization',
        'depreciationandamortization',
        'depreciation',
        'amortizationofintangibleassets',
        'depreciationandamortisationexpense',
        'depreciationexpense',
        'amortisationexpense',
    ],
    'interest_expense': [
        'interestexpense',
        'interestexpensenonoperating',
        'interestexpensedebt',
        'interestanddebtexpense',
        'interestincomeexpensenet',
        'interestexpenseoperating',
        'financecosts',
        'interestexpenseborrowings',
    ],
    'interest_paid': [
        'interestpaidnet',
        'interestpaid',
        'interestpaidduringperiod',
        'cashinterestpaid',
        'interestpaidclassifiedasoperatingactivities',
        'interestpaidclassifiedasfinancingactivities',
    ],
    'income_tax_expense': [
        'incometaxexpensebenefit',
        'incometaxexpensecontinuingoperations',
        'incometaxexpense',
    ],
    'cash_taxes_paid': [
        'incometaxespaidnet',
        'incometaxespaid',
        'cashtaxespaid',
        'incometaxespaidrefundclassifiedasoperatingactivities',
    ],
    'pretax_income': [
        'incomelossfromcontinuingoperationsbeforeincometaxesminorityinterestandincomelossfromequitymethodinvestments',
        'incomelossfromcontinuingoperationsbeforeincometaxesextraordinaryitemsnoncontrollinginterest',
        'incomelossfromcontinuingoperationsbeforeincometaxes',
        'incomelossfromcontinuingoperationsbeforeincometaxesdomestic',
        'profitlossbeforetax',
    ],
    'diluted_shares': [
        'weightedaveragenumberofdilutedsharesoutstanding',
        'weightedaveragenumberofsharesoutstandingdiluted',
        'adjustedweightedaverageshares',
        'dilutedweightedaverageshares',
    ],
    'cash_and_equivalents': [
        'cashandcashequivalentsatcarryingvalue',
        'cashandcashequivalents',
        'cash',
    ],
    'total_debt': [
        'debtlongtermandshorttermcombinedamount',
        'longtermdebtandcapitalleaseobligations',
        'longtermdebt',
        'borrowings',
        'longtermborrowings',
        'currentportionoflongtermborrowings',
        'currentfinancialliabilities',
        'noncurrentborrowings',
        'noncurrentfinancialliabilities',
    ],
    'short_term_debt': [
        'longtermdebtcurrent',
        'debtcurrent',
        'shorttermborrowings',
        'notespayablecurrent',
        'currentportionoflongtermborrowings',
        'currentfinancialliabilities',
    ],
    'long_term_debt': [
        'longtermdebtnoncurrent',
        'longtermdebt',
        'longtermdebtandcapitalleaseobligations',
        'longtermborrowings',
        'longtermnotesandloans',
        'noncurrentborrowings',
        'noncurrentfinancialliabilities',
    ],
    'finance_lease_liability': [
        'financeleaseliability',
        'financeleaseliabilitycurrent',
        'financeleaseliabilitynoncurrent',
        'capitalleaseobligations',
        'capitalleaseslessee',
        'leaseliabilities',
        'leaseliabilitiescurrent',
        'leaseliabilitiesnoncurrent',
    ],
    'total_assets': [
        'assets',
        'assetstotal',
    ],
    'current_assets': [
        'assetscurrent',
        'currentassets',
    ],
    'current_liabilities': [
        'liabilitiescurrent',
        'currentliabilities',
    ],
    'sbc': [
        'sharebasedcompensation',
        'stockbasedcompensation',
        'allocatedsharebasedcompensationexpense',
        'sharebasedpayments',
        'expensefromsharebasedpaymenttransactions',
    ],
    'short_term_investments': [
        'shortterminvestments',
        'marketablesecuritiescurrent',
        'availableforsalesecuritiesdebtsecuritiescurrent',
        'availableforsalesecuritiescurrent',
        'availablesalesecuritiescurrent',
        'availablesaleresecuritiescurrent',
        'tradingsecuritiescurrent',
        'othercurrentfinancialassets',
    ],
    'current_finance_lease_liabilities': [
        'financeleaseliabilitycurrent',
        'capitalleaseliabilitiescurrent',
        'capitalleaseobligationscurrent',
        'leaseliabilitiescurrent',
    ],
    'goodwill': [
        'goodwill',
    ],
    'intangibles': [
        'intangibleassetsnetexcludinggoodwill',
        'finitelivedintangibleassetsnet',
        'intangibleassetsotherthangoodwill',
    ],
    'stockholders_equity': [
        'stockholdersequity',
        'stockholdersequityincludingportionattributabletononcontrollinginterest',
        'equity',
        'equityattributabletoownersofparent',
    ],
    'noncurrent_finance_lease_liabilities': [
        'financeleaseliabilitynoncurrent',
        'capitalleaseliabilitiesnoncurrent',
        'capitalleaseobligationsnoncurrent',
        'leaseliabilitiesnoncurrent',
    ],
    'current_operating_lease_liabilities': [
        'operatingleaseliabilitycurrent',
    ],
    'noncurrent_operating_lease_liabilities': [
        'operatingleaseliabilitynoncurrent',
    ],
    'total_noncurrent_liabilities': [
        'liabilitiesnoncurrent',
        'noncurrentliabilities',
    ],
    'total_liabilities': [
        'liabilities',
        'liabilitiestotal',
    ],
    'deferred_revenue_current': [
        'contractwithcustomerliabilitycurrent',
        'deferredrevenuecurrent',
        'currentcontractliabilities',
    ],
    'noncurrent_deferred_revenue': [
        'contractwithcustomerliabilitynoncurrent',
        'deferredrevenuenoncurrent',
    ],
    'noncurrent_deferred_tax_liabilities': [
        'deferredincometaxliabilitiesnet',
        'deferredincometaxliabilities',
        'deferredtaxliabilitiesnoncurrent',
    ],
    'other_noncurrent_liabilities': [
        'otherliabilitiesnoncurrent',
    ],
    'pension_liabilities_noncurrent': [
        'pensionandotherpostretirementdefinedbenefitplansliabilitiesnoncurrent',
        'pensionliabilitiesnoncurrent',
    ],
    'retained_earnings': [
        'retainedearningsaccumulateddeficit',
        'retainedearningsunappropriated',
        'retainedearnings',
    ],
    'accounts_receivable': [
        'accountsreceivablenetcurrent',
        'receivablesnetcurrent',
        'tradeandothercurrentreceivables',
        'tradereceivables',
    ],
    'inventory': [
        'inventorynet',
        'inventorygross',
        'inventories',
    ],
    'accounts_payable': [
        'accountspayablecurrent',
        'accountspayableandaccruedliabilitiescurrent',
        'tradeandothercurrentpayables',
        'tradepayables',
    ],
    'contract_liabilities': [
        'contractwithcustomerliabilitycurrent',
        'deferredrevenuecurrent',
        'currentcontractliabilities',
        'contractliabilities',
    ],
    'accrued_operating_liabilities': [
        'accruedliabilitiescurrent',
        'otheraccruedliabilitiescurrent',
        'otherliabilitiescurrent',
        'employeerelatedliabilitiescurrent',
    ],
    'other_operating_current_assets': [
        'otherassetscurrent',
        'prepaidexpenseandotherassetscurrent',
    ],
}

METRIC_TO_CONCEPT = {
    'revenue': 'revenue',
    'cost_of_revenue': 'cost_of_revenue',
    'operating_income': 'operating_income',
    'gross_profit': 'gross_profit',
    'net_income': 'net_income',
    'cfo': 'operating_cash_flow',
    'capex': 'capex',
    'depreciation_amortization': 'depreciation_and_amortization',
    'interest_expense': 'interest_expense',
    'interest_paid': 'interest_paid',
    'income_tax_expense': 'income_tax_expense',
    'cash_taxes_paid': 'cash_taxes_paid',
    'pretax_income': 'pretax_income',
    'diluted_shares': 'shares_diluted_weighted_avg',
    'cash_and_equivalents': 'cash_and_equivalents',
    'total_debt': 'total_debt',
    'short_term_debt': 'short_term_debt',
    'long_term_debt': 'long_term_debt',
    'finance_lease_liability': 'finance_lease_liability',
    'total_assets': 'total_assets',
    'current_assets': 'total_current_assets',
    'current_liabilities': 'total_current_liabilities',
    'sbc': 'stock_based_compensation',
    'short_term_investments': 'short_term_investments',
    'current_finance_lease_liabilities': 'current_finance_lease_liabilities',
    'goodwill': 'goodwill',
    'intangibles': 'intangibles',
    'stockholders_equity': 'stockholders_equity',
    'noncurrent_finance_lease_liabilities': 'noncurrent_finance_lease_liabilities',
    'current_operating_lease_liabilities': 'current_operating_lease_liabilities',
    'noncurrent_operating_lease_liabilities': 'noncurrent_operating_lease_liabilities',
    'total_noncurrent_liabilities': 'total_noncurrent_liabilities',
    'total_liabilities': 'total_liabilities',
    'deferred_revenue_current': 'deferred_revenue_current',
    'noncurrent_deferred_revenue': 'noncurrent_deferred_revenue',
    'noncurrent_deferred_tax_liabilities': 'noncurrent_deferred_tax_liabilities',
    'other_noncurrent_liabilities': 'other_noncurrent_liabilities',
    'pension_liabilities_noncurrent': 'pension_liabilities_noncurrent',
    'retained_earnings': 'retained_earnings',
    'accounts_receivable': 'accounts_receivable',
    'inventory': 'inventory',
    'accounts_payable': 'accounts_payable',
    'contract_liabilities': 'contract_liabilities',
    'accrued_operating_liabilities': 'accrued_operating_liabilities',
    'other_operating_current_assets': 'other_operating_current_assets',
}

# sha256 of a source file, computed once per process (the file is ~1.4 GB).
_SOURCE_HASHES: Dict[tuple, str] = {}


class HistoricalExporter:
    IS_CANONICAL_EXPORTER = True
    CANONICAL_CONTRACT_VERSION = "1.5.0"

    def __init__(self, source_dataset_path: str = "data/sec_edgar/companyfacts.zip"):
        self.source_dataset_path = source_dataset_path
        self._source_hash: Optional[str] = None

    def get_source_dataset_hash(self) -> str:
        if self._source_hash:
            return self._source_hash
        if not os.path.exists(self.source_dataset_path):
            return "SOURCE_DATASET_NOT_FOUND"
        st = os.stat(self.source_dataset_path)
        key = (os.path.abspath(self.source_dataset_path), st.st_size, st.st_mtime_ns)
        if key not in _SOURCE_HASHES:
            h = hashlib.sha256()
            with open(self.source_dataset_path, "rb") as f:
                while chunk := f.read(10 * 1024 * 1024):
                    h.update(chunk)
            _SOURCE_HASHES[key] = h.hexdigest()
        self._source_hash = _SOURCE_HASHES[key]
        return self._source_hash

    def _resolve_debt_for_year(
        self,
        ticker: str,
        fy: int,
        candidates_by_metric_fy: Dict[str, Dict[int, List[dict]]],
        period_metrics: Dict[str, MetricObservation],
        audit_candidates_dict: Dict[str, Dict[str, List[CandidateObservation]]],
        audit_findings: List[str],
    ) -> MetricObservation:
        """
        Hierarchically resolves canonical total debt for a given fiscal year.
        Strictly follows:
        1. Prioritize direct aggregates (DebtLongtermAndShorttermCombinedAmount, LongTermDebtAndCapitalLeaseObligations,
           or LongTermDebt if disambiguated as total debt).
        2. Disambiguate LongTermDebt vs LongTermDebtCurrent + LongTermDebtNoncurrent (prevents double counting).
        3. Do NOT blindly accept DebtInstrumentCarryingAmount without component cross-reconciliation.
        4. Reconcile aggregate vs sum(current + noncurrent) with < 0.1% tolerance; flag conflicts if mismatched.
        5. Segregate Finance Lease Liabilities and explicitly populate debt metadata:
           debt_resolution_method, includes_finance_leases, total_debt_excluding_finance_leases,
           total_debt_including_finance_leases, reconciliation_status, reconciliation_details.
        """
        total_cands = candidates_by_metric_fy.get("total_debt", {}).get(fy, [])
        st_cands = candidates_by_metric_fy.get("short_term_debt", {}).get(fy, [])
        lt_cands = candidates_by_metric_fy.get("long_term_debt", {}).get(fy, [])
        fl_cands = candidates_by_metric_fy.get("finance_lease_liability", {}).get(fy, [])

        all_debt_facts = total_cands + st_cands + lt_cands + fl_cands

        def _get_best_fact(tag_name: str) -> Optional[dict]:
            matches = [f for f in all_debt_facts if str(f.get("source_tag") or "").lower() == tag_name.lower()]
            if not matches:
                return None
            matches.sort(key=lambda x: (x.get("filed") or "", x.get("end") or ""), reverse=True)
            return matches[0]

        # Component facts
        f_comb = (
            _get_best_fact("debtlongtermandshorttermcombinedamount")
            or _get_best_fact("borrowings")
        )
        f_ltd_cap = _get_best_fact("longtermdebtandcapitalleaseobligations")
        f_ltd = _get_best_fact("longtermdebt")
        f_debt_inst = _get_best_fact("debtinstrumentcarryingamount")

        f_ltd_cur = (
            _get_best_fact("longtermdebtcurrent")
            or _get_best_fact("currentportionoflongtermborrowings")
            or _get_best_fact("currentfinancialliabilities")
        )
        f_debt_cur = _get_best_fact("debtcurrent")
        f_st_borrow = _get_best_fact("shorttermborrowings")
        f_notes_cur = _get_best_fact("notespayablecurrent")

        f_ltd_noncur = (
            _get_best_fact("longtermdebtnoncurrent")
            or _get_best_fact("noncurrentborrowings")
            or _get_best_fact("longtermborrowings")
            or _get_best_fact("noncurrentfinancialliabilities")
        )
        f_notes_noncur = _get_best_fact("notesandloanspayablenoncurrent")

        f_fl_agg = (
            _get_best_fact("financeleaseliability")
            or _get_best_fact("capitalleaseobligations")
            or _get_best_fact("leaseliabilities")
        )
        f_fl_cur = (
            _get_best_fact("financeleaseliabilitycurrent")
            or _get_best_fact("leaseliabilitiescurrent")
        )
        f_fl_noncur = (
            _get_best_fact("financeleaseliabilitynoncurrent")
            or _get_best_fact("leaseliabilitiesnoncurrent")
        )

        # Step 1: Disambiguation of LongTermDebt
        ltd_is_total_aggregate = False
        if f_ltd and f_ltd_cur and f_ltd_noncur:
            val_ltd = float(f_ltd["val"])
            val_cur = float(f_ltd_cur["val"])
            val_noncur = float(f_ltd_noncur["val"])
            if abs(val_ltd - (val_cur + val_noncur)) / max(abs(val_ltd), 1.0) < 0.001:
                ltd_is_total_aggregate = True
                audit_findings.append(
                    f"{ticker} FY{fy} debt: Disambiguated LongTermDebt ({val_ltd}) as consolidated total debt "
                    f"matching LongTermDebtCurrent ({val_cur}) + LongTermDebtNoncurrent ({val_noncur}). Prevented double counting."
                )

        # Step 2: Current debt component
        cur_val: Optional[float] = None
        cur_tag: Optional[str] = None
        cur_fact: Optional[dict] = None
        for cand in [f_ltd_cur, f_debt_cur, f_st_borrow, f_notes_cur]:
            if cand is not None:
                cur_val = float(cand["val"])
                cur_tag = cand.get("source_tag")
                cur_fact = cand
                break

        # Step 3: Noncurrent debt component
        noncur_val: Optional[float] = None
        noncur_tag: Optional[str] = None
        noncur_fact: Optional[dict] = None
        if f_ltd_noncur:
            noncur_val = float(f_ltd_noncur["val"])
            noncur_tag = f_ltd_noncur.get("source_tag")
            noncur_fact = f_ltd_noncur
        elif f_ltd and not ltd_is_total_aggregate:
            noncur_val = float(f_ltd["val"])
            noncur_tag = f_ltd.get("source_tag")
            noncur_fact = f_ltd
        elif f_notes_noncur:
            noncur_val = float(f_notes_noncur["val"])
            noncur_tag = f_notes_noncur.get("source_tag")
            noncur_fact = f_notes_noncur

        sum_components = None
        if cur_val is not None or noncur_val is not None:
            sum_components = (cur_val or 0.0) + (noncur_val or 0.0)

        # Step 4: Resolve base debt (excluding finance leases)
        base_debt: Optional[float] = None
        res_method: str = "COMPONENT_SUMMATION"
        rec_status: str = "NO_COMPONENTS_FOUND"
        chosen_fact: Optional[dict] = None
        includes_leases_in_chosen: bool = False
        rec_details: Dict[str, Any] = {
            "current_component": cur_val,
            "current_tag": cur_tag,
            "noncurrent_component": noncur_val,
            "noncurrent_tag": noncur_tag,
            "sum_components": sum_components,
        }

        if f_comb:
            comb_val = float(f_comb["val"])
            chosen_fact = f_comb
            res_method = "DIRECT_AGGREGATE"
            if sum_components is not None:
                diff = abs(comb_val - sum_components)
                rel_diff = diff / max(abs(comb_val), 1.0)
                if rel_diff < 0.001:
                    base_debt = comb_val
                    rec_status = "RECONCILED_EXACT" if diff == 0 else "RECONCILED_WITHIN_TOLERANCE"
                else:
                    base_debt = comb_val
                    rec_status = "AMBIGUOUS_CONFLICT"
                    audit_findings.append(
                        f"{ticker} FY{fy} debt: Conflict between aggregate DebtLongtermAndShorttermCombinedAmount ({comb_val}) "
                        f"and sum of components ({sum_components})."
                    )
                rec_details.update({"aggregate_val": comb_val, "diff": diff, "rel_diff": rel_diff})
            else:
                base_debt = comb_val
                rec_status = "NO_COMPONENTS_FOUND"
                rec_details.update({"aggregate_val": comb_val})

        elif ltd_is_total_aggregate and f_ltd:
            val_ltd = float(f_ltd["val"])
            chosen_fact = f_ltd
            base_debt = val_ltd
            res_method = "DIRECT_AGGREGATE"
            diff = abs(val_ltd - sum_components) if sum_components is not None else 0.0
            rec_status = "RECONCILED_EXACT" if diff == 0 else "RECONCILED_WITHIN_TOLERANCE"
            rec_details.update({"aggregate_val": val_ltd, "diff": diff})

        elif sum_components is not None:
            base_debt = sum_components
            chosen_fact = noncur_fact or cur_fact
            res_method = "COMPONENT_SUMMATION"
            rec_status = "NO_AGGREGATE_COMPONENT_SUMMED"
            rec_details.update({"sum_components": sum_components})

        elif f_ltd_cap:
            agg_val = float(f_ltd_cap["val"])
            chosen_fact = f_ltd_cap
            base_debt = agg_val
            includes_leases_in_chosen = True
            res_method = "DIRECT_AGGREGATE"
            rec_status = "INCLUDES_CAPITAL_LEASES"
            rec_details.update({"aggregate_val": agg_val})

        elif f_debt_inst:
            inst_val = float(f_debt_inst["val"])
            chosen_fact = f_debt_inst
            base_debt = inst_val
            res_method = "DIRECT_AGGREGATE_FALLBACK"
            rec_status = "AMBIGUOUS_CONFLICT"
            audit_findings.append(
                f"{ticker} FY{fy} debt: DebtInstrumentCarryingAmount ({inst_val}) used as fallback without component reconciliation."
            )
            rec_details.update({"instrument_carrying_amount": inst_val})

        # Step 5: Resolve Finance Lease Liabilities
        fl_val = 0.0
        fl_tag = None
        if f_fl_agg:
            fl_val = float(f_fl_agg["val"])
            fl_tag = f_fl_agg.get("source_tag")
        elif f_fl_cur or f_fl_noncur:
            c_fl = float(f_fl_cur["val"]) if f_fl_cur else 0.0
            nc_fl = float(f_fl_noncur["val"]) if f_fl_noncur else 0.0
            fl_val = c_fl + nc_fl
            fl_tag = f"{f_fl_cur.get('source_tag') if f_fl_cur else ''}+{f_fl_noncur.get('source_tag') if f_fl_noncur else ''}"

        rec_details["finance_lease_liability"] = fl_val
        rec_details["finance_lease_tag"] = fl_tag

        if base_debt is not None:
            if includes_leases_in_chosen:
                tot_inc_leases = base_debt
                tot_ex_leases = max(base_debt - fl_val, 0.0)
            else:
                tot_ex_leases = base_debt
                tot_inc_leases = base_debt + fl_val
        else:
            tot_ex_leases = None
            tot_inc_leases = None

        if chosen_fact is None:
            return MetricObservation(
                value=None,
                source_concept="total_debt",
                confidence="INSUFFICIENT",
                selection_reason="NO_CANDIDATE_OBSERVATIONS_FOUND",
                reconciliation_status="NO_DATA",
                debt_resolution_method="UNRESOLVED",
            )

        winner_tag = chosen_fact.get("source_tag") or "total_debt"
        winner_form = chosen_fact.get("form") or "10-K"
        winner_filed = chosen_fact.get("filed") or ""
        winner_accn = chosen_fact.get("accession_number") or ""
        winner_unit = chosen_fact.get("unit") or "USD"
        winner_frame = chosen_fact.get("frame")

        restatement_status = "ORIGINAL"
        if "10-K/A" in winner_form:
            restatement_status = "RESTATED_10KA"
        elif any(amend_form in winner_form for amend_form in ("20-F/A", "40-F/A", "6-K/A")):
            restatement_status = "RESTATED_AMENDMENT"

        obs = MetricObservation(
            value=tot_ex_leases,
            unit=winner_unit,
            scale=1.0,
            confidence="HIGH" if rec_status in ("RECONCILED_EXACT", "RECONCILED_WITHIN_TOLERANCE", "NO_AGGREGATE_COMPONENT_SUMMED") else "MEDIUM",
            source_concept="total_debt",
            source_tag=winner_tag,
            form=winner_form,
            filed_date=winner_filed,
            accession_number=winner_accn,
            frame=winner_frame,
            candidate_count=len(all_debt_facts),
            selection_reason=f"{res_method}: {winner_tag} ({rec_status})",
            restatement_status=restatement_status,
            observation_ref=FactObservationRef(
                source_tag=winner_tag,
                concept="total_debt",
                accession_number=winner_accn,
                filed_date=winner_filed,
                form=winner_form,
                frame=winner_frame,
            ),
            debt_resolution_method=res_method,
            includes_finance_leases=False,
            total_debt_excluding_finance_leases=tot_ex_leases,
            total_debt_including_finance_leases=tot_inc_leases,
            reconciliation_status=rec_status,
            reconciliation_details=rec_details,
        )

        audited_cands: List[CandidateObservation] = []
        for cand in all_debt_facts:
            tag = str(cand.get("source_tag") or "")
            c_form = cand.get("form") or "10-K"
            c_filed = cand.get("filed") or ""
            c_accn = cand.get("accession_number") or ""
            c_val = float(cand.get("val") or 0.0)
            is_winner = (tag == winner_tag and c_filed == winner_filed and c_accn == winner_accn)
            audited_cands.append(CandidateObservation(
                source_tag=tag,
                concept="total_debt",
                form=c_form,
                filed_date=c_filed,
                accession_number=c_accn,
                val=c_val,
                unit=cand.get("unit") or "USD",
                status="SELECTED" if is_winner else "ALTERNATIVE_OR_COMPONENT",
                reason=f"{res_method} ({rec_status})" if is_winner else f"Component/alternative tag {tag}",
            ))
        if "total_debt" not in audit_candidates_dict:
            audit_candidates_dict["total_debt"] = {}
        audit_candidates_dict["total_debt"][str(fy)] = audited_cands

        return obs

    def export_series(
        self,
        ticker: str,
        cik: str,
        sec_raw_facts: Dict[str, Any],
        upstream_run_id: str,
        data_cutoff: str = "2026-09-04T00:00:00Z",
        output_base_dir: str = "outputs/historical",
        requested_years: int = 5,
        metrics_engine_version: Optional[str] = None,
        persist_to_disk: bool = True,
    ) -> Tuple[HistoricalFinancialSeriesContract, HistoricalSeriesAuditReport, Dict[str, str]]:
        if metrics_engine_version is None:
            if "og_capex" in upstream_run_id or "repx_capex" in upstream_run_id:
                metrics_engine_version = "1.1.0-og-capex"
            else:
                metrics_engine_version = "1.0.0"
        source_hash = self.get_source_dataset_hash()
        padded_cik = str(cik).zfill(10)
        norm_cutoff = data_cutoff[:10] if len(data_cutoff) >= 10 else data_cutoff

        annual_bucket = sec_raw_facts.get("annual", {})

        # Collect all annual monetary accounting facts across all concepts to determine homogeneous standard and currency
        all_annual_facts = []
        for c_list in annual_bucket.values():
            if isinstance(c_list, list):
                for f in c_list:
                    if isinstance(f, dict):
                        tax = str(f.get("taxonomy") or "").upper()
                        unit = str(f.get("unit") or "")
                        if ("IFRS" in tax or "GAAP" in tax) and is_monetary_currency_unit(unit):
                            all_annual_facts.append(f)

        requested_roic_years = requested_years
        required_balance_periods = requested_roic_years + 1

        homog_profile = resolve_homogeneous_standard_and_currency(
            annual_facts_pool=all_annual_facts,
            data_cutoff=data_cutoff,
            required_periods=required_balance_periods,
        )
        primary_standard = homog_profile.get("primary_standard", "US_GAAP")
        primary_currency = homog_profile.get("primary_currency", "USD")
        has_std_break = homog_profile.get("accounting_standard_break", False)
        has_curr_break = homog_profile.get("currency_break", False)

        INSTANT_METRICS = {
            'total_debt',
            'short_term_debt',
            'long_term_debt',
            'finance_lease_liability',
            'total_assets',
            'current_assets',
            'current_liabilities',
            'cash_and_equivalents',
            'short_term_investments',
            'current_finance_lease_liabilities',
            'goodwill',
            'intangibles',
            'stockholders_equity',
            'noncurrent_finance_lease_liabilities',
            'current_operating_lease_liabilities',
            'noncurrent_operating_lease_liabilities',
            'total_noncurrent_liabilities',
            'total_liabilities',
            'deferred_revenue_current',
            'noncurrent_deferred_revenue',
            'noncurrent_deferred_tax_liabilities',
            'other_noncurrent_liabilities',
            'pension_liabilities_noncurrent',
            'retained_earnings',
            'accounts_receivable',
            'inventory',
            'accounts_payable',
            'contract_liabilities',
            'accrued_operating_liabilities',
            'other_operating_current_assets',
        }

        # Step 1: Discover authoritative fiscal periods and their period_end_dates from flow metrics
        core_flow_concepts = ['revenue', 'operating_income', 'net_income', 'cfo', 'operating_cash_flow']
        core_flow_facts = []
        for c_flow in core_flow_concepts:
            if c_flow in annual_bucket:
                core_flow_facts.extend(annual_bucket[c_flow])
            for tag in TAG_PRECEDENCE.get(c_flow, []):
                if tag in annual_bucket:
                    core_flow_facts.extend(annual_bucket[tag])

        fy_to_period_end: Dict[int, str] = {}
        period_end_to_fy: Dict[str, int] = {}
        discovered_fys = set()

        for f in core_flow_facts:
            filed = f.get("filed") or ""
            if filed and filed[:10] > norm_cutoff:
                continue
            end_date = f.get("end") or ""
            if not end_date or len(end_date) < 4:
                continue

            # Standard and currency filter
            f_tax = f.get("taxonomy")
            if f_tax:
                if "ifrs" in str(f_tax).lower():
                    f_tax_norm = "IFRS"
                elif "gaap" in str(f_tax).lower():
                    f_tax_norm = "US_GAAP"
                else:
                    f_tax_norm = None
                if f_tax_norm and f_tax_norm != primary_standard:
                    continue
            f_unit = str(f.get("unit") or "").upper().strip()
            if is_monetary_currency_unit(f_unit) and f_unit != primary_currency:
                continue

            # Check annual duration if start is present
            start_date = f.get("start")
            if start_date and start_date != end_date:
                try:
                    d_days = (datetime.strptime(end_date, "%Y-%m-%d") - datetime.strptime(start_date, "%Y-%m-%d")).days
                    if d_days < 330:
                        continue  # Skip quarterly/interim facts
                except Exception:
                    pass

            end_year = int(end_date[:4])
            end_month = int(end_date[5:7]) if len(end_date) >= 7 else 12
            frame = f.get("frame") or ""
            resolved_fy = None
            if frame.startswith("FY") and len(frame) >= 6:
                try:
                    resolved_fy = int(frame[2:6])
                except Exception:
                    resolved_fy = None

            if not resolved_fy:
                raw_fy = f.get("fy")
                if raw_fy and end_month in (1, 2) and raw_fy in (end_year, end_year - 1):
                    resolved_fy = raw_fy
                else:
                    resolved_fy = end_year

            if 2010 <= resolved_fy <= 2026:
                discovered_fys.add(resolved_fy)
                if resolved_fy not in fy_to_period_end or end_date > fy_to_period_end[resolved_fy]:
                    fy_to_period_end[resolved_fy] = end_date
                    period_end_to_fy[end_date] = resolved_fy

        # Rule: required_balance_periods = requested_roic_years + 1 (default 5 + 1 = 6)
        requested_roic_years = requested_years
        required_balance_periods = requested_roic_years + 1
        sorted_fys = sorted(list(discovered_fys), reverse=True)
        target_fys = sorted_fys[:required_balance_periods]
        target_fys.sort(reverse=True)

        # Collect candidate observations grouped by metric and fiscal year
        candidates_by_metric_fy: Dict[str, Dict[int, List[dict]]] = {}
        for metric_name, tag_list in TAG_PRECEDENCE.items():
            candidates_by_metric_fy[metric_name] = {fy: [] for fy in target_fys}
            concept_key = METRIC_TO_CONCEPT.get(metric_name, metric_name)
            raw_facts_pool = []
            if concept_key in annual_bucket:
                raw_facts_pool.extend(annual_bucket[concept_key])
            if metric_name in annual_bucket and metric_name != concept_key:
                raw_facts_pool.extend(annual_bucket[metric_name])
            for tag in tag_list:
                if tag in annual_bucket:
                    raw_facts_pool.extend(annual_bucket[tag])

            is_instant = metric_name in INSTANT_METRICS

            for f in raw_facts_pool:
                # Apply cutoff filter
                filed = f.get("filed") or ""
                if filed and filed[:10] > norm_cutoff:
                    continue

                val = f.get("val")
                if val is None:
                    continue

                end_str = f.get("end") or ""
                if not end_str:
                    continue

                # Accounting standard filter
                f_tax = f.get("taxonomy")
                if f_tax:
                    if "ifrs" in str(f_tax).lower():
                        f_tax_norm = "IFRS"
                    elif "gaap" in str(f_tax).lower():
                        f_tax_norm = "US_GAAP"
                    else:
                        f_tax_norm = None
                    if f_tax_norm and f_tax_norm != primary_standard:
                        continue

                # Filter monetary currency to primary currency (filters out convenience translations)
                f_unit = str(f.get("unit") or "").upper().strip()
                if metric_name != "diluted_shares" and is_monetary_currency_unit(f_unit):
                    if f_unit != primary_currency:
                        continue

                # Match fact to target fiscal year
                matched_fy = None
                if is_instant:
                    # Instant balance sheet metric: MUST match the period_end_date of the fiscal year
                    for fy in target_fys:
                        if fy_to_period_end.get(fy) == end_str:
                            matched_fy = fy
                            break
                    if matched_fy is None and len(end_str) >= 4:
                        ey = int(end_str[:4])
                        if ey in target_fys and fy_to_period_end.get(ey) == end_str:
                            matched_fy = ey
                else:
                    # Duration flow metric: check duration and match end_date
                    start_str = f.get("start")
                    if start_str and start_str != end_str:
                        try:
                            d_days = (datetime.strptime(end_str, "%Y-%m-%d") - datetime.strptime(start_str, "%Y-%m-%d")).days
                            if d_days < 330:
                                continue  # Skip interim/quarterly
                        except Exception:
                            pass
                    for fy in target_fys:
                        if fy_to_period_end.get(fy) == end_str:
                            matched_fy = fy
                            break
                    if matched_fy is None and len(end_str) >= 4:
                        ey = int(end_str[:4])
                        if ey in target_fys:
                            matched_fy = ey

                if matched_fy is not None and matched_fy in target_fys:
                    candidates_by_metric_fy[metric_name][matched_fy].append(f)

        # Discover corporate stock split events
        from src.screening.split_normalizer import discover_split_events, normalize_share_facts, get_split_audit_metadata
        split_facts_pool = []
        if "split_facts" in sec_raw_facts:
            split_facts_pool.extend(sec_raw_facts["split_facts"])
        if "stock_split_ratio" in annual_bucket:
            split_facts_pool.extend(annual_bucket["stock_split_ratio"])
        if "quarterly" in sec_raw_facts and "stock_split_ratio" in sec_raw_facts["quarterly"]:
            split_facts_pool.extend(sec_raw_facts["quarterly"]["stock_split_ratio"])

        all_shares_for_split_discovery = []
        for fy_candidates in candidates_by_metric_fy.get("diluted_shares", {}).values():
            all_shares_for_split_discovery.extend(fy_candidates)

        split_events = discover_split_events(
            split_facts_pool,
            share_facts=all_shares_for_split_discovery,
            data_cutoff=norm_cutoff,
        )

        # Normalize diluted_shares candidates across all fiscal years
        for fy_cands in candidates_by_metric_fy.get("diluted_shares", {}).values():
            if fy_cands:
                normalize_share_facts(
                    fy_cands,
                    split_events,
                    share_basis="DILUTED_WEIGHTED_AVG",
                    data_cutoff=norm_cutoff,
                )

        annual_periods: List[HistoricalAnnualPeriod] = []
        audit_candidates_dict: Dict[str, Dict[str, List[CandidateObservation]]] = {}
        amendments_count = 0
        restatements_count = 0
        audit_findings: List[str] = []

        for fy in target_fys:
            period_metrics: Dict[str, MetricObservation] = {}
            period_start = None
            period_end = None
            period_form = "10-K"
            period_accn = ""
            period_filed = ""

            for metric_name, tag_list in TAG_PRECEDENCE.items():
                if metric_name not in audit_candidates_dict:
                    audit_candidates_dict[metric_name] = {}
                audit_candidates_dict[metric_name][str(fy)] = []

                cands = candidates_by_metric_fy.get(metric_name, {}).get(fy, [])
                if not cands:
                    period_metrics[metric_name] = MetricObservation(
                        value=None,
                        source_concept=metric_name,
                        confidence="INSUFFICIENT",
                        selection_reason="NO_CANDIDATE_OBSERVATIONS_FOUND",
                    )
                    continue

                # Deduplicate and audit candidate pool
                audited_cands: List[CandidateObservation] = []
                best_cand = None
                best_rank = 999
                best_filed = ""

                for c in cands:
                    tag = str(c.get("source_tag") or "").lower()
                    form = c.get("form") or "10-K"
                    filed = c.get("filed") or ""
                    accn = c.get("accession_number") or ""
                    val = float(c["val"])
                    unit = c.get("unit") or "USD"

                    # Calculate precedence rank
                    rank = 900
                    for r_idx, pref_tag in enumerate(tag_list):
                        if pref_tag == tag:
                            rank = r_idx
                            break

                    is_amendment = any(amend_form in form for amend_form in ("10-K/A", "20-F/A", "40-F/A", "6-K/A"))
                    if is_amendment:
                        amendments_count += 1

                    cand_status = "CANDIDATE"
                    cand_reason = f"Rank {rank} ({tag}) filed {filed} on {form}"
                    audited_cands.append(CandidateObservation(
                        source_tag=tag,
                        concept=metric_name,
                        form=form,
                        filed_date=filed,
                        accession_number=accn,
                        val=val,
                        unit=unit,
                        status=cand_status,
                        reason=cand_reason,
                    ))

                    # Selection Rule: Primary tag preference, then most recent filing
                    is_better = False
                    if best_cand is None:
                        is_better = True
                    elif rank < best_rank:
                        is_better = True
                    elif rank == best_rank:
                        if filed > best_filed:
                            is_better = True

                    if is_better:
                        best_cand = c
                        best_rank = rank
                        best_filed = filed

                # Finalize winner candidate
                if best_cand:
                    winner_tag = str(best_cand.get("source_tag") or "").lower()
                    winner_form = best_cand.get("form") or "10-K"
                    winner_filed = best_cand.get("filed") or ""
                    winner_accn = best_cand.get("accession_number") or ""
                    winner_val = float(best_cand.get("shares_adjusted", best_cand["val"])) if metric_name == "diluted_shares" else float(best_cand["val"])
                    winner_unit = best_cand.get("unit") or "USD"
                    winner_frame = best_cand.get("frame")

                    restatement_status = "ORIGINAL"
                    if "10-K/A" in winner_form:
                        restatement_status = "RESTATED_10KA"
                        restatements_count += 1
                        audit_findings.append(f"{ticker} FY{fy} {metric_name}: restated via {winner_form} ({winner_accn}).")
                    elif any(amend_form in winner_form for amend_form in ("20-F/A", "40-F/A", "6-K/A")):
                        restatement_status = "RESTATED_AMENDMENT"
                        restatements_count += 1
                        audit_findings.append(f"{ticker} FY{fy} {metric_name}: restated via {winner_form} ({winner_accn}).")

                    split_meta = get_split_audit_metadata(best_cand, share_basis="DILUTED_WEIGHTED_AVG") if metric_name == "diluted_shares" else None
                    if split_meta and split_meta.get("split_adjustment_factor", 1.0) != 1.0:
                        audit_findings.append(
                            f"{ticker} FY{fy} diluted_shares: split normalized by factor {split_meta['split_adjustment_factor']:.4f} "
                            f"({split_meta['shares_raw']} -> {split_meta['shares_adjusted']})."
                        )

                    if metric_name == "capex" and winner_tag in ["paymentstoexploreanddevelopoilandgasproperties", "additionstooilandgasproperties"]:
                        audit_findings.append(f"{ticker} FY{fy} capex: Selected extractive oil & gas concept '{winner_tag}' (rank {best_rank}). Discarded inorganic property acquisitions.")

                    # Mark statuses in audit log
                    for ac in audited_cands:
                        if ac.source_tag == winner_tag and ac.filed_date == winner_filed and ac.accession_number == winner_accn:
                            ac.status = "SELECTED"
                            ac.reason = f"Selected by precedence rank {best_rank} and latest filed date {winner_filed}"
                        else:
                            ac.status = "SUPERSEDED_OR_LOWER_PRECEDENCE"

                    audit_candidates_dict[metric_name][str(fy)] = audited_cands

                    confidence = "HIGH"
                    if best_rank > 1:
                        confidence = "MEDIUM"

                    int_measure = "CASH_INTEREST_PROXY" if metric_name == "interest_paid" else ("ACCRUAL_INTEREST" if metric_name == "interest_expense" else None)
                    meth_status = "PROVISIONAL" if metric_name == "interest_paid" else ("STANDARD" if metric_name == "interest_expense" else None)
                    int_limit = "ACCRUAL_INTEREST_NOT_AVAILABLE" if metric_name == "interest_paid" else None

                    period_metrics[metric_name] = MetricObservation(
                        value=winner_val,
                        unit=winner_unit,
                        scale=1.0,
                        confidence=confidence,
                        source_concept=metric_name,
                        source_tag=winner_tag,
                        form=winner_form,
                        filed_date=winner_filed,
                        accession_number=winner_accn,
                        frame=winner_frame,
                        candidate_count=len(audited_cands),
                        selection_reason=f"Rank {best_rank} ({winner_tag}) on {winner_form}",
                        restatement_status=restatement_status,
                        observation_ref=FactObservationRef(
                            source_tag=winner_tag,
                            concept=metric_name,
                            accession_number=winner_accn,
                            filed_date=winner_filed,
                            form=winner_form,
                            frame=winner_frame,
                        ),
                        interest_measure=int_measure,
                        methodology_status=meth_status,
                        limitation=int_limit,
                        split_normalization=split_meta,
                    )

                    if not period_end and best_cand.get("end"):
                        period_end = best_cand["end"]
                    if not period_start and best_cand.get("start"):
                        period_start = best_cand["start"]
                    if winner_filed > period_filed:
                        period_filed = winner_filed
                        period_form = winner_form
                        period_accn = winner_accn

            # IAS 1 Gross Profit Derivation: when IFRS and GrossProfit is missing but Revenue and CostOfSales exist
            gp_obs = period_metrics.get("gross_profit")
            if (gp_obs is None or gp_obs.value is None) and primary_standard == "IFRS":
                rev_obs = period_metrics.get("revenue")
                cor_obs = period_metrics.get("cost_of_revenue")
                if rev_obs and rev_obs.value is not None and cor_obs and cor_obs.value is not None:
                    rev_val_num = float(rev_obs.value)
                    cor_val_num = float(cor_obs.value)
                    derived_gp = rev_val_num - abs(cor_val_num)
                    period_metrics["gross_profit"] = MetricObservation(
                        value=derived_gp,
                        unit=rev_obs.unit or primary_currency,
                        scale=1.0,
                        confidence="HIGH",
                        source_concept="gross_profit",
                        source_tag="derived:revenue_minus_cost_of_sales",
                        form=rev_obs.form or "20-F",
                        filed_date=rev_obs.filed_date or period_filed,
                        accession_number=rev_obs.accession_number or period_accn,
                        frame=rev_obs.frame,
                        candidate_count=1,
                        selection_reason="DERIVED_FROM_REVENUE_MINUS_COST_OF_SALES_IAS1",
                        restatement_status=rev_obs.restatement_status,
                        observation_ref=FactObservationRef(
                            source_tag="derived:revenue_minus_cost_of_sales",
                            concept="gross_profit",
                            accession_number=rev_obs.accession_number or period_accn,
                            filed_date=rev_obs.filed_date or period_filed,
                            form=rev_obs.form or "20-F",
                            frame=rev_obs.frame,
                        ),
                    )
                    audit_findings.append(
                        f"{ticker} FY{fy} gross_profit: Derived deterministically under IAS 1 (revenue {rev_val_num} - cost_of_sales {abs(cor_val_num)} = {derived_gp})."
                    )

            # Hierarchical canonical debt resolution with component cross-reconciliation
            period_metrics["total_debt"] = self._resolve_debt_for_year(
                ticker=ticker,
                fy=fy,
                candidates_by_metric_fy=candidates_by_metric_fy,
                period_metrics=period_metrics,
                audit_candidates_dict=audit_candidates_dict,
                audit_findings=audit_findings,
            )

            # Period dates and comparability
            if not period_end:
                period_end = f"{fy}-12-31"
            if not period_start:
                period_start = f"{fy-1}-12-31"

            period_days = None
            try:
                d_start = datetime.strptime(period_start[:10], "%Y-%m-%d")
                d_end = datetime.strptime(period_end[:10], "%Y-%m-%d")
                period_days = (d_end - d_start).days
            except Exception:
                period_days = 365

            cal_status = "STANDARD_365"
            if period_days == 366:
                cal_status = "LEAP_YEAR_366"
            elif 358 <= period_days <= 372 and period_days not in [365, 366]:
                cal_status = "WEEK_52_OR_53"
            elif period_days < 350 or period_days > 380:
                cal_status = "NON_STANDARD"

            comp_status = "COMPARABLE"
            if cal_status == "NON_STANDARD":
                comp_status = "NON_COMPARABLE_PERIOD_LENGTH"

            period_structural_breaks = []
            if has_std_break:
                period_structural_breaks.append("ACCOUNTING_STANDARD_CHANGE_BREAK")
                comp_status = "ACCOUNTING_STANDARD_CHANGE_BREAK"
            if has_curr_break:
                period_structural_breaks.append("CURRENCY_CHANGE_BREAK")
                if comp_status == "COMPARABLE":
                    comp_status = "CURRENCY_CHANGE_BREAK"

            # 4. Upstream Derived Metrics
            derived: Dict[str, DerivedFinancialMetric] = {}

            cfo_val = period_metrics.get("cfo", MetricObservation(source_concept="cfo")).value
            capex_val = period_metrics.get("capex", MetricObservation(source_concept="capex")).value
            rev_val = period_metrics.get("revenue", MetricObservation(source_concept="revenue")).value
            ebit_val = period_metrics.get("operating_income", MetricObservation(source_concept="operating_income")).value
            gp_val = period_metrics.get("gross_profit", MetricObservation(source_concept="gross_profit")).value
            da_val = period_metrics.get("depreciation_amortization", MetricObservation(source_concept="depreciation_amortization")).value
            interest_exp = period_metrics.get("interest_expense", MetricObservation(source_concept="interest_expense")).value
            interest_paid = period_metrics.get("interest_paid", MetricObservation(source_concept="interest_paid")).value
            tax_exp = period_metrics.get("income_tax_expense", MetricObservation(source_concept="income_tax_expense")).value
            pretax_inc = period_metrics.get("pretax_income", MetricObservation(source_concept="pretax_income")).value

            # Observed Levered FCF = CFO - abs(CapEx)
            if cfo_val is not None and capex_val is not None:
                lev_fcf = cfo_val - abs(capex_val)
                derived["observed_levered_fcf"] = DerivedFinancialMetric(
                    value=lev_fcf,
                    label="LEVERED_CASH_FLOW_PROXY",
                    formula="cfo - abs(capex)",
                    component_observation_ids=[
                        f"cfo:{period_metrics['cfo'].accession_number}",
                        f"capex:{period_metrics['capex'].accession_number}",
                    ],
                    status="OBSERVED",
                    confidence="HIGH",
                    note="Levered cash flow proxy (cash generated after interest paid under GAAP CFO).",
                )
            else:
                derived["observed_levered_fcf"] = DerivedFinancialMetric(
                    value=None,
                    label="LEVERED_CASH_FLOW_PROXY",
                    formula="cfo - abs(capex)",
                    status="NOT_AVAILABLE",
                    confidence="INSUFFICIENT",
                )

            # Margins & Intensities
            if rev_val is not None and rev_val > 0:
                if ebit_val is not None:
                    derived["operating_margin"] = DerivedFinancialMetric(
                        value=ebit_val / rev_val,
                        unit="ratio",
                        label="OPERATING_MARGIN",
                        formula="operating_income / revenue",
                        status="OBSERVED",
                        confidence="HIGH",
                    )
                if gp_val is not None:
                    derived["gross_margin"] = DerivedFinancialMetric(
                        value=gp_val / rev_val,
                        unit="ratio",
                        label="GROSS_MARGIN",
                        formula="gross_profit / revenue",
                        status="OBSERVED",
                        confidence="HIGH",
                    )
                if cfo_val is not None:
                    derived["cfo_margin"] = DerivedFinancialMetric(
                        value=cfo_val / rev_val,
                        unit="ratio",
                        label="CFO_MARGIN",
                        formula="cfo / revenue",
                        status="OBSERVED",
                        confidence="HIGH",
                    )
                if derived.get("observed_levered_fcf") and derived["observed_levered_fcf"].value is not None:
                    derived["observed_levered_fcf_margin"] = DerivedFinancialMetric(
                        value=derived["observed_levered_fcf"].value / rev_val,
                        unit="ratio",
                        label="LEVERED_FCF_MARGIN",
                        formula="observed_levered_fcf / revenue",
                        status="OBSERVED",
                        confidence="HIGH",
                    )
                if capex_val is not None:
                    derived["capex_intensity"] = DerivedFinancialMetric(
                        value=abs(capex_val) / rev_val,
                        unit="ratio",
                        label="CAPEX_INTENSITY",
                        formula="abs(capex) / revenue",
                        status="OBSERVED",
                        confidence="HIGH",
                    )
                if da_val is not None:
                    derived["da_intensity"] = DerivedFinancialMetric(
                        value=da_val / rev_val,
                        unit="ratio",
                        label="DA_INTENSITY",
                        formula="depreciation_amortization / revenue",
                        status="OBSERVED",
                        confidence="HIGH",
                    )

            # Exploratory FCFF Candidate (PROVISIONAL_NOT_APPROVED)
            if cfo_val is not None and capex_val is not None:
                # Determine tax rate
                effective_tax_rate = 0.21
                tax_rate_source = "STATUTORY_US_21PCT"
                if tax_exp is not None and pretax_inc is not None and pretax_inc > 0:
                    calc_rate = tax_exp / pretax_inc
                    if 0.0 <= calc_rate <= 0.40:
                        effective_tax_rate = calc_rate
                        tax_rate_source = f"EFFECTIVE_CALCULATED_{calc_rate*100:.1f}PCT"

                # Use interest_expense if available, otherwise interest_paid
                applied_interest = interest_exp if interest_exp is not None else interest_paid
                interest_note = "interest_expense" if interest_exp is not None else ("interest_paid" if interest_paid is not None else "ZERO_INTEREST")

                if applied_interest is not None:
                    fcff_val = cfo_val + (applied_interest * (1.0 - effective_tax_rate)) - abs(capex_val)
                    derived["fcff_candidate"] = DerivedFinancialMetric(
                        value=fcff_val,
                        label="UNLEVERED_FCFF_CANDIDATE",
                        formula=f"cfo + {interest_note} * (1 - tax_rate) - abs(capex)",
                        component_observation_ids=[
                            f"cfo:{period_metrics.get('cfo', MetricObservation(source_concept='cfo')).accession_number or 'N/A'}",
                            f"capex:{period_metrics.get('capex', MetricObservation(source_concept='capex')).accession_number or 'N/A'}",
                            f"interest:{applied_interest}",
                        ],
                        status="PROVISIONAL_NOT_APPROVED",
                        confidence="PROVISIONAL",
                        tax_rate_applied=effective_tax_rate,
                        note=(
                            f"Exploratory candidate using {interest_note} and tax rate {tax_rate_source}. "
                            "STRICTLY PROHIBITED from feeding productive DCF in Phase 2A."
                        )
                    )

            # Derived Liquidity: current_ratio
            ca_val = period_metrics.get("current_assets", MetricObservation(source_concept="current_assets")).value
            cl_val = period_metrics.get("current_liabilities", MetricObservation(source_concept="current_liabilities")).value
            if ca_val is not None and cl_val is not None and cl_val > 0:
                derived["current_ratio"] = DerivedFinancialMetric(
                    value=ca_val / cl_val,
                    unit="ratio",
                    label="CURRENT_RATIO",
                    formula="current_assets / current_liabilities",
                    component_observation_ids=[
                        f"current_assets:{period_metrics.get('current_assets', MetricObservation(source_concept='current_assets')).accession_number or 'N/A'}",
                        f"current_liabilities:{period_metrics.get('current_liabilities', MetricObservation(source_concept='current_liabilities')).accession_number or 'N/A'}",
                    ],
                    status="OBSERVED",
                    confidence="HIGH",
                    note="Current ratio derived mechanically from reported balance sheet facts.",
                )
            else:
                derived["current_ratio"] = DerivedFinancialMetric(
                    value=None,
                    unit="ratio",
                    label="CURRENT_RATIO",
                    formula="current_assets / current_liabilities",
                    status="NOT_AVAILABLE",
                    confidence="INSUFFICIENT",
                    note="Current assets or current liabilities missing or non-positive.",
                )

            # FAST v2 Operating Invested Capital & Tax Calculations
            cash_obs = period_metrics.get("cash_and_equivalents")
            cash_val = cash_obs.value if cash_obs and cash_obs.value is not None else 0.0

            st_inv_obs = period_metrics.get("short_term_investments")
            if st_inv_obs and st_inv_obs.value is not None:
                st_inv_val = float(st_inv_obs.value)
                st_inv_status = "POSITIVE_VALUE" if st_inv_val > 0 else "REPORTED_ZERO"
            else:
                st_inv_val = None
                st_inv_status = "NO_MATCHING_TAG"

            cash_tag_lower = (cash_obs.source_tag or "").lower() if cash_obs else ""
            is_combined_cash = any(k in cash_tag_lower for k in ["shortterminvestment", "marketablesecuriti"])

            if is_combined_cash:
                cash_and_st_inv = cash_val
                cash_resolution_method = "COMBINED_TAG_NO_ADDITION"
                if st_inv_status == "NO_MATCHING_TAG":
                    st_inv_status = "INCLUDED_IN_COMBINED_CASH"
            else:
                cash_and_st_inv = cash_val + (st_inv_val if st_inv_val is not None else 0.0)
                cash_resolution_method = "COMPONENT_SUMMATION" if (st_inv_val is not None and st_inv_val > 0) else "CASH_EQUIVALENTS_ONLY"

            # Current Liabilities & Financing Deductions
            st_debt_obs = period_metrics.get("short_term_debt")
            if st_debt_obs and st_debt_obs.value is not None:
                st_debt_val = float(st_debt_obs.value)
                st_debt_status = "POSITIVE_VALUE" if st_debt_val > 0 else "REPORTED_ZERO"
                st_debt_resolved = st_debt_val
            else:
                tot_d_obs = period_metrics.get("total_debt")
                if tot_d_obs and tot_d_obs.value == 0.0:
                    st_debt_val = 0.0
                    st_debt_status = "VERIFIED_ABSENT"
                    st_debt_resolved = 0.0
                else:
                    st_debt_val = None
                    st_debt_status = "NOT_DISCLOSED"
                    st_debt_resolved = None

            cfl_obs = period_metrics.get("current_finance_lease_liabilities")
            if cfl_obs and cfl_obs.value is not None:
                cfl_val = float(cfl_obs.value)
                cfl_status = "POSITIVE_VALUE" if cfl_val > 0 else "REPORTED_ZERO"
                cfl_resolved = cfl_val
            else:
                tot_d_obs = period_metrics.get("total_debt")
                if tot_d_obs and tot_d_obs.value == 0.0:
                    cfl_val = 0.0
                    cfl_status = "VERIFIED_ABSENT"
                    cfl_resolved = 0.0
                else:
                    cfl_val = None
                    cfl_status = "NOT_DISCLOSED"
                    cfl_resolved = None

            col_obs = period_metrics.get("current_operating_lease_liabilities")
            col_val = float(col_obs.value) if col_obs and col_obs.value is not None else None

            # Current NIBOL: Current Liabilities minus Short-Term Debt minus Current Finance Leases
            # Operating leases remain inside Current NIBOL (operating financing source)
            resolved_cur_financing = (st_debt_resolved or 0.0) + (cfl_resolved or 0.0)
            has_unresolved_cur_financing = (st_debt_resolved is None) or (cfl_resolved is None)
            if cl_val is not None:
                current_nibol_val = max(cl_val - resolved_cur_financing, 0.0)
            else:
                current_nibol_val = None
            unresolved_current_liab = 0.0 if not has_unresolved_cur_financing else (cl_val if cl_val is not None else 0.0)

            # Noncurrent Liabilities & Explicit Component Classification
            tot_nc_obs = period_metrics.get("total_noncurrent_liabilities")
            tot_liab_obs = period_metrics.get("total_liabilities")
            if tot_nc_obs and tot_nc_obs.value is not None:
                noncurrent_liab_val = float(tot_nc_obs.value)
            elif tot_liab_obs and tot_liab_obs.value is not None and cl_val is not None:
                noncurrent_liab_val = max(float(tot_liab_obs.value) - float(cl_val), 0.0)
            else:
                noncurrent_liab_val = 0.0

            # Financing noncurrent deductions
            lt_debt_obs = period_metrics.get("long_term_debt")
            if lt_debt_obs and lt_debt_obs.value is not None:
                lt_debt_val = float(lt_debt_obs.value)
                lt_debt_status = "POSITIVE_VALUE" if lt_debt_val > 0 else "REPORTED_ZERO"
                lt_debt_resolved = lt_debt_val
            else:
                tot_d_obs = period_metrics.get("total_debt")
                if tot_d_obs and tot_d_obs.value == 0.0:
                    lt_debt_val = 0.0
                    lt_debt_status = "VERIFIED_ABSENT"
                    lt_debt_resolved = 0.0
                else:
                    lt_debt_val = None
                    lt_debt_status = "NOT_DISCLOSED"
                    lt_debt_resolved = None

            ncfl_obs = period_metrics.get("noncurrent_finance_lease_liabilities")
            if ncfl_obs and ncfl_obs.value is not None:
                ncfl_val = float(ncfl_obs.value)
                ncfl_status = "POSITIVE_VALUE" if ncfl_val > 0 else "REPORTED_ZERO"
                ncfl_resolved = ncfl_val
            else:
                tot_d_obs = period_metrics.get("total_debt")
                if tot_d_obs and tot_d_obs.value == 0.0:
                    ncfl_val = 0.0
                    ncfl_status = "VERIFIED_ABSENT"
                    ncfl_resolved = 0.0
                else:
                    ncfl_val = None
                    ncfl_status = "NOT_DISCLOSED"
                    ncfl_resolved = None

            # Identified noncurrent operating liabilities
            ncol_obs = period_metrics.get("noncurrent_operating_lease_liabilities")
            ncol_val = float(ncol_obs.value) if ncol_obs and ncol_obs.value is not None else 0.0

            nc_def_rev_obs = period_metrics.get("noncurrent_deferred_revenue")
            nc_def_rev_val = float(nc_def_rev_obs.value) if nc_def_rev_obs and nc_def_rev_obs.value is not None else 0.0

            nc_def_tax_obs = period_metrics.get("noncurrent_deferred_tax_liabilities")
            nc_def_tax_val = float(nc_def_tax_obs.value) if nc_def_tax_obs and nc_def_tax_obs.value is not None else 0.0

            pension_obs = period_metrics.get("pension_liabilities_noncurrent")
            pension_val = float(pension_obs.value) if pension_obs and pension_obs.value is not None else 0.0

            other_nc_obs = period_metrics.get("other_noncurrent_liabilities")
            other_nc_val = float(other_nc_obs.value) if other_nc_obs and other_nc_obs.value is not None else 0.0

            # Component classification breakdown (Mandatory Strict Taxonomy):
            # OPERATING: noncurrent deferred revenue, operating lease liabilities -> INCLUDED in resolved NIBOL
            # FINANCING: long-term debt, finance lease liabilities -> EXCLUDED from NIBOL
            # NON_OPERATING: pension liabilities -> EXCLUDED from NIBOL
            # MIXED: other noncurrent liabilities + noncurrent deferred tax liabilities -> EXCLUDED from resolved NIBOL, tracked in mixed_noncurrent_liabilities
            # UNRESOLVED: unclassified residual -> EXCLUDED from resolved NIBOL, tracked in unresolved_noncurrent_liabilities
            deferred_tax_class = "MIXED"
            operating_nc_identified = ncol_val + nc_def_rev_val
            resolved_noncurrent_nibol_val = operating_nc_identified
            financing_nc_sum = (lt_debt_resolved or 0.0) + (ncfl_resolved or 0.0)
            non_operating_nc_sum = pension_val
            mixed_nc_val = other_nc_val + nc_def_tax_val

            unresolved_nc_val = max(noncurrent_liab_val - financing_nc_sum - operating_nc_identified - non_operating_nc_sum - mixed_nc_val, 0.0)
            maximum_possible_nc_nibol_val = resolved_noncurrent_nibol_val + mixed_nc_val + unresolved_nc_val

            resolved_current_nibol_val = current_nibol_val
            unresolved_noncurrent_liab = unresolved_nc_val
            unresolved_liab_amount = unresolved_noncurrent_liab
            unresolved_share_of_rev = (unresolved_liab_amount / rev_val) if (rev_val and rev_val > 0) else 0.0

            # Total NIBOL = Resolved Current NIBOL + Resolved Noncurrent NIBOL
            total_nibol_val = (resolved_current_nibol_val or 0.0) + resolved_noncurrent_nibol_val

            # Contract Liabilities & Double Deduction Mitigation
            c_def_rev_obs = period_metrics.get("deferred_revenue_current")
            c_def_rev_val = float(c_def_rev_obs.value) if c_def_rev_obs and c_def_rev_obs.value is not None else 0.0
            contract_liabilities_current_val = c_def_rev_val
            contract_liabilities_noncurrent_val = nc_def_rev_val
            total_contract_liabilities_val = contract_liabilities_current_val + contract_liabilities_noncurrent_val
            cash_linked_to_contracts_val = min(cash_and_st_inv, total_contract_liabilities_val)
            contract_liability_cash_linkage_status_val = "ASSUMED_FUNGIBLE_CASH"

            # Method A: Proxy simple actual (2% revenue)
            op_cash_simple_val = min(cash_and_st_inv, rev_val * 0.02) if (rev_val is not None and rev_val > 0) else 0.0
            excess_cash_simple_val = max(cash_and_st_inv - op_cash_simple_val, 0.0)

            # Method B: Contract-Backed Cash Requirement (Primary Candidate V2)
            contract_backed_cash_req_val = min(cash_and_st_inv, total_contract_liabilities_val)
            op_cash_contract_adj_val = max(op_cash_simple_val, contract_backed_cash_req_val)
            excess_cash_contract_adj_val = max(cash_and_st_inv - op_cash_contract_adj_val, 0.0)

            # Method C: Deferred revenue net of linked cash
            net_contract_liability_deduction_val = max(total_contract_liabilities_val - cash_linked_to_contracts_val, 0.0)
            other_nibol_val = max(total_nibol_val - total_contract_liabilities_val, 0.0)

            assets_obs = period_metrics.get("total_assets")
            assets_val = assets_obs.value if assets_obs and assets_obs.value is not None else None

            # Operating Invested Capital Variants
            if assets_val is not None:
                op_ic_simple_val = assets_val - excess_cash_simple_val - total_nibol_val
                op_ic_contract_adj_val = assets_val - excess_cash_contract_adj_val - total_nibol_val
                op_ic_contract_net_val = assets_val - excess_cash_contract_adj_val - other_nibol_val - net_contract_liability_deduction_val
                op_ic_val = op_ic_contract_adj_val  # Primary Candidate V2
                op_ic_curr_only = assets_val - excess_cash_contract_adj_val - (resolved_current_nibol_val or 0.0)
                op_ic_total_nibol = op_ic_contract_adj_val
                op_ic_resolved_only = op_ic_contract_adj_val
                op_ic_incl_unresolved = assets_val - excess_cash_contract_adj_val - (total_nibol_val + mixed_nc_val + unresolved_noncurrent_liab)
                op_ic_with_def_tax_as_op = assets_val - excess_cash_contract_adj_val - (total_nibol_val + nc_def_tax_val)
                op_ic_with_def_tax_excl = op_ic_contract_adj_val
            else:
                op_ic_simple_val = None
                op_ic_contract_adj_val = None
                op_ic_contract_net_val = None
                op_ic_val = None
                op_ic_curr_only = None
                op_ic_total_nibol = None
                op_ic_resolved_only = None
                op_ic_incl_unresolved = None
                op_ic_with_def_tax_as_op = None
                op_ic_with_def_tax_excl = None

            # Identity fields
            base_operating_cash_val = min(cash_and_st_inv, rev_val * 0.02) if (rev_val is not None and rev_val > 0) else 0.0
            resolved_contract_liability_nibol_val = total_contract_liabilities_val
            other_resolved_nibol_val = max(total_nibol_val - resolved_contract_liability_nibol_val, 0.0)
            contract_related_net_effect_val = cash_linked_to_contracts_val - resolved_contract_liability_nibol_val

            # NIBOL Status and Bounds
            has_unresolved_financing = has_unresolved_cur_financing or (lt_debt_resolved is None) or (ncfl_resolved is None)
            if has_unresolved_financing:
                nibol_st = "PROVISIONAL_UNRESOLVED_FINANCING_SPLIT"
            elif unresolved_share_of_rev > 0.05:
                nibol_st = "PROVISIONAL_MATERIAL_UNRESOLVED_NONCURRENT"
            elif mixed_nc_val > 0.0:
                nibol_st = "RESOLVED_WITH_MIXED_NONCURRENT_EXCLUDED"
            else:
                nibol_st = "RESOLVED"

            nibol_resolved_value = total_nibol_val
            nibol_maximum_value = total_nibol_val + mixed_nc_val + unresolved_noncurrent_liab
            nibol_minimum_value = total_nibol_val

            nibcl_st = "PROVISIONAL_MISSING_FINANCE_LEASE_SPLIT" if (cfl_val is None and cfl_status == "NOT_DISCLOSED") else "EXPLICIT_FINANCE_LEASE_RESOLVED"

            reported_tax_rate = None
            if tax_exp is not None and pretax_inc is not None and pretax_inc > 0:
                t_calc = tax_exp / pretax_inc
                if 0.0 <= t_calc <= 1.0:
                    reported_tax_rate = t_calc

            period = HistoricalAnnualPeriod(
                fiscal_year=fy,
                fiscal_period="FY",
                period_start_date=period_start,
                period_end_date=period_end,
                period_length_days=period_days,
                fiscal_calendar_status=cal_status,
                comparability_status=comp_status,
                structural_break_flags=period_structural_breaks,
                restatement_status="RESTATED" if "RESTATED" in [m.restatement_status for m in period_metrics.values()] else "ORIGINAL",
                observation_status="COMPLETE" if all(period_metrics.get(k, MetricObservation(source_concept=k)).value is not None for k in ['revenue', 'cfo', 'capex', 'operating_income']) else "PARTIAL",
                quality_flags=[],
                metrics=period_metrics,
                derived_metrics=derived,
                short_term_investments=st_inv_val,
                cash_and_short_term_investments=cash_and_st_inv,
                current_finance_lease_liabilities=cfl_val,
                non_interest_bearing_current_liabilities=resolved_current_nibol_val,
                operating_cash_requirement=op_cash_contract_adj_val,
                excess_cash=excess_cash_contract_adj_val,
                operating_invested_capital=op_ic_val,
                reported_effective_tax_rate=reported_tax_rate,
                applicable_tax_rate=reported_tax_rate,  # Refined in strictly prior pass
                nopat=None,  # Finalized in strictly prior pass
                tax_rate_status=None,
                tax_rate_method=None,
                nopat_reported_tax=None,
                nopat_prior_median_tax=None,
                current_finance_lease_status=cfl_status,
                short_term_debt_status=st_debt_status,
                short_term_investments_status=st_inv_status,
                nibcl_status=nibcl_st,
                current_nibol=resolved_current_nibol_val,
                noncurrent_nibol=resolved_noncurrent_nibol_val,
                total_nibol=total_nibol_val,
                current_operating_lease_liability=col_val,
                noncurrent_operating_lease_liability=ncol_val,
                noncurrent_finance_lease_liability=ncfl_val,
                lease_classification_status="OPERATING_LEASE_OPERATING_FINANCING_SOURCE_FINANCE_LEASE_FINANCING_CLAIM",
                unresolved_current_liabilities=unresolved_current_liab,
                unresolved_noncurrent_liabilities=unresolved_noncurrent_liab,
                unresolved_liability_amount=unresolved_liab_amount,
                unresolved_liability_share_of_revenue=unresolved_share_of_rev,
                operating_invested_capital_current_only=op_ic_curr_only,
                operating_invested_capital_total_nibol=op_ic_total_nibol,
                operating_invested_capital_resolved_only=op_ic_resolved_only,
                operating_invested_capital_including_unresolved_residual=op_ic_incl_unresolved,
                nibol_status=nibol_st,
                nibol_resolved_value=nibol_resolved_value,
                nibol_maximum_value=nibol_maximum_value,
                nibol_minimum_value=nibol_minimum_value,
                pre_tax_operating_loss=None,
                contract_liabilities_current=contract_liabilities_current_val,
                contract_liabilities_noncurrent=contract_liabilities_noncurrent_val,
                total_contract_liabilities=total_contract_liabilities_val,
                cash_linked_to_contract_liabilities=cash_linked_to_contracts_val,
                contract_liability_cash_linkage_status=contract_liability_cash_linkage_status_val,
                operating_cash_simple_proxy=op_cash_simple_val,
                operating_cash_contract_adjusted=op_cash_contract_adj_val,
                excess_cash_simple_proxy=excess_cash_simple_val,
                excess_cash_contract_adjusted=excess_cash_contract_adj_val,
                resolved_current_nibol=resolved_current_nibol_val,
                resolved_noncurrent_nibol=resolved_noncurrent_nibol_val,
                mixed_noncurrent_liabilities=mixed_nc_val,
                maximum_possible_noncurrent_nibol=maximum_possible_nc_nibol_val,
                operating_ic_simple_cash_proxy=op_ic_simple_val,
                operating_ic_contract_adjusted=op_ic_contract_adj_val,
                operating_ic_contract_net=op_ic_contract_net_val,
                deferred_tax_liability_classification=deferred_tax_class,
                operating_ic_with_deferred_tax_as_operating=op_ic_with_def_tax_as_op,
                operating_ic_with_deferred_tax_excluded=op_ic_with_def_tax_excl,
                base_operating_cash=base_operating_cash_val,
                resolved_contract_liability_nibol=resolved_contract_liability_nibol_val,
                other_resolved_nibol=other_resolved_nibol_val,
                contract_related_net_effect=contract_related_net_effect_val,
            )
            annual_periods.append(period)

        # Multi-period Second Pass: Applicable Tax Rate and NOPAT using STRICTLY prior history (no look-ahead)
        for p in annual_periods:
            r_rate = p.reported_effective_tax_rate
            p_inc_obs = p.metrics.get("pretax_income")
            p_inc_val = p_inc_obs.value if p_inc_obs and p_inc_obs.value is not None else None
            ebit_obs = p.metrics.get("operating_income")
            ebit_val = ebit_obs.value if ebit_obs and ebit_obs.value is not None else None

            # Collect valid prior rates strictly before p.period_end_date
            prior_valid_rates = []
            for other_p in sorted(annual_periods, key=lambda x: x.period_end_date):
                if other_p.period_end_date < p.period_end_date:
                    o_inc = other_p.metrics.get("pretax_income")
                    o_inc_val = o_inc.value if o_inc and o_inc.value is not None else None
                    o_tax = other_p.reported_effective_tax_rate
                    if o_inc_val is not None and o_inc_val > 0 and o_tax is not None and 0.0 <= o_tax <= 1.0:
                        prior_valid_rates.append(o_tax)

            is_valid_reported = (r_rate is not None and p_inc_val is not None and p_inc_val > 0 and 0.0 <= r_rate <= 1.0)
            if is_valid_reported:
                if LOW_RATE_REVIEW_THRESHOLD <= r_rate <= HIGH_RATE_REVIEW_THRESHOLD:
                    app_rate = r_rate
                    tax_method = "REPORTED_CURRENT_YEAR"
                    tax_status = "VALID_REPORTED_RATE"
                    nopat_rep = ebit_val * (1.0 - app_rate) if ebit_val is not None else None
                    nopat_prior = None
                else:
                    # Unusual reported rate: preserve reported rate with warning, do not overwrite!
                    app_rate = r_rate
                    tax_method = "REPORTED_CURRENT_YEAR_WITH_WARNING"
                    tax_status = "UNUSUAL_REPORTED_RATE"
                    nopat_rep = ebit_val * (1.0 - app_rate) if ebit_val is not None else None
                    if len(prior_valid_rates) >= 2:
                        sorted_prior = sorted(prior_valid_rates[-3:])
                        mid = len(sorted_prior) // 2
                        prior_med = sorted_prior[mid] if len(sorted_prior) % 2 != 0 else (sorted_prior[mid - 1] + sorted_prior[mid]) / 2.0
                        nopat_prior = ebit_val * (1.0 - prior_med) if ebit_val is not None else None
                    else:
                        nopat_prior = None
            else:
                # Pretax loss, mathematically invalid rate, or missing rate: fallback to prior median only if >= 2 valid prior years
                if len(prior_valid_rates) >= 2:
                    sorted_prior = sorted(prior_valid_rates[-3:])
                    mid = len(sorted_prior) // 2
                    app_rate = sorted_prior[mid] if len(sorted_prior) % 2 != 0 else (sorted_prior[mid - 1] + sorted_prior[mid]) / 2.0
                    tax_method = "TRAILING_PRIOR_YEARS_MEDIAN_REPORTED"
                    if p_inc_val is not None and p_inc_val <= 0:
                        tax_status = "PRETAX_LOSS"
                    elif r_rate is not None and (r_rate < 0.0 or r_rate > 1.0):
                        tax_status = "MATHEMATICALLY_INVALID_RATE"
                    else:
                        tax_status = "MISSING_RATE"
                    nopat_rep = None
                    nopat_prior = ebit_val * (1.0 - app_rate) if ebit_val is not None else None
                else:
                    app_rate = None
                    tax_method = "INSUFFICIENT_PRIOR_TAX_HISTORY"
                    tax_status = "INSUFFICIENT_PRIOR_TAX_HISTORY"
                    nopat_rep = None
                    nopat_prior = None

            p.applicable_tax_rate = app_rate
            p.tax_rate_status = tax_status
            p.tax_rate_method = tax_method
            p.nopat = (ebit_val * (1.0 - app_rate)) if (ebit_val is not None and app_rate is not None) else None
            p.nopat_reported_tax = nopat_rep
            p.nopat_prior_median_tax = nopat_prior
            if app_rate is None and (ebit_val is not None and ebit_val < 0):
                p.pre_tax_operating_loss = ebit_val
            elif app_rate is None and (p_inc_val is not None and p_inc_val <= 0):
                p.pre_tax_operating_loss = ebit_val
            else:
                p.pre_tax_operating_loss = None

            # Add derived metric representations
            if p.operating_invested_capital is not None:
                p.derived_metrics["operating_invested_capital"] = DerivedFinancialMetric(
                    value=p.operating_invested_capital,
                    unit="USD",
                    label="OPERATING_INVESTED_CAPITAL",
                    formula="total_assets - excess_cash - total_nibol",
                    status="OBSERVED",
                    confidence="HIGH",
                    note=f"Operating invested capital under Total NIBOL and provisional 2% revenue cash policy (nibol_status={p.nibol_status})."
                )
            if p.nopat is not None:
                p.derived_metrics["nopat"] = DerivedFinancialMetric(
                    value=p.nopat,
                    unit="USD",
                    label="NOPAT",
                    formula=f"operating_income * (1 - {tax_method})",
                    tax_rate_applied=app_rate,
                    status="OBSERVED" if tax_status == "VALID_REPORTED_RATE" else "QUALIFIED",
                    confidence="HIGH" if tax_status == "VALID_REPORTED_RATE" else "MEDIUM",
                    note=f"Net operating profit after tax using {tax_method} (status={tax_status})."
                )

        # Multi-period Third Pass: Before/After ROIC Comparison and Incremental ROIC
        sorted_periods = sorted(annual_periods, key=lambda x: x.fiscal_year)
        for idx, p in enumerate(sorted_periods):
            rev_val = p.metrics.get("revenue", MetricObservation(source_concept="revenue")).value
            # Before/After ROIC comparison using average invested capital
            if idx > 0:
                prev_p = sorted_periods[idx - 1]
                # Previous ROIC with current-only NIBCL
                if p.operating_invested_capital_current_only is not None and prev_p.operating_invested_capital_current_only is not None:
                    avg_ic_curr = (prev_p.operating_invested_capital_current_only + p.operating_invested_capital_current_only) / 2.0
                    if avg_ic_curr > 0 and rev_val and (abs(avg_ic_curr) / rev_val) >= 0.01 and p.nopat is not None:
                        p.previous_roic_current_nibcl_only = p.nopat / avg_ic_curr

                # Average IC & ROIC under Simple Proxy (Method A)
                if p.operating_ic_simple_cash_proxy is not None and prev_p.operating_ic_simple_cash_proxy is not None:
                    avg_ic_s = (prev_p.operating_ic_simple_cash_proxy + p.operating_ic_simple_cash_proxy) / 2.0
                    p.average_ic_simple_cash_proxy = avg_ic_s
                    if avg_ic_s > 0 and rev_val and (abs(avg_ic_s) / rev_val) >= 0.01 and p.nopat is not None:
                        p.roic_simple_cash_proxy = p.nopat / avg_ic_s
                    else:
                        p.roic_simple_cash_proxy = None

                # Average IC & ROIC under Contract-Adjusted Proxy (Method B - Canonical V2)
                if p.operating_ic_contract_adjusted is not None and prev_p.operating_ic_contract_adjusted is not None:
                    avg_ic_c = (prev_p.operating_ic_contract_adjusted + p.operating_ic_contract_adjusted) / 2.0
                    p.average_ic_contract_adjusted = avg_ic_c
                    if avg_ic_c > 0 and rev_val and (abs(avg_ic_c) / rev_val) >= 0.01 and p.nopat is not None:
                        p.roic_contract_adjusted = p.nopat / avg_ic_c
                        p.corrected_roic_total_nibol = p.roic_contract_adjusted
                    else:
                        p.roic_contract_adjusted = None
                        p.corrected_roic_total_nibol = None

                if p.corrected_roic_total_nibol is not None and p.previous_roic_current_nibcl_only is not None:
                    p.roic_absolute_delta = p.corrected_roic_total_nibol - p.previous_roic_current_nibcl_only
                    if p.previous_roic_current_nibcl_only != 0:
                        p.roic_relative_delta = p.roic_absolute_delta / p.previous_roic_current_nibcl_only

                # Operating Lease Treatment & Sensitivities
                p.operating_lease_roic_convention = "ROU_ASSET_INCLUDED_LIABILITY_TREATED_AS_OPERATING_FINANCING"
                p.roic_with_operating_lease_as_operating_financing = p.roic_contract_adjusted

                # Sensitivity: Capitalized lease liability as financing
                col_curr = (p.current_operating_lease_liability or 0.0) + (p.noncurrent_operating_lease_liability or 0.0)
                col_prev = (prev_p.current_operating_lease_liability or 0.0) + (prev_p.noncurrent_operating_lease_liability or 0.0)
                if p.operating_ic_contract_adjusted is not None and prev_p.operating_ic_contract_adjusted is not None:
                    ic_cap_curr = p.operating_ic_contract_adjusted + col_curr
                    ic_cap_prev = prev_p.operating_ic_contract_adjusted + col_prev
                    avg_ic_cap = (ic_cap_prev + ic_cap_curr) / 2.0
                    if avg_ic_cap > 0 and rev_val and (abs(avg_ic_cap) / rev_val) >= 0.01 and p.nopat is not None:
                        p.roic_with_operating_lease_capitalized_as_financing = p.nopat / avg_ic_cap

                # Customer-Funded Operating Model & Profile Separation
                contract_funding_ratio = (p.total_contract_liabilities / rev_val) if (rev_val and rev_val > 0 and p.total_contract_liabilities) else 0.0
                if contract_funding_ratio >= 0.20:
                    p.customer_funding_profile = "MATERIAL_CUSTOMER_FUNDED_MODEL"
                else:
                    p.customer_funding_profile = "STANDARD_FUNDED_MODEL"

                if p.average_ic_contract_adjusted is not None:
                    if p.average_ic_contract_adjusted > 0 and rev_val and (abs(p.average_ic_contract_adjusted) / rev_val) >= 0.01:
                        p.roic_denominator_status = "VALID_POSITIVE"
                        p.customer_funded_operating_model_status = "STANDARD_CAPITAL_MODEL"
                        p.capital_efficiency_signal = "STANDARD_EFFICIENCY"
                    elif p.average_ic_contract_adjusted <= 0:
                        p.roic_denominator_status = "NEGATIVE_INVESTED_CAPITAL"
                        if contract_funding_ratio >= 0.20:
                            p.customer_funded_operating_model_status = "CUSTOMER_FUNDED_OPERATING_MODEL"
                            p.capital_efficiency_signal = "EXCEPTIONAL_CUSTOMER_FINANCING"
                        else:
                            p.customer_funded_operating_model_status = "UNRELIABLE_DENOMINATOR"
                            p.capital_efficiency_signal = "UNRELIABLE_CAPITAL_BASE"
                    else:
                        p.roic_denominator_status = "NEAR_ZERO_INVESTED_CAPITAL"
                        p.customer_funded_operating_model_status = "UNRELIABLE_DENOMINATOR"
                        p.capital_efficiency_signal = "UNRELIABLE_CAPITAL_BASE"
                else:
                    p.roic_denominator_status = "INSUFFICIENT_DATA"

                # Deferred Tax Sensitivity
                if prev_p.operating_ic_with_deferred_tax_as_operating is not None and p.operating_ic_with_deferred_tax_as_operating is not None:
                    avg_ic_dt_op = (prev_p.operating_ic_with_deferred_tax_as_operating + p.operating_ic_with_deferred_tax_as_operating) / 2.0
                    if avg_ic_dt_op > 0 and rev_val and (abs(avg_ic_dt_op) / rev_val) >= 0.01 and p.nopat is not None:
                        roic_dt_op = p.nopat / avg_ic_dt_op
                        p.roic_deferred_tax_sensitivity = (roic_dt_op - p.roic_contract_adjusted) if p.roic_contract_adjusted is not None else None

                # Year Classification for Persistence & Diagnostic Integrity
                wacc_ref = 0.085
                if ebit_val is not None and ebit_val <= 0:
                    if p.roic_contract_adjusted is None:
                        p.year_classification = "OPERATING_LOSS_ROIC_UNAVAILABLE"
                    else:
                        p.year_classification = "VALID_ROIC_BELOW_WACC"
                elif p.roic_contract_adjusted is not None:
                    if p.roic_contract_adjusted > wacc_ref:
                        p.year_classification = "VALID_ROIC_ABOVE_WACC"
                    else:
                        p.year_classification = "VALID_ROIC_BELOW_WACC"
                elif p.tax_rate_status in ("INSUFFICIENT_PRIOR_TAX_HISTORY", "PRETAX_LOSS", "MISSING_RATE") and (ebit_val is not None and ebit_val > 0):
                    p.year_classification = "TAX_BLOCKED_POSITIVE_OPERATION"
                elif p.roic_denominator_status in ("NEGATIVE_INVESTED_CAPITAL", "NEAR_ZERO_INVESTED_CAPITAL"):
                    p.year_classification = "DENOMINATOR_BLOCKED"
                else:
                    p.year_classification = "MISSING_PERIOD"

            # 3-Year Incremental ROIC
            k_years = min(3, idx)
            if k_years >= 1 and idx >= 2:
                base_p = sorted_periods[idx - k_years]
                if p.nopat is not None and base_p.nopat is not None and p.operating_invested_capital_total_nibol is not None and base_p.operating_invested_capital_total_nibol is not None:
                    d_nop = p.nopat - base_p.nopat
                    d_ic = p.operating_invested_capital_total_nibol - base_p.operating_invested_capital_total_nibol
                    d_ic_rel = (abs(d_ic) / rev_val) if (rev_val and rev_val > 0) else 0.0
                    p.delta_nopat = d_nop
                    p.delta_invested_capital = d_ic
                    p.delta_invested_capital_to_revenue = d_ic_rel
                    if d_ic_rel < 0.01:
                        p.incremental_roic_interpretability = "DENOMINATOR_NEAR_ZERO_RELATIVE_TO_REVENUE"
                        p.multi_year_incremental_roic_3y = None
                    elif d_ic <= 0:
                        p.incremental_roic_interpretability = "NEGATIVE_OR_ZERO_DELTA_INVESTED_CAPITAL"
                        p.multi_year_incremental_roic_3y = None
                    else:
                        p.incremental_roic_interpretability = "INTERPRETABLE_POSITIVE_CAPITAL_ADDITION"
                        p.multi_year_incremental_roic_3y = d_nop / d_ic

        # Coverage assessment
        available_cnt = len(annual_periods)
        coverage_status = "INSUFFICIENT"
        if available_cnt >= 5:
            coverage_status = "FULL_5Y"
        elif available_cnt >= 3:
            coverage_status = "FULL_3Y"
        elif available_cnt > 0:
            coverage_status = "PARTIAL"

        bal_cov = "FULL_6Y" if available_cnt >= 6 else (f"FULL_5Y" if available_cnt == 5 else f"{available_cnt}_OF_6")
        avg_roic_cov = f"{max(0, available_cnt - 1)}_OF_{requested_years}"

        missing_by_year = {}
        for p in annual_periods:
            miss = [k for k, m in p.metrics.items() if m.value is None and k in ['revenue', 'cfo', 'capex', 'operating_income', 'interest_expense', 'income_tax_expense']]
            if miss:
                missing_by_year[str(p.fiscal_year)] = miss

        # Compute series hashes for full temporal traceability
        bal_series = [{str(p.fiscal_year): p.metrics["total_assets"].value if "total_assets" in p.metrics else None} for p in annual_periods]
        tax_series = [{str(p.fiscal_year): p.applicable_tax_rate} for p in annual_periods]
        opinc_series = [{str(p.fiscal_year): p.metrics["operating_income"].value if "operating_income" in p.metrics else None} for p in annual_periods]
        roic_series = [{str(p.fiscal_year): p.roic_contract_adjusted} for p in annual_periods]

        bal_hash = hashlib.sha256(json.dumps(bal_series, sort_keys=True).encode("utf-8")).hexdigest()
        tax_hash = hashlib.sha256(json.dumps(tax_series, sort_keys=True).encode("utf-8")).hexdigest()
        opinc_hash = hashlib.sha256(json.dumps(opinc_series, sort_keys=True).encode("utf-8")).hexdigest()
        roic_hash = hashlib.sha256(json.dumps(roic_series, sort_keys=True).encode("utf-8")).hexdigest()

        coverage_summary = HistoricalCoverageSummary(
            requested_years=requested_years,
            available_years_count=available_cnt,
            coverage_status=coverage_status,
            balance_input_coverage=bal_cov,
            average_capital_roic_coverage=avg_roic_cov,
            required_balance_periods=required_balance_periods,
            requested_roic_years=requested_roic_years,
            available_fiscal_years=[p.fiscal_year for p in annual_periods],
            missing_mandatory_fields_by_year=missing_by_year,
            balance_series_hash=bal_hash,
            tax_series_hash=tax_hash,
            operating_income_series_hash=opinc_hash,
            roic_input_series_hash=roic_hash,
        )

        now_iso = datetime.now(timezone.utc).isoformat()
        lineage = HistoricalLineage(
            ticker=ticker,
            cik=padded_cik,
            upstream_run_id=upstream_run_id,
            contract_version="1.5.0",
            source_dataset_name="companyfacts.zip",
            source_dataset_hash=source_hash,
            extractor_version="1.5.0",
            metrics_engine_version=metrics_engine_version,
            data_cutoff=data_cutoff,
            generated_at=now_iso,
        )

        # Create Contract without hash first
        contract = HistoricalFinancialSeriesContract(
            contract_version="1.5.0",
            lineage=lineage,
            coverage=coverage_summary,
            annual_periods=annual_periods,
            artifact_content_hash=None,
        )

        # Compute canonical artifact_content_hash
        json_dict = contract.model_dump(mode="json")
        json_dict["artifact_content_hash"] = None
        canonical_bytes = json.dumps(json_dict, sort_keys=True, indent=2).encode("utf-8")
        content_hash = hashlib.sha256(canonical_bytes).hexdigest()

        # Update contract with hash
        contract.artifact_content_hash = content_hash
        json_dict["artifact_content_hash"] = content_hash

        audit_report = HistoricalSeriesAuditReport(
            ticker=ticker,
            cik=padded_cik,
            upstream_run_id=upstream_run_id,
            data_cutoff=data_cutoff,
            artifact_content_hash=content_hash,
            candidate_observations_by_metric_and_year=audit_candidates_dict,
            amendments_detected_count=amendments_count,
            restatements_applied_count=restatements_count,
            audit_findings=audit_findings,
        )

        # Write artifacts to versioned output directories
        ticker_out_dir = os.path.join(output_base_dir, upstream_run_id, ticker)
        series_path = os.path.join(ticker_out_dir, "historical_financial_series.json")
        audit_path = os.path.join(ticker_out_dir, "historical_series_audit.json")

        if persist_to_disk:
            os.makedirs(ticker_out_dir, exist_ok=True)
            with open(series_path, "w", encoding="utf-8") as f:
                f.write(json.dumps(json_dict, indent=2))
            with open(audit_path, "w", encoding="utf-8") as f:
                f.write(json.dumps(audit_report.model_dump(mode="json"), indent=2))

        return contract, audit_report, {
            "series_path": series_path,
            "audit_path": audit_path,
            "artifact_content_hash": content_hash,
            "homogeneity_profile": homog_profile,
        }

    def generate_coverage_report(
        self,
        contracts: List[HistoricalFinancialSeriesContract],
        upstream_run_id: str,
        data_cutoff: str,
        output_base_dir: str = "outputs/historical",
    ) -> Tuple[HistoricalCoverageReport, str]:
        source_hash = self.get_source_dataset_hash()
        items = []
        full_5y = 0
        full_3y = 0
        partial = 0
        insufficient = 0

        for c in contracts:
            t = c.lineage.ticker
            cik = c.lineage.cik
            years = [p.fiscal_year for p in c.annual_periods]
            status = c.coverage.coverage_status
            if status == "FULL_5Y":
                full_5y += 1
            elif status == "FULL_3Y":
                full_3y += 1
            elif status == "PARTIAL":
                partial += 1
            else:
                insufficient += 1

            has_cfo = all(p.metrics.get("cfo") and p.metrics["cfo"].value is not None for p in c.annual_periods)
            has_capex = all(p.metrics.get("capex") and p.metrics["capex"].value is not None for p in c.annual_periods)
            has_int_exp = any(p.metrics.get("interest_expense") and p.metrics["interest_expense"].value is not None for p in c.annual_periods)
            has_int_paid = any(p.metrics.get("interest_paid") and p.metrics["interest_paid"].value is not None for p in c.annual_periods)
            has_tax_exp = any(p.metrics.get("income_tax_expense") and p.metrics["income_tax_expense"].value is not None for p in c.annual_periods)
            has_cash_taxes = any(p.metrics.get("cash_taxes_paid") and p.metrics["cash_taxes_paid"].value is not None for p in c.annual_periods)

            items.append(HistoricalCoverageItem(
                ticker=t,
                cik=cik,
                requested_years=c.coverage.requested_years,
                available_years_count=len(years),
                coverage_status=status,
                years=years,
                has_cfo=has_cfo,
                has_capex=has_capex,
                has_interest_expense=has_int_exp,
                has_interest_paid=has_int_paid,
                has_tax_expense=has_tax_exp,
                has_cash_taxes=has_cash_taxes,
                notes=list(c.coverage.missing_mandatory_fields_by_year.keys()),
            ))

        now_iso = datetime.now(timezone.utc).isoformat()
        report = HistoricalCoverageReport(
            upstream_run_id=upstream_run_id,
            contract_version="1.1.0",
            source_dataset_hash=source_hash,
            data_cutoff=data_cutoff,
            generated_at=now_iso,
            total_companies_evaluated=len(contracts),
            full_5y_count=full_5y,
            full_3y_count=full_3y,
            partial_count=partial,
            insufficient_count=insufficient,
            items=items,
        )

        run_dir = os.path.join(output_base_dir, upstream_run_id)
        os.makedirs(run_dir, exist_ok=True)
        report_path = os.path.join(run_dir, "historical_coverage_report.json")
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(json.dumps(report.model_dump(mode="json"), indent=2))

        return report, report_path
