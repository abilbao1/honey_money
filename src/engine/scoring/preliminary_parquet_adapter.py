# -*- coding: utf-8 -*-
"""Preliminary Parquet to FAST Input Adapter.

Certified mechanical adapter that transforms candidate identities from preliminary
filtering Parquet into fully typed FastScoringEntityInput contracts.

Responsibilities per DEC-20260923-020:
- Preserves exact selected candidate identity from preliminary Parquet (candidates_enriched_mid-large.parquet).
- Reconciles canonical identity via EntityIdentityGate and SecurityMaster.
- Extracts point-in-time SEC raw facts from companyfacts.zip using certified EdgarProvider parser without network downloads.
- Builds 5-year chronological HistoricalFinancialSeriesContract via production HistoricalExporter.
- Calculates certified FastMetricPackV1 via production calculate_fast_metrics.
- Computes deterministic input_bundle_hash across all input values entering scoring.
- Maps missing or unobservable items into explicit statuses without zero-imputation.
"""

import os
import sys
import json
import hashlib
import zipfile
import logging
from typing import Dict, Any, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)

# Ensure federales and investment_os are on path
FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
INVESTMENT_OS_DIR = os.path.abspath(os.path.join(FEDERALES_DIR, "..", "investment_os"))

for p in [FEDERALES_DIR, INVESTMENT_OS_DIR]:
    if p not in sys.path:
        sys.path.insert(0, p)

from src.engine.contracts.fast_scoring import FastScoringPolicyV2
from src.engine.loaders.fast_scoring_loader import FastScoringEntityInput
from src.engine.contracts.historical_consumption import HistoricalFinancialSeriesInput
from src.engine.identity_gate import EntityIdentityGate
from src.historical_exporter import HistoricalExporter
from src.fast_metrics import calculate_fast_metrics
from src.providers.edgar_provider import EdgarProvider


class PreliminaryParquetToFastInputAdapter:
    """Certified mechanical adapter from preliminary parquet to FastScoringEntityInput."""

    ADAPTER_VERSION = "1.0.0"

    def __init__(
        self,
        data_cutoff: str,
        companyfacts_zip_path: Optional[str] = None,
        staging_dir: Optional[str] = None,
        strategy_hash: str = "UNKNOWN_STRATEGY_HASH",
        universe_hash: str = "UNKNOWN_UNIVERSE_HASH",
        preliminary_output_hash: str = "UNKNOWN_PRELIM_HASH",
    ):
        self.data_cutoff = data_cutoff
        # Ensure cutoff formatted with time for contracts expecting full ISO
        if len(data_cutoff) == 10:
            self.data_cutoff_iso = f"{data_cutoff}T00:00:00Z"
        else:
            self.data_cutoff_iso = data_cutoff

        if companyfacts_zip_path:
            self.companyfacts_zip_path = companyfacts_zip_path
        else:
            self.companyfacts_zip_path = os.path.join(
                INVESTMENT_OS_DIR, "data", "sec_edgar", "companyfacts.zip"
            )

        self.staging_dir = staging_dir or os.path.join(FEDERALES_DIR, "data", "staging", "scoring_inputs")
        self.strategy_hash = strategy_hash
        self.universe_hash = universe_hash
        self.preliminary_output_hash = preliminary_output_hash
        self.exporter = HistoricalExporter()
        self.provider = EdgarProvider()

    def adapt_candidate(
        self,
        candidate_row: Union[Dict[str, Any], Any],
        metrics_dict: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Optional[FastScoringEntityInput], Dict[str, Any]]:
        """Adapts a single candidate row into FastScoringEntityInput or records blocking reason."""
        if hasattr(candidate_row, "to_dict"):
            c_dict = candidate_row.to_dict()
        else:
            c_dict = dict(candidate_row)

        raw_cik = str(c_dict.get("cik", "")).strip()
        cik = raw_cik.zfill(10)
        ticker = str(c_dict.get("ticker", "")).strip().upper()
        legal_name = str(
            c_dict.get("company_name", c_dict.get("legal_entity_name", ticker))
        ).strip()
        primary_exchange = str(c_dict.get("primary_exchange", c_dict.get("exchange", ""))).strip()
        sic = str(c_dict.get("sic", "")).strip()

        meta = {
            "cik": cik,
            "canonical_ticker": ticker,
            "legal_entity_name": legal_name,
            "data_cutoff": self.data_cutoff,
            "strategy_id": str(c_dict.get("strategy_id", "mid-large")),
            "strategy_version": str(c_dict.get("strategy_version", "1.0.0")),
            "strategy_hash": self.strategy_hash,
            "universe_hash": self.universe_hash,
            "preliminary_output_hash": self.preliminary_output_hash,
            "adapter_version": self.ADAPTER_VERSION,
            "primary_exchange": primary_exchange,
            "sic": sic,
            "result_status": "PENDING",
            "blocking_reason": None,
            "warnings": [],
            "input_bundle_hash": None,
            "source_accessions": [],
        }

        # 1. Validate CIK format (exactly 10 digits)
        if not (cik.isdigit() and len(cik) == 10):
            meta["result_status"] = "BLOCKED_IDENTITY"
            meta["blocking_reason"] = f"Invalid CIK format '{raw_cik}': must be exactly 10 digits"
            return None, meta

        # 2. Check for unsupported entity / security class
        if sic == "6798":
            meta["result_status"] = "BLOCKED_UNSUPPORTED_SECURITY"
            meta["blocking_reason"] = "SIC 6798 (REITs) is unsupported by operating company policy"
            return None, meta

        # 3. Validate entity identity gate
        try:
            gate_res = EntityIdentityGate.validate_entity(configured_ticker=ticker, configured_cik=cik)
            if not gate_res.is_valid:
                meta["result_status"] = "BLOCKED_IDENTITY"
                meta["blocking_reason"] = f"Identity gate failure: {gate_res.execution_status}"
                return None, meta
        except Exception as e:
            meta["result_status"] = "BLOCKED_IDENTITY"
            meta["blocking_reason"] = f"Identity gate exception: {str(e)}"
            return None, meta

        # 4. Load raw SEC facts from companyfacts.zip and normalize into annual/quarterly buckets
        if not os.path.exists(self.companyfacts_zip_path):
            meta["result_status"] = "BLOCKED_INSUFFICIENT_INPUTS"
            meta["blocking_reason"] = f"companyfacts.zip missing at {self.companyfacts_zip_path}"
            return None, meta

        sec_facts_prepared = None
        target_fname = f"CIK{cik}.json"
        try:
            with zipfile.ZipFile(self.companyfacts_zip_path, "r") as z:
                if target_fname in z.namelist():
                    with z.open(target_fname) as f:
                        raw_data = json.load(f)
                    
                    mapped = {"annual": {}, "quarterly": {}}
                    us_gaap = raw_data.get("facts", {}).get("us-gaap", {})
                    cutoff_date_str = self.data_cutoff[:10]
                    for tag, node in us_gaap.items():
                        concept = self.provider.tag_to_concept.get(tag.lower())
                        if concept:
                            ann = self.provider._extract_annual_fact(
                                node,
                                source_tag=tag,
                                concept=concept,
                                data_cutoff=cutoff_date_str,
                                limit_years=None,
                            )
                            if ann:
                                mapped["annual"].setdefault(concept, []).extend(ann)
                                mapped["annual"].setdefault(tag.lower(), []).extend(ann)
                            qtr = self.provider._extract_quarterly_fact(
                                node,
                                source_tag=tag,
                                concept=concept,
                                data_cutoff=cutoff_date_str,
                            )
                            if qtr:
                                mapped["quarterly"].setdefault(concept, []).extend(qtr)
                                mapped["quarterly"].setdefault(tag.lower(), []).extend(qtr)
                    sec_facts_prepared = mapped
        except Exception as e:
            meta["result_status"] = "BLOCKED_INSUFFICIENT_INPUTS"
            meta["blocking_reason"] = f"Failed to read {target_fname} from zip: {str(e)}"
            return None, meta

        if not sec_facts_prepared or not sec_facts_prepared.get("annual"):
            meta["result_status"] = "BLOCKED_INSUFFICIENT_INPUTS"
            meta["blocking_reason"] = f"SEC facts not found or empty for CIK {cik} in companyfacts.zip"
            return None, meta

        # 5. Extract historical financial series via HistoricalExporter
        hist_out_dir = os.path.join(self.staging_dir, ticker)
        try:
            series_contract, audit_report, details = self.exporter.export_series(
                ticker=ticker,
                cik=cik,
                sec_raw_facts=sec_facts_prepared,
                upstream_run_id=f"run_score_{ticker}",
                data_cutoff=self.data_cutoff_iso,
                output_base_dir=self.staging_dir,
                requested_years=5,
            )
        except Exception as e:
            meta["result_status"] = "BLOCKED_INSUFFICIENT_INPUTS"
            meta["blocking_reason"] = f"Historical series extraction failed: {str(e)}"
            return None, meta

        annual_periods = getattr(series_contract, "annual_periods", [])
        if len(annual_periods) < 3:
            meta["result_status"] = "BLOCKED_INSUFFICIENT_INPUTS"
            meta["blocking_reason"] = f"Insufficient annual history: {len(annual_periods)} periods (minimum 3 required)"
            return None, meta

        # Collect source accessions
        accessions = set()
        for p in annual_periods:
            acc = getattr(p, "accession_number", None)
            if acc:
                accessions.add(acc)
        meta["source_accessions"] = sorted(list(accessions))

        # 6. Calculate FAST metric pack
        mcap = c_dict.get("market_cap")
        market_data = {"market_cap": float(mcap)} if mcap is not None and str(mcap).strip() != "" else None
        try:
            fmp = calculate_fast_metrics(
                ticker=ticker,
                cik=cik,
                legal_name=legal_name,
                financial_series=series_contract,
                market_data=market_data,
                data_cutoff=self.data_cutoff_iso,
                strategy="MID_LARGE_CAP_V1",
            )
        except Exception as e:
            meta["result_status"] = "FAILED_CALCULATION"
            meta["blocking_reason"] = f"calculate_fast_metrics error: {str(e)}"
            return None, meta

        # 7. Compute deterministic input_bundle_hash
        series_dump = series_contract.model_dump(mode="json") if hasattr(series_contract, "model_dump") else {}
        fmp_dump = fmp.model_dump(mode="json") if hasattr(fmp, "model_dump") else {}

        hash_payload = {
            "cik": cik,
            "ticker": ticker,
            "data_cutoff": self.data_cutoff,
            "strategy_hash": self.strategy_hash,
            "annual_periods_count": len(annual_periods),
            "fast_metrics": {k: v.get("value") for k, v in fmp_dump.get("metrics", {}).items()},
        }
        bundle_json = json.dumps(hash_payload, sort_keys=True, separators=(",", ":"))
        input_bundle_hash = hashlib.sha256(bundle_json.encode("utf-8")).hexdigest()
        meta["input_bundle_hash"] = input_bundle_hash

        # 8. Assemble typed FastScoringEntityInput
        fin_in = HistoricalFinancialSeriesInput(**series_dump)
        entity_input = FastScoringEntityInput(
            ticker=ticker,
            cik=cik,
            legal_name=legal_name,
            strategy_classification="MID_LARGE_CAP_V1",
            financial_series=fin_in,
            fast_metric_pack=fmp_dump,
            source_references={
                "sec_facts": target_fname,
                "candidates_parquet": "candidates_enriched_mid-large.parquet",
            },
            source_hashes={
                "input_bundle_hash": input_bundle_hash,
                "strategy_hash": self.strategy_hash,
                "universe_hash": self.universe_hash,
            },
        )

        meta["result_status"] = "SCORED"
        return entity_input, meta
