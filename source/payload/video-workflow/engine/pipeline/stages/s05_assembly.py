"""Stage 5: Assembly 镜头标准化与时间轴拼接。"""

from __future__ import annotations

from typing import Any, Dict, List
import sys

from engine.pipeline.stages.common import (
    _get_nested,
    _load_yaml,
    _locate_tool,
    _resolve_delivery_backend,
    _run_subprocess,
    _work_dir,
    _write_json,
)
from engine.renderers.ffmpeg.timeline import concat_video_timeline, prepare_normalized_shots
from engine.state_machine import STAGE_COMPLETED, PipelineContext, StageResult, utc_now_iso
from engine.storage.run_store import load_effective_blueprint


def handle_stage5_assembly(ctx: PipelineContext, state: Dict[str, Any]) -> StageResult:
    """ffmpeg 后端执行单镜标准化与时间轴拼接；resolve 后端复用装配 QA 修复循环。"""
    brief = _load_yaml(ctx.brief_path)
    backend = _resolve_delivery_backend(brief)
    work_dir_root = _work_dir(ctx)
    bp = load_effective_blueprint(work_dir_root) or {}
    bp_path = (work_dir_root / "blueprint.yaml") if (work_dir_root / "blueprint.yaml").is_file() else (work_dir_root / "edit-blueprint.yaml")
    shots = _get_nested(bp, "assembly_plan.shots") or []
    artifacts: List[str] = []

    if backend == "ffmpeg" and not ctx.dry_run:
        work_dir = work_dir_root / "_ffmpeg_work"
        fps = float(_get_nested(brief, "format.fps") or 30)
        prepared = prepare_normalized_shots(
            workspace_root=ctx.workspace_root,
            brief=brief,
            blueprint=bp,
            work_dir=work_dir,
            dry_run=False,
        )
        video_timeline_path = work_dir / "video_timeline.mp4"
        expected_dur = concat_video_timeline(prepared, video_timeline_path, fps=fps)

        report_path = _write_json(
            ctx.production_dir / "assembly-report.json",
            {
                "executed_at": utc_now_iso(),
                "assembly_backend": "ffmpeg_standalone",
                "shot_count": len(prepared),
                "expected_duration_sec": expected_dur,
                "video_timeline_path": str(video_timeline_path),
                "shots": [
                    {
                        "shot_id": s.shot_id,
                        "beat_id": s.beat_id,
                        "shot_kind": s.shot_kind,
                        "duration_sec": s.duration_sec,
                        "transition_in": s.transition_in,
                        "motion_placeholder_used": s.motion_placeholder_used,
                        "clip_path": str(s.clip_path),
                    }
                    for s in prepared
                ],
                "dry_run": False,
            },
        )
        artifacts.extend([str(report_path), str(video_timeline_path)])
        return StageResult(
            status=STAGE_COMPLETED,
            summary=f"FFmpeg 独立装配完成（shots={len(prepared)}, 时长={expected_dur}s）",
            artifacts=artifacts,
            details={
                "assembly_backend": "ffmpeg_standalone",
                "shot_count": len(prepared),
                "expected_duration_sec": expected_dur,
            },
        )

    qa_loop_tool = _locate_tool(ctx, "assembly-qa-repair-loop.py")
    qa_report_path = ctx.production_dir / "assembly-qa-loop-report.json"
    qa_invoked = False

    if qa_loop_tool is not None and shots and not ctx.dry_run:
        _run_subprocess(
            [
                sys.executable,
                str(qa_loop_tool),
                "--blueprint",
                str(bp_path),
                "--out",
                str(qa_report_path),
            ],
            cwd=ctx.workspace_root,
        )
        if qa_report_path.is_file():
            artifacts.append(str(qa_report_path))
            qa_invoked = True

    report_path = _write_json(
        ctx.production_dir / "assembly-report.json",
        {
            "executed_at": utc_now_iso(),
            "shot_count": len(shots),
            "assembly_qa_loop_invoked": qa_invoked,
            "assembly_backend": "dry_run_stub" if ctx.dry_run else "external_nle_pending",
            "dry_run": ctx.dry_run,
        },
    )
    artifacts.insert(0, str(report_path))
    return StageResult(
        status=STAGE_COMPLETED,
        summary=f"装配阶段完成（shots={len(shots)}, qa_loop={qa_invoked}, dry_run={ctx.dry_run}）",
        artifacts=artifacts,
        details={"shot_count": len(shots), "qa_loop_invoked": qa_invoked},
    )
