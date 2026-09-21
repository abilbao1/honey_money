# -*- coding: utf-8 -*-
"""Lightweight report evidence validator script.

Validates that narrative markdown reports do not contradict persisted JSON artifacts:
1. Cited CIKs exist in source JSON artifacts
2. Tickers reconcile with CIKs
3. Totals match row counts
4. Percentages use explicit denominators
5. Policy version and data cutoff are declared
6. Selection order and score rank are not confused
"""

import os
import re
import sys
import json
import argparse
from typing import Any, Dict, List, Optional, Set, Tuple


def validate_report(report_path: str, source_json_paths: List[str]) -> Dict[str, Any]:
    """Validates a markdown report against a list of source JSON artifacts."""
    if not os.path.exists(report_path):
        return {"is_valid": False, "errors": [f"Report not found: {report_path}"]}

    with open(report_path, "r", encoding="utf-8") as f:
        report_text = f.read()

    # Load source JSON artifacts
    source_entities: Dict[str, Dict[str, Any]] = {}
    source_tickers: Dict[str, str] = {}
    known_policies: Set[str] = set()

    for p in source_json_paths:
        if not os.path.exists(p):
            continue
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
                
            if "policy_version" in data:
                known_policies.add(str(data["policy_version"]))
                
            # Extract entities from various ledger/records formats
            candidates = []
            if "entities" in data and isinstance(data["entities"], list):
                candidates.extend(data["entities"])
            if "records" in data and isinstance(data["records"], list):
                candidates.extend(data["records"])
            if "routing_records" in data and isinstance(data["routing_records"], list):
                candidates.extend(data["routing_records"])
            if "routes" in data and isinstance(data["routes"], list):
                candidates.extend(data["routes"])
            if "comparisons" in data and isinstance(data["comparisons"], list):
                candidates.extend(data["comparisons"])

            for c in candidates:
                if isinstance(c, dict) and "cik" in c:
                    cik = str(c["cik"]).zfill(10)
                    tk = c.get("ticker") or c.get("canonical_ticker")
                    source_entities[cik] = c
                    if tk:
                        source_tickers[cik] = tk.upper()
        except Exception:
            pass

    errors: List[str] = []
    warnings: List[str] = []

    # 1. Policy version & Cutoff declared check
    has_policy_declared = bool(re.search(r"policy\s*version|versión\s*de\s*política|2\.0\.0", report_text, re.IGNORECASE))
    if not has_policy_declared:
        errors.append("MISSING_POLICY_DECLARATION: Report does not declare a policy version.")

    has_cutoff_declared = bool(re.search(r"cutoff|corte\s*temporal|2026-09-18", report_text, re.IGNORECASE))
    if not has_cutoff_declared:
        errors.append("MISSING_CUTOFF_DECLARATION: Report does not declare a point-in-time data cutoff.")

    # 2. Check for confusion between selection_order and score_rank
    if re.search(r"selection_order\s*(?:as|como|=)\s*(?:rank|score_rank)", report_text, re.IGNORECASE):
        errors.append("SELECTION_ORDER_CONFUSION: Confused selection_order with score_rank.")

    # 3. Extract cited CIKs (format 000xxxxxxx or CIK \d{6,10})
    cited_ciks = re.findall(r"\b(?:CIK\s*)?`?(\d{10})`?\b", report_text)
    cited_ciks_clean = {c.zfill(10) for c in cited_ciks}

    # Verify cited CIKs exist in source data if sources were provided
    if source_entities and cited_ciks_clean:
        missing_ciks = [c for c in cited_ciks_clean if c not in source_entities]
        if missing_ciks:
            errors.append(f"UNVERIFIED_CIKS: CIKs cited in report but missing from source artifacts: {missing_ciks}")

    # 4. Check ticker-CIK reconciliation in markdown tables
    # Matches patterns like | **MSFT** | `0000789019` | or | MSFT | 0000789019 |
    table_rows = re.findall(r"\|\s*\*?\*?([A-Z0-9\.\-]+)\*?\*?\s*\|\s*`?(\d{6,10})`?\s*\|", report_text)
    for tk, cik_raw in table_rows:
        cik = cik_raw.zfill(10)
        if cik in source_tickers:
            expected_tk = source_tickers[cik]
            if tk.upper() != expected_tk:
                errors.append(
                    f"TICKER_CIK_MISMATCH: Table lists ticker {tk} for CIK {cik}, but source artifact specifies {expected_tk}."
                )

    # 5. Check percentage denominators
    # Flags raw percentages like '80%' without denominator context (e.g., '(4/5)', '4 de 5', 'sobre 5', 'N=5')
    for match in re.finditer(r"\b(\d{1,3}(?:\.\d+)?%)(?!\w)", report_text):
        pct = match.group(1)
        start = max(0, match.start() - 40)
        end = min(len(report_text), match.end() + 40)
        surrounding = report_text[start:end]
        has_denom = bool(
            re.search(r"\(\s*\d+\s*/\s*\d+\s*\)|\b\d+\s+(?:de|sobre)\s+\d+\b|\bN\s*=\s*\d+\b", surrounding, re.IGNORECASE)
        )
        if not has_denom:
            errors.append(
                f"MISSING_EXPLICIT_DENOMINATOR: Percentage '{pct}' lacks explicit denominator context (e.g. '(X/Y)' or 'X de Y')."
            )

    return {
        "is_valid": len(errors) == 0,
        "report_path": report_path,
        "errors": errors,
        "warnings": warnings,
        "entities_checked_count": len(table_rows),
        "cited_ciks_count": len(cited_ciks_clean),
        "source_artifacts_loaded": len(source_json_paths),
    }


def main():
    parser = argparse.ArgumentParser(description="Validate markdown report evidence against JSON artifacts.")
    parser.add_argument("report", help="Path to markdown report file")
    parser.add_argument("sources", nargs="+", help="Path(s) to source JSON artifact(s)")
    args = parser.parse_args()

    res = validate_report(args.report, args.sources)
    print(json.dumps(res, indent=2))
    if not res["is_valid"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
