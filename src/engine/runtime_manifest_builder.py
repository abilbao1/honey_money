# -*- coding: utf-8 -*-
"""Deterministic AST Runtime Manifest Builder and 4 Separated Cryptographic Bundles.

Authority: DEC-20261017-034, DEC-20261025-037, DEC-20261114-046.
Contract: governance/contracts/WP-H7A.contract.json.

Replaces symbolic runtime bundle verification with deterministic, on-disk raw-byte
and Git-blob cryptographic manifests across 4 separated technical bundles:
1. stage1_runtime_hash (scripts/run_stage1_pipeline.py + transitive imports + strategy configs)
2. fast_runtime_hash (scripts/run_company_score_from_parquet.py + transitive imports + policy JSON)
3. reporter_runtime_hash (src/reporting/fast_results_reporter_cli.py + transitive imports + templates)
4. data_fast_release_hash (combines 1-3 + requirements.lock + policy canonical payload)

Also provides Level-2 canonical semantic hashing (compute_canonical_semantic_hash)
stripping ephemeral execution metadata while preserving all economic, gate, and
provenance content.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.metadata
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


# =============================================================================
# Constants & Historical Compatibility Anchor
# =============================================================================

HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH: str = (
    "a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96"
)
HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH_ROLE: str = (
    "HISTORICAL_DECLARATIVE_POLICY_COMPATIBILITY_SEAL_DEC_20260926_033"
)
RUNTIME_MANIFEST_SCHEMA_VERSION: str = "1.0.0"

DEFAULT_EPHEMERAL_KEYS: frozenset[str] = frozenset({
    "created_at_utc",
    "generated_at_utc",
    "calculated_at",
    "execution_timestamp_utc",
    "execution_duration_ms",
    "run_id",
    "output_dir",
    "manifest_path",
    "source_run_dir",
    "report_dir",
    "updated_at_utc",
})


# =============================================================================
# Exceptions
# =============================================================================

class RuntimeManifestError(Exception):
    """Base exception for runtime manifest operations."""
    pass


class RuntimeManifestIntegrityError(RuntimeManifestError):
    """Raised when on-disk files or hashes fail verification against a manifest."""
    pass


# =============================================================================
# Raw-Byte and Git-Blob Cryptographic Hashing
# =============================================================================

def compute_raw_file_hashes(
    file_path: Path | str,
    repo_root: Path | str,
    *,
    normalize_text_eol: bool = True,
) -> dict[str, Any]:
    """Computes contractual byte SHA-256 and Git-blob SHA-1 for a repository file.

    By default (`normalize_text_eol=True`), text source/configuration files normalize
    CRLF (``\\r\\n``) to canonical LF (``\\n``) bytes before hashing, matching Git's
    canonical object database representation (`git rev-parse HEAD:<path>`) and
    guaranteeing 100% hash invariance across clean checkouts regardless of OS or
    `core.autocrlf` Git filters.

    Parameters
    ----------
    file_path : Path | str
        Path to the file (absolute or relative to repo_root).
    repo_root : Path | str
        Root path of the repository.
    normalize_text_eol : bool
        If True (default), normalizes ``\\r\\n`` to ``\\n`` on text files so CRLF
        working-tree filters never alter the contractual file hash.

    Returns
    -------
    dict[str, Any]
        Dictionary with:
        - relative_posix_path: str (POSIX path relative to repo_root)
        - source_file_sha256: str (lowercase 64-char hex)
        - git_blob_sha: str (lowercase 40-char hex, matching git rev-parse HEAD:<path>)
        - size_bytes: int
    """
    abs_root = Path(repo_root).resolve()
    target_p = Path(file_path)
    abs_file = target_p.resolve() if target_p.is_absolute() else (abs_root / target_p).resolve()

    try:
        rel_path = abs_file.relative_to(abs_root)
    except ValueError:
        raise ValueError(f"File {file_path} is outside repo_root {repo_root}")

    relative_posix_path = rel_path.as_posix()
    if ":" in relative_posix_path or "\\" in relative_posix_path or relative_posix_path.startswith("/"):
        raise ValueError(f"Invalid relative path: {relative_posix_path}")

    if not abs_file.is_file():
        raise FileNotFoundError(f"File not found on disk: {abs_file}")

    raw_bytes = abs_file.read_bytes()
    contractual_bytes = raw_bytes.replace(b"\r\n", b"\n") if normalize_text_eol else raw_bytes
    source_file_sha256 = hashlib.sha256(contractual_bytes).hexdigest()

    git_blob_header = f"blob {len(contractual_bytes)}\0".encode("ascii")
    git_blob_sha = hashlib.sha1(git_blob_header + contractual_bytes).hexdigest()
    size_bytes = len(contractual_bytes)

    return {
        "relative_posix_path": relative_posix_path,
        "source_file_sha256": source_file_sha256,
        "git_blob_sha": git_blob_sha,
        "size_bytes": size_bytes,
    }


def compute_canonical_json_sha256(file_path: Path | str) -> str:
    """Computes SHA-256 over canonical UTF-8 JSON (sort_keys=True, separators=(',', ':'))."""
    p = Path(file_path)
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)
    canon_bytes = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canon_bytes).hexdigest()


# =============================================================================
# AST Transitive Internal Dependency Resolver
# =============================================================================

def _resolve_module_on_disk(module_name: str, repo_root: Path) -> Optional[Path]:
    """Resolves a dotted module name to an on-disk Python file or package __init__.py."""
    parts = module_name.split(".")
    cand_py = (repo_root.joinpath(*parts)).with_suffix(".py")
    if cand_py.is_file():
        return cand_py.resolve()
    cand_init = repo_root.joinpath(*parts) / "__init__.py"
    if cand_init.is_file():
        return cand_init.resolve()
    return None


def _find_package_inits(file_path: Path, repo_root: Path) -> List[Path]:
    """Finds all __init__.py files along the package hierarchy from file_path up to repo_root."""
    inits = []
    cur = file_path.parent
    while cur != repo_root and repo_root in cur.parents:
        init_file = cur / "__init__.py"
        if init_file.is_file():
            inits.append(init_file.resolve())
        cur = cur.parent
    return inits


def resolve_transitive_python_imports(
    root_files: List[Path | str],
    repo_root: Path | str,
    allowed_package_prefixes: Tuple[str, ...],
    excluded_package_prefixes: Tuple[str, ...] = (),
) -> List[Path]:
    """Performs strict static AST analysis to trace transitive internal Python module dependencies.

    Unlike directory globbing or barrel ``__init__.py`` traversal, this resolver traverses
    only modules that are genuinely reachable via ``import`` / ``from ... import ...``
    statements from ``root_files``. When ``from pkg.sub import sym`` is encountered, if
    ``pkg.sub.sym`` exists as a submodule on disk, that submodule is resolved; otherwise
    ``pkg.sub`` is resolved without inflating unrelated sibling modules re-exported in
    parent package ``__init__.py`` barrel files.

    Parameters
    ----------
    root_files : list[Path | str]
        Entrypoint Python files to start traversal from.
    repo_root : Path | str
        Root path of repository.
    allowed_package_prefixes : tuple[str, ...]
        Tuple of allowed module prefixes (e.g. ('src.stage1', 'src.engine')).
    excluded_package_prefixes : tuple[str, ...]
        Tuple of forbidden module prefixes (e.g. ('src.reporting', 'src.deep')).
        Any module matching an excluded prefix is skipped BEFORE traversal so
        excluded subtrees are never entered.

    Returns
    -------
    list[Path]
        Deterministically sorted list of resolved Path objects (sorted by relative_posix_path ASC).
    """
    abs_root = Path(repo_root).resolve()

    def is_excluded(name: str) -> bool:
        return any(name == ex or name.startswith(ex + ".") for ex in excluded_package_prefixes)

    def is_allowed(name: str) -> bool:
        return any(name == al or name.startswith(al + ".") for al in allowed_package_prefixes)

    visited: Set[Path] = set()
    queue: List[Path] = []

    for rf in root_files:
        p = Path(rf)
        abs_p = p.resolve() if p.is_absolute() else (abs_root / p).resolve()
        if abs_p.is_file() and abs_p not in visited:
            visited.add(abs_p)
            queue.append(abs_p)

    while queue:
        cur_file = queue.pop(0)
        try:
            tree = ast.parse(cur_file.read_bytes(), filename=cur_file.name)
        except Exception:
            continue

        try:
            rel_dir = cur_file.parent.relative_to(abs_root)
            pkg_parts = list(rel_dir.parts)
        except ValueError:
            pkg_parts = []

        for node in ast.walk(tree):
            candidates: List[str] = []
            if isinstance(node, ast.Import):
                for alias in node.names:
                    candidates.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                target_mod = ""
                if node.level > 0:
                    if node.level <= len(pkg_parts) + 1:
                        base_parts = pkg_parts[: len(pkg_parts) - (node.level - 1)]
                        base_pkg = ".".join(base_parts)
                        target_mod = (
                            f"{base_pkg}.{node.module}"
                            if (base_pkg and node.module)
                            else (base_pkg or node.module or "")
                        )
                else:
                    target_mod = node.module or ""

                if target_mod:
                    for alias in node.names:
                        sub_cand = f"{target_mod}.{alias.name}"
                        if _resolve_module_on_disk(sub_cand, abs_root) is not None:
                            candidates.append(sub_cand)
                        else:
                            candidates.append(target_mod)

            for cand in candidates:
                if is_excluded(cand):
                    continue
                if not is_allowed(cand):
                    continue

                resolved = _resolve_module_on_disk(cand, abs_root)
                if resolved and resolved not in visited:
                    visited.add(resolved)
                    queue.append(resolved)

    return sorted(list(visited), key=lambda p: p.relative_to(abs_root).as_posix())


# =============================================================================
# Level-2 Canonical Semantic Reproducibility Hash
# =============================================================================

def strip_ephemeral_execution_fields(
    obj: Any,
    extra_ephemeral_keys: Optional[Set[str]] = None,
) -> Any:
    """Recursively removes ephemeral execution metadata fields while preserving economic data."""
    keys_to_strip = (
        DEFAULT_EPHEMERAL_KEYS
        if extra_ephemeral_keys is None
        else DEFAULT_EPHEMERAL_KEYS | set(extra_ephemeral_keys)
    )
    if isinstance(obj, dict):
        return {
            k: strip_ephemeral_execution_fields(v, keys_to_strip)
            for k, v in obj.items()
            if k not in keys_to_strip
        }
    elif isinstance(obj, list):
        return [strip_ephemeral_execution_fields(item, keys_to_strip) for item in obj]
    elif isinstance(obj, tuple):
        return [strip_ephemeral_execution_fields(item, keys_to_strip) for item in obj]
    else:
        return obj


def compute_canonical_semantic_hash(
    payload: Any,
    extra_ephemeral_keys: Optional[Set[str]] = None,
) -> str:
    """Computes deterministic Level-2 semantic hash of payload stripped of ephemeral metadata."""
    cleaned = strip_ephemeral_execution_fields(payload, extra_ephemeral_keys)
    canon_bytes = json.dumps(cleaned, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(canon_bytes).hexdigest()


# =============================================================================
# RuntimeManifestBuilder Class
# =============================================================================

class RuntimeManifestBuilder:
    """Builder for the 4 separated cryptographic runtime bundles and environment contracts."""

    def __init__(self, repo_root: Optional[Path | str] = None) -> None:
        if repo_root is not None:
            self.repo_root = Path(repo_root).resolve()
        else:
            self.repo_root = Path(__file__).resolve().parents[2]

    def build_bundle(
        self,
        bundle_name: str,
        root_entrypoints: List[Path | str],
        allowed_package_prefixes: Tuple[str, ...],
        excluded_package_prefixes: Tuple[str, ...],
        explicit_non_python_files: Optional[List[Path | str]] = None,
    ) -> Dict[str, Any]:
        """Constructs a deterministic bundle dictionary and computes its canonical SHA-256 hash."""
        entrypoints_paths = [
            Path(p).resolve() if Path(p).is_absolute() else (self.repo_root / Path(p)).resolve()
            for p in root_entrypoints
        ]

        py_files = resolve_transitive_python_imports(
            root_files=entrypoints_paths,
            repo_root=self.repo_root,
            allowed_package_prefixes=allowed_package_prefixes,
            excluded_package_prefixes=excluded_package_prefixes,
        )

        all_files: List[Path] = list(py_files)
        if explicit_non_python_files:
            for np_path in explicit_non_python_files:
                p = Path(np_path)
                abs_np = p.resolve() if p.is_absolute() else (self.repo_root / p).resolve()
                if not abs_np.is_file():
                    raise FileNotFoundError(f"Required non-python artifact missing: {abs_np}")
                if abs_np not in all_files:
                    all_files.append(abs_np)

        files_hashes = [
            compute_raw_file_hashes(f, self.repo_root)
            for f in all_files
        ]
        sorted_files = sorted(files_hashes, key=lambda f: f["relative_posix_path"])

        norm_root_entrypoints = sorted([
            Path(p).resolve().relative_to(self.repo_root).as_posix()
            if Path(p).is_absolute()
            else (self.repo_root / Path(p)).resolve().relative_to(self.repo_root).as_posix()
            for p in root_entrypoints
        ])

        bundle_dict = {
            "bundle_name": bundle_name,
            "schema_version": RUNTIME_MANIFEST_SCHEMA_VERSION,
            "root_entrypoints": norm_root_entrypoints,
            "files": sorted_files,
        }

        canon_bytes = json.dumps(bundle_dict, sort_keys=True, separators=(",", ":")).encode("utf-8")
        bundle_hash = hashlib.sha256(canon_bytes).hexdigest()

        bundle_dict["bundle_hash"] = bundle_hash
        bundle_dict["file_count"] = len(sorted_files)
        return bundle_dict

    def build_stage1_runtime_bundle(self) -> Dict[str, Any]:
        """Bundle 1: Stage 1 Pipeline Runtime."""
        explicit_non_python = [
            "config/strategies/mid_large.json",
            "config/strategies/small_cap.json",
        ]
        return self.build_bundle(
            bundle_name="stage1_runtime",
            root_entrypoints=["scripts/run_stage1_pipeline.py"],
            allowed_package_prefixes=("src.stage1", "src.engine", "scripts"),
            excluded_package_prefixes=("src.reporting", "src.deep", "src.engine.scoring"),
            explicit_non_python_files=explicit_non_python,
        )

    def build_fast_runtime_bundle(self) -> Dict[str, Any]:
        """Bundle 2: FAST Scoring Engine Runtime."""
        explicit_non_python = [
            "config/policies/fast_scoring_v2_1_1.json",
        ]
        return self.build_bundle(
            bundle_name="fast_runtime",
            root_entrypoints=["scripts/run_company_score_from_parquet.py"],
            allowed_package_prefixes=("src.engine", "src.stage1", "scripts"),
            excluded_package_prefixes=(
                "src.reporting",
                "src.deep",
                "src.stage1.stage1_pipeline",
                "src.stage1.edgar_bulk_fetcher",
                "src.stage1.financial_screener",
            ),
            explicit_non_python_files=explicit_non_python,
        )

    def build_reporter_runtime_bundle(self) -> Dict[str, Any]:
        """Bundle 3: FAST Markdown Reporter Runtime."""
        explicit_non_python: List[str] = [
            "src/reporting/status_display_dictionary.json",
        ]
        templates_dir = self.repo_root / "src" / "reporting" / "templates"
        if templates_dir.is_dir():
            for t_file in sorted(templates_dir.glob("*.j2")):
                explicit_non_python.append(t_file.relative_to(self.repo_root).as_posix())

        return self.build_bundle(
            bundle_name="reporter_runtime",
            root_entrypoints=["src/reporting/fast_results_reporter_cli.py"],
            allowed_package_prefixes=("src.reporting",),
            excluded_package_prefixes=("src.stage1", "src.engine.scoring", "src.deep"),
            explicit_non_python_files=explicit_non_python,
        )

    def compute_environment_contract(self) -> Dict[str, Any]:
        """Computes environment lockfile hash and platform runtime versions."""
        lock_file = self.repo_root / "requirements.lock"
        if not lock_file.is_file():
            raise FileNotFoundError(f"requirements.lock not found in {self.repo_root}")

        raw_lock = lock_file.read_bytes().replace(b"\r\n", b"\n")
        env_lock_sha = hashlib.sha256(raw_lock).hexdigest()

        py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"

        platform_versions: Dict[str, str] = {}
        for pkg_name in ("pyarrow", "pandas", "numpy", "pydantic"):
            try:
                platform_versions[pkg_name] = importlib.metadata.version(pkg_name)
            except Exception:
                platform_versions[pkg_name] = "UNKNOWN"

        return {
            "schema_version": RUNTIME_MANIFEST_SCHEMA_VERSION,
            "environment_lock_path": "requirements.lock",
            "environment_lock_sha256": env_lock_sha,
            "python_version": py_ver,
            "platform_contract": platform_versions,
        }

    def compute_git_repository_provenance(self) -> Dict[str, Any]:
        """Computes Git repository commit, tree hash, and working tree clean status."""
        try:
            commit_sha = subprocess.check_output(
                ["git", "rev-parse", "HEAD"],
                cwd=self.repo_root,
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
            tree_sha = subprocess.check_output(
                ["git", "rev-parse", "HEAD^{tree}"],
                cwd=self.repo_root,
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
            status_out = subprocess.check_output(
                ["git", "status", "--porcelain"],
                cwd=self.repo_root,
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()
            working_tree_clean = (len(status_out) == 0)
        except Exception:
            commit_sha = "UNAVAILABLE"
            tree_sha = "UNAVAILABLE"
            working_tree_clean = False

        return {
            "repository_commit_sha": commit_sha,
            "repository_tree_sha": tree_sha,
            "working_tree_clean": working_tree_clean,
        }

    def build_full_runtime_manifest(self) -> Dict[str, Any]:
        """Builds the complete 4-bundle runtime manifest."""
        stage1_bundle = self.build_stage1_runtime_bundle()
        fast_bundle = self.build_fast_runtime_bundle()
        reporter_bundle = self.build_reporter_runtime_bundle()
        env_contract = self.compute_environment_contract()
        git_prov = self.compute_git_repository_provenance()

        policy_file = self.repo_root / "config" / "policies" / "fast_scoring_v2_1_1.json"
        if not policy_file.is_file():
            raise FileNotFoundError(f"Policy file missing: {policy_file}")
        policy_payload_sha256 = compute_canonical_json_sha256(policy_file)

        release_dict = {
            "schema_version": RUNTIME_MANIFEST_SCHEMA_VERSION,
            "stage1_runtime_hash": stage1_bundle["bundle_hash"],
            "fast_runtime_hash": fast_bundle["bundle_hash"],
            "reporter_runtime_hash": reporter_bundle["bundle_hash"],
            "environment_lock_sha256": env_contract["environment_lock_sha256"],
            "policy_payload_sha256": policy_payload_sha256,
        }
        data_fast_release_hash = hashlib.sha256(
            json.dumps(release_dict, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

        return {
            "schema_version": RUNTIME_MANIFEST_SCHEMA_VERSION,
            "stage1_runtime_hash": stage1_bundle["bundle_hash"],
            "fast_runtime_hash": fast_bundle["bundle_hash"],
            "reporter_runtime_hash": reporter_bundle["bundle_hash"],
            "data_fast_release_hash": data_fast_release_hash,
            "runtime_bundle_hash": HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH,
            "runtime_bundle_hash_role": HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH_ROLE,
            "environment_contract": env_contract,
            "git_provenance": git_prov,
            "bundles": {
                "stage1_runtime": stage1_bundle,
                "fast_runtime": fast_bundle,
                "reporter_runtime": reporter_bundle,
            },
        }

    def verify_runtime_manifest_integrity(self, manifest: Dict[str, Any]) -> Dict[str, Any]:
        """Verifies on-disk files against the manifest in fail-closed mode.

        Raises RuntimeManifestIntegrityError if any discrepancy is detected.
        """
        if not isinstance(manifest, dict):
            raise RuntimeManifestIntegrityError("Manifest must be a dictionary")

        if manifest.get("schema_version") != RUNTIME_MANIFEST_SCHEMA_VERSION:
            raise RuntimeManifestIntegrityError(f"Unsupported schema version: {manifest.get('schema_version')}")

        if manifest.get("runtime_bundle_hash") != HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH:
            raise RuntimeManifestIntegrityError(
                f"Invalid runtime_bundle_hash: expected {HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH}, got {manifest.get('runtime_bundle_hash')}"
            )

        env_contract = manifest.get("environment_contract")
        if not isinstance(env_contract, dict):
            raise RuntimeManifestIntegrityError("Missing environment_contract in manifest")

        lock_file = self.repo_root / env_contract.get("environment_lock_path", "requirements.lock")
        if not lock_file.is_file():
            raise RuntimeManifestIntegrityError(f"Environment lockfile missing: {lock_file}")
        cur_lock_sha = hashlib.sha256(lock_file.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        if cur_lock_sha != env_contract.get("environment_lock_sha256"):
            raise RuntimeManifestIntegrityError(
                f"Environment lockfile SHA-256 mismatch: recorded {env_contract.get('environment_lock_sha256')}, actual {cur_lock_sha}"
            )

        bundles = manifest.get("bundles")
        if not isinstance(bundles, dict):
            raise RuntimeManifestIntegrityError("Missing bundles in manifest")

        for b_name in ("stage1_runtime", "fast_runtime", "reporter_runtime"):
            b_dict = bundles.get(b_name)
            if not isinstance(b_dict, dict):
                raise RuntimeManifestIntegrityError(f"Bundle {b_name} missing from manifest")

            recorded_top_hash = manifest.get(f"{b_name}_hash")
            if recorded_top_hash != b_dict.get("bundle_hash"):
                raise RuntimeManifestIntegrityError(
                    f"Mismatch between top-level {b_name}_hash and bundle's bundle_hash"
                )

            files_list = b_dict.get("files")
            if not isinstance(files_list, list):
                raise RuntimeManifestIntegrityError(f"Bundle {b_name} missing files list")

            recomputed_files = []
            for file_entry in files_list:
                rel_p = file_entry.get("relative_posix_path")
                if not rel_p:
                    raise RuntimeManifestIntegrityError(f"File entry in {b_name} missing relative_posix_path")
                abs_p = self.repo_root / rel_p
                if not abs_p.is_file():
                    raise RuntimeManifestIntegrityError(f"Tracked bundle file missing on disk: {rel_p}")

                actual_hashes = compute_raw_file_hashes(abs_p, self.repo_root)
                if actual_hashes["source_file_sha256"] != file_entry.get("source_file_sha256"):
                    raise RuntimeManifestIntegrityError(
                        f"File SHA-256 mismatch for {rel_p}: recorded {file_entry.get('source_file_sha256')}, actual {actual_hashes['source_file_sha256']}"
                    )
                if actual_hashes["git_blob_sha"] != file_entry.get("git_blob_sha"):
                    raise RuntimeManifestIntegrityError(
                        f"Git blob SHA mismatch for {rel_p}: recorded {file_entry.get('git_blob_sha')}, actual {actual_hashes['git_blob_sha']}"
                    )
                if actual_hashes["size_bytes"] != file_entry.get("size_bytes"):
                    raise RuntimeManifestIntegrityError(
                        f"Size mismatch for {rel_p}: recorded {file_entry.get('size_bytes')}, actual {actual_hashes['size_bytes']}"
                    )
                recomputed_files.append(actual_hashes)

            recalc_bundle_dict = {
                "bundle_name": b_dict.get("bundle_name"),
                "schema_version": b_dict.get("schema_version"),
                "root_entrypoints": b_dict.get("root_entrypoints"),
                "files": sorted(recomputed_files, key=lambda f: f["relative_posix_path"]),
            }
            recalc_canon = json.dumps(recalc_bundle_dict, sort_keys=True, separators=(",", ":")).encode("utf-8")
            recalc_bundle_hash = hashlib.sha256(recalc_canon).hexdigest()
            if recalc_bundle_hash != b_dict.get("bundle_hash"):
                raise RuntimeManifestIntegrityError(
                    f"Bundle {b_name} hash mismatch: recorded {b_dict.get('bundle_hash')}, actual {recalc_bundle_hash}"
                )

        policy_file = self.repo_root / "config" / "policies" / "fast_scoring_v2_1_1.json"
        if not policy_file.is_file():
            raise RuntimeManifestIntegrityError(f"Policy file missing: {policy_file}")
        actual_policy_payload_sha = compute_canonical_json_sha256(policy_file)

        release_dict = {
            "schema_version": RUNTIME_MANIFEST_SCHEMA_VERSION,
            "stage1_runtime_hash": manifest.get("stage1_runtime_hash"),
            "fast_runtime_hash": manifest.get("fast_runtime_hash"),
            "reporter_runtime_hash": manifest.get("reporter_runtime_hash"),
            "environment_lock_sha256": cur_lock_sha,
            "policy_payload_sha256": actual_policy_payload_sha,
        }
        recalc_release_hash = hashlib.sha256(
            json.dumps(release_dict, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

        if recalc_release_hash != manifest.get("data_fast_release_hash"):
            raise RuntimeManifestIntegrityError(
                f"Release hash mismatch: recorded {manifest.get('data_fast_release_hash')}, actual {recalc_release_hash}"
            )

        return {
            "verified": True,
            "recalculated_release_hash": recalc_release_hash,
            "bundles_verified": ["stage1_runtime", "fast_runtime", "reporter_runtime"],
        }
