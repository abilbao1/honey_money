# -*- coding: utf-8 -*-
"""Primary SEC Documentary Accounting and Disclosure Integrity Extractor.

Extracts point-in-time primary SEC documentary evidence offline from
data/sec_edgar/sec_documentary_evidence_snapshot_v1.json at filed_at <= data_cutoff
(with a 5-year lookback for Form 8-K Item 4.02 non-reliance restatements and
NT 10-K / NT 10-Q late filing notifications).

Fulfills FAST-INC-01 Option B:
- Point-in-time documentary extraction from primary periodic and current reports.
- Zero network calls (offline snapshot only).
- Zero company-specific logic or hardcoded dictionaries.
- Strict fail-closed completeness gates.
- Deterministic canonical SHA-256 evidence hashing.
"""

import os
import json
import hashlib
from datetime import datetime, date
from typing import Dict, Any, List, Optional, Tuple

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# Module-level cache for the documentary snapshot
_DOCUMENTARY_SNAPSHOT_CACHE: Dict[str, Dict[str, Any]] = {}


class SecAccountingIntegrityExtractor:
    """Primary SEC documentary accounting and disclosure integrity evidence extractor."""

    SCHEMA_VERSION = "accounting_integrity_evidence_v1"

    DEFAULT_BASE_SCORES = {
        "CLEAN": 90.0,
        "QUALIFIED_OPINION": 60.0,
        "MATERIAL_WEAKNESS": 50.0,
        "RESTATEMENT": 40.0,
        "ADVERSE_ICFR": 30.0,
        "GOING_CONCERN": 10.0,
    }
    DEFAULT_LATE_FILING_PENALTY = -20.0

    DEFAULT_FOREIGN_SNAPSHOT_PATH = os.path.join(
        FEDERALES_DIR, "data", "sec_edgar", "foreign_issuer_documentary_snapshot_v1.json"
    )

    def __init__(
        self,
        documentary_snapshot_path: Optional[str] = None,
        snapshot_data: Optional[Dict[str, Any]] = None,
        foreign_snapshot_path: Optional[str] = None,
    ):
        self._explicit_snapshot_path = documentary_snapshot_path is not None
        if snapshot_data is not None:
            self._snapshot_path = None
            self._snapshot = snapshot_data
        else:
            self._snapshot_path = documentary_snapshot_path or os.path.join(
                FEDERALES_DIR, "data", "sec_edgar", "sec_documentary_evidence_snapshot_v1.json"
            )
            self._snapshot = None

        if foreign_snapshot_path is not None:
            self._foreign_snapshot_path = foreign_snapshot_path if foreign_snapshot_path else None
        elif os.path.exists(self.DEFAULT_FOREIGN_SNAPSHOT_PATH):
            self._foreign_snapshot_path = self.DEFAULT_FOREIGN_SNAPSHOT_PATH
        else:
            self._foreign_snapshot_path = None
        self._foreign_snapshot: Optional[Dict[str, Any]] = None

    def _get_snapshot(self, data_cutoff: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Loads and caches documentary snapshot in memory (prefers cutoff-specific snapshot when present)."""
        if self._snapshot is not None:
            return self._snapshot

        target_path = self._snapshot_path
        if not self._explicit_snapshot_path and data_cutoff:
            cutoff_iso = str(data_cutoff)[:10]
            cutoff_path = os.path.join(
                FEDERALES_DIR, "data", "sec_edgar", f"sec_documentary_evidence_snapshot_{cutoff_iso}.json"
            )
            if os.path.exists(cutoff_path):
                target_path = cutoff_path

        if not target_path or not os.path.exists(target_path):
            return None

        if target_path not in _DOCUMENTARY_SNAPSHOT_CACHE:
            with open(target_path, "r", encoding="utf-8") as f:
                _DOCUMENTARY_SNAPSHOT_CACHE[target_path] = json.load(f)

        return _DOCUMENTARY_SNAPSHOT_CACHE[target_path]

    def _get_foreign_snapshot(self) -> Optional[Dict[str, Any]]:
        """Loads and caches foreign documentary snapshot in memory."""
        if self._foreign_snapshot is not None:
            return self._foreign_snapshot

        if not self._foreign_snapshot_path or not os.path.exists(self._foreign_snapshot_path):
            return None

        if self._foreign_snapshot_path not in _DOCUMENTARY_SNAPSHOT_CACHE:
            with open(self._foreign_snapshot_path, "r", encoding="utf-8") as f:
                _DOCUMENTARY_SNAPSHOT_CACHE[self._foreign_snapshot_path] = json.load(f)

        self._foreign_snapshot = _DOCUMENTARY_SNAPSHOT_CACHE[self._foreign_snapshot_path]
        return self._foreign_snapshot

    @staticmethod
    def _compute_evidence_sha256(payload: Dict[str, Any]) -> str:
        """Computes deterministic canonical SHA-256 for evidence payload."""
        copy_dict = {k: v for k, v in payload.items() if k != "evidence_sha256"}
        encoded = json.dumps(copy_dict, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def extract_accounting_integrity_evidence(
        self,
        cik: str,
        data_cutoff: str,
    ) -> Dict[str, Any]:
        """Deterministically extracts point-in-time accounting integrity evidence for a CIK."""
        cik_norm = str(cik).strip().zfill(10)
        cutoff_date = datetime.strptime(data_cutoff[:10], "%Y-%m-%d").date()
        cutoff_str = cutoff_date.isoformat()

        try:
            cutoff_minus_5y = cutoff_date.replace(year=cutoff_date.year - 5)
        except ValueError:
            # Handle leap year Feb 29
            cutoff_minus_5y = cutoff_date.replace(year=cutoff_date.year - 5, day=28)
        cutoff_5y_str = cutoff_minus_5y.isoformat()

        def _make_incomplete(
            evidence_status: str,
            evidence_status_reason: str,
            ticker_hint: Optional[str] = None,
        ) -> Dict[str, Any]:
            payload: Dict[str, Any] = {
                "schema_version": self.SCHEMA_VERSION,
                "cik": cik_norm,
                "ticker": ticker_hint,
                "data_cutoff": cutoff_str,
                "lookback_5y_cutoff": cutoff_5y_str,
                "is_complete": False,
                "evidence_status": evidence_status,
                "evidence_status_reason": evidence_status_reason,
                "primary_auditor_name": None,
                "primary_auditor_firm_id": None,
                "primary_auditor_location": None,
                "latest_annual_report": None,
                "subsequent_interim_reports": [],
                "restatements_5y": [],
                "late_filings_5y": [],
                "late_filing_5y": False,
                "restatement_5y": False,
                "active_going_concern": False,
                "active_adverse_icfr": False,
                "active_material_weakness": False,
                "accounting_integrity_category": None,
                "base_score": None,
                "late_penalty": None,
                "evidence_score": None,
            }
            payload["evidence_sha256"] = self._compute_evidence_sha256(payload)
            return payload

        snapshot = self._get_snapshot(data_cutoff=cutoff_str)
        if snapshot is None:
            return _make_incomplete(
                "MISSING_DOCUMENTARY_EVIDENCE",
                "SNAPSHOT_FILE_NOT_FOUND_OR_UNAVAILABLE",
            )

        entities = snapshot.get("entities", {})
        ent = entities.get(cik_norm)

        # Check if CIK is foreign or not in domestic snapshot
        if ent is None or ent.get("issuer_reporting_profile") != "DOMESTIC_SEC_FILER":
            foreign_snap = self._get_foreign_snapshot()
            if foreign_snap and cik_norm in foreign_snap.get("entities", {}):
                ent = foreign_snap["entities"][cik_norm]

        if ent is None:
            if snapshot is None:
                return _make_incomplete(
                    "MISSING_DOCUMENTARY_EVIDENCE",
                    "SNAPSHOT_FILE_NOT_FOUND_OR_UNAVAILABLE",
                )
            return _make_incomplete(
                "MISSING_DOCUMENTARY_EVIDENCE",
                "CIK_NOT_IN_DOCUMENTARY_SNAPSHOT",
            )

        ticker = ent.get("ticker")
        reporting_profile = ent.get("issuer_reporting_profile") or ent.get("reporting_profile")

        if reporting_profile == "DOMESTIC_SEC_FILER":
            if ent.get("submissions_available") is not True:
                return _make_incomplete(
                    "MISSING_DOCUMENTARY_EVIDENCE",
                    "SUBMISSIONS_OR_SNAPSHOT_UNAVAILABLE",
                    ticker_hint=ticker,
                )
        elif reporting_profile == "FOREIGN_PRIVATE_ISSUER":
            if self._foreign_snapshot_path is None or self._get_foreign_snapshot() is None:
                return _make_incomplete(
                    "INCOMPLETE_FOREIGN_OR_NON_DOMESTIC_EVIDENCE",
                    f"FOREIGN_SNAPSHOT_DISABLED_OR_UNAVAILABLE_{reporting_profile}",
                    ticker_hint=ticker,
                )
            if ent.get("foreign_6k_current_reports_inspected") is not True:
                return _make_incomplete(
                    "INCOMPLETE_DOCUMENTARY_EVIDENCE",
                    "UNINSPECTED_FOREIGN_6K_CURRENT_REPORTS",
                    ticker_hint=ticker,
                )
        else:
            return _make_incomplete(
                "INCOMPLETE_FOREIGN_OR_NON_DOMESTIC_EVIDENCE",
                f"NON_DOMESTIC_PROFILE_{reporting_profile}",
                ticker_hint=ticker,
            )

        periodic_inspected = ent.get("periodic_filings_inspected", [])
        periodic_cutoff = [
            p for p in periodic_inspected
            if str(p.get("filed_at", "")) <= cutoff_str
        ]

        annual_reports = [
            p for p in periodic_cutoff
            if str(p.get("form", "")).upper() in (
                "10-K", "10-K/A", "10-KT", "10-KT/A",
                "20-F", "20-F/A", "40-F", "40-F/A",
            )
        ]

        if not annual_reports:
            return _make_incomplete(
                "INCOMPLETE_DOCUMENTARY_EVIDENCE",
                "NO_ANNUAL_REPORT_ON_OR_BEFORE_CUTOFF",
                ticker_hint=ticker,
            )

        # Sort annual reports by filed_at descending, then acceptance_datetime descending
        annual_reports.sort(
            key=lambda x: (str(x.get("filed_at", "")), str(x.get("acceptance_datetime", ""))),
            reverse=True,
        )
        latest_annual = annual_reports[0]

        opinion_type = str(latest_annual.get("opinion_type", "")).upper()
        icfr_status = str(latest_annual.get("icfr_status", "")).upper()

        if opinion_type in ("UNINSPECTED", "", "NONE") or icfr_status in ("UNINSPECTED", "", "NONE"):
            return _make_incomplete(
                "INCOMPLETE_DOCUMENTARY_EVIDENCE",
                f"UNINSPECTED_PRIMARY_SECTIONS_OPINION_{opinion_type}_ICFR_{icfr_status}",
                ticker_hint=ticker,
            )

        # Completeness gate PASSED
        latest_annual_filed_at = str(latest_annual.get("filed_at", ""))

        # Subsequent interim reports (10-Q, 10-Q/A, 6-K, 6-K/A) between latest annual filed_at and data_cutoff
        interim_reports_raw = [
            p for p in periodic_cutoff
            if str(p.get("form", "")).upper() in ("10-Q", "10-Q/A", "6-K", "6-K/A")
            and latest_annual_filed_at < str(p.get("filed_at", "")) <= cutoff_str
        ]
        interim_reports_raw.sort(
            key=lambda x: (str(x.get("filed_at", "")), str(x.get("acceptance_datetime", "")))
        )

        subsequent_interims = [
            {
                "accession": i.get("accession"),
                "form": i.get("form"),
                "filed_at": i.get("filed_at"),
                "report_date": i.get("report_date"),
                "material_weakness_active": bool(i.get("material_weakness_active")),
                "document_sha256": i.get("document_sha256"),
            }
            for i in interim_reports_raw
        ]

        # Late filing notifications in 5-year lookback [cutoff_minus_5y, cutoff_date]
        lates_raw = [
            l for l in ent.get("late_filing_notifications", [])
            if cutoff_5y_str <= str(l.get("filed_at", "")) <= cutoff_str
        ]
        lates_raw.sort(
            key=lambda x: (str(x.get("filed_at", "")), str(x.get("acceptance_datetime", "")))
        )
        late_filings_5y = [
            {
                "accession": l.get("accession"),
                "form": l.get("form"),
                "filed_at": l.get("filed_at"),
                "report_date": l.get("report_date"),
                "entry_sha256": l.get("entry_sha256"),
            }
            for l in lates_raw
        ]
        has_late = len(late_filings_5y) > 0

        # Restatements in 5-year lookback [cutoff_minus_5y, cutoff_date]
        restatements_5y: List[Dict[str, Any]] = []

        # Source 1: Current Reports Form 8-K Item 4.02 (Non-reliance on previously issued financials)
        eights_402 = [
            r for r in ent.get("current_reports_8k", [])
            if cutoff_5y_str <= str(r.get("filed_at", "")) <= cutoff_str
            and "4.02" in r.get("items", [])
        ]
        for r in eights_402:
            restatements_5y.append({
                "source": "8-K_ITEM_4.02",
                "accession": r.get("accession"),
                "form": r.get("form"),
                "filed_at": r.get("filed_at"),
                "report_date": r.get("report_date"),
                "entry_sha256": r.get("entry_sha256"),
            })

        # Source 2: Periodic filings with restatement recovery flag OR financial restatement disclosed without false error correction
        periodic_5y = [
            p for p in periodic_cutoff
            if cutoff_5y_str <= str(p.get("filed_at", "")) <= cutoff_str
            and (
                p.get("restatement_recovery_flag") is True
                or (
                    p.get("financial_restatement_disclosed") is True
                    and p.get("error_correction_flag") is not False
                )
            )
        ]
        for p in periodic_5y:
            restatements_5y.append({
                "source": "PERIODIC_RESTATEMENT_DISCLOSURE",
                "accession": p.get("accession"),
                "form": p.get("form"),
                "filed_at": p.get("filed_at"),
                "report_date": p.get("report_date"),
                "error_correction_flag": p.get("error_correction_flag"),
                "restatement_recovery_flag": p.get("restatement_recovery_flag"),
                "document_sha256": p.get("document_sha256"),
            })

        restatements_5y.sort(key=lambda x: str(x.get("filed_at", "")))
        has_restatement = len(restatements_5y) > 0

        # Active Going Concern
        active_going_concern = (
            bool(latest_annual.get("auditor_going_concern"))
            or str(latest_annual.get("notes_going_concern_status", "")).upper() in ("GOING_CONCERN", "SUBSTANTIAL_DOUBT")
            or opinion_type in ("ADVERSE", "DISCLAIMER")
        )

        # Active Adverse ICFR
        auditor_icfr_op = str(latest_annual.get("auditor_icfr_opinion", "")).upper()
        active_adverse_icfr = (
            icfr_status in ("ADVERSE", "ADVERSE_ICFR")
            or auditor_icfr_op in ("ADVERSE", "ADVERSE_ICFR")
        )

        # Active Material Weakness
        active_material_weakness = (
            bool(latest_annual.get("material_weakness_active"))
            or any(i["material_weakness_active"] for i in subsequent_interims)
        )

        # Accounting Integrity Discrete Category (in strict precedence order)
        if active_going_concern or opinion_type in ("ADVERSE", "DISCLAIMER"):
            category = "GOING_CONCERN"
        elif active_adverse_icfr:
            category = "ADVERSE_ICFR"
        elif has_restatement:
            category = "RESTATEMENT"
        elif active_material_weakness:
            category = "MATERIAL_WEAKNESS"
        elif opinion_type == "QUALIFIED":
            category = "QUALIFIED_OPINION"
        else:
            category = "CLEAN"

        base_score = self.DEFAULT_BASE_SCORES[category]
        late_pen = self.DEFAULT_LATE_FILING_PENALTY if has_late else 0.0
        final_score = round(max(0.0, min(100.0, base_score + late_pen)), 2)

        latest_annual_summary = {
            "accession": latest_annual.get("accession"),
            "form": latest_annual.get("form"),
            "filed_at": latest_annual.get("filed_at"),
            "report_date": latest_annual.get("report_date"),
            "opinion_type": opinion_type,
            "icfr_status": icfr_status,
            "auditor_icfr_opinion": auditor_icfr_op,
            "material_weakness_active": bool(latest_annual.get("material_weakness_active")),
            "auditor_going_concern": bool(latest_annual.get("auditor_going_concern")),
            "notes_going_concern_status": latest_annual.get("notes_going_concern_status"),
            "financial_restatement_disclosed": bool(latest_annual.get("financial_restatement_disclosed")),
            "error_correction_flag": latest_annual.get("error_correction_flag"),
            "restatement_recovery_flag": latest_annual.get("restatement_recovery_flag"),
            "auditor_name": latest_annual.get("auditor_name"),
            "auditor_firm_id": latest_annual.get("auditor_firm_id"),
            "auditor_location": latest_annual.get("auditor_location"),
            "document_sha256": latest_annual.get("document_sha256"),
        }

        payload = {
            "schema_version": self.SCHEMA_VERSION,
            "cik": cik_norm,
            "ticker": ticker,
            "data_cutoff": cutoff_str,
            "lookback_5y_cutoff": cutoff_5y_str,
            "is_complete": True,
            "evidence_status": "COMPLETE",
            "evidence_status_reason": None,
            "primary_auditor_name": latest_annual.get("auditor_name"),
            "primary_auditor_firm_id": latest_annual.get("auditor_firm_id"),
            "primary_auditor_location": latest_annual.get("auditor_location"),
            "latest_annual_report": latest_annual_summary,
            "subsequent_interim_reports": subsequent_interims,
            "restatements_5y": restatements_5y,
            "late_filings_5y": late_filings_5y,
            "late_filing_5y": has_late,
            "restatement_5y": has_restatement,
            "active_going_concern": active_going_concern,
            "active_adverse_icfr": active_adverse_icfr,
            "active_material_weakness": active_material_weakness,
            "accounting_integrity_category": category,
            "base_score": base_score,
            "late_penalty": late_pen,
            "evidence_score": final_score,
        }
        payload["evidence_sha256"] = self._compute_evidence_sha256(payload)
        return payload
