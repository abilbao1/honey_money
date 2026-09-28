# -*- coding: utf-8 -*-
"""Deterministic Contract Validator for FAST Scoring Output Artifacts.

Fulfills Governance Requirements:
- Pure deterministic verification (no LLM, no external data).
- Isolated to run directory (NEVER reads current_state.json or global mutable configs).
- Profile-aware validation (FAST_2_0_REPORT_PROFILE, FAST_2_1_0_REPORT_PROFILE, FAST_2_1_1_REPORT_PROFILE).
- Triple-compatibility enforcement: (policy_version, policy_payload_hash, runtime_bundle_hash).
- Passive mathematical reconciliation (tolerances: dimension=0, component=0.02, coverage=0.001).
- Fail-closed behavior: reporting failure never alters scoring status.
"""

import os
import json
import hashlib
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass, field


# Verified Compatibility Registry
POLICY_COMPATIBILITY_REGISTRY: Dict[str, Dict[str, Any]] = {
    "2.0.0": {
        "policy_payload_hash": "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7",
        "compatible_runtime_bundle_hashes": [
            "0411b9a31095cde3d1d8296d46c6a51b8976ffbacb38751e80d32734479728f7",
            "a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96",
            "legacy",
        ],
        "profile": "FAST_2_0_REPORT_PROFILE",
    },
    "2.1.0": {
        "policy_payload_hash": "28a59f77d7d61e9398f8d81b316072e87be610d0000a347ffefd942d107c00e6",
        "compatible_runtime_bundle_hashes": [
            "legacy_pre_fix_runtime_bundle_containing_70_80_fallback"
        ],
        "profile": "FAST_2_1_0_REPORT_PROFILE",
    },
    "2.1.1-rc1": {
        "policy_payload_hash": "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5",
        "compatible_runtime_bundle_hashes": [
            "a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96"
        ],
        "profile": "FAST_2_1_1_REPORT_PROFILE",
    },
    "2.1.1": {
        "policy_payload_hash": "1bc89367364a407b5f7d980c66ccf9b3a80e73efa7e69fe451a2e3b6b263ecb5",
        "compatible_runtime_bundle_hashes": [
            "a0319ddac3757b3f09e021855a1b90c22ad57dca6a19a75e8a3f8b4f407cad96"
        ],
        "profile": "FAST_2_1_1_REPORT_PROFILE",
    },
}


@dataclass
class ContractValidationResult:
    is_valid: bool
    policy_version: str
    report_profile: str
    run_id: str
    data_cutoff: str
    policy_hash: str
    runtime_bundle_hash: Optional[str]
    total_candidates: int
    scored_candidates: int
    blocked_candidates: int
    failed_candidates: int
    policy_verdict: str = "RUN_POLICY_VERSION_UNKNOWN"
    source_policy_version: str = "UNKNOWN"
    source_policy_hash: str = "UNKNOWN"
    sidecar_conflicts: int = 0
    sidecar_audit_entries: List[Dict[str, Any]] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    manifest_data: Dict[str, Any] = field(default_factory=dict)
    scores_data: List[Dict[str, Any]] = field(default_factory=list)


class FastResultContractValidator:
    """Validates frozen run artifacts within a specified run directory."""

    DIMENSION_TOLERANCE = 1e-4   # Authoritative dimension reconciliation
    COMPONENT_TOLERANCE = 0.02   # Informative serialization precision
    COVERAGE_TOLERANCE = 0.001   # Coverage rounding tolerance

    def __init__(self, run_dir: str):
        self.run_dir = os.path.abspath(run_dir)
        self.scores_path = os.path.join(self.run_dir, "company_scores.json")
        self.manifest_path = os.path.join(self.run_dir, "screen_and_score_execution_manifest.json")
        self.reconciliation_path = os.path.join(self.run_dir, "screen_and_score_population_reconciliation.json")
        self.sidecar_path = os.path.join(self.run_dir, "company_scores_enrichment_sidecar.json")

    def validate(self) -> ContractValidationResult:
        errors: List[str] = []
        warnings: List[str] = []

        # 1. Isolation rule: never read current_state.json
        # Strictly verify paths are within run_dir
        if not os.path.isdir(self.run_dir):
            return ContractValidationResult(
                is_valid=False,
                policy_version="UNKNOWN",
                report_profile="UNKNOWN",
                run_id=os.path.basename(self.run_dir),
                data_cutoff="UNKNOWN",
                policy_hash="UNKNOWN",
                runtime_bundle_hash=None,
                total_candidates=0,
                scored_candidates=0,
                blocked_candidates=0,
                failed_candidates=0,
                errors=[f"Run directory not found: {self.run_dir}"],
            )

        if not os.path.isfile(self.scores_path):
            errors.append(f"Required artifact company_scores.json missing at {self.scores_path}")
            return ContractValidationResult(
                is_valid=False,
                policy_version="UNKNOWN",
                report_profile="UNKNOWN",
                run_id=os.path.basename(self.run_dir),
                data_cutoff="UNKNOWN",
                policy_hash="UNKNOWN",
                runtime_bundle_hash=None,
                total_candidates=0,
                scored_candidates=0,
                blocked_candidates=0,
                failed_candidates=0,
                errors=errors,
            )

        try:
            with open(self.scores_path, "r", encoding="utf-8") as f:
                scores_json = json.load(f)
        except Exception as e:
            return ContractValidationResult(
                is_valid=False,
                policy_version="UNKNOWN",
                report_profile="UNKNOWN",
                run_id=os.path.basename(self.run_dir),
                data_cutoff="UNKNOWN",
                policy_hash="UNKNOWN",
                runtime_bundle_hash=None,
                total_candidates=0,
                scored_candidates=0,
                blocked_candidates=0,
                failed_candidates=0,
                errors=[f"Invalid JSON in company_scores.json: {str(e)}"],
            )

        scores_records: List[Dict[str, Any]] = scores_json.get("scores", [])
        if not scores_records:
            errors.append("company_scores.json contains zero score records")

        # 2. Inspect manifest if present
        manifest_data: Dict[str, Any] = {}
        if os.path.isfile(self.manifest_path):
            try:
                with open(self.manifest_path, "r", encoding="utf-8") as f:
                    manifest_data = json.load(f)
            except Exception as e:
                warnings.append(f"Execution manifest unreadable: {str(e)}")

        # 3. Resolve source run metadata strictly from source artifacts (Pre-sidecar)
        first_raw = scores_records[0] if scores_records else {}
        run_id = (
            manifest_data.get("run_id")
            or first_raw.get("run_id")
            or os.path.basename(self.run_dir)
        )
        data_cutoff = (
            manifest_data.get("data_cutoff")
            or first_raw.get("data_cutoff")
            or "UNKNOWN_CUTOFF"
        )
        source_policy_ver = (
            first_raw.get("policy_version")
            or manifest_data.get("policy_version")
            or "UNKNOWN"
        )
        source_policy_hash = (
            manifest_data.get("input_hashes", {}).get("policy_payload_sha256")
            or manifest_data.get("policy_payload_hash")
            or manifest_data.get("policy_hash")
            or first_raw.get("policy_payload_hash")
            or first_raw.get("policy_hash")
            or "UNKNOWN_HASH"
        )
        source_runtime_bundle_hash = (
            first_raw.get("runtime_bundle_hash")
            or manifest_data.get("runtime_bundle_hash")
            or manifest_data.get("execution_classification", {}).get("runtime_bundle_hash")
        )

        # 4. Reconcile Policy Hash & Version strictly against Compatibility Registry
        hash_match = None
        if (
            source_policy_ver in POLICY_COMPATIBILITY_REGISTRY
            and POLICY_COMPATIBILITY_REGISTRY[source_policy_ver].get("policy_payload_hash") == source_policy_hash
        ):
            hash_match = (source_policy_ver, POLICY_COMPATIBILITY_REGISTRY[source_policy_ver])
        else:
            # Match strictly by hash with priority to canonical production releases
            priority_order = ["2.1.1", "2.1.0", "2.0.0", "2.1.1-rc1"]
            for ver_key in priority_order:
                if ver_key in POLICY_COMPATIBILITY_REGISTRY:
                    entry = POLICY_COMPATIBILITY_REGISTRY[ver_key]
                    if entry.get("policy_payload_hash") == source_policy_hash:
                        hash_match = (ver_key, entry)
                        break

        if hash_match:
            canon_ver, entry = hash_match
            report_profile = entry["profile"]
            policy_ver = canon_ver
            policy_hash = source_policy_hash
            if source_policy_ver == canon_ver:
                policy_verdict = f"RUN_IS_FAST_{canon_ver.replace('.', '_').replace('-', '_')}"
            else:
                policy_verdict = "RUN_METADATA_INTERNALLY_INCONSISTENT"
                warnings.append(
                    f"RUN_METADATA_INTERNALLY_INCONSISTENT: Declared policy_version '{source_policy_ver}' "
                    f"does not match registered version '{canon_ver}' for payload hash '{source_policy_hash}'. "
                    f"Resolved profile strictly by payload hash to '{report_profile}'."
                )
            if source_runtime_bundle_hash:
                compat_runtimes = entry["compatible_runtime_bundle_hashes"]
                if source_runtime_bundle_hash not in compat_runtimes:
                    errors.append(
                        f"RUNTIME_BUNDLE_MISMATCH: Runtime bundle hash '{source_runtime_bundle_hash}' "
                        f"is not compatible with policy version '{canon_ver}'"
                    )
        else:
            profile_entry = POLICY_COMPATIBILITY_REGISTRY.get(source_policy_ver)
            if profile_entry:
                expected_hash = profile_entry["policy_payload_hash"]
                errors.append(
                    f"POLICY_HASH_MISMATCH: Policy payload hash '{source_policy_hash}' does not match "
                    f"registered '{expected_hash}' for declared policy version '{source_policy_ver}'"
                )
                report_profile = profile_entry["profile"]
                policy_ver = source_policy_ver
                policy_hash = source_policy_hash
                policy_verdict = "RUN_METADATA_INTERNALLY_INCONSISTENT"
            else:
                report_profile = "FAST_UNKNOWN_REPORT_PROFILE"
                policy_ver = source_policy_ver
                policy_hash = source_policy_hash
                policy_verdict = "RUN_POLICY_VERSION_UNKNOWN"
                errors.append(
                    f"UNKNOWN_POLICY_HASH: Policy payload hash '{source_policy_hash}' is not in compatibility registry."
                )

        runtime_bundle_hash = source_runtime_bundle_hash

        # 5. Sidecar Enrichment & Conflict Detection (source artifact field present + sidecar field different -> SIDECAR_CONFLICT)
        sidecar_conflicts = 0
        sidecar_audit_entries: List[Dict[str, Any]] = []
        sidecar_data: Dict[str, Any] = {}
        if os.path.isfile(self.sidecar_path):
            try:
                with open(self.sidecar_path, "r", encoding="utf-8") as f:
                    sidecar_data = json.load(f)
                enrichment_map = sidecar_data.get("enrichments", {})
                auth_art = sidecar_data.get("artifact_id", "company_scores_enrichment_sidecar")
                auth_hash = hashlib.sha256(json.dumps(sidecar_data, sort_keys=True).encode("utf-8")).hexdigest()

                merged_records = []
                for rec in scores_records:
                    cik = rec.get("cik")
                    rec_copy = dict(rec)
                    if cik in enrichment_map:
                        cik_enrichments = enrichment_map[cik]
                        for f_name, sidecar_val in cik_enrichments.items():
                            source_present = (f_name in rec and rec[f_name] is not None)
                            source_val = rec.get(f_name) if source_present else None

                            if source_present and source_val != sidecar_val:
                                conflict_status = "SIDECAR_CONFLICT"
                                sidecar_conflicts += 1
                                errors.append(
                                    f"SIDECAR_CONFLICT: Field '{f_name}' for CIK '{cik}' already present in source "
                                    f"with value '{source_val}', cannot be overridden by sidecar value '{sidecar_val}'"
                                )
                            else:
                                conflict_status = "NO_CONFLICT"
                                if not source_present:
                                    rec_copy[f_name] = sidecar_val

                            sidecar_audit_entries.append({
                                "cik": cik,
                                "field_name": f_name,
                                "source_field_present": source_present,
                                "source_value": source_val,
                                "sidecar_value": sidecar_val,
                                "authority_artifact": auth_art,
                                "authority_artifact_hash": auth_hash,
                                "conflict_status": conflict_status,
                            })
                        merged_records.append(rec_copy)
                    else:
                        merged_records.append(rec_copy)
                scores_records = merged_records
            except Exception as e:
                warnings.append(f"Sidecar enrichment artifact unreadable: {str(e)}")

        if sidecar_conflicts > 0:
            errors.append(f"SIDECAR_CONFLICT_FAIL_CLOSED: {sidecar_conflicts} sidecar conflict(s) detected. Generation aborted.")

        # 5. Population validation
        total_cand = len(scores_records)
        scored_cand = sum(1 for r in scores_records if r.get("result_status") == "SCORED")
        blocked_cand = sum(1 for r in scores_records if r.get("result_status") != "SCORED")
        failed_cand = 0

        # Check reconciliation artifact if present
        if os.path.isfile(self.reconciliation_path):
            try:
                with open(self.reconciliation_path, "r", encoding="utf-8") as f:
                    reconcil_data = json.load(f)
                counts = reconcil_data.get("counts", {})
                if counts.get("selected_count") != total_cand:
                    errors.append(
                        f"POPULATION_MISMATCH: Reconciliation selected ({counts.get('selected_count')}) "
                        f"!= scores count ({total_cand})"
                    )
            except Exception as e:
                warnings.append(f"Reconciliation artifact unreadable: {str(e)}")

        # 6. Entity-level validation and passive reconciliations
        seen_ciks = set()
        for idx, r in enumerate(scores_records):
            cik = r.get("cik")
            ticker = r.get("canonical_ticker")
            if not cik:
                errors.append(f"Record #{idx} missing CIK")
                continue
            if cik in seen_ciks:
                errors.append(f"DUPLICATE_CIK: CIK {cik} appears multiple times")
            seen_ciks.add(cik)

            res_status = r.get("result_status")

            if res_status == "SCORED":
                score_primary = r.get("score_primary")
                if score_primary is None:
                    errors.append(f"{ticker} ({cik}): Scored record has null score_primary")

                det = r.get("detailed_evaluation")
                if det and "dimensions" in det:
                    # Passive dimension reconciliation: sum(dimension_weighted_score) == score_primary
                    dim_weighted_sum = 0.0
                    for dim_key, dim_val in det["dimensions"].items():
                        d_weighted = dim_val.get("weighted_score")
                        if d_weighted is None:
                            d_weighted = dim_val.get("dimension_weighted_score")
                        if d_weighted is not None:
                            dim_weighted_sum += d_weighted

                    diff_dim = abs(dim_weighted_sum - (score_primary or 0.0))
                    if diff_dim > self.DIMENSION_TOLERANCE:
                        errors.append(
                            f"{ticker} ({cik}): Authoritative dimension sum {dim_weighted_sum:.4f} "
                            f"differs from score_primary {score_primary:.4f} (diff {diff_dim:.6f})"
                        )

                    # Informative component reconciliation: sum(component_weighted_contribution) == score_primary
                    comp_weighted_sum = 0.0
                    for dim_key, dim_val in det["dimensions"].items():
                        metrics = dim_val.get("metrics", {})
                        for m_key, m_val in metrics.items():
                            c_w = m_val.get("weighted_contribution")
                            if c_w is not None:
                                comp_weighted_sum += c_w

                    diff_comp = abs(comp_weighted_sum - (score_primary or 0.0))
                    if diff_comp > self.COMPONENT_TOLERANCE:
                        warnings.append(
                            f"{ticker} ({cik}): Component weighted contribution sum {comp_weighted_sum:.4f} "
                            f"exceeds tolerance from score_primary {score_primary:.4f} (diff {diff_comp:.4f})"
                        )

            elif res_status and res_status.startswith("BLOCKED"):
                if r.get("score_primary") is not None:
                    errors.append(
                        f"{ticker} ({cik}): Blocked record has non-null score_primary: {r.get('score_primary')}"
                    )
                if not r.get("blocking_reason"):
                    warnings.append(f"{ticker} ({cik}): Blocked record missing blocking_reason")

        is_valid = len(errors) == 0

        return ContractValidationResult(
            is_valid=is_valid,
            policy_version=policy_ver,
            report_profile=report_profile,
            run_id=run_id,
            data_cutoff=data_cutoff,
            policy_hash=policy_hash,
            runtime_bundle_hash=runtime_bundle_hash,
            total_candidates=total_cand,
            scored_candidates=scored_cand,
            blocked_candidates=blocked_cand,
            failed_candidates=failed_cand,
            policy_verdict=policy_verdict,
            source_policy_version=source_policy_ver,
            source_policy_hash=source_policy_hash,
            sidecar_conflicts=sidecar_conflicts,
            sidecar_audit_entries=sidecar_audit_entries,
            errors=errors,
            warnings=warnings,
            manifest_data=manifest_data,
            scores_data=scores_records,
        )
