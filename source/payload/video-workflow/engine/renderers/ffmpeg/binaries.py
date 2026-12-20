"""FFmpeg/FFprobe 二进制探测、受监管执行与媒体流探测。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence
import json
import shutil
import subprocess
import sys

from engine.pipeline.process_supervisor import DEFAULT_SUPERVISOR, ManagedSubprocessError

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}

class FFmpegAssemblerError(RuntimeError):
    """FFmpeg 装配或渲染失败异常。"""


@dataclass
class PreparedShot:
    """标准化预处理后的单镜产物信息。"""

    index: int
    shot_id: str
    beat_id: str
    shot_kind: str
    clip_path: Path
    duration_sec: float
    transition_in: str = "hard_cut"
    transition_duration_sec: float = 0.0
    motion_placeholder_used: bool = False


@dataclass
class RenderOutputResult:
    """最终成片渲染与契约产出摘要。"""

    final_mp4_path: Path
    clean_master_path: Path
    contract_path: Path
    ass_path: Optional[Path]
    has_subtitles: bool
    has_real_audio: bool
    expected_duration_sec: float
    width: int
    height: int
    fps: float
    ffprobe_summary: Dict[str, Any]


def resolve_media_binary(tool: str) -> Optional[str]:
    """优先查找随安装包内置的 app/bin/<tool>.exe，其次回退系统 PATH。"""
    exe_name = f"{tool}.exe" if sys.platform == "win32" else tool
    engine_root = Path(__file__).resolve().parent.parent
    candidates = [
        engine_root.parent / "bin" / exe_name,   # 安装态: <InstallDir>/bin/ffmpeg.exe
        engine_root / "bin" / exe_name,          # 备用: <engine>/bin/ffmpeg.exe
    ]
    for cand in candidates:
        if cand.is_file():
            return str(cand.resolve())
    return shutil.which(tool)


def ensure_ffmpeg_tools() -> None:
    """检查内置或宿主机 ffmpeg 与 ffprobe 是否可执行。"""
    for tool in ("ffmpeg", "ffprobe"):
        if resolve_media_binary(tool) is None:
            raise FFmpegAssemblerError(f"REQUIRED_TOOL_MISSING: 未找到 {tool}（请确保内置 bin/ 或系统 PATH 中存在）")


def _run_cmd(cmd: Sequence[str], cwd: Optional[Path] = None, timeout: int = 180) -> subprocess.CompletedProcess[str]:
    cmd_list = list(cmd)
    if cmd_list and cmd_list[0] in ("ffmpeg", "ffprobe"):
        resolved = resolve_media_binary(cmd_list[0])
        if resolved:
            cmd_list[0] = resolved
    try:
        return DEFAULT_SUPERVISOR.run_managed_subprocess(
            cmd_list,
            run_id="ffmpeg",
            cwd=cwd,
            timeout=timeout,
        )
    except ManagedSubprocessError as exc:
        raise FFmpegAssemblerError(str(exc)) from exc


def probe_media(path: Path) -> Dict[str, Any]:
    """调用 ffprobe 获取媒体流与容器元数据。"""
    proc = _run_cmd(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
    )
    return json.loads(proc.stdout)


def summarize_ffprobe(path: Path) -> Dict[str, Any]:
    """提取精简 ffprobe 指标摘要。"""
    raw = probe_media(path)
    streams = raw.get("streams") or []
    fmt = raw.get("format") or {}
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fps_val = 0.0
    if v and v.get("r_frame_rate"):
        rate = str(v["r_frame_rate"])
        if "/" in rate:
            num, den = rate.split("/", 1)
            fps_val = round(float(num) / float(den), 3) if float(den) else 0.0
        else:
            fps_val = float(rate)
    return {
        "path": str(path),
        "size_bytes": path.stat().st_size if path.is_file() else 0,
        "duration_sec": round(float(fmt.get("duration") or 0.0), 3),
        "video_codec": v.get("codec_name") if v else None,
        "width": int(v.get("width") or 0) if v else 0,
        "height": int(v.get("height") or 0) if v else 0,
        "fps": fps_val,
        "pix_fmt": v.get("pix_fmt") if v else None,
        "audio_codec": a.get("codec_name") if a else None,
        "audio_sample_rate": int(a.get("sample_rate") or 0) if a else 0,
        "audio_channels": int(a.get("channels") or 0) if a else 0,
    }


def escape_ffmpeg_filter_path(path: Path) -> str:
    """将路径转义为 FFmpeg ass/subtitles 滤镜可安全解析的格式（兼容 Windows 盘符）。"""
    posix = str(path.resolve()).replace("\\", "/")
    posix = posix.replace(":", r"\:")
    posix = posix.replace("'", r"\'")
    return posix


def _escape_drawtext(text: str) -> str:
    s = str(text or "")
    s = s.replace("\\", "\\\\")
    s = s.replace(":", "\\:")
    s = s.replace("'", "\\'")
    s = s.replace("%", "\\%")
    return s


def _find_system_fontfile() -> Optional[str]:
    """在 Windows/Linux 上定位可用的系统字体供 drawtext 使用。"""
    candidates = (
        Path("C:/Windows/Fonts/msyhbd.ttc"),
        Path("C:/Windows/Fonts/msyh.ttc"),
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    )
    for fp in candidates:
        if fp.is_file():
            return escape_ffmpeg_filter_path(fp)
    return None


