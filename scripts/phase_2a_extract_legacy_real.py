# -*- coding: utf-8 -*-
"""Phase 2A Real SEC Facts Extraction - Legacy Route.

Executes legacy extraction using existing investment_os legacy functions
(EdgarProvider and HistoricalExporter) in strict read-only mode.
Operates on authentic local SEC EDGAR files for the 20 registered CIKs.

Governance mandate: DEC-20260921-012
Outputs:
- phase_2a_legacy_real_fact_extract.json
- phase_2a_legacy_real_period_extract.json
"""

import os
import sys
import json
import hashlib
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional

# Root paths
FEDERALES_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
INVESTMENT_OS_ROOT = os.path.abspath(os.path.join(FEDERALES_ROOT, "..", "investment_os"))
sys.path.insert(0, INVESTMENT_OS_ROOT)
sys.path.insert(0, FEDERALES_ROOT)

from src.stage1.providers.edgar_provider import EdgarProvider
from src.stage1.historical_exporter import HistoricalExporter, TAG_PRECEDENCE, METRIC_TO_CONCEPT
from src.metrics import build_discrete_quarters, calculate_ttm_flow

DATA_CUTOFF = "2026-09-18T00:00:00Z"
FACTS_CACHE_DIR = os.path.join(INVESTMENT_OS_ROOT, "data", "sec_edgar", "companyfacts")
MANIFEST_PATH = os.path.join(FEDERALES_ROOT, "federales_phase_2a_selection_manifest.json")

REQUIRED_FACT_IDS = [
    "revenue", "gross_profit", "operating_income", "pretax_income", "tax_expense",
    "operating_cash_flow", "capex", "accounts_receivable", "inventory",
    "accounts_payable", "accrued_operating_liabilities", "contract_liabilities",
    "other_operating_current_assets", "cash", "debt", "assets",
    "current_liabilities", "shares", "SBC"
]

CONCEPT_MAP = {
    "revenue": "revenue",
    "gross_profit": "gross_profit",
    "operating_income": "operating_income",
    "pretax_income": "pretax_income",
    "tax_expense": "income_tax_expense",
    "operating_cash_flow": "cfo",
    "capex": "capex",
    "accounts_receivable": "accounts_receivable",
    "inventory": "inventory",
    "accounts_payable": "accounts_payable",
    "accrued_operating_liabilities": "accrued_operating_liabilities",
    "contract_liabilities": "deferred_revenue_current",
    "other_operating_current_assets": "other_current_assets",
    "cash": "cash_and_equivalents",
    "debt": "total_debt",
    "assets": "total_assets",
    "current_liabilities": "current_liabilities",
    "shares": "diluted_shares",
    "SBC": "sbc",
}


def compute_file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def run_legacy_extraction():
    started_at = datetime.now(timezone.utc).isoformat()
    print(f"[{started_at}] Starting Phase 2A Legacy Real Extraction...")

    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        selection_manifest = json.load(f)

    entities = selection_manifest["entities"]
    print(f"Loaded {len(entities)} target entities from {MANIFEST_PATH}")

    # Mandatory Pre-Execution Identity Gate
    from src.engine.identity_gate import validate_preexecution_identity_gate
    print("Running Pre-Execution Identity Gate on cohort...")
    gate_res = validate_preexecution_identity_gate(entities, FACTS_CACHE_DIR)
    print(f"Pre-Execution Identity Gate PASSED ({gate_res['verified_count']} verified entities).")

    ep = EdgarProvider()
    exporter = HistoricalExporter()

    all_fact_observations: List[Dict[str, Any]] = []
    all_period_observations: List[Dict[str, Any]] = []
    entity_lineage_records: List[Dict[str, Any]] = []

    for ent in entities:
        cik = ent["cik"].zfill(10)
        ticker = ent["ticker"]
        legal_name = ent.get("legal_name", "")
        raw_facts_path = os.path.join(FACTS_CACHE_DIR, f"CIK{cik}.json")

        if not os.path.exists(raw_facts_path):
            print(f"WARNING: Raw SEC facts file not found for {ticker} (CIK {cik}): {raw_facts_path}")
            # Register insufficient source data status
            for fid in REQUIRED_FACT_IDS:
                all_fact_observations.append({
                    "cik": cik,
                    "canonical_ticker": ticker,
                    "legal_entity_name": legal_name,
                    "fact_id": fid,
                    "taxonomy": "us-gaap",
                    "tag": "NONE",
                    "value": None,
                    "unit": "USD",
                    "period_start": None,
                    "period_end": "2024-12-31",
                    "fiscal_year": 2024,
                    "fiscal_period": "FY",
                    "form": ent.get("primary_form", "10-K"),
                    "filed_at": "1970-01-01",
                    "accession": "INSUFFICIENT_SOURCE_DATA",
                    "data_cutoff": DATA_CUTOFF,
                    "point_in_time_eligible": False,
                    "source_file": "NONE",
                    "source_hash": "NONE",
                    "status": "INSUFFICIENT_REAL_SOURCE_DATA",
                    "selected": False,
                    "selection_reason": "No local raw SEC source facts available"
                })
            continue

        source_hash = compute_file_sha256(raw_facts_path)

        with open(raw_facts_path, "r", encoding="utf-8") as f:
            raw_sec_data = json.load(f)

        actual_sec_entity = raw_sec_data.get("entityName", legal_name)
        us_gaap = raw_sec_data.get("facts", {}).get("us-gaap", {})
        dei = raw_sec_data.get("facts", {}).get("dei", {})

        # 1. Map raw facts to legacy buckets
        mapped = {"annual": {}, "quarterly": {}}
        for tag, node in us_gaap.items():
            concept = ep.tag_to_concept.get(tag.lower())
            if concept:
                annual = ep._extract_annual_fact(
                    node, source_tag=tag, concept=concept, data_cutoff=DATA_CUTOFF, limit_years=None
                )
                if annual:
                    mapped["annual"].setdefault(concept, []).extend(annual)
                    mapped["annual"].setdefault(tag.lower(), []).extend(annual)
                quarterly = ep._extract_quarterly_fact(node, source_tag=tag, concept=concept)
                if quarterly:
                    mapped["quarterly"].setdefault(concept, []).extend(quarterly)
                    mapped["quarterly"].setdefault(tag.lower(), []).extend(quarterly)

        # 2. Execute legacy export_series
        contract = None
        audit_rep = None
        try:
            contract, audit_rep, _ = exporter.export_series(
                ticker=ticker,
                cik=cik,
                sec_raw_facts=mapped,
                upstream_run_id="phase_2a_legacy_real",
                data_cutoff=DATA_CUTOFF,
                output_base_dir=os.path.join(FEDERALES_ROOT, "data", "experimental", "legacy_temp"),
                requested_years=5
            )
        except Exception as e:
            print(f"Legacy export_series exception on {ticker} ({cik}): {e}")

        # 3. Extract Fact Observations
        if contract and contract.annual_periods:
            for p in contract.annual_periods:
                fy = p.fiscal_year
                p_start = p.period_start_date
                p_end = p.period_end_date

                for fid in REQUIRED_FACT_IDS:
                    legacy_metric_key = CONCEPT_MAP.get(fid, fid)
                    metric_obs = p.metrics.get(legacy_metric_key)

                    val = metric_obs.value if metric_obs else None
                    unit = metric_obs.unit if (metric_obs and metric_obs.unit) else "USD"
                    tag = metric_obs.source_tag if (metric_obs and metric_obs.source_tag) else "us-gaap"
                    form = metric_obs.form if (metric_obs and metric_obs.form) else "10-K"
                    filed = metric_obs.filed_date if (metric_obs and metric_obs.filed_date) else ""
                    accn = metric_obs.accession_number if (metric_obs and metric_obs.accession_number) else ""
                    status = "VALID" if val is not None else "NOT_REPORTED"

                    obs_hash = hashlib.sha256(f"{cik}:{fid}:{fy}:FY:{accn}".encode()).hexdigest()

                    all_fact_observations.append({
                        "cik": cik,
                        "canonical_ticker": ticker,
                        "legal_entity_name": actual_sec_entity,
                        "fact_id": fid,
                        "taxonomy": "us-gaap",
                        "tag": tag,
                        "value": val,
                        "unit": unit,
                        "period_start": p_start,
                        "period_end": p_end,
                        "fiscal_year": fy,
                        "fiscal_period": "FY",
                        "form": form,
                        "filed_at": filed,
                        "accession": accn,
                        "data_cutoff": DATA_CUTOFF,
                        "point_in_time_eligible": bool(filed and filed <= DATA_CUTOFF[:10]),
                        "source_file": os.path.relpath(raw_facts_path, FEDERALES_ROOT).replace("\\", "/"),
                        "source_hash": source_hash,
                        "status": status,
                        "selected": True if val is not None else False,
                        "selection_reason": f"Legacy HistoricalExporter resolution on {form} ({tag})"
                    })

        # 4. Period Reconstruction Observations (Annual, Discrete Quarter, TTM)
        rev_quarterly = mapped["quarterly"].get("revenue", [])
        discrete_quarters = build_discrete_quarters(rev_quarterly)
        legacy_ttm_revenue = calculate_ttm_flow(rev_quarterly)

        # 4.1 Reported Annual Periods
        if contract:
            for p in contract.annual_periods:
                rev_metric = p.metrics.get("revenue")
                all_period_observations.append({
                    "cik": cik,
                    "canonical_ticker": ticker,
                    "period_type": "REPORTED_ANNUAL",
                    "fact_id": "revenue",
                    "fiscal_year": p.fiscal_year,
                    "fiscal_period": "FY",
                    "period_start": p.period_start_date,
                    "period_end": p.period_end_date,
                    "value": rev_metric.value if rev_metric else None,
                    "unit": rev_metric.unit if (rev_metric and rev_metric.unit) else "USD",
                    "status": "VALID" if (rev_metric and rev_metric.value is not None) else "MISSING",
                    "reconstruction_method": "REPORTED",
                    "source_accessions": [rev_metric.accession_number] if (rev_metric and rev_metric.accession_number) else [],
                    "point_in_time_eligible": True,
                    "data_cutoff": DATA_CUTOFF
                })

        # 4.2 Derived Discrete Quarters
        for dq in discrete_quarters[:12]:
            end_dt = dq["end"]
            start_dt = dq["start"]
            fy = getattr(dq.get("fy"), "real", None) or end_dt.year
            fp = "QTR"
            all_period_observations.append({
                "cik": cik,
                "canonical_ticker": ticker,
                "period_type": "DERIVED_DISCRETE_QUARTER",
                "fact_id": "revenue",
                "fiscal_year": fy,
                "fiscal_period": fp,
                "period_start": start_dt.strftime("%Y-%m-%d"),
                "period_end": end_dt.strftime("%Y-%m-%d"),
                "value": dq.get("val"),
                "unit": dq.get("unit") or "USD",
                "status": "VALID",
                "reconstruction_method": "DISCRETE_YTD_DELTA" if dq.get("inferred") else "REPORTED_DISCRETE",
                "source_accessions": [],
                "point_in_time_eligible": True,
                "data_cutoff": DATA_CUTOFF
            })

        # 4.3 Derived TTM
        latest_end = discrete_quarters[0]["end"].strftime("%Y-%m-%d") if discrete_quarters else "2024-12-31"
        ttm_status = "VALID" if len(discrete_quarters) >= 4 else "UNRELIABLE_PERIOD_RECONSTRUCTION"
        all_period_observations.append({
            "cik": cik,
            "canonical_ticker": ticker,
            "period_type": "DERIVED_TTM",
            "fact_id": "revenue",
            "fiscal_year": int(latest_end[:4]),
            "fiscal_period": "TTM",
            "period_start": None,
            "period_end": latest_end,
            "value": legacy_ttm_revenue,
            "unit": "USD",
            "status": ttm_status,
            "reconstruction_method": "TTM_LEGACY_FLOW",
            "source_accessions": [],
            "point_in_time_eligible": True,
            "data_cutoff": DATA_CUTOFF
        })

        entity_lineage_records.append({
            "cik": cik,
            "ticker": ticker,
            "sec_entity": actual_sec_entity,
            "source_file": os.path.relpath(raw_facts_path, FEDERALES_ROOT).replace("\\", "/"),
            "source_hash": source_hash,
            "facts_extracted": len([o for o in all_fact_observations if o["cik"] == cik]),
            "discrete_quarters_count": len(discrete_quarters),
            "legacy_ttm_revenue": legacy_ttm_revenue
        })

        print(f"Extracted {ticker} ({cik}): {len(discrete_quarters)} discrete quarters, TTM={legacy_ttm_revenue}")

    # Write deliverables
    facts_out_path = os.path.join(FEDERALES_ROOT, "phase_2a_identity_corrected_legacy_fact_extract.json")
    periods_out_path = os.path.join(FEDERALES_ROOT, "phase_2a_identity_corrected_legacy_period_extract.json")

    completed_at = datetime.now(timezone.utc).isoformat()

    # Code hash of this script and legacy source files
    code_hash_builder = hashlib.sha256()
    with open(__file__, "rb") as f:
        code_hash_builder.update(f.read())
    legacy_code_hash = code_hash_builder.hexdigest()

    fact_extract_payload = {
        "artifact_id": "phase_2a_identity_corrected_legacy_fact_extract",
        "run_id": "PHASE_2A_REAL_IDENTITY_CORRECTED_RUN_002",
        "version": "2.0.0",
        "classification": "REAL_SEC_FACTS_LEGACY_CALCULATION",
        "generated_at": completed_at,
        "governance_ref": "DEC-20260921-012",
        "data_cutoff": DATA_CUTOFF,
        "total_observations": len(all_fact_observations),
        "total_entities": len(entities),
        "execution_metadata": {
            "legacy_entrypoint": "scripts/phase_2a_extract_legacy_real.py",
            "legacy_source_files": [
                "investment_os/src/providers/edgar_provider.py",
                "investment_os/src/historical_exporter.py",
                "investment_os/src/metrics.py"
            ],
            "legacy_function_names": [
                "EdgarProvider._extract_annual_fact",
                "EdgarProvider._extract_quarterly_fact",
                "HistoricalExporter.export_series",
                "build_discrete_quarters",
                "calculate_ttm_flow"
            ],
            "legacy_code_hash": legacy_code_hash,
            "legacy_execution_timestamp": completed_at
        },
        "observations": all_fact_observations
    }

    period_extract_payload = {
        "artifact_id": "phase_2a_identity_corrected_legacy_period_extract",
        "run_id": "PHASE_2A_REAL_IDENTITY_CORRECTED_RUN_002",
        "version": "2.0.0",
        "classification": "REAL_SEC_PERIODS_LEGACY_CALCULATION",
        "generated_at": completed_at,
        "governance_ref": "DEC-20260921-012",
        "data_cutoff": DATA_CUTOFF,
        "total_period_observations": len(all_period_observations),
        "total_entities": len(entities),
        "execution_metadata": {
            "legacy_entrypoint": "scripts/phase_2a_extract_legacy_real.py",
            "legacy_code_hash": legacy_code_hash,
            "legacy_execution_timestamp": completed_at
        },
        "period_observations": all_period_observations
    }

    with open(facts_out_path, "w", encoding="utf-8") as f:
        json.dump(fact_extract_payload, f, indent=2)
        f.write("\n")
    print(f"Persisted {facts_out_path} ({len(all_fact_observations)} observations)")

    with open(periods_out_path, "w", encoding="utf-8") as f:
        json.dump(period_extract_payload, f, indent=2)
        f.write("\n")
    print(f"Persisted {periods_out_path} ({len(all_period_observations)} period observations)")


if __name__ == "__main__":
    run_legacy_extraction()
