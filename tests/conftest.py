import os
import pytest

# Set SECURITY_MASTER_ENV to TEST for pytest execution by default
os.environ.setdefault("SECURITY_MASTER_ENV", "TEST")


@pytest.fixture(autouse=True)
def _isolate_fast_production_health_ledger(tmp_path):
    """Prevents default FastProductionHealthLedger() instances in tests from mutating the canonical seal."""
    prev = os.environ.get("FAST_PRODUCTION_HEALTH_LEDGER_PATH")
    os.environ["FAST_PRODUCTION_HEALTH_LEDGER_PATH"] = str(tmp_path / "test_fast_production_health_ledger.jsonl")
    try:
        yield
    finally:
        if prev is None:
            os.environ.pop("FAST_PRODUCTION_HEALTH_LEDGER_PATH", None)
        else:
            os.environ["FAST_PRODUCTION_HEALTH_LEDGER_PATH"] = prev
