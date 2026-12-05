import os
import tempfile
from pathlib import Path

import pytest

# Per-company caches go to a temporary folder, never into data/.
os.environ.setdefault("FEDERALES_CACHE_DIR", tempfile.mkdtemp(prefix="federales_cache_"))

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
LOCAL_SNAPSHOTS = [
    DATA_DIR / "sec_edgar" / "companyfacts.zip",
    DATA_DIR / "market_data" / "preliminary_market_data_snapshot_2026-10-08.parquet",
]


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "local_data: needs the local SEC / market snapshots in data/ (skipped when absent)"
    )


def pytest_collection_modifyitems(config, items):
    if all(p.exists() for p in LOCAL_SNAPSHOTS):
        return
    skip = pytest.mark.skip(reason="local data snapshots not present in data/")
    for item in items:
        if "local_data" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def _no_user_settings(monkeypatch, tmp_path_factory):
    """Tests read the defaults of config/, never the choices saved in Ajustes on this machine."""
    from src import user_settings
    missing = tmp_path_factory.mktemp("no_user_settings") / "federales.db"
    monkeypatch.setattr(user_settings, "db_path", lambda: missing)
    user_settings.clear_caches()
    yield
    user_settings.clear_caches()
