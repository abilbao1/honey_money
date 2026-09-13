"""Fast Decision Engine and Ranking v1.

Evaluates candidates under MID_LARGE_CAP_V1 strategy:
- Enforces 5 strict precedence rule groups:
  1. SOURCE_INTEGRITY (priority 100)
  2. FATAL_FLAW (priority 200)
  3. SCORE_AVAILABILITY (priority 300)
  4. SCORE_SHORT_CIRCUIT (priority 400)
  5. SCORE_MATRIX (priority 500)
- Invariant: Exactly one terminal rule matched in the terminal rule group.
- Produces dual outputs:
  - analytical_ranking: ordered by investment_score desc + 5 deterministic tie-breakers.
  - actionable_shortlist: exclusively filtered for RUN_DEEP and MONITOR candidates.
- Strictly unauthorizes trading, capital allocation, and investment recommendations.
- Zero Ticker Logic: strictly zero hardcoded ticker conditionals or bifurcations.
"""

from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from src.engine.contracts.fast_decision_ranking import (
    DecisionAuthorizationEnum,
    DecisionRule,
    DecisionStatusEnum,
    DecisionTypeEnum,
    FastActionableShortlistEntry,
    FastAnalyticalRankingEntry,
    FastDecisionAssessment,
    FastDecisionRankingManifest,
    FastDecisionRankingPolicyV1,
    FastDecisionRankingReport,
    RankingEligibilityEnum,
    ReviewFlagEnum,
    RuleGroupEnum,
    ShortlistEligibilityEnum,
    ShortlistStatusEnum,
)
from src.engine.loaders.fast_decision_ranking_loader import FastDecisionCandidateInput


class FastDecisionRankingEngine:
    def __init__(self, policy: FastDecisionRankingPolicyV1):
        self.policy = policy
        self._rules_by_group: Dict[RuleGroupEnum, List[DecisionRule]] = {}
        for rule in self.policy.rules:
            self._rules_by_group.setdefault(rule.rule_group, []).append(rule)

    def evaluate_candidate(self, candidate: FastDecisionCandidateInput) -> FastDecisionAssessment:
        evaluated_rule_ids: List[str] = []
        matched_rule_ids_in_terminal_group: List[str] = []
        applied_rule: Optional[DecisionRule] = None
        decision: Optional[DecisionTypeEnum] = None
        decision_status: Optional[DecisionStatusEnum] = None
        decision_basis: str = ""
        ranking_eligibility: RankingEligibilityEnum = RankingEligibilityEnum.NOT_ELIGIBLE
        actionable_shortlist_eligibility: ShortlistEligibilityEnum = ShortlistEligibilityEnum.NOT_ELIGIBLE
        review_flag: ReviewFlagEnum = ReviewFlagEnum.NONE
        blocking_reasons: List[str] = []
        limitations: List[str] = []

        # Check for UNRESOLVED fatal flaws
        for flaw in candidate.fatal_flaws:
            if flaw.get("status") == "UNRESOLVED":
                review_flag = ReviewFlagEnum.REQUIRED

        # Evaluate groups in strict precedence order
        for group in self.policy.rule_groups_precedence:
            group_rules = self._rules_by_group.get(group, [])
            group_matched_rules: List[DecisionRule] = []

            for r in group_rules:
                evaluated_rule_ids.append(r.rule_id)

            if group == RuleGroupEnum.SOURCE_INTEGRITY:
                if candidate.source_integrity_status != "VERIFIED":
                    matched = [r for r in group_rules if r.rule_id == "DECISION-SOURCE-INTEGRITY-FAILED"]
                    group_matched_rules.extend(matched)
                elif (
                    candidate.investment_score_status == "INVALID"
                    or candidate.company_score_status == "INVALID"
                    or candidate.valuation_status == "INVALID"
                ):
                    matched = [r for r in group_rules if r.rule_id == "DECISION-SOURCE-STATUS-INVALID"]
                    group_matched_rules.extend(matched)

                if group_matched_rules:
                    if len(group_matched_rules) != 1:
                        raise ValueError(
                            f"Invariant violation: terminal group {group} matched {len(group_matched_rules)} rules"
                        )
                    applied_rule = group_matched_rules[0]
                    matched_rule_ids_in_terminal_group = [applied_rule.rule_id]
                    decision = DecisionTypeEnum.INVALID
                    decision_status = DecisionStatusEnum.INVALID
                    decision_basis = applied_rule.decision_basis
                    ranking_eligibility = RankingEligibilityEnum.NOT_ELIGIBLE
                    actionable_shortlist_eligibility = ShortlistEligibilityEnum.NOT_ELIGIBLE
                    blocking_reasons.append(decision_basis)
                    break

            elif group == RuleGroupEnum.FATAL_FLAW:
                fatal_reject = False
                fatal_review = False
                for flaw in candidate.fatal_flaws:
                    if flaw.get("status") == "PRESENT" and flaw.get("confidence") == "HIGH":
                        consequence = flaw.get("declared_consequence")
                        if consequence == "REJECT_CANDIDATE":
                            fatal_reject = True
                        elif consequence == "REVIEW_REQUIRED":
                            fatal_review = True

                if fatal_reject:
                    matched = [r for r in group_rules if r.rule_id == "DECISION-FATAL-FLAW-REJECT"]
                    group_matched_rules.extend(matched)
                elif fatal_review:
                    matched = [r for r in group_rules if r.rule_id == "DECISION-FATAL-FLAW-REVIEW"]
                    group_matched_rules.extend(matched)

                if group_matched_rules:
                    if len(group_matched_rules) != 1:
                        raise ValueError(
                            f"Invariant violation: terminal group {group} matched {len(group_matched_rules)} rules"
                        )
                    applied_rule = group_matched_rules[0]
                    matched_rule_ids_in_terminal_group = [applied_rule.rule_id]
                    decision = applied_rule.decision_type
                    decision_basis = applied_rule.decision_basis
                    if (
                        candidate.investment_score_status == "PROVISIONAL"
                        or candidate.valuation_status == "PROVISIONAL"
                        or candidate.company_score_status == "PROVISIONAL"
                    ):
                        decision_status = DecisionStatusEnum.PROVISIONAL
                    else:
                        decision_status = DecisionStatusEnum.FINAL

                    if decision == DecisionTypeEnum.REJECT_FAST:
                        ranking_eligibility = (
                            RankingEligibilityEnum.ELIGIBLE
                            if candidate.investment_score is not None
                            else RankingEligibilityEnum.NOT_ELIGIBLE
                        )
                        actionable_shortlist_eligibility = ShortlistEligibilityEnum.NOT_ELIGIBLE
                    else:
                        ranking_eligibility = (
                            RankingEligibilityEnum.ELIGIBLE
                            if candidate.investment_score is not None
                            else RankingEligibilityEnum.NOT_ELIGIBLE
                        )
                        actionable_shortlist_eligibility = ShortlistEligibilityEnum.ELIGIBLE
                    break

            elif group == RuleGroupEnum.SCORE_AVAILABILITY:
                if candidate.investment_score is None or candidate.investment_score_status == "INSUFFICIENT_DATA":
                    matched = [r for r in group_rules if r.rule_id == "DECISION-MISSING-INVESTMENT-SCORE"]
                    group_matched_rules.extend(matched)
                elif candidate.investment_score_coverage < self.policy.minimum_investment_score_coverage:
                    matched = [
                        r
                        for r in group_rules
                        if r.rule_id == "DECISION-INVESTMENT-SCORE-COVERAGE-BELOW-MINIMUM"
                    ]
                    group_matched_rules.extend(matched)
                elif candidate.valuation_status not in {
                    "VALIDATED",
                    "PROVISIONAL",
                } or candidate.fast_consumption_eligibility not in {
                    "FAST_ANALYSIS_AUTHORIZED",
                    "FAST_ANALYSIS_PROVISIONAL",
                }:
                    matched = [r for r in group_rules if r.rule_id == "DECISION-VALUATION-STATUS-INSUFFICIENT"]
                    group_matched_rules.extend(matched)
                elif any(r.rule_id == "DECISION-MISSING-COMPANY-SCORE" for r in group_rules) and (
                    candidate.company_score is None or candidate.company_score_status == "INSUFFICIENT_DATA"
                ):
                    matched = [r for r in group_rules if r.rule_id == "DECISION-MISSING-COMPANY-SCORE"]
                    group_matched_rules.extend(matched)

                if group_matched_rules:
                    if len(group_matched_rules) != 1:
                        raise ValueError(
                            f"Invariant violation: terminal group {group} matched {len(group_matched_rules)} rules"
                        )
                    applied_rule = group_matched_rules[0]
                    matched_rule_ids_in_terminal_group = [applied_rule.rule_id]
                    decision = DecisionTypeEnum.INSUFFICIENT_DATA
                    decision_status = DecisionStatusEnum.INSUFFICIENT_DATA
                    decision_basis = applied_rule.decision_basis
                    if applied_rule.rule_id == "DECISION-MISSING-COMPANY-SCORE":
                        ranking_eligibility = (
                            RankingEligibilityEnum.ELIGIBLE
                            if candidate.investment_score is not None
                            else RankingEligibilityEnum.NOT_ELIGIBLE
                        )
                    else:
                        ranking_eligibility = RankingEligibilityEnum.NOT_ELIGIBLE
                    actionable_shortlist_eligibility = ShortlistEligibilityEnum.NOT_ELIGIBLE
                    blocking_reasons.append(decision_basis)
                    break

            elif group == RuleGroupEnum.SCORE_SHORT_CIRCUIT:
                # All economic score gates satisfied here
                inv_score = candidate.investment_score
                assert inv_score is not None

                if inv_score < self.policy.investment_score_reject_threshold:
                    matched = [r for r in group_rules if r.rule_id == "DECISION-INVESTMENT-SCORE-BELOW-20"]
                    group_matched_rules.extend(matched)
                elif inv_score < self.policy.investment_score_monitor_threshold:
                    matched = [r for r in group_rules if r.rule_id == "DECISION-INVESTMENT-SCORE-20-TO-40"]
                    group_matched_rules.extend(matched)

                if group_matched_rules:
                    if len(group_matched_rules) != 1:
                        raise ValueError(
                            f"Invariant violation: terminal group {group} matched {len(group_matched_rules)} rules"
                        )
                    applied_rule = group_matched_rules[0]
                    matched_rule_ids_in_terminal_group = [applied_rule.rule_id]
                    decision = applied_rule.decision_type
                    decision_basis = applied_rule.decision_basis
                    if (
                        candidate.investment_score_status == "PROVISIONAL"
                        or candidate.valuation_status == "PROVISIONAL"
                        or candidate.company_score_status == "PROVISIONAL"
                    ):
                        decision_status = DecisionStatusEnum.PROVISIONAL
                    else:
                        decision_status = DecisionStatusEnum.FINAL

                    ranking_eligibility = RankingEligibilityEnum.ELIGIBLE
                    is_v2 = getattr(self.policy, "version", "1.0.0").startswith("2")
                    if not is_v2 and decision == DecisionTypeEnum.MONITOR:
                        actionable_shortlist_eligibility = ShortlistEligibilityEnum.ELIGIBLE
                    else:
                        actionable_shortlist_eligibility = ShortlistEligibilityEnum.NOT_ELIGIBLE
                    break

            elif group == RuleGroupEnum.SCORE_MATRIX:
                # inv_score >= 40.0
                inv_score = candidate.investment_score
                assert inv_score is not None

                if any(r.rule_id == "DECISION-ROUTING-QUALIFIED-RUN-DEEP" for r in group_rules):
                    matched = [
                        r
                        for r in group_rules
                        if r.rule_id == "DECISION-ROUTING-QUALIFIED-RUN-DEEP"
                        and (r.min_investment_score is None or inv_score >= r.min_investment_score)
                    ]
                    group_matched_rules.extend(matched)
                elif candidate.company_score is None or candidate.company_score_status == "INSUFFICIENT_DATA":
                    matched = [
                        r
                        for r in group_rules
                        if r.rule_id == "DECISION-HIGH-INV-SCORE-MISSING-COMPANY-SCORE"
                    ]
                    group_matched_rules.extend(matched)
                else:
                    comp_score = candidate.company_score
                    low_thresh = self.policy.company_score_quality_thresholds.get("low", 40.0)
                    med_thresh = self.policy.company_score_quality_thresholds.get("medium", 60.0)
                    high_thresh = self.policy.company_score_quality_thresholds.get("high", 75.0)

                    if inv_score < self.policy.investment_score_deep_threshold:  # 40 <= inv < 70
                        if comp_score < low_thresh:
                            matched = [r for r in group_rules if r.rule_id == "DECISION-MATRIX-MID-LOW"]
                            group_matched_rules.extend(matched)
                        elif comp_score < high_thresh:
                            matched = [r for r in group_rules if r.rule_id == "DECISION-MATRIX-MID-MID"]
                            group_matched_rules.extend(matched)
                        else:
                            matched = [r for r in group_rules if r.rule_id == "DECISION-MATRIX-MID-HIGH"]
                            group_matched_rules.extend(matched)
                    else:  # inv >= 70
                        if comp_score < med_thresh:
                            matched = [r for r in group_rules if r.rule_id == "DECISION-MATRIX-HIGH-LOW"]
                            group_matched_rules.extend(matched)
                        else:
                            matched = [r for r in group_rules if r.rule_id == "DECISION-MATRIX-HIGH-HIGH"]
                            group_matched_rules.extend(matched)

                if group_matched_rules:
                    if len(group_matched_rules) != 1:
                        raise ValueError(
                            f"Invariant violation: terminal group {group} matched {len(group_matched_rules)} rules"
                        )
                    applied_rule = group_matched_rules[0]
                    matched_rule_ids_in_terminal_group = [applied_rule.rule_id]
                    decision = applied_rule.decision_type
                    decision_basis = applied_rule.decision_basis
                    if (
                        candidate.investment_score_status == "PROVISIONAL"
                        or candidate.valuation_status == "PROVISIONAL"
                        or candidate.company_score_status == "PROVISIONAL"
                    ):
                        decision_status = DecisionStatusEnum.PROVISIONAL
                    else:
                        decision_status = DecisionStatusEnum.FINAL

                    ranking_eligibility = RankingEligibilityEnum.ELIGIBLE
                    is_v2 = getattr(self.policy, "version", "1.0.0").startswith("2")
                    if not is_v2 and decision in {DecisionTypeEnum.RUN_DEEP, DecisionTypeEnum.MONITOR}:
                        actionable_shortlist_eligibility = ShortlistEligibilityEnum.ELIGIBLE
                    else:
                        actionable_shortlist_eligibility = ShortlistEligibilityEnum.NOT_ELIGIBLE
                    break

        if applied_rule is None or decision is None or decision_status is None:
            raise ValueError(f"No decision rule matched for candidate {candidate.ticker}")

        assessment = FastDecisionAssessment(
            ticker=candidate.ticker,
            cik=candidate.cik,
            legal_name=candidate.legal_name,
            strategy="MID_LARGE_CAP_V1",
            source_scoring_run_id=candidate.source_scoring_run_id,
            source_scoring_reference=candidate.source_scoring_reference,
            source_scoring_filesystem_sha256=candidate.source_scoring_filesystem_sha256,
            source_scoring_canonical_hash=candidate.source_scoring_canonical_hash,
            company_score=candidate.company_score,
            company_score_status=candidate.company_score_status,
            company_score_coverage=candidate.company_score_coverage,
            investment_score=candidate.investment_score,
            investment_score_status=candidate.investment_score_status,
            investment_score_coverage=candidate.investment_score_coverage,
            valuation_status=candidate.valuation_status,
            fast_consumption_eligibility=candidate.fast_consumption_eligibility,
            source_integrity_status=candidate.source_integrity_status,
            fatal_flaws_summary=candidate.fatal_flaws,
            decision=decision,
            decision_status=decision_status,
            evaluated_rule_ids=evaluated_rule_ids,
            matched_rule_ids_in_terminal_group=matched_rule_ids_in_terminal_group,
            applied_rule_id=applied_rule.rule_id,
            applied_rule_priority=applied_rule.priority,
            decision_basis=decision_basis,
            ranking_eligibility=ranking_eligibility,
            analytical_rank=None,
            ranking_limitations=[],
            actionable_shortlist_eligibility=actionable_shortlist_eligibility,
            actionable_shortlist_rank=None,
            review_flag=review_flag,
            trade_authorization=DecisionAuthorizationEnum.NOT_AUTHORIZED,
            capital_allocation_authorization=DecisionAuthorizationEnum.NOT_AUTHORIZED,
            recommendation_created=False,
            limitations=limitations,
            blocking_reasons=blocking_reasons,
            evidence_references=[],
        )
        return assessment

    def rank_and_shortlist(
        self, assessments: Dict[str, FastDecisionAssessment]
    ) -> Tuple[List[FastAnalyticalRankingEntry], List[FastActionableShortlistEntry], ShortlistStatusEnum]:
        # 1. Analytical Ranking
        eligible_candidates = [
            a
            for a in assessments.values()
            if a.ranking_eligibility == RankingEligibilityEnum.ELIGIBLE and a.investment_score is not None
        ]

        # Deterministic sort key with 5 tie-breakers:
        # 1. investment_score desc
        # 2. investment_score_status: FINAL (0) before PROVISIONAL (1)
        # 3. investment_score_coverage desc
        # 4. company_score desc (None -> -inf)
        # 5. company_score_coverage desc
        # 6. ticker asc
        def analytical_sort_key(a: FastDecisionAssessment):
            s1 = -float(a.investment_score) if a.investment_score is not None else 0.0
            s2 = 0 if a.investment_score_status == "FINAL" else 1
            s3 = -float(a.investment_score_coverage)
            s4 = -float(a.company_score) if a.company_score is not None else float("inf")
            s5 = -float(a.company_score_coverage)
            s6 = a.ticker
            return (s1, s2, s3, s4, s5, s6)

        eligible_candidates.sort(key=analytical_sort_key)

        analytical_ranking: List[FastAnalyticalRankingEntry] = []
        is_single_rankable = len(eligible_candidates) == 1

        for idx, a in enumerate(eligible_candidates):
            rank = idx + 1
            a.analytical_rank = rank
            rank_limitations: List[str] = []
            if is_single_rankable:
                rank_limitations.append("SINGLE_RANKABLE_ENTITY")
            if a.decision == DecisionTypeEnum.REJECT_FAST:
                rank_limitations.append("REJECTED_ENTITY_INCLUDED_FOR_ANALYTICAL_ORDERING")
            if a.decision == DecisionTypeEnum.INSUFFICIENT_DATA:
                rank_limitations.append("INSUFFICIENT_DATA_INCLUDED_FOR_ANALYTICAL_ORDERING")
            a.ranking_limitations = rank_limitations

            entry = FastAnalyticalRankingEntry(
                analytical_rank=rank,
                ticker=a.ticker,
                investment_score=float(a.investment_score),  # type: ignore
                investment_score_status=a.investment_score_status,
                investment_score_coverage=a.investment_score_coverage,
                company_score=a.company_score,
                company_score_status=a.company_score_status,
                company_score_coverage=a.company_score_coverage,
                decision=a.decision,
                decision_status=a.decision_status,
                ranking_limitations=rank_limitations,
            )
            analytical_ranking.append(entry)

        # Handle non-eligible candidates
        for a in assessments.values():
            if a.ranking_eligibility != RankingEligibilityEnum.ELIGIBLE:
                a.analytical_rank = None
                if a.investment_score is None:
                    a.ranking_limitations = ["MISSING_INVESTMENT_SCORE"]

        # 2. Actionable Shortlist
        shortlist_candidates = [
            a
            for a in assessments.values()
            if a.actionable_shortlist_eligibility == ShortlistEligibilityEnum.ELIGIBLE
        ]

        def shortlist_sort_key(a: FastDecisionAssessment):
            # RUN_DEEP before MONITOR
            d_order = 0 if a.decision == DecisionTypeEnum.RUN_DEEP else 1
            return (d_order, analytical_sort_key(a))

        shortlist_candidates.sort(key=shortlist_sort_key)

        actionable_shortlist: List[FastActionableShortlistEntry] = []
        for idx, a in enumerate(shortlist_candidates):
            shortlist_rank = idx + 1
            a.actionable_shortlist_rank = shortlist_rank
            entry = FastActionableShortlistEntry(
                shortlist_rank=shortlist_rank,
                ticker=a.ticker,
                decision=a.decision,
                investment_score=float(a.investment_score) if a.investment_score is not None else 0.0,
                investment_score_status=a.investment_score_status,
                company_score=a.company_score,
                company_score_status=a.company_score_status,
            )
            actionable_shortlist.append(entry)

        shortlist_status = (
            ShortlistStatusEnum.CANDIDATES_AVAILABLE
            if len(actionable_shortlist) > 0
            else ShortlistStatusEnum.EMPTY_NO_ACTIONABLE_CANDIDATES
        )

        return analytical_ranking, actionable_shortlist, shortlist_status

    def run(
        self,
        candidates: Dict[str, FastDecisionCandidateInput],
        run_id: str,
        manifest: FastDecisionRankingManifest,
    ) -> FastDecisionRankingReport:
        assessments: Dict[str, FastDecisionAssessment] = {}
        for ticker, cand in candidates.items():
            assessment = self.evaluate_candidate(cand)
            assessments[ticker] = assessment

        analytical_ranking, actionable_shortlist, shortlist_status = self.rank_and_shortlist(assessments)

        # Compute content hashes for assessments
        for a in assessments.values():
            a.artifact_content_hash = a.compute_canonical_content_hash()

        report = FastDecisionRankingReport(
            run_id=run_id,
            fast_decision_ranking_status="COMPLETED",
            strategy="MID_LARGE_CAP_V1",
            policy_id=self.policy.policy_id,
            policy_version=self.policy.version,
            policy_hash=self.policy.artifact_content_hash or "",
            manifest_reference=manifest.manifest_id,
            manifest_hash=manifest.artifact_content_hash or "",
            entities_evaluated_count=len(assessments),
            analytical_ranking=analytical_ranking,
            actionable_shortlist=actionable_shortlist,
            shortlist_status=shortlist_status,
            assessments=assessments,
            trade_authorization="NOT_AUTHORIZED",
            capital_allocation_authorization="NOT_AUTHORIZED",
            recommendation_created=False,
            generated_at=datetime.now(timezone.utc),
        )
        report.artifact_content_hash = report.compute_canonical_hash()
        return report
