"""引擎健康检查、全局模型/语音/渲染器设置与连通性测试路由服务。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict
import base64
import tempfile
import time

from engine.api.app import ENGINE_VERSION, StudioAppContext
from engine.audio.byok_presets import list_byok_tts_presets, normalize_tts_byok_config
from engine.contracts.vault_models import normalize_ui_locale
from engine.ffmpeg_assembler import resolve_media_binary
from engine.llm_adapter import LLMConfig, OpenAICompatibleAdapter, load_llm_config
from engine.motion_graphics_runner import load_motion_studio_config
from engine.storage.config_store import (
    detect_motion_studio_cli,
    load_studio_settings,
    mask_secret,
    save_llm_yaml,
    save_motion_studio_yaml,
    save_studio_settings,
)

# 1x1 像素透明 PNG，用于多模态视觉连通性快速探测
_TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def _mask_tts_byok(raw: Any) -> Dict[str, Any]:
    cfg = normalize_tts_byok_config(raw if isinstance(raw, dict) else None)
    return {
        "provider": cfg["provider"],
        "api_url": cfg["api_url"],
        "api_key_set": bool(cfg["api_key"]),
        "api_key_masked": mask_secret(cfg["api_key"]),
        "voice_id": cfg["voice_id"],
        "timeout_seconds": cfg["timeout_seconds"],
    }


def get_health(ctx: StudioAppContext) -> Dict[str, Any]:
    """返回引擎版本、内置媒体工具、MotionStudio 与 LLM 就绪状态。"""
    import sys

    ws = ctx.active_workspace
    llm_cfg = load_llm_config(workspace_root=ws, workflow_root=ctx.workflow_root)
    ms_cfg = load_motion_studio_config(workspace_root=ws, workflow_root=ctx.workflow_root)
    st_doc = load_studio_settings(ctx.workflow_root)
    ffmpeg_bin = resolve_media_binary("ffmpeg")
    ffprobe_bin = resolve_media_binary("ffprobe")
    return {
        "ok": True,
        "version": ENGINE_VERSION,
        "ui_locale": normalize_ui_locale(st_doc.get("ui_locale")),
        "python": sys.version.split()[0],
        "ffmpeg_ready": ffmpeg_bin is not None,
        "ffprobe_ready": ffprobe_bin is not None,
        "motion_studio_ready": bool(ms_cfg.cli_command),
        "llm_configured": bool(llm_cfg.api_key),
        "llm_model": llm_cfg.model,
        "enable_thinking": bool(llm_cfg.enable_thinking),
        "reasoning_effort": llm_cfg.reasoning_effort,
        "active_workspace": str(ws) if ws else "",
        "pipeline_running": ctx.is_pipeline_running,
    }


def get_settings(ctx: StudioAppContext) -> Dict[str, Any]:
    """读取脱敏后的模型、视觉、TTS 与渲染引擎配置。"""
    ws = ctx.active_workspace
    llm_cfg = load_llm_config(workspace_root=ws, workflow_root=ctx.workflow_root)
    ms_cfg = load_motion_studio_config(workspace_root=ws, workflow_root=ctx.workflow_root)
    st_doc = load_studio_settings(ctx.workflow_root)
    ffmpeg_bin = resolve_media_binary("ffmpeg")
    ffprobe_bin = resolve_media_binary("ffprobe")
    return {
        "ui_locale": normalize_ui_locale(st_doc.get("ui_locale")),
        "llm": {
            "configured": bool(llm_cfg.api_key),
            "api_key_set": bool(llm_cfg.api_key),
            "api_key_masked": mask_secret(llm_cfg.api_key),
            "base_url": llm_cfg.base_url,
            "model": llm_cfg.model,
            "vision_model": llm_cfg.vision_model or llm_cfg.model,
            "vision_base_url": llm_cfg.vision_base_url,
            "vision_api_key_set": bool(llm_cfg.vision_api_key),
            "vision_api_key_masked": mask_secret(llm_cfg.vision_api_key),
            "enable_thinking": bool(llm_cfg.enable_thinking),
            "reasoning_effort": llm_cfg.reasoning_effort,
            "thinking_protocol": llm_cfg.thinking_protocol,
            "temperature": llm_cfg.temperature,
            "timeout_seconds": llm_cfg.timeout_seconds,
        },
        "tts": {
            "voice": str(st_doc.get("tts_voice") or "zh-CN-YunxiNeural"),
            "available_voices": [
                {"id": "zh-CN-YunxiNeural", "label": "云希 · 沉稳科技男声 (推荐)"},
                {"id": "zh-CN-XiaoxiaoNeural", "label": "晓晓 · 清晰活力女声"},
                {"id": "zh-CN-YunjianNeural", "label": "云健 · 宣传片解说男声"},
                {"id": "zh-CN-XiaoyiNeural", "label": "晓伊 · 温和叙事女声"},
            ],
            "byok": _mask_tts_byok(st_doc.get("tts_byok")),
            "byok_presets": list_byok_tts_presets(),
        },
        "builtin_engine": {
            "ffmpeg_ready": ffmpeg_bin is not None,
            "ffprobe_ready": ffprobe_bin is not None,
            "bundled": bool(ffmpeg_bin and str(ctx.workflow_root.parent) in str(ffmpeg_bin)),
        },
        "motion_studio": {
            "ready": bool(ms_cfg.cli_command),
            "configured": bool(ms_cfg.cli_command),
            "cli_dir": detect_motion_studio_cli(ctx.workflow_root),
            "cli_command": ms_cfg.cli_command,
            "timeout_seconds": ms_cfg.timeout_seconds,
            "detected_path": detect_motion_studio_cli(ctx.workflow_root),
            "config_path": str((ctx.workflow_root / "runtime" / "motion-studio.yaml").resolve()),
            "config_file": str((ctx.workflow_root / "runtime" / "motion-studio.yaml").resolve()),
            "autodetected": str(ms_cfg.source).startswith("autodetect:"),
            "experimental_custom_tsx": bool(st_doc.get("experimental_custom_tsx", False)),
        },
    }


def save_settings(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    """持久化模型、语音、界面语言与 MotionStudio 配置（全部走 config_store 原子写）。"""
    if "ui_locale" in payload:
        save_studio_settings(ctx.workflow_root, {"ui_locale": normalize_ui_locale(payload.get("ui_locale"))})
    if isinstance(payload.get("llm"), dict):
        save_llm_yaml(ctx.workflow_root, payload["llm"])
    if isinstance(payload.get("tts"), dict):
        voice = str(payload["tts"].get("voice") or "").strip()
        if voice:
            save_studio_settings(ctx.workflow_root, {"tts_voice": voice})
        if isinstance(payload["tts"].get("byok"), dict):
            existing_doc = load_studio_settings(ctx.workflow_root)
            existing_byok = normalize_tts_byok_config(existing_doc.get("tts_byok"))
            incoming = normalize_tts_byok_config(payload["tts"]["byok"])
            if not incoming["api_key"] or "****" in incoming["api_key"]:
                incoming["api_key"] = existing_byok["api_key"]
            save_studio_settings(ctx.workflow_root, {"tts_byok": incoming})
    if isinstance(payload.get("motion_studio"), dict):
        ms_in = payload["motion_studio"]
        save_motion_studio_yaml(
            ctx.workflow_root,
            cli_path_or_dir=str(ms_in.get("path") or ms_in.get("cli_path") or ""),
            cli_command=str(ms_in.get("cli_command") or ""),
            timeout_seconds=ms_in.get("timeout_seconds"),
            auto_detect=bool(ms_in.get("auto_detect", False)),
        )
        if "experimental_custom_tsx" in ms_in:
            save_studio_settings(ctx.workflow_root, {"experimental_custom_tsx": bool(ms_in["experimental_custom_tsx"])})
    ctx.event_bus.publish("settings_updated", {"ok": True})
    return {"saved": True, "settings": get_settings(ctx), "health": get_health(ctx)}


def test_llm_connection(ctx: StudioAppContext, payload: Dict[str, Any]) -> Dict[str, Any]:
    """测试文本对话模型与 1x1 Base64 图片多模态视觉连通性。"""
    llm_in = payload.get("llm") if isinstance(payload.get("llm"), dict) else payload
    cfg = load_llm_config(workspace_root=ctx.active_workspace, workflow_root=ctx.workflow_root)
    api_key = str(llm_in.get("api_key") or "").strip()
    if not api_key or "****" in api_key:
        api_key = cfg.api_key
    if not api_key:
        return {"ok": False, "message": "未提供 API Key，请先填写后再测试连通性。"}

    base_url = str(llm_in.get("base_url") or cfg.base_url).strip().rstrip("/")
    model = str(llm_in.get("model") or cfg.model).strip()
    vision_model = str(llm_in.get("vision_model") or cfg.vision_model or model).strip()
    vision_base_url = str(llm_in.get("vision_base_url") or cfg.vision_base_url or "").strip().rstrip("/")
    vision_api_key = str(llm_in.get("vision_api_key") or "").strip()
    if not vision_api_key or "****" in vision_api_key:
        vision_api_key = cfg.vision_api_key

    user_thinking = bool(llm_in.get("enable_thinking", cfg.enable_thinking))
    test_cfg = LLMConfig(
        api_key=api_key,
        base_url=base_url,
        model=model,
        vision_model=vision_model,
        vision_base_url=vision_base_url,
        vision_api_key=vision_api_key,
        timeout_seconds=45,
        # 连通性探针默认显式关闭深度思考，避免思考耗尽 max_tokens 导致 content 为空
        enable_thinking=False,
        reasoning_effort=str(llm_in.get("reasoning_effort") or cfg.reasoning_effort).strip().lower(),
        thinking_protocol=str(llm_in.get("thinking_protocol") or cfg.thinking_protocol).strip().lower(),
    )
    adapter = OpenAICompatibleAdapter(config=test_cfg, mock_response_provider=None)
    t0 = time.monotonic()
    thinking_connected = False
    try:
        adapter.chat_completions_with_reasoning(
            messages=[{"role": "user", "content": "请回复 OK"}],
            temperature=0.0,
            max_tokens=256,
        )
        text_ms = int((time.monotonic() - t0) * 1000)
    except Exception as exc:  # noqa: BLE001
        # 若强制思考模型已返回非空 reasoning_content，说明 Key/URL/模型均已连通
        if adapter.last_reasoning_text.strip():
            text_ms = int((time.monotonic() - t0) * 1000)
            thinking_connected = True
        else:
            return {"ok": False, "message": f"文本模型连通性测试失败：{exc}"}

    vision_ok = False
    vision_msg = ""
    try:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "probe.png"
            p.write_bytes(base64.b64decode(_TINY_PNG_B64))
            adapter.describe_image(p, prompt="请回复 OK", vision_model=vision_model)
            vision_ok = True
            vision_msg = f"视觉模型 ({vision_model}) 多模态测试通过"
    except Exception as exc:  # noqa: BLE001
        vision_msg = f"视觉模型 ({vision_model}) 不支持多模态或调用失败：{str(exc)[:140]}"

    degrade_hint = f"（注：{adapter.last_degraded_reason}）" if adapter.last_degraded_reason else ""
    thinking_hint = "（深度思考模式）" if (thinking_connected or user_thinking) else ""
    return {
        "ok": True,
        "latency_ms": text_ms,
        "vision_ok": vision_ok,
        "vision_message": vision_msg,
        "message": f"文本模型 ({model}) 已连通{thinking_hint} ({text_ms}ms){degrade_hint}；{vision_msg}",
    }
