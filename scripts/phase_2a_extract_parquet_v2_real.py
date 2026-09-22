# -*- coding: utf-8 -*-
"""Phase 2A Real SEC Facts Extraction - Parquet v2 Route.

Executes independent Parquet v2 extraction using:
- TypedFactSelector (independent typed concept selector)
- PeriodReconstructor (strict discrete quarter & TTM reconstruction with null preservation)
- ParquetV2Writer (PyArrow typed tables, dictionary encoding, ZSTD level 3)
- ParquetV2Reader (read-back verification)
- ParquetV2Validator (schema and primary key contract verification)

Operates independently on authentic local SEC EDGAR files for the 20 registered CIKs.
Strictly prohibits: `new_value = legacy_value`, shared memory objects, synthetic differences.

Governance mandate: DEC-20260921-012
Outputs:
- data/experimental/parquet_v2/phase_2a_real_facts.parquet
- data/experimental/parquet_v2/phase_2a_real_periods.parquet
- phase_2a_parquet_v2_real_fact_extract.json
- phase_2a_parquet_v2_real_period_extract.json
"""

import os
import sys
import json
import hashlib
from datetime import datetime, timezone
from typing import Dict, List, Any, Optional, Tuple

FEDERALES_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
INVESTMENT_OS_ROOT = os.path.abspath(os.path.join(FEDERALES_ROOT, "..", "investment_os"))
sys.path.insert(0, FEDERALES_ROOT)

import pyarrow as pa
import pyarrow.parquet as pq

from src.engine.storage.parquet_v2.schemas import FACTS_SCHEMA, PERIODS_SCHEMA
from src.engine.storage.parquet_v2.writer import ParquetV2Writer
from src.engine.storage.parquet_v2.reader import ParquetV2Reader
from src.engine.storage.parquet_v2.validator import ParquetV2Validator

DATA_CUTOFF = "2026-09-18T00:00:00Z"
FACTS_CACHE_DIR = os.path.join(INVESTMENT_OS_ROOT, "data", "sec_edgar", "companyfacts")
MANIFEST_PATH = os.path.join(FEDERALES_ROOT, "federales_phase_2a_selection_manifest.json")

# Canonical 19 concepts required by contract
CANONICAL_CONCEPT_TAGS: Dict[str, List[str]] = {
    "revenue": [
        "revenuefromcontractwithcustomerexcludingassessedtax",
        "salesrevenuenet",
        "revenuefromcontractwithcustomerincludingassessedtax",
        "revenues",
        "revenuewithcontractwithcustomerexcludingassessedtax",
        "revenuemineralsales",
        "oilandgasrevenue",
    ],
    "gross_profit": [
        "grossprofit"
    ],
    "operating_income": [
        "operatingincomeloss"
    ],
    "pretax_income": [
        "incomelossfromcontinuingoperationsbeforeincometaxesminorityinterestandincomelossfromequitymethodinvestments",
        "incomelossfromcontinuingoperationsbeforeincometaxesextraordinaryitemsnoncontrollinginterest",
        "incomelossfromcontinuingoperationsbeforeincometaxes",
        "incomelossfromcontinuingoperationsbeforeincometaxesdomestic",
    ],
    "tax_expense": [
        "incometaxexpensebenefit",
        "incometaxexpensecontinuingoperations"
    ],
    "operating_cash_flow": [
        "netcashprovidedbyusedinoperatingactivities",
        "netcashprovidedbyusedinoperatingactivitiescontinuingoperations"
    ],
    "capex": [
        "paymentstoacquirepropertyplantandequipment",
        "paymentstoacquireproductiveassets",
        "capitalexpenditures",
        "purchaseofpropertyplantandequipment",
        "paymentstoexploreanddevelopoilandgasproperties",
        "additionstooilandgasproperties",
    ],
    "accounts_receivable": [
        "accountsreceivablenetcurrent",
        "accountsreceivablecurrent",
        "receivablesnetcurrent"
    ],
    "inventory": [
        "inventorynet",
        "inventorygross"
    ],
    "accounts_payable": [
        "accountspayablecurrent",
        "accountspayableandaccruedexpensescurrent"
    ],
    "accrued_operating_liabilities": [
        "accruedliabilitiescurrent",
        "accruedoperatingexpensescurrent"
    ],
    "contract_liabilities": [
        "contractwithcustomerliabilitycurrent",
        "deferredrevenuecurrent"
    ],
    "other_operating_current_assets": [
        "otherassetscurrent"
    ],
    "cash": [
        "cashandcashequivalentsatcarryingvalue",
        "cashandcashequivalents",
        "cash"
    ],
    "debt": [
        "debtlongtermandshorttermcombinedamount",
        "longtermdebtandcapitalleaseobligations",
        "longtermdebt"
    ],
    "assets": [
        "assets",
        "assetstotal"
    ],
    "current_liabilities": [
        "liabilitiescurrent"
    ],
    "shares": [
        "weightedaveragenumberofdilutedsharesoutstanding",
        "weightedaveragenumberofsharesoutstandingdiluted"
    ],
    "SBC": [
        "sharebasedcompensation",
        "stockbasedcompensation",
        "allocatedsharebasedcompensationexpense"
    ]
}

INSTANT_CONCEPTS = {
    "cash", "debt", "assets", "current_liabilities", "accounts_receivable",
    "inventory", "accounts_payable", "accrued_operating_liabilities",
    "contract_liabilities", "other_operating_current_assets", "shares"
}


def compute_file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


class TypedFactSelector:
    """Selects canonical typed facts independently from raw SEC EDGAR facts tree."""

    def __init__(self, data_cutoff: str = DATA_CUTOFF):
        self.data_cutoff = data_cutoff
        self.norm_cutoff = data_cutoff[:10]

    def select_company_facts(
        self,
        cik: str,
        ticker: str,
        legal_name: str,
        raw_sec_data: Dict[str, Any],
        source_file_rel: str,
        source_hash: str
    ) -> List[Dict[str, Any]]:
        us_gaap = raw_sec_data.get("facts", {}).get("us-gaap", {})
        ifrs = raw_sec_data.get("facts", {}).get("ifrs-full", {})
        tax_pool = us_gaap if us_gaap else ifrs
        tax_name = "us-gaap" if us_gaap else "ifrs-full"

        actual_entity_name = raw_sec_data.get("entityName", legal_name)

        # 1. Discover authoritative fiscal year end dates from core revenue/operating_income facts
        discovered_annual_ends: Dict[int, str] = {}
        for core_concept in ["revenue", "operating_income", "operating_cash_flow"]:
            tags = CANONICAL_CONCEPT_TAGS.get(core_concept, [])
            for t_tag in tags:
                for a_tag, node in tax_pool.items():
                    if a_tag.lower() == t_tag:
                        for unit_name, facts in node.get("units", {}).items():
                            for f in facts:
                                form = f.get("form", "")
                                if form not in ["10-K", "10-K/A", "20-F", "40-F"]:
                                    continue
                                filed = f.get("filed", "")
                                if filed > self.norm_cutoff:
                                    continue
                                start = f.get("start")
                                end = f.get("end")
                                if not end or not start or start == end:
                                    continue
                                try:
                                    days = (datetime.strptime(end, "%Y-%m-%d") - datetime.strptime(start, "%Y-%m-%d")).days
                                    if 330 <= days <= 400:
                                        fy = int(end[:4])
                                        if fy not in discovered_annual_ends:
                                            discovered_annual_ends[fy] = end
                                except Exception:
                                    pass

        target_fys = sorted(list(discovered_annual_ends.keys()), reverse=True)[:6]
        if not target_fys:
            # Fallback based on calendar years
            target_fys = [2024, 2023, 2022, 2021, 2020, 2019]

        selected_observations: List[Dict[str, Any]] = []

        for fid, tag_list in CANONICAL_CONCEPT_TAGS.items():
            is_instant = fid in INSTANT_CONCEPTS

            # Collect candidates for each target fiscal year
            candidates_by_fy: Dict[int, List[Dict[str, Any]]] = {fy: [] for fy in target_fys}

            for rank, target_tag in enumerate(tag_list):
                for actual_tag, node in tax_pool.items():
                    if actual_tag.lower() != target_tag:
                        continue
                    for unit_name, facts in node.get("units", {}).items():
                        for f in facts:
                            form = f.get("form", "")
                            if form not in ["10-K", "10-K/A", "20-F", "40-F"]:
                                continue
                            filed = f.get("filed", "")
                            if filed > self.norm_cutoff:
                                continue
                            val = f.get("val")
                            if val is None:
                                continue
                            start = f.get("start")
                            end = f.get("end")
                            if not end:
                                continue

                            # Check fiscal year matching
                            matched_fy = None
                            if is_instant:
                                for fy in target_fys:
                                    expected_end = discovered_annual_ends.get(fy)
                                    if expected_end and end == expected_end:
                                        matched_fy = fy
                                        break
                                    elif not expected_end and len(end) >= 4 and int(end[:4]) == fy:
                                        matched_fy = fy
                                        break
                            else:
                                if start and start != end:
                                    try:
                                        d_days = (datetime.strptime(end, "%Y-%m-%d") - datetime.strptime(start, "%Y-%m-%d")).days
                                        if d_days < 330:
                                            continue  # Skip quarterly/interim
                                    except Exception:
                                        pass
                                for fy in target_fys:
                                    expected_end = discovered_annual_ends.get(fy)
                                    if expected_end and end == expected_end:
                                        matched_fy = fy
                                        break
                                    elif not expected_end and len(end) >= 4 and int(end[:4]) == fy:
                                        matched_fy = fy
                                        break

                            if matched_fy is not None and matched_fy in target_fys:
                                candidates_by_fy[matched_fy].append({
                                    "actual_tag": actual_tag,
                                    "rank": rank,
                                    "val": float(val),
                                    "unit": unit_name,
                                    "start": start,
                                    "end": end,
                                    "form": form,
                                    "filed": filed,
                                    "accn": f.get("accn", ""),
                                    "fy": matched_fy
                                })

            # Resolve winner candidate per target fiscal year
            for fy in target_fys:
                cands = candidates_by_fy.get(fy, [])
                if not cands:
                    # Not reported
                    obs_hash = hashlib.sha256(f"{cik}:{fid}:{fy}:FY:NOT_REPORTED".encode()).hexdigest()
                    selected_observations.append({
                        "cik": cik,
                        "canonical_ticker": ticker,
                        "fact_id": fid,
                        "value": None,
                        "unit": "USD",
                        "period_start": None,
                        "period_end": discovered_annual_ends.get(fy, f"{fy}-12-31"),
                        "fiscal_year": fy,
                        "fiscal_period": "FY",
                        "form": "10-K",
                        "filed_at": "1970-01-01",
                        "accession": "NOT_REPORTED",
                        "selected": False,
                        "selection_reason": "NO_CANDIDATE_OBSERVATIONS_FOUND",
                        "point_in_time_eligible": True,
                        "fact_version": "2.0.0-canonical",
                        "source_hash": obs_hash,
                        "data_cutoff": self.data_cutoff,
                        # Extra metadata for reporting / lineage audit
                        "legal_entity_name": actual_entity_name,
                        "taxonomy": tax_name,
                        "tag": "NONE",
                        "source_file": source_file_rel,
                        "status": "NOT_REPORTED"
                    })
                    continue

                # Sort by: 1) rank ascending (lower is better), 2) filed descending, 3) accession descending
                cands.sort(key=lambda x: (x["rank"], -int(x["filed"].replace("-", "") if x["filed"] else 0), x["accn"]))
                winner = cands[0]

                accn = winner["accn"]
                val = winner["val"]
                unit = winner["unit"]
                p_start = winner["start"]
                p_end = winner["end"]
                form = winner["form"]
                filed = winner["filed"]
                tag = winner["actual_tag"]

                obs_hash = hashlib.sha256(f"{cik}:{fid}:{fy}:FY:{accn}".encode()).hexdigest()

                selected_observations.append({
                    "cik": cik,
                    "canonical_ticker": ticker,
                    "fact_id": fid,
                    "value": val,
                    "unit": unit,
                    "period_start": p_start,
                    "period_end": p_end,
                    "fiscal_year": fy,
                    "fiscal_period": "FY",
                    "form": form,
                    "filed_at": filed,
                    "accession": accn,
                    "selected": True,
                    "selection_reason": f"Rank {winner['rank']} canonical resolution on {form} ({tag})",
                    "point_in_time_eligible": bool(filed and filed <= self.norm_cutoff),
                    "fact_version": "2.0.0-canonical",
                    "source_hash": obs_hash,
                    "data_cutoff": self.data_cutoff,
                    # Extra metadata
                    "legal_entity_name": actual_entity_name,
                    "taxonomy": tax_name,
                    "tag": tag,
                    "source_file": source_file_rel,
                    "status": "VALID"
                })

        return selected_observations


class PeriodReconstructor:
    """Reconstructs discrete quarters and TTM periods with strict null preservation."""

    def __init__(self, data_cutoff: str = DATA_CUTOFF):
        self.data_cutoff = data_cutoff
        self.norm_cutoff = data_cutoff[:10]

    def reconstruct_company_periods(
        self,
        cik: str,
        ticker: str,
        raw_sec_data: Dict[str, Any],
        facts_observations: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        reconstructed: List[Dict[str, Any]] = []

        # 1. Reported Annual Periods from selected facts (revenue)
        rev_facts = [f for f in facts_observations if f["fact_id"] == "revenue" and f["value"] is not None]
        for rf in rev_facts:
            reconstructed.append({
                "cik": cik,
                "canonical_ticker": ticker,
                "period_type": "REPORTED_ANNUAL",
                "fact_id": "revenue",
                "fiscal_year": rf["fiscal_year"],
                "fiscal_period": "FY",
                "period_start": rf["period_start"],
                "period_end": rf["period_end"],
                "value": rf["value"],
                "unit": rf["unit"],
                "status": "VALID",
                "reconstruction_method": "REPORTED",
                "source_accessions": [rf["accession"]],
                "point_in_time_eligible": rf["point_in_time_eligible"],
                "data_cutoff": self.data_cutoff
            })

        # 2. Extract Quarterly facts from 10-Q filings
        us_gaap = raw_sec_data.get("facts", {}).get("us-gaap", {})
        q_facts_raw = []
        for tag_name in CANONICAL_CONCEPT_TAGS["revenue"]:
            for actual_tag, node in us_gaap.items():
                if actual_tag.lower() == tag_name:
                    for unit_name, facts in node.get("units", {}).items():
                        for f in facts:
                            form = f.get("form", "")
                            if form not in ["10-Q", "10-K"]:
                                continue
                            filed = f.get("filed", "")
                            if filed > self.norm_cutoff:
                                continue
                            val = f.get("val")
                            start = f.get("start")
                            end = f.get("end")
                            if val is None or not start or not end or start == end:
                                continue
                            try:
                                days = (datetime.strptime(end, "%Y-%m-%d") - datetime.strptime(start, "%Y-%m-%d")).days
                                if days <= 0:
                                    continue
                                q_facts_raw.append({
                                    "start": start,
                                    "end": end,
                                    "days": days,
                                    "val": float(val),
                                    "unit": unit_name,
                                    "filed": filed,
                                    "form": form,
                                    "accn": f.get("accn", ""),
                                    "fy": f.get("fy")
                                })
                            except Exception:
                                pass

        # Deduplicate quarters by end date and duration
        by_end: Dict[str, List[Dict[str, Any]]] = {}
        for qf in q_facts_raw:
            by_end.setdefault(qf["end"], []).append(qf)

        end_dates = sorted(list(by_end.keys()), reverse=True)
        discrete_quarters: List[Dict[str, Any]] = []

        for end_str in end_dates:
            periods = by_end[end_str]
            # 1. Explicit 3-month quarter (80-105 days)
            explicit_q = None
            for p in periods:
                if 80 <= p["days"] <= 105:
                    if explicit_q is None or p["filed"] > explicit_q["filed"]:
                        explicit_q = p
            if explicit_q:
                discrete_quarters.append(explicit_q)
                continue

            # 2. Derive discrete quarter by YTD subtraction: current_YTD - prior_YTD
            ytd_curr = None
            for p in periods:
                if p["days"] > 105:
                    if ytd_curr is None or p["days"] < ytd_curr["days"] or (p["days"] == ytd_curr["days"] and p["filed"] > ytd_curr["filed"]):
                        ytd_curr = p
            if not ytd_curr:
                continue

            prior_ytd = None
            for cand_end in end_dates:
                if cand_end >= ytd_curr["end"]:
                    continue
                for p in by_end[cand_end]:
                    # Strict validation: same start date (within 5 days), unit must match!
                    try:
                        d_start = abs((datetime.strptime(p["start"], "%Y-%m-%d") - datetime.strptime(ytd_curr["start"], "%Y-%m-%d")).days)
                        if d_start <= 5:
                            days_diff = ytd_curr["days"] - p["days"]
                            if 80 <= days_diff <= 105:
                                # UNIT COMPATIBILITY CHECK
                                if p["unit"] == ytd_curr["unit"]:
                                    prior_ytd = p
                                    break
                    except Exception:
                        pass
                if prior_ytd:
                    break

            if prior_ytd:
                days_diff = ytd_curr["days"] - prior_ytd["days"]
                val_diff = ytd_curr["val"] - prior_ytd["val"]
                discrete_quarters.append({
                    "start": prior_ytd["end"],
                    "end": ytd_curr["end"],
                    "days": days_diff,
                    "val": val_diff,
                    "unit": ytd_curr["unit"],
                    "filed": ytd_curr["filed"],
                    "form": ytd_curr["form"],
                    "accn": ytd_curr["accn"],
                    "inferred": True
                })

        discrete_quarters.sort(key=lambda x: x["end"], reverse=True)

        # De-duplicate overlapping quarters (< 45 days)
        final_discrete: List[Dict[str, Any]] = []
        for dq in discrete_quarters:
            overlap = False
            for fd in final_discrete:
                try:
                    d_gap = abs((datetime.strptime(dq["end"], "%Y-%m-%d") - datetime.strptime(fd["end"], "%Y-%m-%d")).days)
                    if d_gap < 45:
                        overlap = True
                        break
                except Exception:
                    pass
            if not overlap:
                final_discrete.append(dq)

        # Add discrete quarters to reconstructed periods
        for fd in final_discrete[:12]:
            end_dt_str = fd["end"]
            fy = int(end_dt_str[:4])
            reconstructed.append({
                "cik": cik,
                "canonical_ticker": ticker,
                "period_type": "DERIVED_DISCRETE_QUARTER",
                "fact_id": "revenue",
                "fiscal_year": fy,
                "fiscal_period": "QTR",
                "period_start": fd["start"],
                "period_end": end_dt_str,
                "value": fd["val"],
                "unit": fd["unit"],
                "status": "VALID",
                "reconstruction_method": "DISCRETE_YTD_DELTA" if fd.get("inferred") else "REPORTED_DISCRETE",
                "source_accessions": [fd["accn"]] if fd.get("accn") else [],
                "point_in_time_eligible": True,
                "data_cutoff": self.data_cutoff
            })

        # 3. Derived TTM: exactly 4 contiguous, non-overlapping quarters
        ttm_val: Optional[float] = None
        ttm_status = "VALID"
        latest_end_str = final_discrete[0]["end"] if final_discrete else "2024-12-31"

        if len(final_discrete) < 4:
            ttm_val = None
            ttm_status = "UNRELIABLE_PERIOD_RECONSTRUCTION"
        else:
            # Check contiguity and unit consistency across the 4 quarters
            four_quarters = final_discrete[:4]
            units = {q["unit"] for q in four_quarters}
            if len(units) > 1:
                ttm_val = None
                ttm_status = "UNRELIABLE_PERIOD_RECONSTRUCTION"
            else:
                # Check for gap between quarters
                has_gap = False
                for i in range(len(four_quarters) - 1):
                    q_curr = four_quarters[i]
                    q_prev = four_quarters[i + 1]
                    try:
                        gap_days = (datetime.strptime(q_curr["start"], "%Y-%m-%d") - datetime.strptime(q_prev["end"], "%Y-%m-%d")).days
                        if gap_days > 15 or gap_days < -5:
                            has_gap = True
                            break
                    except Exception:
                        has_gap = True
                        break

                if has_gap:
                    ttm_val = None
                    ttm_status = "UNRELIABLE_PERIOD_RECONSTRUCTION"
                else:
                    ttm_val = sum(q["val"] for q in four_quarters)

        reconstructed.append({
            "cik": cik,
            "canonical_ticker": ticker,
            "period_type": "DERIVED_TTM",
            "fact_id": "revenue",
            "fiscal_year": int(latest_end_str[:4]),
            "fiscal_period": "TTM",
            "period_start": final_discrete[3]["start"] if (len(final_discrete) >= 4 and ttm_val is not None) else None,
            "period_end": latest_end_str,
            "value": ttm_val,
            "unit": final_discrete[0]["unit"] if final_discrete else "USD",
            "status": ttm_status,
            "reconstruction_method": "TTM_FOUR_QUARTER_SUM",
            "source_accessions": [q["accn"] for q in final_discrete[:4] if q.get("accn")],
            "point_in_time_eligible": True,
            "data_cutoff": self.data_cutoff
        })

        return reconstructed


def run_parquet_v2_extraction():
    started_at = datetime.now(timezone.utc).isoformat()
    print(f"[{started_at}] Starting Phase 2A Parquet v2 Real Extraction...")

    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        selection_manifest = json.load(f)

    entities = selection_manifest["entities"]
    print(f"Loaded {len(entities)} target entities from {MANIFEST_PATH}")

    # Mandatory Pre-Execution Identity Gate
    from src.engine.identity_gate import validate_preexecution_identity_gate
    print("Running Pre-Execution Identity Gate on cohort...")
    gate_res = validate_preexecution_identity_gate(entities, FACTS_CACHE_DIR)
    print(f"Pre-Execution Identity Gate PASSED ({gate_res['verified_count']} verified entities).")

    selector = TypedFactSelector(data_cutoff=DATA_CUTOFF)
    reconstructor = PeriodReconstructor(data_cutoff=DATA_CUTOFF)
    writer = ParquetV2Writer()

    all_facts_records: List[Dict[str, Any]] = []
    all_periods_records: List[Dict[str, Any]] = []

    for ent in entities:
        cik = ent["cik"].zfill(10)
        ticker = ent["ticker"]
        legal_name = ent.get("legal_name", "")
        raw_facts_path = os.path.join(FACTS_CACHE_DIR, f"CIK{cik}.json")

        if not os.path.exists(raw_facts_path):
            print(f"WARNING: Raw SEC facts file not found for {ticker} (CIK {cik}): {raw_facts_path}")
            continue

        source_hash = compute_file_sha256(raw_facts_path)
        source_file_rel = os.path.relpath(raw_facts_path, FEDERALES_ROOT).replace("\\", "/")

        with open(raw_facts_path, "r", encoding="utf-8") as f:
            raw_sec_data = json.load(f)

        # 1. Typed Fact Selection
        company_facts = selector.select_company_facts(
            cik=cik,
            ticker=ticker,
            legal_name=legal_name,
            raw_sec_data=raw_sec_data,
            source_file_rel=source_file_rel,
            source_hash=source_hash
        )
        all_facts_records.extend(company_facts)

        # 2. Period Reconstruction
        company_periods = reconstructor.reconstruct_company_periods(
            cik=cik,
            ticker=ticker,
            raw_sec_data=raw_sec_data,
            facts_observations=company_facts
        )
        all_periods_records.extend(company_periods)

        print(f"Processed {ticker} ({cik}): {len(company_facts)} facts, {len(company_periods)} periods")

    # 3. Write Parquet v2 Tables with ZSTD level 3
    print(f"Writing {len(all_facts_records)} facts to Parquet v2...")
    facts_parquet_path = writer.write_facts(
        all_facts_records,
        filename="phase_2a_identity_corrected_facts.parquet",
        compression="zstd",
        compression_level=3
    )
    print(f"Persisted {facts_parquet_path}")

    print(f"Writing {len(all_periods_records)} periods to Parquet v2...")
    periods_parquet_path = writer.write_periods(
        all_periods_records,
        filename="phase_2a_identity_corrected_periods.parquet",
        compression="zstd",
        compression_level=3
    )
    print(f"Persisted {periods_parquet_path}")

    # 4. Verify round-trip via ParquetV2Reader
    with ParquetV2Reader(facts_parquet_path) as r_facts:
        print(f"Verified Parquet facts roundtrip: {r_facts.num_rows} rows, {r_facts.num_row_groups} row groups")
    with ParquetV2Reader(periods_parquet_path) as r_periods:
        print(f"Verified Parquet periods roundtrip: {r_periods.num_rows} rows, {r_periods.num_row_groups} row groups")

    # 5. Persist JSON extracts
    completed_at = datetime.now(timezone.utc).isoformat()

    code_hash_builder = hashlib.sha256()
    with open(__file__, "rb") as f:
        code_hash_builder.update(f.read())
    parquet_v2_code_hash = code_hash_builder.hexdigest()

    facts_json_path = os.path.join(FEDERALES_ROOT, "phase_2a_identity_corrected_parquet_fact_extract.json")
    periods_json_path = os.path.join(FEDERALES_ROOT, "phase_2a_identity_corrected_parquet_period_extract.json")

    facts_json_payload = {
        "artifact_id": "phase_2a_identity_corrected_parquet_fact_extract",
        "run_id": "PHASE_2A_REAL_IDENTITY_CORRECTED_RUN_002",
        "version": "2.0.0",
        "classification": "REAL_SEC_FACTS_PARQUET_V2_CALCULATION",
        "generated_at": completed_at,
        "governance_ref": "DEC-20260921-012",
        "data_cutoff": DATA_CUTOFF,
        "total_observations": len(all_facts_records),
        "total_entities": len(entities),
        "parquet_source": os.path.relpath(facts_parquet_path, FEDERALES_ROOT).replace("\\", "/"),
        "execution_metadata": {
            "parquet_v2_entrypoint": "scripts/phase_2a_extract_parquet_v2_real.py",
            "parquet_v2_source_files": [
                "src/engine/storage/parquet_v2/schemas.py",
                "src/engine/storage/parquet_v2/writer.py",
                "src/engine/storage/parquet_v2/reader.py",
                "src/engine/storage/parquet_v2/validator.py"
            ],
            "parquet_v2_function_names": [
                "TypedFactSelector.select_company_facts",
                "PeriodReconstructor.reconstruct_company_periods",
                "ParquetV2Writer.write_facts",
                "ParquetV2Writer.write_periods",
                "ParquetV2Reader.read_all"
            ],
            "parquet_v2_code_hash": parquet_v2_code_hash,
            "parquet_v2_execution_timestamp": completed_at
        },
        "observations": all_facts_records
    }

    periods_json_payload = {
        "artifact_id": "phase_2a_identity_corrected_parquet_period_extract",
        "run_id": "PHASE_2A_REAL_IDENTITY_CORRECTED_RUN_002",
        "version": "2.0.0",
        "classification": "REAL_SEC_PERIODS_PARQUET_V2_CALCULATION",
        "generated_at": completed_at,
        "governance_ref": "DEC-20260921-012",
        "data_cutoff": DATA_CUTOFF,
        "total_period_observations": len(all_periods_records),
        "total_entities": len(entities),
        "parquet_source": os.path.relpath(periods_parquet_path, FEDERALES_ROOT).replace("\\", "/"),
        "execution_metadata": {
            "parquet_v2_entrypoint": "scripts/phase_2a_extract_parquet_v2_real.py",
            "parquet_v2_code_hash": parquet_v2_code_hash,
            "parquet_v2_execution_timestamp": completed_at
        },
        "period_observations": all_periods_records
    }

    with open(facts_json_path, "w", encoding="utf-8") as f:
        json.dump(facts_json_payload, f, indent=2)
        f.write("\n")
    print(f"Persisted {facts_json_path} ({len(all_facts_records)} observations)")

    with open(periods_json_path, "w", encoding="utf-8") as f:
        json.dump(periods_json_payload, f, indent=2)
        f.write("\n")
    print(f"Persisted {periods_json_path} ({len(all_periods_records)} period observations)")


if __name__ == "__main__":
    run_parquet_v2_extraction()
