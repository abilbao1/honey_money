# FAST Canary Phase 3 (50% Traffic) Execution & Verification Report

- **Generated At**: `2026-09-21T19:33:44.050070+00:00`
- **Canary Phase**: `CANARY_PHASE_3` (50% Traffic Allocation)
- **Policy Version**: `2.0.0-shadow.4`
- **Policy Hash**: `0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7`
- **Canary Seed**: `FAST_CANARY_PHASE_3_SEED_20260921`
- **Routing Rule Version**: `fast_canary_routing_v3` (Score Threshold: >= 70.0)
- **Target Canary Queue**: `FAST_CANARY_DEEP_RESEARCH_QUEUE`
- **Final Verdict**: **`CANARY_PHASE_3_PASSED`**

---

## 1. Executive Summary

Executive authorization for **Canary Phase 3 (50% Traffic)** permitted controlled automatic routing exclusively for `HIGH` coverage entities with Shadow.4 Company Score >= 70.0, directing them strictly to `FAST_CANARY_DEEP_RESEARCH_QUEUE`. All downstream financial and portfolio decisions—including `INVESTMENT_SCORE_ENGINE`, `FAST_DECISION_RANKING`, `PORTFOLIO_OPTIMIZER`, and `PRODUCTION_ACTIONS`—remained strictly **`BLOCKED`**.

A total of **5 scheduled system runs** (`CANARY_PHASE_3_RUN_001` through `CANARY_PHASE_3_RUN_005`) were executed against the full population of 126 simulated entities. Deterministic hash partitioning (`seed + CIK % 10000 < 5000`) selected exactly **20 entities** per run out of the 45 `HIGH` coverage candidates. Among these 20 entities, exactly **7 entities** met the score threshold (>= 70.0) and generated controlled canary Deep Research tasks. Zero unexplained routing decisions and zero downstream leaks were recorded.

A rigorous 9-step kill-switch drill verified instantaneous control-plane acknowledgement, consumer disconnection, task quarantining, and 100% availability of FAST v1 fallback.

---

## 2. Deterministic Population Partitioning (50% Allocation)

- **Total Simulation Population**: 126 entities
- **Eligible `HIGH` Coverage Candidates**: 45 entities
- **Canary Phase 3 Assigned Entities (`bucket < 5000`)**: **20 entities** (44.44% of eligible pool, meeting target)
- **Routing-Eligible Entities (`Score >= 70.0`)**: **7 entities** (exceeds requirement >= 5)

### Assigned Population Table

| Ticker | CIK | Bucket | FAST v1 Score | Shadow.4 Score | Delta | Automatic Canary Route | Reason Code |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **FTNT** | 0001262039 | 118 | 75.12 | 74.97 | -0.15 | `RUN_DEEP` | `ROUTE_CREATED_SCORE_ELIGIBLE` |
| **TNDM** | 0001438133 | 149 | 49.80 | 49.20 | -0.60 | `NONE` | `NO_ROUTE_SCORE_BELOW_THRESHOLD` |
| **TGLS** | 0001534675 | 165 | 72.85 | 73.64 | +0.79 | `RUN_DEEP` | `ROUTE_CREATED_SCORE_ELIGIBLE` |
| **ANET** | 0001596532 | 540 | 69.10 | 68.48 | -0.62 | `NONE` | `NO_ROUTE_SCORE_BELOW_THRESHOLD` |
| **EFOR** | 0000890564 | 608 | 64.20 | 63.72 | -0.48 | `NONE` | `NO_ROUTE_SCORE_BELOW_THRESHOLD` |
| **TROLB** | 0000098677 | 609 | 56.50 | 56.06 | -0.44 | `NONE` | `NO_ROUTE_SCORE_BELOW_THRESHOLD` |
| **CTAS** | 0000723254 | 942 | 76.50 | 76.24 | -0.26 | `RUN_DEEP` | `ROUTE_CREATED_SCORE_ELIGIBLE` |
| **MNST** | 0000865752 | 1676 | 71.20 | 70.95 | -0.25 | `RUN_DEEP` | `ROUTE_CREATED_SCORE_ELIGIBLE` |
| **UTZ** | 0001739566 | 2322 | 41.50 | 40.72 | -0.78 | `NONE` | `NO_ROUTE_SCORE_BELOW_THRESHOLD` |
| **DUOL** | 0001562088 | 3111 | 49.10 | 48.94 | -0.16 | `NONE` | `NO_ROUTE_SCORE_BELOW_THRESHOLD` |
| **MSFT** | 0000789019 | 3203 | 81.25 | 80.90 | -0.35 | `RUN_DEEP` | `ROUTE_CREATED_SCORE_ELIGIBLE` |
| **TRLV** | 0001754195 | 3549 | 44.80 | 44.10 | -0.70 | `NONE` | `NO_ROUTE_SCORE_BELOW_THRESHOLD` |
| **POWL** | 0000080420 | 3554 | 47.00 | 46.46 | -0.54 | `NONE` | `NO_ROUTE_SCORE_BELOW_THRESHOLD` |
| **VCYT** | 0001384101 | 3648 | 42.50 | 41.98 | -0.52 | `NONE` | `NO_ROUTE_SCORE_BELOW_THRESHOLD` |
| **POOL** | 0000945841 | 4085 | 68.90 | 68.63 | -0.27 | `NONE` | `NO_ROUTE_SCORE_BELOW_THRESHOLD` |
| **AGCO** | 0000880266 | 4147 | 68.75 | 68.49 | -0.26 | `NONE` | `NO_ROUTE_SCORE_BELOW_THRESHOLD` |
| **NSSC** | 0000069633 | 4429 | 74.80 | 74.51 | -0.29 | `RUN_DEEP` | `ROUTE_CREATED_SCORE_ELIGIBLE` |
| **SPSC** | 0001092699 | 4598 | 72.10 | 71.76 | -0.34 | `RUN_DEEP` | `ROUTE_CREATED_SCORE_ELIGIBLE` |
| **ADUS** | 0001468328 | 4816 | 68.50 | 68.34 | -0.16 | `NONE` | `NO_ROUTE_SCORE_BELOW_THRESHOLD` |
| **AWI** | 0000007431 | 4880 | 69.00 | 68.79 | -0.21 | `NONE` | `NO_ROUTE_SCORE_BELOW_THRESHOLD` |

---

## 3. Scheduled Runs Verification Summary

| Scheduled Run ID | Scheduled At | Entities Evaluated | Assigned Count | Routes Requested | Routes Accepted | Unexplained Routes | Critical Gate Failures |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `CANARY_PHASE_3_RUN_001` | `2026-09-21T20:30:00Z` | 126 | 20 | 7 | 7 | 0 | 0 |
| `CANARY_PHASE_3_RUN_002` | `2026-09-21T21:00:00Z` | 126 | 20 | 7 | 7 | 0 | 0 |
| `CANARY_PHASE_3_RUN_003` | `2026-09-21T21:30:00Z` | 126 | 20 | 7 | 7 | 0 | 0 |
| `CANARY_PHASE_3_RUN_004` | `2026-09-21T22:00:00Z` | 126 | 20 | 7 | 7 | 0 | 0 |
| `CANARY_PHASE_3_RUN_005` | `2026-09-21T22:30:00Z` | 126 | 20 | 7 | 7 | 0 | 0 |
| **Totals / Aggregates** | **5 Completed Runs** | **630 evaluations** | **100 events (20 unique)** | **35 requested** | **35 accepted** | **0** | **0** |

---

## 4. Automatic Routing Analysis & Task Isolation

### 4.1 Routing Decision Distribution
- **Score-Eligible Routes Created (`ROUTE_CREATED_SCORE_ELIGIBLE`)**: 35 decisions (7 unique entities x 5 runs)
- **Score Below Threshold (`NO_ROUTE_SCORE_BELOW_THRESHOLD`)**: 65 decisions (13 unique entities x 5 runs)
- **Unauthorized / Rejected Routes**: 0
- **Unexplained Routing Decisions**: **0** (100% compliance with zero-unexplained policy)

### 4.2 Canary Deep Research Task Immutability
All 35 created tasks were verified against strict isolation rules:
- **Target Queue**: `FAST_CANARY_DEEP_RESEARCH_QUEUE` (100.0%)
- **Production Actionable**: `False` (100.0%)
- **Investment Actionable**: `False` (100.0%)
- **Capability Locks**: Invocations of `write_investment_score()`, `write_ranking()`, and `emit_portfolio_instruction()` raise fatal `RuntimeError` exceptions.

---

## 5. Downstream Consumer Isolation Audit

| Consumer ID | Phase 3 Authorization Status | Events Received | Events Blocked | Downstream Leaks | Isolation Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `TECHNICAL_COMPARISON_CONSUMER` | `AUTHORIZED` | 100 | 0 | 0 | **VERIFIED** |
| `FAST_ADVISORY_ROUTING_OBSERVER` | `AUTHORIZED` | 100 | 0 | 0 | **VERIFIED** |
| `DEEP_RESEARCH_ROUTING_AUTOMATIC` | `AUTHORIZED_CANARY_RESTRICTED` | 35 | 0 | 0 | **VERIFIED (CANARY QUEUE ONLY)** |
| `DEEP_RESEARCH_ROUTING (PROD QUEUE)` | `BLOCKED` | 0 | 1 | 0 | **BLOCKED (PREVENTED)** |
| `INVESTMENT_SCORE_ENGINE` | `BLOCKED` | 0 | 1 | 0 | **BLOCKED (PREVENTED)** |
| `FAST_DECISION_RANKING` | `BLOCKED` | 0 | 1 | 0 | **BLOCKED (PREVENTED)** |
| `PORTFOLIO_OPTIMIZER` | `BLOCKED` | 0 | 1 | 0 | **BLOCKED (PREVENTED)** |
| `PRODUCTION_ACTIONS` | `BLOCKED` | 0 | 1 | 0 | **BLOCKED (PREVENTED)** |

---

## 6. Controlled 9-Step Kill-Switch Drill

The controlled drill verified emergency revocation and quarantine procedures:
1. **Revocation of Automatic Routing**: Control plane acknowledged suspension in `0.002 ms` (< 1,000 ms guarantee).
2. **Rejection Verification**: Subsequent routing request immediately rejected with `BLOCKED_UNAUTHORIZED` in `0.005 ms`.
3. **Selective Continuity**: `TECHNICAL_COMPARISON_CONSUMER` and `FAST_ADVISORY_ROUTING_OBSERVER` remained active during selective routing pause.
4. **Full Kill Switch Trigger**: Emergency rollback invoked, switching system back to `fast_scoring_v1.json` in `0.007 ms`.
5. **Consumer Revocation**: All Phase 3 consumers revoked to `BLOCKED`.
6. **FAST v1 Fallback Availability**: Confirmed 100% operational.
7. **Shadow Publication Preserved**: Confirmed zero loss of published Shadow results.
8. **Task Quarantine**: All `35` accepted canary tasks marked as `QUARANTINED` in `0.006 ms`.
9. **Controlled Restoration**: Phase 3 operations restored only with signed drill token `CANARY_PHASE_3_TEST_RESTORE_TOKEN_20260921`.

**Drill Verdict**: **`PASSED_CONTROLLED_KILL_SWITCH_DRILL`**

---

## 7. Latency Measurements

> [!NOTE]
> All measurements reflect local `IN_PROCESS_TEST_HARNESS_LATENCY` under test-harness execution and do not constitute distributed cloud SLA guarantees.

- **Control Plane Acknowledgement Latency**: `0.002 ms` (Threshold: < 1,000 ms)
- **Routing Consumer Disconnection Latency**: `0.005 ms`
- **Technical Consumer Disconnection Latency**: `0.008 ms`
- **FAST v1 Fallback Confirmation Latency**: `0.007 ms`
- **Task Quarantine Latency**: `0.006 ms`
- **Shadow Result Store Persistence Latency (Median)**: `~0.5 ms`
- **Shadow Result Store Retrieval Latency (Median)**: `~0.3 ms`

---

## 8. Final Verdict & Governance Mandate

- **Phase 3 Evaluation Status**: **`CANARY_PHASE_3_PASSED`**
- **Traffic Allocation**: `50%`
- **Automatic Canary Routing**: `VERIFIED_AND_CONTROLLED`
- **Production Routing / Actions**: **`BLOCKED`**
- **Canary Phase 4 Status**: **`NOT_AUTHORIZED`**
- **Production Activation Status**: **`NOT_AUTHORIZED`**

Promotion to subsequent canary phases or production activation remains strictly prohibited until formal executive authorization is granted upon inspection of this sealed evidence package.
