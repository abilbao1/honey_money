# FAST Company Score v2 Activation Readiness Report

**Document ID**: `FAST-ACT-READINESS-2026-09`  
**Policy Version**: `2.0.0-shadow.4`  
**Policy Hash**: `0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7`  
**Generated UTC**: `2026-09-18T13:51:57.046432+00:00`  
**Operational Activation State**: `SHADOW_ONLY`  
**Production Activation**: `NOT_AUTHORIZED`  
**Routing Consumption**: `DISABLED`  
**Investment Score Consumption**: `DISABLED`  

---

## 1. Executive Summary & Analytical Closure

Company Score v2 has formally achieved analytical validation closure (`COMPANY_SCORE_V2_ANALYTICAL_STATUS = VALIDATED_WITH_DISCLOSURE_LIMITATIONS`), confirmed across 5 empirical validation cohorts and 126 evaluated entities.

In accordance with director mandate:
- **Scoring policy is frozen**: `2.0.0-shadow.4` (Hash: `0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7`).
- **Temporal policy is frozen**: `OPTION_C_RECENCY_WEIGHTED`.
- **Growth policy is frozen**: `GROWTH_V2`.
- **Security selector is frozen**: Two-Level Common Equity Selector verified (0 warrants/units/preferreds).
- **Additional confirmatory cohorts**: `NOT_PLANNED`.

---

## 2. Dual-Threshold Production Coverage Policy

The coverage policy implements strict dual thresholds on **`activation_eligible_coverage`** (strictly `validated_coverage`, since `authorized_provisional_coverage = 0` in initial activation):

$$\text{HIGH} \ge 85\% \implies \text{CANARY\_ELIGIBLE}$$
$$70\% \le \text{LIMITED} < 85\% \implies \text{SHADOW\_REVIEW\_REQUIRED}$$
$$\text{INSUFFICIENT} < 70\% \implies \text{NON\_ACTIONABLE}$$

Reconciliation to 1.0000 is verified with absolute residual $\le 0.0001$:
$$\text{validated} + \text{provisional} + \text{rule\_based} + \text{unreliable} + \text{missing} + \text{unallocated} = 1.0000$$

Unallocated weights (e.g. 0.25 growth weight for single-step format where gross margin is not separately disclosed) are **not redistributed**, and coverage decreases accordingly.

---

## 3. Activation Simulation Results ($N=126$)

A complete offline simulation was executed using persisted shadow store payloads across the entire observed population ($N=126$):

| Metric | Count | Percentage | Operational Status |
| :--- | :---: | :---: | :--- |
| **Total Evaluated Entities** | **126** | 100.0% | Persisted records audited |
| **Coverage Tier: HIGH (\ge 85\%)** | **41** | 32.5% | Eligible for Canary Phase 1 |
| **Coverage Tier: LIMITED ($[70\%, 85\%)$)** | **35** | 27.8% | Shadow review required; no auto routing |
| **Coverage Tier: INSUFFICIENT ($< 70\%$)** | **50** | 39.7% | Non-actionable diagnostic only |
| **Critical Gate Failures** | **0** | 0.0% | Zero identity/tamper/PiT failures |
| **Canary Phase 1 Eligible** | **41** | 32.5% | Qualified common equity |
| **FAST v1 Fallback Available** | **126** | 100.0% | Complete fallback safety net |

### Breakdown by Cohort
| Cohort | Total | HIGH | LIMITED | INSUFFICIENT | Canary Eligible |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Design Cohort** | 5 | 4 | 1 | 0 | 4 |
| **Cohort 1** | 21 | 10 | 9 | 2 | 10 |
| **Cohort 2** | 30 | 14 | 12 | 4 | 14 |
| **Cohort 3** | 30 | 13 | 13 | 4 | 13 |
| **Cohort 5** | 40 | 0 | 0 | 40 | 0 |
| **Total** | **126** | **41** | **35** | **50** | **41** |

---

## 4. Warning Severity Framework

| Level | Action | Observed Count |
| :--- | :--- | :---: |
| **INFO** | Informational; logged in audit trail | 0 |
| **REVIEW** | Human review required; blocks auto routing | 52 |
| **BLOCKING** | Prevents consumption; sets non-actionable | 50 |
| **SYSTEM_CRITICAL** | Suspends canary / triggers rollback | 0 |

---

## 5. Canary Rollout & Promotion Gates

- **Phase 0 (0%)**: `SHADOW_ONLY` (Current Active State).
- **Phase 1 (5%)**: `READY_PENDING_DIRECTOR_AUTHORIZATION` (Observation window: 2 complete scheduled runs).
- **Phase 2 (25%)**: Advisory routing signals.
- **Phase 3 (50%)**: Automatic routing for HIGH coverage only.
- **Phase 4 (100%)**: Requires explicit posterior decision; never automatic.

---

## 6. Kill Switch & Consumer Isolation

- **Kill Switch Latency**: Control plane acknowledgement measured at **0.014 ms** (guarantee $< 1000$ ms met).
- **Shadow Publication Preserved**: True.
- **Consumer Isolation**:
  - `TECHNICAL_COMPARISON_CONSUMER`: `AUTHORIZED_FOR_SIMULATION_ONLY`.
  - `DEEP_RESEARCH_ROUTING`: `BLOCKED`.
  - `INVESTMENT_SCORE_ENGINE`: `BLOCKED`.
  - `FAST_DECISION_RANKING`: `BLOCKED`.
  - `PORTFOLIO_OPTIMIZER`: `BLOCKED`.

---

## 7. Next Decision Gate

The system is fully prepared to evaluate authorization for:
$$\mathbf{CANARY\_PHASE\_1 = 5\%}$$
upon explicit, signed director authorization.
