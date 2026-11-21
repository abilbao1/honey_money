"""Golden test for FAST scoring.

Scores 14 companies taken from the 2026-10-08 mid/large run and checks that
statuses, coverage, scores, dimensions D1-D4 and every component match the
values that run produced. The sample covers: high / limited / insufficient
coverage, accounting integrity 90 / 70 / 40 / 30 / no data, partial distress
evidence and the three out-of-scope profiles (two mining, one bank).
"""
import json
from pathlib import Path

import pytest

from src.pipeline import score

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "scoring"

STATUS_KEYS = [
    "population_bucket", "result_status", "final_gate_status",
    "coverage_tier", "distress_evidence_coverage", "distress_gate_result", "distress_status",
    "profile_applicability_status", "blocking_reason", "weight_set", "deep_selected", "deep_selection_reason",
]
NUM_KEYS = ["score_primary", "score_sensitivity", "D1", "D2", "D3", "D4",
            "validated_coverage", "activation_eligible_coverage"]


def _components(record):
    found = {}

    def walk(node):
        if isinstance(node, dict):
            cid = node.get("component_id")
            if cid and "component_score" in node:
                found[f"{node.get('dimension_id')}/{cid}"] = {
                    "score": node.get("component_score"),
                    "status": str(node.get("status")),
                    "input_value": node.get("input_value"),
                }
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(record.get("detailed_evaluation"))
    return dict(sorted(found.items()))


def _extract(scores):
    return {
        r["cik"]: {
            "ticker": r.get("canonical_ticker"),
            "name": r.get("legal_entity_name"),
            **{k: r.get(k) for k in STATUS_KEYS},
            **{k: r.get(k) for k in NUM_KEYS},
            "components": _components(r),
        }
        for r in scores
    }


@pytest.fixture(scope="module")
def scored(tmp_path_factory):
    out = tmp_path_factory.mktemp("golden") / "run"
    payload = score(
        str(out),
        data_cutoff="2026-10-08",
        strategy="mid-large",
        input_parquet=str(FIXTURES / "fast_input_sample.parquet"),
    )
    assert (out / "reports" / "run_summary.md").is_file()
    return _extract(payload["scores"])


def test_population_matches(scored):
    expected = json.loads((FIXTURES / "expected_scores_sample.json").read_text(encoding="utf-8"))
    assert sorted(scored) == sorted(expected)


@pytest.mark.parametrize(
    "cik",
    sorted(json.loads((FIXTURES / "expected_scores_sample.json").read_text(encoding="utf-8"))),
)
def test_company_matches_reference(scored, cik):
    expected = json.loads((FIXTURES / "expected_scores_sample.json").read_text(encoding="utf-8"))[cik]
    actual = scored[cik]
    for key in ["ticker", "name", *STATUS_KEYS]:
        assert actual[key] == expected[key], key
    for key in NUM_KEYS:
        assert actual[key] == pytest.approx(expected[key], abs=1e-9), key
    assert actual["components"].keys() == expected["components"].keys()
    for comp, exp in expected["components"].items():
        got = actual["components"][comp]
        assert got["status"] == exp["status"], comp
        assert got["score"] == pytest.approx(exp["score"], abs=1e-9), comp
        if isinstance(exp["input_value"], float):
            assert got["input_value"] == pytest.approx(exp["input_value"], abs=1e-9), comp
        else:
            assert got["input_value"] == exp["input_value"], comp
