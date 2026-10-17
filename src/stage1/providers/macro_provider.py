import os
import requests
import yfinance as yf
from datetime import datetime
from src.stage1.config.settings import FRED_API_KEY, VALUATION_PARAMS

def get_risk_free_rate() -> dict:
    if FRED_API_KEY:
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
        "risk_free_rate": 0.045, # Safe fallback
        "risk_free_rate_date": datetime.utcnow().strftime("%Y-%m-%d"),
        "risk_free_rate_source": "DEFAULT_FALLBACK",
    }

def get_macro_data() -> dict:
    macro = get_risk_free_rate()
    
    # Add ERP
    macro["equity_risk_premium"] = VALUATION_PARAMS.get("equity_risk_premium", 0.0442)
    macro["erp_as_of_date"] = VALUATION_PARAMS.get("erp_as_of_date", "2026-07-01")
    macro["erp_source"] = VALUATION_PARAMS.get("erp_source", "DAMODARAN_US_IMPLIED_ERP")
    
    # Add CRP
    macro["country_risk_premium"] = 0.0
    macro["crp_method"] = "US_LISTED_MVP"
    macro["crp_status"] = "NOT_ADJUSTED_FOR_FOREIGN_EXPOSURE"
    
    return macro
