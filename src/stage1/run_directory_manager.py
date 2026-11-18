# -*- coding: utf-8 -*-
"""Run Directory Manager and Run Isolation Governance.

Manages isolated per-run staging directories, fail-closed historical run protection,
content-addressed snapshot and input/output hash resolution, and canonical
run_manifest.json assembly per DEC-20261025-037.
"""

import os
import shutil
import hashlib
import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional, Tuple

logger = logging.getLogger(__name__)


class HistoricalRunMutationError(RuntimeError):
    """Raised when an operation attempts to mutate or overwrite a finalized historical run."""
    pass


class RunDirectoryManager:
    """Manages directory-level isolation and fail-closed protections for FAST runs."""

    FINALIZED_MARKERS = (
        "company_scores.json",
        "screen_and_score_execution_manifest.json",
        "run_manifest.json",
    )

    @classmethod
    def is_finalized_run_dir(cls, run_dir: str) -> bool:
        """Returns True if run_dir exists and contains any finalized run marker."""
        if not run_dir or not os.path.exists(run_dir):
            return False
        if not os.path.isdir(run_dir):
            return False
        for marker in cls.FINALIZED_MARKERS:
            if os.path.exists(os.path.join(run_dir, marker)):
                return True
        return False

    @classmethod
    def assert_not_finalized(cls, run_dir: str, allow_overwrite: bool = False) -> None:
        """Enforces fail-closed protection against mutating or overwriting finalized runs.

        Raises HistoricalRunMutationError if run_dir is finalized and allow_overwrite is False,
        or if run_dir resides in data/runs/ and is finalized (protected permanently).
        """
        if not run_dir:
            return

        abs_path = os.path.abspath(run_dir)
        norm_path = os.path.normpath(abs_path).replace("\\", "/")

        is_data_runs = "/data/runs" in norm_path or norm_path.endswith("/data/runs")
        is_finalized = cls.is_finalized_run_dir(abs_path)

        # Permanent historical protection: directories in data/runs can never be targeted or overwritten
        if is_data_runs:
            raise HistoricalRunMutationError(
                f"HISTORICAL_RUN_OVERWRITE_PROHIBITED: Direct mutation or targeting of data/runs/ is prohibited: {run_dir}"
            )

        if not allow_overwrite and is_finalized:
            raise HistoricalRunMutationError(
                f"HISTORICAL_RUN_OVERWRITE_PROHIBITED: Cannot overwrite finalized run directory: {run_dir}"
            )

    @classmethod
    def prepare_isolated_staging_dir(
        cls, output_dir: str, allow_overwrite: bool = False
    ) -> Dict[str, str]:
        """Prepares isolated staging directory and internal staging subdirectories."""
        cls.assert_not_finalized(output_dir, allow_overwrite=allow_overwrite)

        abs_output_dir = os.path.abspath(output_dir)
        staging_dir = abs_output_dir.rstrip("/\\") + ".staging"

        adapter_staging_dir = os.path.join(staging_dir, "adapter_staging")
        builder_staging_dir = os.path.join(staging_dir, "builder_staging")

        if os.path.exists(staging_dir):
            shutil.rmtree(staging_dir, ignore_errors=True)

        os.makedirs(adapter_staging_dir, exist_ok=True)
        os.makedirs(builder_staging_dir, exist_ok=True)

        return {
            "output_dir": abs_output_dir,
            "staging_dir": staging_dir,
            "adapter_staging_dir": adapter_staging_dir,
            "builder_staging_dir": builder_staging_dir,
        }

    @classmethod
    def cleanup_internal_staging(cls, staging_dir: str) -> None:
        """Removes internal adapter_staging and builder_staging subdirectories."""
        if not staging_dir or not os.path.exists(staging_dir):
            return
        for sub in ("adapter_staging", "builder_staging"):
            p = os.path.join(staging_dir, sub)
            if os.path.exists(p):
                shutil.rmtree(p, ignore_errors=True)

    @classmethod
    def promote_staging_to_output(
        cls, staging_dir: str, output_dir: str, allow_overwrite: bool = False
    ) -> None:
        """Atomically promotes staging_dir to output_dir after internal cleanup."""
        cls.assert_not_finalized(output_dir, allow_overwrite=allow_overwrite)
        cls.cleanup_internal_staging(staging_dir)

        abs_output_dir = os.path.abspath(output_dir)
        parent_dir = os.path.dirname(abs_output_dir)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        if os.path.exists(abs_output_dir):
            if allow_overwrite:
                shutil.rmtree(abs_output_dir)
            else:
                raise HistoricalRunMutationError(
                    f"HISTORICAL_RUN_OVERWRITE_PROHIBITED: Destination directory exists: {output_dir}"
                )

        shutil.move(staging_dir, abs_output_dir)

    @classmethod
    def resolve_snapshot_hashes(
        cls,
        federales_dir: str,
        preliminary_parquet_sha256: str = "",
        data_cutoff: Optional[str] = None,
    ) -> Dict[str, Optional[str]]:
        """Resolves content-addressed hashes for SEC, Universe, and Market snapshots."""
        sec_hash = None
        market_hash = None
        universe_hash = None

        h3a_manifest_path = os.path.join(
            federales_dir, "governance", "h3a_snapshot_independence_manifest.json"
        )
        if os.path.exists(h3a_manifest_path):
            try:
                with open(h3a_manifest_path, "r", encoding="utf-8") as f:
                    h3a_data = json.load(f)
                for item in h3a_data.get("representative_snapshots", []):
                    snap_id = item.get("snapshot_id", "")
                    if snap_id == "SNP_SEC_EDGAR_COMPANYFACTS":
                        sec_hash = item.get("content_sha256")
                    elif "SNP_MARKET_DATA" in snap_id and not market_hash:
                        market_hash = item.get("content_sha256")
                    elif "UNIVERSE" in snap_id and not universe_hash:
                        universe_hash = item.get("content_sha256")
            except Exception as e:
                logger.warning(f"Failed to read h3a manifest: {e}")

        # Fallback for SEC facts if not found in manifest or custom
        facts_zip = os.path.join(federales_dir, "data", "sec_edgar", "companyfacts.zip")
        if not sec_hash and os.path.exists(facts_zip):
            try:
                if os.path.getsize(facts_zip) < 50 * 1024 * 1024:
                    with open(facts_zip, "rb") as f:
                        sec_hash = hashlib.sha256(f.read()).hexdigest()
            except Exception:
                pass

        # Fallback for universe snapshot
        tickers_snap = os.path.join(
            federales_dir, "data", "security_master", "sec_company_tickers_snapshot.json"
        )
        if os.path.exists(tickers_snap):
            try:
                with open(tickers_snap, "rb") as f:
                    universe_hash = hashlib.sha256(f.read()).hexdigest()
            except Exception:
                pass

        if not universe_hash:
            sec_master_snap = os.path.join(
                federales_dir, "data", "security_master", "sec_security_master_snapshot_v1.json"
            )
            if os.path.exists(sec_master_snap):
                try:
                    with open(sec_master_snap, "rb") as f:
                        universe_hash = hashlib.sha256(f.read()).hexdigest()
                except Exception:
                    pass

        # Cutoff-specific overrides when explicit data_cutoff is provided (WP-H8B)
        if data_cutoff:
            cutoff_iso = str(data_cutoff)[:10]
            univ_cutoff_path = os.path.join(
                federales_dir, "data", "universe", f"universe_snapshot_{cutoff_iso}.json"
            )
            if os.path.exists(univ_cutoff_path):
                try:
                    h_u = hashlib.sha256()
                    with open(univ_cutoff_path, "rb") as f:
                        while chunk := f.read(65536):
                            h_u.update(chunk)
                    universe_hash = h_u.hexdigest()
                except Exception as e:
                    logger.warning(f"Failed to hash cutoff universe snapshot {univ_cutoff_path}: {e}")

            mkt_cutoff_path = os.path.join(
                federales_dir,
                "data",
                "market_data",
                f"preliminary_market_data_snapshot_{cutoff_iso}.parquet",
            )
            if os.path.exists(mkt_cutoff_path):
                try:
                    h_m = hashlib.sha256()
                    with open(mkt_cutoff_path, "rb") as f:
                        while chunk := f.read(65536):
                            h_m.update(chunk)
                    market_hash = h_m.hexdigest()
                except Exception as e:
                    logger.warning(f"Failed to hash cutoff market snapshot {mkt_cutoff_path}: {e}")

        # Fallback for market snapshot
        if not market_hash:
            market_hash = preliminary_parquet_sha256 or None

        return {
            "sec_snapshot_sha256": sec_hash,
            "universe_snapshot_sha256": universe_hash,
            "market_snapshot_sha256": market_hash,
        }

    @classmethod
    def compute_runtime_source_manifest(cls, federales_dir: str) -> Dict[str, Any]:
        """Deterministically collects and hashes runtime source modules.

        Collects all .py files under src/stage1, src/engine, src/reporting,
        and scripts/run_company_score_from_parquet.py.
        Computes both exact raw on-disk SHA-256 and LF-normalized SHA-256
        for cross-platform reproducibility.
        """
        tracked_dirs = [
            os.path.join(federales_dir, "src", "stage1"),
            os.path.join(federales_dir, "src", "engine"),
            os.path.join(federales_dir, "src", "reporting"),
        ]
        tracked_files = [
            os.path.join(federales_dir, "scripts", "run_company_score_from_parquet.py")
        ]

        file_list: List[str] = []
        for d in tracked_dirs:
            if os.path.exists(d):
                for root, _, files in os.walk(d):
                    for f in sorted(files):
                        if f.endswith(".py"):
                            file_list.append(os.path.join(root, f))
        for tf in tracked_files:
            if os.path.exists(tf):
                file_list.append(tf)

        module_map: Dict[str, Dict[str, str]] = {}
        for fpath in sorted(file_list):
            rel_path = os.path.relpath(fpath, federales_dir).replace("\\", "/")
            try:
                with open(fpath, "rb") as f:
                    raw_bytes = f.read()
                raw_sha256 = hashlib.sha256(raw_bytes).hexdigest()
                lf_bytes = raw_bytes.replace(b"\r\n", b"\n")
                lf_sha256 = hashlib.sha256(lf_bytes).hexdigest()
                module_map[rel_path] = {
                    "raw_file_sha256": raw_sha256,
                    "lf_normalized_sha256": lf_sha256,
                }
            except Exception as e:
                logger.warning(f"Failed to read/hash runtime source {fpath}: {e}")

        tree_raw_hasher = hashlib.sha256()
        tree_lf_hasher = hashlib.sha256()
        for rel_posix in sorted(module_map.keys()):
            entry = module_map[rel_posix]
            tree_raw_hasher.update(f"{rel_posix}:{entry['raw_file_sha256']}\n".encode("utf-8"))
            tree_lf_hasher.update(f"{rel_posix}:{entry['lf_normalized_sha256']}\n".encode("utf-8"))

        return {
            "runtime_source_tree_sha256": tree_raw_hasher.hexdigest(),
            "runtime_source_tree_lf_sha256": tree_lf_hasher.hexdigest(),
            "tracked_module_count": len(module_map),
            "module_sha256_map": module_map,
        }

    @classmethod
    def resolve_effective_market_cutoff(
        cls,
        federales_dir: str,
        market_parquet_path: Optional[str] = None,
        data_cutoff: Optional[str] = None,
    ) -> Optional[str]:
        """Inspects market parquet data to return max internal 'data_cutoff' string[:10].

        Never relies on filename timestamps (such as 2026-09-26) over internal 'data_cutoff'.
        """
        if not market_parquet_path and data_cutoff:
            cutoff_iso = str(data_cutoff)[:10]
            cutoff_mkt_path = os.path.join(
                federales_dir,
                "data",
                "market_data",
                f"preliminary_market_data_snapshot_{cutoff_iso}.parquet",
            )
            if os.path.exists(cutoff_mkt_path):
                market_parquet_path = cutoff_mkt_path

        if not market_parquet_path:
            market_parquet_path = os.path.join(
                federales_dir, "data", "market_data", "preliminary_market_data_snapshot_2026-09-08.parquet"
            )

        if not os.path.exists(market_parquet_path):
            return None

        try:
            import pyarrow.parquet as pq
            tbl = pq.read_table(market_parquet_path, columns=["data_cutoff"])
            cutoffs = [str(val)[:10] for val in tbl["data_cutoff"].to_pylist() if val is not None]
            if cutoffs:
                return max(cutoffs)
        except Exception as e:
            logger.warning(f"Failed to resolve market cutoff from {market_parquet_path}: {e}")

        return None

    @classmethod
    def build_distress_snapshot_provenance(
        cls,
        distress_snapshot_path: str,
        data_cutoff: str = "",
        federales_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Builds deterministic cutoff provenance metadata for a distress evidence snapshot."""
        from pathlib import Path
        from src.engine.runtime_manifest_builder import compute_canonical_json_sha256

        base_dir = os.path.abspath(
            federales_dir or os.path.join(os.path.dirname(__file__), "..", "..")
        )
        abs_snap = os.path.abspath(distress_snapshot_path)
        try:
            rel_snap = Path(abs_snap).resolve().relative_to(Path(base_dir).resolve()).as_posix()
        except Exception:
            rel_snap = abs_snap.replace("\\", "/")

        if not os.path.isfile(abs_snap):
            return {
                "snapshot_path": rel_snap,
                "snapshot_exists": False,
                "snapshot_raw_file_sha256": None,
                "snapshot_canonical_sha256": None,
                "effective_cutoff": str(data_cutoff)[:10] if data_cutoff else None,
                "cutoff_derivation_mode": "SNAPSHOT_MISSING",
                "max_evidence_date_included": None,
                "artifact_authority": "MISSING",
                "governance_mandate": None,
                "parent_snapshot_path": None,
                "parent_snapshot_raw_sha256": None,
                "post_cutoff_signals_excluded_count": None,
                "post_cutoff_signals_remaining_count": None,
                "entities_count": 0,
                "signals_count": 0,
            }

        with open(abs_snap, "rb") as f:
            raw_sha = hashlib.sha256(f.read()).hexdigest()
        canon_sha = compute_canonical_json_sha256(Path(abs_snap))

        with open(abs_snap, "r", encoding="utf-8") as f:
            snap_data = json.load(f)

        entities = snap_data.get("entities", {})
        signal_dates: List[str] = []
        for ent in entities.values():
            if not isinstance(ent, dict):
                continue
            for sig in ent.get("signals", []) or []:
                if isinstance(sig, dict):
                    dt = str(sig.get("filed_at") or sig.get("filing_date") or sig.get("date") or "")[:10]
                    if dt:
                        signal_dates.append(dt)

        explicit_dc = str(snap_data.get("data_cutoff") or "")[:10]
        explicit_max = str(snap_data.get("max_signal_filed_at_observed") or "")[:10]
        observed_max = max(signal_dates) if signal_dates else ""
        max_evidence_date = explicit_max or observed_max or None
        effective_cutoff = explicit_dc or max_evidence_date or (str(data_cutoff)[:10] if data_cutoff else "")

        if explicit_dc and explicit_max:
            derivation_mode = "EXPLICIT_SNAPSHOT_DATA_CUTOFF_AND_MAX_SIGNAL_FILED_AT"
        elif explicit_dc:
            derivation_mode = "EXPLICIT_SNAPSHOT_DATA_CUTOFF"
        else:
            derivation_mode = "MAX_SIGNAL_FILED_AT_OBSERVED"

        bname = os.path.basename(abs_snap)
        is_sealed_cutoff = bool(explicit_dc and bname == f"distress_evidence_snapshot_{explicit_dc}.json")
        if is_sealed_cutoff:
            authority = "SEALED_CUTOFF_SNAPSHOT"
        elif "v2" in bname:
            authority = "BASELINE_V2_SNAPSHOT"
        else:
            authority = "SNAPSHOT_ARTIFACT"

        remaining_post = sum(1 for dt in signal_dates if effective_cutoff and dt > effective_cutoff)

        parent_rel: Optional[str] = None
        parent_raw_sha: Optional[str] = None
        excluded_post: Optional[int] = None
        default_v2 = os.path.join(base_dir, "data", "sec_edgar", "distress_evidence_snapshot_v2.json")
        if is_sealed_cutoff and os.path.isfile(default_v2) and os.path.abspath(default_v2) != abs_snap:
            parent_rel = "data/sec_edgar/distress_evidence_snapshot_v2.json"
            with open(default_v2, "rb") as pf:
                parent_raw_sha = hashlib.sha256(pf.read()).hexdigest()
            with open(default_v2, "r", encoding="utf-8") as pf:
                p_data = json.load(pf)
            p_excluded = 0
            for p_ent in p_data.get("entities", {}).values():
                if not isinstance(p_ent, dict):
                    continue
                for p_sig in p_ent.get("signals", []) or []:
                    if isinstance(p_sig, dict):
                        p_dt = str(p_sig.get("filed_at") or p_sig.get("filing_date") or p_sig.get("date") or "")[:10]
                        if effective_cutoff and p_dt > effective_cutoff:
                            p_excluded += 1
            excluded_post = p_excluded

        return {
            "snapshot_path": rel_snap,
            "snapshot_raw_file_sha256": raw_sha,
            "snapshot_canonical_sha256": canon_sha,
            "snapshot_declared_sha256": snap_data.get("snapshot_sha256"),
            "effective_cutoff": effective_cutoff,
            "cutoff_derivation_mode": derivation_mode,
            "max_evidence_date_included": max_evidence_date,
            "artifact_authority": authority,
            "governance_mandate": snap_data.get("governance_mandate"),
            "parent_snapshot_path": parent_rel,
            "parent_snapshot_raw_sha256": parent_raw_sha,
            "post_cutoff_signals_excluded_count": excluded_post,
            "post_cutoff_signals_remaining_count": remaining_post,
            "entities_count": len(entities),
            "signals_count": len(signal_dates),
        }

    @classmethod
    def build_run_manifest(
        cls,
        run_id: str,
        data_cutoff: str,
        policy_version: str,
        strategy_id: str,
        primary_weight_set: str,
        snapshot_hashes: Dict[str, Optional[str]],
        input_hashes: Dict[str, Optional[str]],
        output_hashes: Dict[str, Optional[str]],
        population_reconciliation: Dict[str, Any],
        offline_isolation_enforced: bool = True,
        raw_sec_access_during_fast_scoring: bool = False,
        run_class: str = "DIAGNOSTIC",
        max_effective_input_date: Optional[str] = None,
        runtime_provenance: Optional[Dict[str, Any]] = None,
        known_methodological_limitations: Optional[Any] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
        execution_classification: Optional[Dict[str, Any]] = None,
        distress_snapshot_provenance: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Builds canonical run_manifest.json dictionary."""
        from src.engine.runtime_manifest_builder import (
            HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH,
            HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH_ROLE,
        )

        manifest = {
            "artifact_id": "fast_run_isolation_manifest",
            "manifest_version": "1.0.0",
            "governance_mandate": "DEC-20261025-037",
            "run_id": run_id,
            "run_class": run_class,
            "data_cutoff": data_cutoff,
            "max_effective_input_date": max_effective_input_date if max_effective_input_date is not None else data_cutoff[:10],
            "policy_version": policy_version,
            "strategy_id": strategy_id,
            "primary_weight_set": primary_weight_set,
            "offline_isolation_enforced": offline_isolation_enforced,
            "raw_sec_access_during_fast_scoring": raw_sec_access_during_fast_scoring,
            "snapshot_hashes": snapshot_hashes,
            "input_hashes": input_hashes,
            "output_hashes": output_hashes,
            "population_reconciliation": population_reconciliation,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
        }

        # Historical declarative bundle compatibility anchor
        manifest["runtime_bundle_hash"] = (
            (runtime_provenance or {}).get("runtime_bundle_hash")
            or HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH
        )
        manifest["runtime_bundle_hash_role"] = (
            (runtime_provenance or {}).get("runtime_bundle_hash_role")
            or HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH_ROLE
        )

        if runtime_provenance is not None:
            manifest["runtime_provenance"] = runtime_provenance
            # Propagate 4 bundle hashes and lockfile into input_hashes
            for b_key in (
                "stage1_runtime_hash",
                "fast_runtime_hash",
                "reporter_runtime_hash",
                "data_fast_release_hash",
                "environment_lock_sha256",
            ):
                if b_key in runtime_provenance and b_key not in input_hashes:
                    input_hashes[b_key] = runtime_provenance[b_key]
            if "runtime_bundle_sha256" not in input_hashes:
                input_hashes["runtime_bundle_sha256"] = runtime_provenance.get(
                    "runtime_bundle_hash", HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH
                )

        if execution_classification is not None:
            manifest["execution_classification"] = execution_classification
        if distress_snapshot_provenance is not None:
            manifest["distress_snapshot_provenance"] = distress_snapshot_provenance
        if known_methodological_limitations is not None:
            manifest["known_methodological_limitations"] = known_methodological_limitations
        if extra_metadata:
            manifest.update(extra_metadata)
        return manifest

    @classmethod
    def finalize_run(
        cls,
        staging_dir: str,
        output_dir: str,
        run_id: str,
        data_cutoff: str,
        policy_version: str,
        strategy_id: str,
        primary_weight_set: str,
        snapshot_hashes: Dict[str, Optional[str]],
        input_hashes: Dict[str, Optional[str]],
        output_hashes: Dict[str, Optional[str]],
        population_reconciliation: Dict[str, Any],
        offline_isolation_enforced: bool = True,
        raw_sec_access_during_fast_scoring: bool = False,
        run_class: str = "DIAGNOSTIC",
        max_effective_input_date: Optional[str] = None,
        runtime_provenance: Optional[Dict[str, Any]] = None,
        execution_classification: Optional[Dict[str, Any]] = None,
        known_methodological_limitations: Optional[Any] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
        distress_snapshot_provenance: Optional[Dict[str, Any]] = None,
        allow_overwrite: bool = False,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Finalizes run directory by assembling run_manifest.json, cleaning staging, and promoting."""
        from pathlib import Path
        from src.engine.runtime_manifest_builder import (
            RuntimeManifestBuilder,
            HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH,
            HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH_ROLE,
        )

        if runtime_provenance is None:
            federales_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
            rt_builder = RuntimeManifestBuilder(Path(federales_dir))
            full_rt = rt_builder.build_full_runtime_manifest()
            rt_builder.verify_runtime_manifest_integrity(full_rt)
            runtime_provenance = {
                "schema_version": full_rt["schema_version"],
                "stage1_runtime_hash": full_rt["stage1_runtime_hash"],
                "fast_runtime_hash": full_rt["fast_runtime_hash"],
                "reporter_runtime_hash": full_rt["reporter_runtime_hash"],
                "data_fast_release_hash": full_rt["data_fast_release_hash"],
                "environment_lock_sha256": full_rt["environment_contract"]["environment_lock_sha256"],
                "python_version": full_rt["environment_contract"]["python_version"],
                "platform_contract": full_rt["environment_contract"]["platform_contract"],
                "repository_commit_sha": full_rt["git_provenance"]["repository_commit_sha"],
                "repository_tree_sha": full_rt["git_provenance"]["repository_tree_sha"],
                "working_tree_clean": full_rt["git_provenance"]["working_tree_clean"],
                "runtime_bundle_hash": HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH,
                "runtime_bundle_hash_role": HISTORICAL_DECLARATIVE_RUNTIME_BUNDLE_HASH_ROLE,
            }

        if execution_classification is None:
            execution_classification = {
                "execution_type": "OFFLINE_SELF_CONTAINED_FAST_SCORING",
                "input_mode": "SELF_CONTAINED_FAST_INPUT_PARQUET",
                "network_access": "DISABLED_OFFLINE",
                "offline_isolation_enforced": bool(offline_isolation_enforced),
                "real_sec_download": False,
                "effective_data_cutoff": data_cutoff[:10],
                "effective_market_cutoff": data_cutoff[:10],
            }

        manifest_data = cls.build_run_manifest(
            run_id=run_id,
            data_cutoff=data_cutoff,
            policy_version=policy_version,
            strategy_id=strategy_id,
            primary_weight_set=primary_weight_set,
            snapshot_hashes=snapshot_hashes,
            input_hashes=input_hashes,
            output_hashes=output_hashes,
            population_reconciliation=population_reconciliation,
            offline_isolation_enforced=offline_isolation_enforced,
            raw_sec_access_during_fast_scoring=raw_sec_access_during_fast_scoring,
            run_class=run_class,
            max_effective_input_date=max_effective_input_date,
            runtime_provenance=runtime_provenance,
            known_methodological_limitations=known_methodological_limitations,
            extra_metadata=extra_metadata,
            execution_classification=execution_classification,
            distress_snapshot_provenance=distress_snapshot_provenance,
        )

        run_manifest_file = os.path.join(staging_dir, "run_manifest.json")
        with open(run_manifest_file, "w", encoding="utf-8") as f:
            json.dump(manifest_data, f, indent=2)
        logger.info(f"Persisted Run Manifest: {run_manifest_file}")

        cls.cleanup_internal_staging(staging_dir)

        if not dry_run:
            if os.path.abspath(staging_dir) != os.path.abspath(output_dir):
                cls.promote_staging_to_output(
                    staging_dir=staging_dir, output_dir=output_dir, allow_overwrite=allow_overwrite
                )

        return manifest_data
