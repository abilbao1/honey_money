# -*- coding: utf-8 -*-
"""Unit tests for WP-H3A: Governed Replacement of Transitional NTFS Hardlinks

with Physically Independent Hash-Verified Snapshots.

Verifies:
1. SnapshotManager unit functionality:
   - atomic_dehardlink_file breaks hardlinks cleanly leaving source untouched.
   - verify_physical_independence accurately flags hardlinks and samefile links.
   - verify_offline_readability tests zip, parquet, and json integrity.
2. Canonical governance artifact governance/h3a_snapshot_independence_manifest.json:
   - Mandatory top-level status and directory summary fields.
   - 100% hardlink elimination (hardlinked_files_nlink_gt_1 == 0).
   - 100% inode independence (samefile_identity_with_investment_os == 0).
   - All 9 representative snapshots verified on live filesystem (nlink == 1, samefile == False, SHA-256 match, offline readability).
3. Zero remaining samefile links between federales and investment_os across data/ and outputs/.
"""

import os
import json
import zipfile
from pathlib import Path
import pytest

from src.stage1.snapshot_manager import (
    SnapshotManager,
    compute_sha256,
    verify_physical_independence,
    verify_offline_readability,
    atomic_dehardlink_file,
)


def test_snapshot_manager_atomic_dehardlink_unit(tmp_path):
    """Gate 1: Verifies atomic_dehardlink_file breaks hardlinks cleanly."""
    src_file = tmp_path / "original_source.bin"
    payload = b"GOVERNED_SNAPSHOT_DATA_VERIFICATION_BYTES_12345" * 100
    src_file.write_bytes(payload)

    dst_file = tmp_path / "hardlinked_target.bin"
    os.link(src_file, dst_file)

    # Pre-condition: both share inode and have link count 2
    assert os.path.samefile(src_file, dst_file) is True
    assert os.stat(dst_file).st_nlink == 2
    assert os.stat(src_file).st_nlink == 2

    # Execute atomic de-hardlink on dst_file
    result = SnapshotManager.atomic_dehardlink_file(dst_file)

    assert result["success"] is True
    assert result["size_bytes"] == len(payload)
    assert result["previous_nlink"] == 2
    assert result["current_nlink"] == 1

    # Post-condition: dst_file has its own inode with st_nlink == 1
    assert os.stat(dst_file).st_nlink == 1
    assert os.stat(src_file).st_nlink == 1
    assert os.path.samefile(src_file, dst_file) is False

    # Bit-for-bit identical content
    assert dst_file.read_bytes() == payload
    assert src_file.read_bytes() == payload
    assert compute_sha256(dst_file) == compute_sha256(src_file)

    # Non-existent file raises FileNotFoundError
    with pytest.raises(FileNotFoundError):
        SnapshotManager.atomic_dehardlink_file(tmp_path / "non_existent_file.bin")


def test_snapshot_manager_physical_independence_helpers(tmp_path):
    """Gate 2: Verifies physical independence and offline readability helper functions."""
    f1 = tmp_path / "independent.txt"
    f1.write_text("independent data content", encoding="utf-8")

    f2 = tmp_path / "linked.txt"
    os.link(f1, f2)

    # f1 currently has st_nlink == 2, so independence must be False
    assert verify_physical_independence(f1) is False
    assert verify_physical_independence(f1, f2) is False

    # Break hardlink
    atomic_dehardlink_file(f2)
    assert verify_physical_independence(f1, f2) is True
    assert verify_physical_independence(f2, f1) is True

    # Offline readability: JSON
    json_path = tmp_path / "valid.json"
    json_path.write_text('{"status": "OK", "count": 42}', encoding="utf-8")
    ok, msg = verify_offline_readability(json_path)
    assert ok is True

    bad_json_path = tmp_path / "bad.json"
    bad_json_path.write_text('{"status": "BROKEN', encoding="utf-8")
    ok, msg = verify_offline_readability(bad_json_path)
    assert ok is False

    # Offline readability: ZIP
    zip_path = tmp_path / "valid.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("test.txt", "hello zip")
    ok, msg = verify_offline_readability(zip_path)
    assert ok is True

    bad_zip_path = tmp_path / "bad.zip"
    bad_zip_path.write_bytes(b"NOT_A_VALID_ZIP_ARCHIVE")
    ok, msg = verify_offline_readability(bad_zip_path)
    assert ok is False


def test_h3a_snapshot_independence_manifest_contract():
    """Gate 3: Validates the canonical H3A snapshot independence manifest and live filesystem state."""
    repo_root = Path(__file__).resolve().parent.parent.parent
    inv_root = (repo_root.parent / "investment_os").resolve()
    manifest_file = repo_root / "governance" / "h3a_snapshot_independence_manifest.json"

    assert manifest_file.exists(), f"Missing manifest: {manifest_file}"
    with open(manifest_file, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    # 1. Top-level status invariants
    assert manifest["manifest_id"] == "H3A_SNAPSHOT_INDEPENDENCE_MANIFEST_20261026"
    assert manifest["mandate"] == "DEC-20261025-037"
    assert manifest["project_phase"] == "H3_INDEPENDENT_STAGE1_RUNTIME"
    assert manifest["work_package"] == "WP-H3A"
    assert manifest["code_runtime_isolation"] == "VERIFIED"
    assert manifest["data_storage_physical_independence"] == "VERIFIED"
    assert manifest["current_hardlinks"] == "REPLACED_BY_INDEPENDENT_HASH_VERIFIED_SNAPSHOTS"
    assert manifest["classification"] == "INDEPENDENT_CONTENT_ADDRESSED_SNAPSHOTS"
    assert manifest["historical_audit_reference"] == "governance/h1_transitional_hardlinks_audit.json"

    # 2. Directory summary verification
    dir_summary = manifest["directory_summary"]
    data_summary = dir_summary["data_directory"]
    outputs_summary = dir_summary["outputs_directory"]
    combined = dir_summary["combined_totals"]

    assert data_summary["hardlinked_files_nlink_gt_1"] == 0
    assert data_summary["samefile_identity_with_investment_os"] == 0
    assert outputs_summary["hardlinked_files_nlink_gt_1"] == 0
    assert outputs_summary["samefile_identity_with_investment_os"] == 0
    assert combined["total_hardlinked_files"] == 0
    assert combined["total_samefile_links"] == 0

    # 3. Representative snapshots verification
    snapshots = manifest.get("representative_snapshots", [])
    assert len(snapshots) == 9

    expected_canonical_paths = {
        "data/sec_edgar/companyfacts.zip",
        "data/market_data/preliminary_market_data_snapshot_2026-09-08.parquet",
        "data/market_data/preliminary_market_data_snapshot_2026-09-26.parquet",
        "data/universe/canonical_us_equity_universe_2026-09-26.parquet",
        "data/universe/universe_snapshot_2026-09-08.json",
        "data/universe/universe_snapshot_2026-09-27.json",
        "outputs/candidates_enriched_mid-large.parquet",
        "outputs/candidates_enriched_small.parquet",
        "outputs/candidate_preliminary_metrics.parquet",
    }
    manifest_paths = {s["canonical_path"] for s in snapshots}
    assert manifest_paths == expected_canonical_paths

    for snap in snapshots:
        rel_p = snap["canonical_path"]
        fed_file = repo_root / rel_p
        inv_file = inv_root / rel_p

        # File presence & physical independence
        assert fed_file.exists(), f"File missing in federales: {fed_file}"
        fed_stat = os.stat(fed_file)
        assert fed_stat.st_nlink == 1, f"Expected st_nlink == 1 for {fed_file}, got {fed_stat.st_nlink}"
        assert snap["nlink"] == 1
        assert snap["size_bytes"] == fed_stat.st_size
        assert snap["samefile_with_investment_os"] is False
        assert snap["offline_verified"] is True
        assert snap["immutable"] is True

        # Counterpart in investment_os remains intact but physically unlinked
        if inv_file.exists():
            assert os.path.samefile(fed_file, inv_file) is False

        # Live content SHA-256 match
        live_sha = compute_sha256(fed_file)
        assert live_sha == snap["content_sha256"], f"SHA-256 drift for {rel_p}"

        # Live offline readability verification
        ok, reason = verify_offline_readability(fed_file)
        assert ok is True, f"Offline readability failure for {rel_p}: {reason}"


def test_zero_remaining_samefile_links_across_data_and_outputs():
    """Gate 4: Exhaustive live verification of zero inode sharing between federales and investment_os."""
    repo_root = Path(__file__).resolve().parent.parent.parent
    inv_root = (repo_root.parent / "investment_os").resolve()

    violations = []
    hardlinked_files = []

    for subdir in ["data", "outputs"]:
        fed_sub = repo_root / subdir
        if not fed_sub.exists():
            continue

        for root, _, files in os.walk(fed_sub):
            for filename in files:
                p = Path(root) / filename
                if not p.is_file():
                    continue

                st = os.stat(p)
                if st.st_nlink > 1:
                    hardlinked_files.append((str(p.relative_to(repo_root)), st.st_nlink))

                rel_p = p.relative_to(repo_root)
                inv_p = inv_root / rel_p
                if inv_p.exists():
                    try:
                        if os.path.samefile(p, inv_p):
                            violations.append(str(rel_p))
                    except OSError:
                        pass

    assert len(hardlinked_files) == 0, f"Found files with st_nlink > 1 in {subdir}: {hardlinked_files[:10]}"
    assert len(violations) == 0, f"Found remaining samefile links with investment_os: {violations[:10]}"
