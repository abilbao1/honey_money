from __future__ import annotations

import json
import math
from dataclasses import dataclass, asdict
from enum import Enum
from typing import Any


class Severity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


@dataclass
class ValidationIssue:
    rule_id: str
    severity: Severity
    message: str
    field: str | None = None
    observed: Any = None
    expected: Any = None
    relative_gap: float | None = None
    category: str = "GENERAL"

    def to_dict(self) -> dict:
        return asdict(self)


def finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def relative_gap(a: float, b: float, floor: float = 1e-12) -> float:
    return abs(a - b) / max(abs(a), abs(b), floor)


def add_reconciliation_issue(
    issues: list[ValidationIssue],
    *,
    rule_id: str,
    field: str,
    observed: float,
    expected: float,
    warning_threshold: float,
    error_threshold: float,
    message: str,
) -> None:
    gap = relative_gap(observed, expected)

    if gap > error_threshold:
        severity = Severity.ERROR
    elif gap > warning_threshold:
        severity = Severity.WARNING
    else:
        return

    issues.append(
        ValidationIssue(
            rule_id=rule_id,
            severity=severity,
            field=field,
            message=message,
            observed=observed,
            expected=expected,
            relative_gap=gap,
            category="RECONCILIATION",
        )
    )


def parse_baseline(record: dict) -> tuple[dict, list[ValidationIssue]]:
    issues: list[ValidationIssue] = []
    raw = record.get("quantitative_baseline")

    if raw is None:
        issues.append(
            ValidationIssue(
                rule_id="SCHEMA_BASELINE_MISSING",
                severity=Severity.ERROR,
                field="quantitative_baseline",
                message="quantitative_baseline is missing.",
                category="SCHEMA",
            )
        )
        return {}, issues

    if isinstance(raw, dict):
        return raw, issues

    if not isinstance(raw, str):
        issues.append(
            ValidationIssue(
                rule_id="SCHEMA_BASELINE_INVALID_TYPE",
                severity=Severity.ERROR,
                field="quantitative_baseline",
                observed=type(raw).__name__,
                expected="dict or JSON string",
                message="quantitative_baseline has an invalid type.",
                category="SCHEMA",
            )
        )
        return {}, issues

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        issues.append(
            ValidationIssue(
                rule_id="SCHEMA_BASELINE_INVALID_JSON",
                severity=Severity.ERROR,
                field="quantitative_baseline",
                message=f"Invalid baseline JSON: {exc}",
                category="SCHEMA",
            )
        )
        return {}, issues

    if not isinstance(parsed, dict):
        issues.append(
            ValidationIssue(
                rule_id="SCHEMA_BASELINE_NOT_OBJECT",
                severity=Severity.ERROR,
                field="quantitative_baseline",
                message="The parsed baseline must be an object.",
                category="SCHEMA",
            )
        )
        return {}, issues

    return parsed, issues


def get_nested(data: dict, *path: str, default=None):
    current: Any = data

    for key in path:
        if not isinstance(current, dict) or key not in current:
            return default
        current = current[key]

    return current


def unwrap_value(value: Any) -> Any:
    if isinstance(value, dict) and "value" in value:
        return value["value"]
    return value


def validate_record(record: dict) -> list[dict]:
    issues: list[ValidationIssue] = []

    baseline, baseline_issues = parse_baseline(record)
    issues.extend(baseline_issues)

    # 1. Basic schema and domain checks
    required_strings = ["ticker", "company_name", "exchange"]

    for field in required_strings:
        value = record.get(field)
        if not isinstance(value, str) or not value.strip():
            issues.append(
                ValidationIssue(
                    rule_id="SCHEMA_REQUIRED_STRING",
                    severity=Severity.ERROR,
                    field=field,
                    observed=value,
                    expected="non-empty string",
                    message=f"{field} must be a non-empty string.",
                    category="SCHEMA",
                )
            )

    reconcil_status = record.get("market_cap_reconciliation_status") or get_nested(baseline, "market_reconciliation", "market_cap_reconciliation_status")

    if reconcil_status == "INSUFFICIENT_MULTI_CLASS_DATA":
        issues.append(
            ValidationIssue(
                rule_id="VAL_MULTICLASS_INSUFFICIENT_DATA",
                severity=Severity.ERROR,
                field="market_cap_internal",
                observed=record.get("market_cap_internal"),
                expected="sum(class_shares * class_price) across all common classes",
                message="Multi-class issuer has insufficient per-class share or price data to reconcile issuer market cap.",
                category="RECONCILIATION",
            )
        )

    for field in ["current_price", "market_cap_internal"]:
        value = record.get(field)
        if field == "market_cap_internal" and reconcil_status == "INSUFFICIENT_MULTI_CLASS_DATA":
            continue
        if not finite_number(value) or value <= 0:
            issues.append(
                ValidationIssue(
                    rule_id="DOMAIN_POSITIVE_NUMBER",
                    severity=Severity.ERROR,
                    field=field,
                    observed=value,
                    expected="finite number greater than zero",
                    message=f"{field} must be positive and finite.",
                    category="DOMAIN",
                )
            )

    for field in ["quality_score", "valuation_score"]:
        value = record.get(field)
        if not finite_number(value) or not 0 <= value <= 100:
            issues.append(
                ValidationIssue(
                    rule_id="DOMAIN_SCORE_RANGE",
                    severity=Severity.ERROR,
                    field=field,
                    observed=value,
                    expected="[0, 100]",
                    message=f"{field} is outside its valid range.",
                    category="DOMAIN",
                )
            )

    coverage = record.get("valuation_data_coverage")
    if finite_number(coverage) and not 0 <= coverage <= 1:
        issues.append(
            ValidationIssue(
                rule_id="DOMAIN_COVERAGE_RANGE",
                severity=Severity.ERROR,
                field="valuation_data_coverage",
                observed=coverage,
                expected="[0, 1]",
                message="Valuation data coverage must use decimal scale.",
                category="DOMAIN",
            )
        )

    # 2. Extract components
    revenue = unwrap_value(get_nested(baseline, "business_metrics", "revenue"))
    fcf = unwrap_value(get_nested(baseline, "business_metrics", "fcf"))
    net_debt = unwrap_value(get_nested(baseline, "financial_resilience", "net_debt"))
    yf_market_cap = unwrap_value(get_nested(baseline, "market_reconciliation", "yf_market_cap"))
    yf_shares = unwrap_value(get_nested(baseline, "market_reconciliation", "yf_shares"))

    price = record.get("current_price")
    market_cap = record.get("market_cap_internal")
    enterprise_value = record.get("enterprise_value_internal")

    # 3. Market cap = price * shares
    if reconcil_status == "RECONCILED_MULTI_CLASS_SUM":
        class_shares = get_nested(baseline, "market_reconciliation", "class_shares") or {}
        class_prices = get_nested(baseline, "market_reconciliation", "class_prices") or {}
        classes = get_nested(baseline, "market_reconciliation", "classes_included") or list(class_shares.keys())
        if classes and all(finite_number(class_shares.get(c)) and finite_number(class_prices.get(c)) for c in classes):
            expected_multiclass_cap = sum(class_shares[c] * class_prices[c] for c in classes)
            if finite_number(market_cap):
                add_reconciliation_issue(
                    issues,
                    rule_id="VAL_MARKET_CAP_PRICE_SHARES",
                    field="market_cap_internal",
                    observed=market_cap,
                    expected=expected_multiclass_cap,
                    warning_threshold=0.05,
                    error_threshold=0.15,
                    message="Multi-class market cap does not reconcile with sum(class_shares × class_prices).",
                )
    else:
        if all(finite_number(x) for x in [price, yf_shares, market_cap]):
            expected_market_cap = price * yf_shares
            add_reconciliation_issue(
                issues,
                rule_id="VAL_MARKET_CAP_PRICE_SHARES",
                field="market_cap_internal",
                observed=market_cap,
                expected=expected_market_cap,
                warning_threshold=0.05,
                error_threshold=0.15,
                message="Market cap does not reconcile with price × shares.",
            )

    # 4. Internal market cap versus market-source cap
    if all(finite_number(x) for x in [market_cap, yf_market_cap]):
        add_reconciliation_issue(
            issues,
            rule_id="VAL_MARKET_CAP_EXTERNAL",
            field="market_cap_internal",
            observed=market_cap,
            expected=yf_market_cap,
            warning_threshold=0.03,
            error_threshold=0.10,
            message="Internal market cap differs from market-source cap.",
        )

    # 5. EV = market cap + net debt
    if all(finite_number(x) for x in [enterprise_value, market_cap, net_debt]):
        expected_ev = market_cap + net_debt
        add_reconciliation_issue(
            issues,
            rule_id="VAL_ENTERPRISE_VALUE",
            field="enterprise_value_internal",
            observed=enterprise_value,
            expected=expected_ev,
            warning_threshold=0.02,
            error_threshold=0.05,
            message="Enterprise value does not reconcile with market cap + net debt.",
        )

    # 6. FCF margin
    fcf_margin = record.get("fcf_margin")
    if all(finite_number(x) for x in [fcf, revenue, fcf_margin]) and revenue != 0:
        expected_fcf_margin = fcf / revenue
        add_reconciliation_issue(
            issues,
            rule_id="VAL_FCF_MARGIN",
            field="fcf_margin",
            observed=fcf_margin,
            expected=expected_fcf_margin,
            warning_threshold=0.01,
            error_threshold=0.03,
            message="FCF margin does not reconcile with FCF / revenue.",
        )

    # 7. Price-to-FCF
    price_to_fcf = record.get("price_to_fcf_sec")
    if all(finite_number(x) for x in [market_cap, fcf, price_to_fcf]) and fcf > 0:
        expected_price_to_fcf = market_cap / fcf
        add_reconciliation_issue(
            issues,
            rule_id="VAL_PRICE_TO_FCF",
            field="price_to_fcf_sec",
            observed=price_to_fcf,
            expected=expected_price_to_fcf,
            warning_threshold=0.01,
            error_threshold=0.03,
            message="Price-to-FCF does not reconcile with market cap / FCF.",
        )

    # 8. FCF yield reciprocal
    fcf_yield = record.get("fcf_yield_sec")
    if all(finite_number(x) for x in [fcf_yield, price_to_fcf]) and price_to_fcf > 0:
        expected_fcf_yield = 1 / price_to_fcf
        add_reconciliation_issue(
            issues,
            rule_id="VAL_FCF_YIELD_RECIPROCAL",
            field="fcf_yield_sec",
            observed=fcf_yield,
            expected=expected_fcf_yield,
            warning_threshold=0.01,
            error_threshold=0.03,
            message="FCF yield is not the reciprocal of price-to-FCF.",
        )

    # 9. EV / Sales
    ev_to_sales = record.get("ev_to_sales_sec")
    if all(finite_number(x) for x in [enterprise_value, revenue, ev_to_sales]) and revenue != 0:
        expected_ev_to_sales = enterprise_value / revenue
        add_reconciliation_issue(
            issues,
            rule_id="VAL_EV_TO_SALES",
            field="ev_to_sales_sec",
            observed=ev_to_sales,
            expected=expected_ev_to_sales,
            warning_threshold=0.01,
            error_threshold=0.03,
            message="EV/Sales does not reconcile with EV / revenue.",
        )

    # 10. Consensus revenue growth
    rev_0y = unwrap_value(get_nested(baseline, "consensus_estimates", "rev_0y"))
    rev_1y = unwrap_value(get_nested(baseline, "consensus_estimates", "rev_1y"))
    revenue_growth = record.get("consensus_revenue_growth_next_year")

    if all(finite_number(x) for x in [rev_0y, rev_1y, revenue_growth]) and rev_0y > 0:
        expected_growth = rev_1y / rev_0y - 1
        add_reconciliation_issue(
            issues,
            rule_id="VAL_CONSENSUS_REVENUE_GROWTH",
            field="consensus_revenue_growth_next_year",
            observed=revenue_growth,
            expected=expected_growth,
            warning_threshold=0.01,
            error_threshold=0.03,
            message="Revenue growth estimate does not reconcile with consensus revenues.",
        )

    # 11. Analyst median target return
    target_median = unwrap_value(get_nested(baseline, "analyst_targets", "target_median"))
    target_return = record.get("analyst_target_median_return")

    if all(finite_number(x) for x in [target_median, price, target_return]) and price > 0:
        expected_target_return = target_median / price - 1
        add_reconciliation_issue(
            issues,
            rule_id="VAL_ANALYST_TARGET_RETURN",
            field="analyst_target_median_return",
            observed=target_return,
            expected=expected_target_return,
            warning_threshold=0.01,
            error_threshold=0.03,
            message="Median target return does not reconcile with target and price.",
        )

    # 12. Target ordering
    target_low = unwrap_value(get_nested(baseline, "analyst_targets", "target_low"))
    target_mean = unwrap_value(get_nested(baseline, "analyst_targets", "target_mean"))
    target_high = unwrap_value(get_nested(baseline, "analyst_targets", "target_high"))

    targets = [target_low, target_median, target_mean, target_high]
    if all(finite_number(x) for x in targets):
        if not target_low <= target_median <= target_high:
            issues.append(
                ValidationIssue(
                    rule_id="VAL_ANALYST_TARGET_MEDIAN_ORDER",
                    severity=Severity.ERROR,
                    field="target_median",
                    observed=target_median,
                    expected=f"[{target_low}, {target_high}]",
                    message="Median target is outside the low-high range.",
                    category="RECONCILIATION",
                )
            )

        if not target_low <= target_mean <= target_high:
            issues.append(
                ValidationIssue(
                    rule_id="VAL_ANALYST_TARGET_MEAN_ORDER",
                    severity=Severity.ERROR,
                    field="target_mean",
                    observed=target_mean,
                    expected=f"[{target_low}, {target_high}]",
                    message="Mean target is outside the low-high range.",
                    category="RECONCILIATION",
                )
            )

    # 13. Extreme-value rules
    extreme_rules = {
        "revenue_cagr_3y": (-0.70, 1.00),
        "revenue_per_share_cagr_3y": (-0.70, 1.00),
        "diluted_shares_cagr_3y": (-0.20, 0.30),
        "gross_margin": (-0.50, 1.00),
        "operating_margin": (-2.00, 1.00),
        "fcf_margin": (-2.00, 1.00),
        "roic": (-2.00, 2.00),
        "sbc_as_pct_revenue": (0.00, 0.50),
        "consensus_revenue_growth_next_year": (-0.70, 1.00),
        "analyst_target_median_return": (-0.80, 2.00),
    }

    for field, (lower, upper) in extreme_rules.items():
        value = record.get(field)
        if finite_number(value) and not lower <= value <= upper:
            issues.append(
                ValidationIssue(
                    rule_id="OUTLIER_EXTREME_VALUE",
                    severity=Severity.WARNING,
                    field=field,
                    observed=value,
                    expected=f"[{lower}, {upper}]",
                    message=f"{field} is outside the expected review range.",
                    category="OUTLIER",
                )
            )

    # 14. Coverage coherence
    valuation_fields = [
        "trailing_pe_sec",
        "yf_forward_pe",
        "price_to_fcf_sec",
        "fcf_yield_sec",
        "ev_to_sales_sec",
        "ev_to_ebitda_sec",
    ]

    available = sum(1 for field in valuation_fields if finite_number(record.get(field)))
    calculated_coverage = available / len(valuation_fields)

    if finite_number(coverage):
        add_reconciliation_issue(
            issues,
            rule_id="VAL_VALUATION_DATA_COVERAGE",
            field="valuation_data_coverage",
            observed=coverage,
            expected=calculated_coverage,
            warning_threshold=0.01,
            error_threshold=0.20,
            message="Valuation coverage does not match available valuation fields.",
        )

    return [issue.to_dict() for issue in issues]
