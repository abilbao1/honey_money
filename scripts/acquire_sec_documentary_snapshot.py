# -*- coding: utf-8 -*-
"""Authorized Standalone SEC Documentary Evidence Snapshot Acquisition (DEC-20261101-044).

Operates strictly in the data-acquisition layer outside offline analytical scoring runtime.
Acquires point-in-time primary SEC documentary evidence from SEC EDGAR for all project CIKs:
1. SEC Submissions Index (`https://data.sec.gov/submissions/CIK{cik10}.json`):
   - Issuer reporting profile (`DOMESTIC_SEC_FILER`, `FOREIGN_PRIVATE_ISSUER`, `NO_RECENT_ANNUAL_REPORT`)
   - Form 8-K / 8-K/A item codes (`1.03` bankruptcy/receivership, `2.04` triggering events/acceleration,
     `4.02` non-reliance on previously issued financial statements) with accession, filingDate,
     acceptanceDateTime, reportDate, primaryDocument, and entry hash.
   - Late filing notifications (`NT 10-K`, `NT 10-Q`, `NT 20-F`, etc.).
   - Periodic filing index (`10-K`, `10-KT`, `10-K/A`, `10-Q`, `10-Q/A`, `20-F`, `40-F`, `6-K`).
2. Primary Periodic Filing Documents (`https://www.sec.gov/Archives/edgar/data/{cik_int}/{accn}/{doc}`):
   - Exact SHA-256 of raw SEC primary document bytes (`document_sha256`).
   - Inline XBRL DEI tags (`AuditorName`, `AuditorFirmId`, `AuditorLocation`,
     `IcfrAuditorAttestationFlag`, `DocumentFinStmtErrorCorrectionFlag`,
     `DocumentFinStmtRestatementRecoveryAnalysisFlag`).
   - Report of Independent Registered Public Accounting Firm:
     * Opinion classification (`UNQUALIFIED`, `QUALIFIED`, `ADVERSE`, `DISCLAIMER`, `UNINSPECTED`)
     * Affirmative PCAOB AS 2415 going-concern explanatory paragraph vs boilerplate
     * Auditor ICFR opinion (`EFFECTIVE`, `ADVERSE_ICFR`, `NOT_ATTESTED`)
   - Item 9A / Item 4 Controls and Procedures:
     * Management ICFR / DCP effectiveness conclusion and active material weaknesses
   - Financial Statement Notes & MD&A:
     * ASC 205-40 substantial doubt (un-alleviated vs alleviated by management plan)
     * Affirmative unwaived debt financial covenant breach or active payment default
     * Liquidation basis of accounting or permanent cessation of core operations
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import glob
import gzip
import hashlib
import html
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Set, Tuple

import pyarrow.parquet as pq

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.engine.security_master import SecurityMaster

DEFAULT_OUTPUT_PATH = os.path.join(
    FEDERALES_DIR, "data", "sec_edgar", "sec_documentary_evidence_snapshot_v1.json"
)
SEC_USER_AGENT = os.environ.get(
    "SEC_USER_AGENT", "InvestmentOS Governance Research governance@federales-research.local"
)


class TokenBucketLimiter:
    """Thread-safe polite rate limiter respecting SEC EDGAR fair-access guidelines."""

    def __init__(self, rate_per_sec: float = 5.5) -> None:
        self._min_interval = 1.0 / rate_per_sec
        self._lock = threading.Lock()
        self._next_allowed = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            if now < self._next_allowed:
                sleep_s = self._next_allowed - now
                self._next_allowed += self._min_interval
            else:
                sleep_s = 0.0
                self._next_allowed = now + self._min_interval
        if sleep_s > 0:
            time.sleep(sleep_s)


LIMITER = TokenBucketLimiter(rate_per_sec=5.5)

AUDIT_FIRM_SIGNATURE_RE = re.compile(
    r"/s/\s*([A-Za-z0-9&.,'\-\s]{3,75}?(?:LLP|L\.L\.P\.|P\.C\.|PC|P\.A\.|PA|PLLC|Inc\.|Ltd\.))",
    re.IGNORECASE,
)


def fetch_sec_bytes(url: str, max_retries: int = 4) -> Optional[bytes]:
    headers = {
        "User-Agent": SEC_USER_AGENT,
        "Accept-Encoding": "gzip",
    }
    for attempt in range(max_retries):
        LIMITER.wait()
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=35) as resp:
                raw = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                return raw
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code in (429, 500, 502, 503, 504) and attempt < max_retries - 1:
                time.sleep(1.5 * (attempt + 1))
                continue
            return None
        except Exception:
            if attempt < max_retries - 1:
                time.sleep(1.5 * (attempt + 1))
                continue
            return None
    return None


def _strip_html_to_text(doc_html: str) -> str:
    # Remove script/style/ix:header hidden metadata blocks before text extraction
    cleaned = re.sub(r"<(script|style|ix:header)\b[^>]*>.*?</\1>", " ", doc_html, flags=re.I | re.S)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    cleaned = cleaned.replace("\xa0", " ").replace("\u200b", " ")
    return re.sub(r"\s+", " ", cleaned).strip()


def _extract_ixbrl_tag(doc_html: str, tag_local: str) -> Optional[str]:
    vals = re.findall(
        rf'name=["\']dei:{re.escape(tag_local)}["\'][^>]*>(.*?)</ix:',
        doc_html,
        flags=re.I | re.S,
    )
    for v in vals:
        t = html.unescape(re.sub(r"<[^>]+>", "", v)).strip()
        if t:
            return re.sub(r"\s+", " ", t)
    return None


def _parse_bool_flag(raw_val: Optional[str]) -> Optional[bool]:
    if raw_val is None:
        return None
    v = raw_val.strip().lower()
    if v in ("true", "1", "yes", "☑", "☒", "\u2611", "\u2612"):
        return True
    if v in ("false", "0", "no", "☐", "\u2610"):
        return False
    return None


def analyze_periodic_filing_html(
    cik: str,
    accession: str,
    form: str,
    filed_at: str,
    acceptance_datetime: str,
    report_date: Optional[str],
    primary_document: str,
    raw_bytes: bytes,
) -> Dict[str, Any]:
    doc_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    doc_html = raw_bytes.decode("utf-8", errors="replace")

    auditor_name = _extract_ixbrl_tag(doc_html, "AuditorName")
    auditor_firm_id = _extract_ixbrl_tag(doc_html, "AuditorFirmId")
    auditor_location = _extract_ixbrl_tag(doc_html, "AuditorLocation")
    icfr_attestation_raw = _extract_ixbrl_tag(doc_html, "IcfrAuditorAttestationFlag")
    err_corr_raw = _extract_ixbrl_tag(doc_html, "DocumentFinStmtErrorCorrectionFlag")
    restat_recov_raw = _extract_ixbrl_tag(doc_html, "DocumentFinStmtRestatementRecoveryAnalysisFlag")

    icfr_attestation_flag = _parse_bool_flag(icfr_attestation_raw)
    error_correction_flag = _parse_bool_flag(err_corr_raw)
    restatement_recovery_flag = _parse_bool_flag(restat_recov_raw)

    plain = _strip_html_to_text(doc_html)
    plain_lower = plain.lower()

    is_annual = form.upper() in ("10-K", "10-KT", "20-F", "40-F")

    # ------------------------------------------------------------------
    # 1. Audit Report Inspection (Annual Reports)
    # ------------------------------------------------------------------
    opinion_type = "NOT_APPLICABLE_INTERIM" if not is_annual else "UNINSPECTED"
    auditor_icfr_opinion = "NOT_APPLICABLE_INTERIM" if not is_annual else "NOT_ATTESTED"
    auditor_going_concern = False
    opinion_locator: Optional[str] = None
    opinion_excerpt: Optional[str] = None

    if is_annual:
        report_windows: List[Tuple[int, str]] = []
        for m in re.finditer(
            r"reports?\s+of\s+independent\s+registered\s+public\s+accounting\s+firms?", plain_lower
        ):
            start = m.start()
            window = plain[start : start + 11000]
            w_low = window.lower()
            if (
                "in our opinion" in w_low
                or "we have audited" in w_low
                or "opinion on the financial statements" in w_low
                or "opinion on internal control over financial reporting" in w_low
            ):
                report_windows.append((start, window))

        # Fallback: anchor directly on PCAOB opinion blocks if heading formatted non-contiguously
        if not report_windows:
            for m in re.finditer(
                r"in our opinion,\s*(?:the\s+)?(?:accompanying\s+)?(?:consolidated\s+)?(?:financial statements|statements of net assets)",
                plain_lower,
            ):
                st = max(0, m.start() - 600)
                report_windows.append((st, plain[st : st + 10000]))

        if not auditor_name:
            for _, w in report_windows:
                m_sig = AUDIT_FIRM_SIGNATURE_RE.search(w)
                if m_sig:
                    auditor_name = re.sub(r"\s+", " ", m_sig.group(1)).strip(" ,.-")
                    break

        # Sentence-level financial statement opinion check across full document audit sections
        fs_unqual = re.search(
            r"in our opinion,.{0,280}?(?:financial statements|statements of net assets.{0,60}?|financial position).{0,200}?present fairly,\s*in all material respects",
            plain_lower,
        )
        fs_qual = re.search(
            r"in our opinion,\s*except for the (?:effects|possible effects) of.{0,280}?(?:financial statements|balance sheets).{0,200}?present fairly",
            plain_lower,
        )
        fs_adv = re.search(
            r"in our opinion,.{0,280}?(?:financial statements|balance sheets).{0,200}?do not present fairly,\s*in all material respects",
            plain_lower,
        )
        fs_disc = re.search(
            r"(?:we do not express an opinion on the accompanying|disclaimer of opinion on the (?:consolidated )?financial statements)",
            plain_lower,
        )

        if fs_disc:
            opinion_type = "DISCLAIMER"
            opinion_locator = f"{primary_document}#char_{fs_disc.start()}"
            opinion_excerpt = plain[max(0, fs_disc.start() - 40) : fs_disc.end() + 260]
        elif fs_adv:
            opinion_type = "ADVERSE"
            opinion_locator = f"{primary_document}#char_{fs_adv.start()}"
            opinion_excerpt = plain[max(0, fs_adv.start() - 40) : fs_adv.end() + 260]
        elif fs_qual:
            opinion_type = "QUALIFIED"
            opinion_locator = f"{primary_document}#char_{fs_qual.start()}"
            opinion_excerpt = plain[max(0, fs_qual.start() - 40) : fs_qual.end() + 260]
        elif fs_unqual:
            opinion_type = "UNQUALIFIED"
            opinion_locator = f"{primary_document}#char_{fs_unqual.start()}"
            opinion_excerpt = plain[max(0, fs_unqual.start() - 40) : fs_unqual.end() + 260]

        for start, w in report_windows:
            w_low = w.lower()
            for gc_m in re.finditer(
                r"(?:substantial doubt[^.]{0,140}going concern|going concern[^.]{0,140}substantial doubt|prepared assuming that the (?:company|organization|entity) will continue as a going concern)",
                w_low,
            ):
                ctx_before = w_low[max(0, gc_m.start() - 90) : gc_m.start()]
                if not any(
                    bp in ctx_before
                    for bp in (
                        "conclude whether",
                        "evaluate whether",
                        "assessing whether",
                        "determine whether",
                    )
                ):
                    auditor_going_concern = True
                    break

        # Sentence-level Auditor ICFR opinion check
        icfr_adv = re.search(
            r"(?:in our opinion,.{0,300}?(?:has|have|did)\s+not\s+maintained?(?:,\s*in all material respects,)?\s+effective internal control over financial reporting|adverse opinion on (?:the company's |effective )?internal control over financial reporting)",
            plain_lower,
        )
        icfr_eff = re.search(
            r"(?:also\s+)?in our opinion,.{0,300}?maintained,\s*in all material respects,\s*effective internal control over financial reporting",
            plain_lower,
        )
        if icfr_adv:
            auditor_icfr_opinion = "ADVERSE_ICFR"
        elif icfr_eff:
            auditor_icfr_opinion = "EFFECTIVE"

    # ------------------------------------------------------------------
    # 2. Item 9A / Item 4 Controls & Material Weakness Inspection
    # ------------------------------------------------------------------
    icfr_status = "UNINSPECTED"
    material_weakness_active = False
    controls_locator: Optional[str] = None
    controls_excerpt: Optional[str] = None

    ctrl_pattern = (
        r"item\s*(?:9a|15)\b.{0,40}?controls and procedures"
        if is_annual
        else r"item\s*4\b.{0,40}?controls and procedures"
    )
    ctrl_windows: List[Tuple[int, str]] = []
    for m in re.finditer(ctrl_pattern, plain_lower):
        st = m.start()
        win = plain[st : st + 12000]
        w_l = win.lower()
        if "concluded that" in w_l or "effective" in w_l or "evaluation" in w_l:
            ctrl_windows.append((st, win))

    if auditor_icfr_opinion == "ADVERSE_ICFR":
        icfr_status = "ADVERSE_ICFR"
        material_weakness_active = True

    for st, win in ctrl_windows:
        w_l = win.lower()
        ineffective_hit = re.search(
            r"(?:internal controls? over financial reporting|disclosure controls and procedures).{0,160}?\b(?:was|were|is|are)\s+(?:not\s+effective|ineffective)\b",
            w_l,
        )
        effective_hit = re.search(
            r"(?:internal controls? over financial reporting|disclosure controls and procedures).{0,160}?\b(?:was|were|is|are)\s+effective\b",
            w_l,
        )
        if ineffective_hit:
            material_weakness_active = True
            if icfr_status != "ADVERSE_ICFR":
                icfr_status = "MATERIAL_WEAKNESS"
            controls_locator = f"{primary_document}#char_{st}"
            controls_excerpt = win[max(0, ineffective_hit.start() - 40) : ineffective_hit.end() + 200]
            break
        elif effective_hit and icfr_status == "UNINSPECTED":
            icfr_status = "EFFECTIVE"
            controls_locator = f"{primary_document}#char_{st}"
            controls_excerpt = win[max(0, effective_hit.start() - 40) : effective_hit.end() + 200]

    if icfr_status == "UNINSPECTED" and auditor_icfr_opinion == "EFFECTIVE":
        icfr_status = "EFFECTIVE"

    # ------------------------------------------------------------------
    # 3. Notes Inspection: ASC 205-40 Going Concern, Covenants, Defaults, Restatement, Liquidation
    # ------------------------------------------------------------------
    notes_going_concern_status = "NONE"
    notes_going_concern_locator: Optional[str] = None
    if auditor_going_concern:
        notes_going_concern_status = "AUDITOR_SUBSTANTIAL_DOUBT"
        notes_going_concern_locator = opinion_locator
    else:
        for m in re.finditer(
            r"([A-Za-z0-9,;\-\s()']{0,120}going concern[A-Za-z0-9,;\-\s()']{0,160})",
            plain_lower,
        ):
            snippet = m.group(1)
            if any(
                bp in snippet
                for bp in (
                    "conclude whether",
                    "evaluate whether",
                    "assessing whether",
                    "no substantial doubt",
                    "does not raise substantial doubt",
                    "do not raise substantial doubt",
                )
            ):
                continue
            if "alleviate" in snippet or "mitigate" in snippet:
                notes_going_concern_status = "ALLEVIATED"
                notes_going_concern_locator = f"{primary_document}#char_{m.start()}"
            elif (
                "substantial doubt" in snippet
                and not any(
                    hyp in snippet
                    for hyp in ("could raise", "may raise", "might raise", "would raise", "if we")
                )
            ):
                notes_going_concern_status = "SUBSTANTIAL_DOUBT"
                notes_going_concern_locator = f"{primary_document}#char_{m.start()}"
                break

    # Active unwaived financial covenant breach in notes
    covenant_breach_active = False
    covenant_breach_locator: Optional[str] = None
    for m in re.finditer(
        r"(?:was|were|is|are)\s+not\s+in\s+compliance\s+with\s+(?:certain\s+|its\s+|our\s+|the\s+|applicable\s+)?(?:financial\s+)?covenants",
        plain_lower,
    ):
        ctx = plain_lower[max(0, m.start() - 60) : min(len(plain_lower), m.end() + 240)]
        if "waived" not in ctx and "waiver" not in ctx and "cured" not in ctx:
            covenant_breach_active = True
            covenant_breach_locator = f"{primary_document}#char_{m.start()}"
            break

    # Material financial statement restatement in Note 2 / Restatements section
    financial_restatement_disclosed = bool(restatement_recovery_flag is True)
    restatement_locator: Optional[str] = None
    m_rest = re.search(
        r"(?:note\s+\d+\s*[\-–—:]\s*restatement|restatement\s+of\s+previously\s+issued\s+(?:consolidated\s+)?financial\s+statements)",
        plain_lower,
    )
    if m_rest:
        ctx = plain_lower[max(0, m_rest.start() - 80) : min(len(plain_lower), m_rest.end() + 220)]
        if "immaterial" not in ctx and "would result in a restatement" not in ctx and "could result in a restatement" not in ctx:
            financial_restatement_disclosed = True
            restatement_locator = f"{primary_document}#char_{m_rest.start()}"

    # Liquidation basis or permanent cessation
    liquidation_or_cessation_active = False
    liquidation_locator: Optional[str] = None
    m_liq = re.search(
        r"(?:adopted\s+the\s+liquidation\s+basis\s+of\s+accounting|under\s+the\s+liquidation\s+basis\s+of\s+accounting)",
        plain_lower,
    )
    if m_liq:
        ctx = plain_lower[max(0, m_liq.start() - 80) : min(len(plain_lower), m_liq.end() + 160)]
        if "not adopted" not in ctx and "if we" not in ctx and "would adopt" not in ctx:
            liquidation_or_cessation_active = True
            liquidation_locator = f"{primary_document}#char_{m_liq.start()}"

    return {
        "cik": cik,
        "accession": accession,
        "form": form,
        "filed_at": filed_at,
        "acceptance_datetime": acceptance_datetime,
        "report_date": report_date,
        "primary_document": primary_document,
        "document_sha256": doc_sha256,
        "document_size_bytes": len(raw_bytes),
        "auditor_name": auditor_name,
        "auditor_firm_id": auditor_firm_id,
        "auditor_location": auditor_location,
        "icfr_attestation_flag": icfr_attestation_flag,
        "error_correction_flag": error_correction_flag,
        "restatement_recovery_flag": restatement_recovery_flag,
        "opinion_type": opinion_type,
        "auditor_icfr_opinion": auditor_icfr_opinion,
        "auditor_going_concern": auditor_going_concern,
        "opinion_locator": opinion_locator or f"{primary_document}#audit_report",
        "opinion_excerpt": opinion_excerpt,
        "icfr_status": icfr_status,
        "material_weakness_active": material_weakness_active,
        "controls_locator": controls_locator or f"{primary_document}#controls",
        "controls_excerpt": controls_excerpt,
        "notes_going_concern_status": notes_going_concern_status,
        "notes_going_concern_locator": notes_going_concern_locator,
        "covenant_breach_active": covenant_breach_active,
        "covenant_breach_locator": covenant_breach_locator,
        "financial_restatement_disclosed": financial_restatement_disclosed,
        "restatement_locator": restatement_locator,
        "liquidation_or_cessation_active": liquidation_or_cessation_active,
        "liquidation_locator": liquidation_locator,
        "inspected_sections": (
            ["AUDITOR_OPINION", "ICFR_CONTROLS", "FINANCIAL_STATEMENT_NOTES"]
            if is_annual
            else ["ICFR_CONTROLS", "FINANCIAL_STATEMENT_NOTES"]
        ),
    }


def acquire_for_cik(cik: str, fallback_meta: Tuple[str, str]) -> Tuple[str, Dict[str, Any]]:
    norm_cik = str(cik).strip().zfill(10)
    cik_int = int(norm_cik)
    fallback_ticker, fallback_name = fallback_meta

    sub_url = f"https://data.sec.gov/submissions/CIK{norm_cik}.json"
    sub_bytes = fetch_sec_bytes(sub_url)
    if sub_bytes is None:
        return norm_cik, {
            "cik": norm_cik,
            "ticker": fallback_ticker,
            "sec_entity_name": fallback_name,
            "submissions_available": False,
            "issuer_reporting_profile": "UNAVAILABLE",
            "submissions_sha256": None,
            "current_reports_8k": [],
            "late_filing_notifications": [],
            "periodic_filings_inspected": [],
            "foreign_6k_count": 0,
        }

    sub_sha256 = hashlib.sha256(sub_bytes).hexdigest()
    sub = json.loads(sub_bytes.decode("utf-8", errors="replace"))
    sec_name = str(sub.get("name") or fallback_name or "").strip()
    tickers = sub.get("tickers") or []
    ticker = str(fallback_ticker or (tickers[0] if tickers else "")).strip().upper()
    sic = str(sub.get("sic") or "").strip()

    rec = sub.get("filings", {}).get("recent", {})
    forms = rec.get("form", [])
    accns = rec.get("accessionNumber", [])
    f_dates = rec.get("filingDate", [])
    r_dates = rec.get("reportDate", [])
    acc_dts = rec.get("acceptanceDateTime", [])
    items_list = rec.get("items", [])
    p_docs = rec.get("primaryDocument", [])

    has_10k_family = any(f in ("10-K", "10-KT", "10-Q") for f in forms)
    has_20f_family = any(f in ("20-F", "40-F") for f in forms)
    foreign_6k_count = sum(1 for f in forms if f in ("6-K", "6-K/A"))

    if has_10k_family:
        issuer_profile = "DOMESTIC_SEC_FILER"
    elif has_20f_family or foreign_6k_count > 0:
        issuer_profile = "FOREIGN_PRIVATE_ISSUER"
    else:
        issuer_profile = "NO_RECENT_ANNUAL_REPORT"

    current_reports_8k: List[Dict[str, Any]] = []
    late_filing_notifications: List[Dict[str, Any]] = []
    annual_candidates: List[int] = []
    quarterly_candidates: List[int] = []

    for i, form in enumerate(forms):
        accn = str(accns[i])
        f_dt = str(f_dates[i])
        r_dt = str(r_dates[i]) if i < len(r_dates) and r_dates[i] else None
        a_dt = str(acc_dts[i]) if i < len(acc_dts) and acc_dts[i] else f"{f_dt}T00:00:00.000Z"
        p_doc = str(p_docs[i]) if i < len(p_docs) and p_docs[i] else ""
        raw_items = items_list[i] if i < len(items_list) else ""
        if isinstance(raw_items, list):
            parsed_items = [str(x).strip() for x in raw_items if str(x).strip()]
        else:
            parsed_items = [s.strip() for s in str(raw_items).split(",") if s.strip()]

        entry_seed = f"{norm_cik}:{accn}:{form}:{f_dt}:{','.join(parsed_items)}".encode("utf-8")
        entry_hash = hashlib.sha256(entry_seed).hexdigest()

        if form in ("8-K", "8-K/A"):
            # Retain all 8-Ks from 2019-01-01 onward plus any historical distress/restatement item
            has_key_item = any(it in ("1.03", "2.04", "4.02", "1.02", "2.06", "4.01") for it in parsed_items)
            if f_dt >= "2019-01-01" or has_key_item:
                current_reports_8k.append({
                    "accession": accn,
                    "form": form,
                    "filed_at": f_dt,
                    "acceptance_datetime": a_dt,
                    "report_date": r_dt,
                    "items": parsed_items,
                    "primary_document": p_doc,
                    "entry_sha256": entry_hash,
                })
        elif form.startswith("NT "):
            late_filing_notifications.append({
                "accession": accn,
                "form": form,
                "filed_at": f_dt,
                "acceptance_datetime": a_dt,
                "report_date": r_dt,
                "primary_document": p_doc,
                "entry_sha256": entry_hash,
            })

        if form in ("10-K", "10-KT", "20-F", "40-F") and p_doc:
            annual_candidates.append(i)
        elif form == "10-Q" and p_doc:
            quarterly_candidates.append(i)

    # Select up to 2 most recent annual filings (preferring <= 2026-09-23 so both 2026 and 2025 cutoffs are covered)
    selected_indices: List[int] = []
    pre_cutoff_annuals = [idx for idx in annual_candidates if str(f_dates[idx]) <= "2026-09-23"]
    target_annuals = pre_cutoff_annuals[:2] if pre_cutoff_annuals else annual_candidates[:1]
    selected_indices.extend(target_annuals)

    # Also select the latest 10-Q filed after the latest selected annual and <= 2026-09-23
    latest_annual_date = str(f_dates[target_annuals[0]]) if target_annuals else "1900-01-01"
    pre_cutoff_10qs = [
        idx
        for idx in quarterly_candidates
        if latest_annual_date < str(f_dates[idx]) <= "2026-09-23"
    ]
    if pre_cutoff_10qs:
        selected_indices.append(pre_cutoff_10qs[0])

    periodic_inspected: List[Dict[str, Any]] = []
    for idx in selected_indices:
        accn = str(accns[idx])
        accn_nodash = accn.replace("-", "")
        p_doc = str(p_docs[idx])
        doc_url = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{accn_nodash}/{p_doc}"
        doc_bytes = fetch_sec_bytes(doc_url)
        if doc_bytes is None:
            continue
        parsed_doc = analyze_periodic_filing_html(
            cik=norm_cik,
            accession=accn,
            form=str(forms[idx]),
            filed_at=str(f_dates[idx]),
            acceptance_datetime=str(acc_dts[idx]) if idx < len(acc_dts) and acc_dts[idx] else f"{f_dates[idx]}T00:00:00.000Z",
            report_date=str(r_dates[idx]) if idx < len(r_dates) and r_dates[idx] else None,
            primary_document=p_doc,
            raw_bytes=doc_bytes,
        )
        periodic_inspected.append(parsed_doc)

    return norm_cik, {
        "cik": norm_cik,
        "ticker": ticker,
        "sec_entity_name": sec_name,
        "sic": sic,
        "submissions_available": True,
        "issuer_reporting_profile": issuer_profile,
        "submissions_sha256": sub_sha256,
        "earliest_recent_filing_date": min(f_dates) if f_dates else None,
        "latest_recent_filing_date": max(f_dates) if f_dates else None,
        "foreign_6k_count": foreign_6k_count,
        "current_reports_8k": current_reports_8k,
        "late_filing_notifications": late_filing_notifications,
        "periodic_filings_inspected": periodic_inspected,
    }


def collect_target_ciks() -> Dict[str, Tuple[str, str]]:
    SecurityMaster.load_and_validate_snapshot(
        snapshot_path=SecurityMaster._DEFAULT_SNAPSHOT_PATH, require_production=True
    )
    ciks: Dict[str, Tuple[str, str]] = {}

    for p in ("outputs/candidates_mid-large.parquet", "outputs/candidates_enriched_mid-large.parquet"):
        abs_p = os.path.join(FEDERALES_DIR, p)
        if os.path.exists(abs_p):
            for r in pq.read_table(abs_p).to_pylist():
                c = str(r["cik"]).strip().zfill(10)
                ciks[c] = (str(r.get("ticker") or ""), str(r.get("company_name") or r.get("legal_entity_name") or ""))

    d1_path = os.path.join(FEDERALES_DIR, "data", "sec_edgar", "distress_evidence_snapshot.json")
    if os.path.exists(d1_path):
        with open(d1_path, "r", encoding="utf-8") as f:
            d1 = json.load(f)
        for c, v in d1.get("entities", {}).items():
            nc = str(c).strip().zfill(10)
            ciks.setdefault(nc, (str(v.get("ticker") or ""), str(v.get("legal_entity_name") or "")))

    for fp in glob.glob(os.path.join(FEDERALES_DIR, "data", "sec_edgar", "companyfacts", "CIK*.json")):
        nc = os.path.basename(fp)[3:13]
        if nc not in ciks:
            with open(fp, "r", encoding="utf-8") as f:
                jd = json.load(f)
            ciks[nc] = ("", str(jd.get("entityName") or ""))

    for pat in ("data/market/preliminary_market_data_snapshot_*.parquet", "outputs/*snapshot*.parquet"):
        for fp in glob.glob(os.path.join(FEDERALES_DIR, pat)):
            for r in pq.read_table(fp).to_pylist():
                if r.get("cik"):
                    nc = str(r["cik"]).strip().zfill(10)
                    ciks.setdefault(nc, (str(r.get("ticker") or ""), str(r.get("company_name") or "")))

    # Include any real CIK referenced in tests/ that exists in SecurityMaster
    test_ciks: Set[str] = set()
    for root, _, files in os.walk(os.path.join(FEDERALES_DIR, "tests")):
        for fn in files:
            if fn.endswith(".py"):
                with open(os.path.join(root, fn), "r", encoding="utf-8-sig") as f:
                    test_ciks.update(re.findall(r"\b000[0-9]{7}\b", f.read()))
    for tc in sorted(test_ciks):
        if tc not in ciks:
            ent = SecurityMaster.lookup_by_cik(tc)
            if ent is not None:
                ciks[tc] = (
                    str(getattr(ent, "canonical_ticker", "") or ""),
                    str(getattr(ent, "legal_name", "") or ""),
                )

    return dict(sorted(ciks.items()))


def main() -> int:
    parser = argparse.ArgumentParser(description="Acquire sealed SEC documentary evidence snapshot")
    parser.add_argument("--output", default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--only-ciks", default="", help="Comma-separated CIKs to refresh into existing snapshot")
    args = parser.parse_args()

    all_ciks = collect_target_ciks()
    entities_out: Dict[str, Any] = {}
    if args.only_ciks and os.path.exists(args.output):
        with open(args.output, "r", encoding="utf-8") as f:
            entities_out = dict(json.load(f).get("entities", {}))
        wanted = {c.strip().zfill(10) for c in args.only_ciks.split(",") if c.strip()}
        target_ciks = {c: all_ciks.get(c, ("", "")) for c in sorted(wanted)}
    else:
        target_ciks = all_ciks
    print(f"Target CIK universe size: {len(target_ciks)}")

    t0 = time.monotonic()

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(acquire_for_cik, c, meta): c for c, meta in target_ciks.items()}
        done = 0
        for fut in as_completed(futs):
            c, payload = fut.result()
            entities_out[c] = payload
            done += 1
            if done % 25 == 0 or done == len(target_ciks):
                elapsed = time.monotonic() - t0
                print(f"  [{done}/{len(target_ciks)}] acquired ({elapsed:.1f}s)")

    sorted_entities = {k: entities_out[k] for k in sorted(entities_out.keys())}
    canonical_payload = json.dumps(sorted_entities, sort_keys=True, separators=(",", ":")).encode("utf-8")
    entities_payload_sha256 = hashlib.sha256(canonical_payload).hexdigest()

    snapshot_doc = {
        "artifact_id": "sec_documentary_evidence_snapshot_v1",
        "schema_version": "1.0.0",
        "mandate": "DEC-20261101-044",
        "acquisition_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "primary_reference_cutoff": "2026-09-23",
        "multi_cutoff_capable": True,
        "entity_count": len(sorted_entities),
        "entities_payload_sha256": entities_payload_sha256,
        "entities": sorted_entities,
    }

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(snapshot_doc, f, indent=2, sort_keys=True)
        f.write("\n")

    file_sha256 = hashlib.sha256(open(args.output, "rb").read()).hexdigest()
    profiles: Dict[str, int] = {}
    opinions: Dict[str, int] = {}
    icfrs: Dict[str, int] = {}
    nt_count = 0
    item_402_count = 0
    item_103_count = 0
    for c, ent in sorted_entities.items():
        prof = ent["issuer_reporting_profile"]
        profiles[prof] = profiles.get(prof, 0) + 1
        if ent["late_filing_notifications"]:
            nt_count += 1
        if any("4.02" in r["items"] for r in ent["current_reports_8k"]):
            item_402_count += 1
        if any("1.03" in r["items"] for r in ent["current_reports_8k"]):
            item_103_count += 1
        annuals = [p for p in ent["periodic_filings_inspected"] if p["form"] in ("10-K", "10-KT", "20-F", "40-F")]
        if annuals:
            op = annuals[0]["opinion_type"]
            ic = annuals[0]["icfr_status"]
            opinions[op] = opinions.get(op, 0) + 1
            icfrs[ic] = icfrs.get(ic, 0) + 1

    print(json.dumps({
        "output_path": args.output,
        "file_sha256": file_sha256,
        "entities_payload_sha256": entities_payload_sha256,
        "entity_count": len(sorted_entities),
        "profiles": profiles,
        "latest_annual_opinions": opinions,
        "latest_annual_icfr": icfrs,
        "entities_with_nt_filings": nt_count,
        "entities_with_8k_4_02": item_402_count,
        "entities_with_8k_1_03": item_103_count,
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
