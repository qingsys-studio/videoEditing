"""向后兼容转发层：所有状态机实现已收口至 engine.pipeline.state_machine。"""

from __future__ import annotations

from engine.contracts.run_models import (
    PIPELINE_STAGES,
    STAGE_COMPLETED,
    STAGE_FAILED,
    STAGE_PENDING,
    STAGE_RUNNING,
    STAGE_SKIPPED,
    STAGE_STALE,
    STATE_SCHEMA_VERSION,
    STATUS_CANCELLED,
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_IDLE,
    STATUS_RUNNING,
    STATUS_WAITING_APPROVAL,
    InvalidStageError,
    InvalidStateTransitionError,
    PipelineAlreadyRunningError,
    PipelineContext,
    StageHandler,
    StageResult,
    StateMachineError,
    utc_now_iso,
    validate_stage_name,
)
from engine.pipeline.state_machine import (
    PipelineStateMachine,
    get_pipeline_stages,
    resolve_state_path,
)
from engine.storage.atomic_io import (
    atomic_write_json,
    safe_read_json as read_json_safe,
    sha256_file,
)
from engine.storage.run_store import resolve_production_dir

_atomic_write_json = atomic_write_json

__all__ = [
    "InvalidStageError",
    "InvalidStateTransitionError",
    "PIPELINE_STAGES",
    "PipelineAlreadyRunningError",
    "PipelineContext",
    "PipelineStateMachine",
    "STAGE_COMPLETED",
    "STAGE_FAILED",
    "STAGE_PENDING",
    "STAGE_RUNNING",
    "STAGE_SKIPPED",
    "STAGE_STALE",
    "STATE_SCHEMA_VERSION",
    "STATUS_CANCELLED",
    "STATUS_COMPLETED",
    "STATUS_FAILED",
    "STATUS_IDLE",
    "STATUS_RUNNING",
    "STATUS_WAITING_APPROVAL",
    "StageHandler",
    "StageResult",
    "StateMachineError",
    "_atomic_write_json",
    "atomic_write_json",
    "get_pipeline_stages",
    "read_json_safe",
    "resolve_production_dir",
    "resolve_state_path",
    "sha256_file",
    "utc_now_iso",
    "validate_stage_name",
]
