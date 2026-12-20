"""向后兼容转发壳：FFmpeg 装配与渲染已拆解至 engine.renderers.ffmpeg.*。"""

from __future__ import annotations

from engine.renderers.ffmpeg import (
    FFmpegAssemblerError,
    IMAGE_EXTS,
    PreparedShot,
    RenderOutputResult,
    _escape_drawtext,
    _find_system_fontfile,
    _run_cmd,
    concat_video_timeline,
    ensure_ffmpeg_tools,
    escape_ffmpeg_filter_path,
    mix_audio_tracks,
    prepare_normalized_shots,
    probe_media,
    render_standalone_mp4,
    resolve_media_binary,
    summarize_ffprobe,
)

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
