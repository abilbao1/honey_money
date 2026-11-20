# -*- coding: utf-8 -*-
"""Deterministic Point-in-Time SEC Distress Evidence Extractor (DEC-20261026-038).

Extracts and evaluates primary point-in-time SEC distress evidence from:
1. SEC XBRL Company Facts (LiabilitiesSubjectToCompromise*, DebtorReorganizationItems*,
   ReorganizationItems, FreshStartAdjustment*, LiquidationBasisOfAccounting*,
   BankruptcyClaims*, DebtDefaultLongtermDebtAmount, DebtDefaultShorttermDebtAmount,
   StockholdersEquity, OperatingIncomeLoss, NetCashProvidedByUsedInOperatingActivities,
   InterestExpense, AssetsCurrent, LiabilitiesCurrent).
2. SEC Entity Legal Name and Security Master status (detecting liquidating trusts/estates
   via general keyword taxonomy, and OTC 5-character Q-suffix symbols while strictly
   excluding <=4-character tickers ending in Q).
3. Governed documentary disclosures (Form 8-K Items 1.03, 2.04, 4.02, PCAOB AS 2415
   going-concern vs ASC 205-40, covenant breaches, and cessation of operations).

Invariants:
- Zero company-specific conditionals (no ticker or CIK literals).
- Point-in-time strictness: filed_at <= data_cutoff enforced on all active evaluations.
- Physical snapshot independence and offline readability.
"""

from datetime import datetime, timezone
import hashlib
import json
import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple, Union
import zipfile

from src.scoring.contracts.distress_evidence import (
    DistressCoverageEnum,
    DistressEvidenceLedger,
    DistressEvidenceSignal,
    DistressGateResultEnum,
    DistressLifecycleStatusEnum,
    IssuerReportingProfileEnum,
    MANDATORY_DISTRESS_SOURCES_BY_PROFILE,
    DOCUMENTARY_MANDATORY_SOURCES,
    resolve_distress_coverage_for_profile,
)

logger = logging.getLogger(__name__)

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_COMPANYFACTS_ZIP = os.path.join(FEDERALES_DIR, "data", "sec_edgar", "companyfacts.zip")
LEGACY_H4A_DISTRESS_SNAPSHOT_PATH = os.path.join(FEDERALES_DIR, "data", "sec_edgar", "distress_evidence_snapshot.json")
DEFAULT_DISTRESS_SNAPSHOT_PATH = os.path.join(FEDERALES_DIR, "data", "sec_edgar", "distress_evidence_snapshot_v2.json")
DEFAULT_DOCUMENTARY_SNAPSHOT_PATH = os.path.join(FEDERALES_DIR, "data", "sec_edgar", "sec_documentary_evidence_snapshot_v1.json")
DEFAULT_FOREIGN_DOCUMENTARY_SNAPSHOT_PATH = os.path.join(FEDERALES_DIR, "data", "sec_edgar", "foreign_issuer_documentary_snapshot_v1.json")

# Governed Rule IDs
RULE_BLOCK_ACTIVE_BANKRUPTCY_CHAPTER_11 = "RULE_BLOCK_ACTIVE_BANKRUPTCY_CHAPTER_11"
RULE_BLOCK_CHAPTER_7_OR_RECEIVERSHIP = "RULE_BLOCK_CHAPTER_7_OR_RECEIVERSHIP"
RULE_BLOCK_CONFIRMED_LIQUIDATION = "RULE_BLOCK_CONFIRMED_LIQUIDATION"
RULE_BLOCK_CONFIRMED_CESSATION_OF_OPERATIONS = "RULE_BLOCK_CONFIRMED_CESSATION_OF_OPERATIONS"
RULE_BLOCK_FORM_8K_ITEM_1_03_ACTIVE = "RULE_BLOCK_FORM_8K_ITEM_1_03_ACTIVE"
RULE_BLOCK_ACTIVE_INSOLVENCY_PROCEEDING = "RULE_BLOCK_ACTIVE_INSOLVENCY_PROCEEDING"
RULE_SIGNAL_OTC_5CHAR_Q_SUFFIX = "RULE_SIGNAL_OTC_5CHAR_Q_SUFFIX"

RULE_WARN_GOING_CONCERN_DOUBT = "RULE_WARN_GOING_CONCERN_DOUBT"
RULE_WARN_COVENANT_BREACH_NO_INSOLVENCY = "RULE_WARN_COVENANT_BREACH_NO_INSOLVENCY"
RULE_WARN_DEBT_DEFAULT_NO_INSOLVENCY = "RULE_WARN_DEBT_DEFAULT_NO_INSOLVENCY"
RULE_WARN_FORM_8K_ITEM_4_02_NON_RELIANCE = "RULE_WARN_FORM_8K_ITEM_4_02_NON_RELIANCE"
RULE_WARN_NEGATIVE_STOCKHOLDERS_EQUITY = "RULE_WARN_NEGATIVE_STOCKHOLDERS_EQUITY"
RULE_WARN_NEGATIVE_CASH_FLOW = "RULE_WARN_NEGATIVE_CASH_FLOW"
RULE_WARN_WEAK_LIQUIDITY_OR_COVERAGE = "RULE_WARN_WEAK_LIQUIDITY_OR_COVERAGE"

# Structural Liquidation Name Keywords
LIQUIDATION_ENTITY_KEYWORDS = (
    "LIQUIDATING TRUST",
    "LIQUIDATION CO",
    "LIQUIDATING",
)

# Structural Post-Confirmation Wind-Down Debtor Shell Pattern (YYYYMMDD-*-N)
POST_CONFIRMATION_WINDDOWN_SHELL_RE = re.compile(r"^\d{8}-[A-Z0-9-]+-\d+\b")

# Bankruptcy Balance Sheet Compromise Tags
COMPROMISE_LIABILITY_TAGS = (
    "LiabilitiesSubjectToCompromise",
    "LiabilitiesSubjectToCompromiseCurrent",
    "LiabilitiesSubjectToCompromiseNoncurrent",
    "LiabilitiesSubjectToCompromiseDebt",
    "LiabilitiesSubjectToCompromiseAccountsPayableAndAccruedLiabilities",
    "LiabilitiesSubjectToCompromiseOtherLiabilities",
    "LiabilitiesSubjectToCompromiseIncomeTaxContingencies",
    "PreconfirmationLiabilitiesSubjectToCompromise",
    "PostconfirmationLiabilitiesSubjectToCompromise",
)


def compute_evidence_hash(accession: str, tag: str, report_date: str) -> str:
    """Computes deterministic document/evidence hash for an extracted fact."""
    seed = f"{accession}:{tag}:{report_date}".encode("utf-8")
    return hashlib.sha256(seed).hexdigest()


class SecDistressEvidenceExtractor:
    """Deterministic extractor of point-in-time SEC distress evidence."""

    def __init__(
        self,
        companyfacts_zip_path: Optional[str] = None,
        distress_snapshot_path: Optional[str] = None,
        documentary_snapshot_path: Optional[str] = None,
        foreign_documentary_snapshot_path: Optional[str] = None,
    ) -> None:
        self.companyfacts_zip_path = companyfacts_zip_path or DEFAULT_COMPANYFACTS_ZIP
        self._explicit_distress_path = distress_snapshot_path is not None
        self._explicit_doc_path = documentary_snapshot_path is not None
        self._distress_caches_by_path: Dict[str, Dict[str, Any]] = {}
        self._doc_caches_by_path: Dict[str, Dict[str, Any]] = {}

        # Snapshot path resolution:
        # If distress_snapshot_path is explicitly provided, use it.
        # Otherwise, check if DEFAULT_DISTRESS_SNAPSHOT_PATH (v2) exists;
        # if not, fall back to LEGACY_H4A_DISTRESS_SNAPSHOT_PATH if that exists.
        if distress_snapshot_path is not None:
            self.distress_snapshot_path = distress_snapshot_path
        elif os.path.exists(DEFAULT_DISTRESS_SNAPSHOT_PATH):
            self.distress_snapshot_path = DEFAULT_DISTRESS_SNAPSHOT_PATH
        elif os.path.exists(LEGACY_H4A_DISTRESS_SNAPSHOT_PATH):
            self.distress_snapshot_path = LEGACY_H4A_DISTRESS_SNAPSHOT_PATH
        else:
            self.distress_snapshot_path = DEFAULT_DISTRESS_SNAPSHOT_PATH

        # Documentary snapshot path resolution:
        # If documentary_snapshot_path is None, use DEFAULT_DOCUMENTARY_SNAPSHOT_PATH if it exists.
        # If documentary_snapshot_path is explicitly "" or nonexistent, cache is None.
        if documentary_snapshot_path is None:
            if os.path.exists(DEFAULT_DOCUMENTARY_SNAPSHOT_PATH):
                self.documentary_snapshot_path = DEFAULT_DOCUMENTARY_SNAPSHOT_PATH
            else:
                self.documentary_snapshot_path = None
        elif documentary_snapshot_path and os.path.exists(documentary_snapshot_path):
            self.documentary_snapshot_path = documentary_snapshot_path
        else:
            self.documentary_snapshot_path = None

        # Foreign documentary snapshot path resolution:
        if foreign_documentary_snapshot_path is not None:
            self.foreign_documentary_snapshot_path = foreign_documentary_snapshot_path if foreign_documentary_snapshot_path else None
        elif os.path.exists(DEFAULT_FOREIGN_DOCUMENTARY_SNAPSHOT_PATH):
            self.foreign_documentary_snapshot_path = DEFAULT_FOREIGN_DOCUMENTARY_SNAPSHOT_PATH
        else:
            self.foreign_documentary_snapshot_path = None

        self._snapshot_cache: Optional[Dict[str, Any]] = None
        if os.path.exists(self.distress_snapshot_path):
            try:
                with open(self.distress_snapshot_path, "r", encoding="utf-8") as f:
                    self._snapshot_cache = json.load(f)
            except Exception as e:
                logger.warning(f"Could not load pre-sealed distress snapshot from {self.distress_snapshot_path}: {e}")

        self._doc_snapshot_cache: Optional[Dict[str, Any]] = None
        if self.documentary_snapshot_path and os.path.exists(self.documentary_snapshot_path):
            try:
                with open(self.documentary_snapshot_path, "r", encoding="utf-8") as f:
                    self._doc_snapshot_cache = json.load(f)
            except Exception as e:
                logger.warning(f"Could not load documentary snapshot from {self.documentary_snapshot_path}: {e}")

        self._foreign_doc_snapshot_cache: Optional[Dict[str, Any]] = None
        if self.foreign_documentary_snapshot_path and os.path.exists(self.foreign_documentary_snapshot_path):
            try:
                with open(self.foreign_documentary_snapshot_path, "r", encoding="utf-8") as f:
                    self._foreign_doc_snapshot_cache = json.load(f)
            except Exception as e:
                logger.warning(f"Could not load foreign documentary snapshot from {self.foreign_documentary_snapshot_path}: {e}")

    def _get_distress_snapshot_for_cutoff(self, data_cutoff: str) -> Optional[Dict[str, Any]]:
        if not self._explicit_distress_path and data_cutoff:
            cutoff_iso = str(data_cutoff)[:10]
            cutoff_path = os.path.join(
                FEDERALES_DIR, "data", "sec_edgar", f"distress_evidence_snapshot_{cutoff_iso}.json"
            )
            if os.path.exists(cutoff_path):
                if cutoff_path not in self._distress_caches_by_path:
                    try:
                        with open(cutoff_path, "r", encoding="utf-8") as f:
                            self._distress_caches_by_path[cutoff_path] = json.load(f)
                    except Exception as e:
                        logger.warning(f"Could not load cutoff distress snapshot from {cutoff_path}: {e}")
                if cutoff_path in self._distress_caches_by_path:
                    return self._distress_caches_by_path[cutoff_path]
        return self._snapshot_cache

    def _get_doc_snapshot_for_cutoff(self, data_cutoff: str) -> Optional[Dict[str, Any]]:
        if not self._explicit_doc_path and data_cutoff:
            cutoff_iso = str(data_cutoff)[:10]
            cutoff_path = os.path.join(
                FEDERALES_DIR, "data", "sec_edgar", f"sec_documentary_evidence_snapshot_{cutoff_iso}.json"
            )
            if os.path.exists(cutoff_path):
                if cutoff_path not in self._doc_caches_by_path:
                    try:
                        with open(cutoff_path, "r", encoding="utf-8") as f:
                            self._doc_caches_by_path[cutoff_path] = json.load(f)
                    except Exception as e:
                        logger.warning(f"Could not load cutoff documentary snapshot from {cutoff_path}: {e}")
                if cutoff_path in self._doc_caches_by_path:
                    return self._doc_caches_by_path[cutoff_path]
        return self._doc_snapshot_cache

    def extract_distress_ledger(
        self,
        cik: str,
        ticker: str,
        legal_entity_name: str,
        data_cutoff: str,
        documentary_signals: Optional[List[Dict[str, Any]]] = None,
        forbid_raw_sec_access: bool = False,
    ) -> DistressEvidenceLedger:
        """Extracts complete point-in-time distress signals and lifecycle status."""
        norm_cik = str(cik).strip().zfill(10)
        norm_ticker = str(ticker).strip().upper()
        norm_name = str(legal_entity_name).strip()

        # Offline snapshot lookup path
        active_distress_cache = self._get_distress_snapshot_for_cutoff(data_cutoff)
        if forbid_raw_sec_access or not os.path.exists(self.companyfacts_zip_path):
            if active_distress_cache and "entities" in active_distress_cache:
                ent_data = active_distress_cache["entities"].get(norm_cik)
                if ent_data is not None:
                    ledger = DistressEvidenceLedger.from_dict(ent_data)
                    # Adjust point-in-time cutoff eligibility if requested data_cutoff differs
                    if ledger.data_cutoff != data_cutoff:
                        adjusted_signals = []
                        for sig in ledger.signals:
                            sig_dict = sig.model_dump() if hasattr(sig, "model_dump") else sig.dict()
                            sig_dict["cutoff_eligibility"] = sig_dict["filed_at"] <= data_cutoff
                            # Re-evaluate lifecycle_status for RESOLVED or SUPERSEDED signals:
                            # If the resolution occurred after data_cutoff, the signal was still ACTIVE at data_cutoff!
                            res_ev = sig_dict.get("resolution_evidence")
                            if res_ev and sig_dict.get("lifecycle_status") in ("RESOLVED", "SUPERSEDED"):
                                m = re.search(r"filed (\d{4}-\d{2}-\d{2})", res_ev)
                                if m and m.group(1) > data_cutoff:
                                    sig_dict["lifecycle_status"] = DistressLifecycleStatusEnum.ACTIVE.value
                                    sig_dict["resolution_evidence"] = None
                            adjusted_signals.append(DistressEvidenceSignal(**sig_dict))
                        ledger.signals = adjusted_signals
                        ledger.data_cutoff = data_cutoff
                    coverage, missing = resolve_distress_coverage_for_profile(
                        ledger.issuer_reporting_profile,
                        ledger.inspected_sources,
                    )
                    ledger.distress_evidence_coverage = coverage
                    ledger.missing_mandatory_sources = missing
                    ledger.ledger_sha256 = ledger.compute_sha256()
                    return ledger

            if forbid_raw_sec_access:
                raise RuntimeError(
                    f"RAW_SEC_ACCESS_PROHIBITED: Cannot access raw SEC zip in offline mode and CIK {norm_cik} not in distress snapshot."
                )

        signals: List[DistressEvidenceSignal] = []
        inspected_sources: List[str] = ["SECURITY_MASTER", "SEC_ENTITY_NAME"]

        doc_ent: Optional[Dict[str, Any]] = None
        active_doc_cache = self._get_doc_snapshot_for_cutoff(data_cutoff)
        if active_doc_cache and "entities" in active_doc_cache:
            doc_ent = active_doc_cache["entities"].get(norm_cik)
        if (doc_ent is None or doc_ent.get("issuer_reporting_profile") != "DOMESTIC_SEC_FILER") and self._foreign_doc_snapshot_cache and "entities" in self._foreign_doc_snapshot_cache:
            foreign_ent = self._foreign_doc_snapshot_cache["entities"].get(norm_cik)
            if foreign_ent:
                doc_ent = foreign_ent

        if doc_ent:
            issuer_profile = str(doc_ent.get("issuer_reporting_profile") or doc_ent.get("reporting_profile") or IssuerReportingProfileEnum.DOMESTIC_SEC_FILER.value)
        else:
            issuer_profile = IssuerReportingProfileEnum.DOMESTIC_SEC_FILER.value

        # 1. Inspect Entity Legal Name for Liquidating Estates/Trusts
        name_upper = norm_name.upper()
        for kw in LIQUIDATION_ENTITY_KEYWORDS:
            if kw in name_upper:
                signals.append(
                    DistressEvidenceSignal(
                        cik=norm_cik,
                        accession=f"ENTITY-{norm_cik}",
                        form="ENTITY_REGISTRATION",
                        item=None,
                        filed_at="1990-01-01",
                        report_date=None,
                        document_hash=compute_evidence_hash(f"ENTITY-{norm_cik}", "sec:entityName", "1990-01-01"),
                        source_section="SEC_ENTITY_NAME",
                        source_locator="sec:entityName",
                        extraction_method="ENTITY_NAME_TAXONOMY",
                        cutoff_eligibility=True,
                        lifecycle_status=DistressLifecycleStatusEnum.ACTIVE,
                        rule_triggered=RULE_BLOCK_CONFIRMED_LIQUIDATION,
                        numeric_value=None,
                        unit=None,
                        severity_class="BLOCKING",
                        description=f"Entity legal name '{norm_name}' confirms liquidating estate/trust ({kw})",
                    )
                )
                break

        # 1b. Inspect Entity Legal Name for Post-Confirmation Wind-Down Debtor Shell Pattern
        if not any(s.rule_triggered == RULE_BLOCK_CONFIRMED_LIQUIDATION for s in signals):
            m_shell = POST_CONFIRMATION_WINDDOWN_SHELL_RE.search(name_upper)
            if m_shell:
                signals.append(
                    DistressEvidenceSignal(
                        cik=norm_cik,
                        accession=f"ENTITY-{norm_cik}",
                        form="ENTITY_REGISTRATION",
                        item=None,
                        filed_at="1990-01-01",
                        report_date=None,
                        document_hash=compute_evidence_hash(f"ENTITY-{norm_cik}", "sec:entityName", "1990-01-01"),
                        source_section="SEC_ENTITY_NAME",
                        source_locator="sec:entityName",
                        extraction_method="ENTITY_NAME_TAXONOMY",
                        cutoff_eligibility=True,
                        lifecycle_status=DistressLifecycleStatusEnum.ACTIVE,
                        rule_triggered=RULE_BLOCK_CONFIRMED_LIQUIDATION,
                        numeric_value=None,
                        unit=None,
                        severity_class="BLOCKING",
                        description=f"Entity legal name '{norm_name}' confirms post-confirmation wind-down shell pattern ({m_shell.group(0)})",
                    )
                )

        # 2. Inspect Ticker for 5-Character OTC Bankruptcy Q-Suffix
        if len(norm_ticker) == 5 and norm_ticker.endswith("Q"):
            signals.append(
                DistressEvidenceSignal(
                    cik=norm_cik,
                    accession=f"TICKER-{norm_cik}",
                    form="SECURITY_MASTER",
                    item=None,
                    filed_at="1990-01-01",
                    report_date=None,
                    document_hash=compute_evidence_hash(f"TICKER-{norm_cik}", "security:ticker", "1990-01-01"),
                    source_section="SECURITY_MASTER",
                    source_locator="security:ticker",
                    extraction_method="TICKER_Q_SUFFIX_ANALYSIS",
                    cutoff_eligibility=True,
                    lifecycle_status=DistressLifecycleStatusEnum.ACTIVE,
                    rule_triggered=RULE_SIGNAL_OTC_5CHAR_Q_SUFFIX,
                    numeric_value=None,
                    unit=None,
                    severity_class="INFORMATIVE",
                    description=f"5-character OTC ticker symbol '{norm_ticker}' carries distress/bankruptcy Q-suffix",
                )
            )

        # 3. Inspect Primary XBRL Facts from companyfacts.zip
        company_facts: Optional[Dict[str, Any]] = None
        emergence_milestones: List[Dict[str, Any]] = []
        if os.path.exists(self.companyfacts_zip_path):
            try:
                with zipfile.ZipFile(self.companyfacts_zip_path, "r") as z:
                    entry_name = f"CIK{norm_cik}.json"
                    if entry_name in z.namelist():
                        raw_bytes = z.read(entry_name)
                        company_facts = json.loads(raw_bytes.decode("utf-8"))
                        inspected_sources.append("XBRL_COMPANYFACTS")
            except Exception as e:
                logger.error(f"Error reading facts for CIK {norm_cik} from {self.companyfacts_zip_path}: {e}")

        if company_facts is not None:
            us_gaap = company_facts.get("facts", {}).get("us-gaap", {})

            # 3a. Liquidation basis of accounting tags
            for tag, tdata in us_gaap.items():
                if tag.startswith("LiquidationBasisOfAccounting"):
                    for unit, flist in tdata.get("units", {}).items():
                        for f in flist:
                            filed = str(f.get("filed", ""))
                            end = str(f.get("end", ""))
                            accn = str(f.get("accn", ""))
                            form = str(f.get("form", ""))
                            val = f.get("val")
                            is_eligible = (filed <= data_cutoff)

                            signals.append(
                                DistressEvidenceSignal(
                                    cik=norm_cik,
                                    accession=accn,
                                    form=form,
                                    item=None,
                                    filed_at=filed,
                                    report_date=end,
                                    document_hash=compute_evidence_hash(accn, tag, end),
                                    source_section="XBRL_FACTS",
                                    source_locator=f"us-gaap:{tag}",
                                    extraction_method="XBRL_COMPANYFACTS",
                                    cutoff_eligibility=is_eligible,
                                    lifecycle_status=DistressLifecycleStatusEnum.ACTIVE,
                                    rule_triggered=RULE_BLOCK_CONFIRMED_LIQUIDATION,
                                    numeric_value=float(val) if val is not None else None,
                                    unit=unit,
                                    severity_class="BLOCKING",
                                    description=f"Liquidation basis of accounting tag '{tag}' reported with value {val}",
                                )
                            )

            # 3b. Collect bankruptcy facts and emergence milestones
            pos_bankruptcy_facts: List[Dict[str, Any]] = []

            # Fresh start adjustments indicate emergence
            for tag, tdata in us_gaap.items():
                if tag.startswith("FreshStartAdjustment"):
                    for unit, flist in tdata.get("units", {}).items():
                        for f in flist:
                            emergence_milestones.append({
                                "filed": str(f.get("filed", "")),
                                "end": str(f.get("end", "")),
                                "accn": str(f.get("accn", "")),
                                "form": str(f.get("form", "")),
                                "tag": tag,
                                "type": "FRESH_START",
                            })

            # LiabilitiesSubjectToCompromise tags
            for tag in COMPROMISE_LIABILITY_TAGS:
                if tag in us_gaap:
                    for unit, flist in us_gaap[tag].get("units", {}).items():
                        for f in flist:
                            val = f.get("val")
                            filed = str(f.get("filed", ""))
                            end = str(f.get("end", ""))
                            accn = str(f.get("accn", ""))
                            form = str(f.get("form", ""))
                            if val is not None and val > 0:
                                pos_bankruptcy_facts.append({
                                    "tag": tag,
                                    "val": val,
                                    "filed": filed,
                                    "end": end,
                                    "accn": accn,
                                    "form": form,
                                    "unit": unit,
                                })
                            elif val == 0:
                                emergence_milestones.append({
                                    "tag": tag,
                                    "val": 0,
                                    "filed": filed,
                                    "end": end,
                                    "accn": accn,
                                    "form": form,
                                    "unit": unit,
                                    "type": "ZERO_LIAB",
                                })

            # ReorganizationItems / DebtorReorganizationItems
            reorg_tags = [t for t in us_gaap if t.startswith("DebtorReorganizationItems") or t in ("ReorganizationItems", "ReorganizationValue")]
            for tag in reorg_tags:
                for unit, flist in us_gaap[tag].get("units", {}).items():
                    for f in flist:
                        val = f.get("val")
                        filed = str(f.get("filed", ""))
                        end = str(f.get("end", ""))
                        accn = str(f.get("accn", ""))
                        form = str(f.get("form", ""))
                        if val is not None and val != 0:
                            pos_bankruptcy_facts.append({
                                "tag": tag,
                                "val": val,
                                "filed": filed,
                                "end": end,
                                "accn": accn,
                                "form": form,
                                "unit": unit,
                            })

            # Sort positive bankruptcy facts chronologically
            pos_bankruptcy_facts.sort(key=lambda x: (x["filed"], x["end"]))

            # Collect periodic balance sheet positive equity facts for superseding analysis
            positive_equity_facts: List[Dict[str, Any]] = []
            for tag in ("StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"):
                if tag in us_gaap:
                    for unit, flist in us_gaap[tag].get("units", {}).items():
                        for f in flist:
                            val = f.get("val")
                            if val is not None and val > 0:
                                positive_equity_facts.append({
                                    "tag": tag,
                                    "val": val,
                                    "filed": str(f.get("filed", "")),
                                    "end": str(f.get("end", "")),
                                    "accn": str(f.get("accn", "")),
                                    "form": str(f.get("form", "")),
                                })
            positive_equity_facts.sort(key=lambda x: (x["filed"], x["end"]))

            # Process positive bankruptcy facts into signals with point-in-time lifecycle
            for b in pos_bankruptcy_facts:
                filed = b["filed"]
                end = b["end"]
                is_eligible = (filed <= data_cutoff)

                # A bankruptcy fact is RESOLVED if an emergence milestone at or after the period end
                # was filed on or before data_cutoff
                resolution: Optional[str] = None
                for m in emergence_milestones:
                    if m["filed"] <= data_cutoff:
                        is_resolved = False
                        if m["end"] >= end:
                            is_resolved = True
                        elif m["type"] == "FRESH_START" and end[:4] <= m["end"][:4]:
                            is_resolved = True

                        if is_resolved:
                            resolution = (
                                f"Emerged from Chapter 11 via {m['form']} accession {m['accn']} "
                                f"filed {m['filed']} reporting emergence / zero liabilities subject to compromise "
                                f"({m.get('tag')}, period end {m.get('end')})."
                            )
                            break

                if resolution:
                    lifecycle = DistressLifecycleStatusEnum.RESOLVED
                else:
                    # Check if superseded by subsequent healthy periodic balance sheet:
                    # StockholdersEquity > 0 at s_end > b["end"] filed <= data_cutoff,
                    # where int(s_end[:4]) > int(end[:4]) (at least a later fiscal year)
                    # AND NO positive bankruptcy/reorganization facts with filed <= data_cutoff and end >= s_end
                    superseding_sheet: Optional[Dict[str, Any]] = None
                    for s in positive_equity_facts:
                        s_filed = s["filed"]
                        s_end = s["end"]
                        if s_filed <= data_cutoff and s_end > end:
                            try:
                                is_later_year = int(s_end[:4]) > int(end[:4])
                            except (ValueError, TypeError):
                                is_later_year = False
                            if is_later_year:
                                has_subsequent_distress = any(
                                    b_other["filed"] <= data_cutoff and b_other["end"] >= s_end
                                    for b_other in pos_bankruptcy_facts
                                )
                                if not has_subsequent_distress:
                                    superseding_sheet = s
                                    break

                    if superseding_sheet:
                        lifecycle = DistressLifecycleStatusEnum.SUPERSEDED
                        resolution = (
                            f"Superseded by subsequent balance sheet ({superseding_sheet['form']} accession {superseding_sheet['accn']} "
                            f"filed {superseding_sheet['filed']}, period end {superseding_sheet['end']}) "
                            f"reporting positive stockholders equity and zero compromise/reorganization items."
                        )
                    else:
                        lifecycle = DistressLifecycleStatusEnum.ACTIVE

                signals.append(
                    DistressEvidenceSignal(
                        cik=norm_cik,
                        accession=b["accn"],
                        form=b["form"],
                        item=None,
                        filed_at=filed,
                        report_date=end,
                        document_hash=compute_evidence_hash(b["accn"], b["tag"], end),
                        source_section="XBRL_FACTS",
                        source_locator=f"us-gaap:{b['tag']}",
                        extraction_method="XBRL_COMPANYFACTS",
                        cutoff_eligibility=is_eligible,
                        lifecycle_status=lifecycle,
                        rule_triggered=RULE_BLOCK_ACTIVE_BANKRUPTCY_CHAPTER_11,
                        numeric_value=float(b["val"]),
                        unit=b["unit"],
                        severity_class="BLOCKING",
                        resolution_evidence=resolution,
                        description=f"Chapter 11 reorganization/compromise fact '{b['tag']}' reported with value {b['val']}",
                    )
                )

            # 3c. Debt default tags
            default_tags = ("DebtDefaultLongtermDebtAmount", "DebtDefaultShorttermDebtAmount")
            for tag in default_tags:
                if tag in us_gaap:
                    flist = us_gaap[tag].get("units", {}).get("USD", [])
                    flist_sorted = sorted(flist, key=lambda x: (str(x.get("filed", "")), str(x.get("end", ""))))
                    for f in flist_sorted:
                        val = f.get("val")
                        filed = str(f.get("filed", ""))
                        end = str(f.get("end", ""))
                        accn = str(f.get("accn", ""))
                        form = str(f.get("form", ""))
                        if val is not None and val > 0:
                            is_eligible = (filed <= data_cutoff)
                            # Cured if a later filing <= data_cutoff reports val == 0
                            cured = any(
                                z.get("val") == 0 and str(z.get("filed", "")) > filed and str(z.get("filed", "")) <= data_cutoff
                                for z in flist_sorted
                            )
                            signals.append(
                                DistressEvidenceSignal(
                                    cik=norm_cik,
                                    accession=accn,
                                    form=form,
                                    item=None,
                                    filed_at=filed,
                                    report_date=end,
                                    document_hash=compute_evidence_hash(accn, tag, end),
                                    source_section="XBRL_FACTS",
                                    source_locator=f"us-gaap:{tag}",
                                    extraction_method="XBRL_COMPANYFACTS",
                                    cutoff_eligibility=is_eligible,
                                    lifecycle_status=DistressLifecycleStatusEnum.RESOLVED if cured else DistressLifecycleStatusEnum.ACTIVE,
                                    rule_triggered=RULE_WARN_DEBT_DEFAULT_NO_INSOLVENCY,
                                    numeric_value=float(val),
                                    unit="USD",
                                    severity_class="WARNING_NON_BLOCKING",
                                    description=f"Debt default reported without terminal insolvency ({tag}={val})",
                                )
                            )

            # 3d. Negative stockholders equity at latest balance sheet <= data_cutoff
            equity_tags = (
                "StockholdersEquity",
                "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
                "Equity",
                "EquityAttributableToOwnersOfParent",
            )
            latest_equity: Optional[Dict[str, Any]] = None
            latest_equity_unit: str = "USD"
            latest_equity_tax: str = "us-gaap"
            for tax_prefix, tax_dict in (("us-gaap", us_gaap), ("ifrs-full", company_facts.get("facts", {}).get("ifrs-full", {}))):
                for tag in equity_tags:
                    if tag in tax_dict:
                        for unit, flist in tax_dict[tag].get("units", {}).items():
                            for f in flist:
                                f_filed = str(f.get("filed", ""))
                                f_end = str(f.get("end", ""))
                                if f_filed <= data_cutoff:
                                    if latest_equity is None or (f_end, f_filed) > (str(latest_equity.get("end", "")), str(latest_equity.get("filed", ""))):
                                        latest_equity = dict(f)
                                        latest_equity["tag"] = tag
                                        latest_equity_unit = unit
                                        latest_equity_tax = tax_prefix

            if latest_equity and latest_equity.get("val") is not None and latest_equity["val"] < 0:
                signals.append(
                    DistressEvidenceSignal(
                        cik=norm_cik,
                        accession=str(latest_equity.get("accn", "")),
                        form=str(latest_equity.get("form", "")),
                        item=None,
                        filed_at=str(latest_equity.get("filed", "")),
                        report_date=str(latest_equity.get("end", "")),
                        document_hash=compute_evidence_hash(
                            str(latest_equity.get("accn", "")), latest_equity["tag"], str(latest_equity.get("end", ""))
                        ),
                        source_section="XBRL_FACTS",
                        source_locator=f"{latest_equity_tax}:{latest_equity['tag']}",
                        extraction_method="XBRL_COMPANYFACTS",
                        cutoff_eligibility=True,
                        lifecycle_status=DistressLifecycleStatusEnum.ACTIVE,
                        rule_triggered=RULE_WARN_NEGATIVE_STOCKHOLDERS_EQUITY,
                        numeric_value=float(latest_equity["val"]),
                        unit=latest_equity_unit,
                        severity_class="WARNING_NON_BLOCKING",
                        description=f"Negative stockholders equity ({latest_equity['val']} {latest_equity_unit}) at latest balance sheet",
                    )
                )

        # 4a. Integrate Governed Documentary Signals from Snapshot
        if doc_ent:
            if doc_ent.get("submissions_available") and issuer_profile == IssuerReportingProfileEnum.DOMESTIC_SEC_FILER.value:
                inspected_sources.append("SEC_SUBMISSIONS_8K_ITEMS")
            if doc_ent.get("foreign_6k_current_reports_inspected") and issuer_profile == IssuerReportingProfileEnum.FOREIGN_PRIVATE_ISSUER.value:
                inspected_sources.append("SEC_FOREIGN_6K_CURRENT_REPORTS")

            periodic_list = doc_ent.get("periodic_filings_inspected", [])
            has_auditor_opinion = any(
                p.get("form") in ("10-K", "10-KT", "20-F", "20-F/A", "40-F", "40-F/A") and p.get("opinion_type") not in (None, "UNINSPECTED")
                for p in periodic_list
            )
            if has_auditor_opinion:
                inspected_sources.append("SEC_PERIODIC_AUDITOR_OPINION")

            has_notes = any("FINANCIAL_STATEMENT_NOTES" in p.get("inspected_sections", []) for p in periodic_list)
            if has_notes:
                inspected_sources.append("SEC_PERIODIC_NOTES_DEBT_GC")

            # Periodic filings inspection
            for p in periodic_list:
                p_filed = str(p.get("filed_at", ""))
                p_acc_dt = str(p.get("acceptance_datetime", ""))
                p_end = str(p.get("report_date", "")) or None
                p_form = str(p.get("form", "10-K"))
                p_accn = str(p.get("accession", f"DOC-{norm_cik}"))
                p_sha = str(p.get("document_sha256", ""))
                if not p_sha:
                    p_sha = hashlib.sha256(f"{p_accn}:{p_form}".encode("utf-8")).hexdigest()

                is_eligible = (p_filed <= data_cutoff)
                if p_acc_dt:
                    is_eligible = is_eligible and (p_acc_dt[:10] <= data_cutoff)

                # Auditor Going Concern (PCAOB AS 2415) & Notes Going Concern (ASC 205-40)
                aud_gc = bool(p.get("auditor_going_concern", False))
                notes_gc = str(p.get("notes_going_concern_status", "NONE")).upper()

                if aud_gc or notes_gc in ("SUBSTANTIAL_DOUBT", "AUDITOR_SUBSTANTIAL_DOUBT", "ALLEVIATED"):
                    res_evidence = None
                    if notes_gc == "ALLEVIATED":
                        res_evidence = f"Going concern doubt alleviated in management notes (ASC 205-40) in {p_form} {p_accn}."
                    else:
                        for p_sub in periodic_list:
                            sub_filed = str(p_sub.get("filed_at", ""))
                            sub_acc_dt = str(p_sub.get("acceptance_datetime", ""))
                            sub_form = str(p_sub.get("form", ""))
                            sub_eligible = (sub_filed <= data_cutoff) and (sub_acc_dt[:10] <= data_cutoff if sub_acc_dt else True)
                            if sub_eligible and sub_filed > p_filed and sub_form in ("10-K", "10-KT", "20-F", "20-F/A", "40-F", "40-F/A"):
                                if p_sub.get("opinion_type") == "UNQUALIFIED" and not p_sub.get("auditor_going_concern"):
                                    res_evidence = f"Resolved by subsequent clean audited {sub_form} (accession {p_sub.get('accession')} filed {sub_filed}) with UNQUALIFIED opinion."
                                    break

                    signals.append(
                        DistressEvidenceSignal(
                            cik=norm_cik,
                            accession=p_accn,
                            form=p_form,
                            item="going_concern",
                            filed_at=p_filed,
                            report_date=p_end,
                            document_hash=p_sha,
                            source_section="AUDIT_OPINION" if aud_gc else "FINANCIAL_STATEMENT_NOTES",
                            source_locator=str(p.get("opinion_locator") or p.get("notes_going_concern_locator") or "audit:going_concern"),
                            extraction_method="DOCUMENTARY_PERIODIC_INSPECTION",
                            cutoff_eligibility=is_eligible,
                            lifecycle_status=DistressLifecycleStatusEnum.RESOLVED if res_evidence else DistressLifecycleStatusEnum.ACTIVE,
                            rule_triggered=RULE_WARN_GOING_CONCERN_DOUBT,
                            numeric_value=None,
                            unit=None,
                            severity_class="WARNING_NON_BLOCKING",
                            resolution_evidence=res_evidence,
                            description=str(p.get("opinion_excerpt") or "Auditor or management substantial doubt regarding going concern"),
                            acceptance_datetime=p_acc_dt or None,
                        )
                    )

                # Covenant breach
                cov_breach = bool(p.get("covenant_breach_active", False))
                if cov_breach:
                    res_cov = None
                    for p_sub in periodic_list:
                        sub_filed = str(p_sub.get("filed_at", ""))
                        sub_acc_dt = str(p_sub.get("acceptance_datetime", ""))
                        sub_eligible = (sub_filed <= data_cutoff) and (sub_acc_dt[:10] <= data_cutoff if sub_acc_dt else True)
                        if sub_eligible and sub_filed > p_filed and not p_sub.get("covenant_breach_active"):
                            res_cov = f"Covenant compliance restored in subsequent {p_sub.get('form')} {p_sub.get('accession')} filed {sub_filed}."
                            break

                    signals.append(
                        DistressEvidenceSignal(
                            cik=norm_cik,
                            accession=p_accn,
                            form=p_form,
                            item="covenant_breach",
                            filed_at=p_filed,
                            report_date=p_end,
                            document_hash=p_sha,
                            source_section="FINANCIAL_STATEMENT_NOTES",
                            source_locator=str(p.get("covenant_breach_locator") or "notes:debt_covenants"),
                            extraction_method="DOCUMENTARY_PERIODIC_INSPECTION",
                            cutoff_eligibility=is_eligible,
                            lifecycle_status=DistressLifecycleStatusEnum.RESOLVED if res_cov else DistressLifecycleStatusEnum.ACTIVE,
                            rule_triggered=RULE_WARN_COVENANT_BREACH_NO_INSOLVENCY,
                            numeric_value=None,
                            unit=None,
                            severity_class="WARNING_NON_BLOCKING",
                            resolution_evidence=res_cov,
                            description="Unwaived debt financial covenant breach disclosed in periodic notes",
                            acceptance_datetime=p_acc_dt or None,
                        )
                    )

                # Liquidation / cessation
                liq_active = bool(p.get("liquidation_or_cessation_active", False))
                if liq_active:
                    signals.append(
                        DistressEvidenceSignal(
                            cik=norm_cik,
                            accession=p_accn,
                            form=p_form,
                            item="liquidation_or_cessation",
                            filed_at=p_filed,
                            report_date=p_end,
                            document_hash=p_sha,
                            source_section="PERIODIC_DISCLOSURE",
                            source_locator=str(p.get("liquidation_locator") or "filing:liquidation_or_cessation"),
                            extraction_method="DOCUMENTARY_PERIODIC_INSPECTION",
                            cutoff_eligibility=is_eligible,
                            lifecycle_status=DistressLifecycleStatusEnum.ACTIVE,
                            rule_triggered=RULE_BLOCK_CONFIRMED_LIQUIDATION,
                            numeric_value=None,
                            unit=None,
                            severity_class="BLOCKING",
                            description="Confirmed liquidation or cessation of operations disclosed in periodic report",
                            acceptance_datetime=p_acc_dt or None,
                        )
                    )

            # Form 8-K Current Reports
            for r in doc_ent.get("current_reports_8k", []):
                r_filed = str(r.get("filed_at", ""))
                r_acc_dt = str(r.get("acceptance_datetime", ""))
                r_end = str(r.get("report_date", "")) or None
                r_form = str(r.get("form", "8-K"))
                r_accn = str(r.get("accession", f"8K-{norm_cik}"))
                r_sha = str(r.get("entry_sha256", ""))
                if not r_sha:
                    r_sha = hashlib.sha256(f"{r_accn}:{r_form}".encode("utf-8")).hexdigest()

                is_eligible = (r_filed <= data_cutoff)
                if r_acc_dt:
                    is_eligible = is_eligible and (r_acc_dt[:10] <= data_cutoff)

                items = [str(it).strip() for it in r.get("items", [])]
                for it in items:
                    it_norm = it.lower().replace("item", "").strip()
                    if it_norm in ("1.03", "1_03"):
                        res_text = None
                        if emergence_milestones:
                            for m in emergence_milestones:
                                if m["filed"] <= data_cutoff and m["filed"] >= r_filed:
                                    if m.get("end", "") >= r_filed or m.get("type") == "FRESH_START":
                                        res_text = f"Emerged from Chapter 11 via {m['form']} accession {m['accn']} filed {m['filed']}."
                                        break
                        signals.append(
                            DistressEvidenceSignal(
                                cik=norm_cik,
                                accession=r_accn,
                                form=r_form,
                                item="Item 1.03",
                                filed_at=r_filed,
                                report_date=r_end,
                                document_hash=r_sha,
                                source_section="FORM_8K_ITEM",
                                source_locator=f"8-K:Item{it}",
                                extraction_method="DOCUMENTARY_8K_SUBMISSION",
                                cutoff_eligibility=is_eligible,
                                lifecycle_status=DistressLifecycleStatusEnum.RESOLVED if res_text else DistressLifecycleStatusEnum.ACTIVE,
                                rule_triggered=RULE_BLOCK_FORM_8K_ITEM_1_03_ACTIVE,
                                numeric_value=None,
                                unit=None,
                                severity_class="BLOCKING",
                                resolution_evidence=res_text,
                                description=f"Form 8-K Item {it} Bankruptcy or Receivership proceeding filed",
                                acceptance_datetime=r_acc_dt or None,
                            )
                        )
                    elif it_norm in ("2.04", "2_04"):
                        res_text = None
                        if emergence_milestones:
                            for m in emergence_milestones:
                                if m["filed"] <= data_cutoff and m["filed"] >= r_filed:
                                    if m.get("end", "") >= r_filed or m.get("type") == "FRESH_START":
                                        res_text = f"Emerged from Chapter 11 / resolved via {m['form']} accession {m['accn']} filed {m['filed']}."
                                        break
                        signals.append(
                            DistressEvidenceSignal(
                                cik=norm_cik,
                                accession=r_accn,
                                form=r_form,
                                item="Item 2.04",
                                filed_at=r_filed,
                                report_date=r_end,
                                document_hash=r_sha,
                                source_section="FORM_8K_ITEM",
                                source_locator=f"8-K:Item{it}",
                                extraction_method="DOCUMENTARY_8K_SUBMISSION",
                                cutoff_eligibility=is_eligible,
                                lifecycle_status=DistressLifecycleStatusEnum.RESOLVED if res_text else DistressLifecycleStatusEnum.ACTIVE,
                                rule_triggered=RULE_WARN_DEBT_DEFAULT_NO_INSOLVENCY,
                                numeric_value=None,
                                unit=None,
                                severity_class="WARNING_NON_BLOCKING",
                                resolution_evidence=res_text,
                                description=f"Form 8-K Item {it} Acceleration of direct financial obligation",
                                acceptance_datetime=r_acc_dt or None,
                            )
                        )
                    elif it_norm in ("4.02", "4_02"):
                        res_text = None
                        for p in periodic_list:
                            p_filed = str(p.get("filed_at", ""))
                            p_acc_dt = str(p.get("acceptance_datetime", ""))
                            p_form = str(p.get("form", ""))
                            p_eligible = (p_filed <= data_cutoff) and (p_acc_dt[:10] <= data_cutoff if p_acc_dt else True)
                            if p_eligible and p_filed > r_filed and p_form in ("10-K", "10-KT", "20-F", "20-F/A", "40-F", "40-F/A"):
                                if p.get("opinion_type") == "UNQUALIFIED":
                                    res_text = f"Resolved by subsequent clean audited {p_form} (accession {p.get('accession')} filed {p_filed}) with UNQUALIFIED opinion."
                                    break
                        signals.append(
                            DistressEvidenceSignal(
                                cik=norm_cik,
                                accession=r_accn,
                                form=r_form,
                                item="Item 4.02",
                                filed_at=r_filed,
                                report_date=r_end,
                                document_hash=r_sha,
                                source_section="FORM_8K_ITEM",
                                source_locator=f"8-K:Item{it}",
                                extraction_method="DOCUMENTARY_8K_SUBMISSION",
                                cutoff_eligibility=is_eligible,
                                lifecycle_status=DistressLifecycleStatusEnum.RESOLVED if res_text else DistressLifecycleStatusEnum.ACTIVE,
                                rule_triggered=RULE_WARN_FORM_8K_ITEM_4_02_NON_RELIANCE,
                                numeric_value=None,
                                unit=None,
                                severity_class="WARNING_NON_BLOCKING",
                                resolution_evidence=res_text,
                                description=f"Form 8-K Item {it} Non-reliance on previously issued financial statements",
                                acceptance_datetime=r_acc_dt or None,
                            )
                        )

        # 4b. Integrate Synthetic / Direct Documentary Signals (if provided)
        if documentary_signals:
            inspected_sources.append("DOCUMENTARY_SIGNALS_INJECTED")
            for doc in documentary_signals:
                doc_cik = str(doc.get("cik", "")).strip().zfill(10)
                if doc_cik != norm_cik:
                    continue

                d_filed = str(doc.get("filed_at", ""))
                d_end = str(doc.get("report_date", "")) or None
                d_form = str(doc.get("form", "8-K"))
                d_item = str(doc.get("item", ""))
                d_accn = str(doc.get("accession", f"DOC-{norm_cik}"))
                is_eligible = (d_filed <= data_cutoff)

                d_item_norm = d_item.lower().replace("item", "").strip()
                if d_item_norm in ("1.03", "1_03"):
                    # Form 8-K Item 1.03 Bankruptcy or Receivership
                    # Check if an emergence milestone resolved it
                    res_text = None
                    if emergence_milestones:
                        for m in emergence_milestones:
                            if m["filed"] <= data_cutoff and m["filed"] >= d_filed:
                                if m.get("end", "") >= d_filed or m.get("type") == "FRESH_START":
                                    res_text = f"Emerged from Chapter 11 via {m['form']} accession {m['accn']} filed {m['filed']}."
                                    break

                    signals.append(
                        DistressEvidenceSignal(
                            cik=norm_cik,
                            accession=d_accn,
                            form=d_form,
                            item="Item 1.03",
                            filed_at=d_filed,
                            report_date=d_end,
                            document_hash=compute_evidence_hash(d_accn, "8-K:Item1.03", d_filed),
                            source_section="FORM_8K_ITEM",
                            source_locator="Item 1.03",
                            extraction_method="DOCUMENTARY_SUBMISSION",
                            cutoff_eligibility=is_eligible,
                            lifecycle_status=DistressLifecycleStatusEnum.RESOLVED if res_text else DistressLifecycleStatusEnum.ACTIVE,
                            rule_triggered=RULE_BLOCK_FORM_8K_ITEM_1_03_ACTIVE,
                            severity_class="BLOCKING",
                            resolution_evidence=res_text,
                            description="Form 8-K Item 1.03 Bankruptcy or Receivership proceeding filed",
                        )
                    )
                elif d_item_norm in ("2.04", "2_04"):
                    signals.append(
                        DistressEvidenceSignal(
                            cik=norm_cik,
                            accession=d_accn,
                            form=d_form,
                            item="Item 2.04",
                            filed_at=d_filed,
                            report_date=d_end,
                            document_hash=compute_evidence_hash(d_accn, "8-K:Item2.04", d_filed),
                            source_section="FORM_8K_ITEM",
                            source_locator="Item 2.04",
                            extraction_method="DOCUMENTARY_SUBMISSION",
                            cutoff_eligibility=is_eligible,
                            lifecycle_status=DistressLifecycleStatusEnum.ACTIVE,
                            rule_triggered=RULE_WARN_DEBT_DEFAULT_NO_INSOLVENCY,
                            severity_class="WARNING_NON_BLOCKING",
                            description="Form 8-K Item 2.04 Acceleration of direct financial obligation",
                        )
                    )
                elif d_item_norm in ("4.02", "4_02"):
                    signals.append(
                        DistressEvidenceSignal(
                            cik=norm_cik,
                            accession=d_accn,
                            form=d_form,
                            item="Item 4.02",
                            filed_at=d_filed,
                            report_date=d_end,
                            document_hash=compute_evidence_hash(d_accn, "8-K:Item4.02", d_filed),
                            source_section="FORM_8K_ITEM",
                            source_locator="Item 4.02",
                            extraction_method="DOCUMENTARY_SUBMISSION",
                            cutoff_eligibility=is_eligible,
                            lifecycle_status=DistressLifecycleStatusEnum.ACTIVE,
                            rule_triggered=RULE_WARN_FORM_8K_ITEM_4_02_NON_RELIANCE,
                            severity_class="WARNING_NON_BLOCKING",
                            description="Form 8-K Item 4.02 Non-reliance on previously issued financial statements",
                        )
                    )
                elif "going_concern" in d_item_norm:
                    is_alleviated = bool(doc.get("is_alleviated_or_negated", False))
                    signals.append(
                        DistressEvidenceSignal(
                            cik=norm_cik,
                            accession=d_accn,
                            form=d_form,
                            item="going_concern",
                            filed_at=d_filed,
                            report_date=d_end,
                            document_hash=compute_evidence_hash(d_accn, "AUDIT:going_concern", d_filed),
                            source_section="AUDIT_OPINION",
                            source_locator="audit:going_concern",
                            extraction_method="DOCUMENTARY_SUBMISSION",
                            cutoff_eligibility=is_eligible,
                            lifecycle_status=DistressLifecycleStatusEnum.RESOLVED if is_alleviated else DistressLifecycleStatusEnum.ACTIVE,
                            rule_triggered=RULE_WARN_GOING_CONCERN_DOUBT,
                            severity_class="WARNING_NON_BLOCKING",
                            description=str(doc.get("description", "Auditor substantial doubt regarding going concern")),
                        )
                    )
                elif "covenant_breach" in d_item_norm:
                    signals.append(
                        DistressEvidenceSignal(
                            cik=norm_cik,
                            accession=d_accn,
                            form=d_form,
                            item="covenant_breach",
                            filed_at=d_filed,
                            report_date=d_end,
                            document_hash=compute_evidence_hash(d_accn, "NOTE:covenant_breach", d_filed),
                            source_section="FINANCIAL_NOTES",
                            source_locator="note:covenant_breach",
                            extraction_method="DOCUMENTARY_SUBMISSION",
                            cutoff_eligibility=is_eligible,
                            lifecycle_status=DistressLifecycleStatusEnum.ACTIVE,
                            rule_triggered=RULE_WARN_COVENANT_BREACH_NO_INSOLVENCY,
                            severity_class="WARNING_NON_BLOCKING",
                            description=str(doc.get("description", "Debt financial covenant breach disclosed")),
                        )
                    )
                elif "cessation_of_operations" in d_item_norm:
                    signals.append(
                        DistressEvidenceSignal(
                            cik=norm_cik,
                            accession=d_accn,
                            form=d_form,
                            item="cessation_of_operations",
                            filed_at=d_filed,
                            report_date=d_end,
                            document_hash=compute_evidence_hash(d_accn, "FILING:cessation_of_operations", d_filed),
                            source_section="PRIMARY_FILING",
                            source_locator="filing:cessation_of_operations",
                            extraction_method="DOCUMENTARY_SUBMISSION",
                            cutoff_eligibility=is_eligible,
                            lifecycle_status=DistressLifecycleStatusEnum.ACTIVE,
                            rule_triggered=RULE_BLOCK_CONFIRMED_CESSATION_OF_OPERATIONS,
                            severity_class="BLOCKING",
                            description=str(doc.get("description", "Permanent cessation of core revenue-generating operations")),
                        )
                    )

        coverage, missing = resolve_distress_coverage_for_profile(
            issuer_profile=issuer_profile,
            inspected_sources=inspected_sources,
        )

        ledger = DistressEvidenceLedger(
            cik=norm_cik,
            ticker=norm_ticker,
            legal_entity_name=norm_name,
            data_cutoff=data_cutoff,
            distress_evidence_coverage=coverage,
            issuer_reporting_profile=issuer_profile,
            signals=signals,
            inspected_sources=sorted(list(set(inspected_sources))),
            missing_mandatory_sources=missing,
            generated_at_utc=datetime.now(timezone.utc).isoformat(),
        )
        ledger.ledger_sha256 = ledger.compute_sha256()
        return ledger

    @staticmethod
    def evaluate_distress_gate(
        ledger: DistressEvidenceLedger,
    ) -> Tuple[DistressGateResultEnum, Optional[str], List[str]]:
        """Evaluates gate result from evidence ledger."""
        if (
            ledger.distress_evidence_coverage == DistressCoverageEnum.UNAVAILABLE
            or (
                ledger.issuer_reporting_profile == IssuerReportingProfileEnum.FOREIGN_PRIVATE_ISSUER.value
                and ledger.distress_evidence_coverage != DistressCoverageEnum.COMPLETE
            )
        ):
            return (
                DistressGateResultEnum.DISTRESS_EVIDENCE_INCOMPLETE,
                "DISTRESS_EVIDENCE_INCOMPLETE",
                [],
            )

        active_blocking: List[DistressEvidenceSignal] = []
        active_warnings: List[DistressEvidenceSignal] = []

        for sig in ledger.signals:
            if sig.cutoff_eligibility and sig.lifecycle_status == DistressLifecycleStatusEnum.ACTIVE:
                if sig.severity_class == "BLOCKING":
                    active_blocking.append(sig)
                elif sig.severity_class == "WARNING_NON_BLOCKING":
                    active_warnings.append(sig)

        if active_blocking:
            # Map rule to canonical blocking reason
            first_rule = active_blocking[0].rule_triggered
            if first_rule in (
                RULE_BLOCK_ACTIVE_BANKRUPTCY_CHAPTER_11,
                RULE_BLOCK_CHAPTER_7_OR_RECEIVERSHIP,
                RULE_BLOCK_FORM_8K_ITEM_1_03_ACTIVE,
                RULE_BLOCK_ACTIVE_INSOLVENCY_PROCEEDING,
            ):
                blocking_reason = "BANKRUPTCY_OR_RECEIVERSHIP"
            elif first_rule == RULE_BLOCK_CONFIRMED_LIQUIDATION:
                blocking_reason = "LIQUIDATION"
            elif first_rule == RULE_BLOCK_CONFIRMED_CESSATION_OF_OPERATIONS:
                blocking_reason = "CESSATION_OF_OPERATIONS"
            else:
                blocking_reason = "DISTRESS_BLOCKED"

            return (
                DistressGateResultEnum.DISTRESS_BLOCKED,
                blocking_reason,
                sorted(list(set(w.rule_triggered for w in active_warnings))),
            )

        if active_warnings:
            return (
                DistressGateResultEnum.DISTRESS_WARNING_NON_BLOCKING,
                None,
                sorted(list(set(w.rule_triggered for w in active_warnings))),
            )

        return (
            DistressGateResultEnum.NO_BLOCKING_EVIDENCE_FOUND,
            None,
            [],
        )

    def build_evidence_snapshot(
        self,
        cohort_entities: List[Dict[str, str]],
        data_cutoff: str,
        output_path: Optional[str] = None,
        documentary_signals: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Builds and serializes canonical distress evidence snapshot dictionary."""
        out_p = output_path or self.distress_snapshot_path
        entities_dict: Dict[str, Any] = {}

        for ent in cohort_entities:
            c = str(ent["cik"]).strip().zfill(10)
            t = str(ent.get("ticker", "")).strip()
            name = str(ent.get("legal_entity_name") or ent.get("company_name", "")).strip()

            ledger = self.extract_distress_ledger(
                cik=c,
                ticker=t,
                legal_entity_name=name,
                data_cutoff=data_cutoff,
                documentary_signals=documentary_signals,
                forbid_raw_sec_access=False,
            )
            entities_dict[c] = ledger.to_dict()

        artifact_id = "distress_evidence_snapshot_v2" if "v2" in str(out_p) else "distress_evidence_snapshot"
        schema_version = "2.0.0" if "v2" in str(out_p) else "1.0.0"
        mandate = "DEC-20261026-038_FAST-INC-03" if "v2" in str(out_p) else "DEC-20261026-038"

        snapshot_payload = {
            "artifact_id": artifact_id,
            "schema_version": schema_version,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "data_cutoff": data_cutoff,
            "governance_mandate": mandate,
            "total_entities": len(entities_dict),
            "entities": entities_dict,
        }

        canon_bytes = json.dumps(snapshot_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        snapshot_payload["snapshot_sha256"] = hashlib.sha256(canon_bytes).hexdigest()

        os.makedirs(os.path.dirname(os.path.abspath(out_p)), exist_ok=True)
        with open(out_p, "w", encoding="utf-8") as f:
            json.dump(snapshot_payload, f, indent=2)
            f.write("\n")

        self._snapshot_cache = snapshot_payload
        logger.info(f"Sealed distress evidence snapshot with {len(entities_dict)} entities to {out_p}")
        return snapshot_payload
