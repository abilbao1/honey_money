"""Golden test for the Stage 1 filter of both strategies.

Each fixture line holds the candidate and the metrics that the 2026-10-08 run
passed to the filter, plus the decision the filter took (pass / fail, failure
type and reasons, borderline flags). The sample mixes companies that pass and
companies that fail for each distinct reason seen in that run.
"""
import dataclasses
import enum
import json
import typing
from pathlib import Path

import pytest

from src.stage1.filter_engine import FilterEngine
from src.stage1.models import Candidate, MetricsTTM

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "screening"
REPO = Path(__file__).resolve().parents[2]


def _strategy(name):
    if name == "mid-large":
        from src.engine.strategy_loader import load_declarative_strategy
        return load_declarative_strategy(str(REPO / "config" / "strategies" / "mid_large.json"))
    from src.stage1.config.strategies import get_strategy
    return get_strategy(name)


def _build(cls, data):
    hints = typing.get_type_hints(cls)
    kwargs = {}
    for f in dataclasses.fields(cls):
        if f.name not in data:
            continue
        value = data[f.name]
        hint = hints[f.name]
        if isinstance(hint, type) and issubclass(hint, enum.Enum) and value is not None:
            value = hint[value]
        kwargs[f.name] = value
    return cls(**kwargs)


def _cases(strategy):
    path = FIXTURES / f"filter_{strategy.replace('-', '_')}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


@pytest.mark.parametrize("strategy", ["mid-large", "small"])
def test_filter_decisions_match_reference(strategy):
    engine = FilterEngine(_strategy(strategy))
    cases = _cases(strategy)
    assert any(c["expected"]["passed_fundamental_filter"] for c in cases)
    assert any(not c["expected"]["passed_fundamental_filter"] for c in cases)
    for case in cases:
        candidate = _build(Candidate, case["candidate"])
        metrics = _build(MetricsTTM, case["metrics"])
        res = engine.evaluate(candidate, metrics, run_id="test")
        got = {
            "passed_fundamental_filter": res.passed_fundamental_filter,
            "failure_type": res.failure_type,
            "failure_reasons": list(res.failure_reasons),
            "borderline_flags": list(res.borderline_flags),
            "candidate_selection_status": res.candidate_selection_status,
        }
        assert got == case["expected"], candidate.ticker
