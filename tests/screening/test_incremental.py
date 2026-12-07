"""Incremental runs: a run that reuses the per-company facts cache gives exactly the same
result as a run from scratch."""
import json
import zipfile

import pytest

from src.screening.config.settings import settings
from src.screening.facts_cache import FactsCache, filed_dates, visible_max


def _company(filed_list):
    items = [{"end": "2024-12-31", "val": i, "accn": f"a{i}", "fy": 2024, "fp": "FY", "form": "10-K", "filed": f}
             for i, f in enumerate(filed_list)]
    return {"facts": {"us-gaap": {"Revenues": {"label": "", "description": "", "units": {"USD": items}}},
                      "srt": {"Other": {"label": "", "description": "", "units": {"USD": [dict(items[0], filed="2030-01-01")]}}}}}


def test_visible_max_and_filed_dates():
    dates = filed_dates(_company(["2024-02-01", "2025-02-01", "2025-02-01"]))
    assert dates == ["2024-02-01", "2025-02-01"]  # facts outside the extracted taxonomies are ignored
    assert visible_max(dates, "2024-12-31") == "2024-02-01"
    assert visible_max(dates, "2025-06-30") == "2025-02-01"
    assert visible_max(dates, "2023-01-01") == ""
    assert visible_max(dates, None) == "2025-02-01"


def test_cache_reused_only_when_visible_facts_are_the_same(tmp_path):
    cache = FactsCache("financial_data_v1", root=tmp_path)
    dates = ["2024-02-01", "2025-02-01"]
    cache.put("CIK0000000001.json", crc=123, dates=dates, data_cutoff="2024-06-30", mapped={"annual": {"x": 1}})

    # Same visible facts (no filing between the two cutoffs): reused
    assert cache.get("CIK0000000001.json", 123, "2025-01-31") == {"annual": {"x": 1}}
    # A filing became visible: recomputed
    assert cache.get("CIK0000000001.json", 123, "2025-06-30") is None
    # The SEC updated the company's facts (different CRC in the zip): recomputed
    assert cache.get("CIK0000000001.json", 999, "2024-06-30") is None
    # Another version of the tag list never reads this entry
    assert FactsCache("financial_data_v2", root=tmp_path).get("CIK0000000001.json", 123, "2024-06-30") is None


@pytest.mark.slow
@pytest.mark.local_data
def test_cached_extraction_equals_fresh_extraction_at_another_cutoff(tmp_path, monkeypatch):
    """Facts extracted at one cutoff and reused at another equal a fresh extraction there."""
    from dataclasses import asdict
    from src.financials import store
    from src.fetch.sec_universe import load_universe

    monkeypatch.setenv("FEDERALES_WORKERS", "1")
    universe = load_universe("2026-10-08")[:60]

    def extract(cache_dir, cutoff):
        monkeypatch.setattr(settings, "CACHE_DIR", cache_dir)
        store.prepare(universe, cutoff)
        return {t["cik"]: json.dumps(asdict(store.load(t["cik"], cutoff)), sort_keys=True, default=str)
                for t in store.targets(universe)}

    extract(tmp_path / "shared", "2026-09-01")             # fills the cache at another cutoff
    reused = extract(tmp_path / "shared", "2026-10-08")    # reuses what did not change
    fresh = extract(tmp_path / "fresh", "2026-10-08")      # from scratch
    assert reused.keys() == fresh.keys()
    differ = [cik for cik in fresh if reused[cik] != fresh[cik]]
    assert not differ, f"{len(differ)} companies differ from a fresh extraction: {differ[:5]}"

    # Some companies really were reused (no filing between the cutoffs) and some recomputed
    with zipfile.ZipFile(settings.FACTS_ZIP_PATH) as z:
        crcs = {i.filename: i.CRC for i in z.infolist()}
    cache = FactsCache(store._cache().dir.name, root=tmp_path / "shared" / "sec_facts")
    hits = [u for u in universe if cache.get(f"CIK{str(u['cik']).zfill(10)}.json", crcs.get(f"CIK{str(u['cik']).zfill(10)}.json"), "2026-09-01")]
    assert 0 < len(hits) < len(universe)


@pytest.mark.slow
@pytest.mark.local_data
def test_incremental_run_equals_full_run(tmp_path, monkeypatch):
    """screen + score with a warm cache write exactly the same files as from scratch."""
    from src import pipeline

    def run(name, cache_dir):
        monkeypatch.setattr(settings, "CACHE_DIR", cache_dir)
        monkeypatch.setenv("FEDERALES_CACHE_DIR", str(cache_dir))
        run_dir = tmp_path / name / "2026-10-08_small"
        pipeline.screen("small", "2026-10-08", str(run_dir), limit=400)
        pipeline.score(str(run_dir))
        return run_dir

    full = run("full", tmp_path / "cache_full")
    run("warmup", tmp_path / "cache_inc")
    incremental = run("incremental", tmp_path / "cache_inc")
    for name in ("filter.json", "universe.json", "distress.json", "metric_coverage.json", "company_scores.json"):
        a, b = json.loads((full / name).read_text(encoding="utf-8")), json.loads((incremental / name).read_text(encoding="utf-8"))
        assert a == b, name
