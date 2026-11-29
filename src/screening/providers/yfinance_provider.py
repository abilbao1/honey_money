import logging
import pandas as pd
from typing import List, Dict, Optional

from src.screening.offline import OfflineIsolationError



logger = logging.getLogger(__name__)


class YFinanceProvider:
    """Market data of the cutoff, from the snapshot written by `federales fetch market`."""

    def get_market_data(self, tickers: List[str], data_cutoff: Optional[str] = None) -> Dict[str, dict]:
        """
        Price, ADV20D and beta per ticker from
        data/market_data/preliminary_market_data_snapshot_<cutoff>.parquet.
        Returns { "AAPL": {"price": 150.0, "adv20d": ..., "beta": ..., "price_effective_at": "YYYY-MM-DD", "price_source": "FROZEN_MARKET_DATA_SNAPSHOT"}, ... }
        """
        import os
        import pyarrow.parquet as pq
        from src.screening.config.settings import settings

        tickers = list(tickers)
        if "SPY" not in tickers:
            tickers.append("SPY")
        if not data_cutoff or len(data_cutoff) < 10:
            raise ValueError("A data cutoff (YYYY-MM-DD) is required to read market data.")
        cutoff_date = data_cutoff[:10]
        possible_paths = [str(settings.DATA_DIR / "market_data" / f"preliminary_market_data_snapshot_{cutoff_date}.parquet")]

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
                                classes = t_rows[t_rows["field_id"] == "class_price"]
                                results[t] = {
                                    "class_prices": {str(r.share_class): float(r.value) for r in classes.itertuples()
                                                     if r.value is not None and not pd.isna(r.value)},
                                    "price": _clean_num(field_map.get("current_price")),
                                    "adv20d": _clean_num(field_map.get("adv_20d")),
                                    "beta": _clean_num(field_map.get("beta")),
                                    "price_currency": _clean_str(curr_map.get("current_price")) or "USD",
                                    "price_effective_at": _clean_str(eff_map.get("current_price")) or (cutoff_date or ""),
                                    "terminal_market_status": term_status,
                                    "price_source": "FROZEN_MARKET_DATA_SNAPSHOT",
                                }
                        missing = sorted(t for t in tickers if t != "SPY" and t not in results)
                        if missing:
                            # Securities without a price (e.g. newly listed) are screened as unpriced, not fatal.
                            logger.warning(f"No market data for {len(missing)} tickers: {', '.join(missing[:20])}")
                        return results
                except Exception as e:
                    logger.warning(f"Could not load frozen market snapshot from {p}: {e}")

        raise OfflineIsolationError(
            f"Market data snapshot for {cutoff_date} missing or unreadable; run `federales fetch market --cutoff {cutoff_date}`."
        )
