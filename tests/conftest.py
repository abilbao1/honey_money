import os
import tempfile
from pathlib import Path

import pytest

# Per-company caches go to a temporary folder, never into data/.
os.environ.setdefault("FEDERALES_CACHE_DIR", tempfile.mkdtemp(prefix="federales_cache_"))

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
LOCAL_SNAPSHOTS = [
    DATA_DIR / "sec_edgar" / "companyfacts.zip",
    DATA_DIR / "security_master" / "security_master_2026-09-04.json",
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


SECURITY_MASTER_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "security_master" / "security_master_fixture.json"
REAL_SECURITY_MASTER = DATA_DIR / "security_master" / "security_master_2026-09-04.json"


@pytest.fixture(autouse=True)
def _security_master_fixture():
    """Every test starts with the small security master fixture loaded."""
    from src.scoring.security_master import SecurityMaster

    SecurityMaster.load(str(SECURITY_MASTER_FIXTURE))
    yield


def _metric_gates():
    from src.screening.strategy_loader import get_strategy
    return get_strategy("small").metric_gates


# Gate thresholds for tests that call calculate_edgar_metrics directly.
METRIC_GATES = _metric_gates()
