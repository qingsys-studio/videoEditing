"""Stage 8: Render 终片封装与可选 ASS 字幕烧录。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict
import json

from engine.pipeline.stages.common import (
    _get_nested,
    _load_yaml,
    _resolve_delivery_backend,
    _work_dir,
    _write_json,
)
from engine.renderers.ffmpeg.renderer import render_standalone_mp4
from engine.state_machine import STAGE_COMPLETED, PipelineContext, StageResult, utc_now_iso


def handle_stage8_render(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """ffmpeg 后端执行最终封装与可选 ASS 字幕烧录；resolve 后端检查外部成片。"""
    brief = _load_yaml(ctx.brief_path)
    backend = _resolve_delivery_backend(brief)
    out_dir = Path(str(_get_nested(brief, "media.output"))).resolve()
    filename = str(_get_nested(brief, "output.filename"))
    target_path = out_dir / filename

    work_dir = _work_dir(ctx)
    if backend == "ffmpeg" and not ctx.dry_run:
        asm_file = (work_dir / "assembly-report.json") if (work_dir / "assembly-report.json").is_file() else (ctx.production_dir / "assembly-report.json")
        fin_file = (work_dir / "finishing-report.json") if (work_dir / "finishing-report.json").is_file() else (ctx.production_dir / "finishing-report.json")
        asm_report = json.loads(asm_file.read_text(encoding="utf-8"))
        fin_report = json.loads(fin_file.read_text(encoding="utf-8"))
        ffmpeg_work = work_dir / "_ffmpeg_work"

        render_res = render_standalone_mp4(
            workspace_root=ctx.workspace_root,
            workflow_root=ctx.workflow_root,
            brief=brief,
            video_timeline_path=Path(asm_report["video_timeline_path"]),
            mixed_audio_path=Path(fin_report["mixed_audio_path"]),
            has_real_audio=bool(fin_report.get("has_real_audio", False)),
            expected_duration_sec=float(asm_report["expected_duration_sec"]),
            work_dir=ffmpeg_work,
            contract_dir=work_dir,
        )
        manifest_path = _write_json(
            work_dir / "render-manifest.json",
            {
                "recorded_at": utc_now_iso(),
                "backend": "ffmpeg",
                "target_output_path": str(render_res.final_mp4_path),
                "clean_master_path": str(render_res.clean_master_path),
                "contract_path": str(render_res.contract_path),
                "ass_path": str(render_res.ass_path) if render_res.ass_path else None,
                "has_subtitles": render_res.has_subtitles,
                "has_real_audio": render_res.has_real_audio,
                "ffprobe": render_res.ffprobe_summary,
                "file_exists": render_res.final_mp4_path.is_file(),
                "dry_run": False,
            },
        )
        artifacts = [str(manifest_path), str(render_res.final_mp4_path), str(render_res.contract_path)]
        if render_res.ass_path and render_res.ass_path.is_file():
            artifacts.append(str(render_res.ass_path))
        return StageResult(
            status=STAGE_COMPLETED,
            summary=(
                f"FFmpeg 成片渲染完成（{render_res.width}x{render_res.height}@{render_res.fps}fps, "
                f"{render_res.ffprobe_summary.get('duration_sec')}s, subtitles={render_res.has_subtitles}）"
            ),
            artifacts=artifacts,
            details={
                "backend": "ffmpeg",
                "target_output_path": str(render_res.final_mp4_path),
                "has_subtitles": render_res.has_subtitles,
                "has_real_audio": render_res.has_real_audio,
                "ffprobe": render_res.ffprobe_summary,
            },
        )

    if not ctx.dry_run and not target_path.is_file():
        raise FileNotFoundError(
            f"未检测到渲染产物 {target_path}。Resolve 渲染后端尚未自动触发，请先完成导出或使用 --dry-run。"
        )

    manifest_path = _write_json(
        work_dir / "render-manifest.json",
        {
            "recorded_at": utc_now_iso(),
            "backend": backend,
            "target_output_path": str(target_path),
            "file_exists": target_path.is_file(),
            "dry_run": ctx.dry_run,
        },
    )
    return StageResult(
        status=STAGE_COMPLETED,
        summary=f"Render 阶段完成（target={filename}, dry_run={ctx.dry_run}）",
        artifacts=[str(manifest_path)],
        details={"target_output_path": str(target_path)},
    )
