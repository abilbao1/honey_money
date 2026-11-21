"""Financial data of a company from companyfacts.zip: one extraction, one catalog of metrics.

- config:  config/financial_data.json (tags of each concept, extraction parameters).
- facts:   extraction of one company's facts (one value per concept and period).
- debt:    total debt of a balance sheet date.
- catalog: the metrics; the only way the filter, the score and the strategies ask for data.
- store:   per-company cache of the extraction and bulk runs in worker processes.
"""
