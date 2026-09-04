"""
ranking_runner.py — FAST Pipeline Transversal Ranking
======================================================
Consumes synthesizer_fast.json outputs across all evaluated candidates in a run
and produces a consolidated, sorted ranking according to
config/schemas/synthesizer_ranking_schema.json.

Outputs:
  - <run_dir>/ranking/ranking.json
  - <run_dir>/ranking/ranking.csv
  - <run_dir>/ranking/ranking.md
"""

import os
import sys
import json
import csv
import argparse
from datetime import datetime, timezone

# Add project root to PYTHONPATH
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))


def generate_ranking(run_dir: str) -> dict:
    ranking_dir = os.path.join(run_dir, "ranking")
    os.makedirs(ranking_dir, exist_ok=True)

    candidates = []
    strategy_id = "UNKNOWN"
    as_of_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # Inspect all candidate folders in run_dir
    for item in os.listdir(run_dir):
        item_path = os.path.join(run_dir, item)
        if not os.path.isdir(item_path) or item in ("ranking", "validation", "_template"):
            continue

        ticker = item
        synth_file = os.path.join(item_path, "synthesizer_fast.json")
        blocked_file = os.path.join(item_path, "blocked_by_validator.json")

        if os.path.exists(synth_file):
            try:
                with open(synth_file, "r", encoding="utf-8") as f:
                    data = json.load(f)

                lineage = data.get("_lineage", {})
                if lineage.get("strategy_id"):
                    strategy_id = lineage["strategy_id"]
                if lineage.get("data_cutoff"):
                    as_of_date = lineage["data_cutoff"]

                ga = data.get("global_assessment", {})
                score_calc = ga.get("score_calculation", {})
                final_score = score_calc.get("final_score")
                if final_score is None:
                    final_score = score_calc.get("pre_constraint_score", 0.0)

                strategy_align = data.get("strategy_alignment", {})
                strengths = strategy_align.get("strengths_for_strategy", [])
                weaknesses = strategy_align.get("fatal_flaws_for_strategy", [])

                primary_strength = strengths[0] if strengths else "Strong business metrics."
                binding_weakness = weaknesses[0] if weaknesses else "None flagged in FAST."

                candidates.append({
                    "ticker": ticker,
                    "fast_score": float(final_score or 0.0),
                    "fast_decision": ga.get("next_action", "MONITOR"),
                    "primary_strength": primary_strength,
                    "binding_weakness": binding_weakness,
                    "deep_research_reason": ga.get("deep_research_reason") or "",
                })
            except Exception as e:
                print(f"[{ticker}] Warning: Could not parse synthesizer_fast.json: {e}")

        elif os.path.exists(blocked_file):
            try:
                with open(blocked_file, "r", encoding="utf-8") as f:
                    bdata = json.load(f)
                candidates.append({
                    "ticker": ticker,
                    "fast_score": 0.0,
                    "fast_decision": "BLOCKED",
                    "primary_strength": "N/A",
                    "binding_weakness": bdata.get("validation_summary", "Blocked by data validator."),
                    "deep_research_reason": "Data validation failure.",
                })
            except Exception as e:
                print(f"[{ticker}] Warning: Could not parse blocked file: {e}")

    # Deterministic sort: fast_score DESC, then RUN_DEEP priority
    decision_prio = {"RUN_DEEP": 3, "MONITOR": 2, "REJECT": 1, "BLOCKED": 0}
    candidates.sort(
        key=lambda x: (x["fast_score"], decision_prio.get(x["fast_decision"], 0)),
        reverse=True,
    )

    # Assign 1-based ranks
    for idx, c in enumerate(candidates):
        c["rank"] = idx + 1

    run_name = os.path.basename(os.path.abspath(run_dir))
    run_deep_count = sum(1 for c in candidates if c["fast_decision"] == "RUN_DEEP")
    monitor_count = sum(1 for c in candidates if c["fast_decision"] == "MONITOR")
    reject_count = sum(1 for c in candidates if c["fast_decision"] in ("REJECT", "BLOCKED"))

    summary_md = (
        f"# FAST Transversal Ranking — Run `{run_name}`\n\n"
        f"**Strategy:** `{strategy_id}` | **As of Date:** `{as_of_date}` | **Candidates Evaluated:** `{len(candidates)}`\n\n"
        f"- **RUN_DEEP (Advance to Deep Phase):** {run_deep_count}\n"
        f"- **MONITOR (Watchlist):** {monitor_count}\n"
        f"- **REJECT / BLOCKED:** {reject_count}\n\n"
        f"| Rank | Ticker | Score | Decision | Primary Strength | Binding Weakness / Constraint |\n"
        f"|:---:|:---:|:---:|:---:|:---|:---|\n"
    )
    for c in candidates:
        summary_md += (
            f"| {c['rank']} | **{c['ticker']}** | {c['fast_score']:.1f} | `{c['fast_decision']}` | "
            f"{c['primary_strength'][:80]} | {c['binding_weakness'][:80]} |\n"
        )

    ranking_payload = {
        "ranking_id": f"rank_{run_name}",
        "strategy_id": strategy_id,
        "as_of_date": as_of_date,
        "status": "DIAGNOSTIC_ONLY",
        "decision_eligibility": "NOT_AUTHORIZED",
        "number_of_candidates": len(candidates),
        "ranked_candidates": candidates,
        "portfolio_context": {
            "sector_concentration_warning": [],
            "overall_quality_assessment": (
                f"{run_deep_count} of {len(candidates)} candidates recommended for RUN_DEEP. "
                f"Average FAST score: "
                f"{sum(c['fast_score'] for c in candidates)/len(candidates):.1f}"
                if candidates else "No candidates processed."
            ),
        },
        "summary_markdown": summary_md,
    }

    # Atomic write for ranking.json
    tmp_json = os.path.join(ranking_dir, "ranking.json.tmp")
    final_json = os.path.join(ranking_dir, "ranking.json")
    with open(tmp_json, "w", encoding="utf-8") as f:
        json.dump(ranking_payload, f, indent=2, ensure_ascii=False)
    os.replace(tmp_json, final_json)

    # Atomic write for ranking.csv
    if candidates:
        tmp_csv = os.path.join(ranking_dir, "ranking.csv.tmp")
        final_csv = os.path.join(ranking_dir, "ranking.csv")
        fieldnames = ["rank", "ticker", "fast_score", "fast_decision", "primary_strength", "binding_weakness", "deep_research_reason"]
        with open(tmp_csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(candidates)
        os.replace(tmp_csv, final_csv)

    # Atomic write for ranking.md
    tmp_md = os.path.join(ranking_dir, "ranking.md.tmp")
    final_md = os.path.join(ranking_dir, "ranking.md")
    with open(tmp_md, "w", encoding="utf-8") as f:
        f.write(summary_md)
    os.replace(tmp_md, final_md)

    print(f"Ranking generated successfully in {ranking_dir} ({len(candidates)} candidates)")
    return ranking_payload


def _parse_args():
    parser = argparse.ArgumentParser(description="Generate Final FAST Ranking")
    parser.add_argument("--run-dir", "-r", required=True, help="Path to run directory (e.g. data/runs/fast_run_001)")
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    generate_ranking(args.run_dir)
