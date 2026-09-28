# -*- coding: utf-8 -*-
"""Command-Line Interface for FAST Results Markdown Reporter.

Usage:
    python -m src.reporting.fast_results_reporter_cli --run-dir <path_to_run_dir>
    python src/reporting/fast_results_reporter_cli.py --run-dir <path_to_run_dir>

Fulfills Governance Constraints:
- Pure deterministic rendering (no LLMs, no external downloads).
- Fixed primary sort by canonical_ticker ASC, secondary CIK ASC.
- Isolation: reads strictly from <run_dir>. NEVER reads current_state.json.
- Decoupled lifecycle: reporting errors never mutate scoring status.
"""

import os
import sys
import argparse
import logging
import json

# Ensure federales root is on sys.path
FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.reporting.fast_result_contract_validator import FastResultContractValidator
from src.reporting.fast_results_markdown_renderer import FastResultsMarkdownRenderer

logger = logging.getLogger("fast_results_reporter_cli")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def main():
    parser = argparse.ArgumentParser(
        description="Deterministic Markdown Reporter for FAST Scoring Runs."
    )
    parser.add_argument(
        "--run-dir",
        type=str,
        required=True,
        help="Path to frozen FAST scoring run directory containing company_scores.json.",
    )
    parser.add_argument(
        "--output-reports-dir",
        type=str,
        default=None,
        help="Optional destination directory for generated Markdown reports (default: <run-dir>/reports).",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate contract without rendering Markdown reports.",
    )

    args = parser.parse_args()

    run_dir = os.path.abspath(args.run_dir)
    if not os.path.isdir(run_dir):
        logger.error(f"Specified run directory does not exist: {run_dir}")
        sys.exit(2)

    logger.info(f"Validating run contract in: {run_dir}...")
    validator = FastResultContractValidator(run_dir)
    val_res = validator.validate()

    if not val_res.is_valid:
        logger.error("Contract validation FAILED:")
        for err in val_res.errors:
            logger.error(f"  - {err}")
        sys.exit(1)

    logger.info(
        f"Contract validation PASSED for policy version {val_res.policy_version} "
        f"({val_res.report_profile})."
    )
    logger.info(
        f"Population: {val_res.total_candidates} total "
        f"({val_res.scored_candidates} scored, {val_res.blocked_candidates} blocked, {val_res.failed_candidates} failed)."
    )

    if args.validate_only:
        logger.info("Validation-only mode requested. Exiting successfully.")
        sys.exit(0)

    logger.info("Rendering deterministic Markdown reports...")
    renderer = FastResultsMarkdownRenderer()
    render_summary = renderer.render_run(run_dir, output_reports_dir=args.output_reports_dir)

    if render_summary.get("status") != "SUCCESS":
        logger.error(f"Report rendering FAILED: {render_summary}")
        sys.exit(1)

    logger.info(
        f"Successfully generated {render_summary['total_reports_generated']} reports at: "
        f"{render_summary['reports_dir']}"
    )
    logger.info(f"Manifest written to: {render_summary['manifest_filepath']}")
    logger.info(f"Summary written to: {render_summary['summary_filepath']}")
    sys.exit(0)


if __name__ == "__main__":
    main()
