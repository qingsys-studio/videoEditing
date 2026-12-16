"""Video Editing Workflow 本地 HTTP + SSE 服务桥（零第三方 Web 框架依赖）。

严格基于 Python 3.12 标准库 (http.server, threading, queue, json, urllib, pathlib)
与现有 engine/ 模块实现，为 Vue 3 导演台前端提供：
  - GET  /api/health
  - GET  /api/workspace
  - POST /api/workspace/open
  - GET  /api/skills
  - POST /api/skills/fx
  - POST /api/blueprint
  - POST /api/chat           (支持 JSON 与 SSE 流式响应)
  - POST /api/pipeline/run
  - POST /api/pipeline/approve
  - POST /api/pipeline/resume
  - GET  /api/pipeline/events (SSE 实时推送)
  - GET  /api/media/stream   (带安全白名单与 HTTP Range 206 流式播放)
"""

from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, quote, urlparse
import base64
import io
import json
import mimetypes
import os
import queue
import re
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile

import yaml

from engine.fx_library import get_fx_style, list_fx_styles, recommend_fx_style, resolve_fx_library_dir
from engine.llm_adapter import LLMConfig, OpenAICompatibleAdapter, load_llm_config
from engine.motion_graphics_runner import load_motion_studio_config
from engine.stage_handlers import (
    IMAGE_EXTS,
    VIDEO_EXTS,
    detect_media_aspect_recommendation,
    probe_visual_dimensions,
)
from engine.state_machine import (
    PIPELINE_STAGES,
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_WAITING_APPROVAL,
    PipelineStateMachine,
    StateMachineError,
    resolve_production_dir,
    utc_now_iso,
)
from engine.style_registry import discover_styles, resolve_style


ENGINE_VERSION = "0.1.7"


class EventBus:
    """线程安全的 SSE 事件广播总线。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: List[queue.Queue[Dict[str, Any]]] = []

    def subscribe(self) -> queue.Queue[Dict[str, Any]]:
        q: queue.Queue[Dict[str, Any]] = queue.Queue(maxsize=128)
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue[Dict[str, Any]]) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def publish(self, event: str, data: Dict[str, Any]) -> None:
        payload = {"event": event, "data": data, "timestamp": utc_now_iso()}
        with self._lock:
            subs = list(self._subscribers)
        for q in subs:
            try:
                q.put_nowait(payload)
            except queue.Full:
                try:
                    q.get_nowait()
                    q.put_nowait(payload)
                except Exception:  # noqa: BLE001
                    pass


class StudioRuntimeContext:
    """管理当前激活工作区、流水线后台任务锁与 SSE 事件总线。"""

    def __init__(
        self,
        workflow_root: Path,
        default_workspace: Optional[Path] = None,
    ) -> None:
        self.workflow_root = workflow_root.resolve()
        self.event_bus = EventBus()
        self._lock = threading.Lock()
        self._pipeline_lock = threading.Lock()
        self._pipeline_running = False
        self._active_workspace: Optional[Path] = (
            default_workspace.resolve() if default_workspace else None
        )

    @property
    def active_workspace(self) -> Optional[Path]:
        with self._lock:
            return self._active_workspace

    def set_active_workspace(self, path: Path) -> None:
        with self._lock:
            self._active_workspace = path.resolve()

    @property
    def is_pipeline_running(self) -> bool:
        with self._lock:
            return self._pipeline_running

    def _set_pipeline_running(self, flag: bool) -> None:
        with self._lock:
            self._pipeline_running = flag

    def get_health(self) -> Dict[str, Any]:
        ws = self.active_workspace
        llm_cfg = load_llm_config(workspace_root=ws, workflow_root=self.workflow_root)
        ms_cfg = load_motion_studio_config(workspace_root=ws, workflow_root=self.workflow_root)
        return {
            "ok": True,
            "version": ENGINE_VERSION,
            "python": sys.version.split()[0],
            "ffmpeg_ready": shutil.which("ffmpeg") is not None,
            "ffprobe_ready": shutil.which("ffprobe") is not None,
            "motion_studio_ready": bool(getattr(ms_cfg, "cli_command", "")),
            "llm_configured": bool(llm_cfg.api_key),
            "llm_model": llm_cfg.model,
            "enable_thinking": bool(llm_cfg.enable_thinking),
            "reasoning_effort": llm_cfg.reasoning_effort,
            "active_workspace": str(ws) if ws else "",
            "pipeline_running": self.is_pipeline_running,
        }

    def _allowed_media_roots(self) -> List[Path]:
        roots: List[Path] = [self.workflow_root]
        ws = self.active_workspace
        if ws and ws.exists():
            roots.append(ws)
            brief = self._load_brief(ws)
            for key in ("input", "output"):
                raw = str((brief.get("media") or {}).get(key) or "").strip()
                if raw:
                    p = Path(raw).resolve()
                    if p.exists():
                        roots.append(p)
            ctx_src = str(((brief.get("content") or {}).get("project_context") or {}).get("source_path") or "").strip()
            if ctx_src:
                cp = Path(ctx_src).resolve()
                roots.append(cp.parent if cp.is_file() else cp)
        return roots

    def is_path_allowed(self, target: Path) -> bool:
        try:
            resolved = target.resolve()
        except OSError:
            return False
        if not resolved.is_file():
            return False
        for root in self._allowed_media_roots():
            try:
                resolved.relative_to(root.resolve())
                return True
            except ValueError:
                continue
        return False

    def _load_brief(self, workspace_root: Path) -> Dict[str, Any]:
        brief_path = resolve_production_dir(workspace_root) / "brief.yaml"
        if not brief_path.is_file():
            return {}
        try:
            data = yaml.safe_load(brief_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:  # noqa: BLE001
            return {}

    def _load_blueprint(self, workspace_root: Path) -> Optional[Dict[str, Any]]:
        bp_path = resolve_production_dir(workspace_root) / "edit-blueprint.yaml"
        if not bp_path.is_file():
            return None
        try:
            data = yaml.safe_load(bp_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except Exception:  # noqa: BLE001
            return None

    def _load_chat_history(self, workspace_root: Path) -> List[Dict[str, Any]]:
        chat_path = resolve_production_dir(workspace_root) / "director-chat.json"
        if not chat_path.is_file():
            return []
        try:
            data = json.loads(chat_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:  # noqa: BLE001
            return []

    def _save_chat_history(self, workspace_root: Path, messages: List[Dict[str, Any]]) -> None:
        prod = resolve_production_dir(workspace_root)
        prod.mkdir(parents=True, exist_ok=True)
        chat_path = prod / "director-chat.json"
        chat_path.write_text(json.dumps(messages, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def _collect_media_preview_list(self, workspace_root: Path, brief: Dict[str, Any]) -> List[Dict[str, Any]]:
        prod = resolve_production_dir(workspace_root)
        audit_path = prod / "media-audit.json"
        items: List[Dict[str, Any]] = []
        if audit_path.is_file():
            try:
                audit = json.loads(audit_path.read_text(encoding="utf-8"))
                assets = audit.get("assets") or {}
                for cat in ("image", "video"):
                    for entry in (assets.get(cat) or []):
                        if not isinstance(entry, dict):
                            continue
                        abs_p = str(entry.get("absolute_path") or "")
                        sem_desc = str(entry.get("semantic_description") or "").strip()
                        desc_src = str(entry.get("description_source") or "").strip()
                        items.append(
                            {
                                "category": cat,
                                "filename": entry.get("filename") or Path(abs_p).name,
                                "relative_path": entry.get("relative_path") or entry.get("filename") or "",
                                "absolute_path": abs_p,
                                "width": entry.get("width"),
                                "height": entry.get("height"),
                                "orientation": entry.get("orientation") or "",
                                "semantic_description": sem_desc,
                                "description_source": desc_src,
                                "has_real_description": bool(sem_desc),
                                "preview_url": f"/api/media/stream?path={quote(abs_p, safe='')}" if abs_p else "",
                            }
                        )
                if items:
                    return items
            except Exception:  # noqa: BLE001
                pass

        # 若尚未运行 stage1_media_audit，直接轻量扫描 media.input 目录用于界面即时预览
        media_dir_str = str((brief.get("media") or {}).get("input") or "").strip()
        if not media_dir_str:
            return []
        media_dir = Path(media_dir_str)
        if not media_dir.is_dir():
            return []
        for entry in sorted(media_dir.rglob("*")):
            if not entry.is_file():
                continue
            ext = entry.suffix.lower()
            if ext in IMAGE_EXTS:
                cat = "image"
            elif ext in VIDEO_EXTS:
                cat = "video"
            else:
                continue
            dims = probe_visual_dimensions(entry)
            w, h = dims if dims else (None, None)
            orient = "landscape" if (w and h and w > h) else ("portrait" if (w and h and h > w) else "")
            abs_p = str(entry.resolve())
            items.append(
                {
                    "category": cat,
                    "filename": entry.name,
                    "relative_path": str(entry.relative_to(media_dir)).replace("\\", "/"),
                    "absolute_path": abs_p,
                    "width": w,
                    "height": h,
                    "orientation": orient,
                    "semantic_description": "",
                    "preview_url": f"/api/media/stream?path={quote(abs_p, safe='')}",
                }
            )
        return items

    def _recent_workspaces_file(self) -> Path:
        local_app = os.environ.get("LOCALAPPDATA") or str(Path.home())
        return Path(local_app) / "ClipForgeStudio" / "recent-workspaces.json"

    def get_recent_workspaces(self) -> List[str]:
        rf = self._recent_workspaces_file()
        if not rf.is_file():
            return []
        try:
            data = json.loads(rf.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return [str(p) for p in data if isinstance(p, str) and Path(p).is_dir()][:8]
        except Exception:  # noqa: BLE001
            pass
        return []

    def _record_recent_workspace(self, ws: Path) -> None:
        try:
            rf = self._recent_workspaces_file()
            rf.parent.mkdir(parents=True, exist_ok=True)
            cur = [p for p in self.get_recent_workspaces() if p.lower() != str(ws.resolve()).lower()]
            cur.insert(0, str(ws.resolve()))
            rf.write_text(json.dumps(cur[:8], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass

    def get_workspace_snapshot(self, workspace_root: Optional[Path] = None) -> Dict[str, Any]:
        ws = (workspace_root or self.active_workspace)
        recent = self.get_recent_workspaces()
        if ws is None:
            return {
                "opened": False,
                "workspace_root": "",
                "brief": None,
                "media_assets": [],
                "pipeline_state": None,
                "blueprint": None,
                "final_artifact": None,
                "chat_history": [],
                "pipeline_running": self.is_pipeline_running,
                "recent_workspaces": recent,
            }
        ws = ws.resolve()
        brief = self._load_brief(ws)
        prod = resolve_production_dir(ws)
        pipeline_state = None
        state_path = prod / "pipeline-state.json"
        if state_path.is_file():
            try:
                sm = PipelineStateMachine(workspace_root=ws, workflow_root=self.workflow_root)
                pipeline_state = sm.get_status_summary()
            except Exception:  # noqa: BLE001
                pipeline_state = None

        # 探测成片与终片门禁结果
        final_artifact = None
        gate_path = prod / "final-artifact-gate-result.json"
        out_dir = Path(str((brief.get("media") or {}).get("output") or (ws / "output")))
        out_name = str((brief.get("output") or {}).get("filename") or "")
        mp4_cand = (out_dir / out_name) if out_name else None
        gate_doc = None
        if gate_path.is_file():
            try:
                gate_doc = json.loads(gate_path.read_text(encoding="utf-8"))
                gp = gate_doc.get("final_artifact_path")
                if gp and Path(gp).is_file():
                    mp4_cand = Path(gp)
            except Exception:  # noqa: BLE001
                gate_doc = None

        if mp4_cand is not None and mp4_cand.is_file():
            abs_mp4 = str(mp4_cand.resolve())
            final_artifact = {
                "path": abs_mp4,
                "filename": mp4_cand.name,
                "size_bytes": mp4_cand.stat().st_size,
                "stream_url": f"/api/media/stream?path={quote(abs_mp4, safe='')}",
                "gate_verdict": (gate_doc or {}).get("verdict") or "UNKNOWN",
                "gate_checks": (gate_doc or {}).get("checks") or {},
                "duration_sec": ((gate_doc or {}).get("probe_summary") or {}).get("duration"),
            }

        return {
            "opened": bool(brief),
            "workspace_root": str(ws),
            "brief": brief or None,
            "media_assets": self._collect_media_preview_list(ws, brief),
            "pipeline_state": pipeline_state,
            "blueprint": self._load_blueprint(ws),
            "final_artifact": final_artifact,
            "chat_history": self._load_chat_history(ws),
            "pipeline_running": self.is_pipeline_running,
            "recent_workspaces": recent,
        }

    def open_or_update_workspace(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        ws_str = str(payload.get("workspace_root") or (self.active_workspace or "")).strip()
        if not ws_str:
            raise ValueError("必须提供 workspace_root 路径")
        ws = Path(ws_str).resolve()
        ws.mkdir(parents=True, exist_ok=True)
        prod = resolve_production_dir(ws)
        prod.mkdir(parents=True, exist_ok=True)

        brief_path = prod / "brief.yaml"
        brief = self._load_brief(ws)
        is_new = not brief

        # 加载默认模板补齐基础结构
        if is_new:
            tpl = self.workflow_root / "templates" / "production-brief.yaml"
            if tpl.is_file():
                loaded = yaml.safe_load(tpl.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    brief = loaded
            brief.setdefault("version", 1)
            brief.setdefault("production", {})["id"] = ws.name

        # 更新字段（仅覆盖传入的非空值，未传则保留原值）
        style_id = str(payload.get("style_id") or (brief.get("editing") or {}).get("skill") or "product-launch-kinetic").strip()
        resolve_style(style_id=style_id, workspace_root=ws, workflow_root=self.workflow_root)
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
                if ctx_p.is_file():
                    summary_text = f"### {ctx_p.name}\n" + ctx_p.read_text(encoding="utf-8", errors="replace")[:6000]
                    files_list = [str(ctx_p)]
                else:
                    chunks = []
                    files_list = []
                    for f in sorted(ctx_p.iterdir()):
                        if f.is_file() and f.suffix.lower() in (".md", ".txt"):
                            chunks.append(f"### {f.name}\n" + f.read_text(encoding="utf-8", errors="replace")[:2500])
                            files_list.append(str(f))
                    summary_text = "\n\n".join(chunks)[:6000]
                brief.setdefault("content", {})["project_context"] = {
                    "source_path": str(ctx_p),
                    "files": files_list,
                    "summary_text": summary_text,
                }

        aspect = str(payload.get("aspect") or "").strip().lower()
        fmt = brief.setdefault("format", {})
        if not aspect and is_new:
            aspect = "auto"
        if aspect == "auto":
            media_p = Path(str((brief.get("media") or {}).get("input") or ""))
            rec = detect_media_aspect_recommendation(media_p) if media_p.is_dir() else None
            fmt["aspect_mode"] = "auto"
            if rec:
                fmt["orientation"] = rec["orientation"]
                fmt["width"] = rec["width"]
                fmt["height"] = rec["height"]
                fmt["aspect_decision_reason"] = rec["reason"]
            else:
                fmt.setdefault("orientation", "vertical")
                fmt.setdefault("width", 1080)
                fmt.setdefault("height", 1920)
        elif aspect == "16:9":
            fmt["aspect_mode"] = "manual"
            fmt["orientation"] = "horizontal"
            fmt["width"] = 1920
            fmt["height"] = 1080
        elif aspect == "9:16":
            fmt["aspect_mode"] = "manual"
            fmt["orientation"] = "vertical"
            fmt["width"] = 1080
            fmt["height"] = 1920
        fmt.setdefault("fps", 24)

        if payload.get("duration") is not None:
            dur = float(payload["duration"])
            if dur > 0:
                fmt["target_duration_seconds"] = {
                    "min": round(max(1.0, dur * 0.85), 1),
                    "max": round(dur * 1.15, 1),
                    "target": round(dur, 1),
                }

        fx_styles_in = payload.get("fx_styles")
        fx_style_in = payload.get("fx_style")
        if fx_styles_in is not None or fx_style_in is not None or is_new:
            if isinstance(fx_styles_in, list):
                cleaned_fx = [str(x).strip() for x in fx_styles_in if str(x).strip()]
            elif fx_style_in is not None:
                cleaned_fx = [str(fx_style_in).strip()] if str(fx_style_in).strip() else ["auto"]
            else:
                cleaned_fx = ["auto"]
            if not cleaned_fx:
                cleaned_fx = ["auto"]
            brief["editing"]["fx_styles"] = cleaned_fx
            brief["editing"]["fx_style"] = "auto" if (len(cleaned_fx) == 1 and cleaned_fx[0].lower() == "auto") else cleaned_fx[0]
            ctx_txt = str(((brief.get("content") or {}).get("project_context") or {}).get("summary_text") or "")
            goal_txt = str((brief.get("production") or {}).get("description") or "")
            fx_rec = recommend_fx_style(self.workflow_root, f"{goal_txt} {ctx_txt}", brief["editing"]["fx_style"])
            if fx_rec is not None:
                brief["editing"]["fx_style_recommended"] = fx_rec.style_id

        if payload.get("burn_subtitles") is not None:
            burn = bool(payload["burn_subtitles"])
            brief.setdefault("features", {})["subtitles"] = burn
            brief.setdefault("delivery", {})["burn_subtitles"] = burn
        elif is_new:
            brief.setdefault("features", {}).setdefault("subtitles", True)
            brief.setdefault("delivery", {}).setdefault("burn_subtitles", True)

        brief.setdefault("runtime", {})["type"] = "ffmpeg"
        brief["runtime"]["preferred_backend"] = "ffmpeg-standalone"
        brief.setdefault("delivery", {})["backend"] = "ffmpeg"
        brief["delivery"]["ready"] = True

        out_cfg = brief.setdefault("output", {})
        if not out_cfg.get("filename"):
            idx = 1
            while (out_dir / f"{ws.name}_V{idx}.mp4").exists():
                idx += 1
            out_cfg["filename"] = f"{ws.name}_V{idx}.mp4"
        if payload.get("output_filename"):
            out_cfg["filename"] = str(payload["output_filename"]).strip()
            out_cfg["overwrite_existing"] = True

        brief_path.write_text(yaml.safe_dump(brief, allow_unicode=True, sort_keys=False), encoding="utf-8")

        # 若尚无 pipeline-state.json 则初始化状态机
        sm = PipelineStateMachine(workspace_root=ws, workflow_root=self.workflow_root)
        if not sm.state_path.is_file():
            sm.initialize_state(
                production_id=str((brief.get("production") or {}).get("id") or ws.name),
                style_id=style_id,
                overwrite=True,
            )

        self.set_active_workspace(ws)
        self._record_recent_workspace(ws)
        snap = self.get_workspace_snapshot(ws)
        self.event_bus.publish("workspace_updated", {"workspace_root": str(ws)})
        return snap

    def list_all_skills(self) -> Dict[str, Any]:
        ws = self.active_workspace
        narrative = []
        for s in discover_styles(workspace_root=ws, workflow_root=self.workflow_root):
            item = s.to_summary_dict()
            item["skill_markdown"] = (
                s.skill_md_path.read_text(encoding="utf-8", errors="replace")[:4000]
                if s.skill_md_path.is_file()
                else ""
            )
            narrative.append(item)

        fx_list = []
        for f in list_fx_styles(self.workflow_root):
            d = f.to_summary_dict()
            d["skill_markdown"] = f.load_skill_text()
            d["preset"] = f.load_preset()
            fx_list.append(d)

        return {"narrative_styles": narrative, "fx_styles": fx_list}

    def save_custom_fx_style(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        raw_id = str(payload.get("id") or "").strip().lower()
        if not re.match(r"^[a-z0-9][a-z0-9_-]{1,48}$", raw_id):
            raise ValueError("FX 风格 ID 仅允许小写字母、数字、中划线或下划线（长度 2~49）")

        display_name = str(payload.get("display_name") or raw_id).strip()
        summary = str(payload.get("summary") or f"自定义场景特效风格 {display_name}").strip()
        tags = payload.get("domain_tags") or []
        if isinstance(tags, str):
            tags = [t.strip().lower() for t in re.split(r"[,，\s]+", tags) if t.strip()]
        else:
            tags = [str(t).strip().lower() for t in tags if str(t).strip()]

        skill_md = str(payload.get("skill_markdown") or f"# FX Style: {raw_id} ({display_name})\n\n{summary}\n")
        preset = payload.get("preset")
        if not isinstance(preset, dict):
            preset = {
                "id": raw_id,
                "palette": {
                    "bg": str(payload.get("bg") or "#1A263C"),
                    "accent": str(payload.get("accent") or "#38BDF8"),
                    "secondary": str(payload.get("secondary") or "#818CF8"),
                    "text": "#F8FAFC",
                    "subtext": "#CBD5E1",
                    "backdrop": "rgba(7, 12, 26, 0.76)",
                },
                "physics": {
                    "damping": int(payload.get("damping") or 16),
                    "stiffness": int(payload.get("stiffness") or 100),
                    "mass": float(payload.get("mass") or 1.0),
                },
                "scene": {
                    "bg_geometry": str(payload.get("bg_geometry") or "terrain_radar"),
                    "particle_mode": "flow_field",
                    "particle_count": 1200,
                    "bloom_intensity": 1.3,
                    "bloom_threshold": 0.78,
                    "chromatic_offset": 0.0012,
                    "noise_opacity": 0.04,
                    "vignette_darkness": 0.22,
                },
            }
        else:
            preset.setdefault("id", raw_id)

        lib_dir = resolve_fx_library_dir(self.workflow_root)
        style_dir = lib_dir / raw_id
        style_dir.mkdir(parents=True, exist_ok=True)
        (style_dir / "fx-skill.md").write_text(skill_md, encoding="utf-8")
        (style_dir / "lookdev-preset.json").write_text(
            json.dumps(preset, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

        reg_path = lib_dir / "registry.yaml"
        reg = yaml.safe_load(reg_path.read_text(encoding="utf-8")) if reg_path.is_file() else {"version": 1, "styles": []}
        styles_arr = list(reg.get("styles") or [])
        new_entry = {
            "id": raw_id,
            "display_name": display_name,
            "domain_tags": tags,
            "summary": summary,
            "skill_file": f"{raw_id}/fx-skill.md",
            "preset_file": f"{raw_id}/lookdev-preset.json",
        }
        updated = False
        for i, item in enumerate(styles_arr):
            if isinstance(item, dict) and str(item.get("id") or "").lower() == raw_id:
                styles_arr[i] = new_entry
                updated = True
                break
        if not updated:
            styles_arr.append(new_entry)
        reg["styles"] = styles_arr
        reg_path.write_text(yaml.safe_dump(reg, allow_unicode=True, sort_keys=False), encoding="utf-8")

        self.event_bus.publish("skills_updated", {"fx_style_id": raw_id})
        return {"saved": True, "fx_style": {**new_entry, "skill_markdown": skill_md, "preset": preset}}

    def _studio_settings_path(self) -> Path:
        return self.workflow_root / "runtime" / "studio-settings.yaml"

    def _llm_config_path(self) -> Path:
        return self.workflow_root / "runtime" / "llm-config.yaml"

    def _motion_studio_config_path(self) -> Path:
        return self.workflow_root / "runtime" / "motion-studio.yaml"

    def get_settings(self) -> Dict[str, Any]:
        ws = self.active_workspace
        llm_cfg = load_llm_config(workspace_root=ws, workflow_root=self.workflow_root)
        ms_cfg = load_motion_studio_config(workspace_root=ws, workflow_root=self.workflow_root)
        st_path = self._studio_settings_path()
        st_doc: Dict[str, Any] = {}
        if st_path.is_file():
            try:
                loaded = yaml.safe_load(st_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    st_doc = loaded
            except Exception:  # noqa: BLE001
                st_doc = {}
        raw_key = llm_cfg.api_key or ""
        masked = f"{raw_key[:4]}****{raw_key[-4:]}" if len(raw_key) > 8 else ("****" if raw_key else "")
        llm_yaml_vision = ""
        if self._llm_config_path().is_file():
            try:
                raw_llm = yaml.safe_load(self._llm_config_path().read_text(encoding="utf-8")) or {}
                if isinstance(raw_llm, dict):
                    llm_yaml_vision = str(raw_llm.get("vision_model") or "").strip()
            except Exception:  # noqa: BLE001
                llm_yaml_vision = ""
        vision_model = getattr(llm_cfg, "vision_model", "") or llm_yaml_vision or os.environ.get("VEW_VISION_MODEL", "") or llm_cfg.model

        # 解析 MotionStudio 目录路径（方便前端展示与编辑）
        ms_dir = ""
        if ms_cfg.cli_command:
            m = re.search(r'"([^"]+cli\.mjs)"|(\S+cli\.mjs)', ms_cfg.cli_command, re.IGNORECASE)
            if m:
                cli_f = Path(m.group(1) or m.group(2))
                ms_dir = str(cli_f.parent)

        return {
            "llm": {
                "api_key_set": bool(raw_key),
                "api_key_masked": masked,
                "base_url": llm_cfg.base_url,
                "model": llm_cfg.model,
                "vision_model": vision_model,
                "enable_thinking": bool(llm_cfg.enable_thinking),
                "reasoning_effort": llm_cfg.reasoning_effort,
                "thinking_protocol": llm_cfg.thinking_protocol,
            },
            "motion_studio": {
                "ready": bool(ms_cfg.cli_command),
                "cli_dir": ms_dir,
                "cli_command": ms_cfg.cli_command,
                "source": ms_cfg.source,
            },
            "tts": {
                "voice": str(st_doc.get("tts_voice") or os.environ.get("VEW_TTS_VOICE") or "zh-CN-YunxiNeural"),
                "available_voices": [
                    {"id": "zh-CN-YunxiNeural", "label": "云希 · 男声科技解说 (zh-CN-YunxiNeural)"},
                    {"id": "zh-CN-XiaoxiaoNeural", "label": "晓晓 · 女声温暖自然 (zh-CN-XiaoxiaoNeural)"},
                    {"id": "zh-CN-YunjianNeural", "label": "云健 · 男声沉稳广告 (zh-CN-YunjianNeural)"},
                    {"id": "zh-CN-XiaoyiNeural", "label": "晓伊 · 女声清亮活力 (zh-CN-XiaoyiNeural)"},
                    {"id": "en-US-AndrewNeural", "label": "Andrew · 英文科技男声 (en-US-AndrewNeural)"},
                ],
            },
        }

    def save_settings(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        llm_in = payload.get("llm") if isinstance(payload.get("llm"), dict) else payload
        tts_in = payload.get("tts") if isinstance(payload.get("tts"), dict) else payload
        ms_in = payload.get("motion_studio") if isinstance(payload.get("motion_studio"), dict) else {}

        llm_path = self._llm_config_path()
        llm_path.parent.mkdir(parents=True, exist_ok=True)
        existing_llm: Dict[str, Any] = {}
        if llm_path.is_file():
            try:
                loaded = yaml.safe_load(llm_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    existing_llm = loaded
            except Exception:  # noqa: BLE001
                existing_llm = {}

        new_key = str(llm_in.get("api_key") or "").strip()
        if new_key and not new_key.startswith("****") and "****" not in new_key:
            existing_llm["api_key"] = new_key
        if llm_in.get("base_url"):
            existing_llm["base_url"] = str(llm_in["base_url"]).strip()
        if llm_in.get("model"):
            existing_llm["model"] = str(llm_in["model"]).strip()
        if llm_in.get("vision_model") is not None:
            vm = str(llm_in["vision_model"]).strip()
            existing_llm["vision_model"] = vm or existing_llm.get("model", "")
        if "enable_thinking" in llm_in:
            existing_llm["enable_thinking"] = bool(llm_in["enable_thinking"])
        if llm_in.get("reasoning_effort"):
            eff = str(llm_in["reasoning_effort"]).strip().lower()
            if eff in ("auto", "low", "medium", "high"):
                existing_llm["reasoning_effort"] = eff
        if llm_in.get("thinking_protocol"):
            proto = str(llm_in["thinking_protocol"]).strip().lower()
            if proto in ("auto", "openai", "deepseek_extra"):
                existing_llm["thinking_protocol"] = proto

        llm_path.write_text(yaml.safe_dump(existing_llm, allow_unicode=True, sort_keys=False), encoding="utf-8")

        # 保存 MotionStudio 路径配置
        if "cli_dir" in ms_in or "cli_command" in ms_in:
            ms_path = self._motion_studio_config_path()
            ms_path.parent.mkdir(parents=True, exist_ok=True)
            cli_dir_raw = str(ms_in.get("cli_dir") or "").strip()
            cli_cmd_raw = str(ms_in.get("cli_command") or "").strip()
            final_cmd = ""
            if cli_dir_raw:
                p = Path(cli_dir_raw)
                cli_mjs = p if p.name.lower() == "cli.mjs" else (p / "cli.mjs")
                final_cmd = f'node "{cli_mjs}"'
            elif cli_cmd_raw:
                final_cmd = cli_cmd_raw
            if final_cmd:
                ms_path.write_text(
                    yaml.safe_dump({"cli_command": final_cmd, "timeout_seconds": 180}, allow_unicode=True, sort_keys=False),
                    encoding="utf-8",
                )

        st_path = self._studio_settings_path()
        st_doc: Dict[str, Any] = {}
        if st_path.is_file():
            try:
                loaded = yaml.safe_load(st_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    st_doc = loaded
            except Exception:  # noqa: BLE001
                st_doc = {}
        voice_val = str(tts_in.get("voice") or tts_in.get("tts_voice") or "").strip()
        if voice_val:
            st_doc["tts_voice"] = voice_val
        st_path.write_text(yaml.safe_dump(st_doc, allow_unicode=True, sort_keys=False), encoding="utf-8")

        self.event_bus.publish("settings_updated", {"llm_configured": bool(existing_llm.get("api_key"))})
        return {"saved": True, "settings": self.get_settings(), "health": self.get_health()}

    # ------------------------------------------------------------------
    # 叙事剪辑风格（L2 Styles）可视化浏览、在线编辑与 ZIP 导入导出
    # ------------------------------------------------------------------
    def _resolve_narrative_style_dir(self, style_id: str) -> Path:
        desc = resolve_style(
            style_id=style_id.strip(),
            workspace_root=self.active_workspace,
            workflow_root=self.workflow_root,
        )
        return desc.root_dir

    def list_narrative_style_files(self, style_id: str) -> Dict[str, Any]:
        root_dir = self._resolve_narrative_style_dir(style_id)
        files: List[Dict[str, Any]] = []
        allowed_exts = {".md", ".yaml", ".yml", ".json", ".txt"}
        for p in sorted(root_dir.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in allowed_exts:
                continue
            rel = str(p.relative_to(root_dir)).replace("\\", "/")
            files.append(
                {
                    "rel_path": rel,
                    "content": p.read_text(encoding="utf-8", errors="replace"),
                }
            )
        return {"style_id": style_id, "root_dir": str(root_dir), "files": files}

    def save_narrative_style_file(self, style_id: str, rel_path: str, content: str) -> Dict[str, Any]:
        root_dir = self._resolve_narrative_style_dir(style_id).resolve()
        clean_rel = rel_path.strip().replace("\\", "/").lstrip("/")
        if not clean_rel or ".." in clean_rel.split("/"):
            raise ValueError(f"非法相对路径: {rel_path}")
        target = (root_dir / clean_rel).resolve()
        try:
            target.relative_to(root_dir)
        except ValueError as exc:
            raise ValueError("路径越界，禁止写入风格目录之外") from exc

        # 若为 YAML 文件则严格校验语法
        if target.suffix.lower() in (".yaml", ".yml"):
            try:
                yaml.safe_load(content)
            except yaml.YAMLError as exc:
                raise ValueError(f"YAML 语法校验失败: {exc}") from exc
        elif target.suffix.lower() == ".json":
            try:
                json.loads(content)
            except json.JSONDecodeError as exc:
                raise ValueError(f"JSON 语法校验失败: {exc}") from exc

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        self.event_bus.publish("skills_updated", {"narrative_style_id": style_id, "file": clean_rel})
        return {"saved": True, "style_id": style_id, "rel_path": clean_rel}

    def export_narrative_style_zip(self, style_id: str) -> Dict[str, Any]:
        root_dir = self._resolve_narrative_style_dir(style_id).resolve()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for p in sorted(root_dir.rglob("*")):
                if p.is_file():
                    arc = str(p.relative_to(root_dir)).replace("\\", "/")
                    zf.write(p, arcname=arc)
        return {
            "style_id": style_id,
            "filename": f"{style_id}.narrative-style.zip",
            "zip_base64": base64.b64encode(buf.getvalue()).decode("ascii"),
        }

    def import_narrative_style_zip(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        b64 = str(payload.get("zip_base64") or "").strip()
        if not b64:
            raise ValueError("缺少 zip_base64 内容")
        raw = base64.b64decode(b64)
        with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
            names = [n.replace("\\", "/").lstrip("/") for n in zf.namelist() if not n.endswith("/")]
            if not any(n.endswith("SKILL.md") for n in names) or not any(n.endswith("style-profile.yaml") for n in names):
                raise ValueError("叙事风格 ZIP 包必须包含 SKILL.md 与 style-profile.yaml")

            # 自动剥离可能存在的单一顶层目录前缀
            first_segs = {n.split("/")[0] for n in names if "/" in n}
            strip_prefix = ""
            if len(first_segs) == 1 and all("/" in n for n in names):
                strip_prefix = next(iter(first_segs)) + "/"

            raw_id = str(payload.get("style_id") or "").strip().lower()
            if not raw_id:
                for n in names:
                    if n.endswith("style-profile.yaml"):
                        prof = yaml.safe_load(zf.read(n).decode("utf-8")) or {}
                        raw_id = str(prof.get("style_id") or "").strip().lower()
                        break
            if not raw_id and strip_prefix:
                raw_id = strip_prefix.rstrip("/").lower()
            if not re.match(r"^[a-z0-9][a-z0-9_-]{1,48}$", raw_id):
                raise ValueError(f"无法解析合法的 style_id: {raw_id}")

            target_dir = (self.workflow_root / "styles" / raw_id).resolve()
            target_dir.mkdir(parents=True, exist_ok=True)
            for orig_name in zf.namelist():
                if orig_name.endswith("/"):
                    continue
                norm = orig_name.replace("\\", "/").lstrip("/")
                rel = norm[len(strip_prefix) :] if (strip_prefix and norm.startswith(strip_prefix)) else norm
                if not rel or ".." in rel.split("/"):
                    continue
                dest = (target_dir / rel).resolve()
                dest.relative_to(target_dir)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(zf.read(orig_name))

        self.event_bus.publish("skills_updated", {"narrative_style_id": raw_id})
        return {"imported": True, "style_id": raw_id}

    def test_llm_connection(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        llm_in = payload.get("llm") if isinstance(payload.get("llm"), dict) else payload
        cfg = load_llm_config(workspace_root=self.active_workspace, workflow_root=self.workflow_root)
        api_key = str(llm_in.get("api_key") or "").strip()
        if not api_key or "****" in api_key:
            api_key = cfg.api_key
        base_url = str(llm_in.get("base_url") or cfg.base_url).strip().rstrip("/")
        model = str(llm_in.get("model") or cfg.model).strip()
        enable_thinking = bool(llm_in["enable_thinking"]) if "enable_thinking" in llm_in else cfg.enable_thinking
        reasoning_effort = str(llm_in.get("reasoning_effort") or cfg.reasoning_effort).strip().lower()
        thinking_protocol = str(llm_in.get("thinking_protocol") or cfg.thinking_protocol).strip().lower()
        if not api_key:
            return {"ok": False, "message": "未提供 API Key，请先填写后再测试连通性。"}

        test_cfg = LLMConfig(
            api_key=api_key,
            base_url=base_url,
            model=model,
            timeout_seconds=30,
            enable_thinking=enable_thinking,
            reasoning_effort=reasoning_effort,
            thinking_protocol=thinking_protocol,
        )
        adapter = OpenAICompatibleAdapter(config=test_cfg, mock_response_provider=None)
        t0 = time.monotonic()
        try:
            _clean, _reasoning = adapter.chat_completions_with_reasoning(
                messages=[{"role": "user", "content": "请回复 OK"}],
                temperature=0.0,
                max_tokens=16 if not enable_thinking else 64,
            )
            dt_ms = int((time.monotonic() - t0) * 1000)
            extra = f" · 深度思考已开启({reasoning_effort})" if enable_thinking else ""
            if adapter.last_degraded_reason:
                extra += " · 端点不支持推理参数已自动降级"
            return {
                "ok": True,
                "latency_ms": dt_ms,
                "message": f"连通成功 ({model}{extra}, {dt_ms}ms)",
            }
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "message": f"连接失败: {exc}"}

    def export_fx_style(self, style_id: str) -> Dict[str, Any]:
        entry = get_fx_style(self.workflow_root, style_id)
        if entry is None:
            raise FileNotFoundError(f"未找到指定 FX 风格包: {style_id}")
        return {
            "schema": "fx_skill_package_v1",
            "id": entry.style_id,
            "display_name": entry.display_name,
            "domain_tags": list(entry.domain_tags),
            "summary": entry.summary,
            "skill_markdown": entry.load_skill_text(),
            "preset": entry.load_preset(),
        }

    def import_fx_style(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        # 支持直接 JSON 包体或 base64 编码的 .zip 风格包
        if payload.get("zip_base64"):
            raw_bytes = base64.b64decode(str(payload["zip_base64"]))
            with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
                preset_doc = None
                skill_md = ""
                for name in zf.namelist():
                    lname = name.lower()
                    if lname.endswith("lookdev-preset.json") or (lname.endswith(".json") and preset_doc is None):
                        preset_doc = json.loads(zf.read(name).decode("utf-8"))
                    elif lname.endswith("fx-skill.md") or lname.endswith(".md"):
                        skill_md = zf.read(name).decode("utf-8", errors="replace")
                if not isinstance(preset_doc, dict):
                    raise ValueError("ZIP 包内未找到有效的 JSON 风格定义文件")
                if preset_doc.get("schema") == "fx_skill_package_v1":
                    return self.save_custom_fx_style(preset_doc)
                return self.save_custom_fx_style(
                    {
                        "id": preset_doc.get("id") or payload.get("id") or "",
                        "display_name": preset_doc.get("display_name") or preset_doc.get("id") or "",
                        "domain_tags": preset_doc.get("domain_tags") or [],
                        "summary": preset_doc.get("summary") or "",
                        "skill_markdown": skill_md,
                        "preset": preset_doc,
                    }
                )

        pkg = payload.get("package") if isinstance(payload.get("package"), dict) else payload
        if not pkg.get("id"):
            raise ValueError("导入的 FX Skill 缺少必填字段 id")
        if not isinstance(pkg.get("preset"), dict):
            raise ValueError("导入的 FX Skill 缺少必填字段 preset 对象")
        return self.save_custom_fx_style(pkg)

    def get_workspace_context(self) -> Dict[str, Any]:
        ws = self.active_workspace
        if ws is None:
            raise ValueError("尚未打开工作空间")
        brief = self._load_brief(ws)
        ctx = ((brief.get("content") or {}).get("project_context") or {})
        src_str = str(ctx.get("source_path") or "").strip()
        content = ""
        if src_str and Path(src_str).is_file():
            content = Path(src_str).read_text(encoding="utf-8", errors="replace")
        else:
            content = str(ctx.get("summary_text") or "")
        # 提取要点摘要（优先识别 Markdown 列表项或标题）
        highlights: List[str] = []
        for line in content.splitlines():
            s = line.strip()
            if s.startswith(("- ", "* ", "1.", "2.", "3.")):
                clean = re.sub(r"^[-*0-9.\s]+", "", s).strip()
                if len(clean) >= 6:
                    highlights.append(clean)
            if len(highlights) >= 6:
                break
        return {
            "source_path": src_str or str((ws / "product-info.md").resolve()),
            "content": content,
            "highlights": highlights,
        }

    def save_workspace_context(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        ws = self.active_workspace
        if ws is None:
            raise ValueError("尚未打开工作空间")
        content = str(payload.get("content") or "").strip()
        brief = self._load_brief(ws)
        existing_src = str(((brief.get("content") or {}).get("project_context") or {}).get("source_path") or "").strip()
        target_path = Path(existing_src).resolve() if (existing_src and Path(existing_src).is_file()) else (ws / "product-info.md").resolve()
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(content + "\n", encoding="utf-8")

        brief.setdefault("content", {})["project_context"] = {
            "source_path": str(target_path),
            "files": [str(target_path)],
            "summary_text": f"### {target_path.name}\n{content[:6000]}",
        }
        brief_path = resolve_production_dir(ws) / "brief.yaml"
        brief_path.write_text(yaml.safe_dump(brief, allow_unicode=True, sort_keys=False), encoding="utf-8")
        self.event_bus.publish("workspace_updated", {"workspace_root": str(ws)})
        return {"saved": True, "context": self.get_workspace_context(), "workspace": self.get_workspace_snapshot(ws)}

    def save_media_note(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        ws = self.active_workspace
        if ws is None:
            raise ValueError("尚未打开工作空间")
        filename = str(payload.get("filename") or "").strip()
        note = str(payload.get("note") or "").strip()
        if not filename:
            raise ValueError("必须提供素材 filename")
        brief = self._load_brief(ws)
        media_dir_str = str((brief.get("media") or {}).get("input") or "").strip()
        if not media_dir_str or not Path(media_dir_str).is_dir():
            raise FileNotFoundError("工作空间未绑定有效的素材目录")
        media_dir = Path(media_dir_str).resolve()
        manifest_path = media_dir / "media-manifest.yaml"
        manifest: Dict[str, Any] = {"assets": {}}
        if manifest_path.is_file():
            try:
                loaded = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    manifest = loaded if isinstance(loaded.get("assets"), dict) else {"assets": loaded}
            except Exception:  # noqa: BLE001
                manifest = {"assets": {}}
        if note:
            manifest["assets"][filename] = note
        else:
            manifest["assets"].pop(filename, None)
        manifest_path.write_text(yaml.safe_dump(manifest, allow_unicode=True, sort_keys=False), encoding="utf-8")

        # 同步回写已有的 media-audit.json，使界面立即可见
        audit_path = resolve_production_dir(ws) / "media-audit.json"
        if audit_path.is_file():
            try:
                audit = json.loads(audit_path.read_text(encoding="utf-8"))
                for cat in ("image", "video"):
                    for entry in ((audit.get("assets") or {}).get(cat) or []):
                        if isinstance(entry, dict) and (
                            entry.get("filename") == filename or entry.get("relative_path") == filename
                        ):
                            entry["semantic_description"] = note
                            entry["description_source"] = "user_note" if note else ""
                audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass

        self.event_bus.publish("workspace_updated", {"workspace_root": str(ws)})
        return {"saved": True, "workspace": self.get_workspace_snapshot(ws)}

    def rerender_single_shot(self, shot_id: str, dry_run: bool = False) -> Dict[str, Any]:
        ws = self.active_workspace
        if ws is None:
            raise ValueError("尚未打开工作空间")
        sid = shot_id.strip()
        if not sid:
            raise ValueError("必须提供 shot_id")
        prod = resolve_production_dir(ws)
        rg_dir = prod / "rendered-graphics"
        (rg_dir / f"{sid}.mp4").unlink(missing_ok=True)
        cache_idx = rg_dir / ".cache-index.json"
        if cache_idx.is_file():
            try:
                doc = json.loads(cache_idx.read_text(encoding="utf-8"))
                if isinstance(doc, dict):
                    doc.pop(sid, None)
                    cache_idx.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass

        state_path = prod / "pipeline-state.json"
        if state_path.is_file():
            st = json.loads(state_path.read_text(encoding="utf-8"))
            st["status"] = STATUS_FAILED
            st["current_stage"] = "stage4_5_motion_graphics"
            for stage_name in (
                "stage4_5_motion_graphics",
                "stage5_assembly",
                "stage6_finishing",
                "stage7_prerender_qa",
                "stage8_render",
                "stage9_post_render_qa",
                "stage10_closeout",
            ):
                if stage_name in (st.get("stages") or {}):
                    st["stages"][stage_name]["status"] = "PENDING"
                    st["stages"][stage_name]["error"] = None
            state_path.write_text(json.dumps(st, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        return self.start_pipeline_async(action="resume", dry_run=dry_run)

    def save_blueprint(self, blueprint: Dict[str, Any]) -> Dict[str, Any]:
        ws = self.active_workspace
        if ws is None:
            raise ValueError("尚未打开工作空间")
        if not isinstance(blueprint, dict):
            raise ValueError("blueprint 必须为 JSON 对象")
        bp_path = resolve_production_dir(ws) / "edit-blueprint.yaml"
        bp_path.write_text(yaml.safe_dump(blueprint, allow_unicode=True, sort_keys=False), encoding="utf-8")
        self.event_bus.publish("blueprint_updated", {"workspace_root": str(ws)})
        return {"saved": True, "blueprint": blueprint}

    def start_pipeline_async(
        self,
        action: str,
        pause_after: Optional[str] = None,
        dry_run: bool = False,
        note: str = "",
    ) -> Dict[str, Any]:
        ws = self.active_workspace
        if ws is None:
            raise ValueError("尚未打开工作空间")
        if not self._pipeline_lock.acquire(blocking=False):
            raise StateMachineError("流水线正在运行中，请等待当前任务完成")

        self._set_pipeline_running(True)

        def _worker() -> None:
            stop_poll = threading.Event()

            def _poll_state() -> None:
                last_sig = ""
                while not stop_poll.is_set():
                    try:
                        sm_r = PipelineStateMachine(workspace_root=ws, workflow_root=self.workflow_root)
                        summary = sm_r.get_status_summary()
                        sig = json.dumps(summary, ensure_ascii=False, sort_keys=True)
                        if sig != last_sig:
                            last_sig = sig
                            self.event_bus.publish("pipeline_state", summary)
                    except Exception:  # noqa: BLE001
                        pass
                    stop_poll.wait(0.8)

            poller = threading.Thread(target=_poll_state, daemon=True)
            poller.start()
            try:
                sm = PipelineStateMachine(workspace_root=ws, workflow_root=self.workflow_root)
                self.event_bus.publish("log", {"level": "info", "message": f"开始执行流水线动作: {action}"})
                if action == "run":
                    sm.run(pause_after=pause_after, dry_run=dry_run)
                elif action == "approve":
                    sm.approve(note=note, dry_run=dry_run, pause_after=pause_after)
                elif action == "resume":
                    sm.resume(pause_after=pause_after, dry_run=dry_run)
                else:
                    raise ValueError(f"未知流水线动作: {action}")
                final_summary = sm.get_status_summary()
                self.event_bus.publish("pipeline_state", final_summary)
                self.event_bus.publish("workspace_updated", {"workspace_root": str(ws)})
            except Exception as exc:  # noqa: BLE001
                self.event_bus.publish("log", {"level": "error", "message": f"流水线异常: {exc}"})
            finally:
                stop_poll.set()
                poller.join(timeout=1.5)
                self._set_pipeline_running(False)
                self._pipeline_lock.release()

        threading.Thread(target=_worker, daemon=True).start()
        return {"started": True, "action": action, "workspace_root": str(ws)}

    def _parse_intent_json(self, raw_text: str) -> Dict[str, Any]:
        """从 LLM 输出中提取结构化意图决策 JSON。"""
        cleaned = raw_text.strip()
        m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
        if m:
            cleaned = m.group(1)
        else:
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start != -1 and end != -1 and end > start:
                cleaned = cleaned[start : end + 1]
        parsed = json.loads(cleaned)
        if not isinstance(parsed, dict):
            raise ValueError("意图决策不是 JSON 对象")
        return parsed

    def _run_plan_blueprint_sync(self, ws: Path, dry_run: bool = False) -> Tuple[str, Optional[Dict[str, Any]], str]:
        """运行状态机至 stage2_blueprint，返回 (action_taken, blueprint, summary_text)。"""
        if not self._pipeline_lock.acquire(blocking=False):
            return "busy", None, "当前已有流水线任务正在后台执行，请稍候完成后再试。"
        self._set_pipeline_running(True)
        try:
            sm = PipelineStateMachine(workspace_root=ws, workflow_root=self.workflow_root)
            brief = self._load_brief(ws)
            sm.initialize_state(
                production_id=str((brief.get("production") or {}).get("id") or ws.name),
                style_id=str((brief.get("editing") or {}).get("skill") or "product-launch-kinetic"),
                overwrite=True,
            )
            llm_cfg = load_llm_config(workspace_root=ws, workflow_root=self.workflow_root)
            use_dry = dry_run or (
                not llm_cfg.api_key
                and not os.environ.get("VEW_LLM_MOCK_FILE")
                and not (resolve_production_dir(ws) / "edit-blueprint.yaml").is_file()
            )
            sm.run(pause_after="stage2_blueprint", dry_run=use_dry)
            summary = sm.get_status_summary()
            self.event_bus.publish("pipeline_state", summary)
            attached_bp = self._load_blueprint(ws)
            if summary.get("status") == STATUS_WAITING_APPROVAL and attached_bp:
                shots_n = len(((attached_bp.get("assembly_plan") or {}).get("shots") or []))
                beats_n = len(attached_bp.get("beats") or [])
                reasoning = str(attached_bp.get("style_reasoning") or "").strip()
                if not reasoning:
                    fx_list = (self._load_brief(ws).get("editing") or {}).get("fx_styles") or ["auto"]
                    fx_rec = (self._load_brief(ws).get("editing") or {}).get("fx_style_recommended") or "tech-cyber-telemetry"
                    reasoning = (
                        f"已按所选风格组合 `{', '.join(fx_list)}` 规划分镜。"
                        if fx_list != ["auto"]
                        else f"综合项目背景与素材特征，系统自动选用主风格 `{fx_rec}` 并按幕进行三维光影变奏。"
                    )
                msg = (
                    f"已完成素材审计与分镜规划（共 {beats_n} 幕 / {shots_n} 镜），流水线已挂起在 `stage2_blueprint` 等待你的确认。\n"
                    f"【AI 风格选型推理】{reasoning}\n"
                    "请直接在下方分镜卡片核对口播文案、时长与特效风格，点击「确认分镜并开始渲染」即可出片。"
                )
                return "blueprint_ready", attached_bp, msg
            err = (summary.get("last_error") or {}).get("message") or "未知错误"
            return "pipeline_failed", attached_bp, f"分镜规划未通过门禁：{err}"
        finally:
            self._set_pipeline_running(False)
            self._pipeline_lock.release()

    def _call_llm_director_router(self, ws: Path, history: List[Dict[str, Any]], user_text: str) -> Tuple[Dict[str, Any], str]:
        """调用真实 LLM（或 VEW_CHAT_MOCK_FILE 测试桩）输出 (结构化意图决策 JSON, 思考链文本)。"""
        chat_mock_file = str(os.environ.get("VEW_CHAT_MOCK_FILE") or "").strip()
        if chat_mock_file and Path(chat_mock_file).is_file():
            raw = Path(chat_mock_file).read_text(encoding="utf-8")
            return self._parse_intent_json(raw), ""

        llm_cfg = load_llm_config(workspace_root=ws, workflow_root=self.workflow_root)
        adapter = OpenAICompatibleAdapter(config=llm_cfg)
        skills = self.list_all_skills()
        fx_catalog = [f"{x['id']} ({x['display_name']}): {x['summary']}" for x in skills["fx_styles"]]
        nar_catalog = [f"{x['style_id']} ({x['display_name']})" for x in skills["narrative_styles"]]
        brief = self._load_brief(ws)
        bp = self._load_blueprint(ws)
        sm_status = "IDLE"
        if (resolve_production_dir(ws) / "pipeline-state.json").is_file():
            try:
                sm_status = PipelineStateMachine(workspace_root=ws, workflow_root=self.workflow_root).get_status_summary().get("status") or "IDLE"
            except Exception:  # noqa: BLE001
                sm_status = "IDLE"

        system_prompt = (
            "你是 ClipForge Studio 的专业 AI 视频导演中枢。请根据当前工作空间状态、可用风格库与用户自然语言指令，\n"
            "严格输出一个 JSON 对象（不要输出 Markdown 以外的多余解释），格式如下：\n"
            "{\n"
            '  "reply": "用专业、自然、简洁的简体中文回复用户，说明你的导演判断和即将执行的动作",\n'
            '  "action": "none | plan_blueprint | modify_blueprint | approve_and_render | update_settings",\n'
            '  "params": {\n'
            '    "duration_sec": 20,\n'
            '    "fx_styles": ["anime-cel-kinetic"],\n'
            '    "style_id": "product-launch-kinetic",\n'
            '    "goal": "本次视频目标描述",\n'
            '    "shot_edits": [{"shot_index": 2, "duration_sec": 2.0, "fx_style": "anime-cel-kinetic", "narration_text": "..."}]\n'
            "  }\n"
            "}\n\n"
            "决策规则：\n"
            "1. 用户提出创作/生成/制作/重做视频或分镜需求（如“用二次元风格做一个20秒视频”），必须输出 action='plan_blueprint'，并在 params 中提取 duration_sec、fx_styles（可多选数组）、goal。\n"
            "2. 用户要求修改已有分镜中的某镜时长/特效风格/口播，输出 action='modify_blueprint' 并在 params.shot_edits 中填写 1-based shot_index 与变更字段。\n"
            "3. 用户明确同意分镜并要求开始渲染/出片，输出 action='approve_and_render'。\n"
            "4. 用户仅调整画幅/风格/字幕等设置但不立即生成分镜，输出 action='update_settings'。\n"
            "5. 纯咨询、头脑风暴或闲聊，输出 action='none' 并给出有洞察力的专业导演建议。\n\n"
            f"当前工作空间状态: status={sm_status}, has_blueprint={bp is not None}, current_fx={((brief.get('editing') or {}).get('fx_styles') or ['auto'])}\n"
            "可用叙事风格 (style_id):\n- " + "\n- ".join(nar_catalog) + "\n"
            "可用场景特效风格 (fx_styles):\n- " + "\n- ".join(fx_catalog)
        )

        messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for h in history[-8:]:
            role = h.get("role")
            content = str(h.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content[:1200]})
        if not messages or messages[-1].get("content") != user_text:
            messages.append({"role": "user", "content": user_text})

        raw_reply, reasoning_text = adapter.chat_completions_with_reasoning(messages=messages, temperature=0.2)
        return self._parse_intent_json(raw_reply), reasoning_text

    def handle_director_chat(self, message: str, dry_run: bool = False) -> Dict[str, Any]:
        """AI 导演对话中枢：已配置 LLM 时走真实 LLM 结构化意图路由；未配置时清晰引导设置模型。"""
        ws = self.active_workspace
        if ws is None:
            raise ValueError("请先在左侧边栏选择或新建一个工作空间")

        text = message.strip()
        if not text:
            raise ValueError("消息内容不能为空")

        history = self._load_chat_history(ws)
        user_msg = {
            "id": f"u-{int(time.time() * 1000)}",
            "role": "user",
            "content": text,
            "timestamp": utc_now_iso(),
        }
        history.append(user_msg)

        llm_cfg = load_llm_config(workspace_root=ws, workflow_root=self.workflow_root)
        has_llm_router = bool(llm_cfg.api_key or os.environ.get("VEW_CHAT_MOCK_FILE"))

        reply_text = ""
        reasoning_text = ""
        action_taken = "reply"
        attached_blueprint: Optional[Dict[str, Any]] = None

        if has_llm_router:
            try:
                decision, reasoning_text = self._call_llm_director_router(ws, history, text)
            except Exception as exc:  # noqa: BLE001
                decision = {"reply": f"AI 导演模型调用失败：{exc}", "action": "none", "params": {}}
                reasoning_text = ""

            llm_reply = str(decision.get("reply") or "").strip()
            intent_action = str(decision.get("action") or "none").strip().lower()
            params = decision.get("params") if isinstance(decision.get("params"), dict) else {}

            if intent_action == "plan_blueprint":
                patch: Dict[str, Any] = {"workspace_root": str(ws)}
                if params.get("goal"):
                    patch["goal"] = str(params["goal"])
                else:
                    patch["goal"] = text
                if params.get("duration_sec"):
                    patch["duration"] = float(params["duration_sec"])
                if isinstance(params.get("fx_styles"), list) and params["fx_styles"]:
                    patch["fx_styles"] = [str(x).strip() for x in params["fx_styles"] if str(x).strip()]
                elif params.get("fx_style"):
                    patch["fx_styles"] = [str(params["fx_style"]).strip()]
                if params.get("style_id"):
                    patch["style_id"] = str(params["style_id"]).strip()
                self.open_or_update_workspace(patch)

                act, bp_out, plan_summary = self._run_plan_blueprint_sync(ws, dry_run=dry_run)
                action_taken = act
                attached_blueprint = bp_out
                reply_text = f"{llm_reply}\n\n{plan_summary}" if llm_reply else plan_summary

            elif intent_action == "modify_blueprint":
                bp = self._load_blueprint(ws)
                if bp is None:
                    reply_text = llm_reply or "当前工作空间还没有可修改的分镜蓝图，请先让我为你生成分镜。"
                else:
                    shots = ((bp.get("assembly_plan") or {}).get("shots") or [])
                    beats = bp.get("beats") or []
                    edits = params.get("shot_edits") if isinstance(params.get("shot_edits"), list) else []
                    applied_notes: List[str] = []
                    for ed in edits:
                        if not isinstance(ed, dict):
                            continue
                        idx = int(ed.get("shot_index") or 1) - 1
                        if 0 <= idx < len(shots):
                            sh = shots[idx]
                            if ed.get("duration_sec"):
                                nd = max(0.8, float(ed["duration_sec"]))
                                sh["duration_sec"] = nd
                                sh["timeline_duration_sec"] = nd
                                applied_notes.append(f"第 {idx + 1} 镜时长 → {nd}s")
                            if ed.get("fx_style"):
                                ms = sh.setdefault("motion_spec", {})
                                ms["fx_style"] = str(ed["fx_style"]).strip()
                                ms["lookdev_preset"] = str(ed["fx_style"]).strip()
                                applied_notes.append(f"第 {idx + 1} 镜风格 → `{ms['fx_style']}`")
                            if ed.get("narration_text"):
                                bid = sh.get("beat_id")
                                for b in beats:
                                    if isinstance(b, dict) and b.get("beat_id") == bid:
                                        b["narration_text"] = str(ed["narration_text"]).strip()
                                        applied_notes.append(f"第 {idx + 1} 镜口播已更新")
                    if applied_notes:
                        self.save_blueprint(bp)
                        attached_blueprint = bp
                        action_taken = "blueprint_edited"
                        reply_text = (llm_reply + "\n" if llm_reply else "") + "已落盘修改：" + "；".join(applied_notes) + "。"
                    else:
                        reply_text = llm_reply or "未识别到具体镜头变更字段，请直接在下方分镜卡片微调。"

            elif intent_action == "approve_and_render":
                sm = PipelineStateMachine(workspace_root=ws, workflow_root=self.workflow_root)
                summary = sm.get_status_summary()
                if summary.get("status") == STATUS_WAITING_APPROVAL:
                    self.start_pipeline_async(action="approve", note=text, dry_run=dry_run)
                    action_taken = "pipeline_approved"
                else:
                    self.start_pipeline_async(action="run", dry_run=dry_run)
                    action_taken = "pipeline_started"
                reply_text = llm_reply or "已启动后台全链路渲染，请在右侧面板实时查看进度。"

            elif intent_action == "update_settings":
                patch = {"workspace_root": str(ws)}
                if isinstance(params.get("fx_styles"), list) and params["fx_styles"]:
                    patch["fx_styles"] = params["fx_styles"]
                if params.get("duration_sec"):
                    patch["duration"] = float(params["duration_sec"])
                if params.get("style_id"):
                    patch["style_id"] = str(params["style_id"])
                self.open_or_update_workspace(patch)
                action_taken = "settings_updated"
                reply_text = llm_reply or "已更新当前工作空间创作参数。"
            else:
                action_taken = "reply"
                reply_text = llm_reply or "已理解你的想法，随时告诉我你想生成的视频方向或风格偏好。"
        else:
            # 未配置真实 LLM（但允许离线测试通过 VEW_LLM_MOCK_FILE 跑蓝图生成）
            if os.environ.get("VEW_LLM_MOCK_FILE") and any(k in text for k in ("生成", "制作", "分镜", "分析素材")):
                act, bp_out, plan_summary = self._run_plan_blueprint_sync(ws, dry_run=dry_run)
                action_taken = act
                attached_blueprint = bp_out
                reply_text = plan_summary
            else:
                action_taken = "llm_required"
                reply_text = (
                    "当前尚未配置大语言模型（LLM API Key），AI 导演对话路由暂不可用。\n"
                    "请点击右上角「LLM 未配置 · 点击设置」填写模型配置并保存，随后即可用自然语言直接指挥规划分镜、混搭特效与渲染成片。"
                )

        assistant_msg: Dict[str, Any] = {
            "id": f"a-{int(time.time() * 1000)}",
            "role": "assistant",
            "content": reply_text,
            "action": action_taken,
            "timestamp": utc_now_iso(),
        }
        if reasoning_text:
            assistant_msg["reasoning_text"] = reasoning_text
        if attached_blueprint is not None:
            assistant_msg["blueprint_card"] = attached_blueprint

        history.append(assistant_msg)
        self._save_chat_history(ws, history)
        self.event_bus.publish("chat_message", assistant_msg)
        return {
            "reply": assistant_msg,
            "workspace": self.get_workspace_snapshot(ws),
        }


def create_studio_server(
    workflow_root: Path,
    host: str = "127.0.0.1",
    port: int = 8765,
    default_workspace: Optional[Path] = None,
) -> Tuple[ThreadingHTTPServer, StudioRuntimeContext]:
    """创建本地导演台 ThreadingHTTPServer 与上下文实例。"""
    ctx = StudioRuntimeContext(workflow_root=workflow_root, default_workspace=default_workspace)

    class StudioRequestHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # 保持控制台输出精简
            return

        def _send_cors_headers(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Range")
            self.send_header("Access-Control-Expose-Headers", "Content-Range, Accept-Ranges, Content-Length")

        def _send_json(self, status: int, data: Dict[str, Any]) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self._send_cors_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0:
                return {}
            raw = self.rfile.read(length).decode("utf-8", errors="replace")
            if not raw.strip():
                return {}
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError("请求体必须为 JSON 对象")
            return parsed

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(HTTPStatus.NO_CONTENT)
            self._send_cors_headers()
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _handle_media_stream(self, query: Dict[str, List[str]]) -> None:
            raw_path = (query.get("path") or [""])[0]
            if not raw_path:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "缺少 path 参数"})
                return
            target = Path(raw_path)
            if not ctx.is_path_allowed(target):
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "路径不在允许的工作区/素材白名单内或文件不存在"})
                return

            resolved = target.resolve()
            file_size = resolved.stat().st_size
            ctype, _ = mimetypes.guess_type(str(resolved))
            if not ctype:
                ctype = "video/mp4" if resolved.suffix.lower() == ".mp4" else "application/octet-stream"

            range_hdr = self.headers.get("Range")
            start = 0
            end = file_size - 1
            status = HTTPStatus.OK

            if range_hdr and range_hdr.startswith("bytes="):
                spec = range_hdr.replace("bytes=", "", 1).split(",")[0].strip()
                parts = spec.split("-")
                if parts[0]:
                    start = int(parts[0])
                if len(parts) > 1 and parts[1]:
                    end = min(int(parts[1]), file_size - 1)
                if start >= file_size or start > end:
                    self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    self._send_cors_headers()
                    self.send_header("Content-Range", f"bytes */{file_size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                status = HTTPStatus.PARTIAL_CONTENT

            chunk_len = (end - start) + 1
            self.send_response(status)
            self._send_cors_headers()
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(chunk_len))
            if status == HTTPStatus.PARTIAL_CONTENT:
                self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
            self.end_headers()

            with resolved.open("rb") as fh:
                fh.seek(start)
                remaining = chunk_len
                while remaining > 0:
                    buf = fh.read(min(65536, remaining))
                    if not buf:
                        break
                    try:
                        self.wfile.write(buf)
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        break
                    remaining -= len(buf)

        def _handle_sse_events(self) -> None:
            self.send_response(HTTPStatus.OK)
            self._send_cors_headers()
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()

            q = ctx.event_bus.subscribe()
            try:
                # 首次连接立即推送一次当前快照状态
                snap = ctx.get_workspace_snapshot()
                init_line = f"event: connected\ndata: {json.dumps({'opened': snap['opened'], 'pipeline_running': snap['pipeline_running']}, ensure_ascii=False)}\n\n"
                self.wfile.write(init_line.encode("utf-8"))
                self.wfile.flush()

                while True:
                    try:
                        item = q.get(timeout=15.0)
                        msg = f"event: {item['event']}\ndata: {json.dumps(item['data'], ensure_ascii=False)}\n\n"
                        self.wfile.write(msg.encode("utf-8"))
                        self.wfile.flush()
                    except queue.Empty:
                        self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            finally:
                ctx.event_bus.unsubscribe(q)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            query = parse_qs(parsed.query)
            try:
                if path == "/api/health":
                    self._send_json(HTTPStatus.OK, ctx.get_health())
                elif path == "/api/settings":
                    self._send_json(HTTPStatus.OK, ctx.get_settings())
                elif path == "/api/workspace":
                    self._send_json(HTTPStatus.OK, ctx.get_workspace_snapshot())
                elif path == "/api/workspace/context":
                    self._send_json(HTTPStatus.OK, ctx.get_workspace_context())
                elif path == "/api/skills":
                    self._send_json(HTTPStatus.OK, ctx.list_all_skills())
                elif path.startswith("/api/skills/fx/") and path.endswith("/export"):
                    sid = path[len("/api/skills/fx/") : -len("/export")].strip("/")
                    self._send_json(HTTPStatus.OK, ctx.export_fx_style(sid))
                elif path.startswith("/api/styles/") and path.endswith("/files"):
                    sid = path[len("/api/styles/") : -len("/files")].strip("/")
                    self._send_json(HTTPStatus.OK, ctx.list_narrative_style_files(sid))
                elif path.startswith("/api/styles/") and path.endswith("/export"):
                    sid = path[len("/api/styles/") : -len("/export")].strip("/")
                    self._send_json(HTTPStatus.OK, ctx.export_narrative_style_zip(sid))
                elif path == "/api/media/stream":
                    self._handle_media_stream(query)
                elif path == "/api/pipeline/events":
                    self._handle_sse_events()
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"未知接口: {path}"})
            except Exception as exc:  # noqa: BLE001
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

        def do_PUT(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            try:
                payload = self._read_json_body()
                if path.startswith("/api/styles/") and path.endswith("/file"):
                    sid = path[len("/api/styles/") : -len("/file")].strip("/")
                    res = ctx.save_narrative_style_file(
                        style_id=sid,
                        rel_path=str(payload.get("rel_path") or ""),
                        content=str(payload.get("content") or ""),
                    )
                    self._send_json(HTTPStatus.OK, res)
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"未知接口: {path}"})
            except (ValueError, FileNotFoundError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            try:
                payload = self._read_json_body()
                if path == "/api/workspace/open":
                    self._send_json(HTTPStatus.OK, ctx.open_or_update_workspace(payload))
                elif path == "/api/workspace/context":
                    self._send_json(HTTPStatus.OK, ctx.save_workspace_context(payload))
                elif path == "/api/media/note":
                    self._send_json(HTTPStatus.OK, ctx.save_media_note(payload))
                elif path == "/api/settings":
                    self._send_json(HTTPStatus.OK, ctx.save_settings(payload))
                elif path == "/api/settings/test":
                    self._send_json(HTTPStatus.OK, ctx.test_llm_connection(payload))
                elif path == "/api/skills/fx":
                    self._send_json(HTTPStatus.OK, ctx.save_custom_fx_style(payload))
                elif path == "/api/skills/fx/import":
                    self._send_json(HTTPStatus.OK, ctx.import_fx_style(payload))
                elif path == "/api/styles/import":
                    self._send_json(HTTPStatus.OK, ctx.import_narrative_style_zip(payload))
                elif path == "/api/blueprint":
                    bp = payload.get("blueprint") if "blueprint" in payload else payload
                    self._send_json(HTTPStatus.OK, ctx.save_blueprint(bp))
                elif path == "/api/pipeline/rerender-shot":
                    res = ctx.rerender_single_shot(
                        shot_id=str(payload.get("shot_id") or ""),
                        dry_run=bool(payload.get("dry_run", False)),
                    )
                    self._send_json(HTTPStatus.ACCEPTED, res)
                elif path == "/api/chat":
                    msg = str(payload.get("message") or "")
                    dry_run = bool(payload.get("dry_run", False))
                    result = ctx.handle_director_chat(msg, dry_run=dry_run)
                    if payload.get("stream"):
                        self.send_response(HTTPStatus.OK)
                        self._send_cors_headers()
                        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                        self.send_header("Cache-Control", "no-cache")
                        self.end_headers()
                        text_out = str(result["reply"].get("content") or "")
                        for idx in range(0, len(text_out), 24):
                            chunk = text_out[idx : idx + 24]
                            self.wfile.write(
                                f"event: delta\ndata: {json.dumps({'text': chunk}, ensure_ascii=False)}\n\n".encode("utf-8")
                            )
                            self.wfile.flush()
                        self.wfile.write(
                            f"event: done\ndata: {json.dumps(result, ensure_ascii=False)}\n\n".encode("utf-8")
                        )
                        self.wfile.flush()
                    else:
                        self._send_json(HTTPStatus.OK, result)
                elif path == "/api/pipeline/run":
                    res = ctx.start_pipeline_async(
                        action="run",
                        pause_after=payload.get("pause_after"),
                        dry_run=bool(payload.get("dry_run", False)),
                    )
                    self._send_json(HTTPStatus.ACCEPTED, res)
                elif path == "/api/pipeline/approve":
                    res = ctx.start_pipeline_async(
                        action="approve",
                        pause_after=payload.get("pause_after"),
                        dry_run=bool(payload.get("dry_run", False)),
                        note=str(payload.get("note") or ""),
                    )
                    self._send_json(HTTPStatus.ACCEPTED, res)
                elif path == "/api/pipeline/resume":
                    res = ctx.start_pipeline_async(
                        action="resume",
                        pause_after=payload.get("pause_after"),
                        dry_run=bool(payload.get("dry_run", False)),
                    )
                    self._send_json(HTTPStatus.ACCEPTED, res)
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"未知接口: {path}"})
            except (ValueError, FileNotFoundError, StateMachineError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

        def do_PUT(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            try:
                payload = self._read_json_body()
                if path.startswith("/api/styles/") and path.endswith("/file"):
                    sid = path[len("/api/styles/") : -len("/file")].strip("/")
                    res = ctx.save_narrative_style_file(
                        style_id=sid,
                        rel_path=str(payload.get("rel_path") or ""),
                        content=str(payload.get("content") or ""),
                    )
                    self._send_json(HTTPStatus.OK, res)
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"未知接口: {path}"})
            except (ValueError, FileNotFoundError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

    server = ThreadingHTTPServer((host, int(port)), StudioRequestHandler)
    return server, ctx


def run_studio_server(
    workflow_root: Path,
    host: str = "127.0.0.1",
    port: int = 8765,
    default_workspace: Optional[Path] = None,
) -> int:
    server, _ = create_studio_server(
        workflow_root=workflow_root,
        host=host,
        port=port,
        default_workspace=default_workspace,
    )
    print(f"Video Editing Studio API 服务已启动: http://{host}:{port}")
    if default_workspace:
        print(f"  默认工作空间 : {default_workspace.resolve()}")
    print("  按 Ctrl+C 停止服务")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在关闭服务...")
    finally:
        server.server_close()
    return 0
