"""Command line interface.

    federales screen --strategy mid-large --cutoff 2026-10-08 --run-dir data/runs/2026-10-08_mid-large
    federales score  --run-dir data/runs/2026-10-08_mid-large
    federales run    --strategy mid-large --cutoff 2026-10-08 --run-dir data/runs/2026-10-08_mid-large

    federales fetch market    --cutoff 2026-10-08
    federales fetch documents --cutoff 2026-10-08 --run-dir data/runs/2026-10-08_mid-large

`run` is `screen` followed by `score`. Scoring is defined for mid-large only.
screen / score / run work offline against the local snapshots in data/ (unless --online);
fetch downloads new snapshots and needs network access.
"""
import argparse
import logging
import sys

from src import pipeline


def _add_screen_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--strategy", choices=pipeline.SUPPORTED_STRATEGIES, required=True)
    p.add_argument("--cutoff", required=True, help="Point-in-time data cutoff, YYYY-MM-DD.")
    p.add_argument("--online", action="store_true", help="Allow network downloads (SEC, Yahoo Finance).")
    p.add_argument("--limit", type=int, default=0, help="Only the first N issuers (quick test).")


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(prog="federales", description="FAST screening and scoring.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_screen = sub.add_parser("screen", help="Stage 1 filter.")
    _add_screen_args(p_screen)
    p_screen.add_argument("--run-dir", required=True)

    p_score = sub.add_parser("score", help="FAST Company Score and reports for a screened run.")
    p_score.add_argument("--run-dir", required=True)
    p_score.add_argument("--cutoff", help="Defaults to the cutoff recorded by screen.")
    p_score.add_argument("--input", help="Input parquet; defaults to the enriched candidates of the run.")

    p_run = sub.add_parser("run", help="screen + score.")
    _add_screen_args(p_run)
    p_run.add_argument("--run-dir", required=True)

    p_fetch = sub.add_parser("fetch", help="Download snapshots for a new cutoff (network).")
    fetch_sub = p_fetch.add_subparsers(dest="what", required=True)
    p_market = fetch_sub.add_parser("market", help="Market data snapshot (yfinance + SEC shares).")
    p_market.add_argument("--cutoff", required=True)
    p_docs = fetch_sub.add_parser("documents", help="SEC documentary evidence for a screened run.")
    p_docs.add_argument("--cutoff", required=True)
    p_docs.add_argument("--run-dir", required=True)
    p_docs.add_argument("--reference-date", help="Latest filing date considered; defaults to the cutoff.")
    p_docs.add_argument("--workers", type=int, default=4)

    args = parser.parse_args(argv)
    if args.command == "fetch":
        if args.what == "market":
            from src.fetch import market_data
            market_data.run(args.cutoff)
        else:
            from src.fetch import sec_documents
            sec_documents.run(args.run_dir, args.cutoff, reference_date=args.reference_date, workers=args.workers)
        return 0
    if args.command in ("screen", "run"):
        pipeline.screen(args.strategy, args.cutoff, args.run_dir, online=args.online, limit=args.limit)
    if args.command == "score":
        pipeline.score(args.run_dir, data_cutoff=args.cutoff, input_parquet=args.input)
    if args.command == "run":
        if args.strategy != "mid-large":
            logging.info("Scoring is only defined for mid-large; stopping after screen.")
            return 0
        pipeline.score(args.run_dir, data_cutoff=args.cutoff, strategy=args.strategy)
    return 0


if __name__ == "__main__":
    sys.exit(main())
