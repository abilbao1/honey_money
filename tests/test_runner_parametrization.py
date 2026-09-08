import os
import inspect
import pytest

from scripts.run_phase3a_methodological_certification_v2 import run as run_phase3a
from scripts.run_productive_fcff_normalization_v1_with_certification_v2 import run as run_prod_norm
from scripts.run_fast_valuation_foundation_v1 import main as run_foundation
from scripts.run_fast_wacc_v1 import main as run_wacc
from scripts.run_fast_projection_terminal_v1 import run_fast_projection_terminal_v1 as run_proj
from scripts.run_fast_valuation_scenarios_v1 import run_fast_valuation_scenarios_v1 as run_scenarios
from scripts.run_fast_valuation_authorization_v1 import run_fast_valuation_authorization_v1 as run_val_auth
from scripts.run_fast_scoring_v1 import run_fast_scoring_v1 as run_scoring


def test_runner_signatures_accept_manifest():
    runners = [
        run_phase3a,
        run_prod_norm,
        run_foundation,
        run_wacc,
        run_proj,
        run_scenarios,
        run_val_auth,
        run_scoring,
    ]
    for r in runners:
        sig = inspect.signature(r)
        assert "manifest_path" in sig.parameters or "manifest_filename" in sig.parameters, (
            f"Runner {r.__name__} does not accept manifest parameter!"
        )


def test_runners_reject_nonexistent_manifest():
    fake_manifest = "nonexistent_manifest_99999.json"
    with pytest.raises(FileNotFoundError):
        run_phase3a(manifest_path=fake_manifest)

    with pytest.raises(FileNotFoundError):
        run_prod_norm(manifest_path=fake_manifest)

    with pytest.raises(FileNotFoundError):
        run_foundation(manifest_path=fake_manifest)

    with pytest.raises(FileNotFoundError):
        run_wacc(manifest_path=fake_manifest)

    with pytest.raises(FileNotFoundError):
        run_proj(manifest_path=fake_manifest)

    with pytest.raises(FileNotFoundError):
        run_scenarios(manifest_path=fake_manifest)

    with pytest.raises(FileNotFoundError):
        run_val_auth(manifest_path=fake_manifest)

    with pytest.raises(FileNotFoundError):
        run_scoring(manifest_path=fake_manifest)
