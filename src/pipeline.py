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
STRATEGIES_DIR = REPO_ROOT / "config" / "strategies"
STRATEGY_FILES = {"mid-large": "mid_large.json", "small": "small_cap.json"}
SUPPORTED_STRATEGIES = tuple(STRATEGY_FILES)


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
    screen(strategy, data_cutoff, run_dir, limit=limit)
    if strategy != "mid-large":
        logger.info("Scoring is only defined for mid-large; stopping after screen.")
        return
    if online:
        from src.fetch import sec_documents

        sec_documents.run(run_dir, data_cutoff)
    score(run_dir, data_cutoff=data_cutoff, strategy=strategy)


# ---------------------------------------------------------------------------
# screen
# ---------------------------------------------------------------------------

def _load_strategy_json(strategy: str) -> dict:
    return json.loads((STRATEGIES_DIR / STRATEGY_FILES[strategy]).read_text(encoding="utf-8"))


def _load_strategy_meta(strategy: str) -> dict:
    data = _load_strategy_json(strategy)
    return {
        "strategy_id": data.get("strategy_id", strategy.upper()),
        "strategy_version": data.get("strategy_version", "UNKNOWN"),
    }


def _load_strategy_config(strategy: str):
    from src.screening.strategy_loader import get_strategy
    return get_strategy(strategy)


def screen(strategy: str, data_cutoff: str, run_dir: str, limit: int = 0) -> int:
    """Run the Stage 1 filter on the local data of the cutoff and write the candidates into run_dir."""
    from src.screening.offline import OfflineNetworkGuard

    if strategy not in SUPPORTED_STRATEGIES:
        raise ValueError(f"Unsupported strategy {strategy!r}; use one of {SUPPORTED_STRATEGIES}")
    os.makedirs(run_dir, exist_ok=True)
    with OfflineNetworkGuard():
        _screen(strategy, data_cutoff, run_dir, limit=limit)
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


def _screen(strategy: str, data_cutoff: str, output_dir: str, limit: int) -> None:
    from src.fetch.sec_universe import load_universe
    from src.screening.candidate_loader import CandidateLoader
    from src.screening.enrichment import build_failed_missing_full_sec_candidate, enrich_candidate
    from src.screening.filter_engine import FilterEngine
    from src.screening.metrics import calculate_edgar_metrics
    from src.screening.models import Candidate
    from src.screening.providers.edgar_provider import EdgarProvider
    from src.screening.providers.macro_provider import get_macro_data
    from src.screening.providers.yfinance_provider import YFinanceProvider
    from src.screening.screener import ValuationScreener, select_top_candidates

    run_id = f"run_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    if not data_cutoff:
        data_cutoff = date.today().isoformat()
    logger.info(f"run_id = {run_id}")
    logger.info(f"data_cutoff = {data_cutoff}")

    strat_config = _load_strategy_config(strategy)
    strat_meta = _load_strategy_meta(strategy)
    strategy_id = strat_config.strategy_id or strat_meta["strategy_id"]
    strategy_version = strat_config.version or strat_meta["strategy_version"]
    logger.info(f"Strategy: {strategy_id} v{strategy_version}")
    is_mid_large = strategy == "mid-large"

    edgar = EdgarProvider()
    yf_provider = YFinanceProvider()
    q_screener = FilterEngine(strat_config)
    v_screener = ValuationScreener()
    loader = CandidateLoader(output_dir=output_dir)

    logger.info("Paso 1: Universo de la fecha...")
    universe = load_universe(data_cutoff)
    if limit > 0:
        logger.info(f"Modo de prueba: limitando a las primeras {limit} empresas.")
        universe = universe[:limit]

    excluded_codes = set(strat_config.excluded_sic_codes)
    logger.info(f"Paso 1.5: Filtro Sectorial (excluye SIC {sorted(excluded_codes)})...")
    universe_filtered = []
    excluded_sic = []
    for u in universe:
        if str(u.get("sic", "")) in excluded_codes:
            u["exclusion_reason"] = f"SIC {u.get('sic')} excluded by the strategy"
            excluded_sic.append(u)
        else:
            universe_filtered.append(u)
    logger.info(f"Empresas excluidas por sector: {len(excluded_sic)}")
    universe = universe_filtered
    logger.info(f"Universo: {len(universe)} emisores")

    required_concepts = strat_config.get_required_concepts()
    logger.info(f"Paso 2: Extraer datos JSON de SEC EDGAR (solo {len(required_concepts)} conceptos requeridos, PIT cutoff: {data_cutoff})...")
    has_facts = edgar.prepare_company_facts(universe, concepts=required_concepts, data_cutoff=data_cutoff)

    logger.info("Paso 3: Pre-filtro Contable (SEC)...")
    pre_candidates = [u for u in universe if has_facts.get(u["symbol"])]
    logger.info(f"Superan el pre-filtro contable: {len(pre_candidates)} empresas.")
    if not pre_candidates:
        logger.warning("Ninguna empresa superó el pre-filtro.")
        return

    pre_tickers = [u["symbol"] for u in pre_candidates]
    logger.info(f"Paso 4: Descargando datos de mercado (3y) solo para supervivientes (cutoff: {data_cutoff})...")
    bulk_prices = yf_provider.get_market_data(pre_tickers, data_cutoff=data_cutoff)

    candidates_passed_quality = []
    borderline_candidates = []
    logger.info("Paso 5: Evaluación Final (Market Cap)...")
    all_metrics = edgar.calculate_metrics_bulk(
        pre_candidates, bulk_prices, concepts=required_concepts, data_cutoff=data_cutoff, gates=strat_config.metric_gates
    )
    for u in pre_candidates:
        ticker = u["symbol"]
        metrics = all_metrics[ticker]
        cand_mcap = (
            None
            if getattr(metrics, "market_cap_reconciliation_status", "") == "INSUFFICIENT_MULTI_CLASS_DATA"
            else metrics.market_cap
        )
        cand = Candidate(
            ticker=ticker,
            company_name=u["name"],
            market_cap=cand_mcap,
            cik=str(u.get("cik", "")).zfill(10),
            sic_code=str(u.get("sic", "")),
            sic_description="",
            exchange=u.get("exchange", ""),
            strategy_id=strategy_id,
            strategy_version=strategy_version,
            run_id=run_id,
            price_effective_at=metrics.price_effective_at,
            market_cap_effective_at=metrics.market_cap_effective_at,
        )
        res = q_screener.evaluate(cand, metrics, run_id=run_id)
        if res.passed_fundamental_filter:
            candidates_passed_quality.append(res)
        elif len(res.borderline_flags) > 0:
            borderline_candidates.append(res)
    logger.info(f"Han superado el Filtro Fundamental: {len(candidates_passed_quality)} empresas.")

    if candidates_passed_quality:
        logger.info("Paso 5.5: Cumplimentación posterior (Descargando todos los campos para supervivientes)...")
        survivors_universe = [
            {
                "symbol": r.candidate.ticker,
                "cik": r.candidate.cik,
                "classes_included": list(getattr(r.metrics, "classes_included", None) or [r.candidate.ticker]),
            }
            for r in candidates_passed_quality
        ]
        full_sec_data = edgar.process_company_facts_bulk(survivors_universe, concepts=None, data_cutoff=data_cutoff)
        for r in candidates_passed_quality:
            ticker = r.candidate.ticker
            data = full_sec_data.get(ticker)
            if data and (data.get("annual") or data.get("quarterly")):
                r.metrics = calculate_edgar_metrics(
                    ticker, data, bulk_prices.get(ticker, {}), data_cutoff=data_cutoff, gates=strat_config.metric_gates
                )

        logger.info("Paso 6: Aplicando Selección Canónica / Filtro de Valoración...")
        val_data = {}
        if is_mid_large:
            max_cands = strat_config.metadata.get("maximum_candidates") if getattr(strat_config, "metadata", None) else None
            top_50, leftover = select_top_candidates(candidates_passed_quality, max_candidates=max_cands)
            final_candidates = top_50 + leftover
        else:
            final_candidates = v_screener.score_candidates(candidates_passed_quality, val_data, strat_config.valuation_ranking)
            top_50 = [c for c in final_candidates if getattr(c, "selected_top_50", False)]

        logger.info("Paso 7: Enriqueciendo TOP 50 con datos brutos...")
        yf_enriched_data = {}
        macro_data = get_macro_data(data_cutoff=data_cutoff)
        enriched_candidates = []
        for res in top_50:
            t = res.candidate.ticker
            s_data = full_sec_data.get(t)
            sub_data = edgar.get_submission_details(res.candidate.cik, data_cutoff=data_cutoff)
            if not s_data or not (s_data.get("annual") or s_data.get("quarterly")):
                enriched = build_failed_missing_full_sec_candidate(
                    res, sub_data=sub_data, strategy_id=strategy_id,
                    strategy_version=strategy_version, data_cutoff=data_cutoff,
                )
            else:
                enriched = enrich_candidate(
                    res, s_data, yf_enriched_data.get(t, {}), macro_data, sub_data,
                    strategy_id=strategy_id, strategy_version=strategy_version, data_cutoff=data_cutoff,
                )
            enriched_candidates.append(enriched)

        logger.info("Paso 8: Guardando resultados...")
        loader.save_stage1_candidates(final_candidates, strategy, data_cutoff=data_cutoff)
        loader.save_candidates(final_candidates, strategy, data_cutoff=data_cutoff)
        loader.save_enriched_candidates(enriched_candidates, strategy, data_cutoff=data_cutoff)
        logger.info(f"Proceso completado. Se han guardado {len(enriched_candidates)} empresas TOP enriquecidas.")

    if borderline_candidates:
        loader.save_borderline(borderline_candidates, strategy)
        logger.info(f"Se han guardado {len(borderline_candidates)} candidatos borderline.")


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
    d3 = score_eval.dimensions.get("FINANCIAL_HEALTH_AND_CAPITAL_EFFICIENCY")
    m_lev = d3.metrics.get("leverage_and_interest_capacity") if (d3 and d3.metrics) else None
    is_debt_free = (
        m_lev is not None
        and m_lev.status == ComponentStatusEnum.NOT_APPLICABLE
        and m_lev.component_status_reason == "CERTIFIED_DEBT_FREE"
    )
    # Debt-free companies have one component (leverage) structurally not applicable,
    # so their activation denominator excludes it.
    applicable_data_denominator = cov["applicable_data_denominator"]
    activation_eligible_denominator = cov["debt_free_denominator"] if is_debt_free else cov["applicable_data_denominator"]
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
    ("distress_evidence_coverage", pa.string()), ("distress_gate_result", pa.string()),
    ("distress_lifecycle_status", pa.string()), ("distress_status", pa.string()),
    ("score_primary", pa.float64()), ("score_sensitivity", pa.float64()),
    ("D1", pa.float64()), ("D2", pa.float64()), ("D3", pa.float64()), ("D4", pa.float64()),
    ("validated_coverage", pa.float64()), ("activation_eligible_coverage", pa.float64()),
    ("coverage_tier", pa.string()), ("result_status", pa.string()), ("population_bucket", pa.string()),
    ("deep_selected", pa.bool_()), ("deep_selection_reason", pa.string()),
    ("blocking_reason", pa.string()), ("warning_summary", pa.string()), ("warnings", pa.string()),
])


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
    companyfacts_zip = str(settings.FACTS_ZIP_PATH)

    fast_input_file = run_path / "fast_input.parquet"
    work_dir = run_path / ".work"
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
            companyfacts_zip_path=companyfacts_zip,
            staging_dir=str(work_dir / "builder"),
        )
    candidates_df = pq.read_table(fast_input_file).to_pandas()
    selected_count = len(candidates_df)
    logger.info(f"Selected population: {selected_count} candidates")

    adapter = PreliminaryParquetToFastInputAdapter(
        data_cutoff=data_cutoff,
        companyfacts_zip_path=companyfacts_zip,
        staging_dir=str(work_dir / "adapter"),
        forbid_raw_sec_access=True,
    )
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
                "distress_evidence_coverage": _clean_opt_str(cand_meta.get("distress_evidence_coverage")),
                "distress_gate_result": _clean_opt_str(cand_meta.get("distress_gate_result")),
                "distress_lifecycle_status": _clean_opt_str(cand_meta.get("distress_lifecycle_status")),
                "distress_status": _clean_opt_str(cand_meta.get("distress_status") or cand_meta.get("distress_gate_result")),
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
            distress_warns = [str(w) for w in cand_meta.get("warnings", []) if "DISTRESS" in str(w)]
            all_warns = list(score_eval.warnings) + [w for w in distress_warns if w not in score_eval.warnings]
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

    if work_dir.exists():
        import shutil
        shutil.rmtree(work_dir, ignore_errors=True)

    if render_reports:
        from src.scoring.reporting.markdown_report import render_run
        render_run(str(run_path))
    return payload
