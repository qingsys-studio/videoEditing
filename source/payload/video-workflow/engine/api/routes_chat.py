"""薄聊天与提案确认门控网关（严格 ≤ 250 行）：对接 DirectorAgentService 与 CommandBus。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Generator, List, Optional
import os

from engine.agent.director_service import (
    DirectorAgentService,
    append_system_feedback,
    save_chat_messages,
    truncate_and_prepare_resend,
)
from engine.agent.proposal_store import (
    PROPOSAL_CONFIRMED,
    PROPOSAL_EXPIRED,
    PROPOSAL_FAILED,
    PROPOSAL_REJECTED,
    get_proposal,
    update_proposal_status,
    validate_proposal_freshness,
)
from engine.api.app import StudioAppContext
from engine.api.routes_pipeline import rerender_single_shot, save_blueprint, start_pipeline_async
from engine.api.routes_workspace import get_workspace_snapshot, open_or_update_workspace
from engine.contracts.run_models import PipelineCommand, STATUS_WAITING_APPROVAL
from engine.pipeline.state_machine import PipelineStateMachine
from engine.storage.run_store import load_effective_blueprint, resolve_effective_work_dir


def _get_agent_service(ctx: StudioAppContext) -> DirectorAgentService:
    svc = getattr(ctx, "_director_agent", None)
    if svc is None:
        svc = DirectorAgentService(workflow_root=ctx.workflow_root)
        setattr(ctx, "_director_agent", svc)
    return svc


def stream_director_chat(
    ctx: StudioAppContext,
    message: str,
    *,
    stream_id: Optional[str] = None,
) -> Generator[Dict[str, Any], None, None]:
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("请先在左侧边栏选择或新建一个工作空间")
    return _get_agent_service(ctx).stream_turn(ws, message, stream_id=stream_id)


def abort_director_chat(ctx: StudioAppContext, stream_id: str) -> Dict[str, Any]:
    aborted = _get_agent_service(ctx).abort_stream(stream_id)
    return {"aborted": aborted, "stream_id": stream_id}


def clear_chat_history(ctx: StudioAppContext) -> Dict[str, Any]:
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("尚未打开工作空间")
    save_chat_messages(ws, [])
    ctx.event_bus.publish("chat_cleared", {"workspace_root": str(ws)})
    return {"cleared": True, "workspace": get_workspace_snapshot(ctx, ws)}


def truncate_chat_history(ctx: StudioAppContext, message_id: str) -> Dict[str, Any]:
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("尚未打开工作空间")
    res = truncate_and_prepare_resend(ws, message_id)
    snap = get_workspace_snapshot(ctx, ws)
    ctx.event_bus.publish("workspace_updated", {"workspace_root": str(ws), "run_id": snap["run_id"], "state_rev": snap["state_rev"]})
    return {**res, "workspace": snap}


def reject_proposal(ctx: StudioAppContext, proposal_id: str) -> Dict[str, Any]:
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("尚未打开工作空间")
    prop = get_proposal(ws, proposal_id)
    if prop is None:
        raise FileNotFoundError(f"未找到提案: {proposal_id}")
    updated = update_proposal_status(ws, proposal_id, status=PROPOSAL_REJECTED, result_message="用户已取消该提案")
    snap = get_workspace_snapshot(ctx, ws)
    ctx.event_bus.publish("workspace_updated", {"workspace_root": str(ws), "run_id": snap["run_id"], "state_rev": snap["state_rev"]})
    return {"proposal": updated, "workspace": snap}


def _apply_shot_edits(bp: Dict[str, Any], edits: List[Dict[str, Any]]) -> List[str]:
    shots = ((bp.get("assembly_plan") or {}).get("shots") or [])
    beats = bp.get("beats") or []
    notes: List[str] = []
    for ed in edits:
        if not isinstance(ed, dict):
            continue
        target_sh = None
        sid = str(ed.get("shot_id") or "").strip().upper()
        if sid:
            target_sh = next((s for s in shots if isinstance(s, dict) and str(s.get("shot_id") or "").upper() == sid), None)
        if target_sh is None and ed.get("shot_index"):
            idx = int(ed["shot_index"]) - 1
            if 0 <= idx < len(shots):
                target_sh = shots[idx]
        if not isinstance(target_sh, dict):
            continue
        label = str(target_sh.get("shot_id") or "Shot")
        if ed.get("duration_sec"):
            nd = max(0.8, float(ed["duration_sec"]))
            target_sh["duration_sec"] = nd
            target_sh["timeline_duration_sec"] = nd
            notes.append(f"{label} 时长 → {nd}s")
        if ed.get("fx_style"):
            ms = target_sh.setdefault("motion_spec", {})
            ms["fx_style"] = str(ed["fx_style"]).strip()
            ms["lookdev_preset"] = str(ed["fx_style"]).strip()
            notes.append(f"{label} 风格 → {ms['fx_style']}")
        if ed.get("narration_text"):
            bid = target_sh.get("beat_id")
            for b in beats:
                if isinstance(b, dict) and b.get("beat_id") == bid:
                    b["narration_text"] = str(ed["narration_text"]).strip()
                    notes.append(f"{label} 口播已更新")
    return notes


def confirm_proposal(ctx: StudioAppContext, proposal_id: str, dry_run: bool = False) -> Dict[str, Any]:
    """白名单校验提案新鲜度 -> 派发 CommandBus 执行 -> 回写结果到对话流。"""
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("尚未打开工作空间")
    prop = get_proposal(ws, proposal_id)
    if prop is None:
        raise FileNotFoundError(f"未找到提案: {proposal_id}")

    sm = PipelineStateMachine(workspace_root=ws, workflow_root=ctx.workflow_root)
    st_sum = sm.get_status_summary() if sm.state_path.is_file() else {}
    cur_rid = str(st_sum.get("run_id") or "")
    cur_rev = int(st_sum.get("state_rev") or 0)

    stale_reason = validate_proposal_freshness(prop, current_run_id=cur_rid, current_state_rev=cur_rev)
    if stale_reason:
        expired = update_proposal_status(ws, proposal_id, status=PROPOSAL_EXPIRED, result_message=stale_reason)
        return {"ok": False, "expired": True, "error": stale_reason, "proposal": expired, "workspace": get_workspace_snapshot(ctx, ws)}

    tool = str(prop.get("tool_name") or "")
    params = prop.get("params") if isinstance(prop.get("params"), dict) else {}

    try:
        if tool == "propose_plan":
            patch: Dict[str, Any] = {"workspace_root": str(ws)}
            for src_k, dst_k in (
                ("goal", "goal"),
                ("duration_sec", "duration"),
                ("aspect", "aspect"),
                ("style_id", "style_id"),
                ("fx_styles", "fx_styles"),
                ("visual_paradigms", "visual_paradigms"),
                ("subtitle_style", "subtitle_style"),
                ("bgm_track_id", "bgm_track_id"),
                ("voice_id", "voice_id"),
            ):
                if params.get(src_k) is not None:
                    patch[dst_k] = params[src_k]
            open_or_update_workspace(ctx, patch)
            if os.environ.get("VEW_CHAT_SYNC_PLAN") == "1":
                res = ctx.command_bus.dispatch(
                    PipelineCommand(
                        name="StartNewRun",
                        workspace_root=ws,
                        payload={"pause_after": "stage2_blueprint", "dry_run": dry_run, "reason": "proposal_confirmed"},
                    )
                )
                feedback = f"已确认提案并完成分镜规划（Run `{res.run_id}`，当前状态 `{res.summary.get('status')}`）。"
            else:
                start_pipeline_async(ctx, action="run", pause_after="stage2_blueprint", dry_run=dry_run, reset_before_run=True, regenerate_blueprint=True)
                feedback = "已确认提案：正在后台创建全新 Run 并执行素材审计与分镜规划（Stage 0 → Stage 2）。"

        elif tool == "propose_shot_patch":
            bp = load_effective_blueprint(resolve_effective_work_dir(ws))
            if not isinstance(bp, dict):
                raise ValueError("当前工作区无生效分镜蓝图")
            notes = _apply_shot_edits(bp, params.get("shot_edits") or [])
            if not notes:
                raise ValueError("未匹配到任何可修改的镜头")
            save_blueprint(ctx, bp, skip_validation=False)
            feedback = "已确认并落盘分镜修改（下游阶段已自动标为 STALE）：" + "；".join(notes) + "。"

        elif tool == "propose_render":
            if st_sum.get("status") != STATUS_WAITING_APPROVAL:
                raise ValueError(f"当前状态为 {st_sum.get('status')}，并非 WAITING_APPROVAL，拒绝放行渲染。")
            start_pipeline_async(ctx, action="approve", note=str(params.get("note") or "Confirmed Proposal"), dry_run=dry_run)
            feedback = "已确认放行审批：后台已启动配音对齐与全链路渲染（Stage 2.5 → Stage 10）。"

        elif tool == "propose_rerender_shot":
            sid = str(params.get("shot_id") or "").strip()
            rerender_single_shot(ctx, shot_id=sid, dry_run=dry_run)
            feedback = f"已确认单镜重渲提案：后台正在重渲镜头 `{sid}` 并重封装成片。"

        elif tool == "propose_workspace_settings":
            patch = {"workspace_root": str(ws)}
            for src_k, dst_k in (
                ("aspect", "aspect"),
                ("burn_subtitles", "burn_subtitles"),
                ("style_id", "style_id"),
                ("fx_styles", "fx_styles"),
                ("duration_sec", "duration"),
                ("subtitle_style", "subtitle_style"),
                ("bgm_track_id", "bgm_track_id"),
                ("voice_id", "voice_id"),
            ):
                if src_k in params and params[src_k] is not None:
                    patch[dst_k] = params[src_k]
            open_or_update_workspace(ctx, patch)
            feedback = "已确认并更新工作区创作配置（受影响下游阶段已自动标为 STALE）。"
        else:
            raise ValueError(f"不支持确认的提案类型: {tool}")

        updated = update_proposal_status(ws, proposal_id, status=PROPOSAL_CONFIRMED, result_message=feedback)
        sys_msg = append_system_feedback(ctx.active_workspace, feedback, proposal_id=proposal_id, action="proposal_confirmed")
        snap = get_workspace_snapshot(ctx, ws)
        ctx.event_bus.publish("workspace_updated", {"workspace_root": str(ws), "run_id": snap["run_id"], "state_rev": snap["state_rev"]})
        return {"ok": True, "proposal": updated, "system_message": sys_msg, "workspace": snap}
    except Exception as exc:  # noqa: BLE001
        err_msg = f"提案执行失败：{exc}"
        updated = update_proposal_status(ws, proposal_id, status=PROPOSAL_FAILED, result_message=err_msg)
        append_system_feedback(ws, err_msg, proposal_id=proposal_id, action="proposal_failed")
        snap = get_workspace_snapshot(ctx, ws)
        return {"ok": False, "error": str(exc), "proposal": updated, "workspace": snap}


def handle_director_chat(ctx: StudioAppContext, message: str, dry_run: bool = False) -> Dict[str, Any]:
    """同步兼容入口（聚合内部流式对话，保留向后兼容返回结构）。"""
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("请先在左侧边栏选择或新建一个工作空间")
    final_msg: Dict[str, Any] = {"role": "assistant", "content": "", "action": "reply"}
    for ev in stream_director_chat(ctx, message):
        if ev.get("event") == "done" and isinstance(ev.get("data"), dict):
            final_msg = ev["data"].get("message") or final_msg
        elif ev.get("event") == "error" and isinstance(ev.get("data"), dict):
            final_msg = {"role": "assistant", "content": f"AI 导演模型调用失败：{ev['data'].get('error')}", "action": "error"}
    return {"reply": final_msg, "workspace": get_workspace_snapshot(ctx, ws)}
