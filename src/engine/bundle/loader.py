import os
import json
from dataclasses import dataclass
from typing import Optional, Dict, Any
from src.engine.bundle.hasher import compute_canonical_hash, compute_executable_bundle_hash

@dataclass(frozen=True)
class StrategyBundle:
    strategy_id: str
    strategy_definition: Dict[str, Any]
    valuation_rules: Dict[str, Any]
    strategy_definition_hash: str
    valuation_rules_hash: str
    executable_bundle_hash: str
    strategy_definition_version: str
    valuation_rules_version: str
    llm_context: Optional[Dict[str, Any]] = None
    llm_context_hash: Optional[str] = None
    llm_context_version: Optional[str] = None

class StrategyBundleLoadError(Exception):
    pass

def load_strategy_bundle(strategy_dir: str, load_llm_context: bool = True) -> StrategyBundle:
    """Loads a strategy bundle from directory containing strategy_definition.json and valuation_rules.json.
    
    The executable bundle consists exclusively of strategy_definition and valuation_rules.
    If llm_context.json exists and load_llm_context is True, it is loaded for metadata/narrative reference,
    but its hash is stored separately and has zero impact on executable_bundle_hash.
    """
    def_path = os.path.join(strategy_dir, "strategy_definition.json")
    val_path = os.path.join(strategy_dir, "valuation_rules.json")
    llm_path = os.path.join(strategy_dir, "llm_context.json")

    if not os.path.exists(def_path):
        raise StrategyBundleLoadError(f"Missing required strategy_definition.json at {def_path}")
    if not os.path.exists(val_path):
        raise StrategyBundleLoadError(f"Missing required valuation_rules.json at {val_path}")

    with open(def_path, "r", encoding="utf-8") as f:
        strategy_def = json.load(f)

    with open(val_path, "r", encoding="utf-8") as f:
        val_rules = json.load(f)

    strategy_id_def = strategy_def.get("strategy_id")
    strategy_id_val = val_rules.get("strategy_id")
    if strategy_id_def != strategy_id_val:
        raise StrategyBundleLoadError(
            f"Strategy ID mismatch between strategy_definition ({strategy_id_def}) "
            f"and valuation_rules ({strategy_id_val})"
        )

    def_hash = compute_canonical_hash(strategy_def)
    val_hash = compute_canonical_hash(val_rules)
    exec_hash = compute_executable_bundle_hash(strategy_def, val_rules)

    llm_ctx = None
    llm_hash = None
    llm_ver = None

    if load_llm_context and os.path.exists(llm_path):
        with open(llm_path, "r", encoding="utf-8") as f:
            llm_ctx = json.load(f)
        llm_hash = compute_canonical_hash(llm_ctx)
        llm_ver = llm_ctx.get("llm_context_version", "1.0.0")

    return StrategyBundle(
        strategy_id=strategy_id_def,
        strategy_definition=strategy_def,
        valuation_rules=val_rules,
        strategy_definition_hash=def_hash,
        valuation_rules_hash=val_hash,
        executable_bundle_hash=exec_hash,
        strategy_definition_version=strategy_def.get("strategy_definition_version", "1.0.0"),
        valuation_rules_version=val_rules.get("valuation_rules_version", "1.0.0"),
        llm_context=llm_ctx,
        llm_context_hash=llm_hash,
        llm_context_version=llm_ver,
    )
