"""工作空间管理、素材审计视图、背景文档编辑与安全媒体白名单路径校验路由服务。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote
import re

from engine.agent.director_service import hydrate_chat_with_proposals
from engine.api.app import StudioAppContext
from engine.contracts.run_models import PipelineCommand, PipelineContext
from engine.fx_library import recommend_fx_style
from engine.pipeline.state_machine import PipelineStateMachine
from engine.stage_handlers import (
    IMAGE_EXTS,
    VIDEO_EXTS,
    detect_media_aspect_recommendation,
    handle_stage1_media_audit,
    probe_visual_dimensions,
)
from engine.storage.atomic_io import (
    atomic_write_json,
    atomic_write_text,
    atomic_write_yaml,
    safe_read_json,
    safe_read_yaml,
)
from engine.storage.config_store import load_recent_workspaces, load_studio_settings, record_recent_workspace
from engine.storage.run_store import (
    get_current_run_id,
    list_runs,
    load_effective_blueprint,
    resolve_effective_work_dir,
    resolve_production_dir,
)
from engine.style_registry import resolve_style


def load_brief(ws: Path) -> Dict[str, Any]:
    data = safe_read_yaml(resolve_production_dir(ws) / "brief.yaml", default={})
    return data if isinstance(data, dict) else {}


def load_chat_history(ws: Path) -> List[Dict[str, Any]]:
    return hydrate_chat_with_proposals(ws)


def save_chat_history(ws: Path, messages: List[Dict[str, Any]]) -> None:
    atomic_write_json(resolve_production_dir(ws) / "director-chat.json", messages)


def _extract_highlights(text: str, limit: int = 6) -> List[str]:
    out: List[str] = []
    for raw_line in (text or "").splitlines():
        ln = raw_line.strip()
        if not ln or ln.startswith("#"):
            continue
        if ln.startswith(("-", "*", "•")) or re.match(r"^\d+[\.、\)]", ln):
            clean = re.sub(r"^[-*•\d\.、\)\s]+", "", ln).strip()
            if len(clean) >= 4:
                out.append(clean[:120])
        if len(out) >= limit:
            break
    return out


def _collect_media_assets(ws: Path, brief: Dict[str, Any]) -> List[Dict[str, Any]]:
    media_dir_str = str(((brief.get("media") or {}).get("input")) or "").strip()
    media_dir = Path(media_dir_str).resolve() if media_dir_str else None
    if media_dir is None or not media_dir.is_dir():
        return []

    work_dir = resolve_effective_work_dir(ws)
    audit = safe_read_json(work_dir / "media-audit.json", default=None)
    if audit is None:
        audit = safe_read_json(resolve_production_dir(ws) / "media-audit.json", default={})

    desc_map: Dict[str, str] = {}
    if isinstance(audit, dict):
        assets_obj = audit.get("assets") or {}
        for cat in ("image", "video"):
            for it in assets_obj.get(cat) or []:
                if isinstance(it, dict) and it.get("semantic_description"):
                    desc_map[str(it.get("filename") or "")] = str(it["semantic_description"])

    manifest = safe_read_yaml(media_dir / "media-manifest.yaml", default={})
    if isinstance(manifest, dict):
        src_map = manifest.get("assets") if isinstance(manifest.get("assets"), dict) else manifest
        for k, v in src_map.items():
            if isinstance(v, str) and v.strip():
                desc_map.setdefault(str(k).strip(), v.strip())
            elif isinstance(v, dict) and v.get("description"):
                desc_map.setdefault(str(k).strip(), str(v["description"]).strip())

    items: List[Dict[str, Any]] = []
    for entry in sorted(media_dir.rglob("*")):
        if not entry.is_file():
            continue
        ext = entry.suffix.lower()
        if ext not in IMAGE_EXTS and ext not in VIDEO_EXTS:
            continue
        kind = "image" if ext in IMAGE_EXTS else "video"
        dims = probe_visual_dimensions(entry)
        w, h = dims if dims else (0, 0)
        desc = desc_map.get(entry.name, "")
        stream_url = f"/api/media/stream?path={quote(str(entry.resolve()), safe='')}"
        items.append(
            {
                "filename": entry.name,
                "relative_path": str(entry.relative_to(media_dir)).replace("\\", "/"),
                "category": kind,
                "kind": kind,
                "absolute_path": str(entry.resolve()),
                "preview_url": stream_url,
                "stream_url": stream_url,
                "width": w,
                "height": h,
                "orientation": "landscape" if w > h else ("portrait" if h > w else "square"),
                "semantic_description": desc,
                "has_real_description": bool(desc.strip()),
            }
        )
    return items


def _find_final_artifact(ws: Path, brief: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    work_dir = resolve_effective_work_dir(ws)
    contract = safe_read_json(work_dir / "final-render-contract.json", default=None)
    if contract is None:
        contract = safe_read_json(resolve_production_dir(ws) / "final-render-contract.json", default=None)
    gate = safe_read_json(work_dir / "final-artifact-gate-result.json", default=None)
    if gate is None:
        gate = safe_read_json(resolve_production_dir(ws) / "final-artifact-gate-result.json", default={})

    mp4_path: Optional[Path] = None
    if isinstance(contract, dict) and contract.get("final_artifact_path"):
        cand = Path(str(contract["final_artifact_path"]))
        if cand.is_file():
            mp4_path = cand
    if mp4_path is None:
        out_dir_str = str(((brief.get("media") or {}).get("output")) or "").strip()
        fname = str(((brief.get("output") or {}).get("filename")) or "").strip()
        if out_dir_str and fname and (Path(out_dir_str) / fname).is_file():
            mp4_path = (Path(out_dir_str) / fname).resolve()
    if mp4_path is None:
        return None
    return {
        "filename": mp4_path.name,
        "path": str(mp4_path.resolve()),
        "size_bytes": mp4_path.stat().st_size,
        "stream_url": f"/api/media/stream?path={quote(str(mp4_path.resolve()), safe='')}",
        "gate_verdict": str((gate or {}).get("verdict") or "UNKNOWN"),
    }


def get_workspace_snapshot(ctx: StudioAppContext, workspace_override: Optional[Path] = None) -> Dict[str, Any]:
    ws = workspace_override or ctx.active_workspace
    recent = load_recent_workspaces()
    if ws is None or not ws.exists():
        return {
            "opened": False,
            "workspace_root": "",
            "run_id": "",
            "state_rev": 0,
            "recent_workspaces": recent,
            "brief": {},
            "pipeline_state": None,
            "blueprint": None,
            "media_assets": [],
            "chat_history": [],
            "final_artifact": None,
            "pipeline_running": False,
            "live_progress": {},
            "recent_logs": ctx.get_recent_logs(),
            "runs": [],
        }

    brief = load_brief(ws)
    work_dir = resolve_effective_work_dir(ws)
    sm = PipelineStateMachine(workspace_root=ws, workflow_root=ctx.workflow_root)
    state_summary = sm.get_status_summary() if sm.state_path.is_file() else None
    run_id = (state_summary or {}).get("run_id") or get_current_run_id(ws) or ""
    state_rev = int((state_summary or {}).get("state_rev") or 0)

    return {
        "opened": True,
        "workspace_root": str(ws.resolve()),
        "run_id": run_id,
        "state_rev": state_rev,
        "recent_workspaces": recent,
        "brief": brief,
        "pipeline_state": state_summary,
        "blueprint": load_effective_blueprint(work_dir),
        "media_assets": _collect_media_assets(ws, brief),
        "chat_history": load_chat_history(ws),
        "final_artifact": _find_final_artifact(ws, brief),
        "pipeline_running": ctx.is_pipeline_running,
        "live_progress": ctx.get_live_progress(),
        "recent_logs": ctx.get_recent_logs(),
        "runs": list_runs(ws, limit=10),
    }


def open_or_update_workspace(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    """初始化或更新工作空间配置（经由 CommandBus 落盘 brief.yaml 并联动标记受影响下游 STALE）。"""
    ws_str = str(payload.get("workspace_root") or (ctx.active_workspace or "")).strip()
    if not ws_str:
        raise ValueError("必须提供 workspace_root 路径")
    ws = Path(ws_str).resolve()
    ws.mkdir(parents=True, exist_ok=True)
    prod = resolve_production_dir(ws)
    prod.mkdir(parents=True, exist_ok=True)

    brief = load_brief(ws)
    prev_media = str(((brief.get("media") or {}).get("input")) or "").strip()
    prev_style = str(((brief.get("editing") or {}).get("skill")) or "").strip()
    prev_fx = list(((brief.get("editing") or {}).get("fx_styles")) or [])
    prev_aspect = str(((brief.get("format") or {}).get("aspect_mode")) or "").strip()

    if not brief:
        tpl = ctx.workflow_root / "templates" / "production-brief.yaml"
        loaded = safe_read_yaml(tpl, default={})
        brief = loaded if isinstance(loaded, dict) else {}
        brief.setdefault("version", 1)
        brief.setdefault("production", {})["id"] = ws.name

    style_id = str(payload.get("style_id") or (brief.get("editing") or {}).get("skill") or "product-launch-kinetic").strip()
    resolve_style(style_id=style_id, workspace_root=ws, workflow_root=ctx.workflow_root)
    brief.setdefault("editing", {})["skill"] = style_id

    media_dir_str = str(payload.get("media_dir") or (brief.get("media") or {}).get("input") or "").strip()
    if media_dir_str:
        media_dir = Path(media_dir_str).resolve()
        if not media_dir.is_dir():
            raise FileNotFoundError(f"素材目录不存在: {media_dir}")
        brief.setdefault("media", {})["input"] = str(media_dir)

    out_dir_str = str(payload.get("output_dir") or (brief.get("media") or {}).get("output") or (ws / "output")).strip()
    out_dir = Path(out_dir_str).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    brief.setdefault("media", {})["output"] = str(out_dir)
    out_cfg = brief.setdefault("output", {})
    if not str(out_cfg.get("filename") or "").strip():
        out_cfg["filename"] = f"{ws.name}_V1.mp4"

    if payload.get("goal") is not None:
        goal = str(payload.get("goal") or "").strip()
        brief.setdefault("production", {})["description"] = goal
        brief.setdefault("content", {}).setdefault("author_intent", {})["global"] = goal

    if payload.get("context_path") is not None:
        ctx_str = str(payload.get("context_path") or "").strip()
        if ctx_str:
            ctx_p = Path(ctx_str).resolve()
            if not ctx_p.exists():
                raise FileNotFoundError(f"项目背景路径不存在: {ctx_p}")
            summary_text = f"### {ctx_p.name}\n" + ctx_p.read_text(encoding="utf-8", errors="replace")[:6000] if ctx_p.is_file() else ""
            brief.setdefault("content", {})["project_context"] = {
                "source_path": str(ctx_p),
                "files": [str(ctx_p)],
                "summary_text": summary_text,
            }

    if payload.get("duration") is not None:
        brief.setdefault("production", {})["target_duration_sec"] = float(payload["duration"])

    if "fx_styles" in payload and isinstance(payload["fx_styles"], list):
        fx_list = [str(x).strip() for x in payload["fx_styles"] if str(x).strip()] or ["auto"]
        brief.setdefault("editing", {})["fx_styles"] = fx_list
        brief["editing"]["fx_style"] = fx_list[0]
    elif payload.get("fx_style"):
        fx_one = str(payload["fx_style"]).strip()
        brief.setdefault("editing", {})["fx_styles"] = [fx_one]
        brief["editing"]["fx_style"] = fx_one
    else:
        brief.setdefault("editing", {}).setdefault("fx_styles", ["auto"])
        brief["editing"].setdefault("fx_style", brief["editing"]["fx_styles"][0])

    proj_ctx = str(((brief.get("content") or {}).get("project_context") or {}).get("summary_text") or "")
    rec_fx = recommend_fx_style(ctx.workflow_root, context_text=proj_ctx, requested_fx_style=brief["editing"]["fx_style"])
    if rec_fx is not None:
        brief["editing"]["fx_style_recommended"] = rec_fx.style_id

    aspect = str(payload.get("aspect") or (brief.get("format") or {}).get("aspect_mode") or "auto").strip().lower()
    fmt = brief.setdefault("format", {})
    fmt["aspect_mode"] = aspect
    fmt.setdefault("fps", 30)
    if aspect == "16:9":
        fmt.update({"orientation": "horizontal", "width": 1920, "height": 1080})
    elif aspect == "9:16":
        fmt.update({"orientation": "vertical", "width": 1080, "height": 1920})
    elif media_dir_str:
        rec = detect_media_aspect_recommendation(Path(media_dir_str))
        fmt.update({"orientation": rec["orientation"], "width": rec["width"], "height": rec["height"], "aspect_decision_reason": rec["reason"]})

    brief.setdefault("delivery", {})["backend"] = "ffmpeg"
    if "burn_subtitles" in payload:
        brief["delivery"]["burn_subtitles"] = bool(payload["burn_subtitles"])
    if "subtitle_style" in payload and payload["subtitle_style"] is not None:
        brief["delivery"]["subtitle_style"] = str(payload["subtitle_style"]).strip() or "auto"
    if "subtitle_font_size" in payload and payload["subtitle_font_size"] is not None:
        try:
            fs = int(payload["subtitle_font_size"])
            brief["delivery"]["subtitle_font_size"] = max(24, min(96, fs))
        except (TypeError, ValueError):
            pass
    if "subtitle_effect" in payload and payload["subtitle_effect"] is not None:
        brief["delivery"]["subtitle_effect"] = str(payload["subtitle_effect"]).strip() or "auto"
    if any(k in payload for k in ("bgm_track_id", "bgm_path", "bgm_disabled")):
        audio_sec = brief.setdefault("audio", {})
        if "bgm_track_id" in payload:
            audio_sec["bgm_track_id"] = str(payload.get("bgm_track_id") or "").strip()
        if "bgm_path" in payload:
            audio_sec["bgm_path"] = str(payload.get("bgm_path") or "").strip()
        if "bgm_disabled" in payload:
            audio_sec["bgm_disabled"] = bool(payload.get("bgm_disabled"))
    if "voice_path" in payload or "voice_source" in payload:
        vp = str(payload.get("voice_path") or "").strip()
        vs = str(payload.get("voice_source") or "tts").strip()
        brief.setdefault("assets", {})["voice"] = {"path": vp, "source": vs, "frozen": bool(vp)}
    if "visual_paradigms" in payload and isinstance(payload["visual_paradigms"], list):
        vp_clean = [str(x).strip() for x in payload["visual_paradigms"] if str(x).strip()]
        brief.setdefault("editing", {})["preferred_paradigms"] = vp_clean
    if "three_vault_refs" in payload and isinstance(payload["three_vault_refs"], list):
        tv_clean = [str(x).strip() for x in payload["three_vault_refs"] if str(x).strip()]
        brief.setdefault("editing", {})["three_vault_refs"] = tv_clean
    if "voice_mode" in payload and payload["voice_mode"] is not None:
        brief.setdefault("audio", {})["voice_mode"] = str(payload["voice_mode"]).strip().lower() or "tts"
    tts_v = str(payload.get("tts_voice") or payload.get("voice_id") or "").strip()
    if tts_v:
        from engine.storage.config_store import save_studio_settings
        save_studio_settings(ctx.workflow_root, {"tts_voice": tts_v})
    brief.setdefault("features", {}).setdefault("graphics", True)

    stale_from = ""
    if prev_media and prev_media != str(((brief.get("media") or {}).get("input")) or ""):
        stale_from = "stage1_media_audit"
    elif (prev_style and prev_style != style_id) or (prev_fx and prev_fx != brief["editing"]["fx_styles"]) or (prev_aspect and prev_aspect != aspect):
        stale_from = "stage2_blueprint"

    ctx.command_bus.dispatch(
        PipelineCommand(
            name="UpdateWorkspaceConfig",
            workspace_root=ws,
            payload={"brief": brief, "stale_from_stage": stale_from, "reason": "工作区配置已变更"},
        )
    )
    ctx.set_active_workspace(ws)
    record_recent_workspace(ws)

    sm = PipelineStateMachine(workspace_root=ws, workflow_root=ctx.workflow_root)
    if not sm.state_path.is_file():
        sm.initialize_state(production_id=str(brief["production"]["id"]), style_id=style_id, overwrite=False)

    snap = get_workspace_snapshot(ctx, ws)
    ctx.event_bus.publish(
        "workspace_updated",
        {"workspace_root": str(ws), "run_id": snap["run_id"], "state_rev": snap["state_rev"]},
    )
    return snap


def get_workspace_context(ctx: StudioAppContext) -> Dict[str, Any]:
    ws = ctx.active_workspace
    if ws is None:
        return {"source_path": "", "content": "", "highlights": []}
    brief = load_brief(ws)
    pc = ((brief.get("content") or {}).get("project_context")) or {}
    src = str(pc.get("source_path") or "").strip()
    content = ""
    if src and Path(src).is_file():
        content = Path(src).read_text(encoding="utf-8", errors="replace")
    else:
        content = str(pc.get("summary_text") or "")
    return {"source_path": src, "content": content, "highlights": _extract_highlights(content)}


def save_workspace_context(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("尚未打开工作空间")
    content = str(payload.get("content") or "").strip()
    brief = load_brief(ws)
    pc = ((brief.get("content") or {}).get("project_context")) or {}
    src = str(pc.get("source_path") or "").strip()
    target = Path(src) if (src and Path(src).is_file()) else (ws / "product-info.md")
    atomic_write_text(target, content + "\n")

    brief.setdefault("content", {})["project_context"] = {
        "source_path": str(target.resolve()),
        "files": [str(target.resolve())],
        "summary_text": f"### {target.name}\n{content[:6000]}",
    }
    ctx.command_bus.dispatch(
        PipelineCommand(name="UpdateWorkspaceConfig", workspace_root=ws, payload={"brief": brief})
    )
    return {"saved": True, "context": get_workspace_context(ctx)}


def save_media_note(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("尚未打开工作空间")
    filename = str(payload.get("filename") or "").strip()
    note = str(payload.get("note") or "").strip()
    if not filename:
        raise ValueError("缺少 filename")
    brief = load_brief(ws)
    media_dir_str = str(((brief.get("media") or {}).get("input")) or "").strip()
    if not media_dir_str or not Path(media_dir_str).is_dir():
        raise ValueError("当前工作空间未配置有效的素材目录")

    manifest_path = Path(media_dir_str) / "media-manifest.yaml"
    manifest = safe_read_yaml(manifest_path, default={})
    if not isinstance(manifest, dict):
        manifest = {}
    assets_map = manifest.setdefault("assets", {})
    assets_map[filename] = note
    atomic_write_yaml(manifest_path, manifest)

    work_dir = resolve_effective_work_dir(ws)
    for audit_path in (work_dir / "media-audit.json", resolve_production_dir(ws) / "media-audit.json"):
        audit = safe_read_json(audit_path, default=None)
        if isinstance(audit, dict):
            changed = False
            for cat in ("image", "video"):
                for it in (audit.get("assets") or {}).get(cat) or []:
                    if isinstance(it, dict) and it.get("filename") == filename:
                        it["semantic_description"] = note
                        it["description_source"] = "media-manifest.yaml"
                        changed = True
            if changed:
                atomic_write_json(audit_path, audit)

    return {"saved": True, "workspace": get_workspace_snapshot(ctx, ws)}


def reaudit_media_assets(ctx: StudioAppContext, ignore_cache: bool = True) -> Dict[str, Any]:
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("尚未打开工作空间")
    prod = resolve_production_dir(ws)
    brief_path = prod / "brief.yaml"
    if not brief_path.is_file():
        raise ValueError("工作空间尚未初始化 brief.yaml")
    work_dir = resolve_effective_work_dir(ws)
    pctx = PipelineContext(
        workspace_root=ws,
        workflow_root=ctx.workflow_root,
        production_dir=prod,
        brief_path=brief_path,
        state_path=work_dir / "pipeline-state.json",
        run_dir=work_dir if work_dir != prod else None,
        dry_run=False,
        options={"ignore_cache": ignore_cache},
    )
    res = handle_stage1_media_audit(pctx, {})
    ctx.append_log("info", res.summary)
    snap = get_workspace_snapshot(ctx, ws)
    ctx.event_bus.publish("workspace_updated", {"workspace_root": str(ws), "run_id": snap["run_id"], "state_rev": snap["state_rev"]})
    return {"ok": True, "summary": res.summary, "details": res.details, "workspace": snap}


def is_path_in_media_whitelist(ctx: StudioAppContext, target: Path) -> bool:
    """严格白名单校验：仅允许读取当前工作空间、素材目录、引擎目录及用户绑定的本地曲库/配音库。"""
    resolved = target.resolve()
    roots: List[Path] = [ctx.workflow_root.resolve()]
    st = load_studio_settings(ctx.workflow_root)
    for cfg_key in ("custom_music_dir", "custom_voice_dir"):
        p_dir = str(st.get(cfg_key) or "").strip()
        if p_dir and Path(p_dir).is_dir():
            roots.append(Path(p_dir).resolve())
    ws = ctx.active_workspace
    if ws is not None:
        roots.append(ws.resolve())
        brief = load_brief(ws)
        for key in ("input", "output"):
            p = str(((brief.get("media") or {}).get(key)) or "").strip()
            if p:
                roots.append(Path(p).resolve())
    for root in roots:
        try:
            resolved.relative_to(root)
            return True
        except ValueError:
            continue
    return False
