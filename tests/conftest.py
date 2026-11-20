import os
from pathlib import Path

import pytest

# Tests use the security master fixture in tests/fixtures unless told otherwise.
os.environ.setdefault("SECURITY_MASTER_ENV", "TEST")

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
LOCAL_SNAPSHOTS = [
    DATA_DIR / "sec_edgar" / "companyfacts.zip",
    DATA_DIR / "security_master" / "sec_security_master_snapshot_v1.json",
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
