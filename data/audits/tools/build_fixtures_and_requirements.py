import json
import hashlib
import os

def main():
    src_path = r"C:\Users\angel\Desktop\merkel\federales\data\security_master\sec_security_master_snapshot_v1.json"
    with open(src_path, "r", encoding="utf-8") as f:
        full_data = json.load(f)

    # All tickers needed for test suites
    test_tickers = [
        "MSFT", "MU", "AVGO", "NVDA", "MCFT", "PLOW", "DUOL", "REPX", "IPI", "SD",
        "AAPL", "GOOGL", "CAT", "DHR", "DNA", "ADM", "BA", "CSCO", "BGRY", "OPTN"
    ]

    fixture_entities = {}
    for t in test_tickers:
        if t in full_data["entities"]:
            fixture_entities[t] = full_data["entities"][t]
        else:
            print(f"Warning: {t} not found in full data")

    print(f"Found {len(fixture_entities)} test entities.")

    fixture_data = {
        "version": "1.0.0",
        "snapshot_id": "sec_security_master_fixture_v1",
        "source_reference": "https://www.sec.gov/files/company_tickers.json (test fixture subset)",
        "data_cutoff": "2026-09-04T00:00:00Z",
        "entities_count": len(fixture_entities),
        "entities": fixture_entities,
        "snapshot_hash": None
    }

    canonical_bytes = json.dumps(fixture_data, sort_keys=True, indent=2).encode("utf-8")
    calculated_hash = hashlib.sha256(canonical_bytes).hexdigest()
    fixture_data["snapshot_hash"] = calculated_hash

    # Calculate physical hash of full snapshot
    h_full = hashlib.sha256()
    with open(src_path, "rb") as f:
        while chunk := f.read(65536):
            h_full.update(chunk)
    full_physical_sha256 = h_full.hexdigest()

    # Requirement manifest content
    requirement_manifest = {
        "$schema": "../../config/schemas/security_master_requirement_schema.json",
        "manifest_type": "SECURITY_MASTER_REQUIREMENT",
        "snapshot_id": full_data.get("snapshot_id", "sec_security_master_20260904_v1"),
        "version": full_data.get("version", "1.0.0"),
        "source_reference": full_data.get("source_reference", "https://www.sec.gov/files/company_tickers.json"),
        "source_raw_hash": full_data.get("source_hash", "9e7dbf1bf12c24c91f593e8d0ee01bfcb0bb4b2c4745be38d31b80d2c43d9f7a"),
        "snapshot_hash": full_data.get("snapshot_hash", "f06c9518b000f787438b4b4c2698a0b0101cd6d50710ec2548b8dddc38eb90e1"),
        "physical_sha256": full_physical_sha256,
        "data_cutoff": full_data.get("data_cutoff", "2026-09-04T00:00:00Z"),
        "entities_count": full_data.get("entities_count", 10414),
        "expected_runtime_path": "data/security_master/sec_security_master_snapshot_v1.json",
        "required": True
    }

    # Requirement JSON Schema
    requirement_schema = {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "SecurityMasterRequirement",
        "type": "object",
        "required": [
            "snapshot_id",
            "version",
            "source_reference",
            "source_raw_hash",
            "snapshot_hash",
            "data_cutoff",
            "entities_count",
            "expected_runtime_path",
            "required"
        ],
        "properties": {
            "$schema": {"type": "string"},
            "manifest_type": {"type": "string"},
            "snapshot_id": {"type": "string"},
            "version": {"type": "string"},
            "source_reference": {"type": "string"},
            "source_raw_hash": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
            "snapshot_hash": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
            "physical_sha256": {"type": "string", "pattern": "^[a-f0-9]{64}$"},
            "data_cutoff": {"type": "string"},
            "entities_count": {"type": "integer", "minimum": 1},
            "expected_runtime_path": {"type": "string"},
            "required": {"type": "boolean", "const": True}
        },
        "additionalProperties": False
    }

    repos = [
        r"C:\Users\angel\Desktop\merkel\investment_os",
        r"C:\Users\angel\Desktop\merkel\federales"
    ]

    for repo in repos:
        # 1. Write Fixture
        fixture_dir = os.path.join(repo, "tests", "fixtures", "security_master")
        os.makedirs(fixture_dir, exist_ok=True)
        out_path = os.path.join(fixture_dir, "security_master_fixture.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(fixture_data, f, indent=2)
        print(f"[{os.path.basename(repo)}] Written fixture to: {out_path} ({len(fixture_entities)} entities)")

        # 2. Write Requirement Manifest
        manifest_dir = os.path.join(repo, "data", "manifests")
        os.makedirs(manifest_dir, exist_ok=True)
        req_path = os.path.join(manifest_dir, "security_master_requirement.json")
        with open(req_path, "w", encoding="utf-8") as f:
            json.dump(requirement_manifest, f, indent=2)
        print(f"[{os.path.basename(repo)}] Written requirement manifest to: {req_path}")

        # 3. Write Schema
        schema_dir = os.path.join(repo, "config", "schemas")
        os.makedirs(schema_dir, exist_ok=True)
        schema_path = os.path.join(schema_dir, "security_master_requirement_schema.json")
        with open(schema_path, "w", encoding="utf-8") as f:
            json.dump(requirement_schema, f, indent=2)
        print(f"[{os.path.basename(repo)}] Written requirement schema to: {schema_path}")

if __name__ == "__main__":
    main()
