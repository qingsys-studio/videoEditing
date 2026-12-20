"""音频、曲库、配音库、真人干声上传与动效字幕皮肤 API 路由服务。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict
from urllib.parse import quote
import base64

from engine.api.app import StudioAppContext
from engine.contracts.paradigm_registry import list_visual_paradigms
from engine.contracts.subtitle_styles import list_subtitle_effects, list_subtitle_styles
from engine.skills.asset_packager import list_custom_assets
from engine.skills.music_library import list_all_music_tracks
from engine.skills.voice_library import (
    BUILTIN_VOICE_PRESETS,
    list_local_voice_files,
    save_uploaded_bgm_file,
    save_uploaded_voice_file,
)
from engine.storage.atomic_io import atomic_write_yaml, safe_read_yaml
from engine.storage.config_store import load_studio_settings, save_studio_settings
from engine.storage.run_store import resolve_production_dir


def _stream_url(file_path: str) -> str:
    return f"/api/media/stream?path={quote(str(Path(file_path).resolve()), safe='')}"


def get_asset_library(ctx: StudioAppContext) -> Dict[str, Any]:
    """统一返回视觉范式、6 套动效字幕皮肤、内置/本地曲库与内置/本地配音库。"""
    st = load_studio_settings(ctx.workflow_root)
    tracks = list_all_music_tracks(ctx.workflow_root, workspace_root=ctx.active_workspace)
    for t in tracks:
        t["stream_url"] = _stream_url(t["file_path"])
    voices = list_local_voice_files(ctx.workflow_root, workspace_root=ctx.active_workspace)
    for v in voices:
        v["stream_url"] = _stream_url(v["file_path"])
    return {
        "visual_paradigms": list_visual_paradigms() + list_custom_assets(ctx.workflow_root, "visual_blocks"),
        "subtitle_styles": list_subtitle_styles() + list_custom_assets(ctx.workflow_root, "subtitle_styles"),
        "subtitle_effects": list_subtitle_effects(),
        "music_tracks": tracks,
        "voice_presets": BUILTIN_VOICE_PRESETS + list_custom_assets(ctx.workflow_root, "voice_presets"),
        "local_voice_files": voices,
        "custom_music_dir": str(st.get("custom_music_dir") or ""),
        "custom_voice_dir": str(st.get("custom_voice_dir") or ""),
    }


def save_library_dirs(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    """绑定/更新用户本地曲库目录与本地配音素材库目录。"""
    patch: Dict[str, Any] = {}
    if "custom_music_dir" in payload:
        patch["custom_music_dir"] = str(payload.get("custom_music_dir") or "").strip()
    if "custom_voice_dir" in payload:
        patch["custom_voice_dir"] = str(payload.get("custom_voice_dir") or "").strip()
    if patch:
        save_studio_settings(ctx.workflow_root, patch)
    ctx.event_bus.publish("skills_updated", {"libraries_updated": True})
    return {"ok": True, "library": get_asset_library(ctx)}


def _update_workspace_brief(ws: Path, mutator) -> None:
    brief_path = resolve_production_dir(ws) / "brief.yaml"
    if not brief_path.is_file():
        return
    doc = safe_read_yaml(brief_path, default={})
    if isinstance(doc, dict):
        mutator(doc)
        atomic_write_yaml(brief_path, doc)


def upload_human_voice(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    """上传真人干声录音（base64）至当前工作区并自动绑定到 brief.assets.voice。"""
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("请先打开工作空间后再上传真人配音")
    filename = str(payload.get("filename") or "human_voice.wav").strip()
    b64 = str(payload.get("content_base64") or "").strip()
    if not b64:
        raise ValueError("缺少 content_base64 音频内容")
    raw = base64.b64decode(b64)
    saved = save_uploaded_voice_file(ws, filename, raw)

    def _apply(doc: Dict[str, Any]) -> None:
        doc.setdefault("assets", {})["voice"] = {
            "path": str(saved),
            "source": "uploaded_human",
            "frozen": True,
        }

    _update_workspace_brief(ws, _apply)
    ctx.event_bus.publish("workspace_updated", {"voice_uploaded": saved.name})
    return {"ok": True, "file_path": str(saved), "stream_url": _stream_url(str(saved)), "library": get_asset_library(ctx)}


def upload_custom_bgm(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    """上传自定义背景音乐（base64）至当前工作区并自动绑定到 brief.audio.bgm_path。"""
    ws = ctx.active_workspace
    if ws is None:
        raise ValueError("请先打开工作空间后再上传背景音乐")
    filename = str(payload.get("filename") or "custom_bgm.mp3").strip()
    b64 = str(payload.get("content_base64") or "").strip()
    if not b64:
        raise ValueError("缺少 content_base64 音频内容")
    raw = base64.b64decode(b64)
    saved = save_uploaded_bgm_file(ws, filename, raw)

    def _apply(doc: Dict[str, Any]) -> None:
        audio = doc.setdefault("audio", {})
        audio["bgm_path"] = str(saved)
        audio["bgm_disabled"] = False

    _update_workspace_brief(ws, _apply)
    ctx.event_bus.publish("workspace_updated", {"bgm_uploaded": saved.name})
    return {"ok": True, "file_path": str(saved), "stream_url": _stream_url(str(saved)), "library": get_asset_library(ctx)}


def preview_voice_preset(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    """生成 3 秒内置音色试听 WAV 缓存并返回流式 URL。"""
    from engine.tts_synthesizer import _synthesize_single_beat

    voice_id = str(payload.get("voice_id") or "zh-CN-YunxiNeural").strip()
    sample_text = str(payload.get("text") or "你好，这是 ClipForge 导演台配音试听效果。").strip()
    cache_dir = ctx.workflow_root / "runtime" / "voice-previews"
    cache_dir.mkdir(parents=True, exist_ok=True)
    safe_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in voice_id)
    out_wav = cache_dir / f"{safe_id}.wav"
    if not out_wav.is_file() or out_wav.stat().st_size < 1024:
        _synthesize_single_beat(sample_text, out_wav, voice_id)
    return {"ok": True, "voice_id": voice_id, "file_path": str(out_wav.resolve()), "stream_url": _stream_url(str(out_wav))}
