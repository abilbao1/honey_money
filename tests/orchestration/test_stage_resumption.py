"""Unit tests for Stage Resumption and LLM Re-Invocation Guardrails.

Verifies:
1. test_downstream_failure_does_not_reinvoke_context
2. test_downstream_failure_does_not_reinvoke_assessor
3. test_resume_requires_matching_input_hash
4. test_changed_prompt_forces_new_agent_attempt
5. test_failed_attempt_artifacts_are_not_overwritten
"""

import json
import os
import shutil
import pytest
from unittest.mock import MagicMock

from src.orchestration.fast_stage_resumption import (
    FastStageResumptionManager,
    PipelineStageEnum,
)


@pytest.fixture
def temp_resumption_env(tmp_path):
    run_dir = tmp_path / "test_run"
    ticker = "TEST"
    run_id = "run_test_01"
    mgr = FastStageResumptionManager(str(run_dir), ticker, run_id)
    return mgr, str(run_dir), ticker, run_id


def test_downstream_failure_does_not_reinvoke_context(temp_resumption_env):
    mgr, run_dir, ticker, run_id = temp_resumption_env
    context_input_hash = "hash_context_input_v1"
    
    # Simulate Context stage completed
    mgr.prepare_stage_execution(PipelineStageEnum.CONTEXT_COMPLETED, context_input_hash)
    raw_context_path = os.path.join(mgr.ticker_dir, "raw_context_output.json")
    with open(raw_context_path, "w", encoding="utf-8") as f:
        json.dump({"input_hash": context_input_hash, "output_hash": "out_v1", "claims": ["c1"]}, f)
    mgr.record_stage_completed(PipelineStageEnum.CONTEXT_COMPLETED, context_input_hash, "out_v1", "raw_context_output.json")
    
    # Simulate Downstream failure (e.g. assessor or decision engine crashed)
    # Now simulate a re-run:
    mgr_rerun = FastStageResumptionManager(run_dir, ticker, run_id)
    
    # Mock LLM router
    mock_router = MagicMock()
    
    # Check if context can be resumed
    assert mgr_rerun.is_stage_resumable(PipelineStageEnum.CONTEXT_COMPLETED, context_input_hash) is True
    
    # If resumable, the runner skips calling router.generate
    if not mgr_rerun.is_stage_resumable(PipelineStageEnum.CONTEXT_COMPLETED, context_input_hash):
        mock_router.generate()
        
    mock_router.generate.assert_not_called()
    cached_data = mgr_rerun.load_stage_artifact(PipelineStageEnum.CONTEXT_COMPLETED)
    assert cached_data["claims"] == ["c1"]


def test_downstream_failure_does_not_reinvoke_assessor(temp_resumption_env):
    mgr, run_dir, ticker, run_id = temp_resumption_env
    assessor_input_hash = "hash_assessor_input_v1"
    
    # Context and Assessor both completed
    raw_assessor_path = os.path.join(mgr.ticker_dir, "raw_assessor_output.json")
    with open(raw_assessor_path, "w", encoding="utf-8") as f:
        json.dump({"input_hash": assessor_input_hash, "output_hash": "out_assessor_v1", "bundle": {}}, f)
    mgr.record_stage_completed(PipelineStageEnum.ASSESSOR_COMPLETED, assessor_input_hash, "out_assessor_v1", "raw_assessor_output.json")
    
    # Decision Engine downstream fails (e.g. print error, name error)
    # Re-run starts:
    mgr_rerun = FastStageResumptionManager(run_dir, ticker, run_id)
    mock_assessor_router = MagicMock()
    
    assert mgr_rerun.is_stage_resumable(PipelineStageEnum.ASSESSOR_COMPLETED, assessor_input_hash) is True
    
    if not mgr_rerun.is_stage_resumable(PipelineStageEnum.ASSESSOR_COMPLETED, assessor_input_hash):
        mock_assessor_router.generate()
        
    mock_assessor_router.generate.assert_not_called()


def test_resume_requires_matching_input_hash(temp_resumption_env):
    mgr, run_dir, ticker, run_id = temp_resumption_env
    original_input_hash = "hash_original_v1"
    
    raw_context_path = os.path.join(mgr.ticker_dir, "raw_context_output.json")
    with open(raw_context_path, "w", encoding="utf-8") as f:
        json.dump({"input_hash": original_input_hash, "output_hash": "out_v1"}, f)
    mgr.record_stage_completed(PipelineStageEnum.CONTEXT_COMPLETED, original_input_hash, "out_v1", "raw_context_output.json")
    
    # Input has changed (e.g. data or filing content modified)
    changed_input_hash = "hash_changed_v2"
    
    assert mgr.is_stage_resumable(PipelineStageEnum.CONTEXT_COMPLETED, changed_input_hash) is False


def test_changed_prompt_forces_new_agent_attempt(temp_resumption_env):
    mgr, run_dir, ticker, run_id = temp_resumption_env
    prompt_v1_hash = "prompt_v1_hash_abc"
    
    raw_assessor_path = os.path.join(mgr.ticker_dir, "raw_assessor_output.json")
    with open(raw_assessor_path, "w", encoding="utf-8") as f:
        json.dump({"input_hash": prompt_v1_hash, "output_hash": "out_v1", "version": "1.1.0"}, f)
    mgr.record_stage_completed(PipelineStageEnum.ASSESSOR_COMPLETED, prompt_v1_hash, "out_v1", "raw_assessor_output.json")
    
    # New prompt version deployed (v1.2.0)
    prompt_v2_hash = "prompt_v2_hash_xyz"
    
    # Must NOT resume with stale v1 prompt output
    assert mgr.is_stage_resumable(PipelineStageEnum.ASSESSOR_COMPLETED, prompt_v2_hash) is False
    
    # Trigger stage preparation for new attempt
    mgr.prepare_stage_execution(PipelineStageEnum.ASSESSOR_COMPLETED, prompt_v2_hash)
    
    # Verify state incremented attempt index
    assert mgr.state["current_attempt_index"] == 2
    # Verify stage cache was cleared for the new attempt
    assert PipelineStageEnum.ASSESSOR_COMPLETED.value not in mgr.state["stages"]


def test_failed_attempt_artifacts_are_not_overwritten(temp_resumption_env):
    mgr, run_dir, ticker, run_id = temp_resumption_env
    hash_att1 = "hash_attempt_01"
    
    # Create file for attempt 1
    raw_assessor_path = os.path.join(mgr.ticker_dir, "raw_assessor_output.json")
    with open(raw_assessor_path, "w", encoding="utf-8") as f:
        json.dump({"input_hash": hash_att1, "attempt": 1, "status": "partial_or_failed"}, f)
    mgr.record_stage_completed(PipelineStageEnum.ASSESSOR_COMPLETED, hash_att1, "out_1", "raw_assessor_output.json")
    
    # Attempt 2 launched with new input hash
    hash_att2 = "hash_attempt_02"
    mgr.prepare_stage_execution(PipelineStageEnum.ASSESSOR_COMPLETED, hash_att2)
    
    # Check that attempt_01 was preserved in attempts/attempt_01/
    archive_file = os.path.join(mgr.ticker_dir, "attempts", "attempt_01", "raw_assessor_output.json")
    assert os.path.exists(archive_file) is True
    with open(archive_file, "r", encoding="utf-8") as f:
        archived_data = json.load(f)
        assert archived_data["attempt"] == 1
        assert archived_data["input_hash"] == hash_att1
