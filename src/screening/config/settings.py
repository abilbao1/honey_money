import os
from dotenv import load_dotenv
from pathlib import Path

# Secrets and local settings live in .env at the repository root.
env_path = Path(__file__).resolve().parents[3] / ".env"
load_dotenv(dotenv_path=env_path)

class Config:
    # API Keys
    SEC_USER_AGENT = os.getenv("SEC_USER_AGENT", "investment_bot@example.com")

    SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
    SEC_FACTS_URL = "https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip"

    # Data directories
    FEDERALES_ROOT = Path(__file__).resolve().parents[3]
    DATA_DIR = Path(os.getenv("FEDERALES_DATA_DIR", str(FEDERALES_ROOT / "data")))
    SEC_DIR = Path(os.getenv("SEC_EDGAR_DIR", str(DATA_DIR / "sec_edgar")))
    FACTS_ZIP_PATH = SEC_DIR / "companyfacts.zip"
    # Recomputable per-company results (safe to delete)
    CACHE_DIR = Path(os.getenv("FEDERALES_CACHE_DIR", str(DATA_DIR / "cache")))
    
    # Market Cap Categories
    CAP_MID_LARGE_THRESHOLD = 3_600_000_000   # $3.6B
    CAP_SMALL_MIN = 300_000_000               # $300M
    
    # Filter A: Mid/Large Cap Strategy (V2 Endurecida)
    MID_LARGE_MIN_REV_GROWTH = 0.15           # 15% TTM
    MID_LARGE_MIN_REV_CAGR_3Y = 0.10          # 10% CAGR 3y
    MID_LARGE_MIN_ROIC_WACC_SPREAD = 0.03     # ROIC - WACC > 3 pp
    MID_LARGE_MIN_FCF_MARGIN = 0.12           # 12%
    MID_LARGE_MAX_DILUTION = 0.02             # 2%
    MID_LARGE_MIN_FCF_SHARE_CAGR_3Y = 0.00    # > 0%
    
    # Valuation Criteria (Scoring Bounds)
    VALUATION_MAX_PEG = 3.0
    VALUATION_MAX_FWD_PE = 60.0
    VALUATION_MAX_P_FCF = 60.0
    VALUATION_MAX_PS = 15.0
    
    # Valuation Scoring Weights
    VALUATION_WEIGHT_PEG = 0.30
    VALUATION_WEIGHT_P_FCF = 0.30
    VALUATION_WEIGHT_FWD_PE = 0.25
    VALUATION_WEIGHT_PS = 0.15
    
    # Macro variables for WACC calculation
    MACRO_RISK_FREE_RATE = 0.04               # 4.0%
    MACRO_EQUITY_RISK_PREMIUM = 0.05          # 5.0%
    MACRO_DEFAULT_WACC = 0.09                 # 9% if cannot calculate
    MACRO_DEFAULT_COST_OF_DEBT = 0.05         # 5% default if interest exp is missing

    
    # Filter B: Small Cap Strategy
    SMALL_MIN_REV_GROWTH = 0.15               # 15%
    SMALL_MAX_DILUTION = 0.06                 # 6%
    SMALL_MIN_ADV = 2_000_000                 # $2M (Warning if below)
    SMALL_MIN_CASH_RUNWAY = 18.0              # 18 months if EBITDA <= 0

settings = Config()

import os

FRED_API_KEY = os.getenv('FRED_API_KEY', None)

VALUATION_PARAMS = {
    "equity_risk_premium": 0.0442,
    "erp_as_of_date": "2026-07-01",
    "erp_source": "DAMODARAN_US_IMPLIED_ERP"
}
