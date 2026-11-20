"""Incremental runs: a run that reuses the per-company facts cache gives exactly the same
result as a run from scratch."""
import json
import zipfile

import pandas as pd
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
    cache = FactsCache(["revenue"], None, root=tmp_path)
    dates = ["2024-02-01", "2025-02-01"]
    cache.put("CIK0000000001.json", crc=123, dates=dates, data_cutoff="2024-06-30", mapped={"annual": {"x": 1}})

    # Same visible facts (no filing between the two cutoffs): reused
    assert cache.get("CIK0000000001.json", 123, "2025-01-31") == {"annual": {"x": 1}}
    # A filing became visible: recomputed
    assert cache.get("CIK0000000001.json", 123, "2025-06-30") is None
    # The SEC updated the company's facts (different CRC in the zip): recomputed
    assert cache.get("CIK0000000001.json", 999, "2024-06-30") is None
    # Another concept set never reads this entry
    assert FactsCache(["revenue", "capex"], None, root=tmp_path).get("CIK0000000001.json", 123, "2024-06-30") is None


@pytest.mark.local_data
def test_cached_extraction_equals_fresh_extraction_at_another_cutoff(tmp_path, monkeypatch):
    """Facts extracted at one cutoff and reused at another equal a fresh extraction there."""
    from src.screening.providers.edgar_provider import EdgarProvider
    from src.fetch.sec_universe import load_universe

    monkeypatch.setenv("FEDERALES_WORKERS", "1")
    universe = load_universe("2026-10-08")[:60]
    concepts = ["revenue", "operating_income", "shares_diluted_weighted_avg", "capex"]

    def extract(cache_dir, cutoff):
        monkeypatch.setattr(settings, "CACHE_DIR", cache_dir)
        return EdgarProvider().process_company_facts_bulk(universe, concepts=concepts, data_cutoff=cutoff)

    extract(tmp_path / "shared", "2026-09-01")             # fills the cache at another cutoff
    reused = extract(tmp_path / "shared", "2026-10-08")    # reuses what did not change
    fresh = extract(tmp_path / "fresh", "2026-10-08")      # from scratch
    assert reused.keys() == fresh.keys()
    differ = [sym for sym in fresh
              if json.dumps(reused[sym], sort_keys=True, default=str) != json.dumps(fresh[sym], sort_keys=True, default=str)]
    assert not differ, f"{len(differ)} companies differ from a fresh extraction: {differ[:5]}"

    # Some companies really were reused (no filing between the cutoffs) and some recomputed
    with zipfile.ZipFile(settings.FACTS_ZIP_PATH) as z:
        crcs = {i.filename: i.CRC for i in z.infolist()}
    cache = FactsCache(concepts, None, root=tmp_path / "shared" / "sec_facts")
    hits = [u for u in universe if cache.get(f"CIK{u['cik']}.json", crcs.get(f"CIK{u['cik']}.json"), "2026-09-01")]
    assert 0 < len(hits) < len(universe)


_VOLATILE = ("run_id", "_at_utc", "generated_at", "_datetime")


def _stable(value):
    """Drops run ids and timestamps, also inside JSON strings."""
    if isinstance(value, str) and value[:1] in "{[":
        try:
            return json.dumps(_stable(json.loads(value)), sort_keys=True)
        except ValueError:
            return value
    if isinstance(value, dict):
        return {k: _stable(v) for k, v in value.items() if not any(t in k for t in _VOLATILE)}
    if isinstance(value, list):
        return [_stable(v) for v in value]
    return value


@pytest.mark.local_data
def test_incremental_screen_equals_full_screen(tmp_path, monkeypatch):
    """screen with a warm cache writes exactly the same candidates as screen from scratch."""
    from src import pipeline

    def run(name, cache_dir):
        monkeypatch.setattr(settings, "CACHE_DIR", cache_dir)
        monkeypatch.setenv("FEDERALES_CACHE_DIR", str(cache_dir))
        run_dir = tmp_path / name
        pipeline.screen("small", "2026-10-08", str(run_dir), limit=400)
        return run_dir

    full = run("full", tmp_path / "cache_full")
    run("warmup", tmp_path / "cache_inc")
    incremental = run("incremental", tmp_path / "cache_inc")

    files = sorted(p.name for p in full.glob("*.parquet"))
    assert files and files == sorted(p.name for p in incremental.glob("*.parquet"))
    for name in files:
        a, b = pd.read_parquet(full / name), pd.read_parquet(incremental / name)
        drop = [c for c in a.columns if any(t in c for t in _VOLATILE)]
        a, b = a.drop(columns=drop).map(_stable), b.drop(columns=drop).map(_stable)
        pd.testing.assert_frame_equal(a.reset_index(drop=True), b.reset_index(drop=True), check_exact=True, obj=name)
