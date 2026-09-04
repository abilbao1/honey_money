"""
validator_runner.py — Investment OS Phase 2 / FAST pipeline
============================================================
Invokes the Validator LLM agent for tickers that have data quality issues
(WARNING, MISSING, UNKNOWN, or validation errors) flagged by Phase 1.

Usage:
    python -m src.orchestration.validator_runner --run-id fast_run_001 \
           --parquet /path/to/candidates_enriched_mid-large.parquet

The runner:
  1. Reads the enriched Parquet.
  2. Filters to tickers that have validation_issues, data_warnings, or
     known NULL/WARNING fields in their quantitative_baseline.
  3. For each flagged ticker, calls the Validator LLM and saves a structured
     JSON to data/runs/<run_id>/validation/<ticker>.json.
  4. Produces an immutable validated_baseline alongside the original_baseline.
  5. Produces a run-level summary at data/runs/<run_id>/validation/_summary.json.

The Validator never modifies the original Parquet. It produces evidence
artifacts and a distinct validated_baseline that downstream agents (Context FAST,
Synthesizer FAST) consult.
"""

import os
import sys
import json
import copy
import argparse
import logging
from datetime import datetime, timezone
from typing import Any, List, Tuple

# Add project root to PYTHONPATH
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

import pandas as pd
from dotenv import load_dotenv
from src.llm import LLMRouter, LLMRequest

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')


# ─────────────────────────────────────────────────────────────────────────────
# Constants and Contract-derived Critical Fields
# ─────────────────────────────────────────────────────────────────────────────

VALIDATION_STATES = [
    "VALIDATED",
    "VALIDATED_WITH_ADJUSTMENT",
    "VALIDATED_WITH_WARNINGS",
    "INCOMPLETE_REQUIRES_REVIEW",
    "INVALID",
]

DEFAULT_CRITICAL_FIELDS: List[Tuple[str, ...]] = [
    ("business_metrics", "revenue"),
    ("business_metrics", "fcf"),
    ("business_metrics", "ebitda"),
    ("profitability_and_stability", "gross_margin"),
    ("profitability_and_stability", "operating_margin"),
    ("profitability_and_stability", "fcf_margin"),
    ("financial_resilience", "net_debt"),
    ("growth_and_per_share", "diluted_shares_cagr_3y"),
    ("valuation_metrics", "fcf_yield"),
    ("valuation_metrics", "implied_expectations", "required_revenue_cagr_10y"),
    ("valuation_metrics", "implied_expectations", "status"),
]


def load_critical_fields_from_strategy(strategy_json: dict) -> List[Tuple[str, ...]]:
    """Derive critical baseline field paths directly from strategy contract gates."""
    fields = set(DEFAULT_CRITICAL_FIELDS)
    gates = strategy_json.get("phase1_screener_gates", {})
    mech = strategy_json.get("mechanical_gate", {})

    if "revenue_growth_ttm_yoy_minimum" in gates or "revenue_growth_minimum" in mech:
        fields.add(("business_metrics", "revenue"))
    if "fcf_margin_minimum" in gates or "fcf_margin_minimum" in mech:
        fields.add(("profitability_and_stability", "fcf_margin"))
    if "dilution_yoy_maximum" in gates or "dilution_yoy_maximum" in mech:
        fields.add(("growth_and_per_share", "diluted_shares_cagr_3y"))
    if "net_debt_to_ebitda_maximum" in gates or "net_debt_to_ebitda_maximum" in mech:
        fields.add(("financial_resilience", "net_debt"))
        fields.add(("business_metrics", "ebitda"))
    if "cash_runway_minimum_months" in gates or "cash_runway_minimum_months" in mech:
        fields.add(("financial_resilience", "cash_runway_months"))

    return list(fields)


def _deep_get(obj: Any, *keys) -> Any:
    """Safe nested dict access."""
    for key in keys:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


def build_validated_baseline(original_baseline: dict, validated_fields: list) -> dict:
    """Build a distinct validated_baseline by applying validated/adjusted values

    without mutating the original baseline.
    """
    validated = copy.deepcopy(original_baseline)
    for vf in validated_fields:
        status = vf.get("validation_status")
        if status in ("VALIDATED", "VALIDATED_WITH_ADJUSTMENT"):
            field_path = vf.get("field", "")
            used_val = vf.get("used_value")
            if field_path and used_val is not None:
                parts = field_path.split(".")
                curr = validated
                for p in parts[:-1]:
                    if isinstance(curr, dict) and p in curr:
                        curr = curr[p]
                    elif isinstance(curr, dict):
                        curr[p] = {}
                        curr = curr[p]
                if isinstance(curr, dict) and parts:
                    curr[parts[-1]] = used_val
    return validated


def _extract_issues(ticker: str, row: pd.Series, critical_fields: List[Tuple[str, ...]] = None) -> list[dict]:
    """Extract all data quality issues for a single ticker row."""
    if critical_fields is None:
        critical_fields = DEFAULT_CRITICAL_FIELDS

    issues = []

    # 1. validation_issues from Python validator (Phase 1)
    raw_vi = row.get("validation_issues", "[]")
    try:
        vi = json.loads(raw_vi) if isinstance(raw_vi, str) else (raw_vi or [])
    except Exception:
        vi = []
    for iss in vi:
        if isinstance(iss, dict):
            issues.append({
                "source": "PYTHON_VALIDATOR",
                "severity": iss.get("severity", "UNKNOWN"),
                "field": iss.get("field", ""),
                "rule_id": iss.get("rule_id", ""),
                "message": iss.get("message", ""),
            })

    # 2. data_warnings string (Phase 1 summary)
    dw = row.get("data_warnings", "")
    if dw and dw.strip():
        issues.append({
            "source": "DATA_WARNINGS",
            "severity": "WARNING",
            "field": "multiple",
            "message": dw,
        })

    # 3. Critical baseline fields that are NULL or marked UNKNOWN/MISSING
    raw_qb = row.get("quantitative_baseline", "{}")
    try:
        qb = json.loads(raw_qb) if isinstance(raw_qb, str) else (raw_qb or {})
    except Exception:
        qb = {}

    for field_path in critical_fields:
        val = _deep_get(qb, *field_path)
        if val is None:
            issues.append({
                "source": "BASELINE_NULL",
                "severity": "MISSING",
                "field": ".".join(field_path),
                "message": f"Critical field is NULL/missing in quantitative_baseline.",
            })
        elif isinstance(val, dict):
            if "current" in val and val.get("current") is None:
                issues.append({
                    "source": "BASELINE_NULL",
                    "severity": "MISSING",
                    "field": ".".join(field_path) + ".current",
                    "message": f"Critical metric current value is NULL in quantitative_baseline.",
                })
            elif val.get("status") in ("MISSING", "UNKNOWN", None) and "current" not in val:
                issues.append({
                    "source": "BASELINE_STATUS",
                    "severity": val.get("status") or "UNKNOWN",
                    "field": ".".join(field_path),
                    "message": f"Field has status={val.get('status')}.",
                })
        elif val == "UNKNOWN":
            issues.append({
                "source": "BASELINE_STATUS",
                "severity": "UNKNOWN",
                "field": ".".join(field_path),
                "message": "Field value is UNKNOWN string.",
            })

    return issues


def _should_validate(row: pd.Series, issues: list) -> bool:
    """Return True if this ticker warrants LLM validation."""
    if not issues:
        return False
    # Always validate if there is at least one ERROR or MISSING
    has_error = any(i.get("severity") in ("ERROR", "MISSING") for i in issues)
    if has_error:
        return True
    # Validate if there are >= 1 warnings
    warning_count = sum(1 for i in issues if i.get("severity") in ("WARNING", "UNKNOWN"))
    return warning_count >= 1


def _build_validator_prompt(ticker: str, company_name: str, issues: list, baseline: dict) -> str:
    return (
        f"TICKER: {ticker}\n"
        f"COMPANY: {company_name}\n\n"
        f"## DATA QUALITY ISSUES FLAGGED BY PHASE 1\n"
        f"{json.dumps(issues, indent=2)}\n\n"
        f"## QUANTITATIVE BASELINE (Phase 1 output)\n"
        f"{json.dumps(baseline, indent=2)}\n\n"
        f"## TASK\n"
        f"For each flagged issue:\n"
        f"1. Investigate using SEC filings, earnings releases, or other primary sources.\n"
        f"2. Determine if the value can be validated, adjusted, or must be marked INVALID.\n"
        f"3. If you find a better value, record original_value AND used_value with full provenance.\n"
        f"4. Assign one of: VALIDATED | VALIDATED_WITH_ADJUSTMENT | VALIDATED_WITH_WARNINGS | "
        f"INCOMPLETE_REQUIRES_REVIEW | INVALID\n\n"
        f"Produce a JSON object with schema:\n"
        f"{{\n"
        f"  \"ticker\": string,\n"
        f"  \"overall_status\": string (worst status across all fields),\n"
        f"  \"validated_fields\": [\n"
        f"    {{\n"
        f"      \"field\": string,\n"
        f"      \"original_value\": any,\n"
        f"      \"used_value\": any,\n"
        f"      \"source\": string,\n"
        f"      \"source_date\": string,\n"
        f"      \"methodology\": string,\n"
        f"      \"validation_status\": string,\n"
        f"      \"confidence\": \"HIGH|MEDIUM|LOW\",\n"
        f"      \"reasoning\": string\n"
        f"    }}\n"
        f"  ],\n"
        f"  \"summary\": string\n"
        f"}}"
    )


def load_validator_instructions() -> str:
    """Load validator agent.md system prompt."""
    path = ".agents/agents/validator/agent.md"
    try:
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read()
            parts = content.split('---')
            if len(parts) >= 3:
                return parts[2].strip()
            return content
    except FileNotFoundError:
        logger.warning(f"validator/agent.md not found at {path}. Using minimal prompt.")
        return (
            "You are the Investment OS Validator. "
            "Investigate data quality issues and produce structured JSON evidence."
        )


class ValidatorRunner:
    def __init__(self, run_id: str, output_base: str = "data/runs", strategy_json: dict = None):
        load_dotenv()
        self.router = LLMRouter.get_instance()
        self.agent_cfg = self.router.config.resolve_agent_config("validator")
        self.model = self.agent_cfg.model
        self.provider = self.agent_cfg.provider
        self.run_id = run_id
        self.output_dir = os.path.join(output_base, run_id, "validation")
        os.makedirs(self.output_dir, exist_ok=True)
        self.sys_prompt = load_validator_instructions()
        self.critical_fields = (
            load_critical_fields_from_strategy(strategy_json)
            if strategy_json
            else DEFAULT_CRITICAL_FIELDS
        )

    def validate_ticker(self, ticker: str, company_name: str, issues: list, baseline: dict) -> dict:
        """Call the Validator LLM for a single ticker. Returns the parsed JSON result."""
        prompt = _build_validator_prompt(ticker, company_name, issues, baseline)

        try:
            req = LLMRequest(
                agent_name="validator",
                system_instruction=self.sys_prompt,
                prompt=prompt,
                temperature=0.1,
                response_format={"type": "json_object"},
                run_id=self.run_id,
            )
            response = self.router.generate(req)
            result = json.loads(response.content)
        except Exception as e:
            logger.critical(f"[{ticker}] Validator LLM API error: {e}")
            raise RuntimeError(
                f"Validator execution failed for {ticker}: {e}"
            ) from e

        # Construct distinct validated_baseline
        validated_baseline = build_validated_baseline(baseline, result.get("validated_fields", []))
        result["original_baseline"] = baseline
        result["validated_baseline"] = validated_baseline

        # Stamp lineage
        result["_lineage"] = {
            "run_id": self.run_id,
            "ticker": ticker,
            "provider": response.provider,
            "validator_model": response.model,
            "is_fallback": response.is_fallback,
            "requested_model": response.requested_model,
            "actual_model": response.actual_model,
            "model_fallback_used": response.model_fallback_used,
            "provider_fallback_used": response.provider_fallback_used,
            "fallback_reason": response.fallback_reason,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "issues_count": len(issues),
        }

        out_path = os.path.join(self.output_dir, f"{ticker}.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
        logger.info(f"[{ticker}] Validator result -> {out_path}")
        return result

    def run(self, df: pd.DataFrame) -> dict:
        """Run the Validator over all tickers in df. Returns a summary dict."""
        summary_path = os.path.join(self.output_dir, "_summary.json")
        summary = {
            "run_id": self.run_id,
            "validator_model": self.model,
            "system_status": "UNSAFE_FOR_CANONICAL_DATA_MUTATION",
            "decision_eligibility": "NOT_AUTHORIZED",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "total_tickers": len(df),
            "validated_count": 0,
            "skipped_count": 0,
            "status_breakdown": {s: 0 for s in VALIDATION_STATES},
            "results": [],
        }

        for _, row in df.iterrows():
            ticker = row.get("ticker", "UNKNOWN")
            company_name = row.get("company_name", "")

            issues = _extract_issues(ticker, row, self.critical_fields)
            raw_qb = row.get("quantitative_baseline", "{}")
            try:
                baseline = json.loads(raw_qb) if isinstance(raw_qb, str) else (raw_qb or {})
            except Exception:
                baseline = {}

            if not _should_validate(row, issues):
                summary["skipped_count"] += 1
                summary["status_breakdown"]["VALIDATED"] += 1
                logger.info(f"[{ticker}] No validation issues found — SKIPPED (clean).")
                # Write a clean record so downstream consumers always find validation evidence
                clean_result = {
                    "ticker": ticker,
                    "overall_status": "VALIDATED",
                    "validated_fields": [],
                    "summary": "Clean baseline. No critical issues or warnings detected.",
                    "original_baseline": baseline,
                    "validated_baseline": baseline,
                    "_lineage": {
                        "run_id": self.run_id,
                        "ticker": ticker,
                        "validator_model": self.model,
                        "generated_at": datetime.now(timezone.utc).isoformat(),
                        "issues_count": 0,
                    },
                }
                out_path = os.path.join(self.output_dir, f"{ticker}.json")
                with open(out_path, "w", encoding="utf-8") as f:
                    json.dump(clean_result, f, indent=2, ensure_ascii=False)
                continue

            logger.info(f"[{ticker}] {len(issues)} issues found — calling Validator LLM...")
            result = self.validate_ticker(ticker, company_name, issues, baseline)
            status = result.get("overall_status", "UNKNOWN")
            summary["validated_count"] += 1
            if status in summary["status_breakdown"]:
                summary["status_breakdown"][status] += 1
            summary["results"].append({
                "ticker": ticker,
                "overall_status": status,
                "issues_count": len(issues),
                "output_path": os.path.join(self.output_dir, f"{ticker}.json"),
            })

        # Write summary
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
        logger.info(f"Validator summary -> {summary_path}")
        return summary


def _parse_args():
    parser = argparse.ArgumentParser(description="Investment OS — Validator Runner")
    parser.add_argument(
        "--run-id", "-r",
        required=True,
        help="Run ID (e.g. fast_run_001). Used to organize output under data/runs/<run_id>/validation/."
    )
    parser.add_argument(
        "--parquet", "-p",
        required=True,
        help="Path to enriched Parquet file (candidates_enriched_*.parquet)."
    )
    parser.add_argument(
        "--ticker", "-t",
        required=False,
        default="",
        help="Run only this ticker. If omitted, runs all flagged tickers."
    )
    parser.add_argument(
        "--output-base", "-o",
        required=False,
        default="data/runs",
        help="Base output directory. Defaults to data/runs."
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()

    if not os.path.exists(args.parquet):
        print(f"ERROR: Parquet not found at '{args.parquet}'")
        sys.exit(1)

    df = pd.read_parquet(args.parquet)
    if args.ticker:
        df = df[df["ticker"] == args.ticker]
        if df.empty:
            print(f"ERROR: Ticker '{args.ticker}' not found in Parquet.")
            sys.exit(1)

    runner = ValidatorRunner(run_id=args.run_id, output_base=args.output_base)
    summary = runner.run(df)

    print(f"\nValidator complete.")
    print(f"  Validated: {summary['validated_count']} / {summary['total_tickers']} tickers")
    print(f"  Skipped  : {summary['skipped_count']} (clean)")
    print(f"  Breakdown: {summary['status_breakdown']}")
    print(f"  Output   : {runner.output_dir}")
