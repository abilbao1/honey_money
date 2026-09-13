"""Stage-Level Resumption and Execution State Manager.

Enforces strict idempotency and caching for qualitative pipeline stages:
- CONTEXT_COMPLETED
- ASSESSOR_COMPLETED
- LAYER1_COMPLETED
- LAYER2_COMPLETED
- SCORING_COMPLETED
- DECISION_COMPLETED
- REPORT_COMPLETED

Core Rule:
If a stage is marked completed and its input_hash matches the current stage input:
    Reuse the existing valid artifact within the same logical run/attempt.
    Do NOT re-invoke the LLM (Context FAST or Synthesizer FAST) or re-run downstream steps.

If an input changes (substantive data, prompt text, prompt version, model, or contract):
    The hash mismatch forces a new execution.
    Prior attempt artifacts MUST NOT be silently overwritten; they are archived into
    an attempt-specific backup folder (e.g. attempts/attempt_XX/) before generating new outputs.

Outputs are strictly bound to entity, run_id, and verified lineage. Never reused across entities.
"""

from enum import Enum
import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple


class PipelineStageEnum(str, Enum):
    CONTEXT_COMPLETED = "CONTEXT_COMPLETED"
    ASSESSOR_COMPLETED = "ASSESSOR_COMPLETED"
    LAYER1_COMPLETED = "LAYER1_COMPLETED"
    LAYER2_COMPLETED = "LAYER2_COMPLETED"
    SCORING_COMPLETED = "SCORING_COMPLETED"
    DECISION_COMPLETED = "DECISION_COMPLETED"
    REPORT_COMPLETED = "REPORT_COMPLETED"


STAGE_PRIMARY_ARTIFACTS = {
    PipelineStageEnum.CONTEXT_COMPLETED: "raw_context_output.json",
    PipelineStageEnum.ASSESSOR_COMPLETED: "raw_assessor_output.json",
    PipelineStageEnum.LAYER1_COMPLETED: "layer1_validation.json",
    PipelineStageEnum.LAYER2_COMPLETED: "layer2_validation.json",
    PipelineStageEnum.SCORING_COMPLETED: "fast_scoring_assessment.json",
    PipelineStageEnum.DECISION_COMPLETED: "fast_decision_assessment.json",
    PipelineStageEnum.REPORT_COMPLETED: "v4_2_live_execution_report.json",
}


class FastStageResumptionManager:
    """Manages stage-level state, verification, artifact caching, and archival."""

    def __init__(self, run_dir: str, ticker: str, run_id: str):
        self.run_dir = run_dir
        self.ticker = ticker
        self.run_id = run_id
        self.ticker_dir = os.path.join(run_dir, ticker)
        os.makedirs(self.ticker_dir, exist_ok=True)
        self.state_file = os.path.join(self.ticker_dir, "stage_resumption_state.json")
        self.state: Dict[str, Any] = self._load_state()

    def _load_state(self) -> Dict[str, Any]:
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {
            "run_id": self.run_id,
            "ticker": self.ticker,
            "current_attempt_index": 1,
            "stages": {},
        }

    def _save_state(self):
        with open(self.state_file, "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=2)

    def is_stage_resumable(self, stage: PipelineStageEnum, input_hash: str) -> bool:
        """Determines if a stage can be skipped and its output safely reused.
        
        Requires:
        1. Stage is recorded in state or primary artifact exists.
        2. Stored input_hash matches computed input_hash exactly.
        3. Primary artifact exists on disk and is non-empty.
        """
        primary_file = os.path.join(self.ticker_dir, STAGE_PRIMARY_ARTIFACTS[stage])
        if not os.path.exists(primary_file) or os.path.getsize(primary_file) == 0:
            return False

        stage_name = stage.value
        if stage_name in self.state.get("stages", {}):
            stage_info = self.state["stages"][stage_name]
            if stage_info.get("status") == "COMPLETED" and stage_info.get("input_hash") == input_hash:
                return True

        # Fallback inspection of primary artifact if state file is fresh
        try:
            with open(primary_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                stored_hash = data.get("input_hash") or data.get("_provenance", {}).get("input_hash")
                if stored_hash and stored_hash == input_hash:
                    # Sync state
                    self.record_stage_completed(
                        stage=stage,
                        input_hash=input_hash,
                        output_hash=data.get("output_hash") or "",
                        artifact_filename=STAGE_PRIMARY_ARTIFACTS[stage],
                    )
                    return True
        except Exception:
            return False

        return False

    def load_stage_artifact(self, stage: PipelineStageEnum) -> Dict[str, Any]:
        """Loads and parses the cached artifact for a completed stage."""
        primary_file = os.path.join(self.ticker_dir, STAGE_PRIMARY_ARTIFACTS[stage])
        with open(primary_file, "r", encoding="utf-8") as f:
            return json.load(f)

    def record_stage_completed(
        self,
        stage: PipelineStageEnum,
        input_hash: str,
        output_hash: str,
        artifact_filename: str,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        """Records the successful completion of a stage."""
        stage_name = stage.value
        self.state.setdefault("stages", {})[stage_name] = {
            "status": "COMPLETED",
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "input_hash": input_hash,
            "output_hash": output_hash,
            "artifact_file": artifact_filename,
            "metadata": metadata or {},
        }
        self._save_state()

    def prepare_stage_execution(self, stage: PipelineStageEnum, current_input_hash: str):
        """Checks if an existing artifact exists with a different input_hash.
        If found, archives existing attempt artifacts to preserve forensic history
        without overwriting them in place.
        """
        primary_file = os.path.join(self.ticker_dir, STAGE_PRIMARY_ARTIFACTS[stage])
        if os.path.exists(primary_file):
            try:
                with open(primary_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    stored_hash = data.get("input_hash") or data.get("_provenance", {}).get("input_hash")
            except Exception:
                stored_hash = None

            if stored_hash and stored_hash != current_input_hash:
                # Hash mismatch: archive previous attempt artifacts
                attempt_idx = self.state.get("current_attempt_index", 1)
                archive_dir = os.path.join(self.ticker_dir, "attempts", f"attempt_{attempt_idx:02d}")
                os.makedirs(archive_dir, exist_ok=True)
                
                # Copy existing files to archive
                for fname in os.listdir(self.ticker_dir):
                    fpath = os.path.join(self.ticker_dir, fname)
                    if os.path.isfile(fpath) and fname != "stage_resumption_state.json":
                        shutil.copy2(fpath, os.path.join(archive_dir, fname))

                self.state["current_attempt_index"] = attempt_idx + 1
                # Reset downstream stages in state
                self.state["stages"] = {}
                self._save_state()
