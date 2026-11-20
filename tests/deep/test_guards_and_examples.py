# -*- coding: utf-8 -*-
"""Architectural guards (no network, no FAST/Stage1 coupling, no company rules, no private data)
and the committed SYNTHETIC examples."""

import ast
import json
import re
from pathlib import Path

import pytest

from src.deep import examples as ex
from src.deep.evidence import EvidenceLedger, check_element_coverage, validate_ledger
from src.deep.identity import is_synthetic_cik
from src.deep.intake import DeepIntakePackage, evaluate_eligibility, validate_intake
from src.deep.registry import load_registry
from src.deep.sources import SourcePack, validate_source_pack

REPO = Path(__file__).resolve().parents[2]
DEEP_SRC = REPO / "src" / "deep"
EXAMPLES = REPO / "config" / "deep" / "examples"

FORBIDDEN_IMPORT_ROOTS = {
    "socket", "ssl", "urllib", "http", "ftplib", "smtplib", "requests", "httpx", "aiohttp", "yfinance", "edgar",
    "subprocess", "openai", "anthropic", "groq", "google",
}
FORBIDDEN_INTERNAL_PREFIXES = (
    "src.engine", "src.screening", "src.llm", "src.orchestration", "src.orchestrator", "src.scoring.reporting",
    "src.synthesizer", "src.business", "src.growth_moat", "src.integrity", "scripts",
)


def _py_files():
    return sorted(DEEP_SRC.glob("*.py"))


def _imports(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield a.name
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module


def test_deep_package_has_no_network_or_llm_imports():
    bad = [(p.name, m) for p in _py_files() for m in _imports(p) if m.split(".")[0] in FORBIDDEN_IMPORT_ROOTS]
    assert bad == []


def test_deep_package_is_decoupled_from_fast_stage1_distress_and_legacy_agents():
    bad = [(p.name, m) for p in _py_files() for m in _imports(p) if m.startswith(FORBIDDEN_INTERNAL_PREFIXES)]
    assert bad == []


def test_no_company_specific_branches_in_deep_source():
    suspect = {"ticker", "cik", "symbol", "reference_ticker", "legal_name"}
    offenders = []
    for p in _py_files():
        if p.name == "examples.py":
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare):
                names = [n.id for n in [node.left, *node.comparators] if isinstance(n, ast.Name)]
                attrs = [n.attr for n in [node.left, *node.comparators] if isinstance(n, ast.Attribute)]
                consts = [n.value for n in [node.left, *node.comparators] if isinstance(n, ast.Constant) and isinstance(n.value, str)]
                if (suspect & set(names + attrs)) and consts:
                    offenders.append((p.name, node.lineno))
    assert offenders == []


def test_only_the_examples_module_writes_files():
    writers = []
    for p in _py_files():
        text = p.read_text(encoding="utf-8")
        if re.search(r"\.write_text\(|\.write_bytes\(|open\([^)]*['\"][wax]b?['\"]", text) and p.name != "examples.py":
            writers.append(p.name)
    assert writers == []


def test_no_private_or_credential_material_in_deep_files():
    pattern = re.compile(
        r"(@[A-Za-z0-9-]+\.[A-Za-z]{2,}|[A-Za-z]:\\Users|/Users/|/home/|api[_-]?key\s*[=:]|secret\s*[=:]|password\s*[=:]|\bangel\b|\bbaul\b|portfolio)",
        re.IGNORECASE,
    )
    files = [*DEEP_SRC.glob("*.py"), *EXAMPLES.glob("*.json"), REPO / "config" / "deep" / "intake_registry.json"]
    hits = []
    for f in files:
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if pattern.search(line):
                hits.append((f.name, i, line.strip()[:80]))
    assert hits == []


def test_data_deep_is_git_ignored():
    gi = (REPO / ".gitignore").read_text(encoding="utf-8")
    assert "data/deep/" in gi.splitlines()


# --- committed synthetic examples ------------------------------------------------------------------------

@pytest.fixture(scope="module")
def registry():
    return load_registry()


def test_committed_examples_equal_regenerated_ones(registry):
    for name, artifact in ex.build_all(registry).items():
        committed = (EXAMPLES / f"{name}.json").read_text(encoding="ascii")
        assert committed == ex.artifact_json(artifact), f"{name}.json drifted; regenerate with write_examples"


def test_committed_examples_load_verify_and_validate(registry):
    pack = SourcePack.model_validate_json((EXAMPLES / "synthetic_source_pack.json").read_text(encoding="ascii"))
    ledger = EvidenceLedger.model_validate_json((EXAMPLES / "synthetic_evidence_ledger.json").read_text(encoding="ascii"))
    intake = DeepIntakePackage.model_validate_json((EXAMPLES / "synthetic_intake_package.json").read_text(encoding="ascii"))
    for art in (pack, ledger, intake):
        assert art.synthetic is True and art.compute_hash() == art.content_hash
    assert validate_source_pack(pack).ok
    assert validate_ledger(ledger, pack).ok
    assert check_element_coverage(ledger, ["EL-GROWTH", "EL-MOAT", "EL-DEMAND"], pack).ok
    assert validate_intake(intake, registry).ok
    assert evaluate_eligibility(intake, registry).vertical_ready is False
    assert ledger.parent_hashes == (pack.content_hash,) and intake.source_pack_hash == pack.content_hash


def test_every_example_uses_the_reserved_synthetic_cik_range():
    for f in EXAMPLES.glob("*.json"):
        data = json.loads(f.read_text(encoding="ascii"))
        ciks = set(re.findall(r'"(?:subject_cik|cik|author_cik)":\s*"(\d{10})"', f.read_text(encoding="ascii")))
        assert data["synthetic"] is True and ciks and all(is_synthetic_cik(c) for c in ciks), f.name


def test_governance_ledger_records_the_foundations_mandate():
    rows = [json.loads(l) for l in (REPO / "governance" / "director_decisions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    dec = next(r for r in rows if r["decision_id"] == "DEC-20261030-040")
    assert dec["status"] == "ACTIVE" and "MODIFY_FAST_STAGE1_OR_DISTRESS = PROHIBITED" in dec["prohibited_actions"]
    assert "DEEP_ANALYSIS_OF_ANY_COMPANY = BLOCKED" in dec["prohibited_actions"]
