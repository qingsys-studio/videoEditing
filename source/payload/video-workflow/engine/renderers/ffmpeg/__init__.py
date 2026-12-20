"""FFmpeg 渲染与音视频处理子包统一出口。"""

from engine.renderers.ffmpeg.audio_mixer import mix_audio_tracks
from engine.renderers.ffmpeg.binaries import (
    FFmpegAssemblerError,
    IMAGE_EXTS,
    PreparedShot,
    RenderOutputResult,
    _escape_drawtext,
    _find_system_fontfile,
    _run_cmd,
    ensure_ffmpeg_tools,
    escape_ffmpeg_filter_path,
    probe_media,
    resolve_media_binary,
    summarize_ffprobe,
)
from engine.renderers.ffmpeg.renderer import render_standalone_mp4
from engine.renderers.ffmpeg.timeline import concat_video_timeline, prepare_normalized_shots

__all__ = [
    "FFmpegAssemblerError",
    "IMAGE_EXTS",
    "PreparedShot",
    "RenderOutputResult",
    "_escape_drawtext",
    "_find_system_fontfile",
    "_run_cmd",
    "concat_video_timeline",
    "ensure_ffmpeg_tools",
    "escape_ffmpeg_filter_path",
    "mix_audio_tracks",
    "prepare_normalized_shots",
    "probe_media",
    "render_standalone_mp4",
    "resolve_media_binary",
    "summarize_ffprobe",
]
