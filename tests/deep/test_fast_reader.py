"""The DEEP reader returns FAST results exactly as FAST wrote them."""
import json

from src.scoring.policy import load_policy
from pathlib import Path

import pytest

from src.deep.fast_reader import read_fast_run
from src.pipeline import score

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "scoring"


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory):
    out = tmp_path_factory.mktemp("deep") / "run"
    score(str(out), data_cutoff="2026-10-08", strategy="mid-large",
          input_parquet=str(FIXTURES / "fast_input_sample.parquet"), render_reports=False)
    return out


def test_reads_every_company_unchanged(run_dir):
    run = read_fast_run(str(run_dir))
    payload = json.loads((run_dir / "company_scores.json").read_text(encoding="utf-8"))
    assert run.data_cutoff == "2026-10-08" and run.strategy == "mid-large" and run.policy_version == load_policy().version
    assert len(run.companies) == len(payload["scores"]) == 14
    for rec in payload["scores"]:
        res = run.get(rec["cik"])
        assert res.score_primary == rec["score_primary"]
        assert res.coverage_tier == rec["coverage_tier"]
        assert res.result_status == rec["result_status"]
        assert res.dimension_scores["GOVERNANCE_EXECUTION_AND_RISK"] == rec["D4"]


def test_components_and_lookup(run_dir):
    run = read_fast_run(str(run_dir))
    msft = run.get("msft")
    assert msft.cik == "0000789019" and msft.is_scored
    comp = {c.component_id: c for c in msft.components}
    acct = comp["accounting_and_disclosure_integrity"]
    assert acct.score == 90.0 and acct.dimension == "GOVERNANCE_EXECUTION_AND_RISK"
    assert len(msft.components) > 10
    nem = run.get("1164727")
    assert not nem.is_scored and nem.population_bucket == "OUT_OF_SCOPE" and nem.components == ()
    assert len(run.scored()) == 11
    with pytest.raises(KeyError):
        run.get("ZZZZ")
