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
from engine.llm_adapter import load_llm_config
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


ENGINE_VERSION = "0.2.0-step-b1"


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

    def get_workspace_snapshot(self, workspace_root: Optional[Path] = None) -> Dict[str, Any]:
        ws = (workspace_root or self.active_workspace)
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

        fx_style = payload.get("fx_style")
        if fx_style is not None or is_new:
            fx_req = str(fx_style or "auto").strip()
            brief["editing"]["fx_style"] = fx_req
            ctx_txt = str(((brief.get("content") or {}).get("project_context") or {}).get("summary_text") or "")
            goal_txt = str((brief.get("production") or {}).get("description") or "")
            fx_rec = recommend_fx_style(self.workflow_root, f"{goal_txt} {ctx_txt}", fx_req)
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

    def get_settings(self) -> Dict[str, Any]:
        ws = self.active_workspace
        llm_cfg = load_llm_config(workspace_root=ws, workflow_root=self.workflow_root)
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
        return {
            "llm": {
                "api_key_set": bool(raw_key),
                "api_key_masked": masked,
                "base_url": llm_cfg.base_url,
                "model": llm_cfg.model,
                "vision_model": vision_model,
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

        llm_path.write_text(yaml.safe_dump(existing_llm, allow_unicode=True, sort_keys=False), encoding="utf-8")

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

    def test_llm_connection(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        llm_in = payload.get("llm") if isinstance(payload.get("llm"), dict) else payload
        cfg = load_llm_config(workspace_root=self.active_workspace, workflow_root=self.workflow_root)
        api_key = str(llm_in.get("api_key") or "").strip()
        if not api_key or "****" in api_key:
            api_key = cfg.api_key
        base_url = str(llm_in.get("base_url") or cfg.base_url).strip().rstrip("/")
        model = str(llm_in.get("model") or cfg.model).strip()
        if not api_key:
            return {"ok": False, "message": "未提供 API Key，请先填写后再测试连通性。"}

        endpoint = f"{base_url}/chat/completions"
        req_body = json.dumps(
            {
                "model": model,
                "messages": [{"role": "user", "content": "ping"}],
                "max_tokens": 5,
                "temperature": 0,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            endpoint,
            data=req_body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                dt_ms = int((time.monotonic() - t0) * 1000)
                parsed = json.loads(raw)
                ok = bool(parsed.get("choices"))
                return {
                    "ok": ok,
                    "latency_ms": dt_ms,
                    "message": f"连通成功 ({model}, {dt_ms}ms)" if ok else "接口返回缺少 choices 字段",
                }
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")[:260]
            return {"ok": False, "message": f"HTTP {exc.code}: {err_body}"}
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

    def handle_director_chat(self, message: str, dry_run: bool = False) -> Dict[str, Any]:
        """AI 导演对话中枢：识别意图并驱动分镜生成、单镜修改或流水线放行。"""
        ws = self.active_workspace
        if ws is None:
            raise ValueError("请先在左侧边栏打开或初始化一个工作空间")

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

        reply_text = ""
        action_taken = "reply"
        attached_blueprint: Optional[Dict[str, Any]] = None

        # 1) 识别单镜修改指令（如“把第 2 镜换成二次元风，缩短到 2 秒”）
        shot_match = re.search(r"第\s*(\d+)\s*镜", text)
        if shot_match and self._load_blueprint(ws) is not None:
            shot_idx = int(shot_match.group(1)) - 1
            bp = self._load_blueprint(ws) or {}
            shots = ((bp.get("assembly_plan") or {}).get("shots") or [])
            if 0 <= shot_idx < len(shots):
                shot = shots[shot_idx]
                changes: List[str] = []
                # 检测时长调整
                dur_m = re.search(r"(\d+(?:\.\d+)?)\s*秒", text)
                if dur_m:
                    new_dur = max(0.8, float(dur_m.group(1)))
                    shot["duration_sec"] = new_dur
                    shot["timeline_duration_sec"] = new_dur
                    changes.append(f"时长调整为 {new_dur}s")
                # 检测特效风格切换
                fx_rec = recommend_fx_style(self.workflow_root, context_text=text, requested_fx_style="auto")
                if fx_rec is not None and any(
                    k in text.lower()
                    for k in ("风", "特效", "二次元", "动漫", "体素", "游戏", "工业", "cad", "温暖", "生活", "儿童", "积木", "科技", "遥测")
                ):
                    ms = shot.setdefault("motion_spec", {})
                    ms["fx_style"] = fx_rec.style_id
                    ms["lookdev_preset"] = fx_rec.style_id
                    changes.append(f"特效风格切换为 `{fx_rec.style_id}`（{fx_rec.display_name}）")
                if changes:
                    self.save_blueprint(bp)
                    attached_blueprint = bp
                    action_taken = "blueprint_edited"
                    reply_text = (
                        f"已按你的导演指令更新第 {shot_idx + 1} 镜（`{shot.get('shot_id')}`）："
                        + "、".join(changes)
                        + "。你可以在下方分镜卡片中继续微调，或点击「确认分镜并开始渲染」。"
                    )

        # 2) 识别确认审批 / 开始渲染意图
        if not reply_text and any(k in text for k in ("确认分镜", "开始渲染", "批准", "放行")):
            sm = PipelineStateMachine(workspace_root=ws, workflow_root=self.workflow_root)
            summary = sm.get_status_summary()
            if summary.get("status") == STATUS_WAITING_APPROVAL:
                self.start_pipeline_async(action="approve", note=text, dry_run=dry_run)
                action_taken = "pipeline_approved"
                reply_text = "已放行分镜审批门禁，正在后台执行 TTS 配音对齐、3D 特效渲染与成片合成，请在右侧面板实时查看进度。"
            else:
                self.start_pipeline_async(action="run", dry_run=dry_run)
                action_taken = "pipeline_started"
                reply_text = "已启动全链路后台渲染，请在右侧面板查看各阶段进度。"

        # 3) 识别创作 / 生成分镜意图
        if not reply_text and any(k in text for k in ("生成", "制作", "宣发", "分镜", "分析素材", "规划", "重渲")):
            # 解析可选时长与 FX 风格关键词更新 brief.yaml
            patch: Dict[str, Any] = {"workspace_root": str(ws), "goal": text}
            dur_m = re.search(r"(\d+(?:\.\d+)?)\s*秒", text)
            if dur_m:
                patch["duration"] = float(dur_m.group(1))
            if any(k in text.lower() for k in ("二次元", "动漫", "体素", "游戏", "工业", "cad", "温暖", "生活", "儿童", "积木", "科技", "遥测")):
                fx_rec = recommend_fx_style(self.workflow_root, context_text=text, requested_fx_style="auto")
                if fx_rec is not None:
                    patch["fx_style"] = fx_rec.style_id
            self.open_or_update_workspace(patch)

            # 同步执行至 stage2_blueprint（通常 < 10s），使对话流立即内嵌分镜审批卡片
            if self._pipeline_lock.acquire(blocking=False):
                self._set_pipeline_running(True)
                try:
                    sm = PipelineStateMachine(workspace_root=ws, workflow_root=self.workflow_root)
                    # 重置状态以便重新规划分镜
                    brief = self._load_brief(ws)
                    sm.initialize_state(
                        production_id=str((brief.get("production") or {}).get("id") or ws.name),
                        style_id=str((brief.get("editing") or {}).get("skill") or "product-launch-kinetic"),
                        overwrite=True,
                    )
                    # 若工作区无旧蓝图且未配置 LLM/Mock，允许 dry_run 兜底避免卡死
                    llm_cfg = load_llm_config(workspace_root=ws, workflow_root=self.workflow_root)
                    use_dry = dry_run or (not llm_cfg.api_key and not os.environ.get("VEW_LLM_MOCK_FILE") and not (resolve_production_dir(ws) / "edit-blueprint.yaml").is_file())
                    sm.run(pause_after="stage2_blueprint", dry_run=use_dry)
                    summary = sm.get_status_summary()
                    self.event_bus.publish("pipeline_state", summary)
                    attached_blueprint = self._load_blueprint(ws)
                    if summary.get("status") == STATUS_WAITING_APPROVAL and attached_blueprint:
                        action_taken = "blueprint_ready"
                        shots_n = len(((attached_blueprint.get("assembly_plan") or {}).get("shots") or []))
                        beats_n = len(attached_blueprint.get("beats") or [])
                        reasoning = str(attached_blueprint.get("style_reasoning") or "").strip()
                        if not reasoning:
                            brief_now = self._load_brief(ws)
                            fx_rec = (brief_now.get("editing") or {}).get("fx_style_recommended") or "tech-cyber-telemetry"
                            reasoning = f"综合项目背景与素材特征，系统自动选用主风格 `{fx_rec}` 并按幕进行三维光影变奏。"
                        reply_text = (
                            f"已完成素材审计与分镜规划（共 {beats_n} 幕 / {shots_n} 镜），流水线已挂起在 `stage2_blueprint` 等待你的确认。\n"
                            f"【AI 风格选型推理】{reasoning}\n"
                            "请直接在下方分镜卡片核对口播文案、时长与特效风格，点击「确认分镜并开始渲染」即可出片。"
                        )
                    else:
                        action_taken = "pipeline_failed"
                        err = (summary.get("last_error") or {}).get("message") or "未知错误"
                        reply_text = f"分镜规划未通过门禁：{err}"
                finally:
                    self._set_pipeline_running(False)
                    self._pipeline_lock.release()
            else:
                reply_text = "当前已有流水线任务正在后台执行，请稍候完成后再试。"

        # 4) 兜底智能导演回复
        if not reply_text:
            brief = self._load_brief(ws)
            fx_rec = (brief.get("editing") or {}).get("fx_style_recommended") or "tech-cyber-telemetry"
            reply_text = (
                f"已收到你的导演备注。当前工作空间已绑定素材目录，推荐特效风格为 `{fx_rec}`。"
                "你可以直接说「分析素材并生成 20 秒产品宣发分镜」，或在生成后说「把第 2 镜换成工业 CAD 蓝图风，缩短到 2.5 秒」。"
            )

        assistant_msg: Dict[str, Any] = {
            "id": f"a-{int(time.time() * 1000)}",
            "role": "assistant",
            "content": reply_text,
            "action": action_taken,
            "timestamp": utc_now_iso(),
        }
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
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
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
                elif path == "/api/media/stream":
                    self._handle_media_stream(query)
                elif path == "/api/pipeline/events":
                    self._handle_sse_events()
                else:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"未知接口: {path}"})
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
