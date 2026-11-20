# -*- coding: utf-8 -*-
"""Foreign Private Issuer (FPI) and Cross-Border Reporting Support.


Provides:
1. Supported reporting currency registry and monetary unit validation.
2. Curated IFRS concept registry and taxonomy precedence mapping.
3. Issuer reporting profile resolution (Domestic vs FPI vs Transitioned).
4. Homogeneous accounting standard and primary currency resolution.
5. Content-driven 6-K filing classification.
6. Multi-periodicity interim and TTM derivation engine.
"""

from functools import lru_cache
from dataclasses import dataclass
from datetime import datetime, date
from typing import Optional, Dict, Any, List, Set, Tuple


SUPPORTED_REPORTING_CURRENCIES: Set[str] = {
    "USD", "EUR", "GBP", "CAD", "JPY", "CHF", "AUD", "CNY", "SEK",
    "DKK", "NOK", "HKD", "SGD", "NZD", "KRW", "BRL", "INR", "MXN",
    "TWD", "ZAR", "ILS", "PLN",
}


def is_monetary_currency_unit(unit_str: str) -> bool:
    """Returns True if the given unit string represents a supported monetary currency."""
    if not unit_str or not isinstance(unit_str, str):
        return False
    clean = unit_str.strip().upper()
    return clean in SUPPORTED_REPORTING_CURRENCIES


@dataclass(frozen=True)
class IfrsConceptSpec:
    """Specification for an audited IFRS concept in ifrs-full taxonomy."""
    canonical_concept: str
    ifrs_tag: str
    ias_ifrs_reference: str
    definition: str
    precedence_rank: int
    expected_unit_type: str
    period_type: str
    sign_convention: str
    comparability_controls: str


IFRS_CONCEPT_REGISTRY: List[IfrsConceptSpec] = [
    # --- Revenue ---
    IfrsConceptSpec(
        canonical_concept="revenue",
        ifrs_tag="RevenueFromContractsWithCustomers",
        ias_ifrs_reference="IFRS 15.113",
        definition="Revenue from contracts with customers recognized over time or at a point in time",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Primary audited revenue standard under IFRS 15 post-2018",
    ),
    IfrsConceptSpec(
        canonical_concept="revenue",
        ifrs_tag="Revenue",
        ias_ifrs_reference="IAS 1.82(a)",
        definition="Total revenue arising in the course of ordinary activities",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="General top-level revenue concept under IAS 1",
    ),
    IfrsConceptSpec(
        canonical_concept="revenue",
        ifrs_tag="GrossRevenue",
        ias_ifrs_reference="IAS 18.9",
        definition="Gross inflow of economic benefits during the period arising in ordinary activities",
        precedence_rank=3,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Legacy revenue concept under IAS 18",
    ),

    # --- Cost of Revenue ---
    IfrsConceptSpec(
        canonical_concept="cost_of_revenue",
        ifrs_tag="CostOfSales",
        ias_ifrs_reference="IAS 1.103",
        definition="Cost of sales or direct costs of goods and services sold",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Function of expense presentation under IAS 1 and IAS 2",
    ),

    # --- Gross Profit ---
    IfrsConceptSpec(
        canonical_concept="gross_profit",
        ifrs_tag="GrossProfit",
        ias_ifrs_reference="IAS 1.103",
        definition="Revenue less cost of sales",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Directly reported gross profit line item",
    ),

    # --- Operating Income / Profit ---
    IfrsConceptSpec(
        canonical_concept="operating_income",
        ifrs_tag="ProfitLossFromOperatingActivities",
        ias_ifrs_reference="IAS 1.BC56",
        definition="Profit or loss from operating activities before finance costs and tax",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="NEGATIVE_OR_POSITIVE",
        comparability_controls="Primary operating profit benchmark under IFRS",
    ),
    IfrsConceptSpec(
        canonical_concept="operating_income",
        ifrs_tag="OperatingProfit",
        ias_ifrs_reference="IAS 1",
        definition="Operating profit as reported on income statement",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="NEGATIVE_OR_POSITIVE",
        comparability_controls="Secondary synonym for operating profit",
    ),

    # --- Research and Development ---
    IfrsConceptSpec(
        canonical_concept="research_and_development",
        ifrs_tag="ResearchAndDevelopmentExpense",
        ias_ifrs_reference="IAS 38.126",
        definition="Research and development costs recognized as an expense during period",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Expensed R&D; does not include capitalized development costs under IAS 38",
    ),

    # --- SG&A and Operating Expenses ---
    IfrsConceptSpec(
        canonical_concept="sga_expense",
        ifrs_tag="SellingGeneralAndAdministrativeExpense",
        ias_ifrs_reference="IAS 1",
        definition="Combined selling, general and administrative expenses",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Function of expense classification",
    ),
    IfrsConceptSpec(
        canonical_concept="sga_expense",
        ifrs_tag="AdministrativeExpense",
        ias_ifrs_reference="IAS 1.104",
        definition="General and administrative expenses",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Administrative expenses when selling costs are presented separately",
    ),
    IfrsConceptSpec(
        canonical_concept="operating_expenses",
        ifrs_tag="OperatingExpenses",
        ias_ifrs_reference="IAS 1",
        definition="Total operating expenses",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Total operating expenses excluding finance costs",
    ),

    # --- Finance Costs & Income ---
    IfrsConceptSpec(
        canonical_concept="interest_expense",
        ifrs_tag="FinanceCosts",
        ias_ifrs_reference="IAS 1.82(b)",
        definition="Finance costs including interest expense and borrowing costs",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Mandatory income statement line under IAS 1.82(b)",
    ),
    IfrsConceptSpec(
        canonical_concept="interest_expense",
        ifrs_tag="InterestExpense",
        ias_ifrs_reference="IAS 23 / IFRS 7",
        definition="Interest expense on financial liabilities",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Narrower component of finance costs",
    ),
    IfrsConceptSpec(
        canonical_concept="interest_income",
        ifrs_tag="FinanceIncome",
        ias_ifrs_reference="IAS 1",
        definition="Finance income including interest and dividend income",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Operating finance income",
    ),
    IfrsConceptSpec(
        canonical_concept="interest_income",
        ifrs_tag="InterestIncome",
        ias_ifrs_reference="IFRS 7",
        definition="Interest income calculated using effective interest method",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Narrower interest income component",
    ),

    # --- Pre-tax & Tax ---
    IfrsConceptSpec(
        canonical_concept="income_before_tax",
        ifrs_tag="ProfitLossBeforeTax",
        ias_ifrs_reference="IAS 1.81A",
        definition="Profit or loss before tax from continuing operations",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="NEGATIVE_OR_POSITIVE",
        comparability_controls="Standard pre-tax benchmark under IAS 1",
    ),
    IfrsConceptSpec(
        canonical_concept="income_tax_expense",
        ifrs_tag="IncomeTaxExpenseContinuingOperations",
        ias_ifrs_reference="IAS 12.79",
        definition="Current and deferred income tax expense relating to continuing operations",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Tax expense excluding discontinued operations",
    ),
    IfrsConceptSpec(
        canonical_concept="income_tax_expense",
        ifrs_tag="IncomeTaxExpense",
        ias_ifrs_reference="IAS 1.82(d)",
        definition="Total income tax expense or benefit",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Total tax line on income statement",
    ),

    # --- Net Income ---
    IfrsConceptSpec(
        canonical_concept="net_income",
        ifrs_tag="ProfitLoss",
        ias_ifrs_reference="IAS 1.81A",
        definition="Profit or loss for the period",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="NEGATIVE_OR_POSITIVE",
        comparability_controls="Comprehensive bottom-line profit before attribution",
    ),
    IfrsConceptSpec(
        canonical_concept="net_income",
        ifrs_tag="ProfitLossAttributableToOwnersOfParent",
        ias_ifrs_reference="IAS 1.81B(a)(ii)",
        definition="Profit or loss attributable to ordinary equity holders of the parent",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="NEGATIVE_OR_POSITIVE",
        comparability_controls="Net income after non-controlling interest",
    ),
    IfrsConceptSpec(
        canonical_concept="net_income_attributable_to_common",
        ifrs_tag="ProfitLossAttributableToOwnersOfParent",
        ias_ifrs_reference="IAS 1.81B(a)(ii)",
        definition="Profit or loss attributable to owners of the parent entity",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="NEGATIVE_OR_POSITIVE",
        comparability_controls="Net income attributable to common shareholders",
    ),

    # --- Depreciation and Amortization ---
    IfrsConceptSpec(
        canonical_concept="depreciation_and_amortization",
        ifrs_tag="DepreciationAndAmortisationExpense",
        ias_ifrs_reference="IAS 1.104",
        definition="Total depreciation of tangible assets and amortisation of intangible assets",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Nature of expense line item under IAS 1",
    ),
    IfrsConceptSpec(
        canonical_concept="depreciation_and_amortization",
        ifrs_tag="DepreciationExpense",
        ias_ifrs_reference="IAS 16",
        definition="Depreciation expense of property, plant and equipment",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Tangible asset depreciation when amortisation is reported separately",
    ),

    # --- Balance Sheet Assets ---
    IfrsConceptSpec(
        canonical_concept="cash_and_equivalents",
        ifrs_tag="CashAndCashEquivalents",
        ias_ifrs_reference="IAS 7.6 / IAS 1.54(i)",
        definition="Cash on hand and demand deposits together with short-term liquid investments",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Cash and cash equivalents line item",
    ),
    IfrsConceptSpec(
        canonical_concept="short_term_investments",
        ifrs_tag="OtherCurrentFinancialAssets",
        ias_ifrs_reference="IFRS 7 / IAS 1.54(d)",
        definition="Short-term marketable securities and current financial assets",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Current liquid financial assets held at fair value or amortized cost",
    ),
    IfrsConceptSpec(
        canonical_concept="short_term_investments",
        ifrs_tag="ShorttermInvestments",
        ias_ifrs_reference="IAS 1",
        definition="Short-term investments classified as current assets",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Synonym for short-term investments",
    ),
    IfrsConceptSpec(
        canonical_concept="accounts_receivable",
        ifrs_tag="TradeAndOtherCurrentReceivables",
        ias_ifrs_reference="IAS 1.54(h)",
        definition="Trade receivables and other short-term receivables from contracts with customers",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Combined current trade and other receivables under IFRS",
    ),
    IfrsConceptSpec(
        canonical_concept="accounts_receivable",
        ifrs_tag="TradeReceivables",
        ias_ifrs_reference="IFRS 7",
        definition="Amounts billed and currently due from customers",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Pure trade receivables line item",
    ),
    IfrsConceptSpec(
        canonical_concept="inventory",
        ifrs_tag="Inventories",
        ias_ifrs_reference="IAS 2.36 / IAS 1.54(g)",
        definition="Raw materials, work-in-progress, and finished goods held for sale",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Measured at lower of cost and net realizable value under IAS 2",
    ),
    IfrsConceptSpec(
        canonical_concept="total_current_assets",
        ifrs_tag="CurrentAssets",
        ias_ifrs_reference="IAS 1.66",
        definition="Total assets classified as current under IAS 1",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Standard current assets subtotal",
    ),
    IfrsConceptSpec(
        canonical_concept="property_plant_equipment",
        ifrs_tag="PropertyPlantAndEquipment",
        ias_ifrs_reference="IAS 16.73 / IAS 1.54(a)",
        definition="Tangible items held for use in production, supply of goods, or rental",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Carrying amount of property, plant, and equipment under IAS 16",
    ),
    IfrsConceptSpec(
        canonical_concept="goodwill",
        ifrs_tag="Goodwill",
        ias_ifrs_reference="IFRS 3.B67 / IAS 1.54(c)",
        definition="Goodwill recognized in business combinations",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Subject to annual impairment test under IAS 36",
    ),
    IfrsConceptSpec(
        canonical_concept="intangible_assets",
        ifrs_tag="IntangibleAssetsOtherThanGoodwill",
        ias_ifrs_reference="IAS 38.118 / IAS 1.54(c)",
        definition="Identifiable non-monetary assets without physical substance",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Patents, licenses, capitalized software, and brand names under IAS 38",
    ),
    IfrsConceptSpec(
        canonical_concept="total_assets",
        ifrs_tag="Assets",
        ias_ifrs_reference="IAS 1.66",
        definition="Total assets recognized in statement of financial position",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Sum of current and non-current assets",
    ),

    # --- Balance Sheet Liabilities & Equity ---
    IfrsConceptSpec(
        canonical_concept="accounts_payable",
        ifrs_tag="TradeAndOtherCurrentPayables",
        ias_ifrs_reference="IAS 1.54(k)",
        definition="Liabilities to pay for goods or services received from suppliers",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Combined current trade and other operating payables",
    ),
    IfrsConceptSpec(
        canonical_concept="accounts_payable",
        ifrs_tag="TradeAndOtherPayablesToTradeSuppliers",
        ias_ifrs_reference="IFRS 7",
        definition="Amounts due to trade suppliers for purchases",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Trade accounts payable",
    ),
    IfrsConceptSpec(
        canonical_concept="short_term_debt",
        ifrs_tag="CurrentPortionOfLongtermBorrowings",
        ias_ifrs_reference="IFRS 7 / IAS 1.69",
        definition="Portion of non-current borrowings due within twelve months",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Current maturities of long-term debt",
    ),
    IfrsConceptSpec(
        canonical_concept="short_term_debt",
        ifrs_tag="ShorttermBorrowings",
        ias_ifrs_reference="IFRS 7 / IAS 1.54(m)",
        definition="Short-term debt obligations, bank overdrafts, and commercial paper",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Short-term borrowings line item",
    ),
    IfrsConceptSpec(
        canonical_concept="short_term_debt",
        ifrs_tag="CurrentFinancialLiabilities",
        ias_ifrs_reference="IFRS 7 / IAS 1.54(m)",
        definition="Current financial liabilities measured at amortised cost or fair value",
        precedence_rank=3,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Broad current financial liabilities category",
    ),
    IfrsConceptSpec(
        canonical_concept="total_current_liabilities",
        ifrs_tag="CurrentLiabilities",
        ias_ifrs_reference="IAS 1.69",
        definition="Total liabilities classified as current under IAS 1",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Current liabilities subtotal",
    ),
    IfrsConceptSpec(
        canonical_concept="long_term_debt",
        ifrs_tag="NoncurrentBorrowings",
        ias_ifrs_reference="IFRS 7 / IAS 1.54(m)",
        definition="Long-term borrowings due beyond twelve months",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Non-current financial debt excluding lease liabilities",
    ),
    IfrsConceptSpec(
        canonical_concept="long_term_debt",
        ifrs_tag="LongtermBorrowings",
        ias_ifrs_reference="IFRS 7",
        definition="Long-term debt obligations",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Synonym for non-current borrowings",
    ),
    IfrsConceptSpec(
        canonical_concept="long_term_debt",
        ifrs_tag="NoncurrentFinancialLiabilities",
        ias_ifrs_reference="IFRS 7 / IAS 1.54(m)",
        definition="Non-current financial liabilities line item",
        precedence_rank=3,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Broad non-current financial liabilities category",
    ),
    IfrsConceptSpec(
        canonical_concept="total_liabilities",
        ifrs_tag="Liabilities",
        ias_ifrs_reference="IAS 1.69",
        definition="Total liabilities recognized in statement of financial position",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Sum of current and non-current liabilities",
    ),
    IfrsConceptSpec(
        canonical_concept="stockholders_equity",
        ifrs_tag="Equity",
        ias_ifrs_reference="IAS 1.54(r)",
        definition="Total equity comprising share capital, reserves, and retained earnings",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Total equity including non-controlling interest",
    ),
    IfrsConceptSpec(
        canonical_concept="stockholders_equity",
        ifrs_tag="EquityAttributableToOwnersOfParent",
        ias_ifrs_reference="IAS 1.54(q)",
        definition="Equity attributable to owners of the parent entity",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Equity excluding non-controlling interests",
    ),

    # --- Cash Flow Statement ---
    IfrsConceptSpec(
        canonical_concept="operating_cash_flow",
        ifrs_tag="CashFlowsFromUsedInOperatingActivities",
        ias_ifrs_reference="IAS 7.10",
        definition="Net cash flows from or used in operating activities",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="NEGATIVE_OR_POSITIVE",
        comparability_controls="Standard operating cash flow line under IAS 7",
    ),
    IfrsConceptSpec(
        canonical_concept="investing_cash_flow",
        ifrs_tag="CashFlowsFromUsedInInvestingActivities",
        ias_ifrs_reference="IAS 7.10",
        definition="Net cash flows from or used in investing activities",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="NEGATIVE_OR_POSITIVE",
        comparability_controls="Investing cash flow line under IAS 7",
    ),
    IfrsConceptSpec(
        canonical_concept="financing_cash_flow",
        ifrs_tag="CashFlowsFromUsedInFinancingActivities",
        ias_ifrs_reference="IAS 7.10",
        definition="Net cash flows from or used in financing activities",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="NEGATIVE_OR_POSITIVE",
        comparability_controls="Financing cash flow line under IAS 7",
    ),
    IfrsConceptSpec(
        canonical_concept="cash_from_financing",
        ifrs_tag="CashFlowsFromUsedInFinancingActivities",
        ias_ifrs_reference="IAS 7.10",
        definition="Net cash flows from or used in financing activities",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="NEGATIVE_OR_POSITIVE",
        comparability_controls="Financing cash flow alias",
    ),
    IfrsConceptSpec(
        canonical_concept="capex",
        ifrs_tag="PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
        ias_ifrs_reference="IAS 7.16(a)",
        definition="Cash payments to acquire property, plant, and equipment",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Primary capital expenditure tag under IAS 7",
    ),
    IfrsConceptSpec(
        canonical_concept="capex",
        ifrs_tag="PurchaseOfPropertyPlantAndEquipmentAndIntangibleAssets",
        ias_ifrs_reference="IAS 7.16(a)",
        definition="Combined purchases of PP&E and intangible assets",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Broader capex concept including intangibles",
    ),
    IfrsConceptSpec(
        canonical_concept="capex",
        ifrs_tag="PurchaseOfPropertyPlantAndEquipment",
        ias_ifrs_reference="IAS 7.16(a)",
        definition="Additions or purchases of property, plant and equipment",
        precedence_rank=3,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Secondary capex tag",
    ),
    IfrsConceptSpec(
        canonical_concept="capex",
        ifrs_tag="PaymentsForPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
        ias_ifrs_reference="IAS 7.16(a)",
        definition="Cash outflow for property, plant, and equipment additions",
        precedence_rank=4,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Alternative wording for capex",
    ),
    IfrsConceptSpec(
        canonical_concept="dividends_paid",
        ifrs_tag="DividendsPaidClassifiedAsFinancingActivities",
        ias_ifrs_reference="IAS 7.31",
        definition="Dividends paid to shareholders classified in financing activities",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Standard dividends paid line under IAS 7",
    ),
    IfrsConceptSpec(
        canonical_concept="dividends_paid",
        ifrs_tag="DividendsPaid",
        ias_ifrs_reference="IAS 7.31",
        definition="Dividends paid during period",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Generic dividends paid tag",
    ),
    IfrsConceptSpec(
        canonical_concept="share_repurchases",
        ifrs_tag="PaymentsForRepurchaseOfSharesClassifiedAsFinancingActivities",
        ias_ifrs_reference="IAS 7.17(b)",
        definition="Cash payments to acquire or redeem entity's shares",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Share repurchases line item",
    ),

    # --- Share Counts ---
    IfrsConceptSpec(
        canonical_concept="shares_outstanding_point_in_time",
        ifrs_tag="NumberOfSharesOutstanding",
        ias_ifrs_reference="IAS 1.79(a)",
        definition="Point-in-time count of ordinary shares issued and outstanding",
        precedence_rank=1,
        expected_unit_type="SHARES",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Point-in-time common share count",
    ),
    IfrsConceptSpec(
        canonical_concept="shares_outstanding_point_in_time",
        ifrs_tag="NumberOfOrdinaryShares",
        ias_ifrs_reference="IAS 1.79(a)",
        definition="Number of ordinary shares outstanding at period end",
        precedence_rank=2,
        expected_unit_type="SHARES",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Synonym for point-in-time shares",
    ),
    IfrsConceptSpec(
        canonical_concept="shares_diluted_weighted_avg",
        ifrs_tag="AdjustedWeightedAverageShares",
        ias_ifrs_reference="IAS 33.70(b)",
        definition="Weighted average number of ordinary shares adjusted for effects of all dilutive potential shares",
        precedence_rank=1,
        expected_unit_type="SHARES",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Primary diluted share count under IAS 33",
    ),
    IfrsConceptSpec(
        canonical_concept="shares_diluted_weighted_avg",
        ifrs_tag="DilutedWeightedAverageShares",
        ias_ifrs_reference="IAS 33.70(b)",
        definition="Diluted weighted average shares outstanding",
        precedence_rank=2,
        expected_unit_type="SHARES",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Alternative naming for diluted share count",
    ),
    IfrsConceptSpec(
        canonical_concept="shares_basic_weighted_avg",
        ifrs_tag="WeightedAverageShares",
        ias_ifrs_reference="IAS 33.70(a)",
        definition="Weighted average number of ordinary shares outstanding during period",
        precedence_rank=1,
        expected_unit_type="SHARES",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Basic share count under IAS 33",
    ),

    # --- Leases & SBC ---
    IfrsConceptSpec(
        canonical_concept="finance_lease_liability",
        ifrs_tag="LeaseLiabilitiesCurrent",
        ias_ifrs_reference="IFRS 16.47(b)",
        definition="Current portion of lease liabilities under IFRS 16",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Current lease liability",
    ),
    IfrsConceptSpec(
        canonical_concept="finance_lease_liability",
        ifrs_tag="LeaseLiabilitiesNoncurrent",
        ias_ifrs_reference="IFRS 16.47(b)",
        definition="Non-current portion of lease liabilities under IFRS 16",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Non-current lease liability",
    ),
    IfrsConceptSpec(
        canonical_concept="finance_lease_liability",
        ifrs_tag="LeaseLiabilities",
        ias_ifrs_reference="IFRS 16.47(b)",
        definition="Total lease liabilities recognized on balance sheet",
        precedence_rank=3,
        expected_unit_type="MONETARY",
        period_type="INSTANT",
        sign_convention="POSITIVE",
        comparability_controls="Total lease liabilities combined",
    ),
    IfrsConceptSpec(
        canonical_concept="stock_based_compensation",
        ifrs_tag="AdjustmentsForSharebasedPayments",
        ias_ifrs_reference="IFRS 2 / IAS 7.20(b)",
        definition="Non-cash share-based payment expense added back in cash flows",
        precedence_rank=1,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="Share-based compensation expense from cash flow statement",
    ),
    IfrsConceptSpec(
        canonical_concept="stock_based_compensation",
        ifrs_tag="ExpenseFromSharebasedPaymentTransactions",
        ias_ifrs_reference="IFRS 2.50",
        definition="Total share-based compensation expense recognized in profit or loss",
        precedence_rank=2,
        expected_unit_type="MONETARY",
        period_type="DURATION",
        sign_convention="POSITIVE",
        comparability_controls="P&L share-based payment expense",
    ),
]


IFRS_TAG_PRECEDENCE: Dict[str, int] = {
    spec.ifrs_tag.lower(): spec.precedence_rank
    for spec in IFRS_CONCEPT_REGISTRY
}


IFRS_TAG_TO_STAGE1_CONCEPT: Dict[str, str] = {
    spec.ifrs_tag.lower(): spec.canonical_concept
    for spec in IFRS_CONCEPT_REGISTRY
}


def resolve_issuer_reporting_profile(
    raw_company_facts: Dict[str, Any],
    submission_forms: Optional[List[str]] = None,
    data_cutoff: str = "",
) -> Dict[str, Any]:
    """Resolves whether an issuer is domestic, foreign private issuer (FPI), or transitioned.

    Classification is strictly point-in-time at filed <= data_cutoff.
    """
    norm_cutoff = data_cutoff[:10] if data_cutoff and len(data_cutoff) >= 10 else "9999-12-31"

    annual_forms_found: List[Tuple[str, str]] = []  # (filing_date, form_name)
    has_ifrs_facts = False
    has_us_gaap_facts = False

    facts_dict = raw_company_facts.get("facts", {})
    if "ifrs-full" in facts_dict and facts_dict["ifrs-full"]:
        has_ifrs_facts = True
    if "us-gaap" in facts_dict and facts_dict["us-gaap"]:
        has_us_gaap_facts = True

    # Scan all taxonomy unit facts to collect annual filings
    annual_forms = {"10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A"}
    norm_forms: Dict[Any, str] = {}
    for tax_key in ("dei", "us-gaap", "ifrs-full"):
        tax_node = facts_dict.get(tax_key, {})
        for tag_name, concept_node in tax_node.items():
            if not isinstance(concept_node, dict):
                continue
            units_dict = concept_node.get("units", {})
            for unit_name, items in units_dict.items():
                for item in items:
                    raw_form = item.get("form")
                    form = norm_forms.get(raw_form)
                    if form is None:
                        form = norm_forms[raw_form] = str(raw_form or "").upper().strip()
                    if form not in annual_forms:
                        continue
                    filed = str(item.get("filed") or "")[:10]
                    if filed and filed > norm_cutoff:
                        continue
                    annual_forms_found.append((filed, form))

    # Also incorporate external submission forms if provided
    if submission_forms:
        for s_form in submission_forms:
            s_clean = str(s_form).upper().strip()
            if s_clean in {"10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A"}:
                annual_forms_found.append(("", s_clean))

    if not annual_forms_found:
        return {
            "filer_category": "NO_RECENT_ANNUAL_REPORT",
            "sub_profile": "NO_RECENT_ANNUAL_REPORT",
            "primary_annual_form": "",
            "has_ifrs": has_ifrs_facts,
            "has_us_gaap": has_us_gaap_facts,
            "transition_detected": False,
            "latest_annual_filing_date": "",
        }

    # Sort annual forms by filing date descending
    annual_forms_found.sort(key=lambda x: (x[0], 1 if "/A" in x[1] else 0), reverse=True)
    latest_filing_date, latest_form = annual_forms_found[0]

    all_historical_forms = {f for _, f in annual_forms_found}
    has_historical_fpi_forms = any(f.startswith("20-F") or f.startswith("40-F") for f in all_historical_forms)
    has_recent_10k = latest_form.startswith("10-K")

    if has_recent_10k:
        if has_historical_fpi_forms:
            return {
                "filer_category": "FOREIGN_PRIVATE_ISSUER",
                "sub_profile": "FPI_TRANSITIONED_TO_DOMESTIC_10K",
                "primary_annual_form": latest_form,
                "has_ifrs": has_ifrs_facts,
                "has_us_gaap": has_us_gaap_facts,
                "transition_detected": True,
                "latest_annual_filing_date": latest_filing_date,
            }
        else:
            return {
                "filer_category": "DOMESTIC_SEC_FILER",
                "sub_profile": "DOMESTIC_10K",
                "primary_annual_form": latest_form,
                "has_ifrs": has_ifrs_facts,
                "has_us_gaap": has_us_gaap_facts,
                "transition_detected": False,
                "latest_annual_filing_date": latest_filing_date,
            }

    if latest_form.startswith("20-F"):
        sub_prof = "FPI_20F_IFRS" if has_ifrs_facts else "FPI_20F_US_GAAP"
        return {
            "filer_category": "FOREIGN_PRIVATE_ISSUER",
            "sub_profile": sub_prof,
            "primary_annual_form": latest_form,
            "has_ifrs": has_ifrs_facts,
            "has_us_gaap": has_us_gaap_facts,
            "transition_detected": False,
            "latest_annual_filing_date": latest_filing_date,
        }

    if latest_form.startswith("40-F"):
        sub_prof = "FPI_40F_IFRS" if has_ifrs_facts else "FPI_40F_US_GAAP"
        return {
            "filer_category": "FOREIGN_PRIVATE_ISSUER",
            "sub_profile": sub_prof,
            "primary_annual_form": latest_form,
            "has_ifrs": has_ifrs_facts,
            "has_us_gaap": has_us_gaap_facts,
            "transition_detected": False,
            "latest_annual_filing_date": latest_filing_date,
        }

    return {
        "filer_category": "FOREIGN_PRIVATE_ISSUER",
        "sub_profile": "FPI_20F_IFRS" if has_ifrs_facts else "DOMESTIC_10K",
        "primary_annual_form": latest_form,
        "has_ifrs": has_ifrs_facts,
        "has_us_gaap": has_us_gaap_facts,
        "transition_detected": False,
        "latest_annual_filing_date": latest_filing_date,
    }


def resolve_homogeneous_standard_and_currency(
    annual_facts_pool: List[Dict[str, Any]],
    data_cutoff: str = "",
    required_periods: int = 6,
) -> Dict[str, Any]:
    """Selects a single accounting standard and primary currency across annual observations.

    Isolates convenience translations (e.g. USD reported alongside functional CNY/EUR)
    and detects accounting standard changes (US_GAAP <-> IFRS) or currency switches.
    """
    norm_cutoff = data_cutoff[:10] if data_cutoff and len(data_cutoff) >= 10 else "9999-12-31"

    valid_facts = []
    for f in annual_facts_pool:
        if not isinstance(f, dict):
            continue
        filed = str(f.get("filed") or "")[:10]
        if filed and filed > norm_cutoff:
            continue
        valid_facts.append(f)

    if not valid_facts:
        return {
            "primary_standard": "US_GAAP",
            "primary_currency": "USD",
            "convenience_currencies": [],
            "accounting_standard_break": False,
            "accounting_standard_break_details": None,
            "currency_break": False,
            "currency_break_details": None,
            "homogeneous_facts_count": 0,
            "excluded_convenience_facts_count": 0,
            "excluded_non_standard_facts_count": 0,
        }

    # Group monetary facts by end date / period
    by_period: Dict[str, List[Dict[str, Any]]] = {}
    for f in valid_facts:
        end_d = str(f.get("end") or "")[:10]
        if not end_d:
            continue
        by_period.setdefault(end_d, []).append(f)

    sorted_periods = sorted(by_period.keys(), reverse=True)
    recent_periods = sorted_periods[:required_periods]

    # Count taxonomy and currency frequencies across recent periods
    tax_counts: Dict[str, int] = {}
    curr_counts: Dict[str, int] = {}
    period_standards: Dict[str, str] = {}
    period_currencies: Dict[str, str] = {}

    for p in recent_periods:
        p_facts = by_period[p]
        p_tax: Dict[str, int] = {}
        p_curr: Dict[str, int] = {}

        for f in p_facts:
            raw_tax = str(f.get("taxonomy") or "US_GAAP").upper()
            if "IFRS" in raw_tax:
                tax = "IFRS"
            elif "GAAP" in raw_tax:
                tax = "US_GAAP"
            else:
                continue  # DEI, SEC, and other metadata taxonomies are not accounting standards
            unit = str(f.get("unit") or "").upper().strip()
            p_tax[tax] = p_tax.get(tax, 0) + 1
            if is_monetary_currency_unit(unit):
                p_curr[unit] = p_curr.get(unit, 0) + 1

        top_tax = max(p_tax.items(), key=lambda x: x[1])[0] if p_tax else "US_GAAP"
        period_standards[p] = top_tax
        tax_counts[top_tax] = tax_counts.get(top_tax, 0) + p_tax.get(top_tax, 0)

        # For currency: if multiple currencies exist, check if one is non-USD with equal or high frequency
        if p_curr:
            non_usd = [c for c in p_curr.keys() if c != "USD"]
            if non_usd:
                # If non-USD is present and has substantial coverage, it is the native functional currency
                best_non_usd = max(non_usd, key=lambda c: p_curr[c])
                if p_curr[best_non_usd] >= p_curr.get("USD", 0) * 0.8:
                    top_curr = best_non_usd
                else:
                    top_curr = max(p_curr.items(), key=lambda x: x[1])[0]
            else:
                top_curr = "USD"
            period_currencies[p] = top_curr
            curr_counts[top_curr] = curr_counts.get(top_curr, 0) + p_curr.get(top_curr, 0)

    # Determine latest and dominant standard & currency
    latest_period = recent_periods[0] if recent_periods else ""
    primary_standard = period_standards.get(latest_period) or "US_GAAP"
    primary_currency = period_currencies.get(latest_period) or "USD"

    # Identify convenience currencies reported alongside primary
    all_currencies_seen = {
        str(f.get("unit") or "").upper().strip()
        for f in valid_facts
        if is_monetary_currency_unit(str(f.get("unit") or ""))
    }
    convenience_currencies = [c for c in all_currencies_seen if c != primary_currency]

    # Detect accounting standard break
    standards_sequence = [period_standards[p] for p in recent_periods if p in period_standards]
    accounting_standard_break = len(set(standards_sequence)) > 1
    std_break_details = None
    if accounting_standard_break:
        std_break_details = {
            "latest_standard": primary_standard,
            "historical_standards": standards_sequence,
            "break_detected": True,
        }

    # Detect currency break
    currencies_sequence = [period_currencies[p] for p in recent_periods if p in period_currencies]
    currency_break = len(set(currencies_sequence)) > 1
    curr_break_details = None
    if currency_break:
        curr_break_details = {
            "latest_currency": primary_currency,
            "historical_currencies": currencies_sequence,
            "break_detected": True,
        }

    # Count filtered facts
    homogeneous_count = 0
    excluded_convenience_count = 0
    excluded_non_std_count = 0

    for f in valid_facts:
        tax = str(f.get("taxonomy") or "US_GAAP").upper()
        unit = str(f.get("unit") or "").upper().strip()

        if tax != primary_standard:
            excluded_non_std_count += 1
            continue
        if is_monetary_currency_unit(unit):
            if unit != primary_currency:
                excluded_convenience_count += 1
                continue
        homogeneous_count += 1

    return {
        "primary_standard": primary_standard,
        "primary_currency": primary_currency,
        "convenience_currencies": convenience_currencies,
        "accounting_standard_break": accounting_standard_break,
        "accounting_standard_break_details": std_break_details,
        "currency_break": currency_break,
        "currency_break_details": curr_break_details,
        "homogeneous_facts_count": homogeneous_count,
        "excluded_convenience_facts_count": excluded_convenience_count,
        "excluded_non_standard_facts_count": excluded_non_std_count,
    }


def _parse_iso_date(val: Any) -> Optional[date]:
    return _parse_iso_day(str(val or "")[:10].strip())


@lru_cache(maxsize=None)
def _parse_iso_day(s: str) -> Optional[date]:
    if len(s) != 10:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return None


def resolve_canonical_monetary_unit(
    facts_pool: List[Dict[str, Any]],
    data_cutoff: str = "",
    active_window_size: int = 8,
) -> Dict[str, Any]:
    """Deterministically resolves a single canonical monetary currency unit for a fact pool.

    Applies homogeneous standard/currency selection across ALL issuers (domestic and FPI)
    without ticker/CIK/unsupported-currency hardcoding:
    - For FPIs / IFRS filers (20-F, 40-F, 6-K, IFRS), delegates to
      resolve_homogeneous_standard_and_currency while still catching isolated unsupported
      or shadowed minority units.
    - For multiple units, selects the dominant supported reporting currency and excludes a
      minority unit ONLY when:
      1. SHADOWED_DUPLICATE_PERIOD: every observation in the minority unit matches an
         observation in the canonical supported currency for the same period (within +-5d), or
      2. ISOLATED_STALE_UNSUPPORTED_OUTLIER: the minority unit is NOT in
         SUPPORTED_REPORTING_CURRENCIES, has <= 2 observations, precedes an active continuous
         window of >= active_window_size distinct periods in the canonical supported currency,
         and no other supported currency appears after it.
    - Preserves genuine mixed-currency conflicts (e.g. non-overlapping USD + EUR quarters or
      actual FPI currency breaks) as unresolved so downstream status remains UNIT_CONFLICT.
    """
    norm_cutoff = data_cutoff[:10] if data_cutoff and len(data_cutoff) >= 10 else "9999-12-31"
    valid_facts: List[Dict[str, Any]] = []
    for f in facts_pool or []:
        if not isinstance(f, dict):
            continue
        filed = str(f.get("filed") or "")[:10]
        if filed and filed > norm_cutoff:
            continue
        valid_facts.append(f)

    if not valid_facts:
        return {
            "unit_conflict": False,
            "primary_currency": None,
            "primary_standard": None,
            "excluded_units": [],
            "exclusion_reasons": {},
            "filtered_facts": [],
        }

    def _norm_unit(fact: Dict[str, Any]) -> str:
        return str(fact.get("unit") or "").upper().strip()

    def _norm_tax(fact: Dict[str, Any]) -> str:
        raw_t = str(fact.get("taxonomy") or "US_GAAP").upper().strip()
        if "IFRS" in raw_t:
            return "IFRS"
        if "GAAP" in raw_t:
            return "US_GAAP"
        return raw_t or "US_GAAP"

    all_units = {_norm_unit(f) for f in valid_facts if _norm_unit(f)}
    all_taxonomies = {_norm_tax(f) for f in valid_facts}

    has_foreign_form_or_tax = any(
        str(f.get("form") or "").upper() in ("20-F", "20-F/A", "40-F", "40-F/A", "6-K", "6-K/A")
        or _norm_tax(f) == "IFRS"
        for f in valid_facts
    )

    working_facts = list(valid_facts)
    prim_std: Optional[str] = None
    prim_curr: Optional[str] = None
    excluded_units: Dict[str, str] = {}

    if has_foreign_form_or_tax and (len(all_units) > 1 or len(all_taxonomies) > 1):
        homo_res = resolve_homogeneous_standard_and_currency(valid_facts, data_cutoff=data_cutoff)
        if homo_res.get("currency_break"):
            return {
                "unit_conflict": True,
                "primary_currency": None,
                "primary_standard": None,
                "excluded_units": [],
                "exclusion_reasons": {},
                "filtered_facts": valid_facts,
            }
        prim_curr = homo_res["primary_currency"]
        prim_std = homo_res["primary_standard"]
        working_facts = [f for f in valid_facts if _norm_tax(f) == prim_std] or list(valid_facts)

    working_units = {_norm_unit(f) for f in working_facts if _norm_unit(f)}
    if len(working_units) <= 1:
        single_u = next(iter(working_units), None)
        return {
            "unit_conflict": False,
            "primary_currency": prim_curr or single_u,
            "primary_standard": prim_std,
            "excluded_units": [],
            "exclusion_reasons": {},
            "filtered_facts": working_facts,
        }

    supported_units = sorted(u for u in working_units if is_monetary_currency_unit(u))
    if not supported_units:
        return {
            "unit_conflict": True,
            "primary_currency": None,
            "primary_standard": prim_std,
            "excluded_units": [],
            "exclusion_reasons": {},
            "filtered_facts": working_facts,
        }

    if prim_curr and prim_curr in supported_units:
        canon_curr = prim_curr
    else:
        def _rank_supported(u: str) -> Tuple[int, int, str, int]:
            u_facts = [f for f in working_facts if _norm_unit(f) == u]
            distinct_ends = len({str(f.get("end") or "")[:10] for f in u_facts if f.get("end")})
            max_end = max((str(f.get("end") or "")[:10] for f in u_facts if f.get("end")), default="")
            return (distinct_ends, len(u_facts), max_end, 1 if u == "USD" else 0)

        canon_curr = max(supported_units, key=_rank_supported)

    canon_facts = [f for f in working_facts if _norm_unit(f) == canon_curr]
    canon_durations: List[Tuple[date, date]] = []
    canon_instants: Set[str] = set()
    canon_ends_sorted = sorted({str(f.get("end") or "")[:10] for f in canon_facts if f.get("end")})

    for cf in canon_facts:
        c_end_s = str(cf.get("end") or "")[:10]
        c_start_d = _parse_iso_date(cf.get("start"))
        c_end_d = _parse_iso_date(c_end_s)
        if c_start_d is not None and c_end_d is not None:
            canon_durations.append((c_start_d, c_end_d))
        elif c_end_s:
            canon_instants.add(c_end_s)

    for minority_u in sorted(working_units - {canon_curr}):
        if has_foreign_form_or_tax and is_monetary_currency_unit(minority_u):
            excluded_units[minority_u] = "CONVENIENCE_TRANSLATION"
            continue

        u_facts = [f for f in working_facts if _norm_unit(f) == minority_u]
        if not u_facts:
            continue

        # Rule 1: Shadowed duplicate period in canonical currency
        all_shadowed = True
        for uf in u_facts:
            u_end_s = str(uf.get("end") or "")[:10]
            u_start_d = _parse_iso_date(uf.get("start"))
            u_end_d = _parse_iso_date(u_end_s)
            if u_start_d is not None and u_end_d is not None:
                matched = any(
                    abs((ce - u_end_d).days) <= 5 and abs((cs - u_start_d).days) <= 5
                    for cs, ce in canon_durations
                )
            elif u_end_s:
                matched = u_end_s in canon_instants
            else:
                matched = False
            if not matched:
                all_shadowed = False
                break

        if all_shadowed:
            excluded_units[minority_u] = "SHADOWED_DUPLICATE_PERIOD"
            continue

        # Rule 2: Isolated stale unsupported unit outlier
        if not is_monetary_currency_unit(minority_u) and len(u_facts) <= 2:
            u_ends = [str(f.get("end") or "")[:10] for f in u_facts if f.get("end")]
            if u_ends:
                u_max_end = max(u_ends)
                trailing_canon_ends = [e for e in canon_ends_sorted if e > u_max_end]
                other_supported_after = any(
                    str(f.get("end") or "")[:10] > u_max_end
                    and is_monetary_currency_unit(_norm_unit(f))
                    and _norm_unit(f) != canon_curr
                    for f in working_facts
                )
                if len(trailing_canon_ends) >= active_window_size and not other_supported_after:
                    excluded_units[minority_u] = "ISOLATED_STALE_UNSUPPORTED_OUTLIER"

    filtered_facts = [f for f in working_facts if _norm_unit(f) not in excluded_units]
    remaining_units = {_norm_unit(f) for f in filtered_facts if _norm_unit(f)}
    unit_conflict = len(remaining_units) > 1

    return {
        "unit_conflict": unit_conflict,
        "primary_currency": None if unit_conflict else (next(iter(remaining_units), None) or canon_curr),
        "primary_standard": prim_std,
        "excluded_units": sorted(excluded_units.keys()),
        "exclusion_reasons": excluded_units,
        "filtered_facts": filtered_facts if not unit_conflict else working_facts,
    }


def filter_concept_to_canonical_unit(
    quarterly_facts: Optional[List[Dict[str, Any]]],
    annual_facts: Optional[List[Dict[str, Any]]],
    data_cutoff: str = "",
) -> Dict[str, Any]:
    """Filters paired quarterly and annual facts for one concept to a single canonical unit."""
    norm_cutoff = data_cutoff[:10] if data_cutoff and len(data_cutoff) >= 10 else "9999-12-31"
    q_pit = [
        f for f in (quarterly_facts or [])
        if isinstance(f, dict) and not (f.get("filed") and str(f.get("filed"))[:10] > norm_cutoff)
    ]
    a_pit = [
        f for f in (annual_facts or [])
        if isinstance(f, dict) and not (f.get("filed") and str(f.get("filed"))[:10] > norm_cutoff)
    ]

    q_tagged = [(i, f) for i, f in enumerate(q_pit)]
    a_tagged = [(i, f) for i, f in enumerate(a_pit)]
    pool = [dict(f, _src_bucket="A", _src_idx=i) for i, f in a_tagged] + [
        dict(f, _src_bucket="Q", _src_idx=i) for i, f in q_tagged
    ]

    res = resolve_canonical_monetary_unit(pool, data_cutoff=data_cutoff)
    if res["unit_conflict"]:
        return {
            "unit_conflict": True,
            "primary_currency": None,
            "primary_standard": res["primary_standard"],
            "excluded_units": res["excluded_units"],
            "exclusion_reasons": res["exclusion_reasons"],
            "filtered_quarterly": q_pit,
            "filtered_annual": a_pit,
        }

    keep_a_idx = {f["_src_idx"] for f in res["filtered_facts"] if f.get("_src_bucket") == "A"}
    keep_q_idx = {f["_src_idx"] for f in res["filtered_facts"] if f.get("_src_bucket") == "Q"}

    return {
        "unit_conflict": False,
        "primary_currency": res["primary_currency"],
        "primary_standard": res["primary_standard"],
        "excluded_units": res["excluded_units"],
        "exclusion_reasons": res["exclusion_reasons"],
        "filtered_quarterly": [f for i, f in q_tagged if i in keep_q_idx],
        "filtered_annual": [f for i, f in a_tagged if i in keep_a_idx],
    }



def classify_6k_filing_facts(
    facts: List[Dict[str, Any]],
    data_cutoff: str = "",
    primary_currency: Optional[str] = None,
    primary_taxonomy: Optional[str] = None,
) -> Dict[str, Any]:
    """Classifies 6-K / 6-K/A observations by content, periodicity, and duration.

    Categories:
    - 6K_QUARTERLY_FINANCIAL_STATEMENTS (~80..105d discrete)
    - 6K_SEMIANNUAL_FINANCIAL_STATEMENTS (~170..195d H1/6M)
    - 6K_CUMULATIVE_YTD_UNRESOLVED (~260..285d 9M where prior is unresolvable)
    - 6K_ANNUAL_FINANCIAL_STATEMENTS (~350..380d FY)
    - 6K_EARNINGS_RELEASE_OR_PARTIAL_METRICS (isolated partial metrics)
    - 6K_INFORMATIONAL_EVENT_NON_FINANCIAL (empty or zero-XBRL financial facts)
    """
    norm_cutoff = data_cutoff[:10] if data_cutoff and len(data_cutoff) >= 10 else "9999-12-31"

    valid_6k = []
    for f in (facts or []):
        if not isinstance(f, dict):
            continue
        form = str(f.get("form") or "").upper().strip()
        if not form.startswith("6-K"):
            continue
        filed = str(f.get("filed") or "")[:10]
        if filed and filed > norm_cutoff:
            continue
        if primary_taxonomy:
            tax = str(f.get("taxonomy") or "").upper().strip()
            if tax and tax != primary_taxonomy.upper().strip():
                continue
        if primary_currency:
            unit = str(f.get("unit") or "").upper().strip()
            if is_monetary_currency_unit(unit) and unit != primary_currency.upper().strip():
                continue
        valid_6k.append(f)

    if not valid_6k:
        return {
            "classification": "6K_INFORMATIONAL_EVENT_NON_FINANCIAL",
            "discrete_quarters_count": 0,
            "semiannual_periods_count": 0,
            "annual_periods_count": 0,
            "cumulative_ytd_count": 0,
            "total_facts_count": 0,
            "dominant_periodicity": "NONE",
        }

    durations: List[int] = []
    distinct_concepts = set()

    for f in valid_6k:
        start_d = str(f.get("start") or "")[:10]
        end_d = str(f.get("end") or "")[:10]
        concept = str(f.get("concept") or f.get("source_tag") or "")
        if concept:
            distinct_concepts.add(concept.lower())
        if start_d and end_d and start_d != end_d:
            try:
                days = (datetime.strptime(end_d, "%Y-%m-%d") - datetime.strptime(start_d, "%Y-%m-%d")).days
                if days > 0:
                    durations.append(days)
            except Exception:
                pass

    if not durations:
        # Only instant / balance sheet observations without duration flows
        if len(distinct_concepts) >= 3:
            return {
                "classification": "6K_QUARTERLY_FINANCIAL_STATEMENTS",
                "discrete_quarters_count": 0,
                "semiannual_periods_count": 0,
                "annual_periods_count": 0,
                "cumulative_ytd_count": 0,
                "total_facts_count": len(valid_6k),
                "dominant_periodicity": "INSTANT_POINT_IN_TIME",
            }
        else:
            return {
                "classification": "6K_EARNINGS_RELEASE_OR_PARTIAL_METRICS",
                "discrete_quarters_count": 0,
                "semiannual_periods_count": 0,
                "annual_periods_count": 0,
                "cumulative_ytd_count": 0,
                "total_facts_count": len(valid_6k),
                "dominant_periodicity": "PARTIAL",
            }

    q_count = sum(1 for d in durations if 80 <= d <= 105)
    h1_count = sum(1 for d in durations if 170 <= d <= 195)
    nine_m_count = sum(1 for d in durations if 260 <= d <= 285)
    fy_count = sum(1 for d in durations if 350 <= d <= 380)

    # Classify based on content richness and dominant duration distribution
    if len(distinct_concepts) < 3:
        classification = "6K_EARNINGS_RELEASE_OR_PARTIAL_METRICS"
        dominant = "PARTIAL"
    elif q_count > 0 and (q_count >= 10 or (q_count / max(1, q_count + h1_count)) >= 0.10):
        classification = "6K_QUARTERLY_FINANCIAL_STATEMENTS"
        dominant = "QUARTERLY"
    elif h1_count > 0:
        classification = "6K_SEMIANNUAL_FINANCIAL_STATEMENTS"
        dominant = "SEMIANNUAL"
    elif fy_count > 0:
        classification = "6K_ANNUAL_FINANCIAL_STATEMENTS"
        dominant = "ANNUAL"
    elif nine_m_count > 0:
        classification = "6K_CUMULATIVE_YTD_UNRESOLVED"
        dominant = "CUMULATIVE_9M"
    else:
        classification = "6K_QUARTERLY_FINANCIAL_STATEMENTS"
        dominant = "INTERIM_MIXED"

    return {
        "classification": classification,
        "discrete_quarters_count": q_count,
        "semiannual_periods_count": h1_count,
        "annual_periods_count": fy_count,
        "cumulative_ytd_count": nine_m_count,
        "total_facts_count": len(valid_6k),
        "dominant_periodicity": dominant,
    }


def derive_foreign_interim_and_ttm_series(
    interim_facts: List[Dict[str, Any]],
    annual_facts: List[Dict[str, Any]],
    data_cutoff: str = "",
    primary_currency: Optional[str] = None,
    primary_taxonomy: Optional[str] = None,
) -> Dict[str, Any]:
    """Derives interim flow series (discrete quarters or semiannual) and point-in-time TTM flow.

    Supports:
    1. Discrete quarters directly reported (~80..105d).
    2. Discrete quarters derived from cumulative YTD:
       - Q2 = 6M - Q1
       - Q3 = 9M - 6M
       - Q4 = FY - 9M
    3. Semiannual derived TTM:
       - H2 = FY - H1
       - TTM = H1_t + H2_{t-1}
    4. Annual fallback when no comparable interim exists.
    """
    norm_cutoff = data_cutoff[:10] if data_cutoff and len(data_cutoff) >= 10 else "9999-12-31"

    def _filter_facts(facts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        res = []
        for f in (facts or []):
            if not isinstance(f, dict):
                continue
            filed = str(f.get("filed") or "")[:10]
            if filed and filed > norm_cutoff:
                continue
            if primary_taxonomy:
                tax = str(f.get("taxonomy") or "").upper().strip()
                if tax and tax != primary_taxonomy.upper().strip():
                    continue
            if primary_currency:
                unit = str(f.get("unit") or "").upper().strip()
                if is_monetary_currency_unit(unit) and unit != primary_currency.upper().strip():
                    continue
            res.append(f)
        return res

    clean_interim = _filter_facts(interim_facts)
    clean_annual = _filter_facts(annual_facts)

    # 1. Resolve latest annual value first
    latest_annual_val: Optional[float] = None
    latest_annual_status = "INSUFFICIENT_DATA"

    if clean_annual:
        valid_annual = []
        for f in clean_annual:
            val = f.get("val")
            if val is None:
                continue
            start_d = str(f.get("start") or "")[:10]
            end_d = str(f.get("end") or "")[:10]
            if start_d and end_d:
                try:
                    d_days = (datetime.strptime(end_d, "%Y-%m-%d") - datetime.strptime(start_d, "%Y-%m-%d")).days
                    if 330 <= d_days <= 400:
                        valid_annual.append(f)
                except Exception:
                    pass
            else:
                form = str(f.get("form") or "").upper()
                if form in {"10-K", "20-F", "40-F"}:
                    valid_annual.append(f)

        if valid_annual:
            valid_annual.sort(key=lambda x: (str(x.get("end") or ""), str(x.get("filed") or "")), reverse=True)
            top_a = valid_annual[0]
            latest_annual_val = float(top_a["val"])
            latest_annual_status = "VALID_DERIVED" if (top_a.get("derived") or top_a.get("inferred")) else "VALID_REPORTED"

    # 2. Check for discrete quarters (~80..105d)
    periods_by_span: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for f in clean_interim:
        st = str(f.get("start") or "")[:10]
        en = str(f.get("end") or "")[:10]
        if not st or not en or st == en or f.get("val") is None:
            continue
        try:
            d_days = (datetime.strptime(en, "%Y-%m-%d") - datetime.strptime(st, "%Y-%m-%d")).days
            key = (st, en)
            cand = {
                "start": st,
                "end": en,
                "days": d_days,
                "val": float(f["val"]),
                "filed": str(f.get("filed") or "")[:10],
                "form": str(f.get("form") or ""),
                "unit": f.get("unit"),
                "taxonomy": f.get("taxonomy"),
                "derivation_status": "DIRECTLY_REPORTED",
            }
            if key not in periods_by_span:
                periods_by_span[key] = cand
            else:
                # Prefer later filed or amendment
                if cand["filed"] > periods_by_span[key]["filed"]:
                    periods_by_span[key] = cand
        except Exception:
            continue

    discrete_quarters = [
        p for p in periods_by_span.values()
        if 80 <= p["days"] <= 105
    ]

    # Attempt Q derivation from YTD periods if missing
    ytd_6m = [p for p in periods_by_span.values() if 170 <= p["days"] <= 195]
    ytd_9m = [p for p in periods_by_span.values() if 260 <= p["days"] <= 285]

    for h1 in ytd_6m:
        # Check if Q1 exists
        q1_matches = [
            q for q in discrete_quarters
            if q["start"] == h1["start"] and abs((datetime.strptime(q["end"], "%Y-%m-%d") - datetime.strptime(h1["start"], "%Y-%m-%d")).days - 90) <= 15
        ]
        if q1_matches:
            q1 = q1_matches[0]
            # Derive Q2 = 6M - Q1
            q2_start = q1["end"]
            q2_end = h1["end"]
            q2_key = (q2_start, q2_end)
            if q2_key not in periods_by_span:
                q2_days = (datetime.strptime(q2_end, "%Y-%m-%d") - datetime.strptime(q2_start, "%Y-%m-%d")).days
                if 80 <= q2_days <= 105:
                    q2_cand = {
                        "start": q2_start,
                        "end": q2_end,
                        "days": q2_days,
                        "val": h1["val"] - q1["val"],
                        "filed": h1["filed"],
                        "form": h1["form"],
                        "unit": h1["unit"],
                        "taxonomy": h1["taxonomy"],
                        "derivation_status": "DERIVED_DISCRETE_FROM_YTD",
                    }
                    discrete_quarters.append(q2_cand)

    discrete_quarters.sort(key=lambda x: x["end"], reverse=True)

    # Deduplicate overlapping quarters
    final_quarters: List[Dict[str, Any]] = []
    for q in discrete_quarters:
        overlap = False
        for fq in final_quarters:
            try:
                diff = abs((datetime.strptime(q["end"], "%Y-%m-%d") - datetime.strptime(fq["end"], "%Y-%m-%d")).days)
                if diff < 45:
                    overlap = True
                    break
            except Exception:
                pass
        if not overlap:
            final_quarters.append(q)

    if len(final_quarters) >= 4:
        top4 = final_quarters[:4]
        sum_days = sum(q["days"] for q in top4)
        if 330 <= sum_days <= 390:
            ttm_val = sum(q["val"] for q in top4)
            is_derived = any(q.get("derivation_status") != "DIRECTLY_REPORTED" for q in top4)
            return {
                "ttm_value": float(ttm_val),
                "ttm_status": "VALID_DERIVED" if is_derived else "VALID_REPORTED",
                "cadence_type": "QUARTERLY_DERIVED" if is_derived else "QUARTERLY_DISCRETE",
                "latest_annual_value": latest_annual_val,
                "latest_annual_status": latest_annual_status,
                "derived_periods": top4,
                "derivation_details": {
                    "method": "FOUR_QUARTERS_SUM",
                    "quarters_count": len(top4),
                    "sum_days": sum_days,
                },
            }

    # 3. Check for semiannual cadence (H1_t + H2_{t-1} where H2_{t-1} = FY_{t-1} - H1_{t-1})
    if ytd_6m and clean_annual:
        ytd_6m.sort(key=lambda x: x["end"], reverse=True)
        h1_curr = ytd_6m[0]  # Latest H1
        curr_h1_end = datetime.strptime(h1_curr["end"], "%Y-%m-%d")

        # Find prior FY that ends right before curr_h1 or within ~1 year
        prior_fy_candidates = []
        for a in clean_annual:
            a_st = str(a.get("start") or "")[:10]
            a_en = str(a.get("end") or "")[:10]
            if not a_st or not a_en or a.get("val") is None:
                continue
            try:
                a_en_dt = datetime.strptime(a_en, "%Y-%m-%d")
                a_st_dt = datetime.strptime(a_st, "%Y-%m-%d")
                d_days = (a_en_dt - a_st_dt).days
                if 330 <= d_days <= 400:
                    gap_to_curr_h1 = (curr_h1_end - a_en_dt).days
                    if 150 <= gap_to_curr_h1 <= 220:
                        prior_fy_candidates.append((gap_to_curr_h1, a))
            except Exception:
                continue

        if prior_fy_candidates:
            prior_fy_candidates.sort(key=lambda x: x[0])
            prior_fy = prior_fy_candidates[0][1]
            prior_fy_val = float(prior_fy["val"])
            prior_fy_st = str(prior_fy["start"])[:10]
            prior_fy_en = str(prior_fy["end"])[:10]

            # Find matching prior H1 with same start date as prior_fy
            matching_prior_h1 = []
            for h1_cand in ytd_6m[1:]:
                if h1_cand["start"] == prior_fy_st:
                    matching_prior_h1.append(h1_cand)

            if matching_prior_h1:
                prior_h1 = matching_prior_h1[0]
                # Check taxonomy and currency match
                tax_match = (
                    h1_curr.get("taxonomy") == prior_fy.get("taxonomy") == prior_h1.get("taxonomy")
                )
                unit_match = (
                    str(h1_curr.get("unit") or "").upper()
                    == str(prior_fy.get("unit") or "").upper()
                    == str(prior_h1.get("unit") or "").upper()
                )

                if tax_match and unit_match:
                    h2_prior_val = prior_fy_val - prior_h1["val"]
                    ttm_semiannual = h1_curr["val"] + h2_prior_val
                    derived_periods = [
                        h1_curr,
                        {
                            "start": prior_h1["end"],
                            "end": prior_fy_en,
                            "days": (datetime.strptime(prior_fy_en, "%Y-%m-%d") - datetime.strptime(prior_h1["end"], "%Y-%m-%d")).days,
                            "val": h2_prior_val,
                            "filed": prior_fy.get("filed", ""),
                            "form": prior_fy.get("form", ""),
                            "unit": prior_fy.get("unit"),
                            "taxonomy": prior_fy.get("taxonomy"),
                            "derivation_status": "DERIVED_H2_FROM_FY_MINUS_H1",
                        },
                    ]
                    return {
                        "ttm_value": float(ttm_semiannual),
                        "ttm_status": "VALID_DERIVED",
                        "cadence_type": "SEMIANNUAL_DERIVED",
                        "latest_annual_value": latest_annual_val,
                        "latest_annual_status": latest_annual_status,
                        "derived_periods": derived_periods,
                        "derivation_details": {
                            "method": "SEMIANNUAL_H1_PLUS_PRIOR_H2",
                            "h1_current_val": h1_curr["val"],
                            "h2_prior_derived_val": h2_prior_val,
                            "prior_fy_val": prior_fy_val,
                            "prior_h1_val": prior_h1["val"],
                        },
                    }

    # 4. Fallback to latest annual if interim is insufficient
    return {
        "ttm_value": None,
        "ttm_status": "ANNUAL_FALLBACK_AVAILABLE" if latest_annual_val is not None else "INSUFFICIENT_DATA",
        "cadence_type": "ANNUAL_ONLY",
        "latest_annual_value": latest_annual_val,
        "latest_annual_status": latest_annual_status,
        "derived_periods": [],
        "derivation_details": {
            "method": "ANNUAL_FALLBACK",
            "reason": "Insufficient quarterly or semiannual interim coverage",
        },
    }
