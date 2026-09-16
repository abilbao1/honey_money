# Methodological Decision Analysis: Multi-Period History Window Stability Options

**Document ID**: `history_window_stability_options`  
**Status**: Pre-Decision Methodological Whitepaper (Zero Engine Code Changes)  
**Author**: Quantitative Architecture & Valuation Desk  
**Target Systems**: `federales` / `investment_os` (`FastScoringEngineV2`)  
**Active Baseline**: Scoring Policy $H_3$ (`2.0.0-shadow.2`)  

---

## 1. Executive Context & Problem Definition

The empirical results of Cohort 2 and Cohort 3 established two fundamental facts:
1. **Binary Component Activation Cliffs were solved by $H_3$**: Replacing discontinuous threshold gates ($N < 5 \rightarrow \text{metric}=0$) with continuous coverage discounting eliminated the 15+ point score drops affecting 60% of Cohort 2 issuers.
2. **History Window Composition Sensitivity remains active**: Adding an older historical period ($P_5$) at the exact same cutoff date ($t = \text{2026-09-08}$) altered multi-period averages (ROIC, reinvestment rate, margins) sufficiently to move cyclical or transitioning issuers (e.g. WDC moving from Rank 9 to Rank 28 in Cohort 3), causing Spearman rank correlation ($\rho = 0.8428$) to fail the pre-registered threshold ($\ge 0.8500$).

This document provides a comparative evaluation of **five mutually exclusive architectural options** to govern multi-period estimators, without modifying existing code or pre-selecting a favored design.

---

## 2. Comparative Analysis of Five Architectural Alternatives

### Alternative A: Actual-Window Estimator (Current $H_3$ Baseline)
*Description*: Calculates metrics over all available periods up to $N$ years ($N \in [3, 5]$). Applies a linear history-confidence discount factor $\kappa(N) = \frac{N}{N_{\text{max}}}$ to components with incomplete history.

* **Economic Meaning**: Represents the unweighted geometric/arithmetic performance of the business over its entire observable operating history within the 5-year boundary.
* **History Requirements**: Minimum 3 years; accepts 4 or 5 years.
* **Window-Composition Sensitivity**: **High**. Adding an atypical year 5 periods ago (e.g. trough or peak of a semiconductor cycle) carries equal weight ($1/N$) to recent performance, shifting multi-period averages substantially.
* **Responsiveness to Real Changes**: Moderate. Reflects true multi-year history, but dilutes recent structural improvements with distant historical regimes.
* **Risk of Temporal Smoothing**: Low. No exponential decay or multi-window blending; volatility is unsuppressed.
* **Risk of Stale Information**: Moderate to High. An obsolete operating regime from 5 years ago exerts $20\%$ influence on the total average.
* **Comparability Across Issuers**: Moderate. A 3-year issuer is compared against a 5-year issuer using a linear coverage penalty $\kappa(N)$, which reduces the score ceiling of younger firms.
* **Implementation Complexity**: **Minimal** (currently implemented in `2.0.0-shadow.2`).
* **Interaction with Coverage**: Direct. Metric packs report explicit `history_confidence_coverage`.

---

### Alternative B: Fixed-Length Trailing Estimator (Fixed Window $k=3$)
*Description*: Restricts multi-period estimation strictly to the most recent $k=3$ fiscal periods across all entities, regardless of whether 4 or 5 periods are available. Periods beyond $k$ are excluded from scoring formulas.

* **Economic Meaning**: Measures solely the contemporary medium-term operational performance (3-year rolling cycle).
* **History Requirements**: Exactly 3 periods required. Entities with $<3$ are ineligible; entities with $\ge 3$ discard periods $t-4$ and $t-5$.
* **Window-Composition Sensitivity**: **Zero** for entities with $\ge 3$ periods, because extending historical records from 4P to 5P has 0 impact on the 3P calculation.
* **Responsiveness to Real Changes**: **High**. Quick to reflect strategic pivots and post-restructuring unit economics.
* **Risk of Temporal Smoothing**: Zero.
* **Risk of Stale Information**: **Very Low**. Information older than 3 years is completely purged from the estimator.
* **Comparability Across Issuers**: **Very High**. All eligible issuers are judged across identical 3-year retrospective time horizons.
* **Implementation Complexity**: Low. Requires truncating input financial series to 3 periods in `FastScoringEntityInput`.
* **Interaction with Coverage**: Eliminates history coverage penalty for all issuers with $\ge 3$ periods. Reduces full-cycle moat visibility (fails to observe a full 5- to 7-year capital cycle).

---

### Alternative C: Weighted Multi-Window Estimator (Recency-Weighted Window)
*Description*: Computes metrics using decaying weights across periods $t, t-1, t-2, t-3, t-4$ (e.g. weights $w = [0.35, 0.25, 0.20, 0.12, 0.08]$ normalized to available periods).

* **Economic Meaning**: Prioritizes recent economic run-rate while retaining memory of historical capital allocation and cash flow conversion.
* **History Requirements**: Minimum 3 periods; dynamically renormalizes weights $\sum_{i=1}^N w_i = 1.0$.
* **Window-Composition Sensitivity**: **Low to Moderate**. Adding $P_5$ enters with weight $w_5 \approx 0.08$, preventing catastrophic rank shifts while acknowledging additional data.
* **Responsiveness to Real Changes**: High. Recent structural margin changes dominate the score.
* **Risk of Temporal Smoothing**: Low. Weights are decaying but deterministic; does not mask underlying variance.
* **Risk of Stale Information**: Low. Historical trough/peak years carry diminished weighting.
* **Comparability Across Issuers**: High. Renormalized weights maintain consistent relative recency across 3P, 4P, and 5P issuers.
* **Implementation Complexity**: Moderate. Requires refactoring arithmetic mean and CAGR calculations across all scoring components.
* **Interaction with Coverage**: Smooth. Transition from 4P to 5P creates marginal weight shift rather than equal-weight dilution.

---

### Alternative D: Median of Nested-Window Estimates
*Description*: Computes the metric across three nested sub-windows (3-year, 4-year, 5-year) and selects the median value. For 3-period firms, returns the 3-year value; for 4-period firms, returns the average of 3Y and 4Y.

* **Economic Meaning**: Extracts the central tendency of the firm's multi-period performance, acting as an outlier-resistant filter against single-year cycle spikes.
* **History Requirements**: Minimum 3 periods; 4 or 5 periods populate additional nested estimates.
* **Window-Composition Sensitivity**: **Very Low**. Adding $P_5$ to a 4P firm cannot move the median by more than the difference between the 4Y and 3Y estimates; extreme distant outliers are ignored.
* **Responsiveness to Real Changes**: Moderate. Protects against transient shocks but may lag genuine operational turnarounds.
* **Risk of Temporal Smoothing**: Moderate. Median selection acts as a non-linear low-pass filter.
* **Risk of Stale Information**: Moderate.
* **Comparability Across Issuers**: Moderate. Firms with 3 periods have no nested variance, while 5-period firms benefit from median outlier rejection.
* **Implementation Complexity**: Moderate to High. Requires generating multiple rolling series per metric.
* **Interaction with Coverage**: Indirect. Requires secondary rules to penalize or adjust confidence for 3-period singletons.

---

### Alternative E: Separate Score and Estimator-Confidence Reporting
*Description*: Decouples the core quality/performance score from historical length entirely. The Company Score is computed purely on the best-available common baseline (e.g. 3 years), while historical duration and durability are published as an orthogonal, non-additive `HistoryDurabilityRating` (e.g. `TIER_1_5Y_ESTABLISHED`, `TIER_2_3Y_LIMITED`).

* **Economic Meaning**: Clean separation of intrinsic operational quality (margin, return on capital, cash conversion) from evidentiary sample size. A high-quality young company receives a high Score with a Low History Confidence flag.
* **History Requirements**: Variable; score requires 3 years, while durability classification requires 5+ years.
* **Window-Composition Sensitivity**: **Zero for the Score**. Core score does not jump when history expands. Durability tier changes monotonically without perturbing ordinal score rankings.
* **Responsiveness to Real Changes**: Very High. Core score reacts cleanly to current financial performance.
* **Risk of Temporal Smoothing**: Zero.
* **Risk of Stale Information**: Zero in core score.
* **Comparability Across Issuers**: **Maximal**. Eliminates artificial score compression where high-quality 3-year firms were penalized against mediocre 5-year firms.
* **Implementation Complexity**: High. Requires updating downstream ranking schemas, portfolio filtering gates, and orchestration contracts.
* **Interaction with Coverage**: Perfect decoupling. Downstream allocators can filter by: `Score >= 70 AND Durability >= TIER_1`.

---

## 3. Comparative Evaluation Matrix

| Evaluation Dimension | Option A (Current H3) | Option B (Fixed 3Y) | Option C (Recency-Weighted) | Option D (Nested Median) | Option E (Decoupled Score & Durability) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Window-Composition Sensitivity** | High | Zero | Low | Very Low | Zero (Core Score) |
| **Rank Stability under Window Expansion** | Failed ($\rho=0.8428$) | Invariant ($\rho=1.0000$) | High ($\rho \approx 0.92-0.95$) | High ($\rho \approx 0.90-0.94$) | Invariant ($\rho=1.0000$) |
| **Full Capital Cycle Visibility** | Yes (Up to 5Y) | No (Strict 3Y) | Yes (5Y observed) | Yes (5Y observed) | Yes (Via Durability Flag) |
| **Risk of Stale Regimes** | Significant | Minimal | Minimal | Moderate | Minimal in Score |
| **Cross-Issuer Comparability** | Moderate (Penalty-biased) | High (Identical horizon) | High (Normalized weights) | Moderate | Maximal (No confounding) |
| **Downstream Pipeline Impact** | Zero (Existing) | Low (Series truncation) | Moderate (Formula edit) | Moderate (Nested loops) | High (Contract refactor) |
| **Analytical Honesty** | Moderate | High | High | Moderate | Maximal |

---

## 4. Policy Constraints & Next Steps

1. **No Selection or Implementation at This Stage**: This analysis does not select an option or modify any scoring formulas. Policy $H_3$ remains frozen under `2.0.0-shadow.2` with status `IMPLEMENTED_DIAGNOSTIC_NOT_CONFIRMED`.
2. **Pre-Requisite Gate**: No alternative may be tested in a confirmatory trial until the **Validation Seal Registry (`validation_seal_registry.jsonl`)** and its **3-stage Git ancestor commits** are established as live operational infrastructure.
3. **Future Review**: Following review by the investment committee and technical leads, a formal decision record will designate the candidate methodology for a future trial.
