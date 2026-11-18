import logging
import yfinance as yf
import pandas as pd
import warnings
from pathlib import Path
from typing import List, Dict, Any, Optional

from src.stage1.snapshot_manager import OfflineIsolationError


warnings.filterwarnings('ignore', category=RuntimeWarning)
warnings.filterwarnings('ignore', category=FutureWarning)
logging.getLogger('yfinance').setLevel(logging.CRITICAL)

logger = logging.getLogger(__name__)

BENCHMARK_INDEX = "SPY"

class YFinanceProvider:
    def __init__(self, offline_mode: bool = True):
        self.offline_mode = offline_mode

    def get_market_data(self, tickers: List[str], data_cutoff: Optional[str] = None) -> Dict[str, dict]:
        """
        Uses yfinance.download to get 3 years of daily OHLCV for a list of tickers + SPY.
        Calculates Beta, ADV20D, and latest Price in bulk.
        Slices time series to data_cutoff when provided, ensuring point-in-time compliance.
        Returns { "AAPL": {"price": 150.0, "adv20d": ..., "beta": ..., "price_effective_at": "YYYY-MM-DD", "price_source": "YFINANCE_HISTORICAL_DAILY_CLOSE"}, ... }
        """
        tickers = list(tickers)
        if "SPY" not in tickers:
            tickers.append("SPY")
            
        cutoff_date = data_cutoff[:10] if data_cutoff and len(data_cutoff) >= 10 else None
        
        # 1. Check for frozen market data snapshot first
        import os
        import pyarrow.parquet as pq
        repo_root = str(Path(__file__).resolve().parents[3])
        possible_paths = []
        if cutoff_date:
            possible_paths.extend([
                os.path.join(repo_root, "data", "market_data", f"preliminary_market_data_snapshot_{cutoff_date}.parquet"),
                os.path.join(repo_root, f"preliminary_market_data_snapshot_{cutoff_date}.parquet"),
            ])
        elif self.offline_mode:
            mkt_dir = Path(repo_root) / "data" / "market_data"
            if mkt_dir.exists():
                parquet_files = sorted(mkt_dir.glob("preliminary_market_data_snapshot_*.parquet"), key=lambda p: p.name, reverse=True)
                for pf in parquet_files:
                    possible_paths.append(str(pf))

        for p in possible_paths:
            if os.path.exists(p):
                try:
                    table = pq.read_table(p).to_pandas()
                    if cutoff_date and "data_cutoff" in table.columns and cutoff_date in table["data_cutoff"].values:
                        df_cutoff = table[table["data_cutoff"] == cutoff_date]
                    else:
                        df_cutoff = table

                    if not df_cutoff.empty:
                        logger.info(f"Loading market data from frozen snapshot: {p}")
                        results = {}
                        grouped = {
                            str(canon_ticker): grp
                            for canon_ticker, grp in df_cutoff.groupby("canonical_ticker", sort=False)
                        }

                        def _clean_num(val):
                            if val is None or pd.isna(val):
                                return None
                            return float(val)

                        def _clean_str(val):
                            if val is None or pd.isna(val):
                                return None
                            s = str(val).strip()
                            return s if s else None

                        for t in tickers:
                            t_rows = grouped.get(str(t))
                            if t_rows is not None and not t_rows.empty:
                                field_map = dict(zip(t_rows["field_id"], t_rows["value"]))
                                eff_map = dict(zip(t_rows["field_id"], t_rows["effective_at"]))
                                curr_map = (
                                    dict(zip(t_rows["field_id"], t_rows["currency"]))
                                    if "currency" in t_rows.columns
                                    else {}
                                )
                                status_map = (
                                    dict(zip(t_rows["field_id"], t_rows["status"]))
                                    if "status" in t_rows.columns
                                    else {}
                                )
                                term_status = (
                                    _clean_str(t_rows["terminal_market_status"].iloc[0])
                                    if "terminal_market_status" in t_rows.columns
                                    else _clean_str(status_map.get("current_price"))
                                )
                                results[t] = {
                                    "price": _clean_num(field_map.get("current_price")),
                                    "adv20d": _clean_num(field_map.get("adv_20d")),
                                    "beta": _clean_num(field_map.get("beta")),
                                    "price_currency": _clean_str(curr_map.get("current_price")) or "USD",
                                    "price_effective_at": _clean_str(eff_map.get("current_price")) or (cutoff_date or ""),
                                    "terminal_market_status": term_status,
                                    "price_source": "FROZEN_MARKET_DATA_SNAPSHOT",
                                }
                        if all(t in results for t in tickers if t != "SPY"):
                            return results
                except Exception as e:
                    logger.warning(f"Could not load frozen market snapshot from {p}: {e}")

        if self.offline_mode:
            raise OfflineIsolationError(
                "NETWORK_ANALYTICAL_RUNTIME_PROHIBITED: Market data snapshot missing or incomplete in offline mode (silent fallback to live yfinance is prohibited)"
            )

        logger.info(f"Downloading 3y daily market data for {len(tickers)} tickers (including SPY) from yfinance (cutoff: {cutoff_date or 'LIVE'})...")
        
        import time
        chunk_size = 200
        results = {}
        
        # We need to collect SPY across chunks or just download SPY once
        # Let's download SPY separately to ensure we always have it
        spy_data = None
        try:
            spy_df = yf.download("SPY", period="3y", interval="1d", progress=False)
            if not spy_df.empty and 'Close' in spy_df:
                spy_data = spy_df
        except Exception as e:
            logger.error(f"Error fetching SPY data: {e}")
            
        spy_returns = None
        spy_var = None
        if spy_data is not None:
            spy_close = spy_data['Close'].dropna()
            if isinstance(spy_close, pd.DataFrame):
                spy_close = spy_close.iloc[:, 0]
            if cutoff_date:
                spy_close = spy_close.loc[:cutoff_date]
            spy_weekly = spy_close.resample('W').last()
            spy_ret = spy_weekly.pct_change().dropna()
            if isinstance(spy_ret, pd.DataFrame):
                spy_ret = spy_ret.iloc[:, 0]
            try:
                spy_var = float(spy_ret.var())
                spy_returns = spy_ret
            except Exception:
                spy_returns = None
                spy_var = None
            
        for i in range(0, len(tickers), chunk_size):
            chunk = tickers[i:i+chunk_size]
            try:
                # auto_adjust=False, threads=True
                data = yf.download(" ".join(chunk), period="3y", interval="1d", group_by='ticker', progress=False)
                
                if len(chunk) == 1:
                    candidate_code = chunk[0]
                    if candidate_code == BENCHMARK_INDEX: continue
                    ticker = candidate_code
                    if not data.empty and 'Close' in data:
                        close_series = data['Close'].dropna()
                        vol_series = data['Volume'].dropna()
                        if isinstance(close_series, pd.DataFrame):
                            close_series = close_series.iloc[:, 0]
                        if isinstance(vol_series, pd.DataFrame):
                            vol_series = vol_series.iloc[:, 0]
                        if cutoff_date:
                            close_series = close_series.loc[:cutoff_date]
                            vol_series = vol_series.loc[:cutoff_date]
                        
                        if not close_series.empty:
                            close = float(close_series.iloc[-1])
                            price_date = close_series.index[-1].strftime('%Y-%m-%d')
                            adv = float((close_series.tail(20) * vol_series.tail(20)).mean()) if len(close_series) >= 20 else float((close_series * vol_series).mean())
                            
                            beta = None
                            if spy_returns is not None and spy_var is not None and spy_var > 0:
                                try:
                                    weekly = close_series.resample('W').last()
                                    returns = weekly.pct_change().dropna()
                                    if isinstance(returns, pd.DataFrame):
                                        returns = returns.iloc[:, 0]
                                    aligned = pd.concat([returns, spy_returns], axis=1).dropna()
                                    if not aligned.empty and len(aligned) > 50:
                                        cov = float(aligned.iloc[:, 0].cov(aligned.iloc[:, 1]))
                                        beta = float(cov / spy_var)
                                except Exception:
                                    beta = None
                                    
                            results[ticker] = {
                                "price": close,
                                "adv20d": adv,
                                "beta": beta,
                                "price_effective_at": price_date,
                                "price_source": "YFINANCE_HISTORICAL_DAILY_CLOSE"
                            }
                    continue
                    
                for candidate_code in chunk:
                    if candidate_code == BENCHMARK_INDEX: continue
                    ticker = candidate_code
                    if ticker in data.columns.levels[0]:
                        ticker_data = data[ticker]
                        if not ticker_data.empty and 'Close' in ticker_data:
                            close_series = ticker_data['Close'].dropna()
                            vol_series = ticker_data['Volume'].dropna()
                            if isinstance(close_series, pd.DataFrame):
                                close_series = close_series.iloc[:, 0]
                            if isinstance(vol_series, pd.DataFrame):
                                vol_series = vol_series.iloc[:, 0]
                            if cutoff_date:
                                close_series = close_series.loc[:cutoff_date]
                                vol_series = vol_series.loc[:cutoff_date]
                            
                            if not close_series.empty:
                                close = float(close_series.iloc[-1])
                                price_date = close_series.index[-1].strftime('%Y-%m-%d')
                                adv = float((close_series.tail(20) * vol_series.tail(20)).mean()) if len(close_series) >= 20 else float((close_series * vol_series).mean())
                                
                                beta = None
                                if spy_returns is not None and spy_var is not None and spy_var > 0:
                                    try:
                                        weekly = close_series.resample('W').last()
                                        returns = weekly.pct_change().dropna()
                                        if isinstance(returns, pd.DataFrame):
                                            returns = returns.iloc[:, 0]
                                        aligned = pd.concat([returns, spy_returns], axis=1).dropna()
                                        if not aligned.empty and len(aligned) > 50:
                                            cov = float(aligned.iloc[:, 0].cov(aligned.iloc[:, 1]))
                                            beta = float(cov / spy_var)
                                    except Exception:
                                        beta = None
                                        
                                results[ticker] = {
                                    "price": close,
                                    "adv20d": adv,
                                    "beta": beta,
                                    "price_effective_at": price_date,
                                    "price_source": "YFINANCE_HISTORICAL_DAILY_CLOSE"
                                }
                                
            except Exception as e:
                logger.error(f"Error fetching bulk prices chunk {i}: {e}")
            time.sleep(2)
            
                
        return results

    def get_valuation_metrics(self, tickers: List[str]) -> Dict[str, dict]:
        """
        Fetches detailed info (PEG, Fwd PE) using yf.Ticker(t).info.
        """
        if self.offline_mode:
            raise OfflineIsolationError(
                "NETWORK_ANALYTICAL_RUNTIME_PROHIBITED: Live Yahoo Finance valuation/enrichment calls are prohibited in offline mode"
            )
        import time
        logger.info(f"Fetching detailed forward valuation metrics for {len(tickers)} candidates...")
        results = {}
        
        error_count = 0
        for t in tickers:
            try:
                ticker = yf.Ticker(t)
                info = ticker.info
                results[t] = {
                    "forwardPE": info.get("forwardPE", None),
                    "pegRatio": info.get("pegRatio", None)
                }
            except Exception as e:
                error_count += 1
                results[t] = {}
            time.sleep(1.0)
            
        if error_count > 0:
            logger.warning(f"Yahoo API blocked .info for {error_count} tickers (HTTP 401 Invalid Crumb). Forward PE and PEG will be ignored for these.")
            
        return results
        
    def enrich_market_data(self, tickers: List[str]) -> Dict[str, dict]:
        if self.offline_mode:
            raise OfflineIsolationError(
                "NETWORK_ANALYTICAL_RUNTIME_PROHIBITED: Live Yahoo Finance valuation/enrichment calls are prohibited in offline mode"
            )
        import time
        from datetime import datetime
        import pandas as pd
        logger.info(f"Enriching comprehensive FAST market data for {len(tickers)} candidates...")
        results = {}
        
        for t in tickers:
            try:
                ticker = yf.Ticker(t)
                
                # 1. fast_info (Primary for market data)
                fast_info = {}
                try:
                    for k in ticker.fast_info.keys():
                        fast_info[k] = ticker.fast_info[k]
                except Exception as e:
                    logger.debug(f"Could not fetch fast_info for {t}: {e}")
                
                # 2. info (Primary for multiples and ratios)
                info = {}
                try:
                    info = ticker.info
                except Exception as e:
                    logger.debug(f"Could not fetch info for {t}: {e}")
                    
                # 3. analyst_price_targets
                targets = {}
                try:
                    targets = ticker.analyst_price_targets or {}
                except Exception:
                    pass
                    
                # 4. earnings_estimate
                earn_est = None
                try:
                    df = ticker.earnings_estimate
                    if df is not None and not df.empty:
                        earn_est = df.to_dict(orient='index')
                except Exception:
                    pass
                    
                # 5. revenue_estimate
                rev_est = None
                try:
                    df = ticker.revenue_estimate
                    if df is not None and not df.empty:
                        rev_est = df.to_dict(orient='index')
                except Exception:
                    pass
                
                res = {
                    "price_datetime": datetime.utcnow().isoformat(),
                    "fast_info": fast_info,
                    "info": info,
                    "targets": targets,
                    "earn_est": earn_est,
                    "rev_est": rev_est
                }
                
                # Beta calculation block
                hist = ticker.history(period="5y", actions=True)
                if not hist.empty:
                    res["daily_history"] = hist.to_json(orient="records", date_format="iso")
                    try:
                        spy = yf.Ticker("SPY").history(period="5y", actions=False)
                        if not spy.empty:
                            weekly_spy = spy['Close'].resample('W').last().pct_change().dropna()
                            weekly_t = hist['Close'].resample('W').last().pct_change().dropna()
                            aligned = pd.concat([weekly_spy, weekly_t], axis=1).dropna()
                            obs = len(aligned)
                            res['beta_observations'] = obs
                            if obs >= 104:
                                cov = aligned.iloc[:, 0].cov(aligned.iloc[:, 1])
                                var = aligned.iloc[:, 0].var()
                                beta_calc = float(cov / var)
                                res['beta_calculated'] = max(0.5, min(2.0, beta_calc))
                            else:
                                res['beta_calculated'] = None
                    except:
                        res['beta_calculated'] = None
                        res['beta_observations'] = None
                else:
                    res["daily_history"] = None
                    res['beta_calculated'] = None
                    res['beta_observations'] = None
                    
                results[t] = res
            except Exception as e:
                logger.error(f"Error enriching {t}: {e}")
                results[t] = {}
            time.sleep(1.5)
            
        return results
