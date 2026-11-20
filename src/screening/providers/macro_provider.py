# -*- coding: utf-8 -*-
"""Macro and risk-free rate provider for Stage 1 runtime (WP-H3B).

Provides:
- get_risk_free_rate: returns deterministic risk-free rate in offline mode (default)
  or queries FRED/yfinance if offline_mode=False.
- get_macro_data: returns complete macro parameters (Rf, ERP, CRP) anchored to data_cutoff.
"""

import os
from typing import Optional
from datetime import datetime
from src.screening.config.settings import FRED_API_KEY, VALUATION_PARAMS


def get_risk_free_rate(offline_mode: bool = True, data_cutoff: Optional[str] = None) -> dict:
    cutoff_date = data_cutoff[:10] if data_cutoff and len(data_cutoff) >= 10 else VALUATION_PARAMS.get("erp_as_of_date", "2026-07-01")

    if offline_mode:
        return {
            "risk_free_rate": VALUATION_PARAMS.get("risk_free_rate", 0.045),
            "risk_free_rate_date": cutoff_date,
            "risk_free_rate_source": "FROZEN_MACRO_POLICY_SNAPSHOT",
        }

    if FRED_API_KEY:
        import requests
        url = "https://api.stlouisfed.org/fred/series/observations"
        params = {
            "series_id": "DGS10",
            "api_key": FRED_API_KEY,
            "file_type": "json",
            "sort_order": "desc",
            "limit": 10,
        }
        try:
            resp = requests.get(url, params=params, timeout=20)
            if resp.status_code == 200:
                observations = resp.json().get("observations", [])
                valid = next((obs for obs in observations if obs.get("value") != "."), None)
                if valid:
                    return {
                        "risk_free_rate": float(valid["value"]) / 100.0,
                        "risk_free_rate_date": valid["date"],
                        "risk_free_rate_source": "FRED_DGS10",
                    }
        except Exception:
            pass

    # Fallback to yfinance ^TNX
    try:
        import yfinance as yf
        tnx = yf.Ticker("^TNX")
        hist = tnx.history(period="5d")
        if not hist.empty:
            last_close = hist['Close'].iloc[-1]
            last_date = hist.index[-1].strftime("%Y-%m-%d")
            return {
                "risk_free_rate": float(last_close) / 100.0,
                "risk_free_rate_date": last_date,
                "risk_free_rate_source": "YFINANCE_TNX",
            }
    except Exception:
        pass

    return {
        "risk_free_rate": VALUATION_PARAMS.get("risk_free_rate", 0.045),
        "risk_free_rate_date": cutoff_date,
        "risk_free_rate_source": "DEFAULT_FALLBACK",
    }


def get_macro_data(offline_mode: bool = True, data_cutoff: Optional[str] = None) -> dict:
    macro = get_risk_free_rate(offline_mode=offline_mode, data_cutoff=data_cutoff)

    # Add ERP
    macro["equity_risk_premium"] = VALUATION_PARAMS.get("equity_risk_premium", 0.0442)
    macro["erp_as_of_date"] = VALUATION_PARAMS.get("erp_as_of_date", "2026-07-01")
    macro["erp_source"] = VALUATION_PARAMS.get("erp_source", "DAMODARAN_US_IMPLIED_ERP")

    # Add CRP
    macro["country_risk_premium"] = 0.0
    macro["crp_method"] = "US_LISTED_MVP"
    macro["crp_status"] = "NOT_ADJUSTED_FOR_FOREIGN_EXPOSURE"

    return macro
