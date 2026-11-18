import argparse
import logging
import sys
import os
import csv
import json
import uuid
from datetime import date, datetime, timezone

FEDERALES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if FEDERALES_DIR not in sys.path:
    sys.path.insert(0, FEDERALES_DIR)

from src.stage1.providers.edgar_provider import EdgarProvider
from src.stage1.providers.yfinance_provider import YFinanceProvider
from src.stage1.metrics import calculate_edgar_metrics
from src.stage1.providers.macro_provider import get_macro_data
from src.stage1.enrichment import enrich_candidate, build_failed_missing_full_sec_candidate
from src.stage1.screener import ValuationScreener
from src.stage1.candidate_loader import CandidateLoader
from src.stage1.models import StrategyType, Candidate, GateStatus
from src.stage1.config.settings import settings

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

# Path to federales strategy configs (single source of truth for strategy metadata)
_FEDERALES_STRATEGIES_DIR = os.path.join(FEDERALES_DIR, "config", "strategies")
_STRATEGY_FILE_MAP = {
    "mid-large": "mid_large.json",
    "small": "small_cap.json",
}

def _load_strategy_meta(strategy: str) -> dict:
    """Return strategy_id and strategy_version from the federales strategy JSON."""
    fname = _STRATEGY_FILE_MAP.get(strategy)
    if not fname:
        return {"strategy_id": strategy.upper(), "strategy_version": "UNKNOWN"}
    path = os.path.join(_FEDERALES_STRATEGIES_DIR, fname)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return {
            "strategy_id": data.get("strategy_id", strategy.upper()),
            "strategy_version": data.get("strategy_version", "UNKNOWN"),
        }
    except Exception as e:
        logger.warning(f"Could not load strategy meta from {path}: {e}")
        return {"strategy_id": strategy.upper(), "strategy_version": "UNKNOWN"}


def run_screener(strategy: str, limit: int, data_cutoff: str = "", offline_mode: bool = True, output_dir: str = "outputs"):
    from pathlib import Path
    from src.engine.runtime_manifest_builder import (
        RuntimeManifestBuilder,
        HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH,
        HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH_ROLE,
    )
    from src.stage1.config.strategies import get_strategy
    from src.stage1.filter_engine import FilterEngine
    
    # Runtime manifest verification & 4-bundle provenance (H7B-AC2)
    rt_builder = RuntimeManifestBuilder(Path(FEDERALES_DIR))
    full_rt_manifest = rt_builder.build_full_runtime_manifest()
    rt_builder.verify_runtime_manifest_integrity(full_rt_manifest)
    runtime_provenance = {
        "schema_version": full_rt_manifest["schema_version"],
        "stage1_runtime_hash": full_rt_manifest["stage1_runtime_hash"],
        "fast_runtime_hash": full_rt_manifest["fast_runtime_hash"],
        "reporter_runtime_hash": full_rt_manifest["reporter_runtime_hash"],
        "data_fast_release_hash": full_rt_manifest["data_fast_release_hash"],
        "environment_lock_sha256": full_rt_manifest["environment_contract"]["environment_lock_sha256"],
        "python_version": full_rt_manifest["environment_contract"]["python_version"],
        "platform_contract": full_rt_manifest["environment_contract"]["platform_contract"],
        "repository_commit_sha": full_rt_manifest["git_provenance"]["repository_commit_sha"],
        "repository_tree_sha": full_rt_manifest["git_provenance"]["repository_tree_sha"],
        "working_tree_clean": full_rt_manifest["git_provenance"]["working_tree_clean"],
        "runtime_bundle_hash": HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH,
        "runtime_bundle_hash_role": HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH_ROLE,
    }

    # Generate unique run_id
    run_id = f"run_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    logger.info(f"run_id = {run_id}")

    # Resolve data_cutoff: explicit (backtest) or today (real-time)
    if not data_cutoff:
        data_cutoff = date.today().isoformat()
    logger.info(f"data_cutoff = {data_cutoff}")

    # Declarative strategy loading for mid-large
    strat_config = None
    if strategy in ('mid-large', 'mid-large-v2', 'MID_LARGE_COMPOUNDER'):
        try:
            from src.engine.strategy_loader import load_declarative_strategy
            json_path = os.path.join(_FEDERALES_STRATEGIES_DIR, "mid_large.json")
            if os.path.exists(json_path):
                strat_config = load_declarative_strategy(json_path)
                logger.info(f"Loaded declarative strategy from {json_path}")
        except Exception as e:
            logger.warning(f"Could not load declarative strategy, falling back to Python config: {e}")
            
    if strat_config is None:
        try:
            strat_config = get_strategy(strategy)
        except ValueError as e:
            logger.error(str(e))
            return

    # Load strategy lineage: prefer strat_config attributes if present, else fallback to federales JSON
    strat_meta = _load_strategy_meta(strategy)
    strategy_id = strat_config.strategy_id or strat_meta["strategy_id"]
    strategy_version = strat_config.version or strat_meta["strategy_version"]
    logger.info(f"Strategy: {strategy_id} v{strategy_version}")

    is_mid_large = strategy in ('mid-large', 'mid-large-v2', 'MID_LARGE_COMPOUNDER', 'dividend-kings')
    strat = StrategyType.MID_LARGE_CAP if is_mid_large else StrategyType.SMALL_CAP

    edgar = EdgarProvider(offline_mode=offline_mode)
    yf_provider = YFinanceProvider(offline_mode=offline_mode)
    q_screener = FilterEngine(strat_config)
    v_screener = ValuationScreener()
    effective_output_dir = output_dir or "outputs"
    loader = CandidateLoader(output_dir=effective_output_dir)
    
    logger.info("Paso 1: Descargando Universo y Filtro OTC...")
    universe = edgar.get_us_universe(data_cutoff=data_cutoff)
    if not universe:
        logger.error("No se pudo obtener el universo de SEC EDGAR.")
        return
        
    if limit > 0:
        logger.info(f"Modo de prueba: limitando a las primeras {limit} empresas.")
        universe = universe[:limit]
        
    logger.info("Paso 1.5: Filtro Sectorial (Excluyendo REITs) y Resolución Canónica de Universo...")
    os.makedirs(effective_output_dir, exist_ok=True)
    
    universe_filtered = []
    excluded_sic = []
    
    for u in universe:
        sic = str(u.get('sic', ''))
        if sic == '6798':
            u['exclusion_reason'] = "SIC 6798 (REITs)"
            excluded_sic.append(u)
        else:
            universe_filtered.append(u)
            
    logger.info(f"Empresas excluidas por ser REITs: {len(excluded_sic)}")
    
    # Deduplicate universe at issuer grain: 1 row per CIK, exclude derivatives & debt notes
    universe, snapshot_meta = edgar.build_canonical_universe(universe_filtered, data_cutoff=data_cutoff)
    logger.info(f"Universo canónico deduplicado: {len(universe)} emisores únicos (SHA256: {snapshot_meta.get('snapshot_sha256')})")
    tickers = [u['symbol'] for u in universe]
        
    required_concepts = strat_config.get_required_concepts()
    logger.info(f"Paso 2: Extraer datos JSON de SEC EDGAR (solo {len(required_concepts)} conceptos requeridos, PIT cutoff: {data_cutoff})...")
    sec_data = edgar.process_company_facts_bulk(universe, concepts=required_concepts, data_cutoff=data_cutoff)
    
    logger.info("Paso 3: Pre-filtro Contable (SEC)...")
    pre_candidates = []
    for u in universe:
        ticker = u['symbol']
        data = sec_data.get(ticker)
        if not data or (not data['annual'] and not data['quarterly']):
            continue
            
        metrics = calculate_edgar_metrics(ticker, data, {}, data_cutoff=data_cutoff)
        
        # Para ambas estrategias, dejamos que QualityScreener haga el filtrado completo en Paso 5
        # ya que necesitamos evaluar lógicas sectoriales complejas y capturar los motivos de exclusión.
        pass
            
        pre_candidates.append(u)
        
    logger.info(f"Superan el pre-filtro contable: {len(pre_candidates)} empresas.")
    
    if not pre_candidates:
        logger.warning("Ninguna empresa superó el pre-filtro.")
        return
        
    pre_tickers = [u['symbol'] for u in pre_candidates]
    
    logger.info("Paso 4: Descargando datos de mercado (3y) solo para supervivientes (cutoff: {})...".format(data_cutoff))
    bulk_prices = yf_provider.get_market_data(pre_tickers, data_cutoff=data_cutoff)
    
    all_results = []
    candidates_passed_quality = []
    borderline_candidates = []
    
    logger.info("Paso 5: Evaluación Final (Market Cap)...")
    for u in pre_candidates:
        ticker = u['symbol']
        data = sec_data.get(ticker)
        market_data = bulk_prices.get(ticker, {})
        metrics = calculate_edgar_metrics(ticker, data, market_data, data_cutoff=data_cutoff)
        cand_mcap = (
            None
            if getattr(metrics, "market_cap_reconciliation_status", "") == "INSUFFICIENT_MULTI_CLASS_DATA"
            else metrics.market_cap
        )

        cand = Candidate(
            ticker=ticker,
            company_name=u['name'],
            market_cap=cand_mcap,
            cik=str(u.get('cik', '')).zfill(10),
            sic_code=str(u.get('sic', '')),
            sic_description="",
            exchange=u.get('exchange', ''),
            strategy_id=strategy_id,
            strategy_version=strategy_version,
            run_id=run_id,
            price_effective_at=metrics.price_effective_at,
            market_cap_effective_at=metrics.market_cap_effective_at
        )
        
        res = q_screener.evaluate(cand, metrics, run_id=run_id)
        all_results.append(res)
        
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
            market_data = bulk_prices.get(ticker, {})
            # Recalculate full metrics
            if data and (data.get("annual") or data.get("quarterly")):
                r.metrics = calculate_edgar_metrics(ticker, data, market_data, data_cutoff=data_cutoff)

        logger.info("Paso 6: Aplicando Selección Canónica / Filtro de Valoración...")
        passed_tickers = [r.candidate.ticker for r in candidates_passed_quality]
        val_data = {} if offline_mode else yf_provider.get_valuation_metrics(passed_tickers)
        
        if is_mid_large:
            from src.stage1.screener import select_top_candidates
            max_cands = strat_config.metadata.get("maximum_candidates") if getattr(strat_config, "metadata", None) else None
            top_50, leftover = select_top_candidates(candidates_passed_quality, max_candidates=max_cands)
            final_candidates = top_50 + leftover
        else:
            final_candidates = v_screener.score_candidates(candidates_passed_quality, val_data)
            top_50 = [c for c in final_candidates if getattr(c, 'selected_top_50', False)]
            
        # Count cohorts in Top 50
        cohort_A_cnt = sum(1 for c in top_50 if c.cohort == 'A')
        cohort_B_cnt = sum(1 for c in top_50 if c.cohort == 'B')
        total = len(top_50)
        if total > 0:
            logger.info(f"Top 50 breakdown: {cohort_A_cnt} ({cohort_A_cnt/total*100:.1f}%) Cohorte A vs {cohort_B_cnt} ({cohort_B_cnt/total*100:.1f}%) Cohorte B")
                
        logger.info("Paso 7: Enriqueciendo TOP 50 con datos brutos...")
        top_tickers = [c.candidate.ticker for c in top_50]
        
        yf_enriched_data = {} if offline_mode else yf_provider.enrich_market_data(top_tickers)
        macro_data = get_macro_data(offline_mode=offline_mode, data_cutoff=data_cutoff)
        
        enriched_candidates = []
        for res in top_50:
            t = res.candidate.ticker
            cik = res.candidate.cik
            s_data = full_sec_data.get(t)
            sub_data = edgar.get_submission_details(cik, data_cutoff=data_cutoff)
            
            if not s_data or not (s_data.get("annual") or s_data.get("quarterly")):
                enriched = build_failed_missing_full_sec_candidate(
                    res,
                    sub_data=sub_data,
                    strategy_id=strategy_id,
                    strategy_version=strategy_version,
                    data_cutoff=data_cutoff,
                )
            else:
                y_data = yf_enriched_data.get(t, {})
                enriched = enrich_candidate(
                    res, s_data, y_data, macro_data, sub_data,
                    strategy_id=strategy_id,
                    strategy_version=strategy_version,
                    data_cutoff=data_cutoff,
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

if __name__ == "__main__":
    from src.stage1.config.strategies import STRATEGIES
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-screener', action='store_true')
    parser.add_argument('--strategy', type=str, choices=list(STRATEGIES.keys()), required=True)
    parser.add_argument('--limit', type=int, default=0)
    parser.add_argument(
        '--data-cutoff', type=str, default="",
        help="ISO-8601 date (YYYY-MM-DD). Defaults to today. Set explicitly for backtests."
    )
    parser.add_argument(
        '--allow-network-acquisition', action='store_true', default=False,
        help='Allow live network acquisition (defaults to False for offline analytical runtime isolation).'
    )
    parser.add_argument(
        '--output-dir', type=str, default="outputs",
        help='Directory where Stage 1 Parquet outputs are written (defaults to outputs).'
    )
    args = parser.parse_args()
    
    if args.run_screener:
        run_screener(
            args.strategy,
            args.limit,
            data_cutoff=args.data_cutoff,
            offline_mode=not args.allow_network_acquisition,
            output_dir=args.output_dir,
        )
    else:
        parser.print_help()

