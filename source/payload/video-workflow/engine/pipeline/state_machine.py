"""收口后的确定性视频生产状态机（全库唯一允许写入 pipeline-state.json 的模块）。

核心特性：
1. 支持 Run 隔离目录（production/runs/<run_id>/pipeline-state.json）并向后兼容旧工作区路径。
2. 每次落盘自动单调递增 state_rev，供前端做防乱序覆盖保护。
3. 进程级运行租约防重入（禁止同一工作区并发进入 RUNNING）。
4. 提供 cancel_run / mark_downstream_stale / prepare_shot_rerender 等受控状态变迁方法。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
import re
import threading
import time
import traceback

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
    InvalidStateTransitionError,
    PipelineAlreadyRunningError,
    PipelineContext,
    StageHandler,
    StageRecord,
    StageResult,
    StateMachineError,
    utc_now_iso,
    validate_stage_name,
)
from engine.pipeline.state_views import build_status_summary, snapshot_contracts
from engine.storage.atomic_io import atomic_write_json, safe_read_json, sha256_file
from engine.storage.run_store import (
    get_current_run_id,
    resolve_active_run_dir,
    resolve_production_dir,
)

_WAITING_APPROVAL_STATES = {STATUS_WAITING_APPROVAL, "WAITING_FOR_APPROVAL"}
_LEASE_LOCK = threading.Lock()
_ACTIVE_LEASES: set[str] = set()


def resolve_state_path(workspace_root: Path, run_dir: Optional[Path] = None) -> Path:
    """定位 pipeline-state.json：优先指定 run_dir -> 活跃 Run 目录 -> 兼容 production/。"""
    if run_dir is not None:
        return Path(run_dir).resolve() / "pipeline-state.json"
    active = resolve_active_run_dir(workspace_root)
    if active is not None:
        return active / "pipeline-state.json"
    return resolve_production_dir(workspace_root) / "pipeline-state.json"


class PipelineStateMachine:
    """13 阶段确定性状态机（唯一合法的 pipeline-state.json 写入者）。"""

    def __init__(
        self,
        workspace_root: Path,
        workflow_root: Optional[Path] = None,
        handlers: Optional[Dict[str, StageHandler]] = None,
        run_id: Optional[str] = None,
        run_dir: Optional[Path] = None,
    ) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.workflow_root = (
            Path(workflow_root).resolve()
            if workflow_root is not None
            else Path(__file__).resolve().parents[2]
        )
        self.production_dir = resolve_production_dir(self.workspace_root)
        self.run_dir = Path(run_dir).resolve() if run_dir is not None else resolve_active_run_dir(self.workspace_root)
        self.run_id = (
            (run_id or "").strip()
            or (self.run_dir.name if self.run_dir is not None else "")
            or (get_current_run_id(self.workspace_root) or "")
        )
        self.state_path = resolve_state_path(self.workspace_root, run_dir=self.run_dir)
        # 优先读取 Run 内不可变 Brief 快照，兼容旧工作区 production/brief.yaml
        snap_brief = (self.run_dir / "brief.snapshot.yaml") if self.run_dir is not None else None
        self.brief_path = (
            snap_brief
            if (snap_brief is not None and snap_brief.is_file())
            else (self.production_dir / "brief.yaml")
        )
        if handlers is None:
            from engine.stage_handlers import build_default_handlers

            self.handlers = build_default_handlers()
        else:
            self.handlers = dict(handlers)

    @property
    def _lease_key(self) -> str:
        return str(self.state_path.resolve())

    def _acquire_lease(self) -> None:
        with _LEASE_LOCK:
            if self._lease_key in _ACTIVE_LEASES:
                raise PipelineAlreadyRunningError(
                    f"工作区已有正在执行的流水线租约: {self.workspace_root}"
                )
            _ACTIVE_LEASES.add(self._lease_key)

    def _release_lease(self) -> None:
        with _LEASE_LOCK:
            _ACTIVE_LEASES.discard(self._lease_key)

    def initialize_state(
        self,
        production_id: str,
        style_id: str,
        overwrite: bool = False,
        run_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """初始化并持久化 pipeline-state.json（状态为 IDLE，state_rev=1）。"""
        if self.state_path.is_file() and not overwrite:
            return self.load_state()
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        prev_rev = 0
        if self.state_path.is_file():
            prev = safe_read_json(self.state_path, default={})
            if isinstance(prev, dict):
                prev_rev = int(prev.get("state_rev") or 0)
        now = utc_now_iso()
        rid = (run_id or self.run_id or "").strip()
        state: Dict[str, Any] = {
            "schema_version": STATE_SCHEMA_VERSION,
            "run_id": rid,
            "state_rev": prev_rev,
            "production_id": production_id,
            "workspace_root": str(self.workspace_root),
            "style_id": style_id,
            "status": STATUS_IDLE,
            "current_stage": None,
            "awaiting_approval_stage": None,
            "pause_after": None,
            "dry_run": False,
            "created_at": now,
            "updated_at": now,
            "approvals": [],
            "last_error": None,
            "snapshots": snapshot_contracts(self.state_path.parent, self.production_dir),
            "stages": {name: StageRecord(name=name).to_dict() for name in PIPELINE_STAGES},
        }
        self.save_state(state)
        return state

    def load_state(self) -> Dict[str, Any]:
        """读取持久化状态文件并向后补齐新字段。"""
        if not self.state_path.is_file():
            raise StateMachineError(
                f"未找到流水线状态文件: {self.state_path}（请先初始化工作区）"
            )
        data = safe_read_json(self.state_path, default=None)
        if not isinstance(data, dict) or "stages" not in data:
            raise StateMachineError(f"状态文件格式无效: {self.state_path}")
        data.setdefault("schema_version", STATE_SCHEMA_VERSION)
        data.setdefault("run_id", self.run_id)
        data.setdefault("state_rev", 1)
        for name in PIPELINE_STAGES:
            data["stages"].setdefault(name, StageRecord(name=name).to_dict())
        return data

    def save_state(self, state: Dict[str, Any]) -> None:
        """递增 state_rev、刷新契约快照并原子落盘。"""
        state["state_rev"] = int(state.get("state_rev") or 0) + 1
        state["updated_at"] = utc_now_iso()
        if self.run_id and not state.get("run_id"):
            state["run_id"] = self.run_id
        state["snapshots"] = snapshot_contracts(self.state_path.parent, self.production_dir)
        atomic_write_json(self.state_path, state)

    def cancel_run(self, reason: str = "用户主动终止") -> Dict[str, Any]:
        """受控取消方法：将运行中的流水线安全复位为 CANCELLED 并递增 state_rev。"""
        if not self.state_path.is_file():
            return {}
        state = self.load_state()
        state["status"] = STATUS_CANCELLED
        cur = state.get("current_stage")
        if cur and cur in state["stages"] and state["stages"][cur].get("status") == STAGE_RUNNING:
            state["stages"][cur]["status"] = STAGE_PENDING
            state["stages"][cur]["summary"] = reason
        self.save_state(state)
        return state

    def mark_downstream_stale(self, from_stage: str, reason: str = "上游配置或蓝图已变更") -> Dict[str, Any]:
        """将 from_stage 及之后所有已执行阶段标记为 STALE，杜绝续跑误用过期产物。"""
        validate_stage_name(from_stage)
        if not self.state_path.is_file():
            return {}
        state = self.load_state()
        start_idx = PIPELINE_STAGES.index(from_stage)
        changed = False
        for name in PIPELINE_STAGES[start_idx:]:
            rec = state["stages"][name]
            if rec.get("status") in (STAGE_COMPLETED, STAGE_SKIPPED, STAGE_FAILED):
                rec["status"] = STAGE_STALE
                rec["summary"] = f"已失效 ({reason})"
                rec["error"] = None
                changed = True
        if changed:
            if state.get("status") in (STATUS_COMPLETED, STATUS_FAILED, STATUS_CANCELLED):
                state["status"] = STATUS_IDLE
            if start_idx <= PIPELINE_STAGES.index("stage2_blueprint"):
                state["awaiting_approval_stage"] = None
                if state.get("status") in _WAITING_APPROVAL_STATES:
                    state["status"] = STATUS_IDLE
            state["last_error"] = None
            self.save_state(state)
        return state

    def prepare_shot_rerender(self, shot_id: str) -> Dict[str, Any]:
        """受控单镜重渲复位：将 Stage 4.5 ~ 10 置为 STALE 并允许从 Stage 4.5 续跑。"""
        state = self.load_state()
        start_idx = PIPELINE_STAGES.index("stage4_5_motion_graphics")
        for name in PIPELINE_STAGES[start_idx:]:
            rec = state["stages"][name]
            rec["status"] = STAGE_STALE
            rec["summary"] = f"等待单镜重渲 ({shot_id})"
            rec["error"] = None
        state["current_stage"] = "stage4_5_motion_graphics"
        state["status"] = STATUS_IDLE
        state["awaiting_approval_stage"] = None
        state["last_error"] = None
        self.save_state(state)
        return state

    def _find_next_stage_index(self, state: Dict[str, Any]) -> Optional[int]:
        stages = state["stages"]
        for idx, name in enumerate(PIPELINE_STAGES):
            if stages[name]["status"] not in (STAGE_COMPLETED, STAGE_SKIPPED):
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

        self._acquire_lease()
        try:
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
                run_id=self.run_id,
                run_dir=self.run_dir,
                dry_run=bool(dry_run),
                options=dict(options or {}),
            )

            for idx in range(start_index, len(PIPELINE_STAGES)):
                stage_name = PIPELINE_STAGES[idx]
                record = state["stages"][stage_name]
                handler = self.handlers.get(stage_name)
                if handler is None:
                    self._record_failure(state, stage_name, RuntimeError(f"阶段 '{stage_name}' 未注册处理器"), time.perf_counter())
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
                        raise TypeError(f"阶段 '{stage_name}' 返回值必须为 StageResult")
                    if result.status not in (STAGE_COMPLETED, STAGE_SKIPPED):
                        raise ValueError(f"阶段 '{stage_name}' 返回了非法状态: {result.status}")
                except Exception as exc:  # noqa: BLE001
                    self._record_failure(state, stage_name, exc, t0)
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

                is_last = idx == len(PIPELINE_STAGES) - 1
                if pause_after == stage_name and not is_last:
                    state["status"] = STATUS_WAITING_APPROVAL
                    state["awaiting_approval_stage"] = stage_name
                    self.save_state(state)
                    return state

                self.save_state(state)

            state["status"] = STATUS_COMPLETED
            state["awaiting_approval_stage"] = None
            self.save_state(state)
            return state
        finally:
            self._release_lease()

    def _record_failure(self, state: Dict[str, Any], stage_name: str, exc: BaseException, started_monotonic: float) -> None:
        elapsed_ms = int(round((time.perf_counter() - started_monotonic) * 1000))
        failed_at = utc_now_iso()
        clean_msg = re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]", "", str(exc) or "")
        is_cancelled = "PIPELINE_CANCELLED" in clean_msg
        first_line = next((ln.strip() for ln in clean_msg.splitlines() if ln.strip()), clean_msg)[:220]
        tb_text = re.sub(
            r"\x1b\[[0-9;?]*[ -/]*[@-~]",
            "",
            "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)),
        )
        err_obj = {
            "stage": stage_name,
            "error_type": "PipelineCancelled" if is_cancelled else type(exc).__name__,
            "summary": "任务已被用户主动终止" if is_cancelled else first_line,
            "message": clean_msg,
            "traceback": tb_text,
            "failed_at": failed_at,
        }
        record = state["stages"][stage_name]
        record["status"] = STAGE_PENDING if is_cancelled else STAGE_FAILED
        record["finished_at"] = failed_at
        record["duration_ms"] = elapsed_ms
        record["error"] = None if is_cancelled else err_obj
        if is_cancelled:
            record["summary"] = "已取消"
        state["current_stage"] = stage_name
        state["status"] = STATUS_CANCELLED if is_cancelled else STATUS_FAILED
        state["last_error"] = None if is_cancelled else err_obj
        self.save_state(state)

    def run(self, pause_after: Optional[str] = None, dry_run: bool = False, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        state = self.load_state()
        cur = state.get("status")
        if cur in _WAITING_APPROVAL_STATES:
            raise InvalidStateTransitionError(
                f"流水线当前处于 {cur}（等待审批阶段: {state.get('awaiting_approval_stage')}），请先执行 approve 放行。"
            )
        if cur == STATUS_COMPLETED:
            return state
        next_idx = self._find_next_stage_index(state)
        if next_idx is None:
            state["status"] = STATUS_COMPLETED
            self.save_state(state)
            return state
        return self._execute_from_index(state, next_idx, pause_after, dry_run, options)

    def approve(
        self,
        pause_after: Optional[str] = None,
        dry_run: Optional[bool] = None,
        note: str = "",
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        state = self.load_state()
        cur = state.get("status")
        if cur not in _WAITING_APPROVAL_STATES:
            raise InvalidStateTransitionError(f"当前状态为 '{cur}'，并非 {STATUS_WAITING_APPROVAL}，无法执行 approve。")
        approved_stage = state.get("awaiting_approval_stage") or state.get("current_stage")
        state.setdefault("approvals", []).append(
            {"stage": approved_stage, "approved_at": utc_now_iso(), "note": note}
        )
        state["awaiting_approval_stage"] = None
        state["status"] = STATUS_RUNNING
        self.save_state(state)
        eff_dry = state.get("dry_run", False) if dry_run is None else bool(dry_run)
        next_idx = self._find_next_stage_index(state)
        if next_idx is None:
            state["status"] = STATUS_COMPLETED
            self.save_state(state)
            return state
        return self._execute_from_index(state, next_idx, pause_after, eff_dry, options)

    def resume(
        self,
        pause_after: Optional[str] = None,
        dry_run: Optional[bool] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        state = self.load_state()
        cur = state.get("status")
        if cur in _WAITING_APPROVAL_STATES:
            raise InvalidStateTransitionError(f"流水线当前处于 {cur}，请使用 approve 放行审批门禁。")
        if cur == STATUS_COMPLETED:
            return state
        next_idx = self._find_next_stage_index(state)
        if next_idx is None:
            state["status"] = STATUS_COMPLETED
            self.save_state(state)
            return state
        eff_pause = state.get("pause_after") if pause_after is None else pause_after
        eff_dry = state.get("dry_run", False) if dry_run is None else bool(dry_run)
        # 断点恢复自愈：若卡在 Stage 9 且缺少 final-render-contract.json，自动回退重跑 Stage 8 补写契约
        if not eff_dry and PIPELINE_STAGES[next_idx] == "stage9_post_render_qa":
            eff_dir = self.run_dir if self.run_dir is not None else self.production_dir
            if not (eff_dir / "final-render-contract.json").is_file() and not (self.production_dir / "final-render-contract.json").is_file():
                s8_idx = PIPELINE_STAGES.index("stage8_render")
                state["stages"]["stage8_render"]["status"] = STAGE_PENDING
                state["stages"]["stage8_render"]["error"] = None
                self.save_state(state)
                next_idx = s8_idx
        return self._execute_from_index(state, next_idx, eff_pause, eff_dry, options)

    def get_status_summary(self) -> Dict[str, Any]:
        return build_status_summary(self.load_state(), self.workspace_root, self.run_id)


def get_pipeline_stages() -> Sequence[str]:
    """返回标准有序阶段列表。"""
    return PIPELINE_STAGES
