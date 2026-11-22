"""FAST pipeline: screen (Stage 1 filter) and score (FAST Company Score).

A run directory holds everything one execution produces:

    screen  -> candidates_stage1.parquet, candidates_<strategy>.parquet,
               candidates_enriched_<strategy>.parquet, candidate_preliminary_metrics.parquet,
               run.json (strategy and data cutoff)
    score   -> fast_input.parquet, company_scores.parquet, company_scores.json, reports/
"""
import json
import logging
import os
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pyarrow as pa
import pyarrow.parquet as pq

from src.screening.config.settings import settings

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------

def run(strategy: str, data_cutoff: str, run_dir: str, online: bool = True, limit: int = 0) -> None:
    """screen + (mid-large) score. Online, first downloads what the cutoff (today) needs."""
    if online:
        from src.fetch import companyfacts, market_data, sec_universe

        # Universe and prices are downloaded once per date, so the two always match.
        universe_file = sec_universe.universe_dir() / f"universe_snapshot_{data_cutoff}.json"
        if universe_file.is_file():
            logger.info(f"Universe of {data_cutoff} already downloaded: {universe_file}")
        else:
            sec_universe.run(data_cutoff)
        companyfacts.run()
        market_file = settings.DATA_DIR / "market_data" / f"preliminary_market_data_snapshot_{data_cutoff}.parquet"
        if market_file.is_file():
            logger.info(f"Market data of {data_cutoff} already downloaded: {market_file}")
        else:
            market_data.run(data_cutoff)
    screen(strategy, data_cutoff, run_dir, limit=limit, fetch_documents=online)
    if strategy != "mid-large":
        logger.info("Scoring is only defined for mid-large; stopping after screen.")
        return
    score(run_dir, data_cutoff=data_cutoff, strategy=strategy)


# ---------------------------------------------------------------------------
# screen
# ---------------------------------------------------------------------------

def _load_strategy_json(strategy: str) -> dict:
    from src.strategy import load
    return load(strategy)


def _load_strategy_meta(strategy: str) -> dict:
    data = _load_strategy_json(strategy)
    return {"strategy_id": data["strategy_id"], "strategy_version": data["strategy_version"]}


def screen(strategy: str, data_cutoff: str, run_dir: str, limit: int = 0, fetch_documents: bool = False) -> int:
    """Stage 1 filter on the local data of the cutoff, distress of the survivors and enrichment.

    fetch_documents (online run): downloads the SEC documents of the survivors between the filter
    and the distress check; otherwise the documentary snapshot of the cutoff already on disk is used.
    """
    from src.screening.offline import OfflineNetworkGuard

    _load_strategy_json(strategy)  # stops here if the strategy file is not valid
    os.makedirs(run_dir, exist_ok=True)
    with OfflineNetworkGuard():
        state = _screen(strategy, data_cutoff, run_dir, limit=limit)
    if state and fetch_documents and state["passed"]:
        from src.fetch import sec_documents

        sec_documents.run_for({r.candidate.cik: (r.candidate.ticker, r.candidate.company_name)
                               for r in state["passed"]}, data_cutoff)
    if state:
        with OfflineNetworkGuard():
            _finish_screen(state)
    Path(run_dir, "run.json").write_text(json.dumps(_provenance(strategy, data_cutoff), indent=2), encoding="utf-8")
    return 0


def _provenance(strategy: str, data_cutoff: str) -> Dict[str, Any]:
    """What makes the run reproducible: cutoff, strategy and code versions, companyfacts.zip used."""
    import subprocess

    def _git(*args: str) -> str:
        try:
            return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, timeout=10).stdout.strip()
        except Exception:
            return ""

    zip_path = settings.FACTS_ZIP_PATH
    st = zip_path.stat()
    return {
        "strategy": strategy,
        "data_cutoff": data_cutoff,
        "strategy_version": _load_strategy_meta(strategy)["strategy_version"],
        "code_commit": _git("rev-parse", "HEAD"),
        "code_uncommitted_changes": bool(_git("status", "--porcelain", "--", "src", "config")),
        "companyfacts_zip": {
            "path": str(zip_path),
            "bytes": st.st_size,
            "sec_last_modified": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(),
        },
    }


def _sic_details(cik: str) -> Dict[str, Any]:
    from src.fetch.sec_universe import load_sic_codes

    rec = load_sic_codes().get(str(cik).zfill(10), {})
    return {"sic": rec.get("sic") or None, "sic_description": rec.get("description") or None}


def _screen(strategy: str, data_cutoff: str, output_dir: str, limit: int) -> Optional[Dict[str, Any]]:
    """Filter: universe, single extraction, metrics of the catalog and the strategy's rules."""
    from src.financials import coverage, store
    from src.fetch.sec_universe import load_universe
    from src.screening.metrics import screen_company
    from src.screening.models import Candidate, ScreeningResult
    from src.screening.providers.yfinance_provider import YFinanceProvider

    run_id = f"run_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    if not data_cutoff:
        data_cutoff = date.today().isoformat()
    logger.info(f"run_id = {run_id}, data_cutoff = {data_cutoff}")

    strat = _load_strategy_json(strategy)
    strategy_id, strategy_version = strat["strategy_id"], strat["strategy_version"]
    logger.info(f"Strategy: {strategy_id} v{strategy_version}")
    is_mid_large = strategy == "mid-large"

    logger.info("Step 1: universe of the cutoff and sector exclusions")
    universe = load_universe(data_cutoff)
    if limit > 0:
        logger.info(f"Test mode: first {limit} issuers only.")
        universe = universe[:limit]
    excluded_codes = set(strat["hygiene"].get("exclude_sic", []))
    universe = [u for u in universe if str(u.get("sic", "")) not in excluded_codes]
    logger.info(f"Universe: {len(universe)} issuers (SIC {sorted(excluded_codes)} excluded)")

    logger.info(f"Step 2: financial facts from SEC EDGAR (all concepts, filed <= {data_cutoff})")
    has_facts = store.prepare(universe, data_cutoff)
    pre_candidates = [u for u in universe if has_facts.get(u["symbol"])]
    logger.info(f"With financial facts: {len(pre_candidates)} issuers")
    if not pre_candidates:
        logger.warning("No company has financial facts.")
        return None

    logger.info("Step 3: market data of the cutoff (local snapshot)")
    bulk_prices = YFinanceProvider().get_market_data([u["symbol"] for u in pre_candidates], data_cutoff=data_cutoff)

    logger.info("Step 4: metrics of the catalog and filter rules")
    sic_of = {u["symbol"]: str(u.get("sic", "")) for u in pre_candidates}
    filter_spec = {"hygiene": strat["hygiene"], "mandate": strat["mandate"]}
    extra = {}
    for t in store.targets(pre_candidates):
        extra[t["filename"]] = {"market": {sym: bulk_prices.get(sym, {}) for sym in t["symbols"]},
                                "sic": {sym: sic_of.get(sym, "") for sym in t["symbols"]},
                                "gates": strat["metric_gates"], "cutoff": data_cutoff, "strategy": filter_spec}
    all_metrics, universe_status, decisions = {}, {}, {}
    for t, per_symbol in store.map_companies(screen_company, pre_candidates, data_cutoff, extra):
        for sym, (metrics, st, decision) in per_symbol.items():
            all_metrics[sym] = metrics
            universe_status[sym] = st
            decisions[sym] = decision

    passed = []
    for u in pre_candidates:
        ticker = u["symbol"]
        metrics = all_metrics.get(ticker)
        if metrics is None:
            continue
        cand_mcap = None if metrics.market_cap_reconciliation_status == "INSUFFICIENT_MULTI_CLASS_DATA" else metrics.market_cap
        cand = Candidate(
            ticker=ticker, company_name=u["name"], market_cap=cand_mcap, cik=str(u.get("cik", "")).zfill(10),
            sic_code=str(u.get("sic", "")), exchange=u.get("exchange", ""), strategy_id=strategy_id,
            strategy_version=strategy_version, run_id=run_id, price_effective_at=metrics.price_effective_at,
            market_cap_effective_at=metrics.market_cap_effective_at,
        )
        d = decisions[ticker]
        if d["passed"]:
            passed.append(ScreeningResult(
                candidate=cand, metrics=metrics, passed_fundamental_filter=True, passed_quality=True,
                candidate_selection_status="PASSED_FILTER", strategy_id=strategy_id,
                strategy_version=strategy_version, run_id=run_id, data_warnings=d["missing"]))
    logger.info(f"Passed the filter: {len(passed)} companies")
    _write_filter_decisions(output_dir, decisions)
    coverage.write(output_dir, "universe", universe_status.values())
    coverage.write(output_dir, "survivors", [universe_status[r.candidate.ticker] for r in passed])

    return {"strategy": strategy, "strategy_id": strategy_id, "strategy_version": strategy_version,
            "is_mid_large": is_mid_large, "config": strat, "cutoff": data_cutoff, "run_dir": output_dir,
            "passed": passed, "prices": bulk_prices}


def _write_filter_decisions(output_dir: str, decisions: Dict[str, Dict[str, Any]]) -> None:
    """filter.json: every company of the universe with its sector profile and why it passes or not."""
    from collections import Counter

    rows = [{"ticker": t, **d} for t, d in sorted(decisions.items())]
    counts = Counter("PASS" if d["passed"] else d["failure_type"] for d in decisions.values())
    Path(output_dir, "filter.json").write_text(json.dumps({"counts": dict(counts), "companies": rows}, indent=1),
                                               encoding="utf-8")


def _finish_screen(st: Dict[str, Any]) -> None:
    """Distress of the survivors (D5), ordering, enrichment and outputs."""
    from src.fetch.sec_documents import load_documentary_snapshot
    from src.financials import store
    from src.financials.catalog import Company
    from src.screening import distress
    from src.screening.candidate_loader import CandidateLoader
    from src.screening.enrichment import enrich_candidate
    from src.screening.screener import ValuationScreener, select_top_candidates

    strategy, data_cutoff, output_dir = st["strategy"], st["cutoff"], st["run_dir"]
    strat_config, strategy_id, strategy_version = st["config"], st["strategy_id"], st["strategy_version"]
    loader = CandidateLoader(output_dir=output_dir)

    logger.info("Step 5: distress of the survivors (bankruptcy, going concern, liquidation)")
    entities = (load_documentary_snapshot(data_cutoff) or {}).get("entities") or {}
    passed, report = [], []
    for res in st["passed"]:
        d = distress.evaluate(entities.get(res.candidate.cik), data_cutoff, res.candidate.company_name)
        res.distress = d
        report.append({"cik": res.candidate.cik, "ticker": res.candidate.ticker, "status": d.status,
                       "reason": d.reason, "evidence": d.evidence})
        if d.status == distress.BLOCKED:
            logger.warning(f"  {res.candidate.ticker}: blocked by distress ({d.reason}): {'; '.join(d.evidence)}")
        else:
            passed.append(res)
    counts = {k: sum(r["status"] == k for r in report) for k in (distress.BLOCKED, distress.CLEAR, distress.NO_EVIDENCE)}
    Path(output_dir, "distress.json").write_text(json.dumps(
        {"data_cutoff": data_cutoff, "documentary_snapshot": bool(entities), "counts": counts,
         "companies": report}, indent=1), encoding="utf-8")
    logger.info(f"Distress: {counts}")

    if passed:
        logger.info("Step 6: ordering")
        if st["is_mid_large"]:
            top, leftover = select_top_candidates(passed, max_candidates=strat_config.get("maximum_candidates"))
            final_candidates = top + leftover
        else:
            final_candidates = ValuationScreener().score_candidates(passed, {}, strat_config["valuation_ranking"])
            top = [c for c in final_candidates if getattr(c, "selected_top_50", False)]

        logger.info(f"Step 7: enriching {len(top)} candidates")
        enriched = []
        for res in top:
            facts = store.load(res.candidate.cik, data_cutoff)
            market = dict(st["prices"].get(res.candidate.ticker, {}), classes_included=res.metrics.classes_included)
            c = Company(facts, market, res.candidate.ticker, data_cutoff)
            e = enrich_candidate(res, c, _sic_details(res.candidate.cik), strategy_id=strategy_id,
                                 strategy_version=strategy_version, data_cutoff=data_cutoff)
            e.distress_status = res.distress.status
            enriched.append(e)

        logger.info("Step 8: saving results")
        loader.save_stage1_candidates(final_candidates, strategy, data_cutoff=data_cutoff)
        loader.save_candidates(final_candidates, strategy, data_cutoff=data_cutoff)
        loader.save_enriched_candidates(enriched, strategy, data_cutoff=data_cutoff)
        logger.info(f"Saved {len(enriched)} enriched candidates.")



# ---------------------------------------------------------------------------
# score
# ---------------------------------------------------------------------------

def _clean_opt_str(val: Any) -> Optional[str]:
    if val is None:
        return None
    if isinstance(val, float) and (val != val):
        return None
    s = str(val).strip()
    return s if s and s.lower() not in ("nan", "none") else None


def classify_scored(
    score_eval, score_primary: float, policy, deep_selection: Dict[str, Any], foreign_issuer: bool = False
) -> Dict[str, Any]:
    """Coverage tier (policy) and DEEP selection (strategy) of a scored company."""
    from src.scoring.contracts.fast_scoring import ComponentStatusEnum

    cov = policy.coverage
    val_cov = score_eval.company_score_v2_validated_coverage
    # Every weighted component is computed, so coverage is measured over the whole weight.
    applicable_data_denominator = round(
        sum(m.overall_weight for d in score_eval.dimensions.values() for m in d.metrics.values()), 4
    )
    activation_eligible_denominator = applicable_data_denominator
    act_cov = round(val_cov / activation_eligible_denominator, 4)

    acct_metric = None
    if "GOVERNANCE_EXECUTION_AND_RISK" in score_eval.dimensions:
        acct_metric = score_eval.dimensions["GOVERNANCE_EXECUTION_AND_RISK"].metrics.get("accounting_and_disclosure_integrity")
    acct_insufficient = (
        acct_metric is None
        or acct_metric.status == ComponentStatusEnum.INSUFFICIENT_DATA
        or acct_metric.component_score is None
    )

    if act_cov >= cov["high"]:
        coverage_tier = "HIGH"
    elif act_cov >= cov["low"]:
        coverage_tier = "LIMITED"
    else:
        coverage_tier = "INSUFFICIENT"
    # Without accounting-integrity evidence a company cannot reach HIGH coverage.
    if acct_insufficient and coverage_tier == "HIGH":
        coverage_tier = "LIMITED"

    min_score, tiers = deep_selection["min_score"], deep_selection["coverage_tiers"]
    reasons = []
    if foreign_issuer and deep_selection["exclude_foreign_issuers"]:
        reasons.append("FOREIGN_ISSUER: emisor extranjero (20-F/40-F), fuera de alcance")
    if score_primary < min_score:
        reasons.append(f"score {score_primary:.2f} < {min_score:g}")
    if coverage_tier not in tiers:
        reasons.append(f"coverage {coverage_tier} not in {'/'.join(tiers)}")
    selected = not reasons
    reason = (
        f"SELECTED: score {score_primary:.2f} >= {min_score:g}, coverage {coverage_tier}"
        if selected else "NOT_SELECTED: " + "; ".join(reasons)
    )
    return {
        "validated_coverage": float(val_cov),
        "activation_eligible_coverage": float(act_cov),
        "applicable_data_denominator": float(applicable_data_denominator),
        "activation_eligible_denominator": float(activation_eligible_denominator),
        "coverage_tier": coverage_tier,
        "deep_selected": selected,
        "deep_selection_reason": reason,
    }


def _blocked_fields(cand_meta: Dict[str, Any]) -> Dict[str, Any]:
    b_reason = cand_meta.get("blocking_reason", "Candidate blocked by adapter")
    b_status = cand_meta.get("result_status", "BLOCKED")
    if b_status == "BLOCKED_INPUT_FAILED":
        pop_bucket = "INPUT_FAILED"
        prof_app_status = cand_meta.get("profile_applicability_status")
        final_auth = cand_meta.get("final_status_authority") or "FastDistressGate"
    elif (
        b_status in ("BLOCKED_UNSUPPORTED_PROFILE", "PROFILE_UNRESOLVED")
        or str(b_status).startswith("OUT_OF_SCOPE")
        or cand_meta.get("population_bucket") == "OUT_OF_SCOPE"
    ):
        pop_bucket = "OUT_OF_SCOPE"
        prof_app_status = b_status
        final_auth = cand_meta.get("final_status_authority") or "FastApplicabilityGate"
    else:
        pop_bucket = cand_meta.get("population_bucket") or "GATE_BLOCKED"
        prof_app_status = b_status
        final_auth = cand_meta.get("final_status_authority") or "FastDistressGate"
    return {
        "profile_applicability_status": prof_app_status,
        "final_gate_status": b_status,
        "final_status_authority": final_auth,
        "secondary_statuses": cand_meta.get("secondary_statuses", []),
        "score_primary": None, "score_sensitivity": None, "D1": None, "D2": None, "D3": None, "D4": None,
        "validated_coverage": 0.0,
        "activation_eligible_coverage": 0.0,
        "applicable_data_denominator": 0.0,
        "activation_eligible_denominator": 0.0,
        "coverage_tier": "BLOCKED",
        "result_status": b_status,
        "population_bucket": pop_bucket,
        "deep_selected": False,
        "deep_selection_reason": f"NOT_SELECTED: {b_status}: {b_reason}",
        "blocking_reason": b_reason,
        "warning_summary": "ENTITY_BLOCKED",
        "warnings": "[]",
    }


SCORES_SCHEMA = pa.schema([
    ("cik", pa.string()), ("canonical_ticker", pa.string()), ("legal_entity_name", pa.string()),
    ("data_cutoff", pa.string()), ("strategy_id", pa.string()), ("strategy_version", pa.string()),
    ("policy_version", pa.string()), ("adapter_version", pa.string()),
    ("distress_status", pa.string()),
    ("score_primary", pa.float64()), ("score_sensitivity", pa.float64()),
    ("D1", pa.float64()), ("D2", pa.float64()), ("D3", pa.float64()), ("D4", pa.float64()),
    ("validated_coverage", pa.float64()), ("activation_eligible_coverage", pa.float64()),
    ("coverage_tier", pa.string()), ("result_status", pa.string()), ("population_bucket", pa.string()),
    ("deep_selected", pa.bool_()), ("deep_selection_reason", pa.string()),
    ("blocking_reason", pa.string()), ("warning_summary", pa.string()), ("warnings", pa.string()),
])


def _scored_coverage(run_path: Path, candidates_df, records: List[Dict[str, Any]], data_cutoff: str) -> None:
    """Coverage of the catalog metrics among the scored companies (metric_coverage.json)."""
    from src.financials import coverage, store
    from src.financials.catalog import Company

    prices = {str(r.get("cik", "")).zfill(10): r.get("current_price") for _, r in candidates_df.iterrows()}
    per_company = []
    for r in records:
        if r["population_bucket"] != "SCORED":
            continue
        facts = store.load(r["cik"], data_cutoff[:10])
        if facts is not None:
            price = prices.get(r["cik"])
            c = Company(facts, {"price": price if price == price else None}, r["canonical_ticker"], data_cutoff[:10])
            per_company.append(coverage.statuses(c.all_values()))
    coverage.write(str(run_path), "scored", per_company)


def _check_input(df) -> None:
    for col in ("cik", "ticker"):
        if col not in df.columns:
            raise ValueError(f"Input parquet is missing column {col!r}")
    if len(df) == 0:
        raise ValueError("Input parquet has no candidates")
    ciks = df["cik"].astype(str).str.zfill(10)
    dups = ciks[ciks.duplicated()].tolist()
    if dups:
        raise ValueError(f"Duplicate CIKs in input parquet: {dups}")


def score(
    run_dir: str,
    data_cutoff: Optional[str] = None,
    strategy: Optional[str] = None,
    input_parquet: Optional[str] = None,
    weight_set: str = "B1",
    render_reports: bool = True,
) -> Dict[str, Any]:
    """Score the candidates of a run directory and write scores and reports into it.

    input_parquet defaults to the enriched candidates written by `screen`. It may also be a
    self-contained fast_input.parquet (as used by the tests).
    """
    from src.scoring.policy import load_policy
    from src.scoring.fast_scoring_engine_v2 import FastScoringEngineV2
    from src.scoring.preliminary_parquet_adapter import PreliminaryParquetToFastInputAdapter
    from src.fetch.sec_universe import security_master_file
    from src.scoring.security_master import SecurityMaster
    from src.screening.fast_input_builder import FastInputBuilder
    from src.screening.offline import OfflineNetworkGuard

    run_path = Path(run_dir)
    run_path.mkdir(parents=True, exist_ok=True)
    run_meta_file = run_path / "run.json"
    run_meta = json.loads(run_meta_file.read_text(encoding="utf-8")) if run_meta_file.is_file() else {}
    strategy = strategy or run_meta.get("strategy") or "mid-large"
    data_cutoff = data_cutoff or run_meta.get("data_cutoff")
    if not data_cutoff or len(data_cutoff) < 10:
        raise ValueError(f"An explicit data cutoff (YYYY-MM-DD) is required, got {data_cutoff!r}")
    datetime.fromisoformat(data_cutoff.replace("Z", "+00:00"))
    input_parquet = input_parquet or str(run_path / f"candidates_enriched_{strategy}.parquet")
    strategy_version = _load_strategy_meta(strategy)["strategy_version"]

    source_tbl = pq.read_table(input_parquet)
    _check_input(source_tbl.to_pandas())
    is_self_contained = "is_self_contained_fast_input" in source_tbl.column_names

    fast_input_file = run_path / "fast_input.parquet"
    if is_self_contained:
        # Identity was already resolved when the self-contained input was built.
        if Path(input_parquet).resolve() != fast_input_file.resolve():
            pq.write_table(source_tbl, fast_input_file)
    else:
        master_file = security_master_file(data_cutoff)
        SecurityMaster.load(str(master_file))
        logger.info(f"Security master: {master_file}")
        FastInputBuilder.build_fast_input_parquet(
            source_parquet_path=input_parquet,
            output_parquet_path=str(fast_input_file),
            data_cutoff=data_cutoff,
        )
    candidates_df = pq.read_table(fast_input_file).to_pandas()
    selected_count = len(candidates_df)
    logger.info(f"Selected population: {selected_count} candidates")

    adapter = PreliminaryParquetToFastInputAdapter(data_cutoff=data_cutoff, forbid_raw_sec_access=True)
    policy = load_policy()
    deep_selection = _load_strategy_json(strategy)["deep_selection"]
    engine = FastScoringEngineV2(policy=policy)

    records: List[Dict[str, Any]] = []
    failed: List[Dict[str, Any]] = []
    with OfflineNetworkGuard():
        for idx, row in candidates_df.iterrows():
            cik = str(row.get("cik", "")).strip().zfill(10)
            ticker = str(row.get("ticker", "")).strip().upper()
            legal_name = str(row.get("company_name", row.get("legal_entity_name", ticker))).strip()
            logger.info(f"[{idx + 1}/{selected_count}] Processing {ticker} (CIK: {cik})...")
            try:
                ent_in, cand_meta = adapter.adapt_candidate(row)
            except Exception as e:
                logger.error(f"  Unexpected exception in adapter for {ticker}: {e}")
                failed.append({"cik": cik, "ticker": ticker, "reason": f"Adapter exception: {e}"})
                continue

            base = {
                "cik": cik,
                "canonical_ticker": ticker,
                "legal_entity_name": legal_name,
                "run_id": run_path.name,
                "data_cutoff": data_cutoff,
                "strategy_id": strategy,
                "strategy_version": strategy_version,
                "policy_version": policy.version,
                "weight_set": weight_set,
                "adapter_version": adapter.ADAPTER_VERSION,
                "distress_status": _clean_opt_str(cand_meta.get("distress_status")),
            }

            if ent_in is None:
                rec = {**base, **_blocked_fields(cand_meta)}
                records.append(rec)
                logger.warning(f"  -> BLOCKED ({rec['result_status']}): {rec['blocking_reason']}")
                continue

            try:
                score_eval = engine.evaluate_company_score_v2(ent_in, primary_weight_set=weight_set)
            except Exception as e:
                logger.error(f"  Scoring engine failure for {ticker}: {e}")
                failed.append({"cik": cik, "ticker": ticker, "reason": f"Scoring engine error: {e}"})
                continue

            score_primary = score_eval.company_score_v2_raw_observed
            score_sensitivity = score_eval.company_score_v2_reporting_model_adjusted_sensitivity
            dims = [score_eval.dimensions.get(d) for d in (
                "GROWTH_QUALITY_AND_PERSISTENCE", "OPERATING_ECONOMICS_AND_VALUE_CAPTURE",
                "FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY", "GOVERNANCE_EXECUTION_AND_RISK")]
            d_scores = [d.raw_dimension_score if d else None for d in dims]
            all_warns = list(score_eval.warnings)
            rec = {
                **base,
                "profile_applicability_status": "ELIGIBLE_FAST_STANDARD",
                "final_gate_status": "ELIGIBLE_FAST_STANDARD",
                "final_status_authority": "FastApplicabilityGate",
                "secondary_statuses": [],
                "score_primary": float(score_primary),
                "score_sensitivity": float(score_sensitivity) if score_sensitivity is not None else None,
                **{f"D{i + 1}": (float(s) if s is not None else None) for i, s in enumerate(d_scores)},
                **classify_scored(
                    score_eval, score_primary, policy, deep_selection, bool(cand_meta.get("foreign_issuer"))
                ),
                "result_status": "SCORED",
                "population_bucket": "SCORED",
                "blocking_reason": None,
                "warning_summary": "; ".join(all_warns) if all_warns else None,
                "warnings": json.dumps(all_warns) if all_warns else "[]",
                "detailed_evaluation": score_eval.model_dump(mode="json"),
            }
            records.append(rec)
            logger.info(
                f"  -> SCORED: Score={score_primary:.2f}, "
                f"ValidatedCoverage={rec['validated_coverage']:.2%}, Tier={rec['coverage_tier']}"
            )

    _scored_coverage(run_path, candidates_df, records, data_cutoff)
    buckets = [r["population_bucket"] for r in records]
    counts = {
        "selected_count": selected_count,
        "scored_count": buckets.count("SCORED"),
        "gate_blocked_count": buckets.count("GATE_BLOCKED"),
        "out_of_scope_count": buckets.count("OUT_OF_SCOPE"),
        "input_failed_count": buckets.count("INPUT_FAILED"),
        "system_failed_count": len(failed),
    }
    if failed or len(records) != selected_count:
        raise RuntimeError(f"Scoring failed for {len(failed)} companies: {failed}")
    logger.info(f"Population: {counts}")

    pq.write_table(
        pa.Table.from_pylist(records, schema=SCORES_SCHEMA), run_path / "company_scores.parquet", compression="SNAPPY"
    )
    payload = {
        "data_cutoff": data_cutoff,
        "strategy": strategy,
        "policy_version": policy.version,
        "weight_set": weight_set,
        "counts": counts,
        "scores": records,
    }
    (run_path / "company_scores.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


    if render_reports:
        from src.scoring.reporting.markdown_report import render_run
        render_run(str(run_path))
    return payload
