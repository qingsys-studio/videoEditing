"""流水线控制薄路由：所有状态变更统一经由 CommandBus，绝不旁路改写 pipeline-state.json。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional
import json
import threading

from engine.api.app import StudioAppContext
from engine.api.routes_workspace import load_brief
from engine.cinema.shot_refiner import refine_shot_with_instruction
from engine.contracts.run_models import PipelineCommand, StateMachineError
from engine.pipeline.process_supervisor import strip_ansi
from engine.pipeline.state_machine import PipelineStateMachine
from engine.storage.run_store import load_effective_blueprint, resolve_effective_work_dir


def cancel_pipeline(ctx: StudioAppContext) -> Dict[str, Any]:
    """经由 CommandBus 取消当前 Run 并强杀活跃子进程池。"""
    ws = ctx.active_workspace
    ctx._cancel_event.set()
    ctx.append_log("warn", "收到用户「终止运行」指令，正在中止活跃子进程池并复位状态机...")
    if ws is None:
        ctx.set_pipeline_running(False)
        return {"cancelled": True, "status": "CANCELLED"}

    res = ctx.command_bus.dispatch(
        PipelineCommand(
            name="CancelRun",
            workspace_root=ws,
            payload={"cancel_event": ctx._cancel_event, "reason": "已终止"},
        )
    )
    ctx.set_live_progress({})
    ctx.set_pipeline_running(False)
    if res.summary:
        ctx.event_bus.publish("pipeline_state", res.summary)
    ctx.event_bus.publish(
        "workspace_updated",
        {"workspace_root": str(ws), "run_id": res.run_id, "state_rev": res.state_rev},
    )
    return {"cancelled": True, "status": "CANCELLED", "run_id": res.run_id, "state_rev": res.state_rev}


def save_blueprint(ctx: StudioAppContext, blueprint: Dict[str, Any], skip_validation: bool = False) -> Dict[str, Any]:
    """经由 CommandBus 校验并落盘分镜蓝图，自动将下游 Stage 2.5~10 标为 STALE。"""
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("尚未打开工作空间")
    res = ctx.command_bus.dispatch(
        PipelineCommand(
            name="SaveBlueprint",
            workspace_root=ws,
            payload={"blueprint": blueprint, "skip_validation": skip_validation},
        )
    )
    if res.summary:
        ctx.event_bus.publish("pipeline_state", res.summary)
    ctx.event_bus.publish(
        "blueprint_updated",
        {"workspace_root": str(ws), "run_id": res.run_id, "state_rev": res.state_rev},
    )
    return {"saved": True, "blueprint": blueprint, "run_id": res.run_id, "state_rev": res.state_rev}


def rerender_single_shot(ctx: StudioAppContext, shot_id: str, dry_run: bool = False) -> Dict[str, Any]:
    """经由 CommandBus 清理单镜缓存并复位 Stage 4.5~10，随后异步续跑。"""
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("尚未打开工作空间")
    res = ctx.command_bus.dispatch(
        PipelineCommand(
            name="RerenderShot",
            workspace_root=ws,
            payload={"shot_id": shot_id},
        )
    )
    if res.summary:
        ctx.event_bus.publish("pipeline_state", res.summary)
    return start_pipeline_async(ctx, action="resume", dry_run=dry_run)


def refine_single_shot(
    ctx: StudioAppContext,
    *,
    shot_id: str,
    instruction: str,
    rerender: bool = True,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """单镜导演精调：按自然语言更新单镜电影语法并重新编译程序指令，可选立即单镜重渲。"""
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("尚未打开工作空间")
    work_dir = resolve_effective_work_dir(ws)
    bp = load_effective_blueprint(work_dir)
    if not bp:
        raise ValueError("当前工作区尚无分镜蓝图，请先生成分镜")
    shots = (bp.get("assembly_plan") or {}).get("shots") or []
    target_idx = next((i for i, s in enumerate(shots) if isinstance(s, dict) and s.get("shot_id") == shot_id), -1)
    if target_idx < 0:
        raise ValueError(f"未找到镜头: {shot_id}")

    updated_shot, notes = refine_shot_with_instruction(
        workspace_root=ws,
        workflow_root=ctx.workflow_root,
        shot=shots[target_idx],
        shot_index=target_idx,
        instruction=instruction,
    )
    shots[target_idx] = updated_shot
    save_res = save_blueprint(ctx, bp, skip_validation=True)
    if rerender:
        rerender_single_shot(ctx, shot_id=shot_id, dry_run=dry_run)
    return {"ok": True, "shot_id": shot_id, "notes": notes, "shot": updated_shot, "rerendered": rerender, "run_id": save_res.get("run_id")}


def start_pipeline_async(
    ctx: StudioAppContext,
    action: str,
    pause_after: Optional[str] = None,
    dry_run: bool = False,
    note: str = "",
    reset_before_run: bool = False,
    regenerate_blueprint: bool = False,
    auto_approve: bool = False,
) -> Dict[str, Any]:
    """在后台守护线程中经由 CommandBus 驱动流水线执行，并实时广播带 run_id / state_rev 的 SSE。"""
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("尚未打开工作空间")
    if not ctx._pipeline_lock.acquire(blocking=False):
        raise StateMachineError("流水线正在运行中，请等待当前任务完成或点击「终止运行」")

    ctx._cancel_event.clear()
    ctx.set_live_progress({"stage": "", "message": f"正在准备执行: {action}...", "sub_current": 0, "sub_total": 0})
    ctx.set_pipeline_running(True)

    def _on_progress(msg: str, cur: int, total: int) -> None:
        prog = {"message": msg, "sub_current": cur, "sub_total": total}
        ctx.set_live_progress(prog)
        lvl = "warn" if any(k in msg for k in ("WARN", "降级", "超时", "失败", "exit=")) else "info"
        ctx.append_log(lvl, msg)
        ctx.event_bus.publish("stage_progress", prog)

    def _worker() -> None:
        stop_poll = threading.Event()

        def _poll_state() -> None:
            last_sig = ""
            while not stop_poll.is_set():
                try:
                    sm_r = PipelineStateMachine(workspace_root=ws, workflow_root=ctx.workflow_root)
                    if sm_r.state_path.is_file():
                        summary = sm_r.get_status_summary()
                        sig = json.dumps(summary, ensure_ascii=False, sort_keys=True)
                        if sig != last_sig:
                            last_sig = sig
                            ctx.event_bus.publish("pipeline_state", summary)
                except Exception:  # noqa: BLE001
                    pass
                stop_poll.wait(0.8)

        poller = threading.Thread(target=_poll_state, daemon=True)
        poller.start()
        try:
            opts = {
                "progress_callback": _on_progress,
                "cancel_event": ctx._cancel_event,
                "regenerate_blueprint": bool(regenerate_blueprint),
            }
            ctx.append_log("info", f"开始执行流水线动作: {action}")
            if action == "run":
                cmd = PipelineCommand(
                    name="StartNewRun",
                    workspace_root=ws,
                    payload={
                        "brief": load_brief(ws),
                        "pause_after": pause_after,
                        "dry_run": dry_run,
                        "auto_approve": auto_approve,
                        "reason": "ui_run" if reset_before_run else "run",
                        "options": opts,
                    },
                )
            elif action == "approve":
                cmd = PipelineCommand(
                    name="ApproveRun",
                    workspace_root=ws,
                    payload={"pause_after": pause_after, "dry_run": dry_run, "note": note, "options": opts},
                )
            elif action == "resume":
                cmd = PipelineCommand(
                    name="ResumeRun",
                    workspace_root=ws,
                    payload={"pause_after": pause_after, "dry_run": dry_run, "options": opts},
                )
            else:
                raise ValueError(f"未知流水线动作: {action}")

            res = ctx.command_bus.dispatch(cmd)
            if res.summary:
                ctx.event_bus.publish("pipeline_state", res.summary)
            ctx.event_bus.publish(
                "workspace_updated",
                {"workspace_root": str(ws), "run_id": res.run_id, "state_rev": res.state_rev},
            )
        except Exception as exc:  # noqa: BLE001
            clean_err = strip_ansi(str(exc))
            ctx.append_log("error", f"流水线异常: {clean_err[:400]}")
            try:
                if ctx._cancel_event.is_set():
                    ctx.command_bus.dispatch(
                        PipelineCommand(name="CancelRun", workspace_root=ws, payload={"reason": "已终止"})
                    )
                sm_err = PipelineStateMachine(workspace_root=ws, workflow_root=ctx.workflow_root)
                if sm_err.state_path.is_file():
                    summary = sm_err.get_status_summary()
                    ctx.event_bus.publish("pipeline_state", summary)
                    ctx.event_bus.publish(
                        "workspace_updated",
                        {"workspace_root": str(ws), "run_id": summary.get("run_id", ""), "state_rev": summary.get("state_rev", 0)},
                    )
            except Exception:  # noqa: BLE001
                pass
        finally:
            stop_poll.set()
            poller.join(timeout=1.5)
            ctx.set_live_progress({})
            ctx.set_pipeline_running(False)
            ctx._pipeline_lock.release()

    threading.Thread(target=_worker, daemon=True).start()
    return {"started": True, "action": action, "workspace_root": str(ws)}
