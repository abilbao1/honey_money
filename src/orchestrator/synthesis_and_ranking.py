"""
synthesis_and_ranking.py — Proxy to src.orchestration.ranking_runner
===================================================================
Maintains backwards compatibility with legacy orchestrator commands.
"""

import sys
import os
import argparse

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))
from src.orchestration.ranking_runner import generate_ranking

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate Final Ranking and Synthesis")
    parser.add_argument('--run-dir', required=True, help="Path to the specific run directory")
    args = parser.parse_args()
    generate_ranking(args.run_dir)
