# -*- coding: utf-8 -*-
"""Post-Scoring Reporting Hook for FAST Runs.

Governance Constraints:
- Disabled by default. Enabled only via explicit configuration or CLI flag.
- Fully decoupled lifecycles: SCORING_STATUS and REPORTING_STATUS are completely independent.
- Failure of report rendering NEVER invalidates a successful scoring execution.
- Fail-safe execution: catches all exceptions and logs structured diagnostics.
"""

import os
import sys
import logging
from typing import Dict, Any, Optional

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.reporting.fast_results_markdown_renderer import FastResultsMarkdownRenderer
from src.reporting.fast_result_contract_validator import FastResultContractValidator

logger = logging.getLogger("post_scoring_hook")


def run_post_scoring_reporting_hook(
    run_dir: str,
    enabled: bool = False,
    output_reports_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Executes deterministic markdown reporting as an optional post-scoring hook.

    Args:
        run_dir: Directory containing frozen run artifacts.
        enabled: Must be explicitly set to True. Defaults to False.
        output_reports_dir: Optional override for reports destination.

    Returns:
        Structured result dictionary indicating scoring_status and reporting_status.
    """
    if not enabled:
        logger.info("[POST-SCORING HOOK] Reporting hook is DISABLED by default. Skipping report generation.")
        return {
            "scoring_status": "COMPLETED",
            "reporting_status": "DISABLED",
            "reports_generated": 0,
        }

    logger.info(f"[POST-SCORING HOOK] Executing report rendering for run: {run_dir}")

    try:
        renderer = FastResultsMarkdownRenderer()
        render_summary = renderer.render_run(run_dir, output_reports_dir=output_reports_dir)

        if render_summary.get("status") == "SUCCESS":
            logger.info(
                f"[POST-SCORING HOOK] Successfully rendered {render_summary['total_reports_generated']} reports."
            )
            return {
                "scoring_status": "COMPLETED",
                "reporting_status": "COMPLETED",
                "reports_generated": render_summary["total_reports_generated"],
                "manifest_filepath": render_summary.get("manifest_filepath"),
                "summary_filepath": render_summary.get("summary_filepath"),
            }
        else:
            logger.warning(
                f"[POST-SCORING HOOK] Reporting validation failed: {render_summary.get('errors')}. "
                "Scoring status remains COMPLETED (lifecycles decoupled)."
            )
            return {
                "scoring_status": "COMPLETED",
                "reporting_status": "FAILED_CONTRACT_VALIDATION",
                "reports_generated": 0,
                "errors": render_summary.get("errors", []),
            }

    except Exception as e:
        logger.error(
            f"[POST-SCORING HOOK] Unexpected exception in reporting hook: {str(e)}. "
            "Scoring status remains COMPLETED."
        )
        return {
            "scoring_status": "COMPLETED",
            "reporting_status": f"FAILED_HOOK_EXCEPTION: {str(e)}",
            "reports_generated": 0,
        }
