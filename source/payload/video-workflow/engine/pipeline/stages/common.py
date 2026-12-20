"""Stage 处理器公共工具函数（统一经由 atomic_io 落盘与 ProcessSupervisor 执行）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Sequence
import subprocess

import yaml

from engine.pipeline.process_supervisor import DEFAULT_SUPERVISOR, ManagedSubprocessError
from engine.state_machine import PipelineContext
from engine.storage.atomic_io import atomic_write_json, atomic_write_yaml


VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".mxf", ".webm", ".m4v"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}
SUBTITLE_EXTS = {".srt", ".ass", ".vtt", ".ttml"}
SCRIPT_EXTS = {".txt", ".md", ".docx"}


def _load_yaml(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"缺少必需的 YAML 文件: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"YAML 内容不是对象字典: {path}")
    return data


def _write_json(path: Path, data: Dict[str, Any]) -> Path:
    atomic_write_json(path, data)
    return path


def _write_yaml(path: Path, data: Dict[str, Any]) -> Path:
    atomic_write_yaml(path, data)
    return path


def _locate_tool(ctx: PipelineContext, filename: str) -> Optional[Path]:
    """优先查找目标工作区下的 tools/，回退到引擎内置 workflow_root/tools/。"""
    candidates = (
        ctx.workspace_root / "video-workflow" / "tools" / filename,
        ctx.workflow_root / "tools" / filename,
    )
    for path in candidates:
        if path.is_file():
            return path
    return None


def _locate_vocabulary(ctx: PipelineContext) -> Path:
    candidates = (
        ctx.workspace_root / "video-workflow" / "capabilities" / "logical-capability-vocabulary.yaml",
        ctx.workflow_root / "capabilities" / "logical-capability-vocabulary.yaml",
    )
    for path in candidates:
        if path.is_file():
            return path
    raise FileNotFoundError("未找到 L1 逻辑能力词表 logical-capability-vocabulary.yaml")


def _work_dir(ctx: PipelineContext) -> Path:
    return ctx.run_dir if ctx.run_dir is not None else ctx.production_dir


def _run_subprocess(cmd: Sequence[str], cwd: Path, timeout: int = 300) -> subprocess.CompletedProcess[str]:
    """委托统一 ProcessSupervisor 执行外部工具，支持超时熔断与取消强杀。"""
    try:
        return DEFAULT_SUPERVISOR.run_managed_subprocess(
            cmd,
            run_id="stage-tool",
            cwd=cwd,
            timeout=timeout,
        )
    except ManagedSubprocessError as exc:
        raise RuntimeError(str(exc)) from exc


def _get_nested(data: Dict[str, Any], dotted_path: str) -> Any:
    cur: Any = data
    for key in dotted_path.split("."):
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return cur


def _resolve_delivery_backend(brief: Dict[str, Any]) -> str:
    """解析当前生产使用的装配/渲染后端：ffmpeg | resolve。"""
    backend = str(_get_nested(brief, "delivery.backend") or "").strip().lower()
    if backend in ("ffmpeg", "resolve"):
        return backend
    if str(_get_nested(brief, "runtime.type") or "").strip().lower() == "ffmpeg":
        return "ffmpeg"
    return "resolve"
