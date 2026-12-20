"""统一命令总线（CommandBus）：收口全部状态变更入口，严禁外部旁路改写 pipeline-state.json。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Optional
import threading

from engine.contracts.run_models import (
    CommandRejectedError,
    PipelineCommand,
    STATUS_CANCELLED,
)
from engine.pipeline.process_supervisor import DEFAULT_SUPERVISOR, ProcessSupervisor
from engine.pipeline.state_machine import PipelineStateMachine
from engine.storage.atomic_io import atomic_write_json, atomic_write_yaml, safe_read_json, safe_read_yaml
from engine.storage.config_store import build_config_snapshot
from engine.storage.run_store import (
    archive_legacy_blueprint,
    create_run,
    resolve_active_run_dir,
    resolve_effective_work_dir,
    resolve_production_dir,
    save_approved_blueprint,
)


@dataclass
class CommandExecutionResult:
    """CommandBus 统一执行回执。"""

    ok: bool
    command: str
    run_id: str = ""
    state_rev: int = 0
    summary: Dict[str, Any] = field(default_factory=dict)
    data: Dict[str, Any] = field(default_factory=dict)


class CommandBus:
    """所有流水线与工作区状态变更的单一权威入口。"""

    def __init__(
        self,
        workflow_root: Path,
        supervisor: Optional[ProcessSupervisor] = None,
    ) -> None:
        self.workflow_root = Path(workflow_root).resolve()
        self.supervisor = supervisor or DEFAULT_SUPERVISOR

    def dispatch(self, cmd: PipelineCommand) -> CommandExecutionResult:
        handlers: Dict[str, Callable[[PipelineCommand], CommandExecutionResult]] = {
            "StartNewRun": self._handle_start_new_run,
            "ApproveRun": self._handle_approve_run,
            "ResumeRun": self._handle_resume_run,
            "CancelRun": self._handle_cancel_run,
            "SaveBlueprint": self._handle_save_blueprint,
            "RerenderShot": self._handle_rerender_shot,
            "UpdateWorkspaceConfig": self._handle_update_workspace_config,
        }
        fn = handlers.get(cmd.name)
        if fn is None:
            raise CommandRejectedError(f"未注册的命令类型: {cmd.name}")
        return fn(cmd)

    def _load_brief(self, ws: Path) -> Dict[str, Any]:
        brief = safe_read_yaml(resolve_production_dir(ws) / "brief.yaml", default={})
        return brief if isinstance(brief, dict) else {}

    def _handle_start_new_run(self, cmd: PipelineCommand) -> CommandExecutionResult:
        ws = cmd.workspace_root.resolve()
        p = cmd.payload
        brief = p.get("brief") if isinstance(p.get("brief"), dict) else self._load_brief(ws)
        if not brief:
            raise CommandRejectedError("工作区尚未初始化 brief.yaml，无法创建新 Run")

        archive_legacy_blueprint(ws)
        cfg_snap = build_config_snapshot(self.workflow_root)
        manifest = create_run(
            workspace_root=ws,
            workflow_root=self.workflow_root,
            brief=brief,
            config_snapshot=cfg_snap,
            reason=str(p.get("reason") or "new_run"),
        )
        run_dir = Path(manifest.run_dir)
        sm = PipelineStateMachine(
            workspace_root=ws,
            workflow_root=self.workflow_root,
            run_id=manifest.run_id,
            run_dir=run_dir,
        )
        sm.initialize_state(
            production_id=manifest.production_id,
            style_id=manifest.style_id,
            overwrite=True,
            run_id=manifest.run_id,
        )

        auto_approve = bool(p.get("auto_approve", False))
        pause_after = p.get("pause_after")
        if not auto_approve and pause_after is None:
            pause_after = "stage2_blueprint"

        if bool(p.get("execute_now", True)):
            opts = dict(p.get("options") or {})
            opts.setdefault("regenerate_blueprint", True)
            opts["run_id"] = manifest.run_id
            sm.run(pause_after=pause_after, dry_run=bool(p.get("dry_run", False)), options=opts)

        summary = sm.get_status_summary()
        return CommandExecutionResult(
            ok=True,
            command=cmd.name,
            run_id=manifest.run_id,
            state_rev=int(summary.get("state_rev") or 1),
            summary=summary,
            data={"manifest": manifest.to_dict()},
        )

    def _handle_approve_run(self, cmd: PipelineCommand) -> CommandExecutionResult:
        ws = cmd.workspace_root.resolve()
        p = cmd.payload
        sm = PipelineStateMachine(workspace_root=ws, workflow_root=self.workflow_root)
        opts = dict(p.get("options") or {})
        opts["run_id"] = sm.run_id
        sm.approve(
            pause_after=p.get("pause_after"),
            dry_run=p.get("dry_run"),
            note=str(p.get("note") or ""),
            options=opts,
        )
        summary = sm.get_status_summary()
        return CommandExecutionResult(
            ok=True,
            command=cmd.name,
            run_id=sm.run_id,
            state_rev=int(summary.get("state_rev") or 1),
            summary=summary,
        )

    def _handle_resume_run(self, cmd: PipelineCommand) -> CommandExecutionResult:
        ws = cmd.workspace_root.resolve()
        p = cmd.payload
        sm = PipelineStateMachine(workspace_root=ws, workflow_root=self.workflow_root)
        work_dir = sm.run_dir or resolve_production_dir(ws)
        # 断点恢复前自动清理上次失败遗留的损坏 TSX
        gen_dir = work_dir / "generated-scenes"
        if gen_dir.is_dir():
            for tsx in gen_dir.rglob("ShotScene.tsx"):
                tsx.unlink(missing_ok=True)
        opts = dict(p.get("options") or {})
        opts["run_id"] = sm.run_id
        sm.resume(
            pause_after=p.get("pause_after"),
            dry_run=p.get("dry_run"),
            options=opts,
        )
        summary = sm.get_status_summary()
        return CommandExecutionResult(
            ok=True,
            command=cmd.name,
            run_id=sm.run_id,
            state_rev=int(summary.get("state_rev") or 1),
            summary=summary,
        )

    def _handle_cancel_run(self, cmd: PipelineCommand) -> CommandExecutionResult:
        ws = cmd.workspace_root.resolve()
        p = cmd.payload
        cancel_ev = p.get("cancel_event")
        if isinstance(cancel_ev, threading.Event):
            cancel_ev.set()
        sm = PipelineStateMachine(workspace_root=ws, workflow_root=self.workflow_root)
        killed = self.supervisor.cancel_run(sm.run_id or "default")
        if not killed:
            killed = self.supervisor.cancel_all()
        sm.cancel_run(reason=str(p.get("reason") or "已终止"))
        summary = sm.get_status_summary() if sm.state_path.is_file() else {"status": STATUS_CANCELLED}
        return CommandExecutionResult(
            ok=True,
            command=cmd.name,
            run_id=sm.run_id,
            state_rev=int(summary.get("state_rev") or 0),
            summary=summary,
            data={"cancelled": True, "killed_processes": killed, "status": STATUS_CANCELLED},
        )

    def _handle_save_blueprint(self, cmd: PipelineCommand) -> CommandExecutionResult:
        ws = cmd.workspace_root.resolve()
        p = cmd.payload
        blueprint = p.get("blueprint")
        if not isinstance(blueprint, dict):
            raise CommandRejectedError("blueprint 必须为 JSON 对象")

        work_dir = resolve_effective_work_dir(ws)
        brief = self._load_brief(ws)
        media_audit = safe_read_json(work_dir / "media-audit.json", default=None)
        if media_audit is None:
            media_audit = safe_read_json(resolve_production_dir(ws) / "media-audit.json", default=None)

        if not bool(p.get("skip_validation", False)):
            from engine.blueprint_planner import validate_edit_blueprint

            errs = validate_edit_blueprint(blueprint, brief=brief, media_audit=media_audit)
            if errs:
                raise CommandRejectedError("分镜蓝图未通过强校验: " + "; ".join(errs))

        bp_path = save_approved_blueprint(work_dir, blueprint)
        # 同步清理旧派生 timeline-aligned.yaml，强制 Stage 2.5 重新对齐
        aligned_path = work_dir / "timeline-aligned.yaml"
        if aligned_path.is_file():
            aligned_path.unlink(missing_ok=True)

        sm = PipelineStateMachine(workspace_root=ws, workflow_root=self.workflow_root)
        if sm.state_path.is_file():
            sm.mark_downstream_stale("stage2_5_tts_align", reason="分镜蓝图已编辑")
            summary = sm.get_status_summary()
        else:
            summary = {}

        return CommandExecutionResult(
            ok=True,
            command=cmd.name,
            run_id=sm.run_id,
            state_rev=int(summary.get("state_rev") or 0),
            summary=summary,
            data={"saved": True, "blueprint_path": str(bp_path), "blueprint": blueprint},
        )

    def _handle_rerender_shot(self, cmd: PipelineCommand) -> CommandExecutionResult:
        ws = cmd.workspace_root.resolve()
        shot_id = str(cmd.payload.get("shot_id") or "").strip()
        if not shot_id:
            raise CommandRejectedError("缺少 shot_id")

        work_dir = resolve_effective_work_dir(ws)
        rendered_dir = work_dir / "rendered-graphics"
        (rendered_dir / f"{shot_id}.mp4").unlink(missing_ok=True)
        (rendered_dir / f"{shot_id}.mov").unlink(missing_ok=True)
        cache_idx = rendered_dir / ".cache-index.json"
        if cache_idx.is_file():
            doc = safe_read_json(cache_idx, default={})
            if isinstance(doc, dict) and shot_id in doc:
                doc.pop(shot_id, None)
                atomic_write_json(cache_idx, doc)

        sm = PipelineStateMachine(workspace_root=ws, workflow_root=self.workflow_root)
        sm.prepare_shot_rerender(shot_id)
        summary = sm.get_status_summary()
        return CommandExecutionResult(
            ok=True,
            command=cmd.name,
            run_id=sm.run_id,
            state_rev=int(summary.get("state_rev") or 1),
            summary=summary,
            data={"shot_id": shot_id},
        )

    def _handle_update_workspace_config(self, cmd: PipelineCommand) -> CommandExecutionResult:
        ws = cmd.workspace_root.resolve()
        p = cmd.payload
        brief = p.get("brief")
        if not isinstance(brief, dict):
            raise CommandRejectedError("UpdateWorkspaceConfig 缺少有效的 brief 字典")

        prod = resolve_production_dir(ws)
        prod.mkdir(parents=True, exist_ok=True)
        atomic_write_yaml(prod / "brief.yaml", brief)

        stale_from = str(p.get("stale_from_stage") or "").strip()
        summary: Dict[str, Any] = {}
        sm = PipelineStateMachine(workspace_root=ws, workflow_root=self.workflow_root)
        if stale_from and sm.state_path.is_file():
            sm.mark_downstream_stale(stale_from, reason=str(p.get("reason") or "工作区配置已更新"))
            summary = sm.get_status_summary()
        elif resolve_active_run_dir(ws) is not None and sm.state_path.is_file():
            summary = sm.get_status_summary()

        return CommandExecutionResult(
            ok=True,
            command=cmd.name,
            run_id=sm.run_id,
            state_rev=int(summary.get("state_rev") or 0),
            summary=summary,
            data={"brief": brief, "stale_from_stage": stale_from},
        )
