# Input Schema (Parquet)

> [!IMPORTANT]
> Este esquema corresponde a los archivos generados externamente por el Mechanical Screening en formato PARQUET, ubicados en:
> `C:\Users\angel\Desktop\merkel\investment_os\outputs\candidates_mid-large.parquet`
> `C:\Users\angel\Desktop\merkel\investment_os\outputs\candidates_small.parquet`

## Clasificación de Datos
Los datos se dividen conceptualmente en:
1. **RAW**: Datos obtenidos directamente de fuentes externas.
2. **DERIVED**: Métricas calculadas previamente por Python.
3. **SCREENING OUTPUT**: Resultados del Mechanical Screening.

## Columnas Principales
- `ticker`: Identificador (ej. MSFT)
- `company_name`: Nombre oficial
- `market_cap`: Capitalización bursátil

## Métricas Clave (DERIVED)
- `revenue_growth_yoy`, `revenue_cagr_3y`
- `roic`, `roic_wacc_spread`
- `fcf_margin`, `fcf_share_cagr_3y`
- `diluted_shares_growth_yoy`
- `average_quarterly_cash_burn`, `cash_runway_months`
- `adv_20d` (liquidez)
- `p_fcf`, `p_s`, `trailing_pe`, `forward_pe`, `peg_ratio`

## Nuevas Variables de Riesgo y WACC Oficial (DERIVED)
- `risk_free_rate`
- `equity_risk_premium`
- `country_risk_premium`
- `synthetic_default_spread`
- `interest_coverage`
- `synthetic_rating`
- `pre_tax_cost_of_debt`
- `after_tax_cost_of_debt`
- `cost_of_equity`
- `wacc`: Este es el WACC OFICIAL del pipeline. No debe ser recalculado por los agentes en FAST.

## Variables de Estado (SCREENING OUTPUT)
- `passed_quality`, `passed_valuation`
- `quality_score`, `valuation_score`
- `reasons_failed`: Lista de motivos por los que falló algún check del screening mecánico.

## Metadatos y Warnings
La arquitectura debe conservar metadatos de procedencia:
- `source`, `source_date`, `retrieval_date`, `methodology`, `warning`, `fallback_used`.
*Nota: Si existe un valor + warning (ej. ROIC desde yfinance con warning de fallback), el dato tiene menor fiabilidad y el Validator debe investigarlo, no asumirlo como resuelto.*
