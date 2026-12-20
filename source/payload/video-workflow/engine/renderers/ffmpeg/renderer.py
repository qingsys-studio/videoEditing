"""独立成片 MP4 合流封装、ASS 字幕烧录与终片契约写出。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional
import shutil

from engine.renderers.ffmpeg.binaries import (
    FFmpegAssemblerError,
    RenderOutputResult,
    _run_cmd,
    escape_ffmpeg_filter_path,
    summarize_ffprobe,
)
from engine.renderers.ffmpeg.subtitles import _has_valid_canonical_subtitles, _materialize_ass_file
from engine.storage.atomic_io import atomic_write_json
from engine.storage.run_store import resolve_effective_work_dir

def render_standalone_mp4(
    workspace_root: Path,
    workflow_root: Path,
    brief: Dict[str, Any],
    video_timeline_path: Path,
    mixed_audio_path: Path,
    has_real_audio: bool,
    expected_duration_sec: float,
    work_dir: Path,
    contract_dir: Optional[Path] = None,
) -> RenderOutputResult:
    """执行音画合流、可选 ASS 字幕烧录并输出对齐的 final-render-contract.json。"""
    production_dir = contract_dir if contract_dir is not None else resolve_effective_work_dir(workspace_root)
    production_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    fmt = brief.get("format") or {}
    width = int(fmt.get("width") or 1080)
    height = int(fmt.get("height") or 1920)
    fps = float(fmt.get("fps") or 30)

    out_dir = Path(str((brief.get("media") or {}).get("output") or (workspace_root / "output"))).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = str((brief.get("output") or {}).get("filename") or "output_V1.mp4")
    final_mp4_path = out_dir / filename
    clean_master_path = work_dir / "clean_master.mp4"

    # 1. 合流生成 clean_master.mp4
    _run_cmd(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-i",
            str(video_timeline_path),
            "-i",
            str(mixed_audio_path),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-shortest",
            "-movflags",
            "+faststart",
            str(clean_master_path),
        ]
    )

    # 2. 检查权威字幕并烧录（若 MotionStudio 已原生渲染 2D 动效字幕，则自动跳过老旧 .ass 避免重影）
    features_sub = bool((brief.get("features") or {}).get("subtitles", True))
    delivery_burn = (brief.get("delivery") or {}).get("burn_subtitles")
    subtitles_enabled = features_sub and (True if delivery_burn is None else bool(delivery_burn))
    mg_manifest = production_dir / "motion-graphics-manifest.json"
    motion_sub_rendered = False
    if mg_manifest.is_file():
        from engine.storage.atomic_io import safe_read_json
        mg_doc = safe_read_json(mg_manifest, default={})
        motion_sub_rendered = bool(isinstance(mg_doc, dict) and mg_doc.get("motion_subtitles_rendered"))
    canonical_path = production_dir / "canonical-subtitle-cues.json"
    has_subtitles = subtitles_enabled and (not motion_sub_rendered) and _has_valid_canonical_subtitles(canonical_path)
    ass_path: Optional[Path] = None

    if has_subtitles:
        ass_path = production_dir / "external-deliver.ass"
        _materialize_ass_file(canonical_path, ass_path, workflow_root, brief=brief, width=width, height=height)
        escaped_ass = escape_ffmpeg_filter_path(ass_path)
        _run_cmd(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-i",
                str(clean_master_path),
                "-vf",
                f"ass='{escaped_ass}'",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "20",
                "-maxrate",
                "12M",
                "-bufsize",
                "24M",
                "-pix_fmt",
                "yuv420p",
                "-r",
                f"{fps}",
                "-c:a",
                "copy",
                "-movflags",
                "+faststart",
                str(final_mp4_path),
            ]
        )
    else:
        shutil.copy2(clean_master_path, final_mp4_path)

    # 3. 写入对齐 R2 FINAL_ARTIFACT_GATE 契约的 final-render-contract.json
    probe_sum = summarize_ffprobe(final_mp4_path)
    contract_path = production_dir / "final-render-contract.json"
    contract_doc: Dict[str, Any] = {
        "schema_version": 1,
        "deliver_authority": "final_mp4_burned",
        "renderer_route": "external_ass" if has_subtitles else "ffmpeg_standalone",
        "render_source_timeline": "ffmpeg_standalone_assembly",
        "clean_master_path": str(clean_master_path) if has_subtitles else None,
        "final_artifact_path": str(final_mp4_path),
        "subtitle_materialization": "external_ass_burnin" if has_subtitles else "na",
        "burnin_method": "ffmpeg_libass_standalone" if has_subtitles else "none",
        "resolve_subtitle_export_mode": None,
        "sidecar_subtitle_paths": [],
        "expected_resolution": {"width": width, "height": height},
        "expected_fps": fps,
        "expected_duration_seconds": round(expected_duration_sec, 3),
        "canonical_subtitle_cues_path": str(canonical_path) if has_subtitles else None,
        "backend": "ffmpeg",
        "has_real_audio": has_real_audio,
    }
    atomic_write_json(contract_path, contract_doc)

    return RenderOutputResult(
        final_mp4_path=final_mp4_path,
        clean_master_path=clean_master_path,
        contract_path=contract_path,
        ass_path=ass_path,
        has_subtitles=has_subtitles,
        has_real_audio=has_real_audio,
        expected_duration_sec=expected_duration_sec,
        width=width,
        height=height,
        fps=fps,
        ffprobe_summary=probe_sum,
    )
