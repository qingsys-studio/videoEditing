"""流水线核心契约模型与状态常量（严格底层模块，仅依赖 Python 标准库）。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


# 标准有序阶段定义（13 阶段）
PIPELINE_STAGES: tuple[str, ...] = (
    "stage0_preflight",
    "stage1_media_audit",
    "stage2_blueprint",
    "stage2_5_tts_align",
    "stage3_capability_resolution",
    "stage4_execution_plan",
    "stage4_5_motion_graphics",
    "stage5_assembly",
    "stage6_finishing",
    "stage7_prerender_qa",
    "stage8_render",
    "stage9_post_render_qa",
    "stage10_closeout",
)

# 流水线总体状态集合
STATUS_IDLE = "IDLE"
STATUS_RUNNING = "RUNNING"
STATUS_WAITING_APPROVAL = "WAITING_APPROVAL"
STATUS_FAILED = "FAILED"
STATUS_CANCELLED = "CANCELLED"
STATUS_COMPLETED = "COMPLETED"

# 单阶段状态集合（Phase 1 新增 STALE 失效态）
STAGE_PENDING = "PENDING"
STAGE_RUNNING = "RUNNING"
STAGE_COMPLETED = "COMPLETED"
STAGE_SKIPPED = "SKIPPED"
STAGE_FAILED = "FAILED"
STAGE_STALE = "STALE"

STATE_SCHEMA_VERSION = 2


class StateMachineError(RuntimeError):
    """状态机执行与持久化错误基类。"""


class InvalidStageError(StateMachineError):
    """传入了未定义的阶段名。"""


class InvalidStateTransitionError(StateMachineError):
    """非法的状态转换请求。"""


class PipelineAlreadyRunningError(InvalidStateTransitionError):
    """当前工作区已有活跃运行租约，禁止并发重入。"""


class CommandRejectedError(StateMachineError):
    """命令总线校验未通过或当前状态拒绝该命令。"""


def utc_now_iso() -> str:
    """返回 UTC ISO-8601 时间戳字符串。"""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def validate_stage_name(stage_name: str) -> str:
    """校验阶段名称是否在标准有序阶段列表中。"""
    if stage_name not in PIPELINE_STAGES:
        raise InvalidStageError(
            f"未知阶段 '{stage_name}'。合法阶段: {', '.join(PIPELINE_STAGES)}"
        )
    return stage_name


@dataclass
class StageResult:
    """单个阶段处理器的结构化返回结果。"""

    status: str = STAGE_COMPLETED  # STAGE_COMPLETED | STAGE_SKIPPED
    summary: str = ""
    artifacts: List[str] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PipelineContext:
    """传递给各阶段处理器的只读/派生上下文。"""

    workspace_root: Path
    workflow_root: Path
    production_dir: Path
    brief_path: Path
    state_path: Path
    run_id: str = ""
    run_dir: Optional[Path] = None
    dry_run: bool = False
    options: Dict[str, Any] = field(default_factory=dict)


StageHandler = Callable[[PipelineContext, Dict[str, Any]], StageResult]


@dataclass
class StageRecord:
    """单阶段持久化记录契约。"""

    name: str
    status: str = STAGE_PENDING
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    duration_ms: Optional[int] = None
    artifacts: List[str] = field(default_factory=list)
    artifact_sha256: Dict[str, str] = field(default_factory=dict)
    summary: str = ""
    details: Dict[str, Any] = field(default_factory=dict)
    error: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RunManifest:
    """单次 Run 的不可变元信息清单。"""

    run_id: str
    workspace_root: str
    run_dir: str
    created_at: str
    style_id: str
    production_id: str
    reason: str = "new_run"
    brief_snapshot_path: str = ""
    config_snapshot_path: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PipelineState:
    """流水线持久化状态契约（含单调递增 state_rev 与 run_id）。"""

    schema_version: int = STATE_SCHEMA_VERSION
    run_id: str = ""
    state_rev: int = 1
    production_id: str = ""
    workspace_root: str = ""
    style_id: str = ""
    status: str = STATUS_IDLE
    current_stage: Optional[str] = None
    awaiting_approval_stage: Optional[str] = None
    pause_after: Optional[str] = None
    dry_run: bool = False
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)
    approvals: List[Dict[str, Any]] = field(default_factory=list)
    last_error: Optional[Dict[str, Any]] = None
    snapshots: Dict[str, Optional[str]] = field(default_factory=dict)
    stages: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PipelineCommand:
    """CommandBus 受理的统一状态变更命令契约。"""

    name: str
    workspace_root: Path
    payload: Dict[str, Any] = field(default_factory=dict)
    issued_at: str = field(default_factory=utc_now_iso)
