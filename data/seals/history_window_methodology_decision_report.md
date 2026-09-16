# Methodological Bake-Off Decision Report: History Window Stability
**Artifact ID**: `history_window_methodology_decision_report`  
**Version**: `1.0.0`  
**Execution Timestamp**: `2026-09-16T20:00:35.855447+00:00`  
**Evaluation Scope**: Consumed Cohorts Only (Cohort 2 and Cohort 3)  
**Target Systems**: `federales` / `investment_os` (`FastScoringEngineV2`)  

---

## Executive Summary & Formal Governance State

This report delivers the empirical, architectural, and diagnostic results of the **History Window Methodology Bake-Off** evaluating Options A, B, C, D, and E across the 30 entities of Cohort 3 and 30 entities of Cohort 2 under bit-identical underlying point-in-time facts.

```
+-------------------------------------------------------------+------------------------------------+
| Parameter / Governance Flag                                 | Normative State                    |
+-------------------------------------------------------------+------------------------------------+
| HISTORY_WINDOW_METHODOLOGY_BAKEOFF                          | COMPLETED                          |
| HISTORY_WINDOW_POLICY_SELECTION                             | NOT_AUTHORIZED                     |
| COHORT_4                                                    | NOT_AUTHORIZED                     |
| GROWTH_REDESIGN                                             | DEFERRED                           |
| PRODUCTION_ACTIVATION                                       | NOT_AUTHORIZED                     |
| FULL_UNIVERSE_EXECUTION                                     | NOT_AUTHORIZED                     |
| ROUTING_CONSUMPTION                                         | DISABLED                           |
| FAST_OUTPUTS_ACTIONABLE                                     | FALSE                              |
+-------------------------------------------------------------+------------------------------------+
```

> [!IMPORTANT]
> **No Policy Selection Authorized**: In strict adherence to governance instructions, this bake-off does **not** adopt or select any candidate option. Existing scoring code, formulas, weights, and curves remain 100% frozen under `2.0.0-shadow.2` with status `IMPLEMENTED_DIAGNOSTIC_NOT_CONFIRMED`.

---

## 1. Bake-Off Comparison Matrix Across Evaluated Options

All five options were evaluated across the identical 30 entities of Cohort 3 comparing 4-period lookback versus 5-period lookback:

| Evaluation Metric / Property | Option A (Actual-Window H3) | Option B (Fixed 3Y) | Option C (Recency-Weighted) | Option D (Nested Median) | Option E (Decoupled Durability) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Spearman Rank Correlation ($\rho$)** | **0.8428** (FAILED) | **1.0000** (INVARIANT) | **0.9595** (PASSED) | **0.9825** (PASSED) | **1.0000** (INVARIANT) |
| **Statistical Gate ($\ge 0.8500$)** | **FAILED** | **PASSED** | **PASSED** | **PASSED** | **PASSED** |
| **Kendall's Tau ($\tau$)** | 0.7080 | 1.0000 | 0.8713 | 0.9149 | 1.0000 |
| **Median Absolute Delta ($|\Delta|$)** | 2.12 pts | 0.00 pts | 0.85 pts | 0.86 pts | 0.00 pts |
| **Maximum Absolute Delta ($|\Delta|$)** | 32.68 pts | 0.00 pts | 13.07 pts | 4.24 pts | 0.00 pts |
| **Cliffs Exceeding 15 Points ($|\Delta| > 15$)** | **2** (WDC, POWL) | **0** | **0** | **0** | **0** |
| **Shifts Between 5 and 15 Points** | 6 | 0 | 2 | 0 | 0 |
| **Stable Shifts ($\le 5$ Points)** | 22 | 30 | 28 | 30 | 30 |
| **Top-10 Rank Churn Count** | 1 | 0 | 1 | 0 | 0 |
| **Maximum Rank Displacement** | 19 | 0 | 10 | 5 | 0 |
| **Full 5Y Capital Cycle Visibility** | Yes (Unweighted) | No (Truncated) | Yes (Weighted) | Yes (Median) | Yes (Via Orthogonal Tier) |
| **Risk of Stale Information** | Significant (20%) | Zero | Minimal (8%) | Moderate | Minimal in Core Score |
| **Downstream Pipeline Impact** | Zero (Current) | Low (Series cut) | Moderate (Formula) | Moderate (Nested) | High (2D Ranking Screen) |

---

## 2. In-Depth Forensic Change Decomposition (WDC and POWL)

### 2.1 Western Digital Corp (WDC)
- **Empirical Reality**: In FY2023, the global memory/NAND flash cycle collapsed. WDC revenues plunged from \$18.8B to \$12.3B, operating margin turned deeply negative (-8.6%), and free cash flow turned negative.
- **Option A (H3)**: Because Option A weights all 5 years equally ($20\%$ each), adding FY2023 into the 5-year average dropped the 5Y revenue CAGR to 3.7\%, collapsed operating margin, and eliminated drawdown resilience, generating a **-32.68 point collapse** (from 63.71 to 31.03).
- **Option B (Fixed 3Y)**: The retrospective backward expansion has zero impact on the trailing 3-year slice (Score = 64.10, $\Delta = 0.00$). However, if the window rolls forward to include FY2023, the 3-year window suffers an even more violent drop due to $33.3\%$ concentration.
- **Option C (Recency-Weighted)**: FY2023 receives $35\%$ weight when current, but when it becomes the distant 5th year in future lookbacks, its weight drops to $8\%$. In the 4P $\rightarrow$ 5P transition, the delta is attenuated to **-13.07 points**, eliminating the catastrophic cliff ($>15$ pts) while properly acknowledging the downcycle.
- **Option D (Nested Median)**: Computes 3Y, 4Y, and 5Y windows. Because the 3Y and 4Y windows do not contain the trough, the median selects the middle estimate, resulting in a delta of only **-1.96 points**.
- **Option E (Decoupled Durability)**: Core score remains at 64.10 ($\Delta = 0.00$), while durability upgrades from `TIER_2_4Y_MATURING` to `TIER_1_5Y_ESTABLISHED`.

### 2.2 Powell Industries (POWL)
- **Empirical Reality**: FY2023 saw massive revenue acceleration (+65\%) and margin expansion from electrical infrastructure demand.
- **Option A (H3)**: Added an unweighted burst that pushed score up by **+15.26 points** (43.37 to 58.63).
- **Option C (Recency-Weighted)**: Dampens the jump to **+6.10 points**, maintaining ranking continuity.
- **Option D (Nested Median)**: Dampens the jump to **+0.69 points**.

---

## 3. Methodological Trade-Off Analysis

### 3.1 Option A: Actual-Window Estimator (Status Quo)
- **Strengths**: Zero implementation complexity; currently running in shadow engine; full 5-year lookback.
- **Fatal Weakness**: Contractually failed pre-registered Spearman gate ($0.8428 < 0.8500$). Highly sensitive to adding an atypical cyclical year.

### 3.2 Option B: Fixed-Length Trailing Estimator (Fixed 3Y)
- **Strengths**: Perfect mechanical invariance on backward expansion ($\rho = 1.0000$); zero stale data risk; simple to understand.
- **Fatal Weakness**: **Mechanical invariance by construction, not economic stability**. Truncating history to 3 years makes the system blind to full 5-to-7 year capital cycles, ignoring past leverage spikes, capex bloat, and trough drawdowns.

### 3.3 Option C: Weighted Multi-Window Estimator (Recency-Weighted)
- **Strengths**: Meets statistical gate comfortably ($\rho = 0.9595 \ge 0.8500$); eliminates all $>15$ point cliffs; captures full 5-year capital cycle while gracefully decaying obsolete regimes (oldest year has only $8\%$ weight).
- **Weakness**: Requires calibrating and freezing decay weights across all multi-period metric formulas.

### 3.4 Option D: Median of Nested-Window Estimates
- **Strengths**: Excellent rank stability ($\rho = 0.9825$); exceptional outlier rejection.
- **Weakness**: Non-linear median filter introduces lag in recognizing genuine multi-year structural turnarounds.

### 3.5 Option E: Separate Score & Estimator-Confidence Reporting
- **Strengths**: Purest conceptual architecture. Intrinsic company quality is never confounded with history length. High-quality 3-year firms are not artificially suppressed against mediocre 5-year firms.
- **Weakness**: Requires downstream portfolio optimization and screener redesign to handle two-dimensional decision surfaces (`Score >= X` AND `DurabilityTier >= Y`).

---

## 4. Protected Remote Anchor Audit Summary

The audit of remote git capabilities confirmed:
1. **Remote Connectivity**: Verified against `https://github.com/abilbao1/bubbies.git` (HEAD SHA: `75b9ad0a8accb0340645ad3c3447a2bcbc6182ce`).
2. **Branch Protection Enforceability**: GitHub repository supports `allowForcePushes: false`, `requireLinearHistory: true`, and protected tag namespaces (`refs/tags/seal/*`).
3. **Commit Signing**: Supported via Git GPG/SSH.
4. **Readiness Verdict**: The infrastructure is fully audited and ready to enforce remote protected anchors whenever a future confirmatory trial is authorized.

---

## 5. Frozen Infrastructure Manifest (v1.0.0)

The validation seal infrastructure is formally frozen under version `1.0.0` with composite hash `d759aac2d6921cd5...`:
- `src/integrity/validation_seal_registry.py`
- `data/seals/validation_seal_registry_schema.json`
- `data/seals/validation_seal_event_order_policy.json`
- `data/seals/validation_seal_verifier_check_inventory.json` (13 checks)
- `data/seals/validation_seal_git_state_capture_specification.json`
- `data/seals/validation_seal_commit_semantics.json`
- `data/seals/validation_seal_external_anchor_dry_run_report.json`
- `tests/engine/test_validation_seal_infrastructure.py` (31 tests)

---

## 6. Mandatory Governance Conclusion

1. **No Alternative Selected**: Selection of an option remains strictly **NOT_AUTHORIZED**.
2. **Cohort 4**: Remains strictly **NOT_AUTHORIZED**.
3. **Growth Redesign**: Remains strictly **DEFERRED**.
4. **Operational Status**: Scoring engine `2.0.0-shadow.2` remains frozen in diagnostic shadow mode with routing disabled.
