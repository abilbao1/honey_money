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
import tempfile
import logging
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple, Union

logger = logging.getLogger(__name__)

# Ensure federales is on path
FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.engine.contracts.fast_scoring import FastScoringPolicyV2
from src.engine.loaders.fast_scoring_loader import FastScoringEntityInput
from src.engine.contracts.historical_consumption import HistoricalFinancialSeriesInput
from src.engine.identity_gate import EntityIdentityGate
from src.stage1.historical_exporter import HistoricalExporter
from src.stage1.fast_metrics import calculate_fast_metrics
from src.stage1.providers.edgar_provider import EdgarProvider
from src.engine.scoring.fast_distress_gate import FastDistressGate
from src.engine.scoring.fast_applicability_gate import FastApplicabilityGate
from src.engine.scoring.fast_gate_precedence import FastGatePrecedenceResolver, CombinedGateResolution
from src.stage1.accounting_integrity_extractor import SecAccountingIntegrityExtractor
from src.stage1.foreign_issuer_support import SUPPORTED_REPORTING_CURRENCIES
from src.stage1.run_directory_manager import RunDirectoryManager


class PreliminaryParquetToFastInputAdapter:
    """Certified mechanical adapter from preliminary parquet to FastScoringEntityInput."""

    ADAPTER_VERSION = "1.0.0"
    BALANCE_SHEET_TAXONOMY_VERSION = "1.0.0"

    BALANCE_SHEET_CONCEPT_PRECEDENCE = {
        "retained_earnings": ["RetainedEarningsAccumulatedDeficit", "RetainedEarningsUnappropriated"],
        "accounts_receivable": ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent"],
        "inventory": ["InventoryNet", "InventoryGross"],
        "accounts_payable": ["AccountsPayableCurrent", "AccountsPayableAndAccruedLiabilitiesCurrent"],
        "contract_liabilities": ["ContractWithCustomerLiabilityCurrent", "DeferredRevenueCurrent"],
        "accrued_operating_liabilities": [
            "AccruedLiabilitiesCurrent",
            "OtherAccruedLiabilitiesCurrent",
            "OtherLiabilitiesCurrent",
            "EmployeeRelatedLiabilitiesCurrent",
        ],
        "other_operating_current_assets": [
            "OtherAssetsCurrent",
            "PrepaidExpenseAndOtherAssetsCurrent",
        ],
    }

    BALANCE_SHEET_TAG_TO_CONCEPT = {
        tag.lower(): concept
        for concept, tags in BALANCE_SHEET_CONCEPT_PRECEDENCE.items()
        for tag in tags
    }

    @staticmethod
    def verify_six_period_series(annual_periods: List[Any], data_cutoff: str) -> Dict[str, Any]:
        """Validates 6-period historical series against canonical contract invariants."""
        def _get_field(obj: Any, key: str, default: Any = None) -> Any:
            if isinstance(obj, dict):
                return obj.get(key, default)
            return getattr(obj, key, default)

        # Invariant 0: Check for structural accounting standard and currency breaks across all periods received
        for p in annual_periods or []:
            break_flags = _get_field(p, "structural_break_flags", []) or []
            comp_stat = str(_get_field(p, "comparability_status", "") or "")
            if "ACCOUNTING_STANDARD_CHANGE_BREAK" in break_flags or comp_stat == "ACCOUNTING_STANDARD_CHANGE_BREAK":
                return {
                    "status": "ACCOUNTING_STANDARD_CHANGE_BREAK",
                    "observations_count": len(annual_periods),
                    "fiscal_years": [int(_get_field(x, "fiscal_year", 0) or 0) for x in annual_periods],
                    "invariants_passed": False,
                    "violations": ["Accounting standard changed within 6-period historical series"],
                }
            if "CURRENCY_CHANGE_BREAK" in break_flags or comp_stat == "CURRENCY_CHANGE_BREAK":
                return {
                    "status": "CURRENCY_CHANGE_BREAK",
                    "observations_count": len(annual_periods),
                    "fiscal_years": [int(_get_field(x, "fiscal_year", 0) or 0) for x in annual_periods],
                    "invariants_passed": False,
                    "violations": ["Reporting currency changed within 6-period historical series"],
                }

        if not annual_periods or len(annual_periods) < 6:
            return {
                "status": "INSUFFICIENT_HISTORY",
                "observations_count": len(annual_periods) if annual_periods else 0,
                "required_observations": 6,
                "transitions_count": max(0, len(annual_periods) - 1) if annual_periods else 0,
                "required_transitions": 5,
                "invariants_passed": False,
                "violations": ["Observations count < 6"],
            }

        sorted_periods = sorted(
            annual_periods,
            key=lambda p: int(_get_field(p, "fiscal_year", 0) or 0),
        )
        fys = [int(_get_field(p, "fiscal_year", 0) or 0) for p in sorted_periods]

        violations = []

        # Invariant 1: Fiscal years consecutive no gaps
        for i in range(1, len(fys)):
            if fys[i] - fys[i - 1] != 1:
                return {
                    "status": "NONCONTIGUOUS_HISTORY",
                    "observations_count": len(sorted_periods),
                    "fiscal_years": fys,
                    "invariants_passed": False,
                    "violations": [f"Gap detected between FY{fys[i-1]} and FY{fys[i]}"],
                }

        # Invariant 2: Period length 330 to 400 days
        # Invariant 3: Identical units across all periods
        # Invariant 4: No overlapping periods
        # Invariant 5: Filed at <= data_cutoff
        norm_cutoff = data_cutoff[:10]
        prev_end = None
        for p in sorted_periods:
            metrics = _get_field(p, "metrics", {}) or {}
            filed_dates = []
            if isinstance(metrics, dict):
                for m_val in metrics.values():
                    fd = _get_field(m_val, "filed_date", "")
                    if fd:
                        filed_dates.append(str(fd))
            filed = max(filed_dates) if filed_dates else ""
            if filed and filed[:10] > norm_cutoff:
                violations.append(f"Filed date {filed} > data_cutoff {norm_cutoff}")

            start_str = str(_get_field(p, "period_start_date", "") or "")
            end_str = str(_get_field(p, "period_end_date", "") or "")
            if start_str and end_str and len(start_str) >= 10 and len(end_str) >= 10:
                try:
                    d_days = (datetime.strptime(end_str[:10], "%Y-%m-%d") - datetime.strptime(start_str[:10], "%Y-%m-%d")).days
                    if d_days < 330 or d_days > 400:
                        violations.append(f"Period length {d_days} outside [330, 400] for {end_str}")
                except Exception:
                    pass

            if prev_end and start_str:
                if start_str < prev_end:
                    violations.append(f"Overlapping period: start {start_str} < prev_end {prev_end}")
            if end_str:
                prev_end = end_str

            # Check units: allow SUPPORTED_REPORTING_CURRENCIES with strict homogeneity
            primary_currency = None
            if isinstance(metrics, dict):
                for m_key, m_val in metrics.items():
                    val = _get_field(m_val, "value", None)
                    unit = _get_field(m_val, "unit", None)
                    if val is not None and unit:
                        if unit in ["shares", "PURE", "ratio", "pure"]:
                            continue
                        if unit not in SUPPORTED_REPORTING_CURRENCIES:
                            return {
                                "status": "UNIT_MISMATCH",
                                "observations_count": len(sorted_periods),
                                "fiscal_years": fys,
                                "invariants_passed": False,
                                "violations": [f"Non-homogenous unit '{unit}' for metric {m_key}"],
                            }
                        if primary_currency is None:
                            primary_currency = unit
                        elif unit != primary_currency:
                            return {
                                "status": "UNIT_MISMATCH",
                                "observations_count": len(sorted_periods),
                                "fiscal_years": fys,
                                "invariants_passed": False,
                                "violations": [f"Inconsistent currency in series: found '{primary_currency}' and '{unit}'"],
                            }

        if violations:
            return {
                "status": "SEMANTIC_BREAK",
                "observations_count": len(sorted_periods),
                "fiscal_years": fys,
                "invariants_passed": False,
                "violations": violations,
            }

        return {
            "status": "VALID_SIX_PERIOD_SERIES",
            "observations_count": len(sorted_periods),
            "fiscal_years": fys,
            "transitions_count": len(fys) - 1,
            "invariants_passed": True,
            "violations": [],
        }

    @staticmethod
    def calculate_working_capital_cash_inflow(annual_periods: List[Any]) -> List[Dict[str, Any]]:
        """Calculates canonical 6-component working capital cash inflow across annual transitions."""
        if not annual_periods or len(annual_periods) < 2:
            return []

        sorted_periods = sorted(
            annual_periods,
            key=lambda p: getattr(p, "fiscal_year", 0) if hasattr(p, "fiscal_year") else p.get("fiscal_year", 0),
        )

        def _get_val(period: Any, key: str) -> Optional[float]:
            metrics = getattr(period, "metrics", {}) if hasattr(period, "metrics") else period.get("metrics", {})
            obs = metrics.get(key)
            if obs is None:
                return None
            if hasattr(obs, "value"):
                return obs.value
            if isinstance(obs, dict):
                return obs.get("value")
            if isinstance(obs, (int, float)):
                return float(obs)
            return None

        deltas = []
        for i in range(1, len(sorted_periods)):
            p_prev = sorted_periods[i - 1]
            p_curr = sorted_periods[i]
            fy = getattr(p_curr, "fiscal_year", 0) if hasattr(p_curr, "fiscal_year") else p_curr.get("fiscal_year", 0)

            cl_curr, cl_prev = _get_val(p_curr, "contract_liabilities"), _get_val(p_prev, "contract_liabilities")
            ap_curr, ap_prev = _get_val(p_curr, "accounts_payable"), _get_val(p_prev, "accounts_payable")
            acc_curr, acc_prev = _get_val(p_curr, "accrued_operating_liabilities"), _get_val(p_prev, "accrued_operating_liabilities")
            ar_curr, ar_prev = _get_val(p_curr, "accounts_receivable"), _get_val(p_prev, "accounts_receivable")
            inv_curr, inv_prev = _get_val(p_curr, "inventory"), _get_val(p_prev, "inventory")
            oa_curr, oa_prev = _get_val(p_curr, "other_operating_current_assets"), _get_val(p_prev, "other_operating_current_assets")

            d_cl = round(cl_curr - cl_prev, 2) if (cl_curr is not None and cl_prev is not None) else None
            d_ap = round(ap_curr - ap_prev, 2) if (ap_curr is not None and ap_prev is not None) else None
            d_acc = round(acc_curr - acc_prev, 2) if (acc_curr is not None and acc_prev is not None) else None
            d_ar = round(ar_curr - ar_prev, 2) if (ar_curr is not None and ar_prev is not None) else None
            d_inv = round(inv_curr - inv_prev, 2) if (inv_curr is not None and inv_prev is not None) else None
            d_oa = round(oa_curr - oa_prev, 2) if (oa_curr is not None and oa_prev is not None) else None

            # All 6 components must be present for full canonical calculation
            if all(d is not None for d in [d_cl, d_ap, d_acc, d_ar, d_inv, d_oa]):
                wc_inflow = round(d_cl + d_ap + d_acc - d_ar - d_inv - d_oa, 2)
                status = "COMPLETE_WORKING_CAPITAL_COMPONENTS"
            else:
                wc_inflow = None
                status = "INCOMPLETE_WORKING_CAPITAL_COMPONENTS"

            deltas.append({
                "fiscal_year": fy,
                "period_end_date": getattr(p_curr, "period_end_date", "") if hasattr(p_curr, "period_end_date") else p_curr.get("period_end_date", ""),
                "status": status,
                "working_capital_cash_inflow": wc_inflow,
                "components": {
                    "delta_contract_liabilities": d_cl,
                    "delta_accounts_payable": d_ap,
                    "delta_accrued_operating_liabilities": d_acc,
                    "delta_receivables": d_ar,
                    "delta_inventory": d_inv,
                    "delta_other_operating_current_assets": d_oa,
                },
            })

        return deltas

    def __init__(
        self,
        data_cutoff: str,
        companyfacts_zip_path: Optional[str] = None,
        staging_dir: Optional[str] = None,
        strategy_hash: str = "UNKNOWN_STRATEGY_HASH",
        universe_hash: str = "UNKNOWN_UNIVERSE_HASH",
        preliminary_output_hash: str = "UNKNOWN_PRELIM_HASH",
        forbid_raw_sec_access: bool = False,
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
                FEDERALES_DIR, "data", "sec_edgar", "companyfacts.zip"
            )

        self.staging_dir = staging_dir or tempfile.mkdtemp(prefix="fast_adapter_staging_")
        self.strategy_hash = strategy_hash
        self.universe_hash = universe_hash
        self.preliminary_output_hash = preliminary_output_hash
        self.forbid_raw_sec_access = forbid_raw_sec_access
        self.exporter = HistoricalExporter()
        self._distress_provenance_cache: Dict[str, Dict[str, Any]] = {}
        self.provider = EdgarProvider()
        self.accounting_extractor = SecAccountingIntegrityExtractor() if not self.forbid_raw_sec_access else None

    def _evaluate_stage1_input_validity(
        self,
        c_dict: Dict[str, Any],
        cik: str,
        ticker: str,
    ) -> Tuple[bool, Optional[str]]:
        """Evaluates closed Stage 1 input validity contract BEFORE Identity/Applicability/Distress/FAST."""
        if not ticker:
            return False, "STAGE1_REQUIRED_INPUT_MISSING: ticker"

        def _clean_str(val: Any) -> Optional[str]:
            if val is None:
                return None
            if isinstance(val, float) and (val != val):  # NaN check
                return None
            s = str(val).strip()
            return s if s and s.lower() != "nan" and s.lower() != "none" else None

        def _clean_bool(val: Any) -> Optional[bool]:
            if val is None:
                return None
            if isinstance(val, float) and (val != val):
                return None
            if isinstance(val, bool):
                return val
            s = str(val).strip().lower()
            if s in ("true", "1"):
                return True
            if s in ("false", "0"):
                return False
            return None

        s1_status = _clean_str(c_dict.get("stage1_enrichment_status"))
        legacy_status = _clean_str(c_dict.get("enrichment_status"))
        is_valid = _clean_bool(c_dict.get("is_valid_for_analysis"))
        reconcil_status = _clean_str(c_dict.get("market_cap_reconciliation_status"))

        # 1. DEGRADED is never authorized as eligible in H2 (no closed non-blocking degraded list exists)
        if s1_status == "DEGRADED" or legacy_status == "DEGRADED":
            return False, "STAGE1_ENRICHMENT_DEGRADED_UNCONTRACTED"

        # 2. Explicit market_cap_reconciliation_status failure
        if reconcil_status in (
            "INSUFFICIENT_MULTI_CLASS_DATA",
            "STALE_OR_MISSING_POINT_IN_TIME_SHARES",
            "UNRECONCILED",
        ):
            return False, f"STAGE1_INVALID_FOR_ANALYSIS: {reconcil_status}"

        # 3. Canonical H2E stage1_enrichment_status present
        if s1_status is not None:
            if s1_status != "SUCCESS":
                return False, f"STAGE1_ENRICHMENT_FAILED: stage1_enrichment_status={s1_status}"
            if is_valid is False:
                return False, "STAGE1_INVALID_FOR_ANALYSIS"
            return True, None

        # 4. Legacy pre-H2E row where stage1_enrichment_status is absent
        if is_valid is False or (legacy_status is not None and legacy_status not in ("SUCCESS", "VALID")):
            # Check if legacy row failed solely due to pre-H2 split/share tag reconciliation
            raw_issues = c_dict.get("validation_issues")
            parsed_issues = []
            if isinstance(raw_issues, str) and raw_issues.strip():
                try:
                    parsed_issues = json.loads(raw_issues)
                except Exception:
                    parsed_issues = []
            elif isinstance(raw_issues, list):
                parsed_issues = raw_issues

            error_rules = [
                iss.get("rule_id")
                for iss in parsed_issues
                if isinstance(iss, dict) and iss.get("severity") == "ERROR"
            ]
            only_legacy_mcap_rules = (
                len(error_rules) > 0
                and all(r in ("VAL_MARKET_CAP_PRICE_SHARES", "VAL_MARKET_CAP_EXTERNAL") for r in error_rules)
            )
            cur_price = c_dict.get("current_price")
            if only_legacy_mcap_rules and cur_price is not None:
                try:
                    price_f = float(cur_price)
                    if price_f > 0 and os.path.exists(self.companyfacts_zip_path):
                        from src.stage1.metrics import calculate_edgar_metrics
                        sec_map = self.provider.process_company_facts_bulk(
                            [{"cik": cik, "symbol": ticker}],
                            data_cutoff=self.data_cutoff[:10],
                        )
                        if ticker in sec_map:
                            m_eval = calculate_edgar_metrics(
                                ticker,
                                sec_map[ticker],
                                {"price": price_f, "ticker": ticker},
                                data_cutoff=self.data_cutoff[:10],
                            )
                            m_stat = getattr(m_eval, "market_cap_reconciliation_status", "UNRECONCILED")
                            if m_stat in ("RECONCILED_SINGLE_CLASS", "RECONCILED_MULTI_CLASS_SUM"):
                                return True, None
                            return False, f"STAGE1_INVALID_FOR_ANALYSIS: {m_stat}"
                except Exception:
                    pass

            if legacy_status is not None and legacy_status not in ("SUCCESS", "VALID"):
                return False, f"STAGE1_ENRICHMENT_FAILED: enrichment_status={legacy_status}"
            return False, "STAGE1_INVALID_FOR_ANALYSIS"

        return True, None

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

        is_self_contained = (
            c_dict.get("is_self_contained_fast_input") is True
            or (c_dict.get("fast_input_row_sha256") is not None and str(c_dict.get("fast_input_row_sha256")).strip() != "")
        )

        if is_self_contained:
            raw_meta_json = c_dict.get("precomputed_meta_json")
            if raw_meta_json:
                if isinstance(raw_meta_json, str):
                    meta = json.loads(raw_meta_json)
                elif isinstance(raw_meta_json, dict):
                    meta = dict(raw_meta_json)
                else:
                    meta = {}
            else:
                meta = {}

            # Update dynamic fields if specified
            meta["adapter_version"] = self.ADAPTER_VERSION
            if self.data_cutoff and not meta.get("data_cutoff"):
                meta["data_cutoff"] = self.data_cutoff
            if self.strategy_hash != "UNKNOWN_STRATEGY_HASH":
                meta["strategy_hash"] = self.strategy_hash
            if self.universe_hash != "UNKNOWN_UNIVERSE_HASH":
                meta["universe_hash"] = self.universe_hash
            if self.preliminary_output_hash != "UNKNOWN_PRELIM_HASH":
                meta["preliminary_output_hash"] = self.preliminary_output_hash

            precomputed_status = c_dict.get("precomputed_result_status") or meta.get("result_status")
            fin_series_json = c_dict.get("financial_series_json")

            # Preserve H4 distress metadata from self-contained row
            for fld in (
                "distress_evidence_coverage",
                "distress_gate_result",
                "distress_lifecycle_status",
                "distress_evidence_ledger_json",
                "distress_snapshot_sha256",
            ):
                val = c_dict.get(fld)
                if val is not None and not (isinstance(val, float) and val != val):
                    meta[fld] = val
                elif fld not in meta and raw_meta_json and isinstance(raw_meta_json, dict) and fld in raw_meta_json:
                    rval = raw_meta_json[fld]
                    meta[fld] = rval if (rval is not None and not (isinstance(rval, float) and rval != rval)) else None
                else:
                    meta[fld] = None

            # Preserve H6 reporting profile, taxonomy, currency from self-contained row
            for fld in (
                "reporting_profile",
                "accounting_taxonomy",
                "reporting_currency",
            ):
                val = c_dict.get(fld)
                if val is not None and not (isinstance(val, float) and val != val) and val != "":
                    meta[fld] = val
                elif raw_meta_json and isinstance(raw_meta_json, dict) and raw_meta_json.get(fld):
                    meta[fld] = raw_meta_json[fld]
                elif fld not in meta:
                    meta[fld] = "DOMESTIC_SEC_FILER" if fld == "reporting_profile" else ("US_GAAP" if fld == "accounting_taxonomy" else "USD")

            if meta.get("reporting_profile") == "DOMESTIC_SEC_FILER" or not meta.get("reporting_profile"):
                if not hasattr(self, "_foreign_snapshot_cache"):
                    foreign_snap_path = os.path.join(FEDERALES_DIR, "data", "sec_edgar", "foreign_issuer_documentary_snapshot_v1.json")
                    if os.path.exists(foreign_snap_path):
                        try:
                            with open(foreign_snap_path, "r", encoding="utf-8") as f:
                                self._foreign_snapshot_cache = json.load(f).get("entities", {})
                        except Exception:
                            self._foreign_snapshot_cache = {}
                    else:
                        self._foreign_snapshot_cache = {}
                raw_cik_sc = str(c_dict.get("cik", meta.get("cik", ""))).strip()
                f_ent_sc = self._foreign_snapshot_cache.get(raw_cik_sc) or self._foreign_snapshot_cache.get(raw_cik_sc.zfill(10)) or self._foreign_snapshot_cache.get(raw_cik_sc.lstrip("0"))
                if f_ent_sc and f_ent_sc.get("issuer_reporting_profile") == "FOREIGN_PRIVATE_ISSUER":
                    meta["reporting_profile"] = "FOREIGN_PRIVATE_ISSUER"
                    meta["accounting_taxonomy"] = f_ent_sc.get("primary_accounting_standard") or "IFRS"
                    meta["reporting_currency"] = f_ent_sc.get("primary_reporting_currency") or "USD"

            if precomputed_status != "SCORED" or not fin_series_json:
                return None, meta

            # Reconstruct entity input for eligible candidate without touching raw SEC files
            fin_data = json.loads(fin_series_json) if isinstance(fin_series_json, str) else fin_series_json
            fin_in = HistoricalFinancialSeriesInput(**fin_data)

            fmp_raw = c_dict.get("fast_metric_pack_json")
            fmp_dump = json.loads(fmp_raw) if isinstance(fmp_raw, str) else (fmp_raw or {})

            raw_cik = str(c_dict.get("cik", meta.get("cik", ""))).strip()
            cik = raw_cik.zfill(10)
            ticker = str(c_dict.get("ticker", meta.get("canonical_ticker", ""))).strip().upper()
            legal_name = str(
                c_dict.get("legal_entity_name", c_dict.get("company_name", meta.get("legal_entity_name", ticker)))
            ).strip()

            input_bundle_hash = str(c_dict.get("input_bundle_hash") or meta.get("input_bundle_hash") or "")
            target_fname = f"CIK{cik}.json"

            acct_ev = fmp_dump.get("accounting_integrity_evidence") if isinstance(fmp_dump, dict) else None
            if acct_ev:
                meta["accounting_integrity_evidence_sha256"] = acct_ev.get("evidence_sha256")
                meta["accounting_integrity_status"] = acct_ev.get("evidence_status")
                meta["accounting_integrity_category"] = acct_ev.get("accounting_integrity_category")

            entity_input = FastScoringEntityInput(
                ticker=ticker,
                cik=cik,
                legal_name=legal_name,
                strategy_classification="MID_LARGE_CAP_V1",
                financial_series=fin_in,
                fast_metric_pack=fmp_dump,
                accounting_integrity_evidence=acct_ev,
                source_references={
                    "sec_facts": target_fname,
                    "candidates_parquet": "candidates_enriched_mid-large.parquet",
                },
                source_hashes={
                    "input_bundle_hash": input_bundle_hash,
                    "strategy_hash": str(meta.get("strategy_hash") or self.strategy_hash),
                    "universe_hash": str(meta.get("universe_hash") or self.universe_hash),
                },
            )
            return entity_input, meta

        if self.forbid_raw_sec_access:
            raise RuntimeError(
                "RAW_SEC_ACCESS_PROHIBITED_IN_FAST_SCORING: FAST scoring requires a self-contained fast_input.parquet row when forbid_raw_sec_access=True"
            )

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
            "population_bucket": None,
            "blocking_reason": None,
            "warnings": [],
            "input_bundle_hash": None,
            "source_accessions": [],
        }

        # 1. Validate CIK format (exactly 10 digits)
        if not (cik.isdigit() and len(cik) == 10):
            meta["result_status"] = "BLOCKED_IDENTITY"
            meta["population_bucket"] = "GATE_BLOCKED"
            meta["blocking_reason"] = f"Invalid CIK format '{raw_cik}': must be exactly 10 digits"
            return None, meta

        # Look up submission details from provider or foreign documentary snapshot
        sub_details = self.provider.get_submission_details(cik) if hasattr(self, "provider") and self.provider else {}
        if not sub_details.get("issuer_reporting_profile"):
            if not hasattr(self, "_foreign_snapshot_cache"):
                foreign_snap_path = os.path.join(FEDERALES_DIR, "data", "sec_edgar", "foreign_issuer_documentary_snapshot_v1.json")
                if os.path.exists(foreign_snap_path):
                    try:
                        with open(foreign_snap_path, "r", encoding="utf-8") as f:
                            self._foreign_snapshot_cache = json.load(f).get("entities", {})
                    except Exception:
                        self._foreign_snapshot_cache = {}
                else:
                    self._foreign_snapshot_cache = {}
            f_ent = self._foreign_snapshot_cache.get(cik) or self._foreign_snapshot_cache.get(raw_cik) or self._foreign_snapshot_cache.get(cik.lstrip("0"))
            if f_ent:
                sub_details = dict(sub_details)
                sub_details.update(f_ent)

        explicit_fpi_cand = (
            str(c_dict.get("reporting_profile", "")).upper() == "FOREIGN_PRIVATE_ISSUER"
            or str(c_dict.get("issuer_reporting_profile", "")).upper() == "FOREIGN_PRIVATE_ISSUER"
            or str(c_dict.get("industry", "")).strip() == "Foreign Private Issuer"
            or str(c_dict.get("sic_description", "")).strip() == "Foreign Private Issuer"
        )

        if not c_dict.get("reporting_profile") and not c_dict.get("issuer_reporting_profile"):
            if sub_details and sub_details.get("issuer_reporting_profile") == "FOREIGN_PRIVATE_ISSUER":
                if explicit_fpi_cand:
                    c_dict["reporting_profile"] = "FOREIGN_PRIVATE_ISSUER"
                meta["reporting_profile"] = "FOREIGN_PRIVATE_ISSUER"
                meta["accounting_taxonomy"] = sub_details.get("primary_accounting_standard") or "IFRS"
                meta["reporting_currency"] = sub_details.get("primary_reporting_currency") or "USD"
            else:
                meta["reporting_profile"] = "DOMESTIC_SEC_FILER"
                meta["accounting_taxonomy"] = "US_GAAP"
                meta["reporting_currency"] = "USD"
        else:
            prof = c_dict.get("reporting_profile") or c_dict.get("issuer_reporting_profile")
            meta["reporting_profile"] = prof
            meta["accounting_taxonomy"] = c_dict.get("accounting_taxonomy") or (sub_details.get("primary_accounting_standard") if sub_details else None) or ("US_GAAP" if prof == "DOMESTIC_SEC_FILER" else "IFRS")
            meta["reporting_currency"] = c_dict.get("reporting_currency") or (sub_details.get("primary_reporting_currency") if sub_details else None) or "USD"

        # Stage 1 Input Validity Pre-Gate (BEFORE FastGatePrecedenceResolver and EntityIdentityGate)
        is_input_valid, input_fail_reason = self._evaluate_stage1_input_validity(c_dict, cik=cik, ticker=ticker)
        if not is_input_valid:
            if c_dict.get("sic"):
                app_res = FastApplicabilityGate.evaluate(c_dict)
                if not app_res.is_eligible and (str(app_res.result_status).startswith("OUT_OF_SCOPE") or app_res.result_status in ("BLOCKED_UNSUPPORTED_PROFILE", "PROFILE_UNRESOLVED")):
                    meta["result_status"] = app_res.result_status
                    meta["population_bucket"] = "OUT_OF_SCOPE"
                    meta["blocking_reason"] = app_res.blocking_reason
                    meta["profile_applicability_status"] = app_res.result_status
                    meta["distress_status"] = None
                    meta["final_gate_status"] = app_res.result_status
                    meta["final_status_authority"] = "FastApplicabilityGate"
                    meta["secondary_statuses"] = ["BLOCKED_INPUT_FAILED"]
                    meta["resolved_profile"] = app_res.resolved_profile
                    meta["business_stage"] = app_res.business_stage
                    meta["evidence_trail"] = app_res.evidence_trail
                    return None, meta

            meta["result_status"] = "BLOCKED_INPUT_FAILED"
            meta["population_bucket"] = "INPUT_FAILED"
            meta["blocking_reason"] = input_fail_reason
            meta["profile_applicability_status"] = None
            meta["distress_status"] = None
            meta["final_gate_status"] = "BLOCKED_INPUT_FAILED"
            meta["final_status_authority"] = "Stage1InputValidityPreGate"
            meta["secondary_statuses"] = []
            return None, meta

        candidate_dict = dict(c_dict)

        def _has_valid_num(val: Any) -> bool:
            if val is None or isinstance(val, bool):
                return False
            try:
                f = float(val)
                return f == f
            except (ValueError, TypeError):
                return False

        sec_facts_prepared = None
        target_fname = f"CIK{cik}.json"

        def _extract_sec_facts_for_candidate() -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
            try:
                raw_data = None
                if os.path.exists(self.companyfacts_zip_path):
                    with zipfile.ZipFile(self.companyfacts_zip_path, "r") as z:
                        if target_fname in z.namelist():
                            with z.open(target_fname) as f:
                                raw_data = json.load(f)
                if raw_data is None:
                    facts_dir = os.path.join(FEDERALES_DIR, "data", "sec_edgar", "companyfacts")
                    json_path = os.path.join(facts_dir, target_fname)
                    if os.path.exists(json_path):
                        with open(json_path, "r", encoding="utf-8") as f:
                            raw_data = json.load(f)

                if not raw_data:
                    return None, None

                mapped: Dict[str, Dict[str, List[Dict[str, Any]]]] = {"annual": {}, "quarterly": {}}
                facts_all = raw_data.get("facts", {})
                us_gaap = facts_all.get("us-gaap", {})
                ifrs_full = facts_all.get("ifrs-full", {})
                dei = facts_all.get("dei", {})
                cutoff_date_str = self.data_cutoff[:10]

                taxonomies = [("us-gaap", us_gaap), ("ifrs-full", ifrs_full), ("dei", dei)]
                for tax_name, tax_dict in taxonomies:
                    for tag, node in tax_dict.items():
                        concept = self.provider.tag_to_concept.get(tag.lower()) or self.BALANCE_SHEET_TAG_TO_CONCEPT.get(tag.lower())
                        if not concept:
                            concept = getattr(self.exporter, "TAG_TO_METRIC", {}).get(tag.lower()) or getattr(self.exporter, "TAG_TO_METRIC", {}).get(tag)
                        if concept:
                            ann = self.provider._extract_annual_fact(
                                node,
                                source_tag=tag,
                                concept=concept,
                                data_cutoff=cutoff_date_str,
                                limit_years=None,
                                taxonomy=tax_name.upper().replace("-", "_"),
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
                return mapped, None
            except Exception as exc:
                return None, str(exc)

        # If Parquet row predates H2B and lacks explicit revenue_ttm / revenue_latest_annual columns,
        # resolve them deterministically from SEC facts before ApplicabilityGate evaluation.
        if (
            not _has_valid_num(candidate_dict.get("revenue_ttm"))
            and not _has_valid_num(candidate_dict.get("revenue_latest_annual"))
            and os.path.exists(self.companyfacts_zip_path)
        ):
            sec_facts_prepared, _early_err = _extract_sec_facts_for_candidate()
            if sec_facts_prepared and sec_facts_prepared.get("annual"):
                try:
                    from src.stage1.metrics import resolve_ttm_and_annual_flow
                    rev_flow = resolve_ttm_and_annual_flow(
                        quarterly_facts=sec_facts_prepared["quarterly"].get("revenue", []),
                        annual_facts=sec_facts_prepared["annual"].get("revenue", []),
                        data_cutoff=self.data_cutoff[:10],
                    )
                    if not _has_valid_num(candidate_dict.get("revenue_ttm")):
                        candidate_dict["revenue_ttm"] = rev_flow.get("ttm_value")
                        candidate_dict["revenue_ttm_status"] = rev_flow.get("ttm_status")
                    if not _has_valid_num(candidate_dict.get("revenue_latest_annual")):
                        candidate_dict["revenue_latest_annual"] = rev_flow.get("latest_annual_value")
                        candidate_dict["revenue_latest_annual_status"] = rev_flow.get("latest_annual_status")
                except Exception:
                    pass

        if candidate_dict.get("revenue_ttm") is not None:
            meta["resolved_revenue_ttm"] = candidate_dict.get("revenue_ttm")
            meta["resolved_revenue_ttm_status"] = candidate_dict.get("revenue_ttm_status")
        if candidate_dict.get("revenue_latest_annual") is not None:
            meta["resolved_revenue_latest_annual"] = candidate_dict.get("revenue_latest_annual")
            meta["resolved_revenue_latest_annual_status"] = candidate_dict.get("revenue_latest_annual_status")

        if (
            not _has_valid_num(candidate_dict.get("operating_income_ttm"))
            and not _has_valid_num(candidate_dict.get("operating_income_latest_annual"))
            and os.path.exists(self.companyfacts_zip_path)
        ):
            if sec_facts_prepared is None:
                sec_facts_prepared, _early_err = _extract_sec_facts_for_candidate()
            if sec_facts_prepared and sec_facts_prepared.get("annual"):
                try:
                    from src.stage1.metrics import resolve_ttm_and_annual_flow
                    op_flow = resolve_ttm_and_annual_flow(
                        quarterly_facts=sec_facts_prepared["quarterly"].get("operating_income", []),
                        annual_facts=sec_facts_prepared["annual"].get("operating_income", []),
                        data_cutoff=self.data_cutoff[:10],
                    )
                    if not _has_valid_num(candidate_dict.get("operating_income_ttm")):
                        candidate_dict["operating_income_ttm"] = op_flow.get("ttm_value")
                        candidate_dict["operating_income_ttm_status"] = op_flow.get("ttm_status")
                    if not _has_valid_num(candidate_dict.get("operating_income_latest_annual")):
                        candidate_dict["operating_income_latest_annual"] = op_flow.get("latest_annual_value")
                        candidate_dict["operating_income_latest_annual_status"] = op_flow.get("latest_annual_status")
                except Exception:
                    pass

        if candidate_dict.get("operating_income_ttm") is not None:
            meta["resolved_operating_income_ttm"] = candidate_dict.get("operating_income_ttm")
            meta["resolved_operating_income_ttm_status"] = candidate_dict.get("operating_income_ttm_status")
        if candidate_dict.get("operating_income_latest_annual") is not None:
            meta["resolved_operating_income_latest_annual"] = candidate_dict.get("operating_income_latest_annual")
            meta["resolved_operating_income_latest_annual_status"] = candidate_dict.get("operating_income_latest_annual_status")

        # 2. Combined Gate Resolution with Deterministic Precedence (DEC-20260925-031, DEC-20261026-038)
        gate_res = FastGatePrecedenceResolver.resolve(
            candidate_dict,
            data_cutoff=self.data_cutoff,
            enforce_complete_distress_evidence=explicit_fpi_cand,
        )
        meta["profile_applicability_status"] = gate_res.profile_applicability_status
        meta["distress_status"] = gate_res.distress_status
        meta["final_gate_status"] = gate_res.final_gate_status
        meta["final_status_authority"] = gate_res.final_status_authority
        meta["secondary_statuses"] = gate_res.secondary_statuses
        meta["resolved_profile"] = gate_res.resolved_profile
        meta["business_stage"] = gate_res.business_stage
        meta["evidence_trail"] = gate_res.evidence_trail
        if gate_res.warnings:
            meta["warnings"].extend(gate_res.warnings)

        # Populate H4 distress evidence metadata
        meta["distress_evidence_coverage"] = gate_res.distress_evidence_coverage
        meta["distress_gate_result"] = gate_res.distress_gate_result
        life_status = gate_res.distress_lifecycle_status
        if life_status == "RESOLVED":
            ledger_sigs = getattr(gate_res.distress_evidence_ledger, "signals", []) if gate_res.distress_evidence_ledger else []
            if any(getattr(s, "lifecycle_status", None) == "SUPERSEDED" or (isinstance(s, dict) and s.get("lifecycle_status") == "SUPERSEDED") for s in ledger_sigs):
                life_status = "SUPERSEDED"
        meta["distress_lifecycle_status"] = life_status

        ledger_obj = gate_res.distress_evidence_ledger
        if ledger_obj is not None:
            if hasattr(ledger_obj, "to_json"):
                meta["distress_evidence_ledger_json"] = ledger_obj.to_json()
            elif isinstance(ledger_obj, dict):
                meta["distress_evidence_ledger_json"] = json.dumps(ledger_obj, sort_keys=True, separators=(",", ":"))
            else:
                meta["distress_evidence_ledger_json"] = str(ledger_obj)
        else:
            meta["distress_evidence_ledger_json"] = candidate_dict.get("distress_evidence_ledger_json")

        cutoff_iso = str(self.data_cutoff)[:10] if getattr(self, "data_cutoff", None) else ""
        cutoff_snap = (
            os.path.join(FEDERALES_DIR, "data", "sec_edgar", f"distress_evidence_snapshot_{cutoff_iso}.json")
            if cutoff_iso
            else ""
        )
        if cutoff_snap and os.path.exists(cutoff_snap):
            snap_path = cutoff_snap
        else:
            snap_path = os.path.join(FEDERALES_DIR, "data", "sec_edgar", "distress_evidence_snapshot_v2.json")
            if not os.path.exists(snap_path):
                snap_path = os.path.join(FEDERALES_DIR, "data", "sec_edgar", "distress_evidence_snapshot.json")
        if os.path.exists(snap_path):
            if snap_path not in self._distress_provenance_cache:
                self._distress_provenance_cache[snap_path] = (
                    RunDirectoryManager.build_distress_snapshot_provenance(
                        snap_path,
                        data_cutoff=self.data_cutoff[:10],
                        federales_dir=FEDERALES_DIR,
                    )
                )
            prov = self._distress_provenance_cache[snap_path]
            meta["distress_snapshot_sha256"] = prov.get("snapshot_raw_file_sha256")
            meta["distress_snapshot_provenance"] = dict(prov)
        else:
            meta["distress_snapshot_sha256"] = candidate_dict.get("distress_snapshot_sha256")
            meta["distress_snapshot_provenance"] = candidate_dict.get("distress_snapshot_provenance")

        if not gate_res.is_eligible_for_fast_standard:
            if gate_res.final_gate_status == "BLOCKED_INPUT_FAILED":
                meta["result_status"] = "BLOCKED_INPUT_FAILED"
                meta["population_bucket"] = "INPUT_FAILED"
                meta["blocking_reason"] = gate_res.blocking_reason or "DISTRESS_EVIDENCE_INCOMPLETE"
            elif gate_res.final_gate_status in ("BLOCKED_BANKRUPTCY", "BLOCKED_LIQUIDATION", "BLOCKED_CESSATION"):
                meta["result_status"] = gate_res.final_gate_status
                meta["population_bucket"] = "GATE_BLOCKED"
                meta["blocking_reason"] = gate_res.blocking_reason
            elif str(gate_res.final_gate_status).startswith("OUT_OF_SCOPE") or gate_res.final_gate_status in ("BLOCKED_UNSUPPORTED_PROFILE", "PROFILE_UNRESOLVED"):
                meta["result_status"] = gate_res.final_gate_status
                meta["population_bucket"] = "OUT_OF_SCOPE"
                meta["blocking_reason"] = gate_res.blocking_reason
            else:
                meta["result_status"] = gate_res.final_gate_status
                meta["population_bucket"] = "GATE_BLOCKED"
                meta["blocking_reason"] = gate_res.blocking_reason
            return None, meta

        # 4. Validate entity identity gate
        try:
            gate_res = EntityIdentityGate.validate_entity(configured_ticker=ticker, configured_cik=cik)
            if not gate_res.is_valid:
                meta["result_status"] = "BLOCKED_IDENTITY"
                meta["population_bucket"] = "GATE_BLOCKED"
                meta["blocking_reason"] = f"Identity gate failure: {gate_res.execution_status}"
                return None, meta
        except Exception as e:
            meta["result_status"] = "BLOCKED_IDENTITY"
            meta["population_bucket"] = "GATE_BLOCKED"
            meta["blocking_reason"] = f"Identity gate exception: {str(e)}"
            return None, meta

        # 4. Load raw SEC facts from companyfacts.zip and normalize into annual/quarterly buckets
        if not os.path.exists(self.companyfacts_zip_path):
            meta["result_status"] = "BLOCKED_INSUFFICIENT_INPUTS"
            meta["population_bucket"] = "GATE_BLOCKED"
            meta["blocking_reason"] = f"companyfacts.zip missing at {self.companyfacts_zip_path}"
            return None, meta

        if sec_facts_prepared is None:
            sec_facts_prepared, read_err = _extract_sec_facts_for_candidate()
            if read_err is not None:
                meta["result_status"] = "BLOCKED_INSUFFICIENT_INPUTS"
                meta["population_bucket"] = "GATE_BLOCKED"
                meta["blocking_reason"] = f"Failed to read {target_fname} from zip: {read_err}"
                return None, meta

        if not sec_facts_prepared or not sec_facts_prepared.get("annual"):
            meta["result_status"] = "BLOCKED_INSUFFICIENT_INPUTS"
            meta["population_bucket"] = "GATE_BLOCKED"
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
            meta["population_bucket"] = "GATE_BLOCKED"
            meta["blocking_reason"] = f"Historical series extraction failed: {str(e)}"
            return None, meta

        annual_periods = getattr(series_contract, "annual_periods", [])
        if len(annual_periods) < 3:
            meta["result_status"] = "BLOCKED_INSUFFICIENT_INPUTS"
            meta["population_bucket"] = "GATE_BLOCKED"
            meta["blocking_reason"] = f"Insufficient annual history: {len(annual_periods)} periods (minimum 3 required)"
            return None, meta

        homog_profile = details.get("homogeneity_profile", {}) if details else {}
        primary_standard = homog_profile.get("primary_standard", "US_GAAP")
        primary_currency = homog_profile.get("primary_currency", "USD")

        resolved_reporting_profile = (
            c_dict.get("reporting_profile")
            or c_dict.get("issuer_reporting_profile")
            or meta.get("resolved_profile")
            or ("FOREIGN_PRIVATE_ISSUER" if primary_standard == "IFRS" else "DOMESTIC_SEC_FILER")
        )

        meta["reporting_profile"] = resolved_reporting_profile
        meta["accounting_taxonomy"] = primary_standard
        meta["reporting_currency"] = primary_currency

        # Validate 6-period historical series and calculate working capital deltas
        series_verification = self.verify_six_period_series(annual_periods, self.data_cutoff)
        wc_analysis = self.calculate_working_capital_cash_inflow(annual_periods)
        meta["series_continuity_status"] = series_verification["status"]
        meta["series_verification"] = series_verification
        meta["working_capital_analysis"] = wc_analysis

        # Check fail-closed invariants for FOREIGN_PRIVATE_ISSUER (DEC-20261026-038 & WP-H6B)
        if resolved_reporting_profile == "FOREIGN_PRIVATE_ISSUER":
            if meta.get("distress_evidence_coverage") in ("PARTIAL", "UNAVAILABLE"):
                meta["result_status"] = "BLOCKED_INPUT_FAILED"
                meta["population_bucket"] = "INPUT_FAILED"
                meta["blocking_reason"] = "DISTRESS_EVIDENCE_INCOMPLETE"
                return None, meta

            if len(annual_periods) < 6:
                meta["result_status"] = "BLOCKED_INPUT_FAILED"
                meta["population_bucket"] = "INPUT_FAILED"
                meta["blocking_reason"] = f"INSUFFICIENT_HISTORY: {len(annual_periods)} periods (< 6 required for foreign private issuer)"
                return None, meta

            series_stat = series_verification.get("status")
            if series_stat in ("ACCOUNTING_STANDARD_CHANGE_BREAK", "CURRENCY_CHANGE_BREAK", "UNIT_MISMATCH", "NONCONTIGUOUS_HISTORY"):
                meta["result_status"] = "BLOCKED_INPUT_FAILED"
                meta["population_bucket"] = "INPUT_FAILED"
                meta["blocking_reason"] = f"NON_COMPARABLE_SERIES: {series_stat}"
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
            meta["population_bucket"] = "SYSTEM_FAILED"
            meta["blocking_reason"] = f"calculate_fast_metrics error: {str(e)}"
            return None, meta

        # Extract accounting integrity evidence
        acct_ev = None
        if self.accounting_extractor is not None:
            acct_ev = self.accounting_extractor.extract_accounting_integrity_evidence(
                cik=cik,
                data_cutoff=self.data_cutoff,
            )
            meta["accounting_integrity_evidence_sha256"] = acct_ev.get("evidence_sha256")
            meta["accounting_integrity_status"] = acct_ev.get("evidence_status")
            meta["accounting_integrity_category"] = acct_ev.get("accounting_integrity_category")

        # Incomplete accounting integrity evidence fail-closed for FOREIGN_PRIVATE_ISSUER
        if resolved_reporting_profile == "FOREIGN_PRIVATE_ISSUER":
            if acct_ev is None or acct_ev.get("is_complete") is not True or acct_ev.get("evidence_score") is None:
                meta["result_status"] = "BLOCKED_INPUT_FAILED"
                meta["population_bucket"] = "INPUT_FAILED"
                reason_detail = acct_ev.get("evidence_status_reason") if acct_ev else "NO_ACCOUNTING_INTEGRITY_EVIDENCE"
                meta["blocking_reason"] = f"ACCOUNTING_INTEGRITY_INCOMPLETE: {reason_detail}"
                return None, meta

        # 7. Compute deterministic input_bundle_hash
        series_dump = series_contract.model_dump(mode="json") if hasattr(series_contract, "model_dump") else {}
        fmp_dump = fmp.model_dump(mode="json") if hasattr(fmp, "model_dump") else {}
        if acct_ev is not None:
            fmp_dump["accounting_integrity_evidence"] = acct_ev

        hash_payload = {
            "cik": cik,
            "ticker": ticker,
            "data_cutoff": self.data_cutoff,
            "strategy_hash": self.strategy_hash,
            "annual_periods_count": len(annual_periods),
            "series_continuity_status": series_verification["status"],
            "accounting_integrity_evidence_sha256": acct_ev.get("evidence_sha256") if acct_ev else None,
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
            accounting_integrity_evidence=acct_ev,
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
        meta["population_bucket"] = "SCORED"
        return entity_input, meta
