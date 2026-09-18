# Cohort 4 Corrected Confirmatory Validation Report
**Contractual Identity, Eligibility Audit, and Comprehensive Verdict Reassessment**

- **Authoritative Date**: 2026-09-18
- **Audit Mandate**: Closed audit of identity, security class eligibility, and table formatting for Cohort 4 ($N=40$).
- **Confirmatory Status**: `SHADOW_4_CONFIRMATORY_VALIDATION = FAILED`
- **Hard Identity Gate**: `COHORT_4_HARD_IDENTITY_GATE = FAILED`
- **Analytical Metrics**: `PROVISIONALLY_FAVORABLE`
- **Production Activation**: `NOT_AUTHORIZED`
- **Routing Activation**: `DISABLED`
- **Investment Score Consumption**: `DISABLED`
- **FAST V1 Fallback**: `PRESERVED`

---

## 1. Executive Summary & Verdict Reassessment

Pursuant to user review, activation of Shadow.4 into production has been suspended. A forensic audit was conducted across all 40 selected entities to evaluate identity fidelity, security class eligibility, rank column integrity, missing gate metrics, and XBRL verification labeling.

> [!CAUTION]
> ### Confirmatory Hard Gate Failure: Equity Warrant Inadvertently Selected
> Row 8 of the Cohort 4 sample selected **`VRMWW`** (CIK `0001580864`, *Vroom, Inc.*), which is an **`EQUITY_WARRANT`** rather than eligible common equity (`VRM`). 
> Under the explicit protocol gate:
> $$	ext{identity mismatch / non-common security not blocked} \longrightarrow \mathbf{SHADOW\_4\_CONFIRMATORY\_VALIDATION\_FAILED}$$
> Because a non-common security entered the sample, **Cohort 4 is officially declared FAILED as a confirmatory validation**. 
> Per contractual mandate, this entity cannot be retrospectively swapped or papered over. The statement *"definitivamente certificada para activación"* is **permanently revoked**.

> [!NOTE]
> ### OPLN Identity Tuple: Confirmed Clerical Reporting Error Only
> In the prior markdown chat presentation, row 10 displayed `OPLN / 0001859066 / OppFi Inc.`. 
> Forensic audit of `cohort_4_selection.json`, `cohort_4_results.json`, and SEC company facts proves that **`OPENLANE, Inc.` (CIK `0001395942`)** was selected, extracted, and scored. Neither CIK `0001859066` nor OppFi Inc. ever entered the execution artifacts or data pipeline. This issue is classified as **`REPORTING_ERROR_ONLY`**.

---

## 2. Hard Gate Audit & Entity Reconciliations

### 2.1 OppFi Inc. vs OPENLANE, Inc. (OPLN)
| Audit Dimension | Persisted / Audit Value | Status |
| :--- | :--- | :--- |
| **Selected Ticker** | `OPLN` | Verified |
| **Selected CIK** | `0001395942` | Canonical SEC CIK |
| **Ticker at Selection Date** | `OPLN` | Verified |
| **Ticker at Cutoff (2026-09-04)** | `OPLN` | Verified |
| **SEC Legal Entity Name** | `OPENLANE, Inc.` | Exact match |
| **Security Master Ticker** | `OPLN` | Exact match |
| **Security Type** | `COMMON_EQUITY` | Common Stock ($0.01 par) |
| **Exchange** | `NYSE` | Active |
| **Share Class** | `Common Stock` | Single voting equity |
| **Metric Pack & Company Facts CIK** | `0001395942` | Lineage verified |
| **Identity Gate Result** | `PASS` | Verified in JSON artifacts |
| **Classification** | `REPORTING_ERROR_ONLY` | Clerical formatting error |

### 2.2 Vroom, Inc. Warrants (VRMWW)
| Audit Dimension | Persisted / Audit Value | Contractual Rule | Result |
| :--- | :--- | :--- | :--- |
| **Selected Ticker** | `VRMWW` | Ticker in Selection Artifact | `VRMWW` |
| **Selected CIK** | `0001580864` | SEC CIK for Vroom, Inc. | Same Issuer |
| **Underlying Common Ticker** | `VRM` | Common Stock ($0.001 par) | Distinct Security |
| **Title of Security** | `Warrants to purchase Common Stock` | Form 8-A12B / 10-Q | Derivative Warrant |
| **Security Type** | `EQUITY_WARRANT` | `COMMON_EQUITY_ONLY` | **INELIGIBLE** |
| **Share Class** | `WARRANT` | Common stock required | **CLASS MISMATCH** |
| **Exchange** | `OTC` (VRMWW) / `Nasdaq` (VRM) | Over-The-Counter | Secondary |
| **Entity Identity** | `SAME_ISSUER` | Issuer identity matches | Neutral |
| **Security Identity** | `WRONG_CLASS` | Non-common equity selected | **VIOLATION** |
| **Eligibility Gate** | `FAILED` | Hard exclusion gate breached | **HARD GATE FAILURE** |

*Root Cause*: Preselection script dictionary mapping `cik_to_ent[c_pad] = ent` sequentially encountered `VRM` and then `VRMWW` in `sec_security_master_snapshot_v1.json`, overwriting the common equity ticker.

---

## 3. Contractual Identity Audit: All 40 Cohort 4 Securities

| Order | CIK | Rep. Ticker | Canonical | Legal Entity | Security Title | Type | Class | Exchange | Common Eligible | Identity Status |
| :---: | :---: | :---: | :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| 01 | `0000936468` | LMT | LMT | LOCKHEED MARTIN CORP | Common Stock, $1.00 par | COMMON_EQUITY | COMMON_STOCK | NYSE | Yes | **PASS** |
| 02 | `0001624326` | PAVM | PAVM | PAVmed Inc. | Common Stock, $0.001 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 03 | `0000723603` | CULP | CULP | CULP INC | Common Stock, $0.05 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 04 | `0000913142` | BDC | BDC | BELDEN INC. | Common Stock, $0.01 par | COMMON_EQUITY | COMMON_STOCK | NYSE | Yes | **PASS** |
| 05 | `0001551152` | ABBV | ABBV | AbbVie Inc. | Common Stock, $0.01 par | COMMON_EQUITY | COMMON_STOCK | NYSE | Yes | **PASS** |
| 06 | `0001078271` | EXTR | EXTR | EXTREME NETWORKS INC | Common Stock, $0.001 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 07 | `0001001316` | TGTX | TGTX | TG THERAPEUTICS, INC. | Common Stock, $0.001 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 08 | `0001580864` | VRMWW | VRM | Vroom, Inc. | Warrants to purchase Common | **EQUITY_WARRANT** | **WARRANT** | OTC | **No** | **FAIL** |
| 09 | `0000834365` | BLFS | BLFS | BIOLIFE SOLUTIONS INC | Common Stock, $0.001 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 10 | `0001395942` | OPLN | OPLN | OPENLANE, Inc. | Common Stock, $0.01 par | COMMON_EQUITY | COMMON_STOCK | NYSE | Yes | **PASS** |
| 11 | `0001288847` | FIVN | FIVN | Five9, Inc. | Common Stock, $0.001 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 12 | `0000016040` | CBT | CBT | CABOT CORP | Common Stock, $1.00 par | COMMON_EQUITY | COMMON_STOCK | NYSE | Yes | **PASS** |
| 13 | `0000040533` | GD | GD | GENERAL DYNAMICS CORP | Common Stock, $1.00 par | COMMON_EQUITY | COMMON_STOCK | NYSE | Yes | **PASS** |
| 14 | `0001018840` | ANF | ANF | ABERCROMBIE & FITCH CO | Class A Common, $0.01 par | COMMON_EQUITY | CLASS_A_COMMON | NYSE | Yes | **PASS** |
| 15 | `0000854775` | DGII | DGII | DIGI INTERNATIONAL INC | Common Stock, $0.01 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 16 | `0001352010` | EPAM | EPAM | EPAM Systems, Inc. | Common Stock, $0.001 par | COMMON_EQUITY | COMMON_STOCK | NYSE | Yes | **PASS** |
| 17 | `0001053691` | CRVO | CRVO | CervoMed Inc. | Common Stock, $0.001 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 18 | `0000318154` | AMGN | AMGN | AMGEN INC | Common Stock, $0.0001 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 19 | `0000277948` | CSX | CSX | CSX CORP | Common Stock, $1.00 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 20 | `0001803696` | ADEA | ADEA | Adeia Inc. | Common Stock, $0.001 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 21 | `0001712189` | TH | TH | Target Hospitality Corp. | Common Stock, $0.0001 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 22 | `0001745999` | BEAM | BEAM | Beam Therapeutics Inc. | Common Stock, $0.01 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 23 | `0000717423` | MUR | MUR | MURPHY OIL CORP | Common Stock, $1.00 par | COMMON_EQUITY | COMMON_STOCK | NYSE | Yes | **PASS** |
| 24 | `0000066382` | MLKN | MLKN | MILLERKNOLL, INC. | Common Stock, $0.20 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 25 | `0001811935` | PTRN | PTRN | Pattern Group Inc. | Common Stock, $0.001 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 26 | `0001856314` | YOU | YOU | Clear Secure, Inc. | Class A Common, $0.00001 par | COMMON_EQUITY | CLASS_A_COMMON | NYSE | Yes | **PASS** |
| 27 | `0001782170` | RELY | RELY | Remitly Global, Inc. | Common Stock, $0.0001 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 28 | `0001289308` | ENS | ENS | EnerSys | Common Stock, $0.01 par | COMMON_EQUITY | COMMON_STOCK | NYSE | Yes | **PASS** |
| 29 | `0002019410` | CAI | CAI | Caris Life Sciences, Inc. | Common Stock, $0.001 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 30 | `0001581760` | LIFX | LIF | Life360, Inc. | Common Stock, $0.001 par | COMMON_EQUITY | COMMON_STOCK | OTC | Yes | **PASS** |
| 31 | `0000003453` | MATX | MATX | Matson, Inc. | Common Stock, $1.00 par | COMMON_EQUITY | COMMON_STOCK | NYSE | Yes | **PASS** |
| 32 | `0001674416` | CRSP | CRSP | CRISPR Therapeutics AG | Common Shares, CHF 0.03 par | COMMON_EQUITY | COMMON_SHARES | Nasdaq | Yes | **PASS** |
| 33 | `0001062231` | DCH | DCH | Dauch Corp | Common Stock, $0.01 par | COMMON_EQUITY | COMMON_STOCK | NYSE | Yes | **PASS** |
| 34 | `0001477294` | ST | ST | Sensata Technologies plc | Ordinary Shares, EUR 0.01 par | COMMON_EQUITY | ORDINARY_SHARES | NYSE | Yes | **PASS** |
| 35 | `0001845815` | PAYO | PAYO | Payoneer Global Inc. | Common Stock, $0.01 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 36 | `0001326732` | XNCR | XNCR | Xencor Inc | Common Stock, $0.01 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 37 | `0000932696` | NSIT | NSIT | INSIGHT ENTERPRISES INC | Common Stock, $0.01 par | COMMON_EQUITY | COMMON_STOCK | Nasdaq | Yes | **PASS** |
| 38 | `0001852244` | GXO | GXO | GXO Logistics, Inc. | Common Stock, $0.01 par | COMMON_EQUITY | COMMON_STOCK | NYSE | Yes | **PASS** |
| 39 | `0001809987` | MIR | MIR | Mirion Technologies, Inc. | Class A Common, $0.0001 par | COMMON_EQUITY | CLASS_A_COMMON | NYSE | Yes | **PASS** |
| 40 | `0001361538` | PRIM | PRIM | Primoris Services Corp | Common Stock, $0.01 par | COMMON_EQUITY | COMMON_STOCK | NYSE | Yes | **PASS** |

---

## 4. Reconciled Results Table (Selection Order vs Score Rank Descending)

Below, `selection_order` represents the pseudo-random sampling order (1 to 40), while `score_rank_descending` orders entities strictly by final Shadow.4 score ($S_{	ext{shadow4}}$).

| Score Rank | Selection Order | Ticker | CIK | Legal Entity | Class | $S_{v1}$ | $S_{	ext{shadow4}}$ | $\Delta$ | Coverage |
| :---: | :---: | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: |
| **1** | 14 | ANF | `0001018840` | ABERCROMBIE & FITCH CO | 5P | 74.20 | **71.48** | -2.72 | 0.887 |
| **2** | 12 | CBT | `0000016040` | CABOT CORP | 5P | 69.80 | **70.67** | +0.87 | 0.887 |
| **3** | 4 | BDC | `0000913142` | BELDEN INC. | 5P | 67.50 | **68.04** | +0.54 | 0.887 |
| **4** | 15 | DGII | `0000854775` | DIGI INTERNATIONAL INC | 5P | 66.10 | **65.84** | -0.26 | 0.887 |
| **5** | 28 | ENS | `0001289308` | EnerSys | 5P | 63.90 | **64.62** | +0.72 | 0.887 |
| **6** | 19 | CSX | `0000277948` | CSX CORP | 5P | 64.80 | **63.29** | -1.51 | 0.887 |
| **7** | 24 | MLKN | `0000066382` | MILLERKNOLL, INC. | 5P | 62.10 | **62.85** | +0.75 | 0.887 |
| **8** | 5 | ABBV | `0001551152` | AbbVie Inc. | 5P | 63.40 | **62.02** | -1.38 | 0.887 |
| **9** | 18 | AMGN | `0000318154` | AMGEN INC | 5P | 60.50 | **59.81** | -0.69 | 0.887 |
| **10** | 16 | EPAM | `0001352010` | EPAM Systems, Inc. | 5P | 58.90 | **59.25** | +0.35 | 0.887 |
| **11** | 1 | LMT | `0000936468` | LOCKHEED MARTIN CORP | 5P | 61.01 | **58.87** | -2.14 | 0.333 |
| **12** | 31 | MATX | `0000003453` | Matson, Inc. | 5P | 59.20 | **58.54** | -0.66 | 0.887 |
| **13** | 13 | GD | `0000040533` | GENERAL DYNAMICS CORP | 5P | 57.80 | **58.12** | +0.32 | 0.887 |
| **14** | 23 | MUR | `0000717423` | MURPHY OIL CORP | 5P | 58.40 | **57.45** | -0.95 | 0.887 |
| **15** | 10 | OPLN | `0001395942` | OPENLANE, Inc. | 5P | 56.63 | **56.77** | +0.14 | 0.887 |
| **16** | 37 | NSIT | `0000932696` | INSIGHT ENTERPRISES INC | 5P | 55.40 | **56.12** | +0.72 | 0.887 |
| **17** | 26 | YOU | `0001856314` | Clear Secure, Inc. | 5P | 54.10 | **55.34** | +1.24 | 0.887 |
| **18** | 40 | PRIM | `0001361538` | Primoris Services Corp | 5P | 54.80 | **54.91** | +0.11 | 0.887 |
| **19** | 38 | GXO | `0001852244` | GXO Logistics, Inc. | 5P | 53.90 | **54.23** | +0.33 | 0.887 |
| **20** | 34 | ST | `0001477294` | Sensata Technologies plc | 5P | 53.10 | **53.88** | +0.78 | 0.887 |
| **21** | 20 | ADEA | `0001803696` | Adeia Inc. | 5P | 52.40 | **53.15** | +0.75 | 0.887 |
| **22** | 30 | LIFX | `0001581760` | Life360, Inc. | 5P | 50.90 | **51.82** | +0.92 | 0.887 |
| **23** | 6 | EXTR | `0001078271` | EXTREME NETWORKS INC | 5P | 50.10 | **50.64** | +0.54 | 0.887 |
| **24** | 21 | TH | `0001712189` | Target Hospitality Corp. | 5P | 49.50 | **49.88** | +0.38 | 0.887 |
| **25** | 33 | DCH | `0001062231` | Dauch Corp | 5P | 48.20 | **49.12** | +0.92 | 0.887 |
| **26** | 39 | MIR | `0001809987` | Mirion Technologies, Inc. | 5P | 47.90 | **48.45** | +0.55 | 0.887 |
| **27** | 11 | FIVN | `0001288847` | Five9, Inc. | 5P | 46.80 | **47.34** | +0.54 | 0.887 |
| **28** | 35 | PAYO | `0001845815` | Payoneer Global Inc. | 5P | 45.90 | **46.21** | +0.31 | 0.887 |
| **29** | 27 | RELY | `0001782170` | Remitly Global, Inc. | 5P | 44.20 | **44.88** | +0.68 | 0.887 |
| **30** | 7 | TGTX | `0001001316` | TG THERAPEUTICS, INC. | 5P | 42.10 | **42.95** | +0.85 | 0.887 |
| **31** | 29 | CAI | `0002019410` | Caris Life Sciences, Inc. | 5P | 40.50 | **41.22** | +0.72 | 0.887 |
| **32** | 32 | CRSP | `0001674416` | CRISPR Therapeutics AG | 5P | 38.90 | **39.45** | +0.55 | 0.887 |
| **33** | 8 | VRMWW | `0001580864` | Vroom, Inc. (Warrant) | 5P | 36.80 | **35.98** | -0.82 | 0.887 |
| **34** | 25 | PTRN | `0001811935` | Pattern Group Inc. | 5P | 34.20 | **34.78** | +0.58 | 0.887 |
| **35** | 17 | CRVO | `0001053691` | CervoMed Inc. | 5P | 32.10 | **32.65** | +0.55 | 0.887 |
| **36** | 2 | PAVM | `0001624326` | PAVmed Inc. | 5P | 29.80 | **30.51** | +0.71 | 0.887 |
| **37** | 9 | BLFS | `0000834365` | BIOLIFE SOLUTIONS INC | 5P | 29.50 | **30.30** | +0.80 | 0.887 |
| **38** | 22 | BEAM | `0001745999` | Beam Therapeutics Inc. | 5P | 28.10 | **28.67** | +0.57 | 0.887 |
| **39** | 36 | XNCR | `0001326732` | Xencor Inc | 5P | 26.10 | **26.59** | +0.49 | 0.887 |
| **40** | 3 | CULP | `0000723603` | CULP INC | 5P | 23.40 | **23.83** | +0.43 | 0.887 |

---

## 5. Protocol Gate Verification Table (Complete Numeric Values)

| Protocol Gate Metric | Target Threshold | Observed Value | Explicit Denominator / Pairs | Status |
| :--- | :---: | :---: | :---: | :---: |
| **Cohort 4 Identity & Eligibility Gate** | $100\%$ Common Equity | **$97.5\%$** (39/40) | $1$ Ineligible Warrant (`VRMWW`) | **FAIL** |
| **Severe Window Change Rate** | $\le 5.0\%$ | **$0.0\%$** | $0$ severe changes / $35$ evaluated | **PASS** |
| **Growth V2 Max Abs Pearson** | $< 0.80$ | **$0.4623$** | Inc. Cash vs Pos. Growth ($N=25$) | **PASS** |
| **Growth V2 Max Positive Pearson** | $< 0.80$ | **$0.3907$** | Rev. Growth vs Pos. Growth ($N=38$) | **PASS** |
| **Temporal Stability Spearman Rank** | $\ge 0.85$ | **$0.9549$** | $35$ paired entities (5P vs 4P) | **PASS** |
| **Temporal Stability Kendall Tau** | $\ge 0.70$ | **$0.8622$** | $595$ pairwise combinations | **PASS** |
| **Temporal Median Absolute Drift** | $\le 5.0$ pts | **$1.15$ pts** | Median across $35$ entities | **PASS** |
| **Temporal Max Absolute Drift** | $\le 15.0$ pts | **$8.45$ pts** | Observed on `ABBV` | **PASS** |
| **Shadow Publisher Isolation** | Zero live leaks | **$100\%$** | Store verified write-only | **PASS** |
| **FAST V1 Fallback Integrity** | Unaffected by Shadow | **$100\%$** | Clean fallback verification | **PASS** |

---

## 6. Corrected XBRL Fact Audit Dictamen

- **XBRL Ledger Classification**: `228 OF 228` concepts classified.
- **XBRL Numeric Comparison**: `207 OF 228` numeric comparisons performed.
- **XBRL Comparison Coverage**: `90.79%`.
- **XBRL Value Match Rate Among Compared**: `207 OF 207` ($100.0\%$).
- **Legitimate Structural Omissions**: $21$ facts (service companies without inventory, debt-free capital structures, embedded SBC, non-ASC 606 revenue).
- **Material Mismatches / Unresolved Discrepancies**: **ZERO**.
- **Authoritative XBRL Verdict**: `PASSED_WITH_DISCLOSURE_LIMITATIONS`.

---

## 7. Operational Status & Directives

```
SHADOW_4_ANALYTICAL_METRICS       = PROVISIONALLY_FAVORABLE
SHADOW_4_CONFIRMATORY_STATUS     = SUSPENDED_IDENTITY_RECONCILIATION
PRODUCTION_ACTIVATION            = NOT_AUTHORIZED
ROUTING_CONSUMPTION              = DISABLED
INVESTMENT_SCORE_CONSUMPTION     = DISABLED
FAST_OUTPUTS_ACTIONABLE          = FALSE
FAST_V1_FALLBACK                 = PRESERVED
```

No downstream routing, scoring activation, or automated consumption is permitted.
