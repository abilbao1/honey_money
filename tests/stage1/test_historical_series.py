import pytest
import copy
from src.stage1.historical.models import (
    HistoricalObservation, DiscardReason, PeriodQuality, DerivationStatus,
    ObservationConfidence, HistoricalFinancialSeriesContract,
    MetricAvailabilityState, FiscalYearData
)
from src.stage1.historical.concept_catalog import CATALOG, get_concept
from src.stage1.historical.extractor import HistoricalSeriesExtractor
from src.stage1.historical.derivations import derive_annual_metrics
from src.stage1.historical.fcff_auditor import audit_cash_flow_components
from src.stage1.historical.exporter import HistoricalSeriesExporter, compute_content_hash, verify_contract_hash
from src.stage1.historical.period_analyzer import classify_period_quality

def build_mock_facts(items):
    us_gaap = {}
    dei = {}
    for tag, val, form, filed, start, end, unit, fp in items:
        target = dei if tag.startswith("Entity") else us_gaap
        target.setdefault(tag, {}).setdefault("units", {}).setdefault(unit, []).append({
            "val": val,
            "form": form,
            "filed": filed,
            "start": start,
            "end": end,
            "fp": fp,
            "fy": int(end[:4]) if end else 2023,
            "accn": f"accn_{filed}_{tag}"
        })
    return {"facts": {"us-gaap": us_gaap, "dei": dei}}

# 1. Cutoff temporal
def test_temporal_cutoff_excludes_future_filings():
    items = [
        ("RevenueFromContractWithCustomerExcludingAssessedTax", 1000, "10-K", "2024-03-15", "2023-01-01", "2023-12-31", "USD", "FY"),
    ]
    raw = build_mock_facts(items)
    extractor = HistoricalSeriesExtractor(data_cutoff="2024-03-01")
    obs, audit, _ = extractor.extract("TST", "0000001", raw)
    assert 2023 not in obs
    assert any(d["reason"] == DiscardReason.POST_CUTOFF.value for d in audit.discarded_observations)

# 2. 10-K frente a 10-K/A
def test_10k_vs_10ka_resolution():
    items = [
        ("RevenueFromContractWithCustomerExcludingAssessedTax", 1000, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY"),
        ("RevenueFromContractWithCustomerExcludingAssessedTax", 1100, "10-K/A", "2023-08-15", "2022-01-01", "2022-12-31", "USD", "FY")
    ]
    raw = build_mock_facts(items)
    extractor = HistoricalSeriesExtractor(data_cutoff="2023-12-31")
    obs, audit, _ = extractor.extract("TST", "0000001", raw)
    assert obs[2022]["revenue"].value == 1100
    assert "10-K/A" in obs[2022]["revenue"].form
    assert obs[2022]["revenue"].selection_reason == "AMENDED_BY_10K_A"
    assert len(audit.restatements_detected) == 1
    assert audit.restatements_detected[0]["amended_value"] == 1100

# 3. Restatement parcial
def test_partial_restatement_preserves_original_facts():
    items = [
        ("RevenueFromContractWithCustomerExcludingAssessedTax", 1000, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY"),
        ("OperatingIncomeLoss", 200, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY"),
        ("OperatingIncomeLoss", 180, "10-K/A", "2023-08-15", "2022-01-01", "2022-12-31", "USD", "FY")
    ]
    raw = build_mock_facts(items)
    extractor = HistoricalSeriesExtractor(data_cutoff="2023-12-31")
    obs, _, _ = extractor.extract("TST", "0000001", raw)
    assert obs[2022]["revenue"].value == 1000
    assert obs[2022]["revenue"].form == "10-K"
    assert obs[2022]["operating_income"].value == 180
    assert obs[2022]["operating_income"].form == "10-K/A"

# 4. Múltiples tags para un concepto
def test_multiple_tags_priority_resolution():
    items = [
        ("Revenues", 5000, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY"),
        ("RevenueFromContractWithCustomerExcludingAssessedTax", 5000, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY")
    ]
    raw = build_mock_facts(items)
    extractor = HistoricalSeriesExtractor(data_cutoff="2023-12-31")
    obs, audit, _ = extractor.extract("TST", "0000001", raw)
    assert obs[2022]["revenue"].source_tag == "RevenueFromContractWithCustomerExcludingAssessedTax"
    assert any(d["reason"] == DiscardReason.DUPLICATE_LOWER_PRIORITY.value for d in audit.discarded_observations)

# 5. Tags custom ambiguos
def test_ambiguous_custom_tags_rejected():
    items = [
        ("InterestIncomeExpenseNet", 50, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY")
    ]
    raw = build_mock_facts(items)
    extractor = HistoricalSeriesExtractor(data_cutoff="2023-12-31")
    _, audit, _ = extractor.extract("TST", "0000001", raw)
    assert any(c["classification"] == "AMBIGUOUS" for c in audit.custom_or_ambiguous_tags_seen)

# 6. Diferentes unidades
def test_unit_validation_and_rejection():
    items = [
        ("RevenueFromContractWithCustomerExcludingAssessedTax", 1000, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "shares", "FY")
    ]
    raw = build_mock_facts(items)
    extractor = HistoricalSeriesExtractor(data_cutoff="2023-12-31")
    obs, audit, _ = extractor.extract("TST", "0000001", raw)
    assert 2022 not in obs
    assert any(d["reason"] == DiscardReason.WRONG_UNIT.value for d in audit.discarded_observations)

# 7. Periodos de 52 y 53 semanas
def test_fifty_two_and_fifty_three_week_years():
    quality_52, comp_52 = classify_period_quality(364, "10-K", "FY", entity_uses_53_weeks=True)
    quality_53, comp_53 = classify_period_quality(371, "10-K", "FY", entity_uses_53_weeks=True)
    assert quality_52 == PeriodQuality.NORMAL_FISCAL_YEAR
    assert comp_52 is True
    assert quality_53 == PeriodQuality.FIFTY_THREE_WEEK_YEAR
    assert comp_53 is True

# 8. Cambio de ejercicio fiscal
def test_fiscal_year_change_transition_periods():
    quality, comp = classify_period_quality(181, "10-KT", "FY")
    assert quality == PeriodQuality.SHORT_TRANSITION_PERIOD
    assert comp is False

# 9. Duplicados
def test_duplicate_facts_handling():
    items = [
        ("GrossProfit", 500, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY"),
        ("GrossProfit", 500, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY")
    ]
    raw = build_mock_facts(items)
    extractor = HistoricalSeriesExtractor(data_cutoff="2023-12-31")
    obs, audit, _ = extractor.extract("TST", "0000001", raw)
    assert obs[2022]["gross_profit"].value == 500
    assert len(audit.discarded_observations) >= 1

# 10. Valores nulos
def test_null_value_handling():
    items = [
        ("GrossProfit", None, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY")
    ]
    raw = build_mock_facts(items)
    extractor = HistoricalSeriesExtractor(data_cutoff="2023-12-31")
    obs, _, _ = extractor.extract("TST", "0000001", raw)
    assert obs[2022]["gross_profit"].value is None
    assert obs[2022]["gross_profit"].availability_state == MetricAvailabilityState.NOT_REPORTED.value

# 11. CapEx con distinto convenio de signo
def test_capex_sign_convention_abs():
    obs_pos = {
        2022: {
            "operating_cash_flow": HistoricalObservation("operating_cash_flow", 1000, "USD", None, "us-gaap", "cfo", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc1"),
            "capex": HistoricalObservation("capex", 300, "USD", None, "us-gaap", "capex", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc2")
        }
    }
    obs_neg = {
        2022: {
            "operating_cash_flow": HistoricalObservation("operating_cash_flow", 1000, "USD", None, "us-gaap", "cfo", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc1"),
            "capex": HistoricalObservation("capex", -300, "USD", None, "us-gaap", "capex", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc2")
        }
    }
    der_pos = derive_annual_metrics(obs_pos)
    der_neg = derive_annual_metrics(obs_neg)
    assert der_pos[2022]["observed_levered_fcf"].value == 700
    assert der_neg[2022]["observed_levered_fcf"].value == 700

# 12. CFO y CapEx de periodos incompatibles
def test_cfo_and_capex_period_matching():
    obs = {
        2022: {
            "operating_cash_flow": HistoricalObservation("operating_cash_flow", 1000, "USD", None, "us-gaap", "cfo", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc1"),
            "capex": HistoricalObservation("capex", 300, "USD", None, "us-gaap", "capex", 2022, "FY", "2022-01-01", "2022-09-30", 272, "2023-02-15", "10-K", "acc2")
        }
    }
    der = derive_annual_metrics(obs)
    res = der[2022]["observed_levered_fcf"]
    assert res.status == DerivationStatus.INVALID_INPUT.value
    assert res.value is None

# 13. Acciones medias frente a acciones al cierre
def test_weighted_average_vs_period_end_shares():
    items = [
        ("WeightedAverageNumberOfDilutedSharesOutstanding", 5000, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "shares", "FY"),
        ("CommonStockSharesOutstanding", 5200, "10-K", "2023-02-15", None, "2022-12-31", "shares", "FY")
    ]
    raw = build_mock_facts(items)
    extractor = HistoricalSeriesExtractor(data_cutoff="2023-12-31")
    obs, _, _ = extractor.extract("TST", "0000001", raw)
    assert obs[2022]["diluted_weighted_average_shares"].value == 5000
    assert obs[2022]["shares_outstanding_period_end"].value == 5200
    assert obs[2022]["diluted_weighted_average_shares"].metric_id != obs[2022]["shares_outstanding_period_end"].metric_id

# 14. Métrica derivada con linaje completo
def test_derived_metric_complete_lineage():
    obs = {
        2022: {
            "revenue": HistoricalObservation("revenue", 1000, "USD", None, "us-gaap", "rev", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc_rev"),
            "operating_income": HistoricalObservation("operating_income", 250, "USD", None, "us-gaap", "op", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc_op")
        }
    }
    der = derive_annual_metrics(obs)
    res = der[2022]["operating_margin"]
    assert res.formula_id == "FORMULA_OPERATING_MARGIN"
    assert res.formula_version == "1.0.0"
    assert "revenue_2022_acc_rev" in res.component_observation_ids
    assert "operating_income_2022_acc_op" in res.component_observation_ids
    assert res.status == DerivationStatus.CALCULATED.value

# 15. Artifact content hash reproducible
def test_reproducible_artifact_content_hash():
    data1 = {"ticker": "TST", "fiscal_year": 2022, "val": 100.5, "artifact_content_hash": "dummy1"}
    data2 = {"fiscal_year": 2022, "val": 100.5, "ticker": "TST", "artifact_content_hash": "dummy2"}
    h1 = compute_content_hash(data1)
    h2 = compute_content_hash(data2)
    assert h1 == h2
    assert len(h1) == 64

# 16. Filing posterior al cutoff excluido
def test_post_cutoff_filing_strictly_excluded():
    items = [
        ("RevenueFromContractWithCustomerExcludingAssessedTax", 1000, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY"),
        ("RevenueFromContractWithCustomerExcludingAssessedTax", 950, "10-K/A", "2024-05-10", "2022-01-01", "2022-12-31", "USD", "FY")
    ]
    raw = build_mock_facts(items)
    extractor = HistoricalSeriesExtractor(data_cutoff="2023-12-31")
    obs, audit, _ = extractor.extract("TST", "0000001", raw)
    assert obs[2022]["revenue"].value == 1000
    assert any(d["reason"] == DiscardReason.POST_CUTOFF.value and d["observation"]["filed_date"] == "2024-05-10" for d in audit.discarded_observations)

# 17. Un año parcial no tratado como FY completo
def test_partial_year_not_annualized():
    quality, comp = classify_period_quality(91, "10-K", "FY")
    assert quality == PeriodQuality.PARTIAL_PERIOD
    assert comp is False

# 18. Ausencia de interest paid no sustituida por interest expense
def test_interest_paid_not_substituted_by_interest_expense():
    obs = {
        "operating_cash_flow": HistoricalObservation("operating_cash_flow", 1000, "USD", None, "us-gaap", "cfo", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc1"),
        "capex": HistoricalObservation("capex", 300, "USD", None, "us-gaap", "capex", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc2"),
        "interest_expense": HistoricalObservation("interest_expense", 80, "USD", None, "us-gaap", "InterestExpense", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc3")
    }
    audit_res = audit_cash_flow_components(2022, obs)
    assert audit_res.components["interest_paid"]["status"] == MetricAvailabilityState.NOT_REPORTED.value
    assert audit_res.components["interest_expense"]["status"] == MetricAvailabilityState.REPORTED_VALUE.value
    assert audit_res.components["interest_expense"]["source_tag"] == "InterestExpense"

# 19. Ausencia de cash taxes no sustituida silenciosamente por tax expense
def test_cash_taxes_not_substituted_by_tax_expense():
    obs = {
        "operating_cash_flow": HistoricalObservation("operating_cash_flow", 1000, "USD", None, "us-gaap", "cfo", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc1"),
        "capex": HistoricalObservation("capex", 300, "USD", None, "us-gaap", "capex", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc2"),
        "income_tax_expense": HistoricalObservation("income_tax_expense", 50, "USD", None, "us-gaap", "tax_exp", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc3")
    }
    audit_res = audit_cash_flow_components(2022, obs)
    assert audit_res.components["cash_taxes_paid"]["status"] == MetricAvailabilityState.NOT_REPORTED.value
    assert audit_res.components["income_tax_expense"]["value"] == 50

# 20. CFO - CapEx etiquetado como observed_levered_fcf con label LEVERED_CASH_FLOW_PROXY
def test_observed_levered_fcf_labeling():
    obs = {
        2022: {
            "operating_cash_flow": HistoricalObservation("operating_cash_flow", 1000, "USD", None, "us-gaap", "cfo", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc1"),
            "capex": HistoricalObservation("capex", 300, "USD", None, "us-gaap", "capex", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc2")
        }
    }
    der = derive_annual_metrics(obs)
    res = der[2022]["observed_levered_fcf"]
    assert res.metric_id == "observed_levered_fcf"
    assert res.label == "LEVERED_CASH_FLOW_PROXY"
    assert "fcff" not in der[2022]

# ==============================================================================
# 14 TESTS ADICIONALES REQUERIDOS EN EL CIERRE DEL SUBSISTEMA
# ==============================================================================

# Test Adicional 1: D&A combinada no se suma de nuevo con depreciación y amortización separadas
def test_da_combined_not_double_counted_with_split_components():
    items = [
        ("DepreciationDepletionAndAmortization", 500, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY"),
        ("Depreciation", 350, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY"),
        ("AmortizationOfIntangibleAssets", 150, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY")
    ]
    raw = build_mock_facts(items)
    extractor = HistoricalSeriesExtractor(data_cutoff="2023-12-31")
    obs, _, _ = extractor.extract("TST", "0000001", raw)
    da_metric = obs[2022]["depreciation_amortization"]
    assert da_metric.value == 500
    assert da_metric.selection_reason == "COMBINED_CONCEPT_REPORTED"
    assert da_metric.source_tag == "DepreciationDepletionAndAmortization"

# Test Adicional 2: D&A se compone desde sus partes cuando falta el tag combinado
def test_da_composed_from_parts_when_combined_missing():
    items = [
        ("Depreciation", 350, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY"),
        ("AmortizationOfIntangibleAssets", 150, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY")
    ]
    raw = build_mock_facts(items)
    extractor = HistoricalSeriesExtractor(data_cutoff="2023-12-31")
    obs, _, _ = extractor.extract("TST", "0000001", raw)
    da_metric = obs[2022]["depreciation_amortization"]
    assert da_metric.value == 500
    assert da_metric.selection_reason == "COMPOSED_FROM_COMPONENTS"
    assert len(da_metric.component_observation_ids) == 2

# Test Adicional 3: Cash que incluye inversiones no vuelve a sumar short-term investments
def test_cash_including_investments_does_not_double_count_st_investments():
    # Tag CashCashEquivalentsAndShortTermInvestments declares cash_scope="CASH_AND_SHORT_TERM_INVESTMENTS"
    obs = {
        2022: {
            "cash_and_equivalents": HistoricalObservation("cash_and_equivalents", 1000, "USD", None, "us-gaap", "CashCashEquivalentsAndShortTermInvestments", 2022, "FY", None, "2022-12-31", 365, "2023-02-15", "10-K", "acc_c", cash_scope="CASH_AND_SHORT_TERM_INVESTMENTS"),
            "short_term_investments": HistoricalObservation("short_term_investments", 400, "USD", None, "us-gaap", "ShortTermInvestments", 2022, "FY", None, "2022-12-31", 365, "2023-02-15", "10-K", "acc_inv"),
            "short_term_debt": HistoricalObservation("short_term_debt", 200, "USD", None, "us-gaap", "ShortTermBorrowings", 2022, "FY", None, "2022-12-31", 365, "2023-02-15", "10-K", "acc_sd"),
            "long_term_debt": HistoricalObservation("long_term_debt", 800, "USD", None, "us-gaap", "LongTermDebtNoncurrent", 2022, "FY", None, "2022-12-31", 365, "2023-02-15", "10-K", "acc_ld", debt_scope="EXCLUDES_CURRENT_EXCLUDES_LEASES"),
            "total_assets": HistoricalObservation("total_assets", 5000, "USD", None, "us-gaap", "Assets", 2022, "FY", None, "2022-12-31", 365, "2023-02-15", "10-K", "acc_a"),
            "current_liabilities": HistoricalObservation("current_liabilities", 600, "USD", None, "us-gaap", "LiabilitiesCurrent", 2022, "FY", None, "2022-12-31", 365, "2023-02-15", "10-K", "acc_cl")
        }
    }
    der = derive_annual_metrics(obs)
    # Total Debt = 200 + 800 = 1000
    assert der[2022]["total_debt"].value == 1000
    # Net Debt = Total Debt - CashTotal. Since cash already includes ST investments (1000), Net Debt = 1000 - 1000 = 0.
    # If ST investments was erroneously added again, cash total would be 1400 and Net Debt -400.
    assert der[2022]["net_debt"].value == 0
    # Invested Capital = 5000 - 1000 - (600 - 200) = 5000 - 1000 - 400 = 3600
    assert der[2022]["invested_capital"].value == 3600

# Test Adicional 4: Total debt no duplica deuda corriente
def test_total_debt_does_not_duplicate_current_debt():
    # Tag 'Debt' has debt_scope="TOTAL_DEBT_INCLUDES_CURRENT"
    obs = {
        2022: {
            "short_term_debt": HistoricalObservation("short_term_debt", 300, "USD", None, "us-gaap", "ShortTermBorrowings", 2022, "FY", None, "2022-12-31", 365, "2023-02-15", "10-K", "acc_sd", debt_scope="SHORT_TERM_BORROWINGS"),
            "long_term_debt": HistoricalObservation("long_term_debt", 1200, "USD", None, "us-gaap", "Debt", 2022, "FY", None, "2022-12-31", 365, "2023-02-15", "10-K", "acc_ld", debt_scope="TOTAL_DEBT_INCLUDES_CURRENT")
        }
    }
    der = derive_annual_metrics(obs)
    # total_debt must take 1200 directly and NOT add 300
    assert der[2022]["total_debt"].value == 1200

# Test Adicional 5: Lease liabilities totales no se suman con current y noncurrent
def test_lease_liabilities_total_not_summed_with_current_and_noncurrent():
    items = [
        ("OperatingLeaseLiability", 1000, "10-K", "2023-02-15", None, "2022-12-31", "USD", "FY"),
        ("OperatingLeaseLiabilityCurrent", 200, "10-K", "2023-02-15", None, "2022-12-31", "USD", "FY"),
        ("OperatingLeaseLiabilityNoncurrent", 800, "10-K", "2023-02-15", None, "2022-12-31", "USD", "FY")
    ]
    raw = build_mock_facts(items)
    extractor = HistoricalSeriesExtractor(data_cutoff="2023-12-31")
    obs, _, _ = extractor.extract("TST", "0000001", raw)
    op_total = obs[2022]["operating_lease_liability_total"]
    assert op_total.value == 1000
    assert op_total.selection_reason == "TOTAL_LEASE_CONCEPT_REPORTED"

# Test Adicional 6: Venta de PP&E no se clasifica como desinversión de negocio
def test_ppe_disposal_not_classified_as_business_divestiture():
    items = [
        ("ProceedsFromSaleOfPropertyPlantAndEquipment", 150, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY"),
        ("ProceedsFromDivestitureOfBusinessesNetOfCashDivested", 800, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY")
    ]
    raw = build_mock_facts(items)
    extractor = HistoricalSeriesExtractor(data_cutoff="2023-12-31")
    obs, _, _ = extractor.extract("TST", "0000001", raw)
    assert obs[2022]["ppe_disposal_proceeds"].value == 150
    assert obs[2022]["business_divestiture_proceeds"].value == 800
    assert obs[2022]["ppe_disposal_proceeds"].metric_id != obs[2022]["business_divestiture_proceeds"].metric_id

# Test Adicional 7: NOT_REPORTED no se convierte en cero
def test_not_reported_is_never_converted_to_zero():
    obs = {
        2022: {
            "operating_cash_flow": HistoricalObservation("operating_cash_flow", 1000, "USD", None, "us-gaap", "cfo", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc1")
            # capex is NOT reported
        }
    }
    der = derive_annual_metrics(obs)
    res = der[2022]["observed_levered_fcf"]
    assert res.value is None
    assert res.status == DerivationStatus.MISSING_COMPONENTS.value

# Test Adicional 8: Adquisiciones ausentes no se interpretan automáticamente como ausencia de M&A
def test_missing_acquisitions_not_assumed_zero():
    items = [
        ("RevenueFromContractWithCustomerExcludingAssessedTax", 1000, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY")
    ]
    raw = build_mock_facts(items)
    extractor = HistoricalSeriesExtractor(data_cutoff="2023-12-31")
    obs, _, _ = extractor.extract("TST", "0000001", raw)
    assert "acquisitions_cash_paid" not in obs[2022]
    # Concept is sporadic and must never be synthesized as 0.0
    concept = get_concept("acquisitions_cash_paid")
    assert concept.is_sporadic is True

# Test Adicional 9: Cada métrica conserva su propio filed_date y accession
def test_each_metric_preserves_own_filed_date_and_accession():
    items = [
        ("RevenueFromContractWithCustomerExcludingAssessedTax", 1000, "10-K", "2023-02-15", "2022-01-01", "2022-12-31", "USD", "FY"),
        ("OperatingIncomeLoss", 200, "10-K/A", "2023-08-20", "2022-01-01", "2022-12-31", "USD", "FY")
    ]
    raw = build_mock_facts(items)
    extractor = HistoricalSeriesExtractor(data_cutoff="2023-12-31")
    obs, _, _ = extractor.extract("TST", "0000001", raw)
    
    rev = obs[2022]["revenue"]
    op = obs[2022]["operating_income"]
    
    assert rev.filed_date == "2023-02-15"
    assert rev.form == "10-K"
    assert "accn_2023-02-15" in rev.accession_number
    
    assert op.filed_date == "2023-08-20"
    assert op.form == "10-K/A"
    assert "accn_2023-08-20" in op.accession_number
    
    # Dict serialization contains all required fields directly
    d = op.to_dict()
    for field in ["observation_id", "value", "unit", "scale", "taxonomy", "source_tag", "period_start", "period_end", "filed_date", "form", "accession_number", "selection_reason", "confidence", "quality_flags"]:
        assert field in d

# Test Adicional 10: La cobertura distingue observaciones reportadas, ceros explícitos y datos ausentes
def test_coverage_distinguishes_reported_zero_and_missing(tmp_path):
    with pytest.deprecated_call():
        exporter = HistoricalSeriesExporter(output_dir=str(tmp_path))
    c1 = HistoricalFinancialSeriesContract(
        ticker="T1", cik="001", upstream_run_id="run1",
        years={
            "2022": {"is_comparable": True, "observations": {"revenue": {"value": 100.0, "source_tag": "rev"}}},
            "2023": {"is_comparable": True, "observations": {"revenue": {"value": 0.0, "source_tag": "rev"}}}
        }
    )
    c2 = HistoricalFinancialSeriesContract(
        ticker="T2", cik="002", upstream_run_id="run1",
        years={
            "2022": {"is_comparable": True, "observations": {}},
            "2023": {"is_comparable": True, "observations": {"revenue": {"value": 200.0, "source_tag": "rev"}}}
        }
    )
    rep = exporter.generate_aggregated_coverage_report("run1", [c1, c2], [])
    rev_cov = rep["coverage_by_metric"]["revenue"]
    assert rev_cov["years_reported_value_count"] == 2 # 100.0 and 200.0
    assert rev_cov["years_explicit_zero_count"] == 1   # 0.0
    assert rev_cov["years_not_reported_count"] == 1    # missing in T2 2022
    assert rev_cov["coverage_pct"] == 75.0            # (2 + 1) / 4 * 100

# Test Adicional 11: fcff_audit.viability no forma parte del contrato canónico
def test_fcff_viability_removed_from_canonical_contract():
    obs = {
        "operating_cash_flow": HistoricalObservation("operating_cash_flow", 1000, "USD", None, "us-gaap", "cfo", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc1")
    }
    cf_coverage = audit_cash_flow_components(2022, obs)
    cov_dict = cf_coverage.to_dict()
    assert "viability" not in cov_dict
    assert "PROVISIONAL_FCFF_CANDIDATE" not in str(cov_dict)

# Test Adicional 12: El contrato no contiene ningún FCFF calculado
def test_contract_contains_no_calculated_fcff():
    obs = {
        2022: {
            "operating_cash_flow": HistoricalObservation("operating_cash_flow", 1000, "USD", None, "us-gaap", "cfo", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc1"),
            "capex": HistoricalObservation("capex", 300, "USD", None, "us-gaap", "capex", 2022, "FY", "2022-01-01", "2022-12-31", 365, "2023-02-15", "10-K", "acc2")
        }
    }
    der = derive_annual_metrics(obs)
    for m in der[2022].keys():
        assert "fcff" not in m.lower()
        assert "free_cash_flow_to_firm" not in m.lower()
    assert der[2022]["observed_levered_fcf"].label == "LEVERED_CASH_FLOW_PROXY"

# Test Adicional 13: El hash se calcula excluyendo su propio campo
def test_hash_computed_excluding_own_field():
    base_data = {"ticker": "MSFT", "cik": "0000789019", "upstream_run_id": "test_run", "years": {"2022": {"is_comparable": True}}}
    
    # Calculate hash
    h1 = compute_content_hash(base_data)
    
    # Contract with hash inserted
    contract_with_hash = dict(base_data)
    contract_with_hash["artifact_content_hash"] = h1
    
    # Recomputing must exclude artifact_content_hash and match exactly
    h2 = compute_content_hash(contract_with_hash)
    assert h1 == h2
    assert verify_contract_hash(contract_with_hash) is True
    
    # Corrupted hash fails verification
    contract_with_hash["artifact_content_hash"] = "corrupted_hash_value"
    assert verify_contract_hash(contract_with_hash) is False

# Test Adicional 14: Los periodos evaluados cuadran con utilizados y excluidos
def test_assessed_periods_equal_comparable_plus_excluded(tmp_path):
    with pytest.deprecated_call():
        exporter = HistoricalSeriesExporter(output_dir=str(tmp_path))
    c1 = HistoricalFinancialSeriesContract(
        ticker="ADM", cik="007", upstream_run_id="run1",
        years={
            "2011": {"is_comparable": True, "observations": {}},
            "2012": {"is_comparable": False, "observations": {}}, # transition year
            "2013": {"is_comparable": True, "observations": {}}
        }
    )
    rep = exporter.generate_aggregated_coverage_report("run1", [c1], [])
    assessed = rep["total_periods_assessed"]
    comp = rep["total_periods_comparable"]
    excl = rep["total_periods_excluded"]
    assert assessed == 3
    assert comp == 2
    assert excl == 1
    assert comp + excl == assessed
