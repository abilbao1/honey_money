# -*- coding: utf-8 -*-
"""Simple governance state synchronization script.

Syncs active directives from governance/director_decisions.jsonl into governance/current_state.json.
Provides a lightweight, deterministic mechanism without complex event sourcing.
"""

import os
import sys
import json
import argparse
from typing import Any, Dict, List, Set

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DECISIONS_PATH = os.path.join(REPO_ROOT, "governance", "director_decisions.jsonl")
CURRENT_STATE_PATH = os.path.join(REPO_ROOT, "governance", "current_state.json")
SCHEMA_PATH = os.path.join(REPO_ROOT, "governance", "current_state.schema.json")


def load_active_decisions(decisions_path: str) -> List[Dict[str, Any]]:
    """Loads all ACTIVE, non-superseded decisions from the append-only jsonl ledger."""
    if not os.path.exists(decisions_path):
        return []
    records = []
    superseded_ids = set()
    with open(decisions_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            records.append(item)
            if item.get("supersedes"):
                superseded_ids.add(item.get("supersedes"))
    active = [
        item for item in records
        if item.get("status") == "ACTIVE" and item.get("decision_id") not in superseded_ids
    ]
    return active


def sync_state(apply_changes: bool = False) -> Dict[str, Any]:
    """Reconciles current_state.json with active director decisions."""
    if not os.path.exists(CURRENT_STATE_PATH):
        raise FileNotFoundError(f"State file not found: {CURRENT_STATE_PATH}")

    with open(CURRENT_STATE_PATH, "r", encoding="utf-8") as f:
        state = json.load(f)

    active_decisions = load_active_decisions(DECISIONS_PATH)

    changes: List[str] = []

    # Map active decisions to state attributes
    for dec in active_decisions:
        dec_id = dec.get("decision_id")
        dec_type = dec.get("decision_type")
        actions = set(dec.get("authorized_actions", []))
        prohibitions = set(dec.get("prohibited_actions", []))

        # Check phase updates against schema-allowed top-level phases
        allowed_phases = {
            "FAST_COMPANY_SCORE_V2_CLOSED",
            "DEEP_RESEARCH_PREPARATION",
            "DEEP_RESEARCH_PILOT",
            "INVESTMENT_SCORE_DESIGN",
        }
        if os.path.exists(SCHEMA_PATH):
            try:
                with open(SCHEMA_PATH, "r", encoding="utf-8") as sf:
                    schema_doc = json.load(sf)
                enum_vals = schema_doc.get("properties", {}).get("current_phase", {}).get("enum")
                if enum_vals:
                    allowed_phases = set(enum_vals)
            except Exception:
                pass

        if (
            dec.get("project_phase")
            and dec.get("project_phase") in allowed_phases
            and dec.get("project_phase") != state.get("current_phase")
        ):
            changes.append(f"Phase change from {state.get('current_phase')} to {dec.get('project_phase')} via {dec_id}")
            if apply_changes:
                state["current_phase"] = dec.get("project_phase")

        # Check authorized consumers
        if dec.get("domain") == "CONSUMER_AUTHORIZATION" and dec_type == "RESTRICTED_ACTIVATION":
            for auth in actions:
                if auth not in state.get("authorized_consumers", []):
                    changes.append(f"Adding authorized consumer: {auth} via {dec_id}")
                    if apply_changes:
                        state["authorized_consumers"].append(auth)

        # Check blocked consumers
        if dec.get("domain") == "CONSUMER_AUTHORIZATION" and dec_type == "DOWNSTREAM_PROHIBITION":
            downstream_map = {
                "ACTIVATE_INVESTMENT_SCORE": "INVESTMENT_SCORE_ENGINE",
                "ACTIVATE_DECISION_RANKING": "FAST_DECISION_RANKING",
                "ACTIVATE_PORTFOLIO_OPTIMIZER": "PORTFOLIO_OPTIMIZER",
                "EXECUTE_PORTFOLIO_ACTIONS": "PORTFOLIO_ACTIONS",
                "PUBLISH_USER_RECOMMENDATIONS": "USER_VISIBLE_INVESTMENT_RECOMMENDATIONS",
            }
            for prohib in prohibitions:
                consumer_name = downstream_map.get(prohib)
                if consumer_name and consumer_name not in state.get("blocked_consumers", []):
                    changes.append(f"Ensuring consumer is blocked: {consumer_name} via {dec_id}")
                    if apply_changes:
                        state["blocked_consumers"].append(consumer_name)

        # Check workstream authorizations
        if dec_id == "DEC-20260921-006":  # No retrospective audit
            if state["current_authorization"].get("fast_retrospective_audit") is not False:
                changes.append(f"Disabling fast_retrospective_audit via {dec_id}")
                if apply_changes:
                    state["current_authorization"]["fast_retrospective_audit"] = False

        if dec_id == "DEC-20260921-010":  # Centralization preparation (superseded)
            if state.get("federales_centralization") != "CONTRACT_AND_DUAL_CALCULATION_PREPARATION":
                changes.append(f"Setting federales_centralization to CONTRACT_AND_DUAL_CALCULATION_PREPARATION via {dec_id}")
                if apply_changes:
                    state["federales_centralization"] = "CONTRACT_AND_DUAL_CALCULATION_PREPARATION"
            if state.get("federales_canonical_authority_change") != "NOT_AUTHORIZED":
                changes.append(f"Setting federales_canonical_authority_change to NOT_AUTHORIZED via {dec_id}")
                if apply_changes:
                    state["federales_canonical_authority_change"] = "NOT_AUTHORIZED"

        if dec_id == "DEC-20260921-011":  # Phase 2A Dual Calculation / Recovery Audit
            allowed_centralization_states = ["DUAL_CALCULATION_ACTIVE", "PHASE_2A_RECOVERY_AND_EVIDENCE_RECONCILIATION"]
            if state.get("federales_centralization") not in allowed_centralization_states:
                changes.append(f"Setting federales_centralization to PHASE_2A_RECOVERY_AND_EVIDENCE_RECONCILIATION via {dec_id}")
                if apply_changes:
                    state["federales_centralization"] = "PHASE_2A_RECOVERY_AND_EVIDENCE_RECONCILIATION"
            if state.get("federales_canonical_authority_change") != "NOT_AUTHORIZED":
                changes.append(f"Setting federales_canonical_authority_change to NOT_AUTHORIZED via {dec_id}")
                if apply_changes:
                    state["federales_canonical_authority_change"] = "NOT_AUTHORIZED"

        if dec_id == "DEC-20260921-012":  # Phase 2A Real Dual Calculation Independent Execution
            if state.get("federales_centralization") != "DUAL_CALCULATION_ACTIVE":
                changes.append(f"Setting federales_centralization to DUAL_CALCULATION_ACTIVE via {dec_id}")
                if apply_changes:
                    state["federales_centralization"] = "DUAL_CALCULATION_ACTIVE"
            if state.get("federales_canonical_authority_change") != "NOT_AUTHORIZED":
                changes.append(f"Setting federales_canonical_authority_change to NOT_AUTHORIZED via {dec_id}")
                if apply_changes:
                    state["federales_canonical_authority_change"] = "NOT_AUTHORIZED"

    if apply_changes and changes:
        with open(CURRENT_STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
            f.write("\n")

    return {
        "synchronized": len(changes) == 0,
        "active_decisions_count": len(active_decisions),
        "changes_detected": changes,
        "applied": apply_changes and len(changes) > 0,
    }


def main():
    parser = argparse.ArgumentParser(description="Synchronize current_state.json with active director decisions.")
    parser.add_argument("--apply", action="store_true", help="Apply detected changes to current_state.json")
    args = parser.parse_args()

    res = sync_state(apply_changes=args.apply)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
