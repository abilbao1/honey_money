"""Shared helpers for DEEP foundation tests (synthetic data only)."""

import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from src.deep import examples as ex
from src.deep.envelope import SealedArtifact


def redraft(artifact: SealedArtifact, mutate: Optional[Callable[[Dict[str, Any]], None]] = None, *, seal: bool = True):
    """Rebuild an artifact from its JSON dump with a mutation applied (bypasses nothing: full validation runs)."""
    data = artifact.model_dump(mode="json")
    data["status"] = "DRAFT"
    data["content_hash"] = None
    if mutate:
        mutate(data)
    rebuilt = type(artifact).model_validate(data)
    return rebuilt.sealed() if seal else rebuilt


def claim_dict(ledger, claim_id: str) -> Dict[str, Any]:
    return next(c for c in ledger.model_dump(mode="json")["claims"] if c["claim_id"] == claim_id)


def with_claims(ledger, new_claims, *, drop=(), search_log=None):
    """Return a re-sealed ledger with claims replaced/added/dropped (dict form)."""

    def mutate(d):
        kept = [c for c in d["claims"] if c["claim_id"] not in drop and c["claim_id"] not in {n["claim_id"] for n in new_claims}]
        d["claims"] = kept + list(new_claims)
        if search_log is not None:
            d["search_log"] = search_log

    return redraft(ledger, mutate)


def base_claim(**overrides) -> Dict[str, Any]:
    c = {
        "claim_id": "CLM-TEST",
        "statement": "A synthetic test claim.",
        "epistemic_type": "FACT",
        "topic": "FINANCIAL_RESULT",
        "materiality": "SUPPORTING",
        "stance": "NEUTRAL",
        "element_id": None,
        "source_id": "SRC-SYN-10K",
        "locator": "Item 8",
        "excerpt": None,
        "as_of": "2025-12-31",
        "value": None,
        "unit": None,
        "calculation": None,
        "basis_claim_ids": [],
        "corroborated_by": [],
        "rationale": None,
        "uncertainty": "LOW",
        "uncertainty_note": None,
        "decided_by": None,
        "decided_at": None,
    }
    c.update(overrides)
    return c


def make_dir_link(link: Path, target: Path) -> str:
    """Create a directory link at `link` pointing to `target` and return the mechanism used.

    POSIX and privileged Windows use a symlink. Unprivileged Windows cannot create symlinks, but a
    directory junction (a reparse point that `Path.resolve()` follows the same way) needs no
    privilege, so it is the equivalent escape vector there. Returns "symlink" or "junction";
    raises OSError if neither can be created.
    """
    try:
        os.symlink(target, link, target_is_directory=True)
        return "symlink"
    except (OSError, NotImplementedError):
        if sys.platform != "win32":
            raise
    proc = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not link.exists():
        raise OSError(f"cannot create junction: {proc.stdout.strip()} {proc.stderr.strip()}")
    return "junction"
