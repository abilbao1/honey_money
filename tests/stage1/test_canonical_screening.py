import os
import json
import hashlib
import pytest

def test_canonical_screening_output_exists_and_valid():
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    out_path = os.path.join(base_dir, "outputs", "canonical_candidates_mid_large_v1.json")
    assert os.path.exists(out_path), f"Canonical screening file missing: {out_path}"

    with open(out_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["selection_policy_id"] == "MID_LARGE_CAP_V1"
    assert data["selection_status"] == "SELECTED"
    assert data["strategy"] == "MID_LARGE_CAP_V1"
    assert data["total_selected"] >= 10

    candidates = data["ordered_candidates"]
    assert len(candidates) >= 10

    # Verify semantic ordering
    for i in range(len(candidates) - 1):
        c_curr = candidates[i]
        c_next = candidates[i + 1]
        assert c_curr["selection_score"] >= c_next["selection_score"]
        assert c_curr["candidate_position"] == i + 1

    # Verify candidate fields
    for c in candidates:
        assert c["ticker"]
        assert len(c["cik"]) == 10
        assert c["legal_name"]
        assert c["strategy"] == "MID_LARGE_CAP_V1"
        assert c["selection_status"] == "SELECTED"

    # Verify canonical artifact hash
    expected_hash = data.get("artifact_content_hash")
    assert expected_hash is not None

    data_copy = dict(data)
    del data_copy["artifact_content_hash"]
    canonical_json = json.dumps(data_copy, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    calculated_hash = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()
    assert calculated_hash == expected_hash
