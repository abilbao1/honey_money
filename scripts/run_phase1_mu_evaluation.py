import os
import json
import math
import pandas as pd

from src.engine.contracts.enums import (
    ValuationProfileEnum,
    CalculationStatusEnum,
    ValuationStatusEnum,
    WaccSourceTypeEnum,
    FcfNormalizationStatusEnum,
)
from src.engine.contracts.valuation_inputs import (
    WaccParameters,
    GrowthHypothesis,
)
from src.engine.bundle.loader import load_strategy_bundle
from src.engine.profile_selector import select_valuation_profile
from src.engine.valuation_engine import ValuationEngine
from src.engine.adapters.upstream_adapter import UpstreamValuationAdapter
from src.engine.persistence import ValuationPersistence

def run():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    parquet_path = os.path.join(base_dir, "..", "investment_os", "outputs", "candidates_enriched_mid-large.parquet")
    bundle_dir = os.path.join(base_dir, "config", "strategies", "mid_large")
    output_base_dir = os.path.join(base_dir, "data", "runs")

    print(f"Loading bundle from: {bundle_dir}")
    bundle = load_strategy_bundle(bundle_dir)

    print(f"Loading parquet data from: {parquet_path}")
    df = pd.read_parquet(parquet_path)
    mu_rows = df[df["ticker"] == "MU"]
    if mu_rows.empty:
        raise ValueError("MU not found in candidates_enriched_mid-large.parquet")
    mu_row = mu_rows.iloc[0].to_dict()

    print("\n" + "="*80)
    print("RUN 1: PURE UPSTREAM AUDITED EXECUTION (No Manual Assumptions)")
    print("="*80)

    adapter_pure = UpstreamValuationAdapter()
    val_input_pure, audit_pure, issues_pure = adapter_pure.adapt(
        mu_row,
        bundle,
        run_id="val_phase1_real_mu_upstream",
        return_audit=True,
    )

    engine_pure = ValuationEngine(bundle)
    res_pure, audit_res_pure = engine_pure.run(val_input_pure)

    profile_sel_pure = select_valuation_profile({
        "sic": mu_row.get("sic"),
        "sic_description": mu_row.get("sic_description"),
    })

    paths_pure = ValuationPersistence.persist_phase1_run(
        output_base_dir=output_base_dir,
        val_input=val_input_pure,
        profile_sel=profile_sel_pure,
        val_res=res_pure,
        audit_res=audit_res_pure,
        bundle=bundle,
        audit_report=audit_pure,
    )

    print(f"Calculation Status : {res_pure.calculation_status.value}")
    print(f"Valuation Status   : {res_pure.valuation_status.value}")
    print(f"DCF Target Price   : {res_pure.dcf.target_price if res_pure.dcf else 'NONE (Insufficient Data)'}")
    print(f"Audit Issues ({len(audit_res_pure.issues)}):")
    for iss in audit_res_pure.issues:
        print(f"  - [{iss.severity.value}] {iss.issue_id}: {iss.message}")
    print("Artifacts Persisted:")
    for k, p in paths_pure.items():
        print(f"  - {k}: {p}")

    assert res_pure.calculation_status == CalculationStatusEnum.NOT_RUN
    assert res_pure.valuation_status == ValuationStatusEnum.INSUFFICIENT_DATA

    print("\n" + "="*80)
    print("RUN 2: CONTROLLED TECHNICAL VALIDATION RUN (Documented Assumptions)")
    print("="*80)

    wacc_manual = WaccParameters(
        wacc=0.095,
        cost_of_equity=0.105,
        after_tax_cost_of_debt=0.045,
        risk_free_rate=0.025,
        source="DAMODARAN_SEMICONDUCTORS_2026_CALIBRATION",
        source_type=WaccSourceTypeEnum.MANUAL_CONTROLLED_ASSUMPTION,
        timestamp="2026-09-04T10:00:00Z",
        methodology="Controlled manual assumption based on Damodaran semiconductor industry calibration",
    )

    growth_manual = GrowthHypothesis(
        stage1_rate=0.15,
        stage1_years=3,
        convergence_years=4,
        terminal_growth_rate=0.025,
        growth_source="MANUAL_CONTROLLED_CALIBRATION",
        growth_method="MULTI_STAGE_CONVERGENCE",
        rationale="Semiconductor cycle normalization hypothesis: 15% 3y, converging to 2.5% terminal.",
    )

    adapter_ctrl = UpstreamValuationAdapter()
    val_input_ctrl, audit_ctrl, issues_ctrl = adapter_ctrl.adapt(
        mu_row,
        bundle,
        run_id="val_phase1_controlled_mu_v2",
        wacc_override=wacc_manual,
        growth_hypothesis_override=growth_manual,
        return_audit=True,
    )

    engine_ctrl = ValuationEngine(bundle)
    res_ctrl, audit_res_ctrl = engine_ctrl.run(val_input_ctrl)

    profile_sel_ctrl = select_valuation_profile({
        "sic": mu_row.get("sic"),
        "sic_description": mu_row.get("sic_description"),
    })

    paths_ctrl = ValuationPersistence.persist_phase1_run(
        output_base_dir=output_base_dir,
        val_input=val_input_ctrl,
        profile_sel=profile_sel_ctrl,
        val_res=res_ctrl,
        audit_res=audit_res_ctrl,
        bundle=bundle,
        audit_report=audit_ctrl,
    )

    print(f"Calculation Status : {res_ctrl.calculation_status.value}")
    print(f"Valuation Status   : {res_ctrl.valuation_status.value}")
    print(f"DCF Target Price   : ${res_ctrl.dcf.target_price:,.2f} USD")
    print(f"Expected Upside    : {res_ctrl.expected_upside * 100:,.2f}%")
    print(f"Margin of Safety   : {res_ctrl.margin_of_safety * 100:,.2f}%")
    print(f"PV Projected FCF   : ${res_ctrl.dcf.pv_projected_fcf/1e9:,.2f} B")
    print(f"PV Terminal Value  : ${res_ctrl.dcf.pv_terminal_value/1e9:,.2f} B ({res_ctrl.dcf.terminal_value_share*100:.1f}%)")
    print(f"Projected Shares   : {res_ctrl.dcf.shares_projected_at_horizon/1e6:,.2f} M (dilution: {res_ctrl.dcf.assumptions.applied_dilution_rate*100:.2f}%)")
    print(f"Reverse DCF Status : {res_ctrl.reverse_dcf.status.value}")
    print(f"Reverse DCF Equiv  : {res_ctrl.reverse_dcf.solution_found * 100:.2f}% ({res_ctrl.reverse_dcf.metric_description})")
    print(f"Audit Issues ({len(audit_res_ctrl.issues)}):")
    for iss in audit_res_ctrl.issues:
        print(f"  - [{iss.severity.value}] {iss.issue_id}: {iss.message}")
    print("Artifacts Persisted (7 Total):")
    for k, p in paths_ctrl.items():
        print(f"  - {k}: {p}")

    assert res_ctrl.calculation_status == CalculationStatusEnum.VALID
    assert res_ctrl.valuation_status == ValuationStatusEnum.PROVISIONAL
    assert math.isclose(res_ctrl.dcf.target_price, 513.27, abs_tol=0.10)
    assert math.isclose(res_ctrl.reverse_dcf.solution_found, 0.1800, abs_tol=0.001)
    assert len(paths_ctrl) == 7

    print("\n" + "="*80)
    print("PHASE 1 EXECUTION COMPLETE: Both runs successfully verified and persisted.")
    print("="*80)

if __name__ == "__main__":
    run()
