"""脱离 Cursor IDE 的确定性视频生产状态机。

负责管理标准有序阶段、工作区状态持久化（``production/pipeline-state.json``）、
``--pause-after`` 人工审批挂起机制、``approve`` 放行恢复、``Fail Closed`` 异常捕获
以及 ``resume`` 断点续跑。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence
import hashlib
import json
import os
import time
import traceback


# 标准有序阶段定义（含 stage4_5_motion_graphics 预留钩子）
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

# 流水线总体状态常量
STATUS_IDLE = "IDLE"
STATUS_RUNNING = "RUNNING"
STATUS_WAITING_APPROVAL = "WAITING_APPROVAL"
STATUS_FAILED = "FAILED"
STATUS_COMPLETED = "COMPLETED"

# 兼容别名（用于 approve 校验外部/历史状态值）
_WAITING_APPROVAL_STATES = {STATUS_WAITING_APPROVAL, "WAITING_FOR_APPROVAL"}

# 单阶段状态常量
STAGE_PENDING = "PENDING"
STAGE_RUNNING = "RUNNING"
STAGE_COMPLETED = "COMPLETED"
STAGE_SKIPPED = "SKIPPED"
STAGE_FAILED = "FAILED"

STATE_SCHEMA_VERSION = 1


class StateMachineError(Exception):
    """状态机基础异常。"""


class InvalidStageError(StateMachineError):
    """请求了未定义的阶段名。"""


class InvalidStateTransitionError(StateMachineError):
    """非法状态转换（例如未挂起时调用 approve，或未审批时强行 resume）。"""


class StageExecutionError(StateMachineError):
    """阶段执行失败时抛出的 Fail Closed 异常。"""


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
    dry_run: bool = False
    options: Dict[str, Any] = field(default_factory=dict)


StageHandler = Callable[[PipelineContext, Dict[str, Any]], StageResult]


def utc_now_iso() -> str:
    """返回 UTC ISO-8601 时间戳字符串。"""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path: Path) -> Optional[str]:
    """计算文件 SHA256 十六进制摘要；文件不存在时返回 None。"""
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_production_dir(workspace_root: Path) -> Path:
    """定位工作区内的标准 production 目录。"""
    return Path(workspace_root).resolve() / "video-workflow" / "production"


def resolve_state_path(workspace_root: Path) -> Path:
    """定位工作区内的 pipeline-state.json 路径。"""
    return resolve_production_dir(workspace_root) / "pipeline-state.json"


def _default_stage_record(stage_name: str) -> Dict[str, Any]:
    return {
        "name": stage_name,
        "status": STAGE_PENDING,
        "started_at": None,
        "finished_at": None,
        "duration_ms": None,
        "artifacts": [],
        "artifact_sha256": {},
        "summary": "",
        "details": {},
        "error": None,
    }


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    """原子写入 JSON 文件，避免中途崩溃导致状态文件截断。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    tmp_path.write_text(encoded, encoding="utf-8")
    os.replace(tmp_path, path)


def validate_stage_name(stage_name: str) -> str:
    """校验阶段名称是否在标准有序阶段列表中。"""
    if stage_name not in PIPELINE_STAGES:
        raise InvalidStageError(
            f"未知阶段 '{stage_name}'。合法阶段: {', '.join(PIPELINE_STAGES)}"
        )
    return stage_name


def _snapshot_workspace_contracts(production_dir: Path) -> Dict[str, str]:
    """采集工作区关键契约文件的 SHA256 快照。"""
    targets = (
        "brief.yaml",
        "edit-blueprint.yaml",
        "capability-resolution.yaml",
        "final-render-contract.json",
        "canonical-subtitle-cues.json",
    )
    snapshots: Dict[str, str] = {}
    for rel in targets:
        file_path = production_dir / rel
        digest = sha256_file(file_path)
        if digest is not None:
            snapshots[rel] = digest
    return snapshots


class PipelineStateMachine:
    """确定性多阶段流水线状态机。"""

    def __init__(
        self,
        workspace_root: Path,
        workflow_root: Optional[Path] = None,
        handlers: Optional[Dict[str, StageHandler]] = None,
    ) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.workflow_root = (
            Path(workflow_root).resolve()
            if workflow_root is not None
            else Path(__file__).resolve().parent.parent
        )
        self.production_dir = resolve_production_dir(self.workspace_root)
        self.brief_path = self.production_dir / "brief.yaml"
        self.state_path = resolve_state_path(self.workspace_root)

        if handlers is None:
            from engine.stage_handlers import build_default_handlers

            self.handlers: Dict[str, StageHandler] = build_default_handlers()
        else:
            self.handlers = dict(handlers)

    def initialize_state(
        self,
        production_id: str,
        style_id: str,
        overwrite: bool = False,
    ) -> Dict[str, Any]:
        """初始化并持久化 pipeline-state.json（状态为 IDLE）。"""
        if self.state_path.is_file() and not overwrite:
            raise StateMachineError(
                f"状态文件已存在，拒绝静默覆盖: {self.state_path}"
            )
        now = utc_now_iso()
        state: Dict[str, Any] = {
            "schema_version": STATE_SCHEMA_VERSION,
            "production_id": production_id,
            "workspace_root": str(self.workspace_root),
            "style_id": style_id,
            "current_stage": None,
            "status": STATUS_IDLE,
            "pause_after": None,
            "awaiting_approval_stage": None,
            "dry_run": False,
            "created_at": now,
            "updated_at": now,
            "approvals": [],
            "last_error": None,
            "snapshots": _snapshot_workspace_contracts(self.production_dir),
            "stages": {name: _default_stage_record(name) for name in PIPELINE_STAGES},
        }
        self.save_state(state)
        return state

    def load_state(self) -> Dict[str, Any]:
        """读取持久化状态文件。"""
        if not self.state_path.is_file():
            raise StateMachineError(
                f"未找到流水线状态文件: {self.state_path}（请先执行 cli.py init）"
            )
        data = json.loads(self.state_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or "stages" not in data:
            raise StateMachineError(f"状态文件格式无效: {self.state_path}")
        # 补齐可能缺失的新阶段槽位（向后兼容）
        for name in PIPELINE_STAGES:
            data["stages"].setdefault(name, _default_stage_record(name))
        return data

    def save_state(self, state: Dict[str, Any]) -> None:
        """更新时间戳、刷新契约文件快照并原子落盘。"""
        state["updated_at"] = utc_now_iso()
        state["snapshots"] = _snapshot_workspace_contracts(self.production_dir)
        _atomic_write_json(self.state_path, state)

    def _find_next_stage_index(self, state: Dict[str, Any]) -> Optional[int]:
        """找到第一个未完成（非 COMPLETED 且非 SKIPPED）的阶段索引。"""
        stages = state["stages"]
        for idx, name in enumerate(PIPELINE_STAGES):
            st = stages[name]["status"]
            if st not in (STAGE_COMPLETED, STAGE_SKIPPED):
                return idx
        return None

    def _execute_from_index(
        self,
        state: Dict[str, Any],
        start_index: int,
        pause_after: Optional[str],
        dry_run: bool,
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if pause_after is not None:
            validate_stage_name(pause_after)

        state["pause_after"] = pause_after
        state["dry_run"] = bool(dry_run)
        state["awaiting_approval_stage"] = None
        state["last_error"] = None
        state["status"] = STATUS_RUNNING
        self.save_state(state)

        ctx = PipelineContext(
            workspace_root=self.workspace_root,
            workflow_root=self.workflow_root,
            production_dir=self.production_dir,
            brief_path=self.brief_path,
            state_path=self.state_path,
            dry_run=bool(dry_run),
            options=dict(options or {}),
        )

        for idx in range(start_index, len(PIPELINE_STAGES)):
            stage_name = PIPELINE_STAGES[idx]
            record = state["stages"][stage_name]
            handler = self.handlers.get(stage_name)
            if handler is None:
                # 缺少处理器同样按 Fail Closed 处理
                self._record_failure(
                    state,
                    stage_name,
                    RuntimeError(f"阶段 '{stage_name}' 未注册处理器"),
                    started_monotonic=time.perf_counter(),
                )
                return state

            state["current_stage"] = stage_name
            state["status"] = STATUS_RUNNING
            record["status"] = STAGE_RUNNING
            record["started_at"] = utc_now_iso()
            record["finished_at"] = None
            record["duration_ms"] = None
            record["error"] = None
            self.save_state(state)

            t0 = time.perf_counter()
            try:
                result = handler(ctx, state)
                if not isinstance(result, StageResult):
                    raise TypeError(
                        f"阶段 '{stage_name}' 处理器返回值必须为 StageResult，实际为 {type(result).__name__}"
                    )
                if result.status not in (STAGE_COMPLETED, STAGE_SKIPPED):
                    raise ValueError(
                        f"阶段 '{stage_name}' 返回了非法结束状态: {result.status}"
                    )
            except Exception as exc:  # noqa: BLE001 - Fail Closed 捕获全部异常
                self._record_failure(state, stage_name, exc, started_monotonic=t0)
                return state

            elapsed_ms = int(round((time.perf_counter() - t0) * 1000))
            artifact_hashes: Dict[str, str] = {}
            normalized_artifacts: List[str] = []
            for art in result.artifacts:
                art_path = Path(art)
                normalized_artifacts.append(str(art_path))
                digest = sha256_file(art_path)
                if digest is not None:
                    artifact_hashes[str(art_path)] = digest

            record["status"] = result.status
            record["finished_at"] = utc_now_iso()
            record["duration_ms"] = elapsed_ms
            record["artifacts"] = normalized_artifacts
            record["artifact_sha256"] = artifact_hashes
            record["summary"] = result.summary
            record["details"] = result.details
            record["error"] = None

            # 检查是否命中 --pause-after 挂起门禁（最后一个阶段无需再挂起）
            is_last_stage = idx == len(PIPELINE_STAGES) - 1
            if pause_after == stage_name and not is_last_stage:
                state["status"] = STATUS_WAITING_APPROVAL
                state["awaiting_approval_stage"] = stage_name
                self.save_state(state)
                return state

            self.save_state(state)

        state["status"] = STATUS_COMPLETED
        state["awaiting_approval_stage"] = None
        self.save_state(state)
        return state

    def _record_failure(
        self,
        state: Dict[str, Any],
        stage_name: str,
        exc: BaseException,
        started_monotonic: float,
    ) -> None:
        """Fail Closed：记录完整异常堆栈、阶段耗时并终止后续推进。"""
        elapsed_ms = int(round((time.perf_counter() - started_monotonic) * 1000))
        failed_at = utc_now_iso()
        tb_text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        err_obj = {
            "stage": stage_name,
            "error_type": type(exc).__name__,
            "message": str(exc),
            "traceback": tb_text,
            "failed_at": failed_at,
        }
        record = state["stages"][stage_name]
        record["status"] = STAGE_FAILED
        record["finished_at"] = failed_at
        record["duration_ms"] = elapsed_ms
        record["error"] = err_obj

        state["current_stage"] = stage_name
        state["status"] = STATUS_FAILED
        state["last_error"] = err_obj
        self.save_state(state)

    def run(
        self,
        pause_after: Optional[str] = None,
        dry_run: bool = False,
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """从当前未完成阶段开始持续推进状态机。"""
        state = self.load_state()
        cur_status = state.get("status")
        if cur_status in _WAITING_APPROVAL_STATES:
            raise InvalidStateTransitionError(
                f"流水线当前处于 {cur_status}（等待审批阶段: {state.get('awaiting_approval_stage')}），"
                "请先执行 approve 放行，不可绕过门禁。"
            )
        if cur_status == STATUS_COMPLETED:
            return state

        next_idx = self._find_next_stage_index(state)
        if next_idx is None:
            state["status"] = STATUS_COMPLETED
            self.save_state(state)
            return state

        return self._execute_from_index(
            state=state,
            start_index=next_idx,
            pause_after=pause_after,
            dry_run=dry_run,
            options=options,
        )

    def approve(
        self,
        pause_after: Optional[str] = None,
        dry_run: Optional[bool] = None,
        note: str = "",
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """放行处于 WAITING_APPROVAL 的门禁并继续执行后续阶段。"""
        state = self.load_state()
        cur_status = state.get("status")
        if cur_status not in _WAITING_APPROVAL_STATES:
            raise InvalidStateTransitionError(
                f"当前状态为 '{cur_status}'，并非 {STATUS_WAITING_APPROVAL}，无法执行 approve。"
            )

        approved_stage = state.get("awaiting_approval_stage") or state.get("current_stage")
        approvals = state.setdefault("approvals", [])
        approvals.append(
            {
                "stage": approved_stage,
                "approved_at": utc_now_iso(),
                "note": note,
            }
        )
        state["awaiting_approval_stage"] = None
        state["status"] = STATUS_RUNNING
        self.save_state(state)

        effective_dry_run = state.get("dry_run", False) if dry_run is None else bool(dry_run)
        next_idx = self._find_next_stage_index(state)
        if next_idx is None:
            state["status"] = STATUS_COMPLETED
            self.save_state(state)
            return state

        return self._execute_from_index(
            state=state,
            start_index=next_idx,
            pause_after=pause_after,
            dry_run=effective_dry_run,
            options=options,
        )

    def resume(
        self,
        pause_after: Optional[str] = None,
        dry_run: Optional[bool] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """从失败或中断断点恢复执行（不绕过 WAITING_APPROVAL 门禁）。"""
        state = self.load_state()
        cur_status = state.get("status")
        if cur_status in _WAITING_APPROVAL_STATES:
            raise InvalidStateTransitionError(
                f"流水线当前处于 {cur_status}，请使用 approve 命令放行审批门禁。"
            )
        if cur_status == STATUS_COMPLETED:
            return state

        next_idx = self._find_next_stage_index(state)
        if next_idx is None:
            state["status"] = STATUS_COMPLETED
            self.save_state(state)
            return state

        effective_pause = state.get("pause_after") if pause_after is None else pause_after
        effective_dry_run = state.get("dry_run", False) if dry_run is None else bool(dry_run)
        return self._execute_from_index(
            state=state,
            start_index=next_idx,
            pause_after=effective_pause,
            dry_run=effective_dry_run,
            options=options,
        )

    def get_status_summary(self) -> Dict[str, Any]:
        """生成供 CLI 终端与未来桌面端消费的标准化状态视图。"""
        state = self.load_state()
        stages_map = state["stages"]
        ordered_stages: List[Dict[str, Any]] = []
        done_count = 0
        for name in PIPELINE_STAGES:
            rec = stages_map[name]
            if rec["status"] in (STAGE_COMPLETED, STAGE_SKIPPED):
                done_count += 1
            ordered_stages.append(
                {
                    "name": name,
                    "status": rec["status"],
                    "duration_ms": rec["duration_ms"],
                    "summary": rec["summary"],
                    "artifacts": rec["artifacts"],
                    "artifact_sha256": rec["artifact_sha256"],
                    "error": (
                        {
                            "error_type": rec["error"]["error_type"],
                            "message": rec["error"]["message"],
                            "failed_at": rec["error"]["failed_at"],
                        }
                        if rec.get("error")
                        else None
                    ),
                }
            )

        total = len(PIPELINE_STAGES)
        return {
            "schema_version": state.get("schema_version", STATE_SCHEMA_VERSION),
            "production_id": state.get("production_id", ""),
            "workspace_root": state.get("workspace_root", str(self.workspace_root)),
            "style_id": state.get("style_id", ""),
            "status": state.get("status", STATUS_IDLE),
            "current_stage": state.get("current_stage"),
            "awaiting_approval_stage": state.get("awaiting_approval_stage"),
            "pause_after": state.get("pause_after"),
            "dry_run": state.get("dry_run", False),
            "progress": {
                "completed": done_count,
                "total": total,
                "percent": round((done_count / total) * 100, 1) if total else 0.0,
            },
            "updated_at": state.get("updated_at"),
            "approvals": state.get("approvals", []),
            "last_error": state.get("last_error"),
            "snapshots": state.get("snapshots", {}),
            "stages": ordered_stages,
        }


def get_pipeline_stages() -> Sequence[str]:
    """返回标准有序阶段列表。"""
    return PIPELINE_STAGES
