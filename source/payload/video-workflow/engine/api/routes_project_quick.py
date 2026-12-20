"""一键新建项目与拖拽上传素材路由（面向零门槛新手快速开片）。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List
import base64
import re

from engine.api.app import StudioAppContext
from engine.api.routes_workspace import get_workspace_snapshot, load_brief, open_or_update_workspace
from engine.stage_handlers import IMAGE_EXTS, VIDEO_EXTS


def _default_projects_root() -> Path:
    videos_dir = Path.home() / "Videos"
    base = videos_dir if videos_dir.is_dir() else Path.home()
    root = base / "ClipForgeProjects"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_name(raw: str, fallback: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", (raw or "").strip()).strip(" ._")
    return cleaned[:48] if cleaned else fallback


def quick_create_project(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    """一键在默认视频目录下创建立即可用的新项目（含空 media 目录，支持零素材直接开聊）。"""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    proj_name = _safe_name(str(payload.get("name") or ""), f"项目_{stamp}")
    ws_dir = _default_projects_root() / proj_name
    if ws_dir.exists():
        ws_dir = _default_projects_root() / f"{proj_name}_{stamp[-4:]}"
    media_dir = ws_dir / "media"
    media_dir.mkdir(parents=True, exist_ok=True)

    open_payload: Dict[str, Any] = {
        "workspace_root": str(ws_dir),
        "media_dir": str(media_dir),
        "style_id": str(payload.get("style_id") or "cinema-director-vibe"),
        "aspect": str(payload.get("aspect") or "auto"),
    }
    return open_or_update_workspace(ctx, open_payload)


def upload_workspace_media(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    """接收前端拖拽或点选的图片/视频（Base64），写入当前项目的 media/ 目录并刷新视图。"""
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("请先新建或打开一个项目，再添加素材")

    brief = load_brief(ws)
    media_raw = str((brief.get("media") or {}).get("input") or "").strip()
    media_dir = Path(media_raw) if media_raw else (ws / "media")
    media_dir.mkdir(parents=True, exist_ok=True)

    raw_files = payload.get("files")
    if not isinstance(raw_files, list):
        if payload.get("filename") and payload.get("content_base64"):
            raw_files = [{"filename": payload["filename"], "content_base64": payload["content_base64"]}]
        else:
            raw_files = []

    allowed_exts = IMAGE_EXTS | VIDEO_EXTS
    saved: List[str] = []
    for item in raw_files[:20]:
        if not isinstance(item, dict):
            continue
        fname = _safe_name(str(item.get("filename") or ""), "")
        b64 = str(item.get("content_base64") or "").strip()
        if not fname or not b64:
            continue
        ext = Path(fname).suffix.lower()
        if ext not in allowed_exts:
            continue
        if "," in b64 and b64.startswith("data:"):
            b64 = b64.split(",", 1)[1]
        raw_bytes = base64.b64decode(b64)
        dest = media_dir / fname
        if dest.exists():
            dest = media_dir / f"{dest.stem}_{datetime.now().strftime('%H%M%S')}{ext}"
        dest.write_bytes(raw_bytes)
        saved.append(dest.name)

    if not saved:
        raise ValueError("未检测到有效的图片或视频文件（支持 png/jpg/webp/mp4/mov）")

    snap = get_workspace_snapshot(ctx)
    ctx.event_bus.publish("workspace_updated", {"saved_media": saved})
    return {"ok": True, "saved_files": saved, "workspace": snap}
