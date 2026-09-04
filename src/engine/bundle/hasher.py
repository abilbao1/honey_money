import hashlib
import json
from typing import Any, Dict

def canonical_json_bytes(data: Any) -> bytes:
    """Serializes data to canonical JSON bytes with sorted keys and no extra whitespace."""
    canonical_str = json.dumps(
        data,
        sort_keys=True,
        ensure_ascii=False,
        separators=(',', ':'),
    )
    return canonical_str.encode('utf-8')

def compute_canonical_hash(data: Any) -> str:
    """Computes SHA-256 hex digest of canonical JSON serialization."""
    hasher = hashlib.sha256()
    hasher.update(canonical_json_bytes(data))
    return hasher.hexdigest()

def compute_executable_bundle_hash(strategy_def: Dict[str, Any], valuation_rules: Dict[str, Any]) -> str:
    """Computes canonical hash strictly from strategy_definition and valuation_rules.
    Excludes llm_context completely so narrative edits never alter calculation lineage.
    """
    executable_payload = {
        "strategy_definition": strategy_def,
        "valuation_rules": valuation_rules,
    }
    return compute_canonical_hash(executable_payload)
