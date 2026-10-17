from dataclasses import dataclass, field
from typing import List, Dict, Optional, Set
from src.stage1.historical.models import PeriodType, TagClassification

@dataclass(frozen=True)
class TagDefinition:
    tag: str
    taxonomy: str
    priority: int
    classification: TagClassification
    comparability_notes: str = ""
    extra_attributes: Dict[str, str] = field(default_factory=dict)

@dataclass(frozen=True)
class ConceptDefinition:
    metric_id: str
    family: str
    period_type: PeriodType
    expected_unit: str
    allowed_forms: List[str]
    description: str
    tags: List[TagDefinition]
    is_sporadic: bool = False

    def get_tag_by_name(self, tag_name: str) -> Optional[TagDefinition]:
        for t in self.tags:
            if t.tag.lower() == tag_name.lower():
                return t
        return None

# Definición del Catálogo de Conceptos y Aliases
CATALOG: Dict[str, ConceptDefinition] = {
    # === FAMILIA A: RESULTADOS Y RENTABILIDAD ===
    "revenue": ConceptDefinition(
        metric_id="revenue",
        family="A_INCOME",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Ingresos operativos totales de la entidad.",
        tags=[
            TagDefinition("RevenueFromContractWithCustomerExcludingAssessedTax", "us-gaap", 1, TagClassification.STANDARD, "ASC 606 estándar."),
            TagDefinition("RevenueFromContractWithCustomerIncludingAssessedTax", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Incluye impuestos evaluados si la entidad no desglosa neto."),
            TagDefinition("SalesRevenueNet", "us-gaap", 3, TagClassification.ACCEPTED_ALIAS, "Utilizado en manufactura/industriales (Boeing, Caterpillar) y pre-ASC 606."),
            TagDefinition("Revenues", "us-gaap", 4, TagClassification.ACCEPTED_ALIAS, "Total de ingresos para conglomerados (ADM) con múltiples fuentes."),
            TagDefinition("SalesRevenueServicesNet", "us-gaap", 5, TagClassification.ACCEPTED_ALIAS, "Ingresos netos por servicios y ventas combinadas.")
        ]
    ),
    "cost_of_revenue": ConceptDefinition(
        metric_id="cost_of_revenue",
        family="A_INCOME",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Coste de bienes y servicios vendidos (COGS).",
        tags=[
            TagDefinition("CostOfGoodsAndServicesSold", "us-gaap", 1, TagClassification.STANDARD, "Coste de ventas estándar."),
            TagDefinition("CostOfRevenue", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Coste de ingresos."),
            TagDefinition("CostOfGoodsSold", "us-gaap", 3, TagClassification.ACCEPTED_ALIAS, "Coste directo de productos.")
        ]
    ),
    "gross_profit": ConceptDefinition(
        metric_id="gross_profit",
        family="A_INCOME",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Beneficio bruto (Ingresos - Coste de ventas).",
        tags=[
            TagDefinition("GrossProfit", "us-gaap", 1, TagClassification.STANDARD, "Margen bruto formal reportado.")
        ]
    ),
    "operating_income": ConceptDefinition(
        metric_id="operating_income",
        family="A_INCOME",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Resultado operativo o EBIT de la actividad ordinaria.",
        tags=[
            TagDefinition("OperatingIncomeLoss", "us-gaap", 1, TagClassification.STANDARD, "Resultado operativo estándar."),
            TagDefinition("OperatingIncome", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Variante no común de ingreso operativo.")
        ]
    ),
    "pretax_income": ConceptDefinition(
        metric_id="pretax_income",
        family="A_INCOME",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Resultado antes de impuestos sobre beneficios.",
        tags=[
            TagDefinition("IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments", "us-gaap", 1, TagClassification.STANDARD, "EBT más abarcador antes de minoritarios."),
            TagDefinition("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "EBT antes de extraordinarios."),
            TagDefinition("IncomeLossFromContinuingOperationsBeforeIncomeTaxes", "us-gaap", 3, TagClassification.ACCEPTED_ALIAS, "EBT estándar de operaciones continuadas.")
        ]
    ),
    "income_tax_expense": ConceptDefinition(
        metric_id="income_tax_expense",
        family="A_INCOME",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Gasto contable por impuesto sobre beneficios devengado.",
        tags=[
            TagDefinition("IncomeTaxExpenseBenefit", "us-gaap", 1, TagClassification.STANDARD, "Gasto contable total por impuesto corriente y diferido."),
            TagDefinition("IncomeTaxExpenseContinuingOperations", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Impuestos de operaciones continuadas.")
        ]
    ),
    "net_income": ConceptDefinition(
        metric_id="net_income",
        family="A_INCOME",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Resultado neto atribuible del ejercicio.",
        tags=[
            TagDefinition("NetIncomeLoss", "us-gaap", 1, TagClassification.STANDARD, "Beneficio/pérdida neta estándar."),
            TagDefinition("ProfitLoss", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Resultado consolidado antes de atribución a minoritarios.")
        ]
    ),
    # D&A Combinada formal
    "depreciation_amortization": ConceptDefinition(
        metric_id="depreciation_amortization",
        family="A_INCOME",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Depreciación y amortización anual combinada en estado de flujos.",
        tags=[
            TagDefinition("DepreciationDepletionAndAmortization", "us-gaap", 1, TagClassification.STANDARD, "D&A consolidada con agotamiento."),
            TagDefinition("DepreciationAndAmortization", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "D&A combinada estándar.")
        ]
    ),
    # Componentes separados de D&A
    "depreciation": ConceptDefinition(
        metric_id="depreciation",
        family="A_INCOME",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Componente individual de depreciación de inmovilizado material.",
        tags=[
            TagDefinition("Depreciation", "us-gaap", 1, TagClassification.STANDARD, "Depreciación de activos materiales.")
        ]
    ),
    "amortization_of_intangibles": ConceptDefinition(
        metric_id="amortization_of_intangibles",
        family="A_INCOME",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Componente individual de amortización de activos intangibles.",
        tags=[
            TagDefinition("AmortizationOfIntangibleAssets", "us-gaap", 1, TagClassification.STANDARD, "Amortización de intangibles.")
        ]
    ),
    "research_and_development": ConceptDefinition(
        metric_id="research_and_development",
        family="A_INCOME",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Gastos en investigación y desarrollo.",
        tags=[
            TagDefinition("ResearchAndDevelopmentExpense", "us-gaap", 1, TagClassification.STANDARD, "Gasto directo en I+D.")
        ]
    ),
    "stock_based_compensation": ConceptDefinition(
        metric_id="stock_based_compensation",
        family="A_INCOME",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Compensación basada en acciones (SBC).",
        tags=[
            TagDefinition("ShareBasedCompensation", "us-gaap", 1, TagClassification.STANDARD, "Ajuste no monetario en flujos operativos."),
            TagDefinition("AllocatedShareBasedCompensationExpense", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Gasto asignado en cuenta de resultados.")
        ]
    ),

    # === FAMILIA B: FLUJO DE CAJA ===
    "operating_cash_flow": ConceptDefinition(
        metric_id="operating_cash_flow",
        family="B_CASH_FLOW",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Flujo de caja neto generado por las actividades operativas (CFO).",
        tags=[
            TagDefinition("NetCashProvidedByUsedInOperatingActivities", "us-gaap", 1, TagClassification.STANDARD, "Flujo operativo GAAP.")
        ]
    ),
    "capex": ConceptDefinition(
        metric_id="capex",
        family="B_CASH_FLOW",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Inversiones en inmovilizado material y productivo (CapEx).",
        tags=[
            TagDefinition("PaymentsToAcquirePropertyPlantAndEquipment", "us-gaap", 1, TagClassification.STANDARD, "Pagos por adquisición de PP&E."),
            TagDefinition("PaymentsToAcquireProductiveAssets", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Inversión en activos productivos.")
        ]
    ),
    "interest_paid": ConceptDefinition(
        metric_id="interest_paid",
        family="B_CASH_FLOW",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Intereses efectivamente pagados en efectivo (nota suplementaria de flujos).",
        tags=[
            TagDefinition("InterestPaidNet", "us-gaap", 1, TagClassification.STANDARD, "Interés pagado neto de recibidos."),
            TagDefinition("InterestPaid", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Interés pagado bruto.")
        ]
    ),
    "cash_taxes_paid": ConceptDefinition(
        metric_id="cash_taxes_paid",
        family="B_CASH_FLOW",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Impuestos sobre beneficios efectivamente abonados en efectivo.",
        tags=[
            TagDefinition("IncomeTaxesPaidNet", "us-gaap", 1, TagClassification.STANDARD, "Impuestos pagados netos de devoluciones."),
            TagDefinition("IncomeTaxesPaid", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Impuestos pagados brutos.")
        ]
    ),
    "acquisitions_cash_paid": ConceptDefinition(
        metric_id="acquisitions_cash_paid",
        family="B_CASH_FLOW",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Efectivo neto desembolsado en adquisiciones de negocios (M&A).",
        is_sporadic=True,
        tags=[
            TagDefinition("PaymentsToAcquireBusinessesNetOfCashAcquired", "us-gaap", 1, TagClassification.STANDARD, "M&A neto de caja incorporada.")
        ]
    ),
    # Conceptos separados para venta de activos físicos vs negocios
    "ppe_disposal_proceeds": ConceptDefinition(
        metric_id="ppe_disposal_proceeds",
        family="B_CASH_FLOW",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Cobros en efectivo por venta de activos materiales (PP&E).",
        is_sporadic=True,
        tags=[
            TagDefinition("ProceedsFromSaleOfPropertyPlantAndEquipment", "us-gaap", 1, TagClassification.STANDARD, "Cobros por enajenación de PP&E."),
            TagDefinition("ProceedsFromSaleOfProductiveAssets", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Cobros por venta de activos productivos.")
        ]
    ),
    "business_divestiture_proceeds": ConceptDefinition(
        metric_id="business_divestiture_proceeds",
        family="B_CASH_FLOW",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Cobros en efectivo por desinversión/venta de negocios o filiales neto de caja.",
        is_sporadic=True,
        tags=[
            TagDefinition("ProceedsFromDivestitureOfBusinessesNetOfCashDivested", "us-gaap", 1, TagClassification.STANDARD, "Venta de negocios neta de caja entregada.")
        ]
    ),
    "restructuring_cash_payments": ConceptDefinition(
        metric_id="restructuring_cash_payments",
        family="B_CASH_FLOW",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Pagos en efectivo por reestructuración y liquidaciones.",
        is_sporadic=True,
        tags=[
            TagDefinition("PaymentsForRestructuring", "us-gaap", 1, TagClassification.STANDARD, "Pagos directos de reestructuración.")
        ]
    ),

    # === FAMILIA C: WORKING CAPITAL ===
    "accounts_receivable": ConceptDefinition(
        metric_id="accounts_receivable",
        family="C_WORKING_CAPITAL",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Cuentas comerciales a cobrar netas de provisiones.",
        tags=[
            TagDefinition("AccountsReceivableNetCurrent", "us-gaap", 1, TagClassification.STANDARD, "Clientes y cuentas a cobrar corrientes netas."),
            TagDefinition("ReceivablesNetCurrent", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Créditos comerciales corrientes netos.")
        ]
    ),
    "inventory": ConceptDefinition(
        metric_id="inventory",
        family="C_WORKING_CAPITAL",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Existencias o inventarios netos.",
        tags=[
            TagDefinition("InventoryNet", "us-gaap", 1, TagClassification.STANDARD, "Inventario neto reportado en balance."),
            TagDefinition("InventoryGross", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Inventario bruto antes de provisiones.")
        ]
    ),
    "accounts_payable": ConceptDefinition(
        metric_id="accounts_payable",
        family="C_WORKING_CAPITAL",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Proveedores y cuentas comerciales a pagar.",
        tags=[
            TagDefinition("AccountsPayableCurrent", "us-gaap", 1, TagClassification.STANDARD, "Proveedores corrientes."),
            TagDefinition("AccountsPayableTradeCurrent", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Cuentas a pagar comerciales.")
        ]
    ),
    "contract_assets": ConceptDefinition(
        metric_id="contract_assets",
        family="C_WORKING_CAPITAL",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Activos del contrato bajo ASC 606 (trabajos ejecutados no facturados).",
        tags=[
            TagDefinition("ContractWithCustomerAssetNetCurrent", "us-gaap", 1, TagClassification.STANDARD, "Activo por contrato corriente."),
            TagDefinition("ContractWithCustomerAssetNet", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Activo por contrato neto total.")
        ]
    ),
    "contract_liabilities": ConceptDefinition(
        metric_id="contract_liabilities",
        family="C_WORKING_CAPITAL",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Pasivos del contrato bajo ASC 606 (facturado o cobrado no devengado).",
        tags=[
            TagDefinition("ContractWithCustomerLiabilityCurrent", "us-gaap", 1, TagClassification.STANDARD, "Pasivo por contrato corriente."),
            TagDefinition("ContractWithCustomerLiability", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Pasivo por contrato total.")
        ]
    ),
    "deferred_revenue": ConceptDefinition(
        metric_id="deferred_revenue",
        family="C_WORKING_CAPITAL",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Ingresos diferidos / cobros anticipados corrientes.",
        tags=[
            TagDefinition("DeferredRevenueCurrent", "us-gaap", 1, TagClassification.STANDARD, "Ingresos diferidos corrientes.")
        ]
    ),
    "other_operating_current_assets": ConceptDefinition(
        metric_id="other_operating_current_assets",
        family="C_WORKING_CAPITAL",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Otros activos corrientes operativos (gastos anticipados y otros).",
        tags=[
            TagDefinition("OtherAssetsCurrent", "us-gaap", 1, TagClassification.STANDARD, "Otros activos corrientes."),
            TagDefinition("PrepaidExpenseAndOtherAssetsCurrent", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Gastos anticipados y otros activos corrientes.")
        ]
    ),
    "other_operating_current_liabilities": ConceptDefinition(
        metric_id="other_operating_current_liabilities",
        family="C_WORKING_CAPITAL",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Otros pasivos corrientes operativos (pasivos devengados y otros).",
        tags=[
            TagDefinition("OtherLiabilitiesCurrent", "us-gaap", 1, TagClassification.STANDARD, "Otros pasivos corrientes."),
            TagDefinition("AccruedLiabilitiesCurrent", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Pasivos acumulados corrientes operativos.")
        ]
    ),

    # === FAMILIA D: BALANCE Y DEUDA ===
    "cash_and_equivalents": ConceptDefinition(
        metric_id="cash_and_equivalents",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Efectivo y equivalentes de efectivo disponibles.",
        tags=[
            TagDefinition("CashAndCashEquivalentsAtCarryingValue", "us-gaap", 1, TagClassification.STANDARD, "Efectivo y equivalentes estándar.", extra_attributes={"cash_scope": "CASH_ONLY"}),
            TagDefinition("CashCashEquivalentsAndShortTermInvestments", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Efectivo e inversiones a corto plazo combinadas.", extra_attributes={"cash_scope": "CASH_AND_SHORT_TERM_INVESTMENTS"}),
            TagDefinition("CashAndCashEquivalents", "us-gaap", 3, TagClassification.ACCEPTED_ALIAS, "Tag alternativo de efectivo.", extra_attributes={"cash_scope": "CASH_ONLY"})
        ]
    ),
    "short_term_investments": ConceptDefinition(
        metric_id="short_term_investments",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Inversiones financieras a corto plazo y valores negociables.",
        tags=[
            TagDefinition("MarketableSecuritiesCurrent", "us-gaap", 1, TagClassification.STANDARD, "Valores negociables corrientes."),
            TagDefinition("ShortTermInvestments", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Inversiones a corto plazo estándar."),
            TagDefinition("AvailableForSaleSecuritiesCurrent", "us-gaap", 3, TagClassification.ACCEPTED_ALIAS, "Valores disponibles para la venta corrientes.")
        ]
    ),
    "short_term_debt": ConceptDefinition(
        metric_id="short_term_debt",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Deuda financiera a corto plazo y vencimientos corrientes.",
        tags=[
            TagDefinition("DebtCurrent", "us-gaap", 1, TagClassification.STANDARD, "Deuda financiera corriente total.", extra_attributes={"debt_scope": "TOTAL_CURRENT_DEBT"}),
            TagDefinition("ShortTermBorrowings", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Préstamos bancarios a corto plazo.", extra_attributes={"debt_scope": "SHORT_TERM_BORROWINGS"}),
            TagDefinition("LongTermDebtCurrent", "us-gaap", 3, TagClassification.ACCEPTED_ALIAS, "Porción corriente de deuda a largo plazo.", extra_attributes={"debt_scope": "CURRENT_PORTION_LONG_TERM"})
        ]
    ),
    "long_term_debt": ConceptDefinition(
        metric_id="long_term_debt",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Deuda financiera no corriente a largo plazo.",
        tags=[
            TagDefinition("LongTermDebtNoncurrent", "us-gaap", 1, TagClassification.STANDARD, "Deuda a largo plazo no corriente.", extra_attributes={"debt_scope": "EXCLUDES_CURRENT_EXCLUDES_LEASES"}),
            TagDefinition("LongTermDebtAndCapitalLeaseObligations", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Deuda a largo plazo incluyendo arrendamientos.", extra_attributes={"debt_scope": "EXCLUDES_CURRENT_INCLUDES_FINANCE_LEASES"}),
            TagDefinition("LongTermDebt", "us-gaap", 3, TagClassification.ACCEPTED_ALIAS, "Deuda a largo plazo sin desglose corriente.", extra_attributes={"debt_scope": "EXCLUDES_CURRENT"}),
            TagDefinition("Debt", "us-gaap", 4, TagClassification.ACCEPTED_ALIAS, "Deuda total combinada.", extra_attributes={"debt_scope": "TOTAL_DEBT_INCLUDES_CURRENT"})
        ]
    ),
    # Arrendamientos Operativos desglosados
    "operating_lease_liability_current": ConceptDefinition(
        metric_id="operating_lease_liability_current",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Pasivo por arrendamiento operativo corriente (ASC 842).",
        tags=[
            TagDefinition("OperatingLeaseLiabilityCurrent", "us-gaap", 1, TagClassification.STANDARD, "Pasivo por arrendamiento operativo corriente.")
        ]
    ),
    "operating_lease_liability_noncurrent": ConceptDefinition(
        metric_id="operating_lease_liability_noncurrent",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Pasivo por arrendamiento operativo no corriente (ASC 842).",
        tags=[
            TagDefinition("OperatingLeaseLiabilityNoncurrent", "us-gaap", 1, TagClassification.STANDARD, "Pasivo por arrendamiento operativo no corriente.")
        ]
    ),
    "operating_lease_liability_total": ConceptDefinition(
        metric_id="operating_lease_liability_total",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Pasivo por arrendamiento operativo total (ASC 842).",
        tags=[
            TagDefinition("OperatingLeaseLiability", "us-gaap", 1, TagClassification.STANDARD, "Pasivo por arrendamiento operativo total.")
        ]
    ),
    # Arrendamientos Financieros desglosados
    "finance_lease_liability_current": ConceptDefinition(
        metric_id="finance_lease_liability_current",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Pasivo por arrendamiento financiero corriente.",
        tags=[
            TagDefinition("FinanceLeaseLiabilityCurrent", "us-gaap", 1, TagClassification.STANDARD, "Arrendamiento financiero corriente."),
            TagDefinition("CapitalLeaseObligationsCurrent", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Obligaciones leasing corriente.")
        ]
    ),
    "finance_lease_liability_noncurrent": ConceptDefinition(
        metric_id="finance_lease_liability_noncurrent",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Pasivo por arrendamiento financiero no corriente.",
        tags=[
            TagDefinition("FinanceLeaseLiabilityNoncurrent", "us-gaap", 1, TagClassification.STANDARD, "Arrendamiento financiero no corriente."),
            TagDefinition("CapitalLeaseObligationsNoncurrent", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Obligaciones leasing no corriente.")
        ]
    ),
    "finance_lease_liability_total": ConceptDefinition(
        metric_id="finance_lease_liability_total",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Pasivo por arrendamiento financiero total.",
        tags=[
            TagDefinition("FinanceLeaseLiability", "us-gaap", 1, TagClassification.STANDARD, "Arrendamiento financiero total."),
            TagDefinition("CapitalLeaseObligations", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Obligaciones de leasing totales.")
        ]
    ),
    "total_assets": ConceptDefinition(
        metric_id="total_assets",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Total activo consolidado.",
        tags=[
            TagDefinition("Assets", "us-gaap", 1, TagClassification.STANDARD, "Total de activos balance.")
        ]
    ),
    "current_liabilities": ConceptDefinition(
        metric_id="current_liabilities",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Total pasivo corriente.",
        tags=[
            TagDefinition("LiabilitiesCurrent", "us-gaap", 1, TagClassification.STANDARD, "Pasivos corrientes totales.")
        ]
    ),
    "stockholders_equity": ConceptDefinition(
        metric_id="stockholders_equity",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Patrimonio neto atribuible a los accionistas.",
        tags=[
            TagDefinition("StockholdersEquity", "us-gaap", 1, TagClassification.STANDARD, "Fondos propios estándar."),
            TagDefinition("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Fondos propios incluyendo minoritarios.")
        ]
    ),
    "goodwill": ConceptDefinition(
        metric_id="goodwill",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Fondo de comercio reconocido en balance.",
        tags=[
            TagDefinition("Goodwill", "us-gaap", 1, TagClassification.STANDARD, "Fondo de comercio estándar.")
        ]
    ),
    "intangible_assets": ConceptDefinition(
        metric_id="intangible_assets",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Activos intangibles netos de amortización acumulada (excluyendo goodwill).",
        tags=[
            TagDefinition("IntangibleAssetsNetExcludingGoodwill", "us-gaap", 1, TagClassification.STANDARD, "Intangibles netos sin fondo de comercio."),
            TagDefinition("FiniteLivedIntangibleAssetsNet", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Intangibles con vida útil definida netos.")
        ]
    ),
    "property_plant_equipment_gross": ConceptDefinition(
        metric_id="property_plant_equipment_gross",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Inmovilizado material bruto (coste histórico antes de depreciación acumulada).",
        tags=[
            TagDefinition("PropertyPlantAndEquipmentGross", "us-gaap", 1, TagClassification.STANDARD, "PP&E bruto histórico.")
        ]
    ),
    "property_plant_equipment_net": ConceptDefinition(
        metric_id="property_plant_equipment_net",
        family="D_BALANCE_DEBT",
        period_type=PeriodType.INSTANT,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Inmovilizado material neto en balance (valor contable tras depreciación).",
        tags=[
            TagDefinition("PropertyPlantAndEquipmentNet", "us-gaap", 1, TagClassification.STANDARD, "PP&E neto en balance.")
        ]
    ),

    # === FAMILIA E: ACCIONES ===
    "diluted_weighted_average_shares": ConceptDefinition(
        metric_id="diluted_weighted_average_shares",
        family="E_SHARES",
        period_type=PeriodType.DURATION,
        expected_unit="shares",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Número medio ponderado de acciones diluidas en circulación durante el ejercicio.",
        tags=[
            TagDefinition("WeightedAverageNumberOfDilutedSharesOutstanding", "us-gaap", 1, TagClassification.STANDARD, "Acciones diluidas promedio del ejercicio.")
        ]
    ),
    "basic_weighted_average_shares": ConceptDefinition(
        metric_id="basic_weighted_average_shares",
        family="E_SHARES",
        period_type=PeriodType.DURATION,
        expected_unit="shares",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Número medio ponderado de acciones básicas en circulación durante el ejercicio.",
        tags=[
            TagDefinition("WeightedAverageNumberOfSharesOutstandingBasic", "us-gaap", 1, TagClassification.STANDARD, "Acciones básicas promedio del ejercicio.")
        ]
    ),
    "shares_outstanding_period_end": ConceptDefinition(
        metric_id="shares_outstanding_period_end",
        family="E_SHARES",
        period_type=PeriodType.INSTANT,
        expected_unit="shares",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Acciones comunes vivas a la fecha de cierre del ejercicio o reporte.",
        tags=[
            TagDefinition("CommonStockSharesOutstanding", "us-gaap", 1, TagClassification.STANDARD, "Acciones vivas reportadas en balance (instant)."),
            TagDefinition("EntityCommonStockSharesOutstanding", "dei", 2, TagClassification.ACCEPTED_ALIAS, "Acciones vivas reportadas en portada 10-K DEI.")
        ]
    ),

    # === COMPONENTES PARA ANÁLISIS DE FLUJO DE CAJA Y CAPITAL (FCFF COMPONENTS) ===
    "interest_expense": ConceptDefinition(
        metric_id="interest_expense",
        family="CASH_FLOW_COMPONENTS",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Gasto financiero por intereses (componente para análisis de caja desapalancada).",
        tags=[
            TagDefinition("InterestExpense", "us-gaap", 1, TagClassification.STANDARD, "Gasto por intereses bruto financiero.", extra_attributes={"interest_type": "GROSS"}),
            TagDefinition("InterestExpenseNonoperating", "us-gaap", 2, TagClassification.ACCEPTED_ALIAS, "Intereses no operativos.", extra_attributes={"interest_type": "NONOPERATING"}),
            TagDefinition("InterestAndDebtExpense", "us-gaap", 3, TagClassification.ACCEPTED_ALIAS, "Intereses y gastos de deuda bancaria (Boeing).", extra_attributes={"interest_type": "GROSS"}),
            TagDefinition("InterestIncomeExpenseNet", "us-gaap", 4, TagClassification.AMBIGUOUS, "Interés neto de ingresos financieros. Ambiguo para desapalancamiento sin desglose.", extra_attributes={"interest_type": "NET"})
        ]
    ),
    "capitalized_interest": ConceptDefinition(
        metric_id="capitalized_interest",
        family="CASH_FLOW_COMPONENTS",
        period_type=PeriodType.DURATION,
        expected_unit="USD",
        allowed_forms=["10-K", "10-K/A", "10-KT"],
        description="Intereses capitalizados en proyectos en construcción (Micron, Boeing).",
        is_sporadic=True,
        tags=[
            TagDefinition("InterestCostsCapitalized", "us-gaap", 1, TagClassification.STANDARD, "Intereses capitalizados en activos fijos.")
        ]
    )
}

def get_concept(metric_id: str) -> Optional[ConceptDefinition]:
    return CATALOG.get(metric_id)

def get_all_concepts() -> List[ConceptDefinition]:
    return list(CATALOG.values())

def get_all_tags_set() -> Set[str]:
    tags = set()
    for c in CATALOG.values():
        for t in c.tags:
            tags.add(t.tag.lower())
    return tags

def find_concepts_for_tag(tag_name: str) -> List[ConceptDefinition]:
    tag_clean = tag_name.lower()
    matches = []
    for c in CATALOG.values():
        if any(t.tag.lower() == tag_clean for t in c.tags):
            matches.append(c)
    return matches
